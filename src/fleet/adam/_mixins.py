"""
Shared ADaM namespace verbs — mixin classes.

Architecture
------------
Fleet registers ``df.adam`` on every Polars DataFrame; sub-structures are
accessed as properties: ``df.adam.adsl``, ``df.adam.occds``, ``df.adam.onco``,
etc.  Each sub-namespace is its own class, but many verbs are **identical**
across domains (``source``, ``derivation``, ``case_when``, …).

This module provides **mixin classes** that consolidate the shared logic so
that each namespace class only defines its domain-specific methods.

Adding or removing a shared verb
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
1. **To add** a new shared verb: add the method to
   ``SharedADaMVerbsMixin`` below.  Every namespace class that inherits
   from the mixin gets the verb automatically — no per-class edits needed.

2. **To remove** a shared verb from a *specific* namespace: override it in
   that class's body and raise ``NotImplementedError``, or refactor the
   verb into a *separate* mixin that is only inherited by the classes that
   need it.

3. **To extend** a shared verb in one namespace: override the method and
   call ``super().method_name(...)`` if you need the base logic::

       class ADSLNamespace(SharedADaMVerbsMixin):
           def derivation(self, target, *, expression):
               # extra ADSL-specific validation
               ...
               return super().derivation(target, expression=expression)

Controlling verb visibility per namespace
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~
Every namespace class declares which mixin(s) it inherits from.  That
single inheritance list is the **authoritative control** over which
shared verbs appear on that namespace:

    class OCCDSNamespace(SharedADaMVerbsMixin):  # ← gets all shared verbs
        ...

    class OncoNamespace(SharedADaMVerbsMixin):   # ← same mixin, same verbs
        ...

If a future group of verbs only makes sense for some namespaces, factor
them into a **separate** mixin (e.g. ``DateDerivationMixin``) and inherit
selectively::

    class ADSLNamespace(SharedADaMVerbsMixin, DateDerivationMixin):
        ...

    class OncoNamespace(SharedADaMVerbsMixin):  # no date verbs
        ...

Cross-module mixins
~~~~~~~~~~~~~~~~~~~~
``FlagCriterionMixin`` (now defined in :mod:`fleet.core._flag_mixin`,
re-exported here for backward compatibility) provides ``flag()`` and
``criterion()`` to both ADaM namespaces (via ``SharedADaMVerbsMixin``
inheritance) **and** the SDTM namespace.  Any namespace that exposes
``_chain()`` / ``_with_lazy()`` / ``_materialise_then()`` can inherit it.

Return types & IDE support
~~~~~~~~~~~~~~~~~~~~~~~~~~~
All shared methods use ``typing.Self`` as their return type.  IDEs resolve
``Self`` to the concrete class at each call-site — so
``df.adam.adsl.source(...)`` auto-completes to ``ADSLNamespace`` methods,
and ``df.adam.onco.source(...)`` auto-completes to ``OncoNamespace``
methods.  No ``if TYPE_CHECKING`` stubs or protocol tricks are needed.
"""

from __future__ import annotations

import copy
import difflib
import warnings
from typing import TYPE_CHECKING, Any, Self, TypeVar

import polars as pl

from fleet.core._flag_mixin import FlagCriterionMixin
from fleet.core._pin_mixin import PinMixin
from fleet.core._verb_mixin import SharedVerbsMixin
from fleet.core.exceptions import DerivationError
from fleet.core.joins import (
    refuse_key_types,
    refuse_repeated_keys,
    refuse_shared_columns,
    require_columns,
    require_frames,
)
from fleet.core.lineage import adopt_lineage

if TYPE_CHECKING:
    from fleet.adam.namespace import AdamNamespace

#: What to do when an aggregation target is already a pipeline column.
_CLASH_HINT = "Drop the column from the pipeline first, or choose another target name."

#: The ``impute=`` values of ``date()``.
_IMPUTE_CHOICES = ("first", "mid", "last", "none")


def _refuse_impute(verb: str, impute: object, *, hint: str = "") -> None:
    """Raise ``DerivationError`` naming the choices when *impute* is not one of them."""
    if impute in _IMPUTE_CHOICES:
        return
    close = difflib.get_close_matches(str(impute), _IMPUTE_CHOICES, n=1)
    raise DerivationError(
        f"{verb}: impute={impute!r} is not supported. "
        + (f"Did you mean {close[0]!r}? " if close else "")
        + f"Choose one of {list(_IMPUTE_CHOICES)}{hint}."
    )


def _value_kind(value: Any) -> str:
    """The kind of a recode value: ``bool``, ``int``, ``float``, ``str`` or its type name."""
    for kind in (bool, int, float, str):
        if isinstance(value, kind):
            return kind.__name__
    return type(value).__name__


_SubNS = TypeVar("_SubNS", bound="SharedADaMVerbsMixin")


