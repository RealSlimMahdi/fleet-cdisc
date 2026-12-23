"""Variable-level lineage capture for SDTM/ADaM namespace verbs.

Each verb call appends to the namespace's ``_lineage`` list a record of
*which verb produced which output column from which source columns*.
The list survives ``copy.copy()`` of the namespace so it accumulates
across the entire pipeline chain.

The capture path is intentionally lightweight: a single frame walk per
call to retrieve the verb name and its keyword arguments, plus Polars
expression metadata for column names.  Verbs that go through ``_chain``
need no lineage code; verbs that sort, join or materialise record their
node themselves (``append_verb_node``, ``record_pin_lineage``).

Re-derivation policy (documented contract): ``_lineage`` keeps the
**full history** — a target derived twice has two entries in pipeline
order (``trail()`` shows both).  Consumers that need the current state
of the frame (``to_spec_yaml()``, ``PipelineDAG.inject_lineage``) apply
last-write-wins via :func:`latest_lineage_of`.

The lineage follows the frame (ADR-0079): ``to_frame()`` gives the frame it
returns a :class:`FrameLineage`, and a new chain of the same standard on
that frame continues it (:func:`adopt_lineage`).  A Polars operation
returns a new frame with no lineage; ``.resume()`` gives it back.  A
record of an earlier chain is never changed or removed.

Examples:
    Inspect lineage after a pipeline::

        from fleet.core.lineage import lineage_of

        result = (
            vs_df.adam
            .source("USUBJID")
            .baseline("BASE", aval="AVAL", baseline_flag="ABLFL")
        )
        for entry in lineage_of(result):
            print(entry.name, entry.verb, entry.sources, entry.method)
"""

from __future__ import annotations

import copy
import dataclasses
import inspect
import sys
import weakref
from typing import TYPE_CHECKING, Any, NamedTuple

import polars as pl

if TYPE_CHECKING:
    from fleet.core.dag import PinDependency, VariableNode


class _Unserialisable:
    """Sentinel marking a captured verb kwarg that cannot go into YAML."""

    def __repr__(self) -> str:  # pragma: no cover — debugging aid
        return "<unserialisable>"


#: Placeholder stored in ``VariableNode.params`` for non-YAML-safe values
#: (Polars expressions, DataFrames, callables).  Its presence tells
#: ``to_spec_yaml()`` the derivation cannot be reproduced from the spec.
UNSERIALISABLE = _Unserialisable()

#: Maximum frames walked above ``_chain`` when locating the verb frame.
_MAX_FRAME_WALK = 6

#: Values never compared with ``==`` to a default: Polars answers with an
#: expression or a frame, and may warn.
_POLARS_OBJECTS = (pl.Expr, pl.DataFrame, pl.LazyFrame, pl.Series)


def _expr_output_name(expr: pl.Expr) -> str | None:
    """Return the alias / output column name of *expr*, or ``None``."""
    try:
        return expr.meta.output_name()
    except Exception:
        return None


def _may_hold_selector(expr: pl.Expr) -> bool:
    """Whether a leaf of *expr* is not a named column and not a literal.

    Such a leaf (``cs.numeric()``, a regex, ``pl.all()``) names its columns
    only against a schema.  The walk costs microseconds; the expansion of
    ``_expr_sources`` costs a plan, so it runs only when this is true.
    """
    try:
        stack = [expr]
        while stack:
            node = stack.pop()
            inputs = node.meta.pop()
            if not inputs and not (node.meta.is_column() or node.meta.is_literal()):
                return True
            stack.extend(inputs)
        return False
    except Exception:
        return True


def _expr_sources(expr: pl.Expr, before: pl.LazyFrame | None = None) -> list[str]:
    """Return the deduplicated list of source columns referenced by *expr*.

    A selector (``cs.numeric()``), a regex or ``pl.all()`` has no root
    names: Polars expands it only against a schema.  With *before* (the
    frame the expression runs on), the expression is expanded against its
    schema and the columns are read from the plan text (LIN-F05).  The
    result is the root names, then the other columns of the plan, so an
    expression that mixes a named column and a selector gives both.  The
    plan text is not a stable Polars interface; a test pins it.
    """
    try:
        names = list(dict.fromkeys(expr.meta.root_names()))
    except Exception:
        return []
    if before is None or not _may_hold_selector(expr):
        return names
    try:
        schema = before.collect_schema()
        plan = pl.LazyFrame(schema=schema).select(expr).explain(optimized=False)
        return names + [c for c in schema.names() if c not in names and f'col("{c}")' in plan]
    except Exception:
        return names


