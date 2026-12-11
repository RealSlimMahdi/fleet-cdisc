"""
Shared verb mixin — base class for both SDTM and ADaM namespaces.

Provides the verbs whose logic is identical (or parameterised-identical)
across the SDTM and ADaM namespace hierarchies:

Infrastructure (Group A):
    ``_chain``, ``_materialise_then``, ``to_frame``, ``to_dataset_json``,
    ``inspect``, ``explain``, ``trail``, ``write_parquet``

Algorithmic (Group B):
    ``derivation``, ``_apply_derivation``, ``duration``, ``study_day``,
    ``seq``

Utility:
    ``validate``, ``select``, ``_spec_dataset_meta``

Namespace classes set class-level constants to control default behaviour
(e.g. ``_STUDY_DAY_REF_COL``, ``_STUDY_DAY_REF_PIN``, ``_SEQ_DEFAULT_GROUPS``).
"""

from __future__ import annotations

import copy
import dataclasses
import difflib
import importlib
import re
import sys
import warnings
from pathlib import Path
from typing import TYPE_CHECKING, Any, ClassVar, Literal, Self, TypedDict, cast, overload

import polars as pl
import yaml

from fleet.core import log as fleet_log
from fleet.core.define_spec import (
    SUPPORTED_SPEC_VERSION,
    DefineSpec,
    check_spec_version,
    load_define_spec,
)
from fleet.core.dtc import (
    cdisc_day,
    date_part,
    datetime_part,
    refuse_number,
    to_day,
    warn_on_collect,
)
from fleet.core.exceptions import (
    ComparisonFailed,
    DerivationError,
    SpecError,
    ValidationError,
    ValidationSetupError,
    VerbUsageError,
)
from fleet.core.joins import (
    JoinCheck,
    name_hints,
    refuse_key_types,
    refuse_repeated_keys,
    refuse_shared_columns,
    require_columns,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

    from fleet.comparison import ComparisonReport
    from fleet.comparison.report import MaxPrint
    from fleet.core.derivation import Derivation
    from fleet.core.frames import DataFrame
    from fleet.ct.validator import CTValidator
    from fleet.validation.models import ValidationResult

logger = fleet_log.get_logger(__name__)


#: What ``on_fail`` accepts on the checking verbs (``validate``, ``compare``).
_ON_FAIL_VALUES = ("warn", "raise", "ignore")

#: Metadata attributes of a generated codelist class (``fleet.ct.generator``), not terms.
_CODELIST_META = frozenset({"_concept_id", "_cdisc_url", "_preferred_term"})

#: The keys of one ``case_when`` branch.
_CASE_WHEN_KEYS = ("condition", "value")

#: The Polars errors of a plan that reads a column it does not have.
_MISSING_COLUMN_ERRORS = (
    pl.exceptions.ColumnNotFoundError,
    pl.exceptions.SchemaFieldNotFoundError,
    pl.exceptions.StructFieldNotFoundError,
)

#: The fleet package folder: a warning skips its frames to reach the user line.
_FLEET_DIR = str(Path(__file__).parent.parent)

#: How many codelist terms a CT warning lists.
_MAX_TERMS_SHOWN = 20


def _shown_terms(terms: list[str]) -> str:
    """The first codelist terms of a warning, with the count of the others."""
    more = len(terms) - _MAX_TERMS_SHOWN
    return f"{terms[:_MAX_TERMS_SHOWN]}" + (f" (and {more} more)" if more > 0 else "")


class CaseWhenBranch(TypedDict):
    """One ``case_when`` branch: a condition and the value it gives."""

    condition: str | pl.Expr
    value: Any


def _check_on_fail(verb: str, on_fail: str) -> None:
    """Raise ``DerivationError`` if *on_fail* is not one of :data:`_ON_FAIL_VALUES`."""
    if on_fail not in _ON_FAIL_VALUES:
        raise DerivationError(
            f"{verb} on_fail={on_fail!r} is not supported. Choose 'warn', 'raise', or 'ignore'."
        )


def _settle_on_fail(on_fail: str, summary: str, error: type[Exception]) -> None:
    """Apply *on_fail* to a failed check: raise *error*, warn, or stay silent.

    The warning points at the verb's caller, two frames up from here.
    """
    if on_fail == "raise":
        raise error(summary)
    if on_fail == "warn":
        warnings.warn(summary, stacklevel=3)


_CLOCK_UNITS = {"seconds": (1, "S"), "minutes": (60, "M"), "hours": (3600, "H")}
_MICROS = 1_000_000
_MERGE_HOWS = ("left", "inner", "full", "right", "semi", "anti")


def _source_text(source: str, dtype: pl.DataType | None) -> pl.Expr:
    """Text form of a ``ct_map`` source: a Float writes as SAS ``BEST.``, so 1.0 gives "1"."""
    from fleet.sdtm.utils import to_char

    if dtype is None:
        return pl.col(source).cast(pl.String)
    return to_char(pl.col(source), dtype)


def _key_text(key: object) -> str:
    """Text form of a ``ct_map`` key, by the rule of :func:`_source_text`: 1.0 gives "1"."""
    if isinstance(key, float) and key.is_integer():
        return str(int(key))
    return str(key)


def _iso_sign(value: pl.Expr) -> pl.Expr:
    """``"-"`` for a negative span, else empty text."""
    return pl.when(value < 0).then(pl.lit("-")).otherwise(pl.lit(""))


def _iso_clock(micros: pl.Expr, unit: str, *, add_one: bool) -> pl.Expr:
    """ISO 8601 duration ``[-]PTnHnMnS`` of a signed count of microseconds (PT1H30M, -PT0.25S).

    The seconds keep a fraction that is not zero, as ISO 8601 allows in the
    smallest component (``PT1.5S``).
    """
    size, letter = _CLOCK_UNITS[unit]
    size *= _MICROS
    if add_one:
        micros = pl.when(micros >= 0).then(micros + size).otherwise(micros)
    total = micros.abs()

    def part(value: pl.Expr, text: pl.Expr, mark: str) -> pl.Expr:
        return pl.when(value > 0).then(text + pl.lit(mark)).otherwise(pl.lit(""))

    hours = total // (3600 * _MICROS)
    minutes = total % (3600 * _MICROS) // (60 * _MICROS)
    sec_micros = total % (60 * _MICROS)
    fraction = (sec_micros % _MICROS).cast(pl.String).str.zfill(6).str.strip_chars_end("0")
    sec_text = (sec_micros // _MICROS).cast(pl.String) + pl.when(fraction != "").then(
        pl.lit(".") + fraction
    ).otherwise(pl.lit(""))
    body = pl.concat_str(
        part(hours, hours.cast(pl.String), "H"),
        part(minutes, minutes.cast(pl.String), "M"),
        part(sec_micros, sec_text, "S"),
    )
    body = pl.when(total == 0).then(pl.lit(f"0{letter}")).otherwise(body)
    return pl.when(micros.is_null()).then(None).otherwise(_iso_sign(micros) + "PT" + body)


def _iso_days(days: pl.Expr, unit: str, *, add_one: bool, call: str, target: str) -> pl.Expr:
    """ISO 8601 duration ``[-]PnD`` or ``[-]PnW``; a span that is not whole weeks gives null."""
    if add_one:
        days = pl.when(days >= 0).then(days + 1).otherwise(days)
    count = days.abs()
    if unit == "days":
        return _iso_sign(days) + "P" + count.cast(pl.String) + "D"
    whole = count % 7 == 0
    text = _iso_sign(days) + "P" + pl.when(whole).then((count // 7).cast(pl.String)) + "W"
    return warn_on_collect(
        text,
        days.is_not_null() & ~whole,
        lambda n, values: (
            f"{call}: {n} span(s) are not whole weeks, so {target} is null for them. "
            f"Use unit='days'. Days: {values}"
        ),
        dtype=pl.String,
        shown=days,
    )


def _check_spec_version(spec: DefineSpec, *, source: str) -> None:
    """Raise ``SpecError`` when the spec declares another dialect version."""
    check_spec_version(spec.fleet_spec_version, source=source)


#: The ``derivations_module`` names already announced on stderr in this process.
_ANNOUNCED_MODULES: set[str] = set()


def _import_derivations_module(spec: DefineSpec, *, source: str, path: Path | None = None) -> None:
    """Import the spec-declared ``derivations_module`` (callable registrations).

    The module path is relative to the study root: the folder of the first
    ``study_config.yaml`` above the spec *path*.  So
    ``derivations_module: programs.derivations`` imports from any working
    directory.  With no config above the spec, the working directory is used.

    The module is study Python that runs: one stderr line names it, once
    per process.
    """
    module = spec.derivations_module
    if not module:
        return
    if str(module) not in _ANNOUNCED_MODULES:
        _ANNOUNCED_MODULES.add(str(module))
        print(f"# fleet: importing study code derivations_module '{module}'", file=sys.stderr)
    if path is not None:
        from fleet.core.study_context import find_study_config

        config = find_study_config(start=path.resolve().parent)
        root = str(config.parent) if config is not None else None
        if root is not None and root not in sys.path:
            sys.path.append(root)  # appended: a study file never shadows an installed package
    try:
        importlib.import_module(str(module))
    except ImportError as err:
        raise SpecError(f"{source}: cannot import derivations_module '{module}': {err}") from err
    except Exception as err:
        raise SpecError(
            f"{source}: cannot import derivations_module '{module}': {type(err).__name__}: {err}"
        ) from err


#: Variable-level metadata keys merged into the derivation dict so that
#: algorithms like ``nsv`` can consume them.
_SPEC_META_KEYS = ("label", "origin", "role", "evaluator")


def _join_adsl_predecessors(
    ns: Any, variables: list[Any], only: list[str] | None, omit: list[str] | None, context: str
) -> Any:
    """Join the declared ``predecessor: ADSL.<name>`` columns from the pinned ADSL.

    A variable is joined only when it has no derivation, its ``predecessor:``
    is ``ADSL.<its own name>``, the frame does not hold it and ADSL is
    pinned.  The join is ``join_adsl``, so its checks apply (one record per
    subject, key types).
    """
    if "ADSL" not in getattr(ns, "_pinned", {}):
        return ns
    columns = ns._lazy.collect_schema().names()
    names = [
        v.name
        for v in variables
        if not v.derivation
        and str(v.predecessor or "").strip().upper() == f"ADSL.{v.name}".upper()
        and v.name not in columns
        and (only is None or v.name in only)
        and v.name not in (omit or [])
    ]
    if not names:
        return ns
    try:
        return ns.join_adsl(*names)
    except Exception as err:
        raise SpecError(
            f"{context}: cannot join {names} from the pinned ADSL (predecessor: ADSL.<name>): "
            f"{type(err).__name__}: {err}"
        ) from err


def _extract_spec_variables(
    spec: DefineSpec, dataset: str | None
) -> tuple[str, list[tuple[str, dict, str | None]]]:
    """Return ``(dataset_name, [(variable_name, derivation_dict, codelist), ...])``.

    Handles both the define.yaml format (top-level ``datasets`` where each
    variable carries a ``derivation`` block) and the simplified
    single-dataset format (top-level ``variables`` with inline algorithm
    fields).  Variables without a derivation are carry-through columns and
    are skipped.
    """
    if spec.datasets is not None:
        ds = spec.select(dataset)
        out: list[tuple[str, dict, str | None]] = []
        for var in ds.variables:
            drv = var.derivation
            if not drv:
                continue  # no derivation → carry-through / manual column
            # Shorthand: callable: without algorithm: → the derivation verb.
            if "callable" in drv and "algorithm" not in drv:
                drv = {**drv, "algorithm": "derivation"}
            merged = dict(drv)
            for meta in _SPEC_META_KEYS:
                value = getattr(var, meta, None)
                if value and meta not in merged:
                    merged[meta] = value
            codelist = var.codelist
            out.append((var.name, merged, str(codelist) if codelist else None))
        return ds.name, out

    # Simplified single-dataset format (domain:/dataset: + variables:).
    ds_name = spec.domain or spec.dataset or "spec"
    out = []
    for var in spec.variables or []:
        entry = dict(var)
        if "callable" in entry and "algorithm" not in entry:
            entry["algorithm"] = "derivation"
        name = entry.pop("target", None) or entry.pop("name", None)
        codelist = entry.pop("codelist", None)
        out.append((name, entry, str(codelist) if codelist else None))
    return str(ds_name), out


def _freeze_row_steps(ns: Any, var_names: list[str]) -> list[dict[str, Any]]:
    """Return the chain's row steps for ``row_steps:``, anchored on written variables.

    A step anchored on a variable the spec does not write moves back to the
    nearest earlier written variable, so ``from_spec`` keeps its place.
    """
    written = set(var_names)
    order = [n.name for n in getattr(ns, "_lineage", [])]
    out: list[dict[str, Any]] = []
    for step in getattr(ns, "_row_steps", []):
        after = step.get("after")
        if after is not None and after not in written:
            before = order[: order.index(after) + 1] if after in order else []
            after = next((n for n in reversed(before) if n in written), None)
        out.append({**{k: v for k, v in step.items() if k != "after"}, "after": after})
    return out


def _run_row_step(ns: Any, step: dict[str, Any], context: str) -> Any:
    """Execute one ``row_steps:`` entry of a define.yaml (ADR-0034)."""
    from fleet.core.lineage import record_row_step
    from fleet.sdtm.utils import parse_expression

    params = {k: v for k, v in step.items() if k not in ("algorithm", "after")}
    if step.get("algorithm") == "nodup":
        return ns.nodup(**params)
    where = str(params["where"])
    df = ns.to_frame()
    filtered = ns._materialise_then(df.filter(parse_expression(where, df.schema)))
    return record_row_step(filtered, "whereclauses", {"where": where})


def _check_row_steps(steps: list[dict[str, Any]], names: list[str], context: str) -> None:
    """Refuse a TODO step, an unknown algorithm or an unknown anchor before any work."""
    for nr, step in enumerate(steps, start=1):
        algo = step.get("algorithm")
        if algo == "TODO":
            raise SpecError(
                f"{context}: row_steps #{nr} is a TODO for verb {step.get('verb')!r}. "
                "Write the step (algorithm: whereclauses or nodup) or remove it."
            )
        if algo not in ("whereclauses", "nodup"):
            raise SpecError(
                f"{context}: row_steps #{nr} has algorithm {algo!r}; "
                "a row step is whereclauses or nodup."
            )
        if algo == "whereclauses" and "where" not in step:
            raise SpecError(f"{context}: row_steps #{nr} (whereclauses) needs where:.")
        after = step.get("after")
        if after is not None and after not in names:
            raise SpecError(
                f"{context}: row_steps #{nr} is after {after!r}, which is not a variable "
                "of the dataset."
            )


def _row_step_reads(ns: Any) -> list[tuple[int, str, set[str]]]:
    """The columns each row step of the chain reads, with the place of the step.

    One entry per step: the count of lineage nodes before it, the verb, and
    the columns that its ``where`` (``whereclauses``) or its ``subset`` and
    ``order_by`` (``nodup``) name.  A TODO step gives no column: ``from_spec``
    refuses it.
    """
    from fleet.core.lineage import _expr_sources
    from fleet.sdtm.utils import parse_expression

    out: list[tuple[int, str, set[str]]] = []
    steps = getattr(ns, "_row_steps", [])
    for at, step in zip(getattr(ns, "_row_step_at", []), steps, strict=False):
        cols: set[str] = set()
        if step.get("algorithm") == "whereclauses":
            try:
                cols.update(_expr_sources(parse_expression(str(step.get("where")))))
            except Exception:
                pass
        elif step.get("algorithm") == "nodup":
            for key in ("subset", "order_by"):
                value = step.get(key)
                cols.update([value] if isinstance(value, str) else value or [])
        out.append((at, str(step.get("algorithm")), cols))
    return out


def _spec_order_hazards(
    nodes: list[Any],
    root_cols: frozenset[str] | set[str] = frozenset(),
    row_reads: list[tuple[int, str, set[str]]] | None = None,
) -> dict[str, str]:
    """Targets whose frozen block cannot give the inline value, with the reason.

    ``to_spec_yaml`` writes the last step of each target, in frame order.
    That loses the inline value when a target is changed after another
    step read it, or when its last step reads the target itself after an
    earlier step wrote it (``AVAL`` from ``LBSTRESN``, then
    ``AVAL.round(2)``).  A column of the input frame (*root_cols*) counts
    as a write before the first step, so an input ``AVAL`` that a step
    reads and a later step rounds is a hazard too (LIN-F01).  A row step
    (*row_reads*, from ``_row_step_reads``) is a reader of the columns it
    names: the frozen step runs on the last value of the column.  A frame
    ``@derivation`` with no ``sources=`` is a reader of every column.
    """
    writes: dict[str, list[int]] = {}
    # One call of a frame derivation gives one node per column it wrote: these
    # nodes are one step, so none of them reads before another one writes.
    call: list[int] = []
    for i, node in enumerate(nodes):
        writes.setdefault(node.name, []).append(i)
        fn = (node.spec or {}).get("callable")
        same = (
            i > 0
            and fn is not None
            and fn == (nodes[i - 1].spec or {}).get("callable")
            and node.name not in {nodes[j].name for j in range(i) if call[j] == call[i - 1]}
        )
        call.append(call[i - 1] if same else i)

    def _reads(j: int, name: str) -> bool:
        # A frame derivation with no sources= can read any column (LIN-F03).
        return name in nodes[j].sources or not nodes[j].sources_declared

    hazards: dict[str, str] = {}
    for name, verb_idx in writes.items():
        idx = [-1, *verb_idx] if name in root_cols else verb_idx
        if len(idx) < 2:
            continue
        readers = sorted(
            {
                nodes[j].name
                for j in range(idx[0] + 1, idx[-1])
                if _reads(j, name) and nodes[j].name != name and call[j] != call[idx[-1]]
            }
        )
        # A row step at place `at` runs after node at - 1 and before node at.
        readers += sorted(
            {
                f"the row step {verb}"
                for at, verb, cols in row_reads or []
                if name in cols and idx[0] < at <= idx[-1]
            }
        )
        if readers:
            hazards[name] = f"{name} is changed after {', '.join(readers)} read it"
        elif len(verb_idx) > 1 and _reads(idx[-1], name):
            hazards[name] = f"the last step of {name} reads {name}, which an earlier step wrote"
    return hazards


def _study_day_block(node: Any, columns: list[str]) -> tuple[dict | None, str | None]:
    """The ``duration`` block of a ``study_day`` node, or the reason it has none.

    ``duration`` on a ``*DY`` target in days follows the same study-day
    rule (no day 0, ADR-0008), so the block gives the inline value when the
    reference date is a column of the frame (LIN-F07).

    References:
        SDTMIG 3.4, section 4.4.4 (Use of the Study Day Variables).
    """
    params = node.params or {}
    date_col, ref_col = params.get("date_col"), params.get("ref_col")
    if "ref_df" in params or not isinstance(date_col, str) or not isinstance(ref_col, str):
        return None, None
    if not node.name.endswith("DY"):
        return None, None
    if ref_col not in columns:
        pin = str(params.get("ref_pin") or "the pin")
        step = f"join_adsl({ref_col!r})" if pin == "ADSL" else f"a merge of {ref_col}"
        return None, (
            f"TODO: {node.name} reads {ref_col} from {pin}, which a block cannot "
            f"name — add {step} first, or replace this stub."
        )
    return {"algorithm": "duration", "start": ref_col, "end": date_col}, None


def _dtype_to_spec_type(dtype: pl.DataType | None) -> str:
    """Map a Polars dtype onto the define-spec ``type`` vocabulary."""
    if dtype is None:
        return "text"
    if dtype == pl.Date:
        return "date"
    if isinstance(dtype, pl.Datetime) or str(dtype).startswith("Datetime"):
        return "datetime"
    try:
        if dtype.is_integer():
            return "integer"
        if dtype.is_float():
            return "float"
    except AttributeError:  # pragma: no cover — older polars
        pass
    return "text"


def _indent_yaml(text: str, spaces: int) -> str:
    """Indent every non-empty line of a YAML fragment by *spaces*."""
    pad = " " * spaces
    return "\n".join(pad + ln if ln.strip() else ln for ln in text.rstrip().splitlines())


#: Verbs that call ``to_frame()`` to hand the final frame on: the FK check runs.
_TERMINAL_VERBS = frozenset({"to_dataset_json", "write_parquet", "validate", "compare"})

#: Packages whose verbs collect a frame mid-chain.
_VERB_PACKAGES = ("fleet.core.", "fleet.adam.", "fleet.sdtm.")


def _is_internal_collect() -> bool:
    """Whether the caller of ``to_frame()`` is a verb that collects mid-chain.

    The foreign-key check reads the final frame only, so a verb such as
    ``merge_adsl`` or ``count_events`` that collects to continue skips it.
    """
    frame = sys._getframe(2)  # skip this function and to_frame
    module = str(frame.f_globals.get("__name__", ""))
    return module.startswith(_VERB_PACKAGES) and frame.f_code.co_name not in _TERMINAL_VERBS


def _verb_origin(klass: type) -> str:
    """Return the path a programmer types to reach the namespace *klass* defines.

    ``fleet.adam.metabolic_namespace`` becomes ``"adam.metabolic"``,
    ``fleet.adam.namespace`` and ``fleet.adam._mixins`` become ``"adam"``,
    ``fleet.sdtm.*`` becomes ``"sdtm"`` and ``fleet.core.*`` becomes
    ``"core"``: the verbs every namespace shares.
    """
    parts = klass.__module__.split(".")
    package = parts[1] if len(parts) > 1 else "core"
    leaf = parts[-1]
    if leaf.endswith("_namespace"):
        return f"{package}.{leaf.removesuffix('_namespace')}"
    return package


def list_verbs(cls: type, exclude: frozenset[str] = frozenset({"verbs"})) -> pl.DataFrame:
    """List the public Fleet-defined methods of a namespace class.

    The MRO walk behind every ``.verbs()``: ``df.sdtm``, ``df.adam``
    and ``df.tlg`` with its sub-namespaces.

    Args:
        cls: The namespace class.
        exclude: Method names to leave out.

    Returns:
        pl.DataFrame: Columns ``verb``, ``summary`` and ``origin``,
            sorted by verb name.

    Examples:
        ``list_verbs(type(adae.tlg.ae))``
    """
    from fleet.core.algorithm_resolver import docstring_summary

    rows: list[dict[str, str]] = []
    seen: set[str] = set(exclude)
    for klass in cls.__mro__:
        if not klass.__module__.startswith("fleet."):
            continue
        origin = _verb_origin(klass)
        for name, attr in vars(klass).items():
            if name.startswith("_") or name in seen:
                continue
            seen.add(name)
            if isinstance(attr, (property, staticmethod, classmethod)):
                continue
            if not callable(attr):
                continue
            rows.append(
                {"verb": name, "summary": docstring_summary(attr.__doc__), "origin": origin}
            )
    rows.sort(key=lambda r: r["verb"])
    return pl.DataFrame(rows, schema={"verb": pl.String, "summary": pl.String, "origin": pl.String})


class SharedVerbsMixin:
    """Base mixin providing verbs shared across SDTM and ADaM namespaces.

    Concrete namespace classes must provide:
        - ``_lazy: pl.LazyFrame`` instance attribute (set in ``__init__``)
        - :class:`~fleet.core._pin_mixin.PinMixin` in their bases: ``to_frame``
          calls ``_run_fk_checks`` and ``study_day`` calls ``_require_pin``.

    Class-level constants for parameterised verbs:
        - ``_STUDY_DAY_REF_COL``: default reference date column (e.g. ``"RFSTDTC"`` or ``"TRTSDT"``)
        - ``_STUDY_DAY_REF_PIN``: default pinned domain name (e.g. ``"DM"`` or ``"ADSL"``)
        - ``_SEQ_DEFAULT_GROUPS``: default grouping columns for ``seq()``
        - ``_VALIDATE_STANDARD``: ``"sdtm"`` or ``"adam"``
    """

    _lazy: pl.LazyFrame

    # -- Subclass configuration constants (overridden per namespace) ----
    _STUDY_DAY_REF_COL: ClassVar[str] = "RFSTDTC"
    _STUDY_DAY_REF_PIN: ClassVar[str] = "DM"
    _SEQ_DEFAULT_GROUPS: ClassVar[list[str]] = ["STUDYID", "USUBJID"]
    _VALIDATE_STANDARD: ClassVar[Literal["sdtm", "adam"]] = "sdtm"

    def __repr__(self) -> str:
        standard = {"sdtm": "SDTM", "adam": "ADaM"}[self._VALIDATE_STANDARD]
        return f"{standard} pipeline, not materialised. Call .to_frame() to see the data."

    # ------------------------------------------------------------------ #
    # Infrastructure (Group A)                                             #
    # ------------------------------------------------------------------ #

    def _chain(
        self,
        *exprs: pl.Expr,
        verb: str | None = None,
        params: dict[str, Any] | None = None,
    ) -> Self:
        """Append expressions to the lazy plan; return a *new* namespace.

        Every expression's root columns are validated against the
        accumulated lazy schema (schema resolution only — no data is
        read), so a column typo raises a verb-attributed
        ``DerivationError`` at the offending verb call instead of a raw
        Polars error at ``to_frame()``.  Columns chained by previous
        verbs are already part of the accumulated schema and validate
        fine.

        *verb* is the user-facing verb name recorded in the error and in
        lineage; when omitted it is derived from the calling function's
        name.  *params* are the verb's keyword arguments recorded in
        lineage for spec round-tripping (``to_spec_yaml``); when omitted
        a best-effort stack capture is attempted.
        """
        from fleet.core.lineage import record_lineage

        if verb is None:
            try:
                verb = sys._getframe(1).f_code.co_name.lstrip("_") or "unknown"
            except Exception:
                verb = "unknown"
        self._validate_chain_exprs(exprs, verb)
        new = copy.copy(self)
        new._lazy = self._lazy.with_columns(list(exprs))
        record_lineage(new, exprs, verb=verb, params=params, before=self._lazy)
        return new

    def _chain_staged(
        self,
        staged: dict[str, pl.Expr],
        exprs: list[pl.Expr],
        *,
        lineage: list[pl.Expr],
        verb: str,
    ) -> Self:
        """Like ``_chain``, but *staged* temporary columns are written first, then dropped.

        Polars cannot share a Python step (``map_batches``) between the
        expressions of one ``with_columns``, so an expression that many
        others read runs once per reader.  Written to a temporary column,
        it runs once.  *lineage* holds the same expressions written on the
        real source columns: validation and lineage use them, so no
        temporary name leaks into an error or the lineage graph.
        """
        from fleet.core.lineage import record_lineage

        self._validate_chain_exprs(tuple(lineage), verb)
        new = copy.copy(self)
        new._lazy = self._lazy.with_columns(**staged).with_columns(list(exprs)).drop(list(staged))
        record_lineage(new, tuple(lineage), verb=verb, params=None, before=self._lazy)
        return new

    def _validate_chain_exprs(self, exprs: tuple[pl.Expr, ...], verb: str) -> None:
        """Validate expression root columns against the lazy schema.

        Cheap by construction: ``collect_schema()`` resolves the plan's
        schema without reading data.  Unresolvable roots (wildcards,
        regex selectors) are skipped.
        """
        if not exprs:
            return
        try:
            schema_names = self._lazy.collect_schema().names()
        except Exception:
            # Schema resolution failed for unrelated reasons — let Polars
            # surface its own error at collect time.
            return
        available = set(schema_names)
        for expr in exprs:
            try:
                roots = expr.meta.root_names()
            except Exception:
                continue
            for root in roots:
                if root in available or root == "*" or root.startswith("^"):
                    continue
                try:
                    out_name = expr.meta.output_name()
                except Exception:
                    out_name = None
                suggestion = difflib.get_close_matches(root, schema_names, n=1)
                hint = f" Did you mean '{suggestion[0]}'?" if suggestion else ""
                target_part = f"({out_name!r})" if out_name else ""
                shown = schema_names if len(schema_names) <= 25 else schema_names[:25]
                more = "" if len(schema_names) <= 25 else f" (+{len(schema_names) - 25} more)"
                raise DerivationError(
                    f"{verb}{target_part}: column '{root}' not found in the frame.{hint} "
                    f"Available columns: {shown}{more}"
                )

    def _require_columns(
        self,
        verb: str,
        wanted: Sequence[str],
        *,
        frame: pl.LazyFrame | None = None,
        where: str = "the frame",
    ) -> None:
        """Raise ``DerivationError`` at the verb call when a column of *wanted* is absent.

        *frame* defaults to the pipeline plan; only the schema is resolved.
        """
        names = (self._lazy if frame is None else frame).collect_schema().names()
        require_columns(verb, list(wanted), names, where=where)

    def _require_expr_columns(
        self,
        verb: str,
        expr: pl.Expr,
        *,
        frame: pl.LazyFrame | None = None,
        where: str = "the frame",
    ) -> None:
        """Raise ``DerivationError`` when *expr* reads a column that is absent."""
        try:
            roots = expr.meta.root_names()
        except Exception:
            return
        wanted = [r for r in roots if r != "*" and not r.startswith("^")]
        self._require_columns(verb, wanted, frame=frame, where=where)

    def _collect_checked(self) -> pl.DataFrame:
        """Collect the plan; a missing column raises the ``DerivationError`` of ``to_frame``.

        Unlike ``to_frame``, no pending foreign-key or join check runs.
        """
        try:
            return self._lazy.collect()
        except _MISSING_COLUMN_ERRORS as err:
            raise self._enrich_collect_error(err) from err

    def _materialise_then(self, df: pl.DataFrame) -> Self:
        """Return a fresh namespace wrapping *df* as a new lazy plan."""
        new = copy.copy(self)
        new._lazy = df.lazy()
        return new

    def _with_lazy(self, lf: pl.LazyFrame) -> Self:
        """Return a fresh namespace continuing from lazy plan *lf*.

        Like ``_chain`` but for verbs that restructure the plan (joins,
        sorts, filters) rather than appending column expressions; no
        lineage is recorded.
        """
        new = copy.copy(self)
        new._lazy = lf
        return new

    def to_frame(self) -> DataFrame:
        """Materialise the accumulated pipeline into a Polars DataFrame.

        The frame carries the lineage of the chain: a new ``.sdtm`` or
        ``.adam`` chain of the same standard on this frame continues it,
        so ``trail()`` and ``to_spec_yaml()`` keep the method of each
        variable.  A Polars operation on the frame (``filter``, ``sort``,
        ``join``, ``with_columns``) returns a new frame with no lineage:
        start the next chain with ``.resume()`` (ADR-0079).

        Returns:
            DataFrame: The fully materialised result of all chained
                verbs — a plain ``pl.DataFrame`` at runtime, typed as
                :class:`fleet.DataFrame` so re-entering ``.sdtm`` /
                ``.adam`` / ``.tlg`` type-checks.

        Raises:
            DerivationError: When collection fails because a column is
                missing — enriched with the lineage entries that
                reference the column, so the error names the verb(s)
                involved.  Also when a ``merge(validate=...)`` fails, with
                the repeated keys named, or when a foreign-key check runs
                under ``fk_policy("error")``.

        Examples:
            Collect the pipeline result::

                result = (
                    df.sdtm
                    .assign("DOMAIN", value="DM")
                    .assign("USUBJID", source="subject_id")
                    .to_frame()
                )
        """
        try:
            df = self._lazy.collect()
        except (
            pl.exceptions.ColumnNotFoundError,
            pl.exceptions.SchemaFieldNotFoundError,
            pl.exceptions.StructFieldNotFoundError,
        ) as err:
            raise self._enrich_collect_error(err) from err
        except pl.exceptions.ComputeError as err:
            named = next(
                (
                    msg
                    for check in getattr(self, "_pending_join_checks", [])
                    if (msg := check.explain_validation()) is not None
                ),
                None,
            )
            if named is None:
                raise self._polars_error(err) from err
            raise DerivationError(named) from err
        except pl.exceptions.PolarsError as err:
            raise self._polars_error(err) from err
        if not _is_internal_collect():
            # The frame leaves the chain: it carries the lineage (ADR-0079).
            from fleet.core.lineage import stamp_frame

            stamp_frame(self, df)
            run_checks = getattr(self, "_run_fk_checks", None)
            if run_checks is not None:
                run_checks(df)
        join_checks = getattr(self, "_pending_join_checks", [])
        # Rebind, never mutate: earlier chain copies keep their own queue.
        self._pending_join_checks = []
        for check in join_checks:
            check.warn_many_to_many()
        return cast("DataFrame", df)

    def _enrich_collect_error(self, err: Exception) -> DerivationError:
        """Translate a Polars missing-column error into a lineage-aware one."""
        raw = str(err)
        match = re.search(r'"([^"]+)"', raw)
        col = match.group(1) if match else None
        first_line = raw.splitlines()[0] if raw else type(err).__name__
        lines = [f"Pipeline collection failed: {first_line}"]
        if col is not None:
            nodes = [
                node
                for node in getattr(self, "_lineage", [])
                if node.name == col or col in node.sources
            ]
            if nodes:
                lines.append(f"Derivations referencing '{col}':")
                for node in nodes:
                    srcs = ", ".join(node.sources) if node.sources else "literal"
                    lines.append(f"  - {node.name} ← {node.verb}({srcs})")
        return DerivationError("\n".join(lines))

    def _polars_error(self, err: Exception) -> DerivationError:
        """Wrap any other Polars collect error in a DerivationError that names the chain verbs."""
        raw = str(err)
        first_line = raw.splitlines()[0] if raw else type(err).__name__
        verbs = list(dict.fromkeys(node.verb for node in getattr(self, "_lineage", [])))
        shown = f" Verbs in the chain: {', '.join(verbs)}." if verbs else ""
        return DerivationError(
            f"Pipeline collection failed ({type(err).__name__}): {first_line.rstrip('.')}.{shown}"
        )

    def to_dataset_json(
        self,
        path: str | Path,
        *,
        domain: str,
        label: str | None = None,
    ) -> Path:
        """Materialise the pipeline and write a CDISC Dataset-JSON v1.1 file.

        This is a terminal verb — it collects the lazy plan and writes the
        result.  No further chaining is possible after this call.  After
        :meth:`from_spec` on a define.yaml, the file gets the define labels,
        lengths, key sequence and OIDs of the dataset.

        Args:
            path: Destination file path (should end in ``.json``).
            domain: Dataset / domain name (e.g. ``"DM"``, ``"ADSL"``).
            label: Optional human-readable dataset label; it wins over
                the define label.

        Returns:
            Path: Path to the written file.

        Raises:
            DerivationError: When a foreign-key check fails under
                ``fk_policy("error")``; no file is written.

        Examples:
            Export a dataset to Dataset-JSON::

                path = (
                    df.sdtm
                    .assign("DOMAIN", value="DM")
                    .assign("USUBJID", source="subject_id")
                    .to_dataset_json("outputs/dm.json", domain="DM")
                )
        """
        from fleet.io.dataset_json import metadata_from_define, save_dataset_json

        meta: dict[str, Any] = {}
        source = getattr(self, "_spec_source", None)
        if source is not None and source[1].upper() == domain.upper():
            meta = metadata_from_define(source[0], source[1])
        if label is not None:
            meta["label"] = label
        return save_dataset_json(self.to_frame(), path, domain=domain, **meta)

    def inspect(self, prefix: str = "DEBUG") -> Self:
        """Materialise the pipeline at this point and log its state.

        Creates a hard checkpoint: the pipeline resumes from the
        materialised frame, making it easy to isolate exactly where a
        derivation goes wrong.  Output goes through the ``"fleet"``
        logger (INFO level, stdout by default — see
        :mod:`fleet.core.log`).

        Args:
            prefix: Label logged alongside the diagnostic output.

        Returns:
            Self: A fresh namespace wrapping the materialised frame;
                call further verbs or ``.to_frame()`` to continue.

        Raises:
            DerivationError: When the plan reads a column that is not in
                the frame, with the same text as ``to_frame()``.

        Examples:
            Inspect the pipeline after assigning key variables::

                result = (
                    df.sdtm
                    .assign("DOMAIN", value="DM")
                    .inspect(prefix="After DOMAIN")
                    .assign("USUBJID", source="subject_id")
                    .to_frame()
                )
        """
        df = self._collect_checked()
        fleet_log.ensure_default_handler()
        logger.info("[%s] Schema: %s", prefix, df.schema)
        logger.info("[%s] Shape:  %s", prefix, df.shape)
        logger.info("%s", df.head(5))
        return self._materialise_then(df)

    def explain(self) -> Self:
        """Log the current Polars query plan without materialising.

        Useful for understanding how Polars will optimise the accumulated
        derivation pipeline.  Output goes through the ``"fleet"`` logger
        (INFO level, stdout by default — see :mod:`fleet.core.log`).

        Returns:
            Self: The same namespace instance (unchanged); call
                further verbs or ``.to_frame()`` to continue.

        Raises:
            DerivationError: When the plan reads a column that is not in
                the frame, with the same text as ``to_frame()``.

        Examples:
            Log the query plan before collecting::

                result = (
                    df.sdtm
                    .assign("DOMAIN", value="DM")
                    .explain()
                    .to_frame()
                )
        """
        try:
            plan = self._lazy.explain()
        except _MISSING_COLUMN_ERRORS as err:
            raise self._enrich_collect_error(err) from err
        fleet_log.ensure_default_handler()
        logger.info("%s", plan)
        return self

    def resume(self, earlier: SharedVerbsMixin | pl.DataFrame) -> Self:
        """Continue the lineage of an earlier chain on this frame.

        The lineage follows the frame that ``to_frame()`` returns: a new
        chain on that frame continues it, and this verb is not necessary.
        A Polars operation (``filter``, ``sort``, ``join``,
        ``with_columns``, ``select``) returns a new frame that carries no
        lineage.  Call ``resume`` as the first verb of the chain on that
        frame, with the earlier chain, to get the lineage back.

        The records of the earlier chain stay as they are, and the records
        of this chain come after them.  Fleet compares the columns of this
        frame with the columns of the earlier chain: a column that is new,
        or that has another type, gets a record of the verb ``polars``,
        and ``to_spec_yaml()`` writes a TODO stub for it.  Fleet does not
        compare the values: a column that native Polars changed with no
        change of type keeps its earlier record.  A change of the rows in
        native Polars (``filter``, ``join``) is not recorded: the define
        replays without it, so put a record filter in the chain with
        ``.whereclauses()``.  The pins are not carried: pin again
        (ADR-0079).

        Args:
            earlier: The earlier chain (the namespace before
                ``to_frame()``), or the frame that its ``to_frame()``
                returned.

        Returns:
            Self: A namespace that starts with the lineage of *earlier*.

        Raises:
            VerbUsageError: When *earlier* carries no lineage or is of the
                other standard, when ``resume`` is not the first verb of
                the chain, or when the frame already carries another
                lineage.

        Examples:
            Keep the method of BMIBL across a native Polars step::

                base = dm.adam.derivation("BMIBL", expression=bmi)
                adsl = base.to_frame().with_columns(CUSTFL=pl.lit("Y"))
                spec = (
                    adsl.adam
                    .resume(base)
                    .derivation("BMIGR1", expression=bmi_group)
                    .to_spec_yaml(dataset="ADSL", predecessor=("DM", dm))
                )
        """
        from fleet.core.lineage import carry_lineage, frame_lineage_of, snapshot_lineage

        if isinstance(earlier, pl.DataFrame):
            lineage = frame_lineage_of(earlier)
            if lineage is None:
                raise VerbUsageError(
                    "resume(): this frame carries no lineage. Only the frame that "
                    "to_frame() returned carries it: a Polars operation (filter, sort, "
                    "join, with_columns) returns a new frame without it. Give the "
                    "earlier chain: base = df.adam...; frame = base.to_frame(); then "
                    "frame.filter(...).adam.resume(base)."
                )
        elif isinstance(earlier, SharedVerbsMixin):
            lineage = snapshot_lineage(earlier)
        else:
            raise VerbUsageError(
                "resume(): give the earlier chain or the frame that its to_frame() "
                f"returned, not {type(earlier).__name__}."
            )
        if lineage.standard != self._VALIDATE_STANDARD:
            names = {"sdtm": "SDTM", "adam": "ADaM"}
            raise VerbUsageError(
                f"resume(): the earlier chain is {names[lineage.standard]} and this chain "
                f"is {names[self._VALIDATE_STANDARD]}. A chain of another standard starts "
                "a new dataset: name the earlier dataset as its predecessor."
            )
        if self._lazy is not getattr(self, "_root_lazy", None):
            raise VerbUsageError(
                "resume() is the first verb of a chain: call it before a verb that "
                "derives a column or changes the rows."
            )
        carried = getattr(self, "_carried", None)
        if carried is not None:
            if len(carried.nodes) == len(lineage.nodes) and all(
                mine is theirs for mine, theirs in zip(carried.nodes, lineage.nodes, strict=True)
            ):
                return self  # the frame of to_frame(): the lineage is here already
            raise VerbUsageError(
                "resume(): this chain has the lineage of an earlier chain already, from "
                "the frame that to_frame() returned or from an earlier resume(). Another "
                "lineage cannot replace it."
            )
        new = copy.copy(self)
        carry_lineage(new, lineage)
        return new

    def trail(self) -> Self:
        """Log a table of each derived variable's origin in the pipeline.

        Renders the accumulated variable lineage — the verb that produced
        each column and the source columns it consumed, including
        cross-domain pin sources — as a table through the ``"fleet"``
        logger (INFO level, stdout by default — see
        :mod:`fleet.core.log`), then returns the namespace unchanged so
        the chain continues. Unlike ``inspect``, nothing is
        materialised: the trail is pure metadata captured automatically on
        every verb call.

        Only *derived* variables appear; columns that pass through untouched
        from the source frame are not listed. When a variable is derived more
        than once, each derivation is shown in pipeline order. When the frame
        came from an earlier chain, the records of that chain come first and
        a ``Chain`` column gives the number of the chain of each record
        (ADR-0079). A pin read that no record holds (``join_adsl``) is listed
        after the records, with the number of its chain. Variables with
        no source column (e.g. hardcoded constants) are marked ``(literal)``;
        a frame ``@derivation`` with no ``sources=`` is marked
        ``(not declared)``, because Fleet cannot know what it read.

        Returns:
            Self: The same namespace instance (unchanged); call further
                verbs or ``.to_frame()`` to continue.

        Examples:
            Print the origin of every derived variable before collecting::

                ae = (
                    ae_raw.sdtm
                    .assign("USUBJID", source="patient_number")
                    .assign("AESTDTC", source="ae_start_date")
                    .pin("DM", dm)
                    .study_day("AESTDY", date_col="AESTDTC")
                    .trail()
                    .to_frame()
                )
        """
        from fleet.core.lineage import chain_numbers, lineage_of, pin_lineage_of

        fleet_log.ensure_default_handler()
        nodes = lineage_of(self)
        # A pin read that no lineage node holds (join_adsl) still gets its own row.
        held = {id(dep) for node in nodes for dep in node.pin_sources}
        pin_reads = pin_lineage_of(self)
        nodeless = [i for i, dep in enumerate(pin_reads) if id(dep) not in held]
        # The records of an earlier chain come first, with the number of their chain.
        numbers = chain_numbers(self)
        if not nodes and not nodeless:
            logger.info("Variable trail: (empty — no derivations recorded yet)")
            return self

        def _label(dep: Any) -> str:
            cols = ", ".join(dep.source_cols) if dep.source_cols else "*"
            label = f"{dep.source_domain}.{cols}"
            if dep.relationship != "derivation":
                label += f" [{dep.relationship}]"
            return label

        entries: list[tuple[str, str, list[str], str | None]] = []
        chain_of: list[int] = []  # the place of the chain of each entry in the lineage
        for at, node in enumerate(nodes):
            # Drop bare local sources already attributed to a pinned domain.
            covered = {col for dep in node.pin_sources for col in dep.source_cols}
            local = [src for src in node.sources if src not in covered]
            labels = [_label(dep) for dep in node.pin_sources]
            if not node.sources_declared and not local and not labels:
                labels = ["(not declared)"]
            entries.append((node.name, node.verb, [*local, *labels], node.domain))
            chain_of.append(numbers[0][at] if numbers else 0)
        for at in nodeless:
            dep = pin_reads[at]
            entries.append((dep.target_col, dep.verb, [_label(dep)], dep.target_domain))
            chain_of.append(numbers[1][at] if numbers else 0)
        # A chain that recorded nothing gets no number: the numbers have no gap.
        shown_chain = {place: nr for nr, place in enumerate(sorted(set(chain_of)), start=1)}
        has_domain = any(entry[3] for entry in entries)
        rows: list[dict[str, object]] = []
        for i, (name, verb, origins, domain) in enumerate(entries, start=1):
            shown = list(dict.fromkeys(origins))
            row: dict[str, object] = {
                "#": i,
                "Variable": name,
                "Verb": verb,
                "Origin": ", ".join(shown) if shown else "(literal)",
            }
            if has_domain:
                row["Domain"] = domain or "—"
            if numbers:
                row["Chain"] = shown_chain[chain_of[i - 1]]
            rows.append(row)

        table = pl.DataFrame(rows)
        logger.info("Variable trail (%d derivation(s)):", table.height)
        with pl.Config(
            tbl_hide_dataframe_shape=True,
            tbl_hide_column_data_types=True,
            fmt_str_lengths=100,
            tbl_rows=table.height,
        ):
            logger.info("%s", table)
        return self

    def write_parquet(
        self,
        path: str | Path,
        *,
        mkdir: bool = True,
    ) -> DataFrame:
        """Materialise the pipeline, write to Parquet, and return the DataFrame.

        This is a drop-in alternative to ``to_frame()`` when you want to
        persist the dataset as part of the chain.

        Args:
            path: Destination file path.
            mkdir: When ``True`` (default) any missing parent directories
                are created automatically.

        Returns:
            DataFrame: The materialised result (typed as
                :class:`fleet.DataFrame` — see ``to_frame()``).

        Examples:
            Write a domain to Parquet::

                dm = (
                    raw_df.sdtm
                    .assign("USUBJID", source="patient_number")
                    .write_parquet("outputs/dm.parquet")
                )
        """
        df = self.to_frame()
        dest = Path(path)
        if mkdir:
            dest.parent.mkdir(parents=True, exist_ok=True)
        df.write_parquet(dest)
        return df

    # ------------------------------------------------------------------ #
    # Canonical verbs (naming unification)                                 #
    # ------------------------------------------------------------------ #

    def assign(
        self,
        target: str,
        *,
        source: str | None = None,
        value: Any | None = None,
        ct: str | type | None = None,
        ct_map: dict[str, str] | None = None,
        ct_validator: CTValidator | None = None,
        validate_values: bool | None = None,
    ) -> Self:
        """Assign *target* from a source column or a literal value.

        The one canonical assignment verb.  Exactly one of *source* /
        *value* must be given; controlled-terminology behaviour is
        toggled by the presence of *ct* / *ct_map*.

        Args:
            target: Name of the output variable to create.
            source: Input column to copy from.  Mutually exclusive with
                *value*.
            value: Literal value to broadcast to every row.  Mutually
                exclusive with *source*.
            ct: CDISC CT codelist for validation — a generated codelist
                class (e.g. ``SEX``) or an NCI concept ID string
                (e.g. ``"C66731"``).  With *source* and no *ct_map*,
                values are passed through and validated; with *value*,
                the literal is validated at pipeline-build time.  A class
                holds its terms, so it checks values with no CT loaded.
            ct_map: Explicit ``{raw_value: ct_value}`` mapping applied to
                *source* (raw codes that need remapping).  Requires
                *source*.  Keys match the text form of the value, so
                ``{"1": "M"}`` and ``{1: "M"}`` both map a numeric 1; the
                result is text.  A Float source is written as SAS
                ``BEST.`` writes it, so a SAS numeric ``1.0`` matches the
                key ``"1"``; a key ``"1.0"`` matches nothing, write
                ``"1"``.  A raw value outside the map is kept as
                text, as SAS PUT with no OTHER= keeps it (``9.0``
                gives ``"9"``).
            ct_validator: Optional pre-built validator instance.
            validate_values: Controls the codelist check of the values the
                column will hold (after *ct_map*).  ``None`` (default):
                check whenever codelist terms are available, warn with the
                values not in the codelist, and warn about the degradation
                otherwise.  Null and blank values are never findings.
                ``False``: skip the check silently.

        Returns:
            Self: The namespace with *target* appended; call
                ``.to_frame()`` to materialise.

        Raises:
            DerivationError: When neither or both of *source* / *value*
                are given.
            VerbUsageError: When *ct_map* is combined with *value*.

        References:
            SAS ``PUT(var, fmt.)``: a numeric 1 maps by the text ``1``
            (``BEST.``), not ``1.0``.  SDTMIG 3.4 section 4.3: a variable
            with controlled terminology holds the submission value.

        Examples:
            Copy, hardcode, and CT-map in one vocabulary::

                dm = (
                    raw_df.sdtm
                    .assign("USUBJID", source="subject_id")
                    .assign("DOMAIN", value="DM")
                    .assign("SEX", source="sex", ct=SEX,
                            ct_map={"1": "M", "2": "F"})
                    .to_frame()
                )
        """
        return self._assign_impl(
            target,
            source=source,
            value=value,
            ct=ct,
            ct_map=ct_map,
            ct_validator=ct_validator,
            validate_values=validate_values,
            verb="assign",
        )

    def _assign_impl(
        self,
        target: str,
        *,
        source: str | None = None,
        value: Any | None = None,
        ct: str | type | None = None,
        ct_map: dict[str, str] | None = None,
        ct_validator: CTValidator | None = None,
        validate_values: bool | None = None,
        verb: str = "assign",
    ) -> Self:
        """Implementation behind ``assign``.

        *verb* is recorded in lineage/errors (spec-driven runs attribute
        the spec algorithm).
        """
        if source is None and value is None:
            raise DerivationError(
                f"{verb}('{target}'): pass exactly one of source= or value=. "
                f"value=None is not a value: for a null column use "
                f'derivation("{target}", expression=pl.lit(None).cast(pl.String)).'
            )
        if source is not None and value is not None:
            raise DerivationError(f"{verb}('{target}'): pass exactly one of source= or value=.")
        if value is not None and ct_map is not None:
            raise VerbUsageError(
                f"{verb}('{target}'): ct_map= requires source= — a literal value "
                "cannot be mapped through a raw-to-CT dictionary."
            )

        ct_mode = ct is not None or ct_map is not None
        ct_cls: type | None = ct if (ct is not None and not isinstance(ct, str)) else None
        if ct_cls is not None:
            from fleet.ct.study_codelists import warn_if_class_stale

            warn_if_class_stale(ct_cls)
        ct_id: str | None = None
        if ct is not None:
            ct_id = ct if isinstance(ct, str) else (getattr(ct, "_concept_id", None) or ct.__name__)

        lineage_params = {
            "target": target,
            "source": source,
            "value": value,
            "ct": ct_id,
            "ct_map": ct_map,
        }

        # ── value path (hardcode) ──
        if value is not None:
            if ct_mode and validate_values is not False:
                from fleet.ct.validator import get_validator

                validator = ct_validator or get_validator()
                terms = self._codelist_terms(ct_id or "", validator, ct_cls)
                if not terms:
                    warnings.warn(
                        f"{verb}('{target}'): codelist '{ct_id}' not found / CT not "
                        f"loaded — value {value!r} assigned unvalidated. Load CT via "
                        "fleet.get_validator().load_ct_file(...), drop the ct= "
                        "parameter, or pass validate_values=False.",
                        skip_file_prefixes=(_FLEET_DIR,),
                    )
                elif str(value) not in terms:
                    warnings.warn(
                        f"{verb}('{target}'): value {value!r} not in codelist '{ct_id}'. "
                        f"Valid values: {_shown_terms(sorted(terms))}",
                        skip_file_prefixes=(_FLEET_DIR,),
                    )
            ns = self._chain(pl.lit(value).alias(target), verb=verb, params=lineage_params)
            ns = self._record_codelist(ns, ct_id, ct_cls, ct_validator)
            if target == "DOMAIN":
                ns._domain = str(value)
            return ns

        # ── source path ──
        assert source is not None
        if ct_map:
            text = _source_text(source, self._lazy.collect_schema().get(source))
            mapped = text.replace_strict(
                {_key_text(k): v for k, v in ct_map.items()}, default=text, return_dtype=pl.String
            )
            ns = self._chain(mapped.alias(target), verb=verb, params=lineage_params)
            ns = self._record_codelist(ns, ct_id, ct_cls, ct_validator)
            if validate_values is not False and ct_id:
                if ct_validator is None:
                    from fleet.ct.validator import get_validator

                    ct_validator = get_validator()
                # Validate the post-mapping values the column will contain.
                validated = self._warn_invalid_values(
                    source, ct_id, ct_validator, ct_cls, target=target, value_map=ct_map
                )
                if not validated:
                    warnings.warn(
                        f"{verb}('{target}'): codelist '{ct_id}' not found / CT not "
                        f"loaded — values mapped from '{source}' are unvalidated. Run "
                        "`fleet init ct` in the study and pass the codelist class as ct=, "
                        "or pass validate_values=False to silence this warning.",
                        stacklevel=3,
                    )
            return ns

        ns = self._chain(pl.col(source).alias(target), verb=verb, params=lineage_params)
        ns = self._record_codelist(ns, ct_id, ct_cls, ct_validator)

        if not ct_mode or validate_values is False:
            return ns

        # No-mapping CT mode: validate-and-pass-through (values are never
        # rewritten — decoding submission values into NCI preferred terms
        # would corrupt conformant data).
        if ct_validator is None:
            from fleet.ct.validator import get_validator

            ct_validator = get_validator()
        validated = self._warn_invalid_values(
            source, ct_id or "", ct_validator, ct_cls, target=target
        )
        if not validated:
            warnings.warn(
                f"{verb}('{target}'): codelist '{ct_id}' not found / CT not "
                f"loaded — values from '{source}' copied unvalidated. Run `fleet init ct` "
                "in the study and pass the codelist class as ct=, pass an explicit ct_map, "
                "or pass validate_values=False to silence this warning.",
                stacklevel=3,
            )
        return ns

    def _warn_invalid_values(
        self,
        source: str,
        ct_codelist: str,
        ct_validator: CTValidator | None,
        ct_codelist_cls: type | None = None,
        *,
        target: str | None = None,
        value_map: dict[str, str] | None = None,
    ) -> bool:
        """Eagerly check unique *source* values against the loaded codelist.

        Emits a UserWarning for any values not in the valid submission
        terms, naming the dataset (when known), the target variable, and
        the codelist.  Derives valid values from the validator cache
        first, falling back to introspecting the codelist class
        attributes when CT is not loaded.  When *value_map* is given the
        mapping is applied before checking, so the *post-mapping* column
        values are validated.

        Returns:
            True when validation was performed (valid terms were
            available), False when it could not be performed — callers
            use this to report the degradation.
        """
        valid_values = self._codelist_terms(ct_codelist, ct_validator, ct_codelist_cls)
        if not valid_values:
            return False

        values = pl.col(source)
        if value_map:
            values = _source_text(source, self._lazy.collect_schema().get(source))
        try:
            unique_vals = (
                self._lazy.select(values.drop_nulls().unique()).collect().to_series().to_list()
            )
        except pl.exceptions.PolarsError:
            # Source values not retrievable — validation did not happen.
            return False
        if value_map:
            text_map = {_key_text(k): v for k, v in value_map.items()}
            unique_vals = list(dict.fromkeys(text_map.get(str(v), str(v)) for v in unique_vals))
        # Null and blank are missing values, not CT findings.
        invalid = sorted(
            {str(v) for v in unique_vals if v not in (None, "") and v not in valid_values}
        )
        if invalid:
            domain = getattr(self, "_domain", None)
            where = f"{domain}.{target}" if domain and target else (target or source)
            hint = (
                "Add the raw value to ct_map, or correct the map target."
                if value_map
                else "Consider providing a ct_map parameter."
            )
            terms = sorted(valid_values)
            warnings.warn(
                f"{where}: column '{source}' contains values not in codelist "
                f"'{ct_codelist}': {invalid}. "
                f"Valid values: {_shown_terms(terms)}. {hint}",
                skip_file_prefixes=(_FLEET_DIR,),
            )
        return True

    @staticmethod
    def _record_codelist(
        ns: Any, ct_id: str | None, ct_cls: type | None, ct_validator: CTValidator | None
    ) -> Any:
        """Keep the codelist of an ``assign(ct=...)`` for ``to_spec_yaml`` (Define-XML CodeList).

        The entry is ``None`` when no term is known (a bare ID, CT not loaded).
        """
        if ct_id is None:
            return ns
        from fleet.ct.validator import get_validator

        validator = ct_validator or get_validator()
        terms = sorted(SharedVerbsMixin._codelist_terms(ct_id, validator, ct_cls))
        entry = None
        if terms:
            name = getattr(ct_cls, "_preferred_term", None) or getattr(ct_cls, "__name__", ct_id)
            entry = {
                "oid": ct_id,
                "name": str(name),
                "type": "text",
                "items": [{"coded_value": t} for t in terms],
            }
        ns._frozen_codelists = {**getattr(ns, "_frozen_codelists", {}), ct_id: entry}
        return ns

    @staticmethod
    def _codelist_terms(
        ct_codelist: str, ct_validator: CTValidator | None, ct_codelist_cls: type | None
    ) -> set[str]:
        """Return the submission terms of a codelist: the validator first, then the class.

        A term that starts with a digit (10^9/L) has an attribute name that
        starts with "_", so only the class metadata is left out.
        """
        terms: set[str] = set()
        if ct_validator is not None and ct_codelist:
            terms = set(ct_validator.get_valid_values(ct_codelist))
        if not terms and ct_codelist_cls is not None:
            terms = set(getattr(ct_codelist_cls, "_terms", ())) or {
                str(getattr(v, "value", v))  # an Enum member gives its value
                for k, v in vars(ct_codelist_cls).items()
                if not k.startswith("__") and k not in _CODELIST_META and isinstance(v, str)
            }
        return terms

    def case_when(
        self,
        target: str,
        *,
        when: list[CaseWhenBranch],
        else_: Any = None,
    ) -> Self:
        """Multi-branch conditional derivation (first matching branch wins).

        The one canonical conditional verb.  A condition that is null
        (``AGE < 65`` on a missing AGE) matches no branch, so the row
        takes *else_*.  Write closed bands and keep *else_* for the
        missing category.

        Args:
            target: Name of the output variable.
            when: Ordered list of ``{"condition": expr, "value": any}``
                dicts, with no other key.  ``condition`` may be a Polars
                expression or an expression string.  Inline, ``value``
                may be a Polars expression (a column value).
            else_: Fallback value when no branch matches.  Inline, a
                Polars expression is accepted.

        Returns:
            Self: The namespace with *target* appended; call
                ``.to_frame()`` to materialise.

        Raises:
            DerivationError: When a branch has a key other than
                ``condition`` and ``value``, or misses one of them.

        Examples:
            Derive an age group, with closed bands and a missing
            category::

                adsl = (
                    dm_df.adam.adsl
                    .case_when("AGEGR1", when=[
                        {"condition": 'pl.col("AGE") < 65', "value": "<65"},
                        {"condition": 'pl.col("AGE").is_between(65, 74)', "value": "65-74"},
                        {"condition": 'pl.col("AGE") >= 75', "value": ">=75"},
                    ], else_="Missing")
                    .to_frame()
                )
        """
        return self._case_when_impl(target, when=when, else_=else_, verb="case_when")

    def _case_when_impl(
        self,
        target: str,
        *,
        when: list[dict[str, Any]],
        else_: Any,
        verb: str = "case_when",
    ) -> Self:
        """Implementation behind ``case_when``."""
        from fleet.sdtm.utils import parse_expression

        schema = self._lazy.collect_schema()

        def _cond(raw: Any) -> pl.Expr:
            return raw if isinstance(raw, pl.Expr) else parse_expression(str(raw), schema)

        def _value(raw: Any) -> pl.Expr:
            return raw if isinstance(raw, pl.Expr) else pl.lit(raw)

        for nr, branch in enumerate(when, start=1):
            where = f"{verb}('{target}') branch {nr}"
            if not isinstance(branch, dict):
                raise DerivationError(
                    f"{where}: a branch is a dict with condition and value, "
                    f"got {type(branch).__name__}."
                )
            for key in branch:
                if key in _CASE_WHEN_KEYS:
                    continue
                if key in ("else", "else_", "otherwise"):
                    hint = "; else_ is a top-level argument."
                else:
                    close = difflib.get_close_matches(str(key), _CASE_WHEN_KEYS, n=1)
                    hint = f". Did you mean '{close[0]}'?" if close else "."
                raise DerivationError(f"{where}: unknown key '{key}'{hint}")
            missing = [k for k in _CASE_WHEN_KEYS if k not in branch]
            if missing:
                raise DerivationError(f"{where}: missing key '{missing[0]}'.")

        params = {"target": target, "when": when, "else_": else_}
        if not when:
            return self._chain(_value(else_).alias(target), verb=verb, params=params)
        first = when[0]
        chain = pl.when(_cond(first["condition"])).then(_value(first["value"]))
        for branch in when[1:]:
            chain = chain.when(_cond(branch["condition"])).then(_value(branch["value"]))
        return self._chain(chain.otherwise(_value(else_)).alias(target), verb=verb, params=params)

    def merge(
        self,
        dataset: pl.DataFrame | pl.LazyFrame | None = None,
        *,
        on: str | list[str] | None = None,
        how: str = "left",
        keep: list[str] | None = None,
        where: str | pl.Expr | None = None,
        validate: Literal["m:1", "1:m", "1:1"] | None = None,
    ) -> Self:
        """Join *dataset* into the pipeline using key column(s) *on*.

        The one canonical join verb.  The join is appended to the lazy
        plan; nothing is materialised.  It reads as SAS
        ``merge left right(keep=...)``: every pipeline column stays, and
        *keep* limits the columns taken from *dataset*.  Keys match
        exactly: ``"S1 "`` and ``"S1"`` are two keys.

        A non-key column on both sides raises: select or rename the
        columns of *dataset* first.  A key that repeats on both sides
        warns at ``to_frame()``, because the join then gives every pair
        of rows.  ``how="full"`` gives one key column, as SAS MERGE.

        The rows keep the order of the pipeline; ``how="right"`` gives
        the rows in the order of *dataset*.

        Args:
            dataset: The ``pl.DataFrame`` / ``pl.LazyFrame`` to merge in.
            on: Key column name(s) for the join.
            how: Join strategy (default ``"left"``): ``"left"``,
                ``"inner"``, ``"full"``, ``"right"``, ``"semi"`` or ``"anti"``.
            keep: Optional columns of *dataset* to bring in, besides the
                *on* key(s).  When ``None``, every column of *dataset* is
                brought in.  An empty list brings in no column, as in
                ``merge_adsl``.
            where: Optional filter expression applied to *dataset*
                before the join; it may use a column that *keep* leaves
                out.
            validate: Optional key rule, checked at ``to_frame()``:
                ``"m:1"`` (each key once in *dataset*), ``"1:m"`` (once in
                the pipeline) or ``"1:1"`` (once on both sides).

        Returns:
            Self: The namespace continuing from the joined plan.

        Raises:
            VerbUsageError: When *dataset* or *on* is missing, or *how* is
                not one of the six joins (for ``"outer"`` the message names
                ``"full"``).
            DerivationError: When a key is text on one side and numeric, or
                Float on one side and Integer, on the other.
            DerivationError: When a *keep* entry is absent from *dataset*
                (with a did-you-mean suggestion), or a non-key column is on
                both sides.  At ``to_frame()``, when *validate* fails; the
                message names the repeated keys.

        References:
            ADR-0032 (docs/adr/0032-merge-reads-as-sas-merge-and-stops-on-a-clash.md).
            admiral ``derive_vars_merged`` stops on a column on both sides.

        Examples:
            Merge one supplemental qualifier onto the DM domain::

                dm = (
                    raw_df.sdtm
                    .assign("DOMAIN", value="DM")
                    .merge(
                        suppdm_df,
                        on="USUBJID",
                        keep=["QVAL"],
                        where='pl.col("QNAM") == "RACE1"',
                        validate="m:1",
                    )
                    .to_frame()
                )
        """
        return self._merge_impl(
            dataset, on=on, how=how, keep=keep, where=where, validate=validate, verb="merge"
        )

    def _merge_impl(
        self,
        dataset: pl.DataFrame | pl.LazyFrame | None,
        *,
        on: str | list[str] | None,
        how: str = "left",
        keep: list[str] | None = None,
        where: str | pl.Expr | None = None,
        validate: Literal["m:1", "1:m", "1:1"] | None = None,
        verb: str = "merge",
        note: str = "",
    ) -> Self:
        """Implementation behind ``merge``; *note* is added to the ``validate=`` error."""
        from fleet.sdtm.utils import parse_expression

        if isinstance(dataset, pl.LazyFrame):
            right = dataset
        elif isinstance(dataset, pl.DataFrame):
            right = dataset.lazy()
        else:
            raise VerbUsageError(
                f"{verb}() requires dataset= (a DataFrame or LazyFrame), "
                f"got {type(dataset).__name__}."
            )
        if on is None:
            raise VerbUsageError(f"{verb}() requires on= (join key column(s)).")
        if how not in _MERGE_HOWS:
            hint = (
                "Use how='full': it gives one key column, as SAS MERGE."
                if how == "outer"
                else "A cross join has no key; SAS MERGE has none either."
            )
            raise VerbUsageError(
                f"{verb}(how={how!r}): how is one of {', '.join(_MERGE_HOWS)}. {hint}"
            )
        on_list = [on] if isinstance(on, str) else list(on)
        self._require_columns(f"{verb}(on=...)", on_list, where="the pipeline")
        self._require_columns(f"{verb}(on=...)", on_list, frame=right, where="the right dataset")
        refuse_key_types(
            f"{verb}(on=...)",
            dict(self._lazy.collect_schema()),
            dict(right.collect_schema()),
            on_list,
            where=("the pipeline", "the right dataset"),
        )
        if where is not None:
            where_expr = where if isinstance(where, pl.Expr) else parse_expression(str(where))
            self._require_expr_columns(
                f"{verb}(where=...)", where_expr, frame=right, where="the right dataset"
            )
            right = right.filter(where_expr)
        if keep is not None:
            right_names = right.collect_schema().names()
            require_columns(f"{verb}(keep=...)", keep, right_names, where="the right dataset")
            right = right.select(list(dict.fromkeys(on_list + list(keep))))

        adds_columns = how not in ("semi", "anti")
        if adds_columns:
            refuse_shared_columns(
                verb,
                self._lazy.collect_schema().names(),
                right.collect_schema().names(),
                on_list,
                hint="Select or rename the columns of the right dataset, or drop them "
                "from the pipeline first.",
            )
        joined = self._lazy.join(
            right,
            on=on_list,
            how=how,  # type: ignore[arg-type]
            nulls_equal=True,
            coalesce=True if how == "full" else None,
            validate=validate or "m:m",
            # Rows keep the order of the pipeline; how="right" keeps the order of *dataset*.
            maintain_order="right_left" if how == "right" else "left_right",
        )
        new = self._with_lazy(joined)
        if adds_columns:
            from fleet.core.lineage import append_verb_node, record_frame_reads

            check = JoinCheck(verb, tuple(on_list), self._lazy, right, validate, note)
            new._pending_join_checks = [*getattr(self, "_pending_join_checks", []), check]
            params = {"dataset": dataset, "on": on, "keep": keep, "where": where}
            if how != "left":
                params["how"] = how
            for col in right.collect_schema().names():
                if col in on_list:
                    continue
                append_verb_node(new, col, verb, on_list, params)
                record_frame_reads(
                    new, col, verb, dataset, [col], on_list, relationship="carry_forward"
                )
        return new

    def keep(self, *columns: str | list[str]) -> Self:
        """Restrict the frame to *columns*, in the given order.

        Accepts either variadic names — ``keep("STUDYID", "USUBJID")`` —
        or a single list — ``keep(["STUDYID", "USUBJID"])``.  Stays lazy.

        Args:
            *columns: Column names (or one list of names) to keep.

        Returns:
            Self: The namespace continuing from the restricted plan.

        Raises:
            DerivationError: When a requested column is absent (with a
                did-you-mean suggestion), or no columns are given.

        Examples:
            Keep only the submission variables::

                dm = (
                    raw_df.sdtm
                    .assign("USUBJID", source="subject_id")
                    .keep("STUDYID", "USUBJID", "SEX")
                    .to_frame()
                )
        """
        if len(columns) == 1 and isinstance(columns[0], list):
            cols: list[str] = list(columns[0])
        else:
            cols = [c for c in columns]  # type: ignore[misc]
        if not cols:
            raise DerivationError("keep() requires at least one column name.")
        require_columns("keep()", cols, self._lazy.collect_schema().names(), where="the frame")
        return self._with_lazy(self._lazy.select(cols))

    # ------------------------------------------------------------------ #
    # verbs — programmatic verb listing                                    #
    # ------------------------------------------------------------------ #

    #: Public methods that are infrastructure rather than verbs — kept
    #: out of the ``verbs()`` listing.
    _VERBS_EXCLUDE: ClassVar[frozenset[str]] = frozenset({"verbs"})

    def verbs(self) -> pl.DataFrame:
        """List the public verbs available on this namespace.

        Walks the class MRO collecting public Fleet-defined methods and
        returns a tidy frame with each verb's name, the first sentence
        of its docstring and the namespace that defines it.  This is
        the always-current alternative to hard-coded verb counts in
        docs, and the discovery seam for a sub-namespace: autocomplete
        shows every inherited verb, ``origin`` tells them apart.

        Returns:
            pl.DataFrame: Columns ``verb``, ``summary`` and ``origin``,
                sorted by verb name.  ``origin`` is the path a programmer
                types to reach the namespace that defines the verb
                (``"sdtm"``, ``"adam"``, ``"adam.metabolic"``), or
                ``"core"`` for the verbs every namespace shares.

        Examples:
            Discover what an SDTM pipeline can do::

                import fleet  # noqa: F401

                catalog = raw_df.sdtm.verbs()
                with pl.Config(tbl_rows=-1, fmt_str_lengths=200):
                    print(catalog)

            Keep only the verbs a therapeutic-area namespace adds::

                own = raw_df.adam.metabolic.verbs().filter(
                    pl.col("origin") == "adam.metabolic"
                )
        """
        return list_verbs(type(self), self._VERBS_EXCLUDE)

    # ------------------------------------------------------------------ #
    # Algorithmic (Group B)                                                #
    # ------------------------------------------------------------------ #

    @overload
    def derivation(
        self,
        target: str,
        *,
        expression: str | pl.Expr | Callable[[], pl.Expr],
    ) -> Self: ...

    @overload
    def derivation(self, target: Derivation) -> Self: ...

    def derivation(
        self,
        target: str | Derivation | None = None,
        *,
        expression: str | pl.Expr | Callable[[], pl.Expr] | None = None,
    ) -> Self:
        """Derive *target* using an expression, lambda, or ``Derivation`` object.

        Four call forms are supported:

        **Case 1 — string (checked against an allow-list, YAML-compatible)**::

            .derivation("COL", expression="pl.col('src').cast(pl.String)")

        **Case 2 — direct ``pl.Expr``**::

            .derivation("COL", expression=pl.col("src").cast(pl.String))

        **Case 3 — zero-arg lambda returning ``pl.Expr`` (full IDE support)**::

            .derivation("COL", expression=lambda: pl.col("src").cast(pl.Int32))

        **Case 4 — ``@derivation`` object (file-based, full lineage)**::

            from specs.study01.derivations import MY_DRULE
            .derivation(MY_DRULE)

        Args:
            target: For Cases 1–3, the name of the output variable
                (required).  For Case 4, the
                :class:`~fleet.core.derivation.Derivation` object to dispatch.
            expression: A Polars expression, expression string, or zero-arg
                callable returning ``pl.Expr``.  Required for Cases 1–3.

        Returns:
            Self: The namespace with *target* appended; call ``.to_frame()``
                to materialise.

        Raises:
            DerivationError: If *target* is a string but *expression* is not
                provided, or vice-versa.
            VerbUsageError: If *target* is neither a string nor a
                ``Derivation``, if *expression* is a frame-kind
                ``Derivation``, or if a lambda-style *expression* does not
                return ``pl.Expr``.

        Examples:
            Case 1 — string expression::

                result = (
                    raw_df.sdtm
                    .derivation("SITEID", expression="pl.col('site_id').cast(pl.String)")
                    .to_frame()
                )

            Case 3 — lambda::

                result = (
                    raw_df.sdtm
                    .derivation("VISITNUM", expression=lambda: pl.col("visit").cast(pl.Int32))
                    .to_frame()
                )

            Case 4 — ``@derivation`` object::

                from specs.study01.derivations import MY_DRULE

                result = (
                    raw_df.sdtm
                    .derivation(MY_DRULE)
                    .to_frame()
                )
        """
        from fleet.core.derivation import Derivation
        from fleet.sdtm.utils import parse_expression

        # Case 4: Derivation object passed as first positional arg.
        if target is not None and not isinstance(target, str):
            if not isinstance(target, Derivation):
                raise VerbUsageError(
                    f"derivation() takes a target name with expression= (a string, a "
                    f"pl.Expr or a zero-argument lambda) or a @derivation object, got "
                    f"{type(target).__name__}."
                )
            return self._apply_derivation(target)

        # Cases 1–3 require a string target.
        if target is None:
            raise DerivationError("target is required when expression= is provided.")
        if expression is None:
            raise DerivationError("expression is required when target is a string.")
        if isinstance(expression, Derivation) and expression.kind != "column":
            raise VerbUsageError(
                f"derivation('{target}'): expression= takes a column derivation, but "
                f"'{expression.name}' is kind={expression.kind!r}. Pass it alone: "
                f".derivation({expression.name})."
            )

        params = {"target": target, "expression": expression}

        # Case 2: direct pl.Expr.
        if isinstance(expression, pl.Expr):
            return self._chain(expression.alias(target), verb="derivation", params=params)

        # Case 3: lambda / zero-arg callable.
        if callable(expression) and not isinstance(expression, str):
            expr = expression()
            if not isinstance(expr, pl.Expr):
                raise VerbUsageError(
                    f"expression callable must return pl.Expr, got {type(expr).__name__}"
                )
            return self._chain(expr.alias(target), verb="derivation", params=params)

        # Case 1: string checked against an allow-list.
        return self._chain(
            parse_expression(str(expression), self._lazy.collect_schema()).alias(target),
            verb="derivation",
            params=params,
        )

    def _apply_derivation(self, drv: Derivation) -> Self:
        """Dispatch a :class:`~fleet.core.derivation.Derivation` object.

        Routing:

        * ``kind="column"`` — expression stays lazy; lineage via ``_chain()``.
        * ``kind="frame"`` — the frame is materialised, the function
          called, and the result re-wrapped.

        Args:
            drv: The :class:`~fleet.core.derivation.Derivation` to execute.

        Returns:
            Self: Updated namespace.

        Raises:
            TypeError: If a frame derivation returns a non-DataFrame.
        """
        from fleet.core.lineage import _append_lineage_nodes

        if drv.kind == "column":
            expr: pl.Expr = drv()
            ns = self._chain(expr.alias(drv.targets[0]), verb="derivation", params={})
            # Registered derivations round-trip via to_spec_yaml as
            # `algorithm: derivation` blocks with their dotted path as `callable:`.
            if ns._lineage:
                block = {"algorithm": "derivation", "callable": drv.dotted_path}
                ns._lineage = [*ns._lineage[:-1], dataclasses.replace(ns._lineage[-1], spec=block)]
            return ns

        df = self.to_frame()
        result = drv(df)
        if not isinstance(result, pl.DataFrame):
            raise VerbUsageError(
                f"Derivation '{drv.name}' is kind={drv.kind!r} but fn() returned "
                f"{type(result).__name__!r} — expected pl.DataFrame."
            )
        same_rows = result.height == df.height
        if not same_rows and not drv.changes_rows:
            raise VerbUsageError(
                f"derivation '{drv.name}' changed the number of rows "
                f"({df.height} -> {result.height}). Declare it: "
                "@derivation(targets=[...], changes_rows=True), or filter with "
                ".whereclauses()."
            )
        self._note_row_change(f"derivation {drv.name}", df, result)
        missing = [t for t in drv.targets if t not in result.columns]
        if missing:
            warnings.warn(
                f"derivation '{drv.name}': declared target(s) {missing} are not in the "
                "frame it returned; lineage records only the columns it holds.",
                stacklevel=3,
            )
        # Lineage names the columns the frame holds, in frame order: the declared
        # targets that are there, or the new columns when the derivation declares none.
        targets = (
            [c for c in result.columns if c in drv.targets]
            if drv.targets
            else [c for c in result.columns if c not in df.columns]
        )
        # A column the function changed is written by it, declared or not (LIN-F03).
        # After a row change no column can be compared, so each one counts.
        # Series.equals does not compare the type, so a cast is checked apart.
        changed = [
            c
            for c in df.columns
            if c in result.columns
            and c not in targets
            and not (same_rows and result[c].dtype == df[c].dtype and result[c].equals(df[c]))
        ]
        dropped = [c for c in df.columns if c not in result.columns]
        if same_rows and (changed or dropped):
            what = ", ".join(
                f"{verb} {cols}"
                for verb, cols in (("changed", changed), ("dropped", dropped))
                if cols
            )
            warnings.warn(
                f"derivation '{drv.name}': {what}, not declared in targets=. Lineage "
                "records the changed columns as written by this derivation.",
                stacklevel=3,
            )
        ns = self._materialise_then(result)
        return _append_lineage_nodes(ns, drv, targets=[*targets, *changed])

    @staticmethod
    def _note_row_change(step: str, before: pl.DataFrame, after: pl.DataFrame) -> None:
        """Log a SAS-log-like NOTE when a frame step changes the number of rows."""
        if before.height != after.height:
            fleet_log.ensure_default_handler()
            logger.info("NOTE: %s: %d -> %d rows", step, before.height, after.height)

    # ------------------------------------------------------------------ #
    # duration                                                             #
    # ------------------------------------------------------------------ #

    def duration(
        self,
        target: str,
        *,
        start: str | pl.Expr,
        end: str | pl.Expr,
        unit: Literal["seconds", "minutes", "hours", "days", "weeks", "months", "years"] = "days",
        add_one: bool | None = None,
        out: Literal["numeric", "iso8601"] = "numeric",
    ) -> Self:
        """Compute the duration between two date/datetime columns.

        Supports column references (``str``) and Polars expressions
        for *start* and *end*; an expression is read by its type, as a
        column is.  ``--DTC`` text is read by its date part for
        day-based units and by its date-time for hours, minutes and
        seconds; a partial value gives null, and for hours, minutes and
        seconds a warning gives the count of text values with no time.
        A ``pl.Date`` column has no time either: for hours, minutes and
        seconds it gives null and a warning at the call, and is not read
        as midnight.  Derive a ``*DTM`` variable with ``.date()`` first.

        The ``add_one`` parameter controls inclusive counting:

        - ``None`` (default): auto-resolves from the target suffix and the
          unit.  ``*DY`` targets in days use the CDISC study-day
          convention (no day 0).  Days, weeks, months and years add one
          **day** before the division; hours, minutes and seconds give
          the raw difference (PK elapsed time).
        - ``True``: add one day (day-based units) or one unit (sub-day).
        - ``False``: raw difference.

        One is added only when the end is on or after the start, as
        admiral ``compute_duration`` does: an end one day before the start
        gives -1, never 0.  Weeks, months and years divide the day count
        by 7, 30.4375 and 365.25, so this verb does not give a completed
        age in years.  Hours, minutes and seconds keep the fraction of a
        second: 1.5 seconds gives ``1.5`` (``Float64``) and ``PT1.5S``, as
        SAS gives for the difference of two datetime values.

        Args:
            target: Name of the output column.
            start: Start date column name or expression.
            end: End date column name or expression.
            unit: Duration unit — ``"seconds"``, ``"minutes"``, ``"hours"``,
                ``"days"`` (default), ``"weeks"``, ``"months"``, ``"years"``.
            add_one: Override for inclusive counting.
            out: Output format — ``"numeric"`` (default) or ``"iso8601"``.
                ``"iso8601"`` keeps the sign (``-PT15M``), writes hours,
                minutes and seconds from the total (``PT1H30M``) and adds
                one only when ``add_one=True`` is given (an elapsed time,
                ``P9D`` for 1 to 10 January).  Weeks give null with a
                warning for a span that is not whole weeks; months and
                years raise.  ``"iso8601"`` is incompatible with the
                ``*DY`` study-day convention: pass ``add_one`` explicitly
                (or use a non-DY target) to combine them.

        Returns:
            Self: The namespace with *target* appended; call ``.to_frame()``
                to materialise.

        Raises:
            DerivationError: On an unknown *unit*/*out* value, when
                ``out="iso8601"`` is combined with a ``*DY`` target while
                ``add_one`` is unset (the study-day convention would
                silently override the requested format), with months or
                years, or when a column holds numbers (no date origin is
                guessed).

        References:
            ISO 8601 durations (a decimal fraction in the smallest
            component) and SDTMIG 3.4 ``--ELTM``; admiral
            ``compute_duration``; ADR-0011, ADR-0022 and ADR-0062.

        Examples:
            ISO 8601 duration::

                ex = (
                    raw_df.sdtm
                    .date("EXSTDTC", source="dose_start")
                    .date("EXENDTC", source="dose_end")
                    .duration("EXDUR", start="EXSTDTC", end="EXENDTC",
                              out="iso8601")
                    .to_frame()
                )

            Treatment duration in days::

                adsl = (
                    dm_df.adam.adsl
                    .duration("TRTDURD", start="TRTSDT", end="TRTEDT")
                    .to_frame()
                )
        """
        if not isinstance(start, (str, pl.Expr)):
            raise VerbUsageError(f"start must be a column name (str) or pl.Expr, got {type(start)}")
        if not isinstance(end, (str, pl.Expr)):
            raise VerbUsageError(f"end must be a column name (str) or pl.Expr, got {type(end)}")
        if out not in ("numeric", "iso8601"):
            raise DerivationError(
                f"duration out={out!r} is not supported. Choose 'numeric' or 'iso8601'."
            )
        if out == "iso8601" and add_one is None and target.endswith("DY"):
            raise DerivationError(
                f"duration('{target}', out='iso8601'): targets ending in 'DY' follow the "
                "CDISC study-day convention (integer day count, no day 0) and always "
                "produce numeric output, so out='iso8601' would be ignored. Either use a "
                "target that does not end in 'DY', or pass add_one=True/False explicitly "
                "to opt out of the study-day convention and get ISO 8601 output."
            )

        duration_params = {
            "target": target,
            "start": start,
            "end": end,
            "unit": unit,
            "add_one": add_one,
            "out": out,
        }

        schema = self._lazy.collect_schema()
        sub_day = unit in ("seconds", "minutes", "hours")
        call = f"duration('{target}')"

        def _to_date_expr(col_or_expr: str | pl.Expr) -> pl.Expr:
            """Resolve a column or an expression to a date (day units) or a date-time (sub-day)."""
            if isinstance(col_or_expr, str):
                col, dtype = pl.col(col_or_expr), schema.get(col_or_expr)
            else:
                col = col_or_expr
                dtype = self._lazy.select(col).collect_schema().dtypes()[0]
            if not sub_day:
                return to_day(col, dtype, verb=call)
            refuse_number(
                col.meta.output_name(raise_if_undetermined=False) or "the column", dtype, verb=call
            )
            if dtype == pl.Date:
                # A date has no time: nothing is invented (ADR-0011, ADR-0022).
                name = col.meta.output_name(raise_if_undetermined=False) or "the column"
                warnings.warn(
                    f"{call}: {name} is a date with no time, so {target} is null. A date "
                    f"read as midnight can be wrong by up to 24 hours. To impute a time with "
                    f"a flag, derive a *DTM variable with .date() first.",
                    UserWarning,
                    stacklevel=3,
                )
                return pl.lit(None, dtype=pl.Datetime("us"))
            if dtype != pl.String:
                return col
            name = col.meta.output_name(raise_if_undetermined=False) or "the text"
            given = col.str.strip_chars().fill_null("") != ""
            return warn_on_collect(
                datetime_part(col),
                given & datetime_part(col).is_null(),
                lambda n, values: (
                    f"{call}: {n} value(s) of {name} have no hour and minute, or are not "
                    f"ISO 8601, so {target} is null for them. To impute a time with a flag, "
                    f"derive a *DTM variable with .date() first. Values: {values}"
                ),
                dtype=pl.Datetime("us"),
                shown=col,
            )

        s_expr = _to_date_expr(start)
        e_expr = _to_date_expr(end)

        valid_units = {
            "seconds",
            "minutes",
            "hours",
            "days",
            "weeks",
            "months",
            "years",
        }
        if unit not in valid_units:
            raise DerivationError(
                f"duration unit={unit!r} is not supported. Choose one of: {sorted(valid_units)}"
            )

        if sub_day:
            s_dtm = s_expr.cast(pl.Datetime("us"))
            e_dtm = e_expr.cast(pl.Datetime("us"))
            # Microseconds keep the fraction of a second (SDTM-F15).
            micros = (e_dtm - s_dtm).dt.total_microseconds()
            diff_s = micros.cast(pl.Float64) / _MICROS
            if unit == "seconds":
                diff = diff_s
            elif unit == "minutes":
                diff = diff_s / 60.0
            else:  # hours
                diff = diff_s / 3600.0
        else:
            diff_days = (e_expr - s_expr).dt.total_days()
            divisor = {"days": 1, "weeks": 7.0, "months": 30.4375, "years": 365.25}[unit]
            diff = diff_days if unit == "days" else diff_days.cast(pl.Float64) / divisor

        if out == "iso8601":
            if unit in ("months", "years"):
                raise DerivationError(
                    f"{call}: out='iso8601' with unit='{unit}' would cut the day count to whole "
                    f"{unit}, because a month or a year has no fixed length. Use unit='days'."
                )
            if sub_day:
                iso_expr = _iso_clock(micros, unit, add_one=add_one is True)
            else:
                iso_expr = _iso_days(
                    diff_days, unit, add_one=add_one is True, call=call, target=target
                )
            return self._chain(iso_expr.alias(target), verb="duration", params=duration_params)

        # Resolve add_one
        if add_one is None:
            if target.endswith("DY") and unit == "days":
                # CDISC study day: +1 if >= 0, no day 0
                result_expr = cdisc_day(diff).cast(pl.Int64).alias(target)
                return self._chain(result_expr, verb="duration", params=duration_params)
            add_one = not sub_day

        if add_one and sub_day:
            result_expr = cdisc_day(diff).alias(target)
        elif add_one:
            inclusive = pl.when(diff_days >= 0).then(diff_days + 1).otherwise(diff_days)
            result_expr = (
                inclusive if unit == "days" else inclusive.cast(pl.Float64) / divisor
            ).alias(target)
        else:
            result_expr = diff.alias(target)

        return self._chain(result_expr, verb="duration", params=duration_params)

    # ------------------------------------------------------------------ #
    # study_day                                                            #
    # ------------------------------------------------------------------ #

    def study_day(
        self,
        target: str,
        *,
        date_col: str,
        ref_col: str | None = None,
        ref_pin: str | None = None,
        ref_df: pl.DataFrame | pl.LazyFrame | None = None,
        dm: pl.DataFrame | pl.LazyFrame | None = None,
        adsl: pl.DataFrame | pl.LazyFrame | None = None,
    ) -> Self:
        """Derive a CDISC study day variable from a date column and reference date.

        Uses the CDISC algorithm: ``date - ref_date + 1`` when
        ``date >= ref_date``, else ``date - ref_date`` (no day 0), on the
        date portion of each value (SDTMIG 3.4 section 4.4.4): a time
        part is ignored, and a partial date gives null.

        The reference date is resolved in this order:

        1. Explicit ``ref_df=`` parameter (highest priority).  ``dm=``
           and ``adsl=`` are accepted aliases of ``ref_df=`` matching
           the SDTM/ADaM vocabulary.
        2. Pinned domain (via ``.pin(...)``).
        3. ``ref_col`` already present in the current frame.
        4. Actionable ``LookupError``.

        Args:
            target: Name of the output study day variable
                (e.g. ``"AESTDY"``, ``"ASTDY"``).
            date_col: Column containing the date to measure from.
            ref_col: Reference date column name.  Defaults to
                ``_STUDY_DAY_REF_COL`` class constant (``RFSTDTC`` on
                SDTM, ``TRTSDT`` on ADaM).
            ref_pin: Pinned domain name.  Defaults to
                ``_STUDY_DAY_REF_PIN`` class constant (``DM`` on SDTM,
                ``ADSL`` on ADaM).
            ref_df: Optional explicit DataFrame override — bypasses pinning.
                A ``pl.LazyFrame`` is collected.
                Lineage records no pinned domain for it, unless *ref_pin*
                names one.
            dm: Alias of *ref_df* (SDTM vocabulary); lineage records DM.
            adsl: Alias of *ref_df* (ADaM vocabulary); lineage records ADSL.

        Returns:
            Self: The namespace with *target* appended; call
                ``.to_frame()`` to materialise.

        Raises:
            LookupError: If the reference date cannot be resolved from
                any source.
            VerbUsageError: If more than one of *ref_df* / *dm* / *adsl*
                is given.
            DerivationError: If the reference frame has two different
                reference dates for one subject (ADR-0032).
            DerivationError: If *date_col* or a key is not in the frame,
                *ref_col* is not in the reference frame, a key has another
                type on each side, or *date_col* is Categorical.

        Examples:
            Derive study day from pinned reference::

                ae = (
                    ae_raw.sdtm
                    .pin("DM", dm_df)
                    .study_day("AESTDY", date_col="AESTDTC")
                    .to_frame()
                )

            ADaM study day::

                adae = (
                    ae_df.adam.occds("ADAE")
                    .pin("ADSL", adsl_df)
                    .study_day("ASTDY", date_col="ASTDT")
                    .to_frame()
                )
        """
        from fleet.core.lineage import record_pin_lineage

        provided = [f for f in (ref_df, dm, adsl) if f is not None]
        if len(provided) > 1:
            raise VerbUsageError(
                f"study_day() accepts only one of ref_df= / dm= / adsl= — got {len(provided)}."
            )
        ref_df = provided[0] if provided else None
        if isinstance(ref_df, pl.LazyFrame):
            ref_df = ref_df.collect()
        # The domain a reference frame stands for: dm= is DM, adsl= is ADSL on both
        # namespaces; an anonymous ref_df= is no pinned domain unless ref_pin= names one.
        ref_domain: str | None = None
        if dm is not None:
            ref_domain = "DM"
        elif adsl is not None:
            ref_domain = "ADSL"
        elif ref_df is not None and ref_pin is not None:
            ref_domain = ref_pin.upper()

        # Resolve defaults from class constants
        _ref_col = ref_col if ref_col is not None else self._STUDY_DAY_REF_COL
        _ref_pin = ref_pin if ref_pin is not None else self._STUDY_DAY_REF_PIN

        schema = self._lazy.collect_schema()
        verb = f"study_day('{target}')"
        self._require_columns(verb, [date_col])

        # Resolve reference date source: explicit frame, then pin, then frame column.
        if ref_df is not None:
            source_df = ref_df
            join_key = ["USUBJID"]
        elif _ref_pin.upper() in getattr(self, "_pinned", {}):
            source_df = self._require_pin(_ref_pin.upper(), "study_day", columns=[_ref_col])
            join_key = self._pin_join_key(_ref_pin.upper())
            ref_domain = _ref_pin.upper()
        elif _ref_col in schema.names():
            # ref_col already in frame — no join needed; stays lazy.
            date_expr = to_day(pl.col(date_col), schema.get(date_col), verb="study_day")
            ref_expr = to_day(pl.col(_ref_col), schema.get(_ref_col), verb="study_day")
            diff = (date_expr - ref_expr).dt.total_days()
            study_day_expr = cdisc_day(diff).alias(target)
            return self._chain(
                study_day_expr,
                verb="study_day",
                params={"target": target, "date_col": date_col, "ref_col": _ref_col},
            )
        else:
            source_df = self._require_pin(_ref_pin.upper(), "study_day", columns=[_ref_col])
            join_key = self._pin_join_key(_ref_pin.upper())

        self._require_columns(verb, join_key)
        require_columns(
            verb,
            [*join_key, _ref_col],
            source_df.columns,
            where=f"the pinned {ref_domain}" if ref_domain else "the reference frame",
        )
        refuse_key_types(
            verb,
            dict(schema),
            dict(source_df.schema),
            join_key,
            where=(
                "the frame",
                f"the pinned {ref_domain}" if ref_domain else "the reference frame",
            ),
        )
        df = self._lazy.collect()

        # Join, compute, drop temp column
        ref_slim = refuse_repeated_keys(
            "study_day()",
            source_df.select(
                [c for c in dict.fromkeys(join_key + [_ref_col]) if c in source_df.columns]
            ),
            join_key,
            source=ref_domain or "the reference frame",
        )

        _ref_tmp = f"__pin_{_ref_col}__"
        ref_slim = ref_slim.rename({_ref_col: _ref_tmp})

        df = df.join(ref_slim, on=join_key, how="left", nulls_equal=True, maintain_order="left")

        date_expr = to_day(pl.col(date_col), df.schema.get(date_col), verb="study_day")
        ref_expr = to_day(pl.col(_ref_tmp), df.schema.get(_ref_tmp), verb="study_day")

        diff = (date_expr - ref_expr).dt.total_days()
        study_day_expr = cdisc_day(diff).alias(target)
        df = df.with_columns(study_day_expr).drop(_ref_tmp)

        new = self._materialise_then(df)

        # Record variable lineage
        from fleet.core.dag import VariableNode
        from fleet.core.lineage import sanitise_params

        node_params: dict[str, Any] = {"target": target, "date_col": date_col, "ref_col": _ref_col}
        if ref_domain is not None:
            node_params["ref_pin"] = ref_domain
        if ref_df is not None and ref_domain is None:
            node_params["ref_df"] = ref_df  # an anonymous frame: to_spec_yaml writes a stub
        var_lineage: list = list(getattr(new, "_lineage", []))
        var_lineage.append(
            VariableNode(
                name=target,
                verb="study_day",
                sources=[date_col, _ref_col],
                method=f"{self.__class__.__module__}.{self.__class__.__qualname__}.study_day",
                domain=getattr(new, "_domain", None),
                params=sanitise_params(node_params),
            )
        )
        new._lineage = var_lineage

        if ref_domain is not None:
            record_pin_lineage(
                new,
                target_col=target,
                verb="study_day",
                source_domain=ref_domain,
                source_cols=[_ref_col],
                join_key=join_key,
                relationship="derivation",
            )
        return new

    # ------------------------------------------------------------------ #
    # seq                                                                   #
    # ------------------------------------------------------------------ #

    def seq(
        self,
        target: str = "ASEQ",
        *,
        order_by: str | list[str] | None = None,
        by: str | list[str] | None = None,
        start_at: int = 1,
        check_uniqueness: bool = False,
    ) -> Self:
        """Derive a 1-based sequence number within each group.

        Generates a 1-based integer sequence that uniquely identifies each
        record within a grouping partition.  With *order_by*, the rows
        are sorted by the *by* columns, then *order_by*, as PROC SORT
        BY USUBJID AESTDTC, before numbering.  The sort and the window
        numbering are appended to the lazy plan.

        Args:
            target: Name of the output sequence variable (e.g. ``"AESEQ"``,
                ``"ASEQ"``).
            order_by: Columns that define the sort order within each group.
                Records that tie keep their input order, as PROC SORT
                EQUALS.  When ``None``, the current row order is preserved.
            by: Partition columns.  Defaults to class constant
                ``_SEQ_DEFAULT_GROUPS``.
            start_at: First sequence value (default ``1``).
            check_uniqueness: If ``True``, emit a warning when the
                combination of *by* + *order_by* does not uniquely
                identify each row (requires reading the key columns).

        Returns:
            Self: A fresh namespace with *target* appended; call
                ``.to_frame()`` to materialise.

        Raises:
            DerivationError: When a column of *by* or *order_by* is not in
                the frame; the message says when it comes from the default
                *by*.

        Examples:
            SDTM sequence number::

                ae = (
                    raw_df.sdtm
                    .seq("AESEQ", order_by=["AESTDTC"])
                    .to_frame()
                )

            ADaM sequence number::

                adae = (
                    ae_df.adam.occds
                    .seq("ASEQ", order_by=["ASTDT"], by=["USUBJID"])
                    .to_frame()
                )
        """
        grps = [by] if isinstance(by, str) else list(by or self._SEQ_DEFAULT_GROUPS)
        if isinstance(order_by, str):
            order_by = [order_by]
        names = self._lazy.collect_schema().names()
        absent = [c for c in grps if c not in names]
        if absent and not by:
            raise DerivationError(
                f"seq('{target}'): column(s) {name_hints(absent, names)} (from the default "
                f"by={grps}) not found in the frame. Pass by=."
            )
        require_columns(f"seq('{target}')", [*grps, *(order_by or [])], names, where="the frame")

        lf = self._lazy
        if order_by:
            lf = lf.sort(list(dict.fromkeys([*grps, *order_by])), maintain_order=True)

        if check_uniqueness and order_by:
            key_cols = grps + list(order_by)
            schema_names = lf.collect_schema().names()
            available = [c for c in key_cols if c in schema_names]
            counts = lf.select(
                pl.len().alias("__n_total__"),
                pl.struct(available).n_unique().alias("__n_unique__"),
            ).collect()
            n_total = int(counts["__n_total__"][0])
            n_unique = int(counts["__n_unique__"][0])
            if n_unique < n_total:
                warnings.warn(
                    f"Rows are not unique by {available}: "
                    f"{n_total} rows but only {n_unique} unique combinations. "
                    f"{target} values may be arbitrary for tied rows.",
                    stacklevel=2,
                )

        seq_expr = (pl.int_range(pl.len()).over(grps) + start_at).cast(pl.Int64).alias(target)
        from fleet.core.lineage import append_verb_node

        params = {"target": target, "order_by": order_by, "by": by}
        if start_at != 1:
            params["start_at"] = start_at
        return append_verb_node(
            self._with_lazy(lf.with_columns(seq_expr)),
            target,
            "seq",
            [*grps, *(order_by or [])],
            params,
        )

    # ------------------------------------------------------------------ #
    # validate                                                             #
    # ------------------------------------------------------------------ #

    @property
    def last_validation(self) -> ValidationResult | None:
        """The most recent ``ValidationResult`` produced by ``validate()``.

        ``None`` when ``validate()`` has not run on this chain.  Use it
        to gate CI on validation outcomes without breaking the fluent
        chain::

            ns = df.sdtm.assign("DOMAIN", value="DM").validate("DM")
            assert ns.last_validation is not None
            assert ns.last_validation.is_valid
        """
        return getattr(self, "_last_validation", None)

    def validate(
        self,
        dataset_or_domain: str,
        *,
        version: str | None = None,
        rules_engine_path: Path | None = None,
        custom_rules: str | Path | None = None,
        report: Literal["smart", "summary", "full"] = "smart",
        on_fail: Literal["warn", "raise", "ignore"] = "warn",
    ) -> Self:
        """Run CDISC conformance validation and report the findings.

        Returns a namespace copy so the chain can continue after
        validation; the full :class:`~fleet.validation.models.ValidationResult`
        is retrievable via the :attr:`last_validation` property.  The
        report is emitted through the ``"fleet.validation"`` logger
        (stdout by default — see :mod:`fleet.core.log`).

        Every input comes from a run setup
        (:func:`fleet.validation.run_setup.build_run_setup`): an explicit
        argument, then the study config found from the working directory,
        then ``FLEET_RULES_ENGINE`` (engine only), then the built-in
        default (SDTMIG 3.4, ADaMIG 1.3).  The namespace gives the
        standard.  The report header prints each input with its source.

        Issues are cross-linked to the chain's own variable lineage, so a
        finding on a column this pipeline derived also reports the verb
        that produced it (see
        :func:`fleet.validation.lineage_join.enrich_with_lineage`).

        Args:
            dataset_or_domain: Domain code (SDTM: e.g. ``"DM"``) or
                dataset name (ADaM: e.g. ``"ADSL"``).
            version: IG version, ``"3-4"`` or ``"3.4"``.  Defaults to
                ``sdtm.ig_version`` / ``adam.ig_version`` in the study
                config, else the built-in default.
            rules_engine_path: Engine executable.  Defaults to
                ``validation.engine_path``, then ``FLEET_RULES_ENGINE``,
                then the managed install.
            custom_rules: Directory of custom rule YAML files, passed to
                the engine via ``-lr``.  Defaults to
                ``validation.custom_rules``.
            report: Report detail level — ``"smart"`` (default) for a
                deduplicated view grouping identical findings with row
                ranges, ``"summary"`` for one line per issue, ``"full"``
                for every individual finding expanded.
            on_fail: What to do when a finding blocks (every CORE finding
                that ``validation.accepted`` in the study config does not
                list, ADR-0017) — ``"warn"`` (default) emits a
                ``UserWarning`` and continues, ``"raise"`` raises
                :class:`~fleet.core.exceptions.ValidationError`,
                ``"ignore"`` continues silently.

        Returns:
            Self: A namespace copy carrying the result in
                ``last_validation`` (for continued chaining).

        Raises:
            ValidationSetupError: The validation could not run, in every
                *on_fail* mode: no rules engine is installed or the given
                engine path does not exist, the dataset name belongs to the other
                standard (``adae.adam.validate("AE")``), the IG version is
                not supported, the custom rules directory is missing, or
                the engine crashed, timed out (``validation.timeout``) or
                wrote no report.
            ValidationError: When a finding blocks and
                ``on_fail="raise"``.
            DerivationError: On an invalid *on_fail* value.

        Examples:
            Validate an SDTM domain::

                dm = (
                    raw_df.sdtm
                    .assign("DOMAIN", value="DM")
                    .validate("DM")
                    .to_frame()
                )

            Gate a CI pipeline on the ADaM validation outcome::

                adsl = (
                    dm_df.adam.adsl
                    .validate("ADSL", on_fail="raise")
                    .to_frame()
                )
        """
        from fleet.core.lineage import latest_lineage_of
        from fleet.validation.lineage_join import enrich_with_lineage
        from fleet.validation.run_setup import build_run_setup, missing_engine_reason
        from fleet.validation.service import ValidationService

        _check_on_fail("validate", on_fail)
        try:
            setup = build_run_setup(
                name=dataset_or_domain,
                namespace=self._VALIDATE_STANDARD,
                version=version,
                custom_rules=custom_rules,
                engine=rules_engine_path,
            )
            if setup.engine.value is None:
                raise ValidationSetupError(missing_engine_reason(setup))
            svc = ValidationService(rules_engine_path=setup.engine.value)
        except FileNotFoundError as err:
            raise ValidationSetupError(str(err)) from err

        frame = self.to_frame()
        if setup.standard.value == "adam":
            result = svc.validate_adam(
                frame,
                dataset=dataset_or_domain,
                version=setup.ig_version.value,
                custom_rules=setup.custom_rules.value,
                timeout=setup.timeout.value,
            )
        else:
            result = svc.validate_sdtm(
                frame,
                domain=dataset_or_domain,
                version=setup.ig_version.value,
                custom_rules=setup.custom_rules.value,
                timeout=setup.timeout.value,
            )

        result.apply_setup(setup)
        enrich_with_lineage(result, latest_lineage_of(self))
        result.print_report(report_type=report)
        if result.could_not_run is not None:
            raise ValidationSetupError(
                f"CDISC validation of '{dataset_or_domain}' could not run: {result.could_not_run}"
            )

        new = self._materialise_then(frame)
        new._last_validation = result
        if not result.is_valid:
            summary = (
                f"CDISC validation failed for '{dataset_or_domain}': "
                f"{len(result.errors)} error(s): findings that validation.accepted "
                "does not list. Access details via .last_validation."
            )
            _settle_on_fail(on_fail, summary, ValidationError)
        return new

    # ------------------------------------------------------------------ #
    # compare                                                              #
    # ------------------------------------------------------------------ #

    @property
    def last_comparison(self) -> ComparisonReport | None:
        """The most recent comparison report produced by ``compare()``.

        ``None`` when ``compare()`` has not run on this chain.  Use it to
        gate a script on the comparison outcome without breaking the
        fluent chain::

            ns = qc_df.adam.source("USUBJID").compare(adsl_prod, keys="USUBJID")
            assert ns.last_comparison is not None
            assert ns.last_comparison.is_equal, ns.last_comparison.raised_flags
        """
        return getattr(self, "_last_comparison", None)

    def compare(
        self,
        base: pl.DataFrame | pl.LazyFrame,
        *,
        keys: str | Sequence[str],
        by: str | Sequence[str] | None = None,
        pairs: Mapping[str, str] | None = None,
        variables: str | Sequence[str] | None = None,
        abs_tol: float = 0.0,
        rel_tol: float = 0.0,
        ignore_trailing_whitespace: bool = False,
        blank_is_missing: bool = False,
        allow_duplicates: bool = False,
        max_print: MaxPrint = 50,
        base_name: str | None = None,
        candidate_name: str | None = None,
        on_fail: Literal["warn", "raise", "ignore"] = "warn",
    ) -> Self:
        """Compare the chain against a base dataset, PROC COMPARE style.

        The chain is the **candidate** and *base* is the reference it is
        measured against.  The chain is materialised, paired with the base
        on *keys* through :func:`fleet.compare`, and the report is printed
        through the ``"fleet.comparison"`` logger (stdout by default — see
        :mod:`fleet.core.log`).  Differences never stop the chain by
        default: the verb returns a namespace copy carrying the
        :class:`~fleet.comparison.ComparisonReport` as
        :attr:`last_comparison`, so the pipeline continues.

        Args:
            base: The reference dataset, as a DataFrame or LazyFrame.
            keys: Variable(s) that identify one observation on each side.
                Required; the compare refuses to run when a key is missing
                or not unique on either side.
            by: Variable(s) the report is sectioned by.  They are prepended
                to *keys* automatically, label the listing's ``group``
                column, and give the observation and values summaries a
                per-group breakdown.  A group present on one side only
                raises a flag; the verdict stays global.
            pairs: Base variable names mapped to the names the chain gives
                them, on top of the automatic name matching, so a renamed
                column is compared rather than reported missing.  The report
                names a paired variable by its **base** name.
            variables: Restrict the comparison to these variables, in
                **base** names, so a work-in-progress chain is checked on
                the columns that are finished.  What is outside the
                restriction is neither compared nor reported as missing.
            abs_tol: Absolute tolerance on the numeric variables; ``0.0``
                (the default) is exact.
            rel_tol: Relative tolerance on the numeric variables, as a
                fraction of the **base** value; ``0.0`` (the default) is
                exact.  A numeric pair differs when the absolute difference
                exceeds ``max(abs_tol, rel_tol * abs(base))``.
            ignore_trailing_whitespace: Strip trailing whitespace from both
                sides of a string before comparing, so a legacy SAS dataset's
                padded values equal the chain's stripped ones.  Leading
                whitespace still differs.
            blank_is_missing: Read an empty string as null on both sides,
                keys included, as SAS does.  Off by default.
            allow_duplicates: Pair duplicate keys by their position within
                each key group instead of refusing to run; the report then
                counts them, raises ``duplicate_keys`` and warns.
            max_print: Print limits for the text report (differences per
                variable, a ``(per_variable, total)`` pair, or ``None`` for
                everything).  The report's listing is never truncated.
            base_name: Label for the base in the report, when known.
            candidate_name: Label for the chain in the report, when known.
            on_fail: What to do when the datasets differ — ``"warn"``
                (default) emits a ``UserWarning`` and continues,
                ``"raise"`` raises
                :class:`~fleet.core.exceptions.ComparisonFailed`,
                ``"ignore"`` continues silently.

        Returns:
            Self: A namespace copy carrying the report in
                ``last_comparison`` (for continued chaining).

        Raises:
            ComparisonFailed: When the datasets differ and
                ``on_fail="raise"``.  A subclass of ``ComparisonError``.
            ComparisonError: When the comparison cannot run (a key
                missing, duplicated or of an incompatible type).
            DerivationError: On an invalid *on_fail* value.

        Examples:
            Prove an independently programmed ADAE matches its base, and
            keep chaining::

                adae_qc = (
                    ae_df.adam.occds
                    .source("USUBJID")
                    .source("AESEQ")
                    .compare(adae_prod, keys=["USUBJID", "AESEQ"])
                    .to_frame()
                )

            Gate a CI script on the comparison outcome::

                adsl = (
                    dm_df.adam.adsl
                    .source("USUBJID")
                    .compare(adsl_prod, keys="USUBJID", on_fail="raise")
                    .to_frame()
                )

            Absorb the engine noise of a legacy SAS dataset without hiding
            a real difference::

                advs = (
                    vs_df.adam
                    .source("USUBJID")
                    .compare(
                        advs_legacy,
                        keys=["USUBJID", "PARAMCD", "AVISITN"],
                        rel_tol=1e-9,
                        ignore_trailing_whitespace=True,
                    )
                    .to_frame()
                )

            Section the comparison by treatment arm, so a difference in one
            arm stands out::

                adsl = (
                    dm_df.adam.adsl
                    .source("USUBJID")
                    .compare(adsl_prod, keys="USUBJID", by="TRT01P")
                    .to_frame()
                )

            Check a work-in-progress chain on the variables that are
            finished, one of which the base names differently::

                advs = (
                    vs_df.adam
                    .source("USUBJID")
                    .compare(
                        advs_prod,
                        keys=["USUBJID", "PARAMCD"],
                        pairs={"AVAL": "RESULT"},
                        variables=["AVAL", "AVISIT"],
                    )
                    .to_frame()
                )
        """
        from fleet.comparison import compare as compare_frames

        _check_on_fail("compare", on_fail)
        frame = self.to_frame()
        report = compare_frames(
            base,
            frame,
            keys=keys,
            by=by,
            pairs=pairs,
            variables=variables,
            abs_tol=abs_tol,
            rel_tol=rel_tol,
            ignore_trailing_whitespace=ignore_trailing_whitespace,
            blank_is_missing=blank_is_missing,
            allow_duplicates=allow_duplicates,
            max_print=max_print,
            base_name=base_name,
            candidate_name=candidate_name,
        )
        report.print_report()

        new = self._materialise_then(frame)
        new._last_comparison = report
        if not report.is_equal:
            summary = f"{report.summary}. Access details via .last_comparison."
            _settle_on_fail(on_fail, summary, ComparisonFailed)
        return new

    # ------------------------------------------------------------------ #
    # select                                                               #
    # ------------------------------------------------------------------ #

    def select(
        self,
        columns: str | list[str] | None = None,
        *,
        spec: str | Path | None = None,
        dataset: str | None = None,
        drop_pattern: str | None = r"^_",
    ) -> Self:
        """Select and reorder columns (lazily — nothing is materialised).

        Resolution order:

        1. ``spec`` + ``dataset``: derive the ordered column list from a
           ``define.yaml``.  Only columns present in the frame are kept.
        2. ``columns``: explicit list to keep (in that order).
        3. Neither: keep all current columns (subject to ``drop_pattern``).

        With a spec on an ADaM namespace, a text column the define types
        ``date`` becomes the date part of a complete date, and one typed
        ``datetime`` the date-time of a value with hours and minutes.
        Anything else becomes null, with one warning at collect: select
        never imputes.  SDTM columns and every ``*DTC`` stay text, because
        ``--DTC`` is character (SDTMIG 3.4 section 4.4).

        ``drop_pattern`` (default ``r"^_"``): regex applied *before* the
        explicit selection — columns whose names match are removed.  This
        enforces the convention that ``_``-prefixed columns are scratch
        variables.  Set to ``None`` to disable (e.g. during debugging).
        A scratch name listed in *columns* is removed too, unless
        ``drop_pattern=None``.

        Args:
            columns: Explicit list of columns to keep (in order).  A single
                string is one column name.
            spec: Path to a ``define.yaml`` file.
            dataset: Dataset name within the spec.
            drop_pattern: Regex for columns to auto-drop.

        Returns:
            Self: A fresh namespace continuing from the selected plan.

        Raises:
            DerivationError: When a name in *columns* is not in the frame
                (with a did-you-mean suggestion).

        Examples:
            Keep only spec columns::

                dm = (
                    raw_df.sdtm
                    .select(spec="specs/sdtm/define.yaml", dataset="DM")
                    .to_frame()
                )
        """
        schema = self._lazy.collect_schema()
        names = schema.names()

        if spec is None and columns is not None:
            columns = [columns] if isinstance(columns, str) else list(columns)
            require_columns("select(columns=...)", columns, names, where="the frame")

        # Step 1: drop scratch variables matching the pattern
        if drop_pattern is not None:
            pat = re.compile(drop_pattern)
            names = [c for c in names if not pat.search(c)]

        # Step 2: resolve explicit column list (spec takes priority over columns)
        col_list = columns
        type_map: dict[str, str] = {}
        if spec is not None:
            spec_path = Path(spec)
            col_list, type_map = self._spec_dataset_meta(spec_path, dataset)

        # Step 3: intersect with existing columns (preserving spec order)
        final_cols = names
        if col_list is not None:
            final_cols = [c for c in col_list if c in names]
            if spec is not None:
                missing = [c for c in col_list if c not in names]
                if missing:
                    warnings.warn(
                        f"select(spec=...): {len(missing)} spec-declared column(s) "
                        f"are absent from the frame and were skipped: {missing}",
                        stacklevel=2,
                    )
                computed = {node.name for node in getattr(self, "_lineage", [])}
                dropped = [c for c in names if c not in col_list and c in computed]
                if dropped:
                    warnings.warn(
                        f"select(spec=...): dropping computed column(s) that are "
                        f"not declared in the spec: {dropped}",
                        stacklevel=2,
                    )

        lf = self._lazy.select(final_cols)

        # Step 4: ADaM *DT and *DTM declared date/datetime are read from text.
        # SDTM and any *DTC stay text (SDTMIG 3.4 4.4); select never imputes.
        if type_map and self._VALIDATE_STANDARD == "adam":
            casts = []
            for col_name, spec_type in type_map.items():
                if col_name not in final_cols or col_name.upper().endswith("DTC"):
                    continue
                dtype = schema.get(col_name)
                raw = pl.col(col_name)
                if spec_type == "date" and isinstance(dtype, pl.Datetime):
                    casts.append(raw.cast(pl.Date))
                    continue
                if dtype != pl.String:
                    continue
                read = date_part(raw) if spec_type == "date" else datetime_part(raw)
                casts.append(
                    warn_on_collect(
                        read,
                        (raw.str.strip_chars().fill_null("") != "") & read.is_null(),
                        lambda n, values, c=col_name, t=spec_type: (
                            f"select(spec=): {n} value(s) of {c} are not a complete {t} and "
                            "become null; select never imputes, so use .date(impute=) for a "
                            f"SAP rule. Values: {values}"
                        ),
                        dtype=pl.Date if spec_type == "date" else pl.Datetime("us"),
                        shown=raw,
                    ).alias(col_name)
                )
            if casts:
                lf = lf.with_columns(casts)

        return self._with_lazy(lf)

    @staticmethod
    def _spec_dataset_meta(
        spec_path: Path, dataset: str | None
    ) -> tuple[list[str], dict[str, str]]:
        """Return ``(column_names, date_type_map)`` for *dataset* from a define.yaml."""
        ds = load_define_spec(spec_path).select(dataset)
        columns = [v.name for v in ds.variables]
        type_map = {v.name: v.type for v in ds.variables if v.type in ("date", "datetime")}
        return columns, type_map

    # ------------------------------------------------------------------ #
    # from_spec — registry-driven spec execution                           #
    # ------------------------------------------------------------------ #

    def from_spec(
        self,
        spec_path: str | Path,
        *,
        dataset: str | None = None,
        only: list[str] | None = None,
        omit: list[str] | None = None,
        strict: bool = True,
        overwrite: bool = False,
    ) -> Self:
        """Build a derivation pipeline from a YAML specification file.

        Reads either a ``define.yaml`` (top-level ``datasets`` list where
        each variable carries a ``derivation`` block) or a simplified
        single-dataset spec (top-level ``variables`` list).  Every
        ``algorithm:`` is resolved through the central spec registry
        (:mod:`fleet.core.spec_registry`), validated against its strict
        per-algorithm model, and executed via the matching namespace verb.

        A top-level ``ct:`` block opts the spec into controlled-terminology
        validation::

            ct:
              validate: true
              file: ct/cdisc_ct.yaml   # optional — loaded into the CT cache

        With ``validate: true`` every ``assign`` that has a codelist
        (``ct:``, or the variable's ``codelist:``) runs with
        ``validate_values=True``: out-of-codelist values emit the
        standard warning naming dataset, variable, and codelist.

        On an ADaM namespace with a pinned ADSL, a variable with no
        derivation and ``predecessor: ADSL.<its name>`` is joined from that
        ADSL first, when the frame does not hold it (``join_adsl``; ADR-0006).
        Without the pin, or with another predecessor, nothing is joined.

        A derivation block is the verb call: ``algorithm:`` is the verb
        name and the keys are its keyword arguments (ADR-0008).  An
        ``assign`` without ``ct:`` on a variable with ``codelist:`` checks
        its values against that codelist.

        Inside a study, a ``ct:`` ID resolves to the class of
        that ID in the study's generated ``codelists.py`` (found from the
        first ``study_config.yaml`` above the spec's folder), so a spec
        step checks the same terms as ``assign(..., ct=<class>)``; an ID
        the file lacks falls back to the CT loaded in
        :func:`fleet.get_validator`.  A ``codelists.py`` that disagrees
        with the study warns once per process (see
        :mod:`fleet.ct.study_codelists`).

        A define is replayed on the frame of its input.  So on the frame
        of an earlier chain, the lineage of that chain is continued only
        when the chain has the dataset name of the spec (an earlier
        ``from_spec`` of the same dataset, ``.adam("ADSL")``, ``.adsl``).
        If not, the frame is the source of a new dataset, and the records
        of the earlier chain are left out (ADR-0079).

        Args:
            spec_path: Path to the YAML specification file.
            dataset: Dataset to execute from a multi-dataset define.yaml
                (e.g. ``dataset="DM"``).  May be omitted when the file
                contains a single dataset.
            only: Optional allow-list — process only these variable names.
            omit: Optional deny-list — skip these variable names; useful to
                override a spec variable with custom inline logic.
                Mutually exclusive with *only*.
            strict: When ``True`` (default) an unknown ``algorithm:`` raises
                :class:`~fleet.core.exceptions.SpecError`.  Pass ``False``
                to restore the legacy warn-and-skip behaviour.
            overwrite: When ``True``, allow spec variables to overwrite
                columns that already exist in the frame.  By default an
                overwrite raises ``SpecError`` unless the derivation is a
                declared carry-through (its source column *is* the target).

        Returns:
            Self: A namespace pre-loaded with all spec-driven derivations;
                call ``.to_frame()`` to materialise.

        Raises:
            SpecError: On unknown algorithms (strict mode), invalid or
                misspelled derivation fields, column overwrites, unknown
                ``fleet_spec_version``, a ``merge`` block that does not
                give its variable, a name in *only* or *omit* that is not a
                spec variable, a *dataset* that a simplified spec does not
                describe, or any error raised while executing a variable or
                resolving its schema — always naming file, dataset, and
                variable.  A type error that the schema does not show (text
                minus text, text compared with a number) appears only at
                ``to_frame()``, with no spec context.
            ValueError: When both *only* and *omit* are given, or when
                *dataset* is required/unknown.

        Examples:
            Build and materialise the DM domain from a spec::

                dm = (
                    raw_df.sdtm
                    .from_spec("examples/cdiscpilot01/sdtm/define.yaml", dataset="DM")
                    .to_frame()
                )

            Keep an inline derivation for one variable::

                adsl = (
                    dm_df.adam
                    .from_spec("define.yaml", dataset="ADSL", omit=["TRTSDT"])
                    .to_frame()
                )
        """
        from fleet.core import spec_registry

        if only is not None and omit is not None:
            raise DerivationError(
                "Cannot specify both only= and omit= in from_spec(). "
                "Use only= to allow-list variables, or omit= to deny-list them."
            )

        path = Path(spec_path)
        spec = load_define_spec(path)
        _check_spec_version(spec, source=str(path))
        _import_derivations_module(spec, source=str(path), path=path)

        standard = self._VALIDATE_STANDARD
        if spec.datasets is None and dataset is not None:
            named = spec.domain or spec.dataset
            if named and str(named).upper() != dataset.upper():
                raise SpecError(
                    f"{path}: dataset={dataset!r} was asked, but this simplified spec "
                    f"describes {named}."
                )
        ds_name, raw_vars = _extract_spec_variables(spec, dataset)
        spec_names = [name for name, _, _ in raw_vars]
        for arg, names in (("only", only), ("omit", omit)):
            unknown = [n for n in names or [] if n not in spec_names]
            if unknown:
                raise SpecError(
                    f"{path} → dataset {ds_name}: {arg}= names "
                    f"{name_hints(unknown, spec_names)}, which is not a spec variable."
                )

        # Start clean: the CT state of one spec never reaches the next from_spec call.
        ns = copy.copy(self)
        ns._spec_ct_validate = None
        ns._spec_codelists = None
        ns._spec_ct_validator = None
        named_spec = spec.datasets is not None or spec.domain or spec.dataset
        if named_spec:
            # The frame of another dataset is the source of this one: its records
            # are not the lineage of this dataset (ADR-0079).
            from fleet.core.lineage import own_lineage

            ns = own_lineage(ns, ds_name, named_only=True)
        if named_spec and not getattr(ns, "_domain", None):
            ns._domain = ds_name

        # Spec-level CT config: `ct: {validate: true, file: <path>}`.  The file is
        # loaded into a validator of this spec only; the global one is unchanged.
        ct_file = spec.ct.file
        if ct_file:
            from fleet.ct.validator import CTValidator

            ct_path = Path(ct_file)
            if not ct_path.is_absolute():
                ct_path = path.parent / ct_path
            private = CTValidator()
            try:
                private.load_ct_file(ct_path)
            except Exception as err:
                raise SpecError(f"{path}: ct.file '{ct_file}' could not be loaded: {err}") from err
            ns._spec_ct_validator = private
        if spec.ct.enabled:
            ns._spec_ct_validate = True
        elif "enabled" in spec.ct.model_fields_set:
            # An explicit `ct: {validate: false}` switches the default CT check off.
            ns._spec_ct_validate = False

        # ct: IDs resolve to the study's codelists.py classes, as ct=<class> inline.
        if any(drv.get("ct") or codelist for _, drv, codelist in raw_vars):
            from fleet.ct.study_codelists import spec_codelists

            codelists = spec_codelists(path)
            if codelists:
                ns._spec_codelists = codelists
        # Row steps run after the variable they are anchored on (ADR-0034).
        all_names: list[str] = []
        row_steps: list[dict[str, Any]] = []
        if spec.datasets is not None:
            ds_entry = spec.select(dataset)
            all_names = [v.name for v in ds_entry.variables]
            row_steps = list(ds_entry.row_steps)
            _check_row_steps(row_steps, all_names, f"{path} → dataset {ds_name}")
        position = {n: i for i, n in enumerate(all_names)}

        # A variable with no derivation and `predecessor: ADSL.<its name>` comes from the
        # pinned ADSL, as the study run carries it (ADR-0006, LIN-F07).
        if spec.datasets is not None and hasattr(ns, "join_adsl"):
            ns = _join_adsl_predecessors(
                ns, spec.select(dataset).variables, only, omit, f"{path} → dataset {ds_name}"
            )

        def _flush(ns: Any, before: int) -> Any:
            while row_steps and position.get(row_steps[0].get("after"), -1) < before:
                ns = _run_row_step(ns, row_steps.pop(0), f"{path} → dataset {ds_name}")
            return ns

        # A frame callable runs one time per from_spec: a later block with the same
        # callable reads the columns it wrote (ADR-0054, LIN-F02).
        frame_callables: dict[str, str] = {}
        # A from_callable: block can come before the callable: block it names: the
        # function also changed a column that is earlier in the frame.  The check
        # waits until the callable ran.
        callable_blocks = {name for name, block, _ in raw_vars if block.get("callable")}
        ran_blocks: set[str] = set()
        waiting: list[tuple[str, str, str]] = []
        for var_name, drv, codelist in raw_vars:
            ns = _flush(ns, position.get(var_name, len(all_names)))
            if only is not None and var_name not in only:
                continue
            if omit is not None and var_name in omit:
                continue

            context = f"{path} → dataset {ds_name} → variable {var_name}"
            first = drv.get("from_callable")
            if first in callable_blocks and first not in ran_blocks:
                waiting.append((var_name, str(first), context))
                continue
            alg = drv.get("algorithm")
            algo = spec_registry.get_algorithm(standard, str(alg)) if alg else None
            if algo is None:
                from fleet.tools.migrate_spec import ALGORITHM_RENAMES

                if str(alg) in ALGORITHM_RENAMES:
                    suffix = (
                        f" '{alg}' is the pre-ADR-0008 spelling of '{ALGORITHM_RENAMES[str(alg)]}';"
                        " rewrite the file with `fleet migrate --spec <define.yaml> --write`."
                    )
                else:
                    hint = spec_registry.suggest_algorithm(standard, str(alg))
                    suffix = f" Did you mean '{hint}'?" if hint else ""
                    if spec_registry.is_sub_namespace_verb(standard, str(alg)):
                        suffix += (
                            " Sub-namespace verbs are inline only in this release; use "
                            "algorithm: derivation with callable:."
                        )
                if strict:
                    raise SpecError(
                        f"{context}: unknown algorithm '{alg}' for the {standard} "
                        f"spec path.{suffix} Pass strict=False to warn and skip instead."
                    )
                warnings.warn(
                    f"from_spec: skipping variable '{var_name}' — "
                    f"algorithm '{alg}' is not supported in spec-driven mode.{suffix}",
                    stacklevel=2,
                )
                continue

            if not algo.takes_target and algo.name != "merge":
                warnings.warn(
                    f"{context}: algorithm '{algo.name}' is a record step, not a variable "
                    "derivation. Use row_steps: for a record filter (ADR-0034).",
                    stacklevel=2,
                )
            if algo.name == "derivation" and drv.get("callable") in frame_callables:
                drv = {
                    **{k: v for k, v in drv.items() if k != "callable"},
                    "from_callable": frame_callables[drv["callable"]],
                }
            try:
                drv = spec_registry.with_codelist(standard, drv, codelist)
                model = spec_registry.model_for(standard, algo.name)
                var = model.model_validate({**drv, "target": var_name})
            except Exception as err:
                from fleet.tools.migrate_spec import migrate_hint

                raise SpecError(f"{context}: {err}{migrate_hint(drv)}") from err

            columns = ns._lazy.collect_schema().names()

            if (
                algo.takes_target
                and algo.overwrite_guard
                and not overwrite
                and var.target in columns
                and not spec_registry.is_identity_copy(var)
                and not getattr(var, "from_callable", None)
            ):
                raise SpecError(
                    f"{context}: would overwrite the existing column "
                    f"'{var.target}'. Pass overwrite=True to allow spec "
                    f"overwrites, or omit=[{var.target!r}] to keep the "
                    f"inline derivation."
                )

            try:
                ns = spec_registry.execute_variable(ns, var)
                ns._lazy.collect_schema()
            except SpecError:
                raise
            except Exception as err:
                raise SpecError(f"{context}: {type(err).__name__}: {err}") from err
            ran_blocks.add(var_name)
            if algo.name == "derivation" and getattr(var, "callable", None):
                if spec_registry.is_frame_callable(var.callable):
                    frame_callables[var.callable] = var_name
            if algo.name == "merge" and var_name not in ns._lazy.collect_schema().names():
                raise SpecError(
                    f"{context}: the merge block does not give the column '{var_name}'. "
                    f"Add it to keep:, or check that dataset '{drv.get('dataset')}' has it."
                )

        columns = ns._lazy.collect_schema().names()
        for var_name, first, context in waiting:
            if first not in ran_blocks:
                raise SpecError(
                    f"{context}: from_callable: {first!r} names a callable: block that "
                    f"did not run. Run {first} in the same from_spec."
                )
            if var_name not in columns:
                raise SpecError(
                    f"{context}: from_callable: the callable of {first} does not write "
                    f"{var_name}. Add {var_name} to its targets, or give {var_name} its "
                    "own derivation."
                )
        ns = _flush(ns, len(all_names) + 1)
        if spec.datasets is not None:
            ns = copy.copy(ns)
            ns._spec_source = (spec, ds_name)
        return ns

    # ------------------------------------------------------------------ #
    # to_spec_yaml — round-trip: pipeline lineage → define.yaml            #
    # ------------------------------------------------------------------ #

    def to_spec_yaml(
        self,
        *,
        dataset: str | None = None,
        path: str | Path | None = None,
        predecessor: str | tuple[str, pl.DataFrame | pl.LazyFrame] | None = None,
    ) -> str:
        """Serialise the pipeline's lineage into a define.yaml spec.

        The natural prototype-then-freeze workflow: build the dataset
        inline, then emit the equivalent ``derivation:`` blocks instead
        of retyping them.  Variables are emitted in frame column order:
        derived variables carry their ``derivation:`` block (last
        derivation wins when a target was re-derived); CDISC-named
        carry-through columns are listed as metadata-only entries; raw
        columns that violate the CDISC name pattern are skipped.  Verbs
        covered by the spec registry emit real blocks; verbs that are
        not spec-expressible (or whose arguments cannot be serialised,
        e.g. inline Polars expressions) emit an ``algorithm: derivation``
        stub with a ``callable:`` placeholder and a ``# TODO`` comment carrying the verb name and
        sources, and a warning names them (``merge`` from an inline
        frame is one).  A column that a verb added with no lineage node
        also gets a stub.  A column that
        ``join_adsl`` carried from a pin is written with no derivation, as
        ``origin: Predecessor`` of the pinned dataset, which goes to the
        dataset ``inputs:`` (ADR-0006); a ``study_day`` on a ``*DY`` target
        whose reference date is a column of the frame is written as
        ``algorithm: duration`` (ADR-0008).  Auto-generated
        by-product columns (e.g. ``--DTF`` imputation flags) are listed
        without a derivation.

        A verb that removes or adds rows (``whereclauses``, ``nodup`` with
        ``keep=``, ``derive_param``) goes to the dataset key
        ``row_steps:``, in pipeline order, each step anchored ``after:``
        the variable it follows (ADR-0034).  A step a define.yaml cannot
        hold is written as ``algorithm: TODO`` and ``from_spec`` refuses
        it until it is edited.

        A chain on the frame of an earlier chain writes the variables of
        the earlier chain too: the lineage follows the frame (ADR-0079).
        The file then replays on the frame of the first chain.  A column
        that native Polars added or changed between two chains gets a
        TODO stub.  The records of another dataset are not written: those
        of the frame given or pinned as ``predecessor=``, and those up to
        the last earlier chain that has another dataset name than
        *dataset*.  A method of an earlier chain for a column that the
        predecessor holds too gives a warning: Fleet could not tie the
        predecessor frame to that chain.

        The output validates against Fleet's define-spec JSON schema;
        study-level fields are placeholders to review before use.

        Args:
            dataset: Dataset name for the emitted spec.  Defaults to the
                pipeline's domain context (set by ``assign("DOMAIN",
                ...)``), then to the dataset name of an earlier chain on
                the same frame, then to ``"DATASET"``.
            path: Optional file path — when given, the YAML is also
                written there (parent directories are created).
            predecessor: Name of the upstream dataset this ADaM pipeline
                was built from (e.g. ``"DM"``).  When given, variables
                carried through unchanged — metadata-only entries and
                pure ``algorithm: assign`` copies of CDISC-named columns
                — are emitted with ``origin: Predecessor`` and
                ``predecessor: '<DATASET>.<SOURCE>'``.  The emitted YAML
                stays the explicit, reviewable source of truth; Fleet
                never infers Predecessor at Define-XML generation time.
                Only a column present at the start of the chain can be a
                Predecessor: a column a verb added (for example
                ``merge()``) gets a TODO stub and the warning.
                Fleet checks that the predecessor holds each column: it
                reads the columns of the pin of that name, or of the frame
                given as ``predecessor=("DM", dm)``.  A column that the
                predecessor does not hold and that no chain derived (one
                added in native Polars after ``to_frame()``) gets a TODO
                stub that names ``.resume()``.  With no pin and no frame,
                Fleet cannot check, so the call raises (LIN-F04, ADR-0077).
                ADaM pipelines only.

        Returns:
            str: The define.yaml document.

        Raises:
            VerbUsageError: When *dataset* is not a valid dataset name, or
                when *predecessor* names a dataset that is not pinned and
                no frame is given.

        Examples:
            Freeze an inline DM prototype to a spec::

                ns = (
                    raw_df.sdtm
                    .assign("DOMAIN", value="DM")
                    .assign("USUBJID", source="subject_id")
                )
                yaml_text = ns.to_spec_yaml(dataset="DM", path="specs/define_dm.yaml")
                dm = raw_df.sdtm.from_spec("specs/define_dm.yaml", dataset="DM").to_frame()

            Freeze an ADSL prototype, labelling DM carry-throughs.  Give the
            DM frame (or pin DM), so that Fleet checks each column::

                adsl_ns.to_spec_yaml(dataset="ADSL", predecessor=("DM", dm))
        """
        from fleet.core import spec_registry
        from fleet.core.lineage import (
            NATIVE_VERB,
            dataset_name,
            latest_lineage_of,
            lineage_of,
            own_lineage,
            pin_lineage_of,
            root_columns,
        )
        from fleet.validation.run_setup import DEFAULT_IG_VERSIONS

        standard = self._VALIDATE_STANDARD
        # A chain with no name of its own continues the dataset of an earlier chain.
        known_name = dataset or dataset_name(self)
        ds_name = (known_name or "DATASET").upper()
        if not re.match(r"^[A-Z_][A-Z0-9_]{0,7}$", ds_name):
            raise VerbUsageError(
                f"to_spec_yaml(): dataset {dataset!r} is not a valid dataset name "
                "(expected e.g. 'AE' or 'ADSL'). Give the file path as path=."
            )

        pred_frame: pl.DataFrame | pl.LazyFrame | None = None
        if isinstance(predecessor, tuple):
            predecessor, pred_frame = predecessor
        pred_ds = predecessor.upper() if predecessor else None
        pred_cols: set[str] | None = None
        if pred_ds:
            if standard != "adam":
                raise DerivationError(
                    "to_spec_yaml(predecessor=...) applies to ADaM pipelines only — "
                    "SDTM variables built from raw data are Collected/Derived, not "
                    "Predecessor."
                )
            if not re.match(r"^[A-Z_][A-Z0-9_]{0,7}$", pred_ds):
                raise DerivationError(
                    f"to_spec_yaml(): predecessor {predecessor!r} is not a valid "
                    "dataset name (expected e.g. 'DM' or 'ADSL')."
                )
            pinned = getattr(self, "_pinned", {})
            if pred_frame is not None:
                pred_cols = set(pred_frame.collect_schema().names())
            elif pred_ds in pinned:
                pred_cols = set(pinned[pred_ds][0].columns)
            else:
                raise VerbUsageError(
                    f"to_spec_yaml(predecessor={pred_ds!r}): {pred_ds} is not pinned, so "
                    f"Fleet cannot check that {pred_ds} holds each column it would name "
                    f"as a Predecessor. Pin it (.pin({pred_ds!r}, frame)) or pass "
                    f"predecessor=({pred_ds!r}, frame)."
                )

        try:
            schema = self._lazy.collect_schema()
        except _MISSING_COLUMN_ERRORS as err:
            raise self._enrich_collect_error(err) from err
        # The lineage follows the frame, so a chain on the frame of another dataset
        # starts with the records of that dataset: they are not written (ADR-0079).
        pred_held = pred_frame
        if pred_held is None and pred_ds:
            pred_held = getattr(self, "_pinned", {}).get(pred_ds, (None,))[0]
        own = own_lineage(self, known_name, pred_held)
        derived = {n.name: n for n in latest_lineage_of(own)}
        name_pattern = re.compile(r"^[A-Z_][A-Z0-9_]{0,7}$")
        # The columns at the start of the first chain: only they can be a carry-through
        # or a Predecessor; a column a verb added with no lineage node is a stub.
        root_cols = root_columns(own)
        hazards = _spec_order_hazards(
            lineage_of(own), root_cols or frozenset(), _row_step_reads(own)
        )

        # join_adsl() records a carry_forward pin read and no node: the column is
        # a Predecessor of the pinned dataset, which becomes an input (LIN-F07).
        carried = {
            dep.target_col: dep
            for dep in pin_lineage_of(own)
            if dep.relationship == "carry_forward" and dep.source_cols
        }
        inputs: list[str] = []
        entries: list[tuple[dict[str, Any], str | None]] = []
        frozen_codelists: dict[str, dict | None] = getattr(self, "_frozen_codelists", {})
        codelists: dict[str, dict] = {}
        ct_todos: list[str] = []
        # One frame function writes several columns: callable: goes on the first one
        # it declares.  Lineage holds the declared targets before the other columns
        # the function changed (ADR-0054, LIN-F02).
        first_target: dict[str, str] = {}
        for lin_node in lineage_of(own):
            shared = (lin_node.spec or {}).get("callable")
            if shared and derived.get(lin_node.name) is lin_node and lin_node.name not in hazards:
                first_target.setdefault(shared, lin_node.name)
        for col in schema.names():
            node = derived.get(col)
            if node is None and not name_pattern.match(col):
                continue  # raw scratch column — not part of the dataset spec
            entry: dict[str, Any] = {
                "name": col,
                "label": col,
                "type": _dtype_to_spec_type(schema.get(col)),
            }
            comment: str | None = None
            if node is None and col in carried:
                dep = carried[col]
                entry["origin"] = "Predecessor"
                entry["predecessor"] = f"{dep.source_domain}.{dep.source_cols[0]}"
                if dep.source_domain not in inputs:
                    inputs.append(dep.source_domain)
            elif node is None and root_cols is not None and col not in root_cols:
                comment = (
                    f"TODO: column {col} was added by a verb that records no lineage "
                    "— replace this stub with a registered "
                    "derivation (algorithm: derivation, callable: <name>)."
                )
                entry["derivation"] = {"algorithm": "derivation", "callable": f"TODO_{col}"}
            elif node is not None and node.verb == NATIVE_VERB:
                comment = (
                    f"TODO: column {col} was added or changed in native Polars between two "
                    "chains, so Fleet has no method for it — replace this stub with a "
                    "registered derivation (algorithm: derivation, callable: <name>)."
                )
                entry["derivation"] = {"algorithm": "derivation", "callable": f"TODO_{col}"}
            elif node is not None and col in hazards:
                comment = (
                    f"TODO: {hazards[col]}, so a block run in order gives another value "
                    "than the inline chain — write the derivation of the value the "
                    "dataset holds (algorithm: derivation, callable: <name>)."
                )
                entry["derivation"] = {"algorithm": "derivation", "callable": f"TODO_{col}"}
            elif node is not None:
                status, block, meta = spec_registry.derivation_from_lineage(standard, node)
                if meta.get("label"):
                    entry["label"] = str(meta["label"])[:40]
                if meta.get("origin"):
                    entry["origin"] = meta["origin"]
                if meta.get("evaluator"):
                    entry["evaluator"] = meta["evaluator"]
                if status == "ok":
                    # A pure copy of a CDISC-named upstream column is a
                    # Predecessor in Define-XML terms; an explicit origin
                    # captured from the verb call wins.
                    source = str(block.get("source") or col) if block else col
                    if (
                        pred_ds
                        and "origin" not in entry
                        and block
                        and block.get("algorithm") == "assign"
                        and block.get("value") is None
                        and not block.get("ct")
                        and name_pattern.match(source)
                        and (root_cols is None or source in root_cols)
                        and (pred_cols is None or source in pred_cols)
                    ):
                        entry["origin"] = "Predecessor"
                        entry["predecessor"] = f"{pred_ds}.{source}"
                    ct_ref = block.get("ct") if block else None
                    if ct_ref in frozen_codelists:
                        if frozen_codelists[ct_ref] is None:
                            ct_todos.append(f"{col} ({ct_ref})")
                        else:
                            entry["codelist"] = ct_ref
                            codelists[ct_ref] = frozen_codelists[ct_ref]
                    shared = block.get("callable") if block else None
                    if shared and first_target.get(shared, col) != col:
                        # One frame function writes several targets: it runs one time
                        # (ADR-0054, LIN-F02).
                        block = {"algorithm": "derivation", "from_callable": first_target[shared]}
                    entry["derivation"] = block
                elif status == "stub" and node.verb == "study_day":
                    block, comment = _study_day_block(node, schema.names())
                    if block is None:
                        srcs = ", ".join(node.sources) if node.sources else "none"
                        comment = comment or (
                            f"TODO: verb 'study_day' (sources: {srcs}) is not "
                            "spec-expressible — replace this stub with a registered "
                            "derivation (algorithm: derivation, callable: <name>)."
                        )
                        block = {"algorithm": "derivation", "callable": f"TODO_{col}"}
                    entry["derivation"] = block
                elif status == "stub":
                    srcs = ", ".join(node.sources) if node.sources else "none"
                    comment = (
                        f"TODO: verb '{node.verb}' (sources: {srcs}) is not spec-expressible "
                        f"— replace this stub with a registered derivation "
                        f"(algorithm: derivation, callable: <name>)."
                    )
                    entry["derivation"] = {
                        "algorithm": "derivation",
                        "callable": f"TODO_{col}",
                    }
                # status == "byproduct": metadata-only (auto-generated column).
            elif pred_ds and (pred_cols is None or col in pred_cols):
                # Metadata-only carry-through — flowed in untouched.
                entry["origin"] = "Predecessor"
                entry["predecessor"] = f"{pred_ds}.{col}"
            elif pred_ds:
                comment = (
                    f"TODO: {col} is not a column of {pred_ds}. Give its derivation. If an "
                    "earlier chain derived it, a Polars step after to_frame() lost the "
                    "lineage: start this chain with .resume(<the earlier chain>)."
                )
                entry["derivation"] = {"algorithm": "derivation", "callable": f"TODO_{col}"}
            entries.append((entry, comment))

        if not entries:
            raise DerivationError(
                "to_spec_yaml(): nothing to serialise — the frame has no derived "
                "variables and no CDISC-named columns."
            )

        if hazards:
            warnings.warn(
                "to_spec_yaml: the spec cannot give the inline values of "
                + "; ".join(f"{name} ({why})" for name, why in hazards.items())
                + ". Their blocks are TODO stubs.",
                stacklevel=2,
            )
        # from_spec runs the blocks in frame order: a block that reads a variable a
        # later block creates reads it before that block runs.
        position = {entry["name"]: i for i, (entry, _) in enumerate(entries)}
        # A from_callable: column gets its value when the callable: block runs.
        for entry, _ in entries:
            first = (entry.get("derivation") or {}).get("from_callable")
            if first in position:
                position[entry["name"]] = max(position[entry["name"]], position[first])
        late = [
            f"{name} reads {src}"
            for name, node in derived.items()
            if name in position
            for src in node.sources
            if src != name and src in derived and position.get(src, -1) > position[name]
        ]
        if late:
            warnings.warn(
                f"to_spec_yaml: {'; '.join(late)}, which a later block of the spec "
                "creates. from_spec runs the blocks in this order, so check the values.",
                stacklevel=2,
            )

        # A method of an earlier chain, for a column that the predecessor holds too:
        # the earlier chain can be the predecessor itself, on a frame that Fleet
        # cannot tie to it (a copy, a file that was read again; ADR-0079).
        earlier = getattr(own, "_carried", None)
        if earlier is not None and pred_cols is not None:
            carried_ids = {id(n) for n in earlier.nodes}
            unsure = [
                entry["name"]
                for entry, _ in entries
                if "derivation" in entry
                and "predecessor" not in entry
                and entry["name"] in pred_cols
                and id(derived.get(entry["name"])) in carried_ids
            ]
            if unsure:
                warnings.warn(
                    f"to_spec_yaml: {', '.join(unsure)} got the method of an earlier chain, "
                    f"and {pred_ds} holds the same column(s). If the earlier chain built "
                    f"{pred_ds}, give the frame that its to_frame() returned as "
                    f"predecessor=({pred_ds!r}, frame): Fleet then writes origin: Predecessor.",
                    stacklevel=2,
                )

        stubs = [entry["name"] for entry, comment in entries if comment]
        if stubs:
            warnings.warn(
                f"to_spec_yaml: {len(stubs)} variable(s) are TODO stubs "
                f"({', '.join(stubs)}): from_spec fails on them until you replace each "
                "callable: TODO_<name> with a registered @derivation, and Define-XML has "
                "no method text for them.",
                stacklevel=2,
            )

        var_names = [e["name"] for e, _ in entries]
        keys = [k for k in ("STUDYID", "USUBJID") if k in var_names] or var_names[:1]
        row_steps = _freeze_row_steps(own, var_names)
        todo_steps = [st["verb"] for st in row_steps if st["algorithm"] == "TODO"]
        if todo_steps:
            warnings.warn(
                f"to_spec_yaml: {len(todo_steps)} row step(s) cannot be written "
                f"({', '.join(todo_steps)}): from_spec fails on algorithm: TODO in "
                "row_steps until you replace each one (ADR-0034).",
                stacklevel=2,
            )

        study = {
            "id": "STUDY",
            "name": "STUDY",
            "description": (
                "Generated by Fleet to_spec_yaml() — replace with the study description."
            ),
            "protocol_name": "STUDY",
            "originator": "Fleet",
            "standard": "SDTMIG" if standard == "sdtm" else "ADAMIG",
            "standard_version": DEFAULT_IG_VERSIONS[standard],
        }
        head = {"fleet_spec_version": SUPPORTED_SPEC_VERSION, "study": study}
        if codelists:
            head["codelists"] = list(codelists.values())
        ds_head: dict[str, Any] = {
            "name": ds_name,
            "label": ds_name,
            "structure": "One record per observation (review)",
            "keys": keys,
        }
        if inputs and pred_ds and pred_ds not in inputs:
            inputs.insert(0, pred_ds)  # a study run reads its rows from the first input
        if inputs:
            ds_head["inputs"] = [{"name": name, "type": "dataset"} for name in inputs]
        if row_steps:
            ds_head["row_steps"] = row_steps

        lines: list[str] = [
            "# Generated by Fleet to_spec_yaml() — review study fields, labels, keys,",
            "# and TODO stubs before use.",
        ]
        if todo_steps:
            lines.append(
                "# TODO: row_steps holds algorithm: TODO for "
                f"{', '.join(todo_steps)} — write each step before from_spec runs."
            )
        if inputs and inputs[0] != pred_ds:
            lines.append(
                f"# TODO: inputs: names the pinned {', '.join(inputs)}; put the dataset of "
                "the rows first (a study run reads its rows from the first input)."
            )
        if ct_todos:
            lines.append(
                f"# TODO: no codelist terms were known for {', '.join(ct_todos)}; add a "
                "codelists: entry and a codelist: key, or Define-XML has no CodeListRef."
            )
        lines += [
            yaml.safe_dump(head, sort_keys=False, allow_unicode=True).rstrip(),
            "datasets:",
            _indent_yaml(yaml.safe_dump([ds_head], sort_keys=False, allow_unicode=True), 2),
            "    variables:",
        ]
        for entry, comment in entries:
            block_text = _indent_yaml(
                yaml.safe_dump([entry], sort_keys=False, allow_unicode=True), 6
            )
            if comment:
                block_lines: list[str] = []
                for ln in block_text.splitlines():
                    if ln.strip().startswith("derivation:"):
                        pad = ln[: len(ln) - len(ln.lstrip())]
                        block_lines.append(f"{pad}# {comment}")
                    block_lines.append(ln)
                block_text = "\n".join(block_lines)
            lines.append(block_text)

        text = "\n".join(lines) + "\n"
        if path is not None:
            dest = Path(path)
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_text(text, encoding="utf-8")
        return text

    # ------------------------------------------------------------------ #
    # nodup — detect and optionally remove duplicates                      #
    # ------------------------------------------------------------------ #

    @property
    def last_nodup_report(self) -> pl.DataFrame | None:
        """Duplicate rows found by the most recent ``nodup()`` call.

        A ``pl.DataFrame`` containing every row that participated in a
        duplicate key group (empty frame when no duplicates were found),
        or ``None`` when ``nodup()`` has not run on this chain.  Makes
        report-only audits programmatically reachable::

            ns = df.sdtm.nodup(subset=["USUBJID", "AESEQ"])
            dups = ns.last_nodup_report
            assert dups is not None and dups.height == 0
        """
        return getattr(self, "_nodup_report", None)

    def nodup(
        self,
        *,
        subset: str | list[str],
        order_by: str | list[str] | None = None,
        keep: Literal["first", "last"] | None = None,
        descending: bool | list[bool] = False,
    ) -> Self:
        """Detect duplicate rows and optionally deduplicate after sorting.

        Materialises the pipeline, logs duplicate diagnostics through the
        ``"fleet"`` logger (stdout by default — see :mod:`fleet.core.log`),
        and optionally removes duplicates.  When ``keep`` is ``None``
        (default) the verb operates in report-only mode — duplicates are
        reported but the frame is returned unchanged, making it safe to
        insert anywhere in a pipeline for auditing purposes.  The
        duplicate rows are also attached to the returned namespace and
        retrievable via :attr:`last_nodup_report`.

        Args:
            subset: Column(s) that define the uniqueness key.
            order_by: Column(s) to sort by before deduplication.  Required
                when ``keep`` is not ``None``.
            keep: Which duplicate to retain after sorting:
                ``"first"``, ``"last"``, or ``None`` (report only, no removal).
            descending: Sort direction(s) for *order_by*.  A single ``bool``
                applies to all columns; a list must match *order_by* length.
                A missing value is the lowest value, as SAS: it sorts
                first when ascending and last when descending.  Records
                that tie on *order_by* keep their input order, as PROC SORT
                EQUALS, so ``keep="last"`` takes the last input record of a
                tie.

        Returns:
            Self: A fresh namespace wrapping the (optionally deduplicated)
                frame, carrying the duplicates in ``last_nodup_report``;
                call ``.to_frame()`` to materialise.  With *keep*, the rows
                are always sorted by *subset*, then *order_by*, as PROC SORT
                NODUPKEY, also when no duplicate exists.

        Raises:
            DerivationError: If ``keep`` is set but ``order_by`` is not
                provided, ``keep`` is not one of the accepted values, or a
                column of *subset* or *order_by* is not in the frame.

        References:
            SAS PROC SORT with EQUALS and NODUPKEY; ADR-0023 for the place
            of a missing value.

        Examples:
            Report-only mode (audit duplicates without removing)::

                ae = (
                    raw_df.sdtm
                    .assign("USUBJID", source="subject_id")
                    .nodup(subset=["USUBJID", "AEDECOD", "AESTDTC"])
                    .to_frame()
                )

            Sort and deduplicate (keep latest record)::

                adae = (
                    ae_df.adam.occds
                    .nodup(
                        subset=["USUBJID", "AEDECOD"],
                        order_by=["ASTDT", "ASEQ"],
                        keep="first",
                        descending=True,
                    )
                    .to_frame()
                )
        """
        if keep is not None and order_by is None:
            raise DerivationError("order_by is required when keep is set.")
        if keep is not None and keep not in ("first", "last"):
            raise DerivationError(f"keep must be 'first', 'last', or None — got {keep!r}.")
        subset = [subset] if isinstance(subset, str) else list(subset)
        if isinstance(order_by, str):
            order_by = [order_by]
        self._require_columns("nodup(subset=...)", subset)
        if order_by:
            self._require_columns("nodup(order_by=...)", order_by)
        if keep is not None and isinstance(descending, list) and len(descending) != len(order_by):
            raise DerivationError(
                f"nodup(): descending needs one value for each order_by column: "
                f"{len(order_by)} order_by column(s) {order_by}, {len(descending)} value(s) "
                f"{descending}. Or give one bool for all."
            )

        fleet_log.ensure_default_handler()
        df = self._collect_checked()
        if keep is not None:
            # As PROC SORT NODUPKEY: always sort by the key, then order_by, so the
            # row order does not depend on whether a duplicate exists.  A missing
            # value is lowest, as SAS (ADR-0023); ties keep input order.
            flags = (
                list(descending) if isinstance(descending, list) else [descending] * len(order_by)
            )
            all_flags = [False] * len(subset) + flags
            df = df.sort(
                [*subset, *order_by],
                descending=all_flags,
                nulls_last=all_flags,
                maintain_order=True,
            )

        # Detect duplicates
        dup_mask = df.select(pl.struct(subset).is_duplicated()).to_series()
        n_dup = dup_mask.sum()
        dup_rows = df.filter(dup_mask)

        if n_dup == 0:
            logger.info("[NODUP] No duplicates found (subset: %s)", ", ".join(subset))
            new = self._materialise_then(df)
            new._nodup_report = dup_rows
            return self._record_nodup(new, subset, order_by, keep, descending)

        # Summarise duplicate groups
        dup_groups = (
            dup_rows.group_by(subset, maintain_order=True)
            .agg(pl.len().alias("__count"))
            .sort("__count", descending=True, maintain_order=True)
        )
        n_groups = len(dup_groups)

        logger.info(
            "[NODUP] %d duplicate rows across %d key group(s) (subset: %s)",
            n_dup,
            n_groups,
            ", ".join(subset),
        )
        # Show top offending groups (up to 5)
        top = dup_groups.head(5)
        logger.info("[NODUP] Top offenders:")
        for row in top.iter_rows(named=True):
            count = row.pop("__count")
            key_str = ", ".join(f"{k}={v}" for k, v in row.items())
            logger.info("  %s  (%d rows)", key_str, count)

        # Report-only mode
        if keep is None:
            logger.info("[NODUP] Action: report only (keep=None)")
            new = self._materialise_then(df)
            new._nodup_report = dup_rows
            return new

        # Deduplicate the sorted frame.
        df = df.unique(subset=subset, keep=keep, maintain_order=True)

        logger.info(
            "[NODUP] Action: keeping '%s' after sorting by %s (descending=%s)",
            keep,
            order_by,
            descending,
        )
        logger.info("[NODUP] Result: %d rows (removed %d)", len(df), n_dup - n_groups)
        new = self._materialise_then(df)
        new._nodup_report = dup_rows
        return self._record_nodup(new, subset, order_by, keep, descending)

    @staticmethod
    def _record_nodup(
        new: Any,
        subset: list[str],
        order_by: list[str] | None,
        keep: str | None,
        descending: bool | list[bool],
    ) -> Any:
        """Record a removing ``nodup`` call as a row step (ADR-0034)."""
        if keep is None:
            return new
        from fleet.core.lineage import record_row_step

        params: dict[str, Any] = {"subset": subset, "order_by": order_by, "keep": keep}
        if descending:
            params["descending"] = descending
        return record_row_step(new, "nodup", params)