class SharedADaMVerbsMixin(SharedVerbsMixin, PinMixin, FlagCriterionMixin):
    """Base mixin providing the shared verbs and chaining infrastructure.

    Inherits algorithmic and infrastructure verbs from ``SharedVerbsMixin``
    (derivation, duration, study_day, seq, validate, select, inspect,
    explain, to_frame, to_dataset_json, write_parquet, _chain,
    _materialise_then).

    Concrete namespace classes inherit from this mixin.  The ``_chain``
    and ``_materialise_then`` helpers use ``copy.copy(self)`` so the
    returned instance stays the correct sub-type for continued chaining.

    Required instance attribute
    ~~~~~~~~~~~~~~~~~~~~~~~~~~~
    ``_lazy: pl.LazyFrame``  — set by ``__init__``.
    """

    _lazy: pl.LazyFrame

    _FK_RULES: dict[str, dict[str, str]] = {
        "USUBJID": {"pin": "ADSL", "ref_col": "USUBJID"},
    }

    # -- SharedVerbsMixin configuration for ADaM --
    _STUDY_DAY_REF_COL: str = "TRTSDT"
    _STUDY_DAY_REF_PIN: str = "ADSL"
    _SEQ_DEFAULT_GROUPS: list[str] = ["USUBJID"]
    _VALIDATE_STANDARD = "adam"

    # ------------------------------------------------------------------ #
    # Lifecycle                                                            #
    # ------------------------------------------------------------------ #

    def __init__(self, df: pl.DataFrame | pl.LazyFrame) -> None:
        self._lazy = df.lazy()
        self._root_lazy = self._lazy  # the start of the chain, for to_spec_yaml()
        self._domain: str | None = None
        self._pinned: dict[str, tuple[pl.DataFrame, list[str]]] = {}
        self._pin_lineage: list = []
        self._pending_fk_checks: list[tuple[str, str, str, str]] = []
        adopt_lineage(self, df)  # a frame of to_frame() carries its lineage (ADR-0079)

    def _sub_namespace(self, cls: type[_SubNS]) -> _SubNS:
        """Hand the whole instance state over to another namespace class.

        The lazy plan is passed through unchanged (no materialisation).
        Every instance attribute carries over (pins, lineage, row steps,
        pending checks, and the last comparison, validation and nodup
        reports), with lists and dicts copied so the two do not share
        them.  A namespace that sets its own domain (ADSL) keeps it.
        """
        new = cls(self._lazy)
        own_domain = getattr(new, "_domain", None)
        for name, value in vars(self).items():
            if isinstance(value, list | dict):
                value = copy.copy(value)
            setattr(new, name, value)
        if own_domain is not None:
            new._domain = own_domain
        return new

    @property
    def adam(self) -> AdamNamespace:
        """The BDS namespace, with the pins, lineage and domain of this chain.

        Examples:
            Flag on-treatment records after an OCCDS verb::

                adae = (
                    ae_df.adam.occds("ADAE")
                    .treatment_emergent("TRTEMFL", start_date="ASTDT",
                                        end_date="AENDT", trtsdt="TRTSDT")
                    .adam.on_treatment("ONTRTFL", adt="ASTDT",
                                       trtsdt="TRTSDT", trtedt="TRTEDT")
                    .to_frame()
                )
        """
        from fleet.adam.namespace import AdamNamespace

        return self._sub_namespace(AdamNamespace)

    def __call__(self, domain: str) -> Self:
        """Return a copy of this namespace with *domain* set for CDISC lineage.

        Args:
            domain: CDISC domain code (e.g. ``"ADAE"``, ``"ADVS"``).

        Returns:
            Self: A shallow copy whose lineage records will carry *domain*.

        Examples:
            Tag an OCCDS pipeline as ADAE::

                adae = (
                    ae_with_trt.adam.occds("ADAE")
                    .source("USUBJID")
                    .treatment_emergent("TRTEMFL", start_date="ASTDT",
                                        end_date="AENDT", trtsdt="TRTSDT")
                    .to_frame()
                )
        """
        new = copy.copy(self)
        new._domain = domain
        return new

    # ------------------------------------------------------------------ #
    # Cross-domain: pin-powered verbs                                      #
    # ------------------------------------------------------------------ #

    def join_adsl(self, *cols: str) -> Self:
        """Pull columns from pinned ADSL into this pipeline.

        Performs a left join on the pinned join key, keeps only the
        requested columns, and records ``carry_forward`` lineage for
        each column.

        Args:
            *cols: Column names to carry forward from ADSL
                (e.g. ``"TRTSDT"``, ``"TRTEDT"``, ``"SAFFL"``).

        Returns:
            Self: The namespace with ADSL columns attached; call
                ``.to_frame()`` to materialise.

        Raises:
            LookupError: If ADSL is not pinned.
            DerivationError: If a column is not in ADSL (with a
                did-you-mean suggestion), is already in the pipeline, the
                key has another type on each side, or ADSL has two
                different rows for one subject.

        References:
            ADR-0032 (docs/adr/0032-merge-reads-as-sas-merge-and-stops-on-a-clash.md).
            ADaMIG 1.3: ADSL holds one record per subject.

        Examples:
            Carry TRTSDT and SAFFL from ADSL into an ADAE pipeline::

                adae = (
                    ae_df.adam.occds("ADAE")
                    .pin("ADSL", adsl_df)
                    .source("USUBJID")
                    .join_adsl("TRTSDT", "TRTEDT", "SAFFL")
                    .to_frame()
                )
        """
        from fleet.core.lineage import record_pin_lineage

        adsl = self._require_pin("ADSL", "join_adsl")
        join_key = self._pin_join_key("ADSL")
        require_columns("join_adsl()", cols, adsl.columns, where="the pinned ADSL")
        self._require_columns("join_adsl()", join_key)
        require_columns("join_adsl()", join_key, adsl.columns, where="the pinned ADSL")
        refuse_key_types(
            "join_adsl()",
            dict(self._lazy.collect_schema()),
            dict(adsl.schema),
            join_key,
            where=("the pipeline", "the pinned ADSL"),
        )
        refuse_shared_columns(
            "join_adsl()",
            self._lazy.collect_schema().names(),
            cols,
            join_key,
            hint="Drop the column from the pipeline first, or leave it out of join_adsl().",
        )
        ref_slim = refuse_repeated_keys(
            "join_adsl()",
            adsl.select(list(dict.fromkeys(join_key + list(cols)))),
            join_key,
            source="ADSL",
        )

        df = self._lazy.collect().join(
            ref_slim, on=join_key, how="left", nulls_equal=True, maintain_order="left"
        )
        new = self._materialise_then(df)

        for col in cols:
            record_pin_lineage(
                new,
                target_col=col,
                verb="join_adsl",
                source_domain="ADSL",
                source_cols=[col],
                join_key=join_key,
                relationship="carry_forward",
            )
        return new

    # study_day is inherited from SharedVerbsMixin (one shared
    # implementation; `adsl=` / `dm=` are documented ref_df aliases).

    # ------------------------------------------------------------------ #
    # Shared verbs                                                         #
    # ------------------------------------------------------------------ #

    def source(self, *targets: str) -> Self:
        """Carry one or more source columns into the ADaM dataset.

        Each column is carried through as-is::

            .source("STUDYID", "USUBJID", "AETERM")

        To copy a column under another name, use
        ``assign(target, source=...)``.

        Args:
            *targets: Output ADaM variable name(s); each is an identity
                copy of the same-named input column.

        Returns:
            Self: The namespace with the target(s) appended; call
                ``.to_frame()`` to materialise.

        Raises:
            DerivationError: When no target is given.

        Examples:
            Carry the key variables through in one call::

                adae = (
                    ae_df.adam
                    .source("STUDYID", "USUBJID", "AEDECOD")
                    .to_frame()
                )
        """
        if not targets:
            raise DerivationError("source() requires at least one column name.")
        exprs = [pl.col(t).alias(t) for t in targets]
        return self._chain(*exprs, verb="source")

    def recode(
        self,
        target: str,
        *,
        source: str,
        recode_map: dict[Any, Any],
        default: Any = None,
    ) -> Self:
        """Map values in *source* to recoded values in *target*.

        Unmapped values fall back to *default*.  The output type follows
        the map values and a literal *default*, ignoring ``None``: integers
        give an integer column, integers with floats a float column (ADaM
        ``*N`` variables such as ASEVN and AVISITN are Num), and text gives
        text.  A map that mixes kinds raises, so a typing slip cannot give a
        text ``*N`` variable.  With no *default*, the verb warns with the
        values of *source* that are not in the map, because they become
        null; map a value to ``None`` to make it null on purpose.

        Args:
            target: Name of the output ADaM variable.
            source: Name of the input column containing coded values.
            recode_map: ``{old_value: new_value}`` mapping.
            default: Value for entries not present in *recode_map*.

        Returns:
            Self: The namespace with *target* appended; call ``.to_frame()``
                to materialise.

        Raises:
            DerivationError: When the map values and *default* mix kinds.

        Warns:
            UserWarning: With no *default*, when *source* holds non-null
                values that are not keys of *recode_map* (they become null).
                The check reads *source* when the verb is called.

        Examples:
            Recode numeric sex to character::

                adsl = (
                    dm_df.adam.adsl
                    .recode("SEX", source="SEXN",
                            recode_map={1: "M", 2: "F"})
                    .to_frame()
                )

            Code severity to a number::

                adae = (
                    ae_df.adam.occds
                    .recode("ASEVN", source="ASEV",
                            recode_map={"MILD": 1, "MODERATE": 2, "SEVERE": 3})
                    .to_frame()
                )
        """
        default_expr = default if isinstance(default, pl.Expr) else pl.lit(default)
        if not recode_map:
            return self._chain(default_expr.alias(target), verb="recode")
        values = [*recode_map.values(), *([] if isinstance(default, pl.Expr) else [default])]
        kinds = {_value_kind(v) for v in values if v is not None}
        return_dtype: pl.DataType | None = None
        if kinds == {"int", "float"}:
            recode_map = {k: None if v is None else float(v) for k, v in recode_map.items()}
        elif len(kinds) > 1:
            raise DerivationError(
                f"recode('{target}'): the map values and default mix {sorted(kinds)}. "
                f"Give one kind, so {target} is numeric or text."
            )
        elif kinds != {"int"} and kinds != {"float"}:
            return_dtype = pl.String()
        if default is None and source in self._lazy.collect_schema().names():
            self._warn_unmapped(target, source, recode_map)
        expr = (
            pl.col(source)
            .replace_strict(recode_map, default=default_expr, return_dtype=return_dtype)
            .alias(target)
        )
        return self._chain(expr, verb="recode")

    def _warn_unmapped(self, target: str, source: str, recode_map: dict[Any, Any]) -> None:
        """Warn with the non-null *source* values that are not keys of *recode_map* (BDS-F12)."""
        seen = self._lazy.select(pl.col(source).drop_nulls().unique()).collect().to_series()
        unmapped = sorted(str(v) for v in seen.to_list() if v not in recode_map)
        if unmapped:
            more = f" (+{len(unmapped) - 10} more)" if len(unmapped) > 10 else ""
            warnings.warn(
                f"recode('{target}'): {len(unmapped)} value(s) of {source} are not in "
                f"recode_map and become null: {unmapped[:10]}{more}. Add them to the map "
                "(a value of None keeps them null), or give default=.",
                stacklevel=3,
            )

    # ------------------------------------------------------------------ #
    # pick — priority-ordered event selection across sources               #
    # ------------------------------------------------------------------ #

    def pick(
        self,
        targets: str | list[str],
        *,
        events: list[dict[str, Any]],
        by: str | list[str] | None = None,
        order_by: str | list[str] | None = None,
        mode: str = "first",
    ) -> Self:
        """Derive targets from one event per group, chosen across the events.

        Each event in the list defines a candidate source, a filter
        condition, and values to set when that event is selected.  Within
        each event's matching records, the event's *order_by* and *mode* (or
        the top-level ones) select one record.  Then one event wins:

        - with a top-level *order_by*, every event's record competes on that
          order and *mode*, as admiral ``derive_vars_extreme_event`` does:
          ``order_by=["LSTALVDT"], mode="last"`` gives the latest date over all
          sources.  A tie goes to the first listed event.
        - with no top-level *order_by*, the first listed event with a matching
          record wins (a priority cascade, as the admiral DTHCAUS template).

        This is Fleet's answer to multi-source derivations such as
        last-date-known-alive (LSTALVDT) or death cause (DTHCAUS).

        A target that is already a pipeline column is replaced.  A subject
        with no event gets null, and the target keeps the type of its
        source columns, also when no event has a record.  All events must
        set a target from one type: a date column and a DTC text raise.

        Event dict keys:

        - ``"when"`` (required): Boolean expression (``str | pl.Expr``)
          filtering which records qualify.
        - ``"set"`` (required): ``dict[str, str | pl.Expr | Any]`` mapping
          each target name to a column reference, expression, or literal.
          Each key must be a target.  Column references use bare names
          (``"DTHDT"``); literals must be wrapped in ``pl.lit()``.
        - ``"source"`` (optional): External ``pl.DataFrame`` to scan for
          this event.  When omitted, the current pipeline frame is used.
        - ``"mode"`` (optional): Override the top-level *mode* for this
          event only (``"first"`` | ``"last"``).
        - ``"order_by"`` (optional): Override the top-level *order_by* for this
          event only.
        - ``"label"`` (optional): Documentation-only description.

        Args:
            targets: Target column name(s) to derive.
            events: List of event dicts.  List position breaks ties and,
                with no top-level *order_by*, decides the winner.
            by: Grouping columns (default ``["USUBJID"]``).
            order_by: Sort column(s).  Within an event they select the record;
                at top level they also select the event (see above).  An
                event with more than one matching record in a group needs
                an order (its own or the top-level one).  A missing order
                value loses in both modes.  Records that tie on the order
                keep their input order, so ``"last"`` takes the last tied
                record, as SAS ``LAST.``; a warning names a tie whose
                records set different values.
            mode: ``"first"`` or ``"last"`` — which record to select
                after sorting by *order_by* (default ``"first"``).

        Returns:
            Self: A fresh namespace with *targets* added; call
                ``.to_frame()`` to materialise.

        Raises:
            DerivationError: If *events* is empty, a required key is
                missing, an event contains an unknown key or sets a name
                that is not a target (with a did-you-mean suggestion), a
                ``set`` names a column that is not in the source, two
                events set one target from text and from another type, or
                an event with no order has more than one matching record
                in a group.  Also catchable as ``ValueError``.

        References:
            admiral ``derive_vars_extreme_event`` (``order`` is required)
            and SAS ``FIRST.``/``LAST.`` after PROC SORT EQUALS; ADR-0024.
            ADaMIG 1.3: a ``*DT`` variable is a numeric date (admiral stops
            with "Can't combine <date> and <character>").

        Examples:
            Derive last date known alive from death, AE, and treatment::

                adsl = (
                    dm.adam.adsl
                    .source("USUBJID")
                    .pick(
                        ["LSTALVDT", "DTHFL"],
                        events=[
                            {"when": pl.col("DTHDT").is_not_null(),
                             "set": {"LSTALVDT": "DTHDT", "DTHFL": pl.lit("Y")},
                             "source": adsl_df, "label": "Death date"},
                            {"when": pl.col("AENDT").is_not_null(),
                             "set": {"LSTALVDT": "AENDT", "DTHFL": pl.lit("N")},
                             "source": adae, "mode": "last", "order_by": ["AENDT"]},
                            {"when": pl.col("TRTEDT").is_not_null(),
                             "set": {"LSTALVDT": "TRTEDT", "DTHFL": pl.lit("N")},
                             "source": adsl_df},
                        ],
                        by=["USUBJID"],
                        order_by=["LSTALVDT"],
                        mode="last",
                    )
                    .to_frame()
                )

            Simple single-target with string conditions (YAML-friendly)::

                adsl = (
                    dm.adam.adsl
                    .pick(
                        "DTHCAUS",
                        events=[
                            {"when": 'pl.col("AEOUT") == "FATAL"',
                             "set": {"DTHCAUS": "AEDECOD"},
                             "source": ae, "order_by": ["AESTDTC", "AESEQ"]},
                            {"when": 'pl.col("DSDECOD") == "DEATH"',
                             "set": {"DTHCAUS": "DSTERM"},
                             "source": ds, "order_by": ["DSSTDTC", "DSSEQ"]},
                        ],
                        by=["USUBJID"],
                    )
                    .to_frame()
                )
        """
        from fleet.sdtm.utils import parse_expression

        if not events:
            raise DerivationError("pick() requires at least one event.")
        if mode not in ("first", "last"):
            raise DerivationError(
                f"pick() mode={mode!r} is not supported. Choose 'first' or 'last'."
            )

        target_list = [targets] if isinstance(targets, str) else list(targets)
        by_vars = [by] if isinstance(by, str) else (list(by) if by else ["USUBJID"])
        global_order: list[str] | None = (
            [order_by] if isinstance(order_by, str) else list(order_by) if order_by else None
        )

        df = self.to_frame()

        # Collect one candidate row per event per group.
        candidate_frames: list[pl.DataFrame] = []
        # Per target: the pipeline columns it reads, and the event frames it reads.
        pipeline_reads: dict[str, list[str]] = {t: list(by_vars) for t in target_list}
        frame_reads: dict[str, list[tuple[pl.DataFrame, list[str]]]] = {t: [] for t in target_list}

        valid_event_keys = {"when", "set", "source", "mode", "order_by", "label"}
        for event_nr, event in enumerate(events):
            unknown = sorted(set(event) - valid_event_keys)
            if unknown:
                hints = []
                for key in unknown:
                    close = difflib.get_close_matches(str(key), sorted(valid_event_keys), n=1)
                    hints.append(f"'{key}'" + (f" (did you mean '{close[0]}'?)" if close else ""))
                raise DerivationError(
                    f"pick() event #{event_nr} contains unknown key(s): {', '.join(hints)}. "
                    f"Valid keys: {sorted(valid_event_keys)}."
                )
            if "when" not in event or "set" not in event:
                raise DerivationError(
                    f"Event #{event_nr} must contain 'when' and 'set' keys. "
                    f"Got keys: {list(event.keys())}"
                )
            for key in event["set"]:
                if key not in target_list:
                    close = difflib.get_close_matches(str(key), target_list, n=1)
                    raise DerivationError(
                        f"pick() event #{event_nr} sets {key!r}, which is not a target. "
                        + (f"Did you mean {close[0]!r}? " if close else "")
                        + f"Targets: {target_list}."
                    )

            # Resolve source frame
            source_df: pl.DataFrame = event.get("source", df)

            # Resolve condition
            when_raw = event["when"]
            when_expr: pl.Expr = (
                when_raw if isinstance(when_raw, pl.Expr) else parse_expression(str(when_raw))
            )

            # An event with no record stays in the stack, so the targets keep their dtype.
            candidates = source_df.filter(when_expr)

            # Build set-values expressions
            set_exprs: list[pl.Expr] = []
            set_spec: dict[str, Any] = event["set"]
            for tgt in target_list:
                if tgt not in set_spec:
                    # Target not produced by this event → null placeholder
                    set_exprs.append(pl.lit(None).alias(tgt))
                    continue
                val = set_spec[tgt]
                if isinstance(val, pl.Expr):
                    set_exprs.append(val.alias(tgt))
                elif isinstance(val, str):
                    # String → parse as expression or column reference.
                    # parse_expression handles both: bare names ("AEENDTC")
                    # become pl.col("AEENDTC"); expression strings like
                    # 'pl.lit("Y")' are checked against an allow-list.
                    set_exprs.append(parse_expression(val).alias(tgt))
                else:
                    # Literal value
                    set_exprs.append(pl.lit(val).alias(tgt))
                roots = set_exprs[-1].meta.root_names()
                if "source" in event:
                    frame_reads[tgt].append((event["source"], roots))
                else:
                    pipeline_reads[tgt].extend(roots)

            # Apply set expressions + add event priority marker
            try:
                candidates = candidates.with_columns(
                    *set_exprs,
                    pl.lit(event_nr).cast(pl.UInt32).alias("__pick_event_nr__"),
                )
            except pl.exceptions.ColumnNotFoundError as err:
                raise DerivationError(
                    f"pick() event #{event_nr}: 'set' names a column that is not in the "
                    f"event source ({str(err).splitlines()[0]}). Wrap a literal value in "
                    'pl.lit(), for example pl.lit("Y").'
                ) from err

            # Resolve per-event mode/order
            evt_mode = event.get("mode", mode)
            if evt_mode not in ("first", "last"):
                raise DerivationError(
                    f"pick() event #{event_nr} mode={evt_mode!r} is not supported. "
                    "Choose 'first' or 'last'."
                )
            evt_order_raw = event.get("order_by", global_order)
            evt_order: list[str] | None = (
                [evt_order_raw] if isinstance(evt_order_raw, str) else evt_order_raw
            )

            # Within-event selection: pick one record per group
            if evt_order:
                # A missing order value loses in both modes; a tie keeps input order,
                # so "last" takes the last tied record (SAS LAST., admiral filter_extreme).
                candidates = candidates.sort(
                    evt_order, nulls_last=evt_mode == "first", maintain_order=True
                )
                self._warn_pick_ties(
                    candidates, event_nr, by_vars, evt_order, evt_mode, target_list
                )
                grouped = candidates.group_by(by_vars, maintain_order=True)
                candidates = grouped.first() if evt_mode == "first" else grouped.last()
            else:
                multi = (
                    candidates.group_by(by_vars, maintain_order=True)
                    .len()
                    .filter(pl.col("len") > 1)
                )
                if not multi.is_empty():
                    first = multi.row(0, named=True)
                    key = ", ".join(f"{c}={first[c]!r}" for c in by_vars)
                    raise DerivationError(
                        f"pick() event #{event_nr} has no order and {multi.height} group(s) "
                        f"with more than one matching record (first: {key}, "
                        f"{first['len']} records). Give 'order_by' in the event or at top "
                        "level, so the record does not depend on row order."
                    )
                candidates = candidates.group_by(by_vars, maintain_order=True).first()

            # Keep only by_vars + targets + the cross-event order + event_nr
            keep = by_vars + target_list + (global_order or []) + ["__pick_event_nr__"]
            available = [c for c in dict.fromkeys(keep) if c in candidates.columns]
            candidates = candidates.select(available)

            candidate_frames.append(candidates)

        self._refuse_pick_text_mix(candidate_frames, target_list)

        # Each event gave at most one row per group.  A top-level order makes
        # them compete (admiral derive_vars_extreme_event); a tie goes to the
        # first listed event.  With no top-level order, list position decides.
        all_candidates = pl.concat(candidate_frames, how="diagonal_relaxed")
        if global_order:
            all_candidates = all_candidates.sort(
                [*global_order, "__pick_event_nr__"],
                descending=[mode == "last"] * len(global_order) + [False],
                nulls_last=True,
                maintain_order=True,
            )
        else:
            all_candidates = all_candidates.sort("__pick_event_nr__", maintain_order=True)
        winners = all_candidates.group_by(by_vars, maintain_order=True).first()
        winners = winners.select(by_vars + target_list)

        # Drop pre-existing target columns from base frame before join
        drop_existing = [t for t in target_list if t in df.columns]
        if drop_existing:
            df = df.drop(drop_existing)

        result = df.join(winners, on=by_vars, how="left", nulls_equal=True, maintain_order="left")
        from fleet.core.lineage import append_verb_node, record_frame_reads

        new = self._materialise_then(result)
        params = {"events": events, "by": by, "order_by": order_by}
        if len(target_list) > 1:
            params["targets"] = target_list
        if mode != "first":
            params["mode"] = mode
        for tgt in target_list:
            append_verb_node(new, tgt, "pick", pipeline_reads[tgt], params)
            for frame, cols in frame_reads[tgt]:
                record_frame_reads(new, tgt, "pick", frame, cols, by_vars)
        return new

    @staticmethod
    def _refuse_pick_text_mix(frames: list[pl.DataFrame], targets: list[str]) -> None:
        """Raise when one event sets a target from text and another from a non-text type."""
        for tgt in targets:
            kinds = {
                i: f.schema[tgt]
                for i, f in enumerate(frames)
                if tgt in f.columns and f.schema[tgt] != pl.Null
            }
            text = [i for i, d in kinds.items() if d == pl.String]
            other = [i for i, d in kinds.items() if d != pl.String]
            if text and other:
                raise DerivationError(
                    f"pick(): event #{other[0]} sets {tgt} from a {kinds[other[0]]} column "
                    f"and event #{text[0]} from a String column. Set every event from one "
                    "type: for a date, use a date column (for example AENDT from .date()), "
                    "not the DTC text."
                )

    @staticmethod
    def _warn_pick_ties(
        candidates: pl.DataFrame,
        event_nr: int,
        by_vars: list[str],
        order: list[str],
        mode: str,
        targets: list[str],
    ) -> None:
        """Warn when records tie with the selected one on *order* but set other values."""
        pick_one = (lambda e: e.first()) if mode == "first" else (lambda e: e.last())
        tied = candidates.filter(
            pl.all_horizontal(
                pl.col(c).eq_missing(pick_one(pl.col(c)).over(by_vars)) for c in order
            )
        )
        differ = (
            tied.group_by(by_vars, maintain_order=True)
            .agg(pl.struct(targets).n_unique().alias("__n__"))
            .filter(pl.col("__n__") > 1)
        )
        if differ.is_empty():
            return
        first = differ.row(0, named=True)
        key = ", ".join(f"{c}={first[c]!r}" for c in by_vars)
        warnings.warn(
            f"pick() event #{event_nr}: {differ.height} group(s) have records that tie on "
            f"{order} and set different values (first: {key}). mode={mode!r} takes the "
            f"{mode} input record of the tie. Add a key to 'order_by' to break the tie.",
            stacklevel=3,
        )

    def whereclauses(self, *, where: str | pl.Expr) -> Self:
        """Filter records by a *where* expression.

        Materialises the pipeline before applying the filter.

        Args:
            where: A Polars expression (or string) that evaluates to a
                boolean mask.

        Returns:
            Self: A fresh namespace wrapping the filtered frame.

        Raises:
            DerivationError: When *where* reads a column that is not in
                the frame.

        Examples:
            Subset to on-treatment records only::

                advs = (
                    vs_df.adam
                    .whereclauses(where='pl.col("ONTRTFL") == "Y"')
                    .to_frame()
                )
        """
        from fleet.sdtm.utils import parse_expression

        filter_expr = where if isinstance(where, pl.Expr) else parse_expression(str(where))
        self._require_expr_columns("whereclauses(where=...)", filter_expr)
        df = self.to_frame()
        from fleet.core.lineage import record_row_step

        return record_row_step(
            self._materialise_then(df.filter(filter_expr)), "whereclauses", {"where": where}
        )

    def merge_adsl(
        self,
        adsl: pl.DataFrame | pl.LazyFrame,
        *,
        by: str | list[str] | None = None,
        keep: list[str] | None = None,
    ) -> Self:
        """Left-join ADSL columns onto the current dataset.

        Materialises the pipeline, left-joins *adsl* (optionally restricted to
        *keep* plus the *by* key columns), and returns a fresh namespace.
        Each *by* key must name one ADSL row, and a non-key column may be
        on one side only: give *keep*, or add a shared column such as
        STUDYID to *by*, as admiral ``derive_vars_merged`` asks.

        Args:
            adsl: The ADSL frame to merge in; a ``pl.LazyFrame`` is collected.
            by: Key column(s) for the join (default ``["USUBJID"]``).
            keep: Subset of ADSL columns to bring in (excluding *by*
                keys, which are always included).  When ``None``, all ADSL
                columns are merged.

        Returns:
            Self: A fresh namespace wrapping the joined frame.

        Raises:
            DerivationError: When a *keep* or *by* column is not in *adsl*, a
                key has another type on each side, a non-key column is on
                both sides, or *adsl* has two different rows for one key.

        References:
            ADR-0032 (docs/adr/0032-merge-reads-as-sas-merge-and-stops-on-a-clash.md).
            ADaMIG 1.3: ADSL holds one record per subject.

        Examples:
            Merge treatment date columns from ADSL::

                advs = (
                    vs_df.adam
                    .merge_adsl(adsl_df, keep=["TRTSDT", "TRTEDT", "TRT01P"])
                    .to_frame()
                )
        """
        join_keys = [by] if isinstance(by, str) else (list(by) if by is not None else ["USUBJID"])
        adsl_in = adsl
        if isinstance(adsl, pl.LazyFrame):
            adsl = adsl.collect()
        if keep is not None:
            require_columns("merge_adsl(keep=...)", keep, adsl.columns, where="ADSL")
        # The checks come before the select, so a wrong by= gives the Fleet error.
        df = self.to_frame()
        require_columns("merge_adsl(by=...)", join_keys, df.columns, where="the pipeline")
        require_columns("merge_adsl(by=...)", join_keys, adsl.columns, where="ADSL")
        if keep is not None:
            adsl = adsl.select(list(dict.fromkeys(keep + join_keys)))
        refuse_key_types(
            "merge_adsl()",
            dict(df.schema),
            dict(adsl.schema),
            join_keys,
            where=("the pipeline", "ADSL"),
        )
        refuse_shared_columns(
            "merge_adsl()",
            df.columns,
            adsl.columns,
            join_keys,
            hint="Pass keep= to choose the ADSL columns, or add the shared column to by=.",
        )
        adsl = refuse_repeated_keys("merge_adsl()", adsl, join_keys, source="ADSL")
        joined = df.join(adsl, on=join_keys, how="left", nulls_equal=True, maintain_order="left")
        from fleet.core.lineage import append_verb_node, record_frame_reads

        new = self._materialise_then(joined)
        params = {"adsl": adsl_in, "by": by, "keep": keep}
        for col in adsl.columns:
            if col in join_keys:
                continue
            append_verb_node(new, col, "merge_adsl", join_keys, params)
            record_frame_reads(
                new, col, "merge_adsl", adsl_in, [col], join_keys, relationship="carry_forward"
            )
        return new

    # ------------------------------------------------------------------ #
    # Subject-level event aggregations (first_date / last_date / count)    #
    # ------------------------------------------------------------------ #

    def first_date(
        self,
        target: str,
        *,
        from_dataset: pl.DataFrame,
        date_col: str,
        where: str | pl.Expr | None = None,
        by: list[str] | None = None,
        impute: str | None = None,
    ) -> Self:
        """Derive *target* as the earliest date in *date_col* from *from_dataset*.

        Materialises the current pipeline, aggregates *from_dataset* to
        subject level, then left-joins.  Useful for ASTDTM, TRTSDT, etc.
        ``--DTC`` text is compared as dates: ``*DT`` gives a date, ``*DTM``
        a date-time, ``*DTC`` the text of the earliest record.  For a
        ``*DTM`` target, a complete date with no time takes 00:00:00 and the
        ``*TMF`` flag of the earliest record is written (``H``, ``M`` or
        ``S``).  For a ``*DTC`` target, on the first day the earliest
        collected time wins and a record with no time comes after the timed
        records, so the row order never decides.  A partial or unreadable
        value is left out with a warning, unless *impute* states the SAP
        rule (admiral ``derive_vars_dt``).
        A numeric column raises, because the origin of a SAS date is a
        guess, and so does a column of another type that is not a date
        (Boolean, ``pl.Time``).  A ``pl.Date`` column gives a date-time for
        a ``*DTM`` target, a ``*DTM`` target is always ``pl.Datetime("us")``,
        and a ``pl.Date`` or ``pl.Datetime`` column gives ISO 8601 text
        (``2024-01-02``, ``2024-01-02T08:00:01``) for a ``*DTC`` target.

        Args:
            target: Name of the output date column.
            from_dataset: Source ``pl.DataFrame`` to aggregate.
            date_col: Date column to take the minimum of.
            where: Optional filter applied to *from_dataset* before aggregation.
            by: Join key columns (default ``["USUBJID"]``).
            impute: Impute a partial ``--DTC`` value (``"first"``, ``"mid"``,
                ``"last"``) for a ``*DT`` target, write the ``*DTF`` flag of the
                earliest record, and warn with the count.

        Returns:
            Self: The namespace with *target* appended.

        References:
            admiral 1.4.1 ``derive_vars_dtm`` (``highest_imputation = "h"``)
            and ``derive_vars_merged`` (ADSL template, TRTSDTM); ADaMIG 1.3
            section 3.3.3 (TMF); SDTMIG 3.4 DM (RFXSTDTC, RFXENDTC: first and
            last date/time of exposure); ADR-0011; ADR-0022 (a number is
            not a date).

        Examples:
            Derive earliest serious AE start date::

                adsl = (
                    dm_raw.adam.adsl
                    .first_date("AESTDTM", from_dataset=ae_sdtm,
                                date_col="AESTDTC",
                                where='pl.col("AESER") == "Y"')
                    .to_frame()
                )
        """
        from fleet.core.lineage import append_verb_node, record_frame_reads

        ns = self._date_agg(
            target,
            from_dataset=from_dataset,
            date_col=date_col,
            where=where,
            by=by,
            agg_fn="min",
            impute=impute,
        )
        params = {"target": target, "from_dataset": from_dataset, "date_col": date_col}
        params.update(where=where, by=by, impute=impute)
        ns = append_verb_node(ns, target, "first_date", [date_col], params)
        record_frame_reads(ns, target, "first_date", from_dataset, [date_col], by or ["USUBJID"])
        return ns

    def last_date(
        self,
        target: str,
        *,
        from_dataset: pl.DataFrame,
        date_col: str,
        where: str | pl.Expr | None = None,
        by: list[str] | None = None,
        impute: str | None = None,
    ) -> Self:
        """Derive *target* as the latest date in *date_col* from *from_dataset*.

        Useful for AENDTM, TRTEDT, DTHDT, etc.  Reads ``--DTC`` text as
        :meth:`first_date` does; a ``*DTM`` target gives a complete date with
        no time 23:59:59 and the ``*TMF`` flag of the latest record, and a
        ``*DTC`` target takes the latest collected time of the last day.

        Args:
            target: Name of the output date column.
            from_dataset: Source ``pl.DataFrame`` to aggregate.
            date_col: Date column to take the maximum of.
            where: Optional filter applied to *from_dataset* before aggregation.
            by: Join key columns (default ``["USUBJID"]``).
            impute: Impute a partial ``--DTC`` value for a ``*DT`` target,
                write the ``*DTF`` flag of the latest record, and warn.

        Returns:
            Self: The namespace with *target* appended.

        References:
            admiral 1.4.1 ``derive_vars_dtm`` (``highest_imputation = "h"``)
            and ``derive_vars_merged`` (ADSL template, TRTEDTM); ADaMIG 1.3
            section 3.3.3 (TMF); SDTMIG 3.4 DM (RFXSTDTC, RFXENDTC: first and
            last date/time of exposure); ADR-0011; ADR-0022 (a number is
            not a date).

        Examples:
            Derive latest treatment end date::

                adsl = (
                    dm_raw.adam.adsl
                    .last_date("TRTEDT", from_dataset=ex_sdtm,
                               date_col="EXENDTC")
                    .to_frame()
                )
        """
        from fleet.core.lineage import append_verb_node, record_frame_reads

        ns = self._date_agg(
            target,
            from_dataset=from_dataset,
            date_col=date_col,
            where=where,
            by=by,
            agg_fn="max",
            impute=impute,
        )
        params = {"target": target, "from_dataset": from_dataset, "date_col": date_col}
        params.update(where=where, by=by, impute=impute)
        ns = append_verb_node(ns, target, "last_date", [date_col], params)
        record_frame_reads(ns, target, "last_date", from_dataset, [date_col], by or ["USUBJID"])
        return ns

    def _date_agg(
        self,
        target: str,
        *,
        from_dataset: pl.DataFrame,
        date_col: str,
        where: str | pl.Expr | None,
        by: list[str] | None,
        agg_fn: str,
        impute: str | None = None,
    ) -> Self:
        """Shared implementation for first_date/last_date.

        ``--DTC`` text is read by the shared reader and compared as dates, so
        the extreme is a date, never a text minimum.  The output type
        follows the target: ``*DT`` a date, ``*DTM`` a date-time (a complete
        date with no time takes the first or last time of the day, and the
        ``*TMF`` flag of the winning record is written), ``*DTC`` the text of
        the winning record.  With no
        *impute*, a partial value is left out with a warning; with one, a
        partial value is imputed and the ``*DTF`` flag comes from the
        winning record.
        """
        from fleet.adam.utils import (
            _extract_prefix,
            _infer_output_type,
            dtf_expr,
            impute_dtc_to_date,
            impute_dtc_to_datetime,
        )
        from fleet.core.dtc import date_part, datetime_part, refuse_number

        verb = "first_date" if agg_fn == "min" else "last_date"
        if impute is not None:
            _refuse_impute(f"{verb}('{target}')", impute)
        grps = by or ["USUBJID"]
        src = self._event_source(f"{verb}('{target}')", from_dataset, where, grps)
        require_columns(
            f"{verb}('{target}', date_col=...)", [date_col], src.columns, where="from_dataset"
        )
        output = _infer_output_type(target) or "dt"
        if src.schema[date_col] != pl.String:
            refuse_number(date_col, src.schema[date_col], verb=f"{verb}('{target}')")
            if impute is not None:
                raise DerivationError(f"{verb}('{target}'): impute= reads --DTC text only.")
            dtype = src.schema[date_col]
            is_dtm = isinstance(dtype, pl.Datetime)
            if not (is_dtm or dtype in (pl.Date, pl.Null)):
                raise DerivationError(
                    f"{verb}('{target}'): {date_col} is {dtype}, which is not a date. Give "
                    "--DTC text, a pl.Date or a pl.Datetime column."
                )
            col = pl.col(date_col)
            col = col.min() if agg_fn == "min" else col.max()
            # The target decides the type: *DT a date, *DTM microseconds, *DTC ISO 8601 text.
            if output == "dt":
                col = col.cast(pl.Date)
            elif output == "dtm":
                col = col.cast(pl.Datetime("us", dtype.time_zone if is_dtm else None))
            elif is_dtm:
                col = col.dt.to_string("%Y-%m-%dT%H:%M:%S")
            elif dtype == pl.Date:
                col = col.dt.to_string("%Y-%m-%d")
            else:
                col = col.cast(pl.String)
            agg_df = src.group_by(grps).agg(col.alias(target))
            df = self.to_frame()
            refuse_shared_columns(f"{verb}()", df.columns, agg_df.columns, grps, hint=_CLASH_HINT)
            df = df.join(agg_df, on=grps, how="left", nulls_equal=True, maintain_order="left")
            return self._materialise_then(df)

        raw = pl.col(date_col)
        flag = None
        flag_expr = dtf_expr(date_col, "__flag__")
        if impute is not None:
            if output != "dt":
                raise DerivationError(
                    f"{verb}('{target}', impute=): imputation writes a *DT target and its *DTF "
                    "flag. Impute the source with .adam.date() first for other targets."
                )
            key = impute_dtc_to_date(
                date_col, "__key__", day_imputation=impute, month_imputation=impute
            )
            flag = f"{_extract_prefix(target)}DTF"
        elif output == "dtm":
            key, _, tmf = impute_dtc_to_datetime(
                date_col,
                "__key__",
                time_imputation="first" if agg_fn == "min" else "last",
                highest="h",
            )
            flag, flag_expr = f"{_extract_prefix(target)}TMF", tmf.alias("__flag__")
        else:
            key = date_part(raw)

        given = raw.str.strip_chars().fill_null("") != ""
        rows = src.with_columns(key.alias("__key__"))
        left_out = rows.filter(given & pl.col("__key__").is_null())
        if left_out.height:
            values = left_out[date_col].unique(maintain_order=True).head(5).to_list()
            if impute is not None:
                kind = "value(s) that are not a real date or have no year"
                hint = "impute= cannot read them."
            elif output == "dtm":
                kind = "partial or unreadable value(s)"
                hint = "Impute the source with .adam.date() first to impute partial dates."
            else:
                kind = "partial or unreadable value(s)"
                hint = "Pass impute= to impute partial dates."
            warnings.warn(
                f"{verb}('{target}'): {date_col} has {left_out.height} {kind}, left out of "
                f"the {verb}. {hint} "
                f"Values: {values}",
                stacklevel=3,
            )

        picks = [pl.col("__key__").alias(target) if output != "dtc" else raw.alias(target)]
        if flag is not None:
            rows = rows.with_columns(flag_expr)
            picks.append(pl.col("__flag__").alias(flag))
        order: list[str | pl.Expr] = [*grps, "__key__"]
        descending = [False] * len(grps) + [agg_fn == "max"]
        if flag:
            order.append("__flag__")
            descending.append(False)
        if output == "dtc":
            # Same day: the earliest (latest) collected time wins, a date-only record comes
            # after the timed ones, and the text breaks a last tie, so the row order never decides.
            time = datetime_part(raw)
            order += [time.is_null(), time, raw]
            descending += [False, agg_fn == "max", False]
        winners = (
            rows.filter(pl.col("__key__").is_not_null())
            .sort(order, descending=descending, nulls_last=False)
            .group_by(grps, maintain_order=True)
            .first()
            .select(*grps, *picks)
        )
        if flag is not None and impute is not None:
            imputed = winners.filter(pl.col(flag).is_not_null()).height
            if imputed:
                warnings.warn(
                    f"{verb}('{target}'): imputed {imputed} date(s) from partial {date_col} "
                    f"values (impute='{impute}'); {flag} records it.",
                    stacklevel=3,
                )
        df = self.to_frame()
        refuse_shared_columns(f"{verb}()", df.columns, winners.columns, grps, hint=_CLASH_HINT)
        df = df.join(winners, on=grps, how="left", nulls_equal=True, maintain_order="left")
        return self._materialise_then(df)

    def _event_source(
        self,
        verb: str,
        from_dataset: pl.DataFrame | list[pl.DataFrame],
        where: str | pl.Expr | None,
        grps: list[str],
    ) -> pl.DataFrame:
        """Check *from_dataset* for a subject-level aggregation and apply *where*.

        A list of frames is stacked.  A *by* or *where* column that is not in
        the frame, or a key with another type on each side, raises
        ``DerivationError`` before Polars sees it (ADR-0032).
        """
        from fleet.sdtm.utils import parse_expression

        require_frames(verb, from_dataset)
        src = (
            pl.concat(from_dataset, how="diagonal_relaxed")
            if isinstance(from_dataset, list)
            else from_dataset
        )
        require_columns(f"{verb}, by=", grps, src.columns, where="from_dataset")
        self._require_columns(f"{verb}, by=", grps)
        refuse_key_types(
            verb,
            dict(self._lazy.collect_schema()),
            dict(src.schema),
            grps,
            where=("the pipeline", "from_dataset"),
        )
        if where is None:
            return src
        where_expr = where if isinstance(where, pl.Expr) else parse_expression(str(where))
        require_columns(
            f"{verb}, where=", where_expr.meta.root_names(), src.columns, where="from_dataset"
        )
        return src.filter(where_expr)

    def count_events(
        self,
        target: str,
        *,
        from_dataset: pl.DataFrame,
        where: str | pl.Expr | None = None,
        by: list[str] | None = None,
    ) -> Self:
        """Derive *target* as the count of matching records in *from_dataset*.

        Returns 0 for subjects with no matching records (never null).  The
        count is Int64, so a later subtraction can go below zero.

        Args:
            target: Name of the output count column.
            from_dataset: Source ``pl.DataFrame`` to count.
            where: Optional filter applied before counting.
            by: Join key columns (default ``["USUBJID"]``).

        Returns:
            Self: The namespace with *target* appended.

        Examples:
            Count total AE records per subject::

                adsl = (
                    dm_raw.adam.adsl
                    .count_events("NUMAE", from_dataset=ae_sdtm)
                    .to_frame()
                )
        """
        grps = by or ["USUBJID"]
        src = self._event_source(f"count_events('{target}')", from_dataset, where, grps)
        agg_df = src.group_by(grps).agg(pl.len().cast(pl.Int64).alias(target))
        df = self.to_frame()
        refuse_shared_columns("count_events()", df.columns, agg_df.columns, grps, hint=_CLASH_HINT)
        df = df.join(agg_df, on=grps, how="left", nulls_equal=True, maintain_order="left")
        df = df.with_columns(pl.col(target).fill_null(0))
        from fleet.core.lineage import append_verb_node, record_frame_reads

        params = {"target": target, "from_dataset": from_dataset, "where": where, "by": by}
        ns = append_verb_node(self._materialise_then(df), target, "count_events", grps, params)
        record_frame_reads(ns, target, "count_events", from_dataset, [], grps)
        return ns

    # ------------------------------------------------------------------ #
    # Date derivation verbs                                                #
    # ------------------------------------------------------------------ #

    # ------------------------------------------------------------------ #
    # Unified date / duration verbs                                        #
    # ------------------------------------------------------------------ #

    def date(
        self,
        target: str,
        *,
        source: str | None = None,
        value: str | None = None,
        output: str | None = None,
        time: str | None = None,
        impute: str = "first",
        impute_time: str | None = None,
        highest: str | None = None,
        flag: bool | str = True,
        min_date: str | None = None,
        max_date: str | None = None,
    ) -> Self:
        """Parse, convert, impute, and flag a date or datetime column.

        By default a partial date is imputed to the first day or month
        (ADR-0021).  Give ``highest="n"`` for no imputation, as the admiral
        ``derive_vars_dt`` default.

        Dispatches behavior based on the CDISC suffix of *target* (DT, DTM)
        or an explicit *output* override.  Supports both column references
        (``source=``) and literal values (``value=``).  A literal must be
        ISO 8601 (``YYYY-MM-DD`` or ``YYYY-MM-DDThh:mm[:ss]``); another text
        raises.

        An hh:mm time gives TMF ``S`` (ADR-0045); admiral gives NA by default
        (``ignore_seconds_flag = TRUE``). Drop or null the TMF column if the
        SAP follows admiral.

        Args:
            target: Name of the output column.
            source: Column name to read values from.  Mutually exclusive
                with *value*.
            value: Literal date value to broadcast.  Mutually exclusive
                with *source*.
            output: Explicit output type override: ``"dt"`` or ``"dtm"``.
                When omitted, inferred from the *target* suffix.
            time: Time column name or ``"HH:MM:SS"`` literal to combine
                with the date from *source* (DTM targets only).  A literal
                is an imputed time: a record with no collected time gets
                the *TMF* flag ``H``.
            impute: Imputation strategy for missing date components:
                ``"first"`` (default), ``"mid"``, ``"last"``, ``"none"``.
                ``"mid"`` gives day 15 when only the day is missing and
                30 June when the month is missing, as admiral.  Another
                value raises.
            impute_time: Override for time-part imputation, separate from
                *impute*: ``"first"``, ``"mid"``, ``"last"``, an
                ``hh:mm:ss`` literal (admiral ``time_imputation``; ``hh:mm``
                and a ``T`` in front, ``T12:00:00``, are accepted), or the
                name of a ``pl.Time`` column.  Only relevant for DTM targets.
            highest: Maximum imputation ceiling (``"n"`` for none, ``"D"``,
                ``"M"``, ``"h"``, ``"m"``, ``"s"``).  Rows that exceed the ceiling
                are set to null.
            flag: ``True`` to auto-generate DTF/TMF flag columns,
                ``False`` to suppress, or a string to name the DTF flag
                explicitly.  On a *DTM target the name must hold ``DTF``;
                the time flag takes the same name with ``TMF``.
            min_date: Lower bound for an imputed date (column name or date
                literal).  Applies only when the bound is inside the possible
                range of the partial value; a complete date never changes.
                Date (*DT) targets only.  A literal that is not a real date
                (``2024-02-30``) raises.  A value of a bound column that is
                not a complete date (``2024-01``) gives no bound for its
                record, and one warning at collect.
            max_date: Upper bound for an imputed date, with the same rule.

        Returns:
            Self: The namespace with *target* (and optionally flag columns)
                appended; call ``.to_frame()`` to materialise.

        Examples:
            Derive ADT from a DTC source with default imputation::

                advs = (
                    vs_df.adam
                    .date("ADT", source="VSDTC")
                    .to_frame()
                )

            Non-standard target with explicit output and flag::

                df = (
                    raw.adam
                    .date("XYZ", source="raw_date", output="dt",
                          flag="XYZDTF")
                    .to_frame()
                )

            Broadcast a literal date::

                adsl = (
                    dm.adam.adsl
                    .date("RFSTDT", value="2024-01-15", output="dt",
                          flag=False)
                    .to_frame()
                )
        """
        from datetime import date as _date
        from datetime import datetime as _datetime

        from fleet.adam.utils import (
            _resolve_output_type,
            impute_and_flag,
        )

        # ── validate source / value mutual exclusivity ──
        if source is not None and value is not None:
            raise DerivationError("Cannot specify both source= and value=. Choose one.")
        if source is None and value is None:
            raise DerivationError("Must specify either source= or value=.")

        output_type = _resolve_output_type(target, output)

        # DTC targets belong in SDTM, not ADaM
        if output_type == "dtc":
            raise DerivationError(
                f"DTC output type is not supported on ADaM namespaces. "
                f"Use the SDTM .date() verb for target '{target}'."
            )

        # time= only valid for DTM
        if time is not None and output_type != "dtm":
            raise DerivationError(
                f"time= parameter is only valid for DTM targets, "
                f"but target '{target}' resolves to output='{output_type}'."
            )

        # value= path: broadcast literal, skip imputation
        if value is not None:
            # Default flags to False for value= (no imputation)
            if flag is True:
                flag = False
            # Parse string values to appropriate Python types
            val: str | _date | _datetime = value
            if isinstance(value, str):
                val = value
            exprs = impute_and_flag(
                None,
                target,
                value=val,
                output_type=output_type,
                flag=flag,
            )
            return self._chain(*exprs, verb="date")

        # source= path: one engine for both namespaces; time= first, then imputation
        assert source is not None
        _refuse_impute(f"date('{target}')", impute, hint="; impute_time= can name a column")
        from fleet.adam.utils import bound_day, dtm_source_text, literal_time_rows, source_text

        schema = self._lazy.collect_schema()
        if time is not None:
            src = dtm_source_text(schema, source=source, target=target, time=time)
        else:
            src = source_text(source, schema.get(source), verb=f"date('{target}')")
        stamped = literal_time_rows(schema, source=source, time=time, verb=f"date('{target}')")

        def engine(text: pl.Expr) -> list[pl.Expr]:
            return impute_and_flag(
                text,
                target,
                output_type=output_type,
                impute=impute,
                impute_time=impute_time,
                highest=highest,
                min_date=bound_day(min_date, schema, verb=f"date('{target}', min_date=)"),
                max_date=bound_day(max_date, schema, verb=f"date('{target}', max_date=)"),
                flag=flag,
                stamped=stamped,
            )

        if time is None:
            return self._chain(*engine(src), verb="date")
        # The joined text holds a Python step: write it once, not once per engine read.
        staged = f"__{target}_dtc__"
        return self._chain_staged(
            {staged: src},
            engine(pl.col(staged).alias(source)),
            lineage=engine(src),
            verb="date",
        )