def sub_namespace_class(cls: type, part: str) -> type | None:
    """The class a sub-namespace property of *cls* returns (``adam.onco``)."""
    fget = getattr(getattr(cls, part, None), "fget", None)
    if fget is None:
        return None
    try:
        return type(fget(cls(pl.DataFrame())))
    except Exception:
        return None


def defining_method_path(cls: type, verb: str) -> str:
    """Return the importable ``module.Class.verb`` path of *verb* on *cls*.

    The path names the class in the MRO of *cls* that defines *verb* when
    that class sits in a public module, and *cls* itself when the verb
    comes from a private mixin (``fleet.core._verb_mixin``).  So the path
    stays the same when Fleet moves a verb between its internal mixins.
    A dotted verb (``onco.best_overall_response``) walks the sub-namespace
    properties first.  Lineage records this path in
    ``VariableNode.method``, and the Define-XML ``FormalExpression`` names
    the same one.

    Args:
        cls: The namespace class the verb runs on.
        verb: The method name, dotted for a sub-namespace verb.

    Returns:
        str: The dotted path of the method.

    Examples:
        Name the method an ADaM pipeline runs for ``.duration()``::

            from fleet.adam.namespace import AdamNamespace
            from fleet.core.lineage import defining_method_path

            defining_method_path(AdamNamespace, "duration")
            # "fleet.adam.namespace.AdamNamespace.duration"
            defining_method_path(AdamNamespace, "onco.best_overall_response")
            # "fleet.adam.onco_namespace.OncoNamespace.best_overall_response"
    """
    *path, name = verb.split(".")
    for part in path:
        sub = sub_namespace_class(cls, part)
        if sub is None:
            break
        cls = sub
    else:
        verb = name
    for klass in cls.__mro__:
        if verb in klass.__dict__:
            if any(part.startswith("_") for part in klass.__module__.split(".")):
                break  # a private mixin: name the public namespace class
            return f"{klass.__module__}.{klass.__qualname__}.{verb}"
    return f"{cls.__module__}.{cls.__qualname__}.{verb}"


def _is_yaml_safe(value: Any) -> bool:
    """True when *value* survives a ``yaml.safe_dump`` round-trip losslessly."""
    if value is None or isinstance(value, (str, int, float, bool)):
        return True
    if isinstance(value, (list, tuple)):
        return all(_is_yaml_safe(v) for v in value)
    if isinstance(value, dict):
        return all(isinstance(k, (str, int, float, bool)) for k in value) and all(
            _is_yaml_safe(v) for v in value.values()
        )
    return False


def sanitise_params(params: dict[str, Any]) -> dict[str, Any]:
    """Normalise a captured kwargs dict for lineage storage.

    Drops ``None`` values (the verb default applies) and replaces
    non-YAML-safe values with the :data:`UNSERIALISABLE` sentinel so
    downstream consumers know the call cannot be reproduced from a spec.

    Args:
        params: Raw ``{kwarg: value}`` mapping from a verb call.

    Returns:
        dict: The sanitised copy.
    """
    out: dict[str, Any] = {}
    for key, value in params.items():
        if value is None:
            continue
        if isinstance(value, tuple):
            value = list(value)
        # A copy: the program can change its list after the call.
        out[key] = copy.deepcopy(value) if _is_yaml_safe(value) else UNSERIALISABLE
    return out


def _given_nulls(verb_fn: Any, params: dict[str, Any]) -> dict[str, None]:
    """The arguments given as ``None`` where ``None`` is not the default of the verb.

    ``confirmed_response_flag(max_nr_ne=None)`` is "no limit" and the default
    is 1, so the spec must write ``max_nr_ne: null``.
    """
    try:
        parameters = inspect.signature(verb_fn).parameters
    except (TypeError, ValueError):
        return {}
    return {
        name: None
        for name, value in params.items()
        if value is None and name in parameters and parameters[name].default is not None
    }


def _capture_verb_params(owner: Any, verb: str) -> dict[str, Any] | None:
    """Best-effort capture of the calling verb's keyword arguments.

    Walks up the stack from ``record_lineage``'s caller looking for a
    frame whose function name equals *verb* (verbs call ``_chain``
    either directly or through private helpers).  When found, the
    frame's locals are filtered to the verb's *signature* parameters
    whose current value differs from the declared default, then
    sanitised via :func:`sanitise_params`.  An explicit ``None`` for a
    parameter with another default is kept, so the call can be written
    to a spec as given.

    This mirrors the existing stack-based verb-name fallback: it keeps
    every namespace verb untouched while still giving ``to_spec_yaml()``
    the kwargs it needs.  Verbs owned by the shared mixin pass
    ``params=`` explicitly and never reach this path.

    Returns:
        dict | None: Sanitised params, or ``None`` when the verb frame
            or its signature could not be resolved.
    """
    fn = getattr(type(owner), verb, None)
    if fn is None or not callable(fn):
        return None
    try:
        signature = inspect.signature(fn)
    except (TypeError, ValueError):
        return None

    frame = None
    try:
        frame = sys._getframe(2)  # skip record_lineage → _chain
        for _ in range(_MAX_FRAME_WALK):
            if frame is None:
                return None
            if frame.f_code.co_name == verb:
                break
            frame = frame.f_back
        else:
            return None

        captured: dict[str, Any] = {}
        for name, param in signature.parameters.items():
            if name == "self" or param.kind in (
                inspect.Parameter.VAR_POSITIONAL,
                inspect.Parameter.VAR_KEYWORD,
            ):
                continue
            if name not in frame.f_locals:
                continue
            value = frame.f_locals[name]
            default = param.default
            if default is None or value is None:
                # A Polars frame or expression == None warns: test None by identity.
                if value is default:
                    continue
            elif default is not inspect.Parameter.empty and not isinstance(value, _POLARS_OBJECTS):
                try:
                    if bool(value == default):
                        continue
                except Exception:
                    pass  # rich objects — keep and sanitise
            captured[name] = value
        return {**sanitise_params(captured), **_given_nulls(fn, captured)}
    except Exception:
        return None
    finally:
        del frame  # break the traceback reference cycle


def record_lineage(
    owner: Any,
    exprs: tuple[pl.Expr, ...],
    verb: str | None = None,
    params: dict[str, Any] | None = None,
    before: pl.LazyFrame | None = None,
) -> None:
    """Append one ``VariableNode`` per expression to ``owner._lineage``.

    Called from ``_chain()`` of SDTM/ADaM namespaces.  The verb name is
    passed explicitly by ``_chain()``; when omitted it is recovered from
    the call stack (the function that called ``_chain``).

    Args:
        owner: The namespace instance whose lineage is being extended.
        exprs: The Polars expressions about to be applied via
            ``with_columns``.
        verb: Explicit user-facing verb name.  Preferred over the stack
            fallback — it survives wrapping and misattribution.
        params: Verb keyword arguments to record (already keyed by the
            verb's kwarg names).  When omitted, a best-effort stack
            capture of the verb frame's non-default kwargs is attempted.
        before: The frame the expressions run on; it expands a selector
            or ``pl.all()`` to the columns it reads.
    """
    # Lazy import to avoid circulars at module import time.
    from fleet.core.dag import VariableNode

    if verb is None:
        # stack: [0] this function, [1] _chain, [2] the verb method.
        try:
            verb = inspect.stack()[2].function
        except Exception:
            verb = "unknown"
    if verb.startswith("_"):
        # Internal helpers (e.g. _materialise_then) — not user-facing verbs.
        verb = verb.lstrip("_")

    if params is None:
        params = _capture_verb_params(owner, verb)
    else:
        params = sanitise_params(params)

    method_path = defining_method_path(type(owner), verb)
    domain: str | None = getattr(owner, "_domain", None)
    lineage: list[VariableNode] = list(getattr(owner, "_lineage", []))
    for expr in exprs:
        name = _expr_output_name(expr)
        if not name:
            continue
        lineage.append(
            VariableNode(
                name=name,
                verb=verb,
                sources=_expr_sources(expr, before),
                method=method_path,
                domain=domain,
                params=params,
            )
        )
    owner._lineage = lineage


def lineage_of(namespace: Any) -> list[VariableNode]:
    """Return the accumulated lineage of *namespace* (empty list if none).

    The full history is returned: a target derived more than once has
    one entry per derivation, in pipeline order.  Use
    :func:`latest_lineage_of` for the deduplicated current-state view.
    A frame that ``to_frame()`` returned gives the lineage it carries
    (ADR-0079).
    """
    if isinstance(namespace, pl.DataFrame):
        held = frame_lineage_of(namespace)
        return list(held.nodes) if held is not None else []
    return list(getattr(namespace, "_lineage", []))


def latest_lineage_of(namespace: Any) -> list[VariableNode]:
    """Return lineage deduplicated per target — last write wins.

    Order follows each target's *first* derivation (pipeline order);
    content comes from its *last* derivation, matching what the
    materialised frame actually contains.

    Args:
        namespace: A namespace instance carrying ``_lineage``.

    Returns:
        list[VariableNode]: One node per derived variable.
    """
    latest: dict[str, VariableNode] = {}
    for node in lineage_of(namespace):
        latest[node.name] = node  # dict preserves first-seen key order
    return list(latest.values())


def record_pin_lineage(
    owner: Any,
    target_col: str,
    verb: str,
    source_domain: str,
    source_cols: list[str],
    join_key: list[str],
    relationship: str = "derivation",
) -> None:
    """Append a ``PinDependency`` to ``owner._pin_lineage``.

    Called from cross-domain verbs (e.g. ``study_day``, ``join_adsl``)
    after consuming a pinned domain, so every pin access is automatically
    traced.

    Args:
        owner: The namespace instance.
        target_col: Output column being derived.
        verb: Name of the consuming verb.
        source_domain: Pinned domain that was consulted.
        source_cols: Columns read from the pinned frame.
        join_key: Join key(s) used to align frames.
        relationship: Semantic tag — ``"derivation"``, ``"fk_check"``,
            or ``"carry_forward"``.
    """
    from fleet.core.dag import PinDependency

    pin_dep = PinDependency(
        target_col=target_col,
        target_domain=getattr(owner, "_domain", None),
        verb=verb,
        source_domain=source_domain,
        source_cols=source_cols,
        join_key=join_key,
        relationship=relationship,
    )

    # Append to the separate pin lineage list
    pin_lineage: list[PinDependency] = list(getattr(owner, "_pin_lineage", []))
    pin_lineage.append(pin_dep)
    owner._pin_lineage = pin_lineage

    # Also populate pin_sources on the matching VariableNode in _lineage, on a
    # copy of the node: the parent namespace and sibling branches share it.
    # A record of an earlier chain is not a candidate: it does not change (ADR-0079).
    existing_lineage: list = list(getattr(owner, "_lineage", []))
    for idx in range(len(existing_lineage) - 1, _carried_count(owner) - 1, -1):  # last-write-wins
        vnode = existing_lineage[idx]
        if vnode.name == target_col:
            existing_lineage[idx] = dataclasses.replace(
                vnode, pin_sources=[*vnode.pin_sources, pin_dep]
            )
            owner._lineage = existing_lineage
            break


def pin_lineage_of(namespace: Any) -> list:
    """Return the accumulated pin lineage of *namespace* (empty list if none)."""
    return list(getattr(namespace, "_pin_lineage", []))


def _append_lineage_nodes(ns: Any, drv: Any, targets: list[str] | None = None) -> Any:
    """Inject ``VariableNode`` entries for frame-level / param-level ``Derivation`` s.

    Called from ``_apply_derivation()`` after ``_materialise_then()``, because
    those code paths bypass ``_chain()`` and therefore miss ``record_lineage()``.
    The node's ``spec`` is set to an ``algorithm: derivation`` block whose
    ``callable:`` is the derivation's dotted path, so ``to_spec_yaml()`` round-trips it.

    Args:
        ns:  The namespace instance (already materialised).
        drv: The :class:`~fleet.core.derivation.Derivation` whose ``targets``
             and ``sources`` are to be recorded.
        targets: The columns to record, when they differ from ``drv.targets``
             (the columns the returned frame holds).

    Returns:
        The same namespace instance with ``_lineage`` extended in place.
    """
    from fleet.core.dag import VariableNode

    lineage: list[VariableNode] = list(getattr(ns, "_lineage", []))
    domain: str | None = getattr(ns, "_domain", None)
    spec_block = {"algorithm": "derivation", "callable": drv.dotted_path}
    for t in drv.targets if targets is None else targets:
        lineage.append(
            VariableNode(
                name=t,
                verb="derivation",
                sources=drv.sources,
                method=drv.dotted_path,
                domain=domain,
                spec=dict(spec_block),
                sources_declared=drv.kind != "frame" or bool(drv.sources),
            )
        )
    ns._lineage = lineage
    return ns


def append_verb_node(
    ns: Any, name: str, verb: str, sources: list[str], params: dict[str, Any]
) -> Any:
    """Record one ``VariableNode`` for a verb that bypasses ``_chain()``.

    Verbs that sort, join or materialise (``seq``, ``first_date``,
    ``count_events``, ``merge``, ``merge_adsl``, ``pick``) call this so
    that ``to_spec_yaml()`` sees their target: a spec-expressible call
    writes its block, any other call (an inline ``from_dataset=`` frame)
    writes a TODO stub with a warning.

    Args:
        ns: The namespace the verb returns.
        name: The target column.
        verb: The user-facing verb name.
        sources: Input column names.
        params: The verb keyword arguments, ``target`` included.

    Returns:
        The same namespace with ``_lineage`` extended in place.
    """
    from fleet.core.dag import VariableNode

    lineage: list[VariableNode] = list(getattr(ns, "_lineage", []))
    lineage.append(
        VariableNode(
            name=name,
            verb=verb,
            sources=list(dict.fromkeys(sources)),
            method=defining_method_path(type(ns), verb),
            domain=getattr(ns, "_domain", None),
            params={
                **sanitise_params(params),
                **_given_nulls(getattr(type(ns), verb, None), params),
            },
        )
    )
    ns._lineage = lineage
    return ns


def record_frame_reads(
    ns: Any,
    target: str,
    verb: str,
    frames: Any,
    source_cols: list[str],
    join_key: list[str],
    relationship: str = "derivation",
) -> None:
    """Record a pin read for each frame of *frames* that is a pinned frame.

    ``from_spec`` gives a verb the pinned frame itself (``from_dataset: EX``),
    so the frame is found by identity.  A frame that is not pinned leaves
    no pin record: lineage shows what was read through a pin.

    Args:
        ns: The namespace the verb returns; its target node gets the read.
        target: The column the verb added.
        verb: The user-facing verb name.
        frames: One frame, a list of frames, or ``None``.
        source_cols: Columns read from the frame.
        join_key: Join key(s) used to align the frames.
        relationship: ``"derivation"`` or ``"carry_forward"``.
    """
    pinned: dict[str, tuple[Any, list[str]]] = getattr(ns, "_pinned", {})
    if not pinned or frames is None:
        return
    for frame in frames if isinstance(frames, list) else [frames]:
        name = next((n for n, (df, _) in pinned.items() if df is frame), None)
        if name is not None:
            record_pin_lineage(
                ns,
                target_col=target,
                verb=verb,
                source_domain=name,
                source_cols=list(source_cols),
                join_key=list(join_key),
                relationship=relationship,
            )


#: Row verbs whose call a define.yaml ``row_steps:`` entry can hold (ADR-0034).
ROW_STEP_ALGORITHMS: frozenset[str] = frozenset({"whereclauses", "nodup"})


def record_row_step(ns: Any, verb: str, params: dict[str, Any]) -> Any:
    """Record a verb that adds or removes rows, for ``to_spec_yaml()``.

    The step is anchored ``after`` the variable last derived in the chain,
    so ``from_spec`` runs it at the same place (ADR-0034).  A call a
    define.yaml cannot hold (a ``pl.Expr`` filter, ``derive_param``) is
    recorded as ``algorithm: TODO`` so the frozen file fails until it is
    edited.

    Args:
        ns: The namespace the verb returns.
        verb: The user-facing verb name.
        params: The verb keyword arguments.

    Returns:
        The same namespace with ``_row_steps`` extended in place.
    """
    lineage = getattr(ns, "_lineage", [])
    clean = sanitise_params(params)
    if verb in ROW_STEP_ALGORITHMS and UNSERIALISABLE not in clean.values():
        step: dict[str, Any] = {"algorithm": verb, **clean}
    else:
        step = {"algorithm": "TODO", "verb": verb}
    step["after"] = lineage[-1].name if lineage else None
    ns._row_steps = [*getattr(ns, "_row_steps", []), step]
    # The count of lineage nodes before the step: the order check of
    # to_spec_yaml() needs the place of the step, and a name can be derived twice.
    ns._row_step_at = [*getattr(ns, "_row_step_at", []), len(lineage)]
    return ns


# ---------------------------------------------------------------------- #
# The lineage follows the frame (ADR-0079)                                #
# ---------------------------------------------------------------------- #

#: The verb of the record for a column that native Polars added or changed
#: between two chains.  No spec block can hold it: ``to_spec_yaml()`` writes a stub.
NATIVE_VERB = "polars"


class ChainEnd(NamedTuple):
    """Where one chain ended in a lineage: each ``to_frame()`` adds one.

    Attributes:
        domain: The dataset name the chain gave itself, or ``None``.
        nodes: The count of variable records at the end of the chain.
        pins: The count of pin reads at the end of the chain.
        row_steps: The count of row steps at the end of the chain.
        schema: The columns of the frame at the end of the chain.
    """

    domain: str | None
    nodes: int
    pins: int
    row_steps: int
    schema: dict[str, pl.DataType]


@dataclasses.dataclass(frozen=True)
class FrameLineage:
    """The lineage of a chain at one moment: a value that nothing changes.

    ``to_frame()`` gives one to the frame it returns.  A later chain reads
    it and adds its own records after it; the records it holds stay as they
    are, so two chains on one frame share no later record.

    Attributes:
        standard: ``"sdtm"`` or ``"adam"``: only a chain of the same
            standard continues the lineage.
        nodes: The variable records, in pipeline order.
        pin_lineage: The pin reads, in pipeline order.
        row_steps: The row steps (ADR-0034).
        row_step_at: The count of records before each row step.
        codelists: The codelists that CT verbs froze.
        root_schema: The columns at the start of the first chain.
        chains: The end of each chain, the last one included.
    """

    standard: str
    nodes: tuple[VariableNode, ...]
    pin_lineage: tuple[PinDependency, ...]
    row_steps: tuple[dict[str, Any], ...]
    row_step_at: tuple[int, ...]
    codelists: dict[str, dict | None]
    root_schema: dict[str, pl.DataType]
    chains: tuple[ChainEnd, ...]

    @property
    def schema(self) -> dict[str, pl.DataType]:
        """The columns of the frame at this moment."""
        return self.chains[-1].schema

    @property
    def domain(self) -> str | None:
        """The dataset name that the last named chain gave, or ``None``."""
        return next((end.domain for end in reversed(self.chains) if end.domain), None)


class _FrameRegistry:
    """The lineage of each live frame, by identity.

    A Polars frame has no place for metadata, so the registry holds it
    apart, keyed on ``id(frame)``.  A weak reference guards the entry: it
    goes when the frame goes, and a new frame that gets the same ``id``
    never reads the entry of a dead one.
    """

    def __init__(self) -> None:
        self._held: dict[int, tuple[weakref.ref[pl.DataFrame], FrameLineage]] = {}

    def put(self, frame: pl.DataFrame, lineage: FrameLineage) -> None:
        key = id(frame)

        def _drop(ref: weakref.ref[pl.DataFrame]) -> None:
            held = self._held.get(key)
            if held is not None and held[0] is ref:
                del self._held[key]

        self._held[key] = (weakref.ref(frame, _drop), lineage)

    def get(self, frame: pl.DataFrame) -> FrameLineage | None:
        held = self._held.get(id(frame))
        return held[1] if held is not None and held[0]() is frame else None


_FRAMES = _FrameRegistry()


def frame_lineage_of(frame: pl.DataFrame) -> FrameLineage | None:
    """Return the lineage that *frame* carries, or ``None``.

    Only the frame object that ``to_frame()`` returned carries one.  A
    Polars operation on it (``filter``, ``sort``, ``join``,
    ``with_columns``) returns a new frame that carries none.

    Args:
        frame: A Polars DataFrame.

    Returns:
        FrameLineage | None: The lineage, or ``None``.

    Examples:
        Read the lineage of a collected frame::

            adsl = dm.adam.assign("TRT01P", source="ARM").to_frame()
            frame_lineage_of(adsl).nodes[0].name
            # "TRT01P"
            frame_lineage_of(adsl.filter(pl.col("AGE") > 65)) is None
            # True
    """
    return _FRAMES.get(frame)


def _carried_count(ns: Any) -> int:
    """The count of records that *ns* got from an earlier chain."""
    carried: FrameLineage | None = getattr(ns, "_carried", None)
    return len(carried.nodes) if carried is not None else 0


def root_columns(ns: Any) -> set[str] | None:
    """The columns at the start of the first chain of *ns*.

    Only they can be a carry-through or a Predecessor in ``to_spec_yaml()``.
    """
    carried: FrameLineage | None = getattr(ns, "_carried", None)
    if carried is not None:
        return set(carried.root_schema)
    root = getattr(ns, "_root_lazy", None)
    return set(root.collect_schema().names()) if root is not None else None


def dataset_name(ns: Any) -> str | None:
    """The dataset name of the chain *ns*: its own, or that of the chain it continues."""
    carried: FrameLineage | None = getattr(ns, "_carried", None)
    return getattr(ns, "_domain", None) or (carried.domain if carried is not None else None)


def snapshot_lineage(ns: Any, schema: Any = None) -> FrameLineage:
    """Return the lineage of the chain *ns* as a :class:`FrameLineage`.

    Args:
        ns: A namespace instance.
        schema: The schema of the collected frame, when the caller has it.

    Returns:
        FrameLineage: The value that ``to_frame()`` gives to its frame.
    """
    carried: FrameLineage | None = getattr(ns, "_carried", None)
    nodes = tuple(getattr(ns, "_lineage", ()))
    pins = tuple(getattr(ns, "_pin_lineage", ()))
    row_steps = tuple(getattr(ns, "_row_steps", ()))
    end = ChainEnd(
        domain=getattr(ns, "_domain", None),
        nodes=len(nodes),
        pins=len(pins),
        row_steps=len(row_steps),
        schema=dict(schema if schema is not None else ns._lazy.collect_schema()),
    )
    if carried is not None:
        root_schema = carried.root_schema
    else:
        root_schema = dict(getattr(ns, "_root_lazy", ns._lazy).collect_schema())
    return FrameLineage(
        standard=ns._VALIDATE_STANDARD,
        nodes=nodes,
        pin_lineage=pins,
        row_steps=row_steps,
        row_step_at=tuple(getattr(ns, "_row_step_at", ())),
        codelists=dict(getattr(ns, "_frozen_codelists", {})),
        root_schema=root_schema,
        chains=(*(carried.chains if carried is not None else ()), end),
    )


def stamp_frame(ns: Any, frame: pl.DataFrame) -> None:
    """Give the lineage of the chain *ns* to *frame*, the frame it collected."""
    _FRAMES.put(frame, snapshot_lineage(ns, frame.schema))


def carry_lineage(ns: Any, lineage: FrameLineage) -> None:
    """Start the chain *ns* with *lineage*, in place: the caller owns *ns*.

    The records of *lineage* come first, unchanged.  A column of the frame
    that *lineage* does not hold, or holds with another type, was added or
    changed in native Polars after ``to_frame()``: it gets a record of
    :data:`NATIVE_VERB`, so the earlier record is not read as its method.
    Fleet compares the names and the types, not the values.  The chain
    does not take the dataset name of *lineage*: a chain with no name of
    its own belongs to the dataset that is named later.
    """
    from fleet.core.dag import VariableNode

    native = [
        VariableNode(
            name=name,
            verb=NATIVE_VERB,
            sources=[],
            method=NATIVE_VERB,
            domain=getattr(ns, "_domain", None),
            sources_declared=False,
        )
        for name, dtype in ns._lazy.collect_schema().items()
        if lineage.schema.get(name) != dtype
    ]
    ns._carried = lineage
    ns._lineage = [*lineage.nodes, *native]
    ns._pin_lineage = list(lineage.pin_lineage)
    ns._row_steps = list(lineage.row_steps)
    ns._row_step_at = list(lineage.row_step_at)
    ns._frozen_codelists = dict(lineage.codelists)


def adopt_lineage(ns: Any, frame: Any) -> None:
    """Continue on the chain *ns* the lineage that *frame* carries.

    Each namespace calls this when a chain starts.  Only a chain of the
    same standard continues the lineage: an ADaM chain on an SDTM frame
    starts a new dataset, and the SDTM frame is its source.
    """
    if not isinstance(frame, pl.DataFrame):
        return
    lineage = _FRAMES.get(frame)
    if lineage is not None and lineage.standard == ns._VALIDATE_STANDARD:
        carry_lineage(ns, lineage)


def chain_numbers(ns: Any) -> tuple[list[int], list[int]] | None:
    """The chain of each record and of each pin read of *ns*, counted from 0.

    ``None`` when the chain carries nothing from an earlier chain:
    ``trail()`` then shows no chain column.
    """
    carried: FrameLineage | None = getattr(ns, "_carried", None)
    if carried is None or not (carried.nodes or carried.pin_lineage):
        return None

    def _chains(count: int, ends: list[int]) -> list[int]:
        return [sum(end <= i for end in ends) for i in range(count)]

    return (
        _chains(len(getattr(ns, "_lineage", ())), [end.nodes for end in carried.chains]),
        _chains(len(getattr(ns, "_pin_lineage", ())), [end.pins for end in carried.chains]),
    )


def _starts_with(ns: Any, held: FrameLineage) -> bool:
    """Whether the lineage of *ns* starts with each record, pin read and row step of *held*."""
    pairs = (
        (getattr(ns, "_lineage", []), held.nodes),
        (getattr(ns, "_pin_lineage", []), held.pin_lineage),
        (getattr(ns, "_row_steps", []), held.row_steps),
    )
    return all(
        len(theirs) <= len(mine) and all(a is b for a, b in zip(mine, theirs, strict=False))
        for mine, theirs in pairs
    )


def own_lineage(
    ns: Any, dataset: str | None, predecessor: Any = None, *, named_only: bool = False
) -> Any:
    """Return *ns* without the records of another dataset.

    The lineage follows the frame, so a dataset built on the frame of
    another dataset (ADTTE on ADAE) starts with the records of that
    dataset.  They are the method of the other dataset, not of this one.
    Fleet knows where this dataset starts in two ways, and takes the later
    place:

    * after the last carried chain that has another dataset name than
      *dataset*.  A chain with no name belongs to this dataset, unless
      *named_only* is true (``from_spec``: a define is replayed on the
      frame of its input, so only a chain with the same name is continued);
    * after the lineage of *predecessor*, when the lineage of *ns* starts
      with it.

    Args:
        ns: A namespace instance.
        dataset: The name of the dataset the chain builds, when known.
        predecessor: The frame of the predecessor dataset, when known.
        named_only: Leave out a carried chain with no dataset name too.

    Returns:
        *ns* when every record is of this dataset; if not, a copy that
        starts after the records of the other dataset.
    """
    carried: FrameLineage | None = getattr(ns, "_carried", None)
    if carried is None:
        return ns
    starts: list[ChainEnd] = []
    if dataset:
        for end in reversed(carried.chains):
            same = end.domain is not None and end.domain.upper() == dataset.upper()
            if not same and (named_only or end.domain is not None):
                starts.append(end)
                break
    if isinstance(predecessor, pl.DataFrame):
        held = _FRAMES.get(predecessor)
        if held is not None and held.standard == carried.standard and _starts_with(ns, held):
            starts.append(held.chains[-1])
    if not starts:
        return ns
    # Each candidate is the end of a chain of this lineage: the later one wins.
    start = max(starts, key=lambda end: (end.nodes, end.pins, end.row_steps))
    new = copy.copy(ns)
    new._carried = None
    new._root_lazy = pl.LazyFrame(schema=start.schema)
    new._lineage = list(getattr(ns, "_lineage", []))[start.nodes :]
    new._pin_lineage = list(getattr(ns, "_pin_lineage", []))[start.pins :]
    kept_at = list(getattr(ns, "_row_step_at", []))[start.row_steps :]
    # A step with no record of this dataset before it has no anchor: the
    # record it followed is of the other dataset.
    new._row_steps = [
        {**step, "after": None} if at == start.nodes else step
        for step, at in zip(
            list(getattr(ns, "_row_steps", []))[start.row_steps :], kept_at, strict=True
        )
    ]
    new._row_step_at = [at - start.nodes for at in kept_at]
    return new
