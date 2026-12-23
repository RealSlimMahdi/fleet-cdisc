"""Single source of truth for spec-executable derivations: the verb is the algorithm.

Every verb a define.yaml can run is declared **once** here with
:func:`spec_verb`.  The ``algorithm:`` value of a ``derivation:`` block is
the verb name, and the YAML keys are the keyword arguments of the verb
(ADR-0008).  The rule for the programmer: remove ``.verb("TARGET", `` and
the last ``)``; what stays is the YAML block.

From the verb signature, read on first lookup, Fleet derives:

* the strict per-verb **Pydantic model** (required fields required,
  ``extra="forbid"``, so a typo like ``recod_map`` is a validation error,
  not a silent column of nulls);
* the **YAML type** of every key, through a fixed table: a Polars
  expression is an expression string, a frame is the name of a pinned
  dataset, a codelist class is a codelist id, a ``@derivation`` object is
  its registered name or dotted path;
* the table-driven ``from_spec`` executor and the reverse mapping that
  ``to_spec_yaml()`` and the static converter apply;
* the ``derivation`` section of the published JSON schema and the
  machine-checked coverage matrix (verb ↔ ``SPEC_UNSUPPORTED``).

A declaration says only what a signature cannot say: the keyword arguments
kept out of the spec, the ones that exclude each other, the ones the spec
requires although the verb has a default, which argument is the input
column, and the Define-XML method text.

The registry names the verbs: :func:`algorithm_names` lists the
``algorithm:`` values of each standard.  There is no separate enum.

Examples:
    Validate and execute one spec variable::

        from fleet.core import spec_registry

        var = spec_registry.parse_variable_spec(
            "adam",
            {"target": "CHG", "algorithm": "chg", "aval": "AVAL", "base": "BASE"},
        )
        ns = spec_registry.execute_variable(vs_df.adam, var)
        result = ns.to_frame()
"""

from __future__ import annotations

import builtins
import collections.abc
import difflib
import inspect
import keyword
import re
import types
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from typing import (
    Annotated,
    Any,
    ClassVar,
    Literal,
    TypedDict,
    Union,
    get_args,
    get_origin,
    get_type_hints,
    is_typeddict,
)

import polars as pl
from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, create_model, model_validator

from fleet.core._method_text import METHOD_TEXT

__all__ = [
    "INLINE_ONLY",
    "PIPELINE_STEPS",
    "SPEC_UNSUPPORTED",
    "InlineOnly",
    "SpecAlgorithm",
    "SpecField",
    "SpecVariableBase",
    "algorithm_names",
    "algorithms",
    "coverage_matrix",
    "derivation_from_lineage",
    "execute_variable",
    "get_algorithm",
    "inline_only",
    "is_identity_copy",
    "model_for",
    "parse_variable_spec",
    "registered_name",
    "render_formal_expression",
    "render_method_text",
    "spec_algorithms",
    "spec_verb",
    "suggest_algorithm",
    "variable_spec_union",
    "with_codelist",
]


# --------------------------------------------------------------------- #
# Declaration dataclasses                                                #
# --------------------------------------------------------------------- #


#: ``(block, name of a column for the reader) -> text`` (``core/_method_text.py``).
MethodText = Callable[[Mapping[str, Any], Callable[[str], str]], str]


@dataclass(frozen=True)
class SpecField:
    """One YAML key of a verb, derived from the verb signature (ADR-0008).

    Args:
        name: The YAML key.  The keyword argument without a trailing
            underscore that avoids a Python keyword (``else_`` is ``else``).
        kwarg: The keyword argument of the verb the value is passed to.
        annotation: The YAML type: the Python type after the conversion
            table (an expression is a string, a frame is a pin name).
        required: Whether the key must be present in the spec.
        default: The default the verb applies when the key is omitted.
        convert: Dispatch-time conversion: ``"pin"`` resolves a pinned
            dataset name, ``"expr"`` parses an expression string.
        description: The ``Args:`` line of the verb docstring.
        extra: True for a spec-only key that is not a keyword of the verb
            (``callable`` on ``derivation``, ``targets`` on ``pick``).
    """

    name: str
    kwarg: str
    annotation: Any
    required: bool
    default: Any = None
    convert: str | None = None
    description: str = ""
    extra: bool = False


@dataclass(frozen=True)
class SpecAlgorithm:
    """A spec-executable verb: what the signature cannot say, plus the derived fields.

    Args:
        name: The ``algorithm:`` value in YAML. It is the verb name.
        standard: ``"sdtm"`` or ``"adam"``.
        verb: Namespace method the algorithm drives. Dotted for a
            sub-namespace verb (``onco.best_overall_response``).
        params: The derived :class:`SpecField` entries, in signature order.
        exclude: Keyword arguments kept out of the spec.
        exclusive: Keyword arguments of which at most one may be given.
        one_of: Keyword arguments of which exactly one must be given.
        required: Keyword arguments the spec requires although the verb
            has a default (the spec may be stricter, never looser).
        target_default: Keyword arguments that take the variable name
            when omitted (a carry-through ``source``).
        identity: The keyword that names the input column; when its
            value is the target the derivation is an in-place operation,
            exempt from the ``from_spec`` overwrite guard.
        extra: Spec-only fields as ``(name, annotation, default)``.
        takes_target: Whether the verb receives the variable name as its
            first positional argument.
        overwrite_guard: Whether the ``from_spec`` overwrite guard applies.
        dispatch: Optional custom executor ``(ns, var) -> ns``.
        description: One-line description for docs and the JSON schema.
        fixed_target: The variable a verb with no target argument always
            writes (``tte.aval`` writes AVAL).  Another column it adds
            (AVALU) is a by-product.
        by_products: The other columns the verb writes, each with the
            keyword that turns it on (``tte.aval`` writes AVALU with
            ``avalu``).  The overwrite guard checks them too.
        default_target: The default of the target argument, read from the
            signature (``pk.evid`` writes EVID).
        method_text: Define-XML ``MethodDef`` text shapes as
            ``(keys, template)`` pairs: the first shape whose keys are all
            given in the block renders, so one verb keeps the standards
            vocabulary a reviewer reads ("mapped to controlled
            terminology" when ``ct`` is given).  Or a function of the block
            with its defaults filled, when the text depends on the value of
            a key (``inclusive: false``).  Review as content.
    """

    name: str
    standard: str
    verb: str
    params: tuple[SpecField, ...] = ()
    exclude: tuple[str, ...] = ()
    exclusive: tuple[str, ...] = ()
    one_of: tuple[str, ...] = ()
    required: tuple[str, ...] = ()
    target_default: tuple[str, ...] = ()
    identity: str | None = None
    extra: tuple[tuple[str, Any, Any], ...] = ()
    takes_target: bool = True
    overwrite_guard: bool = True
    dispatch: Callable[[Any, SpecVariableBase], Any] | None = None
    description: str = ""
    fixed_target: str | None = None
    by_products: tuple[tuple[str, str], ...] = ()
    default_target: str | None = None
    method_text: tuple[tuple[frozenset[str], str], ...] | MethodText = ()


# --------------------------------------------------------------------- #
# Generated model machinery                                               #
# --------------------------------------------------------------------- #

#: Variable-level metadata accepted on every algorithm model.  These keys
#: are merged in from the variable entry of a define.yaml (label, origin,
#: role, evaluator) and are legitimate on any derivation.
_META_FIELDS: tuple[str, ...] = ("label", "origin", "role", "evaluator")

#: Keyword arguments no spec exposes: validators and runtime switches.
_ALWAYS_EXCLUDED: frozenset[str] = frozenset(
    {"ct_validator", "validate_values", "check_uniqueness"}
)


class SpecVariableBase(BaseModel):
    """Base of every generated per-verb model."""

    model_config = ConfigDict(extra="forbid")

    _algo: ClassVar[SpecAlgorithm]

    target: str

    @model_validator(mode="after")
    def _check_argument_groups(self) -> SpecVariableBase:
        """Enforce the ``exclusive`` and ``one_of`` groups of the declaration.

        An explicit ``null`` on an optional key is refused: it reads as the
        key left out, so ``assign`` with ``value: null`` would copy the
        column, while the verb refuses ``assign(value=None)`` (ADR-0007).
        A required key that takes ``None`` (``end_date: null``) keeps it, and
        so does a key with a default that is not ``None``: there ``null`` is
        a value of its own (``shift`` with ``missing_value: null``).
        """
        algo = type(self)._algo
        if algo.fixed_target and self.target != algo.fixed_target:
            raise ValueError(
                f"{algo.name} writes {algo.fixed_target}, not {self.target}. "
                f"Put the block on the variable {algo.fixed_target}."
            )
        nulls = sorted(
            f.name
            for f in algo.params
            if not f.required
            and f.default is None
            and f.kwarg in self.model_fields_set
            and getattr(self, f.kwarg, None) is None
        )
        if nulls:
            raise ValueError(
                f"{', '.join(nulls)}: null is not a value. Remove the key; to set a "
                "missing value use algorithm: derivation with expression: "
                "pl.lit(None).cast(pl.String)."
            )
        given = {f.kwarg for f in algo.params if getattr(self, f.kwarg, None) is not None}
        if algo.exclusive and len(given & set(algo.exclusive)) > 1:
            raise ValueError(f"{', '.join(algo.exclusive)} exclude each other; give one of them.")
        if algo.one_of and len(given & set(algo.one_of)) != 1:
            raise ValueError(f"exactly one of {', '.join(algo.one_of)} is required.")
        return self


def _model_name(algo: SpecAlgorithm) -> str:
    prefix = "SDTM" if algo.standard == "sdtm" else "ADAM"
    camel = "".join(part.capitalize() for part in re.split(r"[._]", algo.name))
    return f"{prefix}{camel}Spec"


def _build_model(algo: SpecAlgorithm) -> type[SpecVariableBase]:
    """Generate the strict Pydantic model for one verb."""
    fields: dict[str, Any] = {
        "algorithm": (Literal[algo.name], Field(..., description=algo.description or None)),
    }
    for f in algo.params:
        default = ... if f.required else f.default
        alias = f.name if f.name != f.kwarg else None
        fields[f.kwarg] = (
            f.annotation,
            Field(default, alias=alias, description=f.description or None),
        )
    for meta in _META_FIELDS:
        fields.setdefault(meta, (str | None, Field(None)))
    model = create_model(_model_name(algo), __base__=SpecVariableBase, **fields)
    model._algo = algo
    return model


# --------------------------------------------------------------------- #
# Reading the verb signature                                              #
# --------------------------------------------------------------------- #

_SECTION_RE = re.compile(r"^[A-Z][A-Za-z ]*:\s*$")
_ARG_RE = re.compile(r"^(\*{0,2}\w+)(?:\s*\([^)]*\))?:\s*(.*)$")
# A full stop then a space ends a sentence, unless it closes "e.g.", "i.e.", "etc." or "vs.".
_SENTENCE_END_RE = re.compile(r"(?<!\be\.g)(?<!\bi\.e)(?<!\betc)(?<!\bvs)\. ")
_FRAME_TYPES: tuple[type, ...] = (pl.DataFrame, pl.LazyFrame)


def _namespace_class(standard: str) -> type | None:
    """The namespace class whose methods the *standard*'s verbs are.

    Imported here, not at module load: the namespaces import this module.
    """
    if standard == "sdtm":
        from fleet.sdtm.namespace import SDTMNamespace

        return SDTMNamespace
    if standard == "adam":
        from fleet.adam.namespace import AdamNamespace

        return AdamNamespace
    return None


class _AnyForUnknownNames(dict):
    """Namespace for annotation evaluation: a name imported under ``TYPE_CHECKING`` is ``Any``."""

    def __missing__(self, name: str) -> Any:
        return getattr(builtins, name, Any)


def _eval_annotation(annotation: Any, fn: Any) -> Any:
    """Resolve a (possibly string) annotation in the namespace of *fn*.

    The namespaces import ``Callable``, ``Derivation`` or ``CTValidator``
    under ``TYPE_CHECKING`` only, so those names are missing at run time.
    ``Callable`` is restored (the lambda form is dropped from the YAML type)
    and any other missing name reads as ``Any``.
    """
    if annotation is inspect.Parameter.empty:
        return Any
    if not isinstance(annotation, str):
        return annotation
    namespace = _AnyForUnknownNames(getattr(fn, "__globals__", {}))
    namespace.setdefault("Callable", collections.abc.Callable)
    try:
        return eval(annotation, {"__builtins__": __builtins__}, namespace)  # noqa: S307
    except Exception:
        return Any


def _namespace_method(standard: str, verb: str) -> Any | None:
    """The function behind *verb* on the *standard*'s namespace.

    A dotted verb walks the sub-namespace properties through their return
    annotations (``adam.onco.best_overall_response``).
    """
    cls = _namespace_class(standard)
    if cls is None:
        return None
    *path, name = verb.split(".")
    for part in path:
        prop = getattr(cls, part, None)
        fget = getattr(prop, "fget", None)
        if fget is None:
            return None
        sub = _eval_annotation(inspect.signature(fget).return_annotation, fget)
        if sub is Any or not isinstance(sub, type):
            # A TYPE_CHECKING-only annotation: ask the property on an empty frame.
            try:
                sub = type(fget(cls(pl.DataFrame())))
            except Exception:
                return None
        cls = sub
    fn = getattr(cls, name, None)
    return fn if callable(fn) else None


def _docstring_arg_descriptions(fn: Any) -> dict[str, str]:
    """First sentence of each ``Args:`` entry of a Google-style docstring."""
    doc = inspect.getdoc(fn) or ""
    out: dict[str, str] = {}
    in_args = False
    current: str | None = None
    for line in doc.splitlines():
        stripped = line.strip()
        if _SECTION_RE.match(stripped):
            in_args = stripped == "Args:"
            current = None
            continue
        if not in_args or not stripped:
            continue
        indent = len(line) - len(line.lstrip())
        m = _ARG_RE.match(stripped)
        if m and indent <= 4:
            current = m.group(1).lstrip("*")
            out[current] = m.group(2).strip()
        elif current is not None:
            out[current] = f"{out[current]} {stripped}".strip()
    for name, text in out.items():
        end = _SENTENCE_END_RE.search(text)
        out[name] = text[: end.start() + 1] if end else text
    return out


def _is_callable_type(tp: Any) -> bool:
    return tp is Callable or get_origin(tp) is collections.abc.Callable


def _yaml_type(tp: Any) -> tuple[Any, str | None]:
    """The YAML type of a Python annotation, and the conversion it needs.

    The table of ADR-0008: a Polars expression is an expression string, a
    frame is the name of a pinned dataset, a codelist class is a codelist
    id.  A zero-argument callable (the lambda form) stays inline-only and
    is dropped from the union.  A string form the verb already parses needs
    no conversion.
    """
    if tp is pl.Expr:
        return str, "expr"
    if tp in _FRAME_TYPES:
        return str, "pin"
    if tp is type:
        return str, None
    if is_typeddict(tp):
        # A dict of fixed keys (a case_when branch): each key gets its YAML type.
        keys = {k: _yaml_type(v)[0] for k, v in get_type_hints(tp).items()}
        yaml_dict = TypedDict(tp.__name__, keys)  # type: ignore[misc]
        yaml_dict.__pydantic_config__ = ConfigDict(extra="forbid")  # type: ignore[attr-defined]
        return yaml_dict, None
    origin = get_origin(tp)
    if origin in (Union, types.UnionType):
        members: list[Any] = []
        kinds: set[str] = set()
        args = [arg for arg in get_args(tp) if not _is_callable_type(arg)]
        for arg in args:
            yt, kind = _yaml_type(arg)
            if kind:
                kinds.add(kind)
            if yt not in members:
                members.append(yt)
        if str in args or list[str] in args:
            kinds.discard("expr")  # the verb parses the string form itself
        yaml_tp = Union[tuple(members)] if len(members) > 1 else members[0]  # noqa: UP007
        return yaml_tp, (kinds.pop() if len(kinds) == 1 else None)
    if origin is list and get_args(tp):
        inner, kind = _yaml_type(get_args(tp)[0])
        return list[inner], kind  # type: ignore[valid-type]
    return tp, None


def _yaml_name(kwarg: str) -> str:
    """``else_`` is written ``else`` in YAML: one trailing underscore goes."""
    if kwarg.endswith("_") and keyword.iskeyword(kwarg[:-1]):
        return kwarg[:-1]
    return kwarg


def _fields_from_signature(algo: SpecAlgorithm, fn: Any) -> tuple[SpecField, ...]:
    """Derive the YAML keys of *algo* from the signature of its verb."""
    sig = inspect.signature(fn)
    docs = _docstring_arg_descriptions(fn)
    params = [p for name, p in sig.parameters.items() if name != "self"]
    if algo.takes_target and params:
        params = params[1:]
    excluded = _ALWAYS_EXCLUDED | set(algo.exclude)
    fields: list[SpecField] = []
    for p in params:
        if p.kind in (p.VAR_POSITIONAL, p.VAR_KEYWORD) or p.name in excluded:
            continue
        annotation, convert = _yaml_type(_eval_annotation(p.annotation, fn))
        has_default = p.default is not p.empty
        if p.name in algo.target_default:
            required, default = False, None
            annotation = annotation | None if annotation is not Any else annotation
        else:
            required = not has_default or p.name in algo.required
            default = None if required else p.default
        fields.append(
            SpecField(
                name=_yaml_name(p.name),
                kwarg=p.name,
                annotation=annotation,
                required=required,
                default=default,
                convert=convert,
                description=docs.get(p.name, ""),
            )
        )
    for name, annotation, default in algo.extra:
        fields.append(
            SpecField(name, name, annotation, required=False, default=default, extra=True)
        )
    return tuple(fields)


# --------------------------------------------------------------------- #
# Registry storage & registration                                         #
# --------------------------------------------------------------------- #

_DECLARED: dict[str, dict[str, SpecAlgorithm]] = {"sdtm": {}, "adam": {}}
_RESOLVED: dict[tuple[str, str], SpecAlgorithm] = {}
_MODELS: dict[tuple[str, str], type[SpecVariableBase]] = {}
_ADAPTERS: dict[str, TypeAdapter] = {}


def spec_verb(
    verb: str,
    *,
    standard: str,
    exclude: tuple[str, ...] = (),
    exclusive: tuple[str, ...] = (),
    one_of: tuple[str, ...] = (),
    required: tuple[str, ...] = (),
    target_default: tuple[str, ...] = (),
    identity: str | None = None,
    extra: tuple[tuple[str, Any, Any], ...] = (),
    takes_target: bool = True,
    overwrite_guard: bool = True,
    dispatch: Callable[[Any, SpecVariableBase], Any] | None = None,
    description: str = "",
    fixed_target: str | None = None,
    by_products: tuple[tuple[str, str], ...] = (),
    method_text: tuple[tuple[set[str] | frozenset[str], str], ...] | MethodText = (),
) -> SpecAlgorithm:
    """Declare that *verb* can run from a define.yaml (single source of truth).

    The YAML keys come from the verb signature on first lookup, so the
    declaration states only what the signature cannot say.

    Args:
        verb: The verb name, which is the ``algorithm:`` value in YAML.
            Dotted for a sub-namespace verb.
        standard: ``"sdtm"`` or ``"adam"``.
        exclude: Keyword arguments kept out of the spec.
        exclusive: Keyword arguments of which at most one may be given.
        one_of: Keyword arguments of which exactly one must be given.
        required: Keyword arguments the spec requires although the verb
            has a default.
        target_default: Keyword arguments that take the variable name
            when omitted.
        identity: The keyword that names the input column.
        extra: Spec-only fields as ``(name, annotation, default)``.
        takes_target: Whether the verb takes the target name positionally.
        overwrite_guard: Whether the overwrite guard applies to *target*.
        dispatch: Custom executor for non-tabular call shapes.
        description: One-line description for docs and the JSON schema.
        fixed_target: The variable a verb with no target argument writes.
        by_products: Other columns it writes, ``(column, keyword)``.
        method_text: Define-XML text shapes, ``(keys, template)``, or a
            function of the block with its defaults filled and of the
            name of a variable for the reader.

    Returns:
        SpecAlgorithm: The declaration (fields resolved on first lookup).

    Raises:
        ValueError: If *verb* is already registered for *standard*.

    Examples:
        Declare the ``chg`` verb for ADaM specs::

            spec_verb(
                "chg",
                standard="adam",
                description="Change from baseline (AVAL - BASE).",
                method_text=((set(), "Change from baseline: {aval} - {base}."),),
            )
    """
    if verb in _DECLARED[standard]:
        raise ValueError(f"Algorithm '{verb}' is already registered for {standard}.")
    algo = SpecAlgorithm(
        name=verb,
        standard=standard,
        verb=verb,
        exclude=exclude,
        exclusive=exclusive,
        one_of=one_of,
        required=required,
        target_default=target_default,
        identity=identity,
        extra=extra,
        takes_target=takes_target,
        overwrite_guard=overwrite_guard,
        dispatch=dispatch,
        description=description,
        fixed_target=fixed_target,
        by_products=by_products,
        method_text=method_text
        if callable(method_text)
        else tuple((frozenset(keys), text) for keys, text in method_text),
    )
    _DECLARED[standard][verb] = algo
    _ADAPTERS.pop(standard, None)
    return algo


def _resolved(declared: SpecAlgorithm) -> SpecAlgorithm:
    """The declaration with its fields read from the verb signature (cached)."""
    key = (declared.standard, declared.name)
    if key not in _RESOLVED:
        fn = _namespace_method(declared.standard, declared.verb)
        if fn is None:
            raise LookupError(
                f"spec_verb({declared.verb!r}, standard={declared.standard!r}): "
                f"the {declared.standard} namespace has no such verb."
            )
        first = next((p for n, p in inspect.signature(fn).parameters.items() if n != "self"), None)
        default = first.default if declared.takes_target and first is not None else None
        _RESOLVED[key] = replace(
            declared,
            params=_fields_from_signature(declared, fn),
            default_target=default if isinstance(default, str) else None,
        )
    return _RESOLVED[key]


# --------------------------------------------------------------------- #
# Lookup / validation API                                                 #
# --------------------------------------------------------------------- #


def get_algorithm(standard: str, name: str) -> SpecAlgorithm | None:
    """Return the verb registered under *name* for *standard*, else None."""
    declared = _DECLARED.get(standard, {}).get(name)
    return None if declared is None else _resolved(declared)


def algorithms(standard: str) -> list[SpecAlgorithm]:
    """Return the resolved declarations for *standard*, in registration order."""
    return [_resolved(a) for a in _DECLARED[standard].values()]


def algorithm_names(standard: str) -> list[str]:
    """Return the sorted ``algorithm:`` values for *standard*."""
    return sorted(_DECLARED[standard])


def spec_algorithms(standard: str) -> list[str]:
    """Return the sorted ``algorithm:`` values a ``define.yaml`` accepts for *standard*.

    Args:
        standard: ``"sdtm"`` or ``"adam"``, in any letter case.

    Returns:
        list[str]: The algorithm names, sorted.

    Raises:
        ValueError: If *standard* is not ``"sdtm"`` or ``"adam"``.

    Examples:
        List the SDTM algorithms::

            import fleet

            names = fleet.spec_algorithms("SDTM")
    """
    key = standard.lower() if isinstance(standard, str) else standard
    if key not in _DECLARED:
        raise ValueError(f"Unknown standard {standard!r}: use 'sdtm' or 'adam'.")
    return algorithm_names(key)


def model_for(standard: str, name: str) -> type[SpecVariableBase]:
    """Return the generated Pydantic model for the verb *name*."""
    algo = get_algorithm(standard, name)
    if algo is None:
        raise KeyError(f"No {standard} spec algorithm named '{name}'.")
    key = (standard, algo.name)
    if key not in _MODELS:
        _MODELS[key] = _build_model(algo)
    return _MODELS[key]


def variable_spec_union(standard: str) -> Any:
    """Return the discriminated union of all verb models for *standard*."""
    models = tuple(model_for(standard, name) for name in _DECLARED[standard])
    return Annotated[Union[models], Field(discriminator="algorithm")]  # noqa: UP007


def _adapter(standard: str) -> TypeAdapter:
    if standard not in _ADAPTERS:
        _ADAPTERS[standard] = TypeAdapter(variable_spec_union(standard))
    return _ADAPTERS[standard]


def parse_variable_spec(standard: str, data: Mapping[str, Any]) -> SpecVariableBase:
    """Validate a raw spec dict into its per-verb model.

    Args:
        standard: ``"sdtm"`` or ``"adam"``.
        data: Mapping with at least ``target`` and ``algorithm`` keys plus
            the keyword arguments of the verb.

    Returns:
        SpecVariableBase: The validated per-verb model instance.

    Raises:
        pydantic.ValidationError: On unknown algorithm, missing required
            fields, or unknown keys.

    Examples:
        Validate then execute one derivation against a pipeline::

            from fleet.core import spec_registry

            var = spec_registry.parse_variable_spec(
                "adam", {"target": "CHG", "algorithm": "chg"},
            )
            result = spec_registry.execute_variable(vs_df.adam, var).to_frame()
    """
    return _adapter(standard).validate_python(dict(data))


def suggest_algorithm(standard: str, name: str) -> str | None:
    """Return the closest registered algorithm name to *name*, if any; case is ignored.

    The name of a sub-namespace verb without its prefix gives the dotted name
    (``blq_flag`` gives ``pk.blq_flag``), and a shared verb with a prefix gives
    its own name (``pk.flag`` gives ``flag``).
    """
    exact = registered_name(standard, name)
    if exact is not None:
        return exact
    for registered in _DECLARED[standard]:
        if "." in registered and registered.rpartition(".")[2] == name.lower():
            return registered
    matches = difflib.get_close_matches(name.lower(), list(_DECLARED[standard]), n=1, cutoff=0.6)
    return matches[0] if matches else None


def with_codelist(standard: str, block: Mapping[str, Any], codelist: str | None) -> dict[str, Any]:
    """Fill ``ct`` from the variable's ``codelist:`` when the block omits it (ADR-0008).

    A verb with a ``ct`` keyword checks its values against the codelist the
    variable declares, so the id is written once.  A ``ct_map`` with no
    codelist anywhere is an error, because a mapping needs a codelist.

    Args:
        standard: ``"sdtm"`` or ``"adam"``.
        block: The ``derivation:`` block, with its ``algorithm``.
        codelist: The ``codelist:`` of the variable, if any.

    Returns:
        dict: The block, with ``ct`` filled in when it applies.

    Raises:
        ValueError: When the block maps values with ``ct_map`` and neither
            ``ct`` nor the variable's ``codelist:`` names the codelist.
    """
    algo = get_algorithm(standard, str(block.get("algorithm", "")))
    if algo is None or "ct" in block or not any(f.kwarg == "ct" for f in algo.params):
        return dict(block)
    if codelist:
        return {**block, "ct": codelist}
    if block.get("ct_map"):
        raise ValueError(
            "ct_map needs a codelist: give ct: in the derivation, or codelist: on the variable."
        )
    return dict(block)


def pinned_datasets(standard: str, derivations: list[Any]) -> list[str]:
    """Return the datasets that *derivations* read through a pin, in first-use order.

    A parameter the registry converts as a pin (``from_dataset: EX`` of
    ``first_date``) names a dataset the step reads, as an ``inputs:`` entry
    does.

    Args:
        standard: ``"sdtm"`` or ``"adam"``.
        derivations: The ``derivation:`` blocks of a dataset (non-mappings
            are skipped).

    Returns:
        list[str]: The pinned dataset names.

    Examples:
        The pilot ADSL reads EX for TRTSDT::

            names = pinned_datasets(
                "adam", [{"algorithm": "first_date", "from_dataset": "EX", "date_col": "EXSTDTC"}]
            )
            assert names == ["EX"]
    """
    pinned: list[str] = []
    for derivation in derivations:
        if not isinstance(derivation, Mapping):
            continue
        algo = get_algorithm(standard, str(derivation.get("algorithm", "")))
        for param in algo.params if algo else ():
            value = derivation.get(param.name)
            if param.convert == "pin" and isinstance(value, str) and value not in pinned:
                pinned.append(value)
    return pinned


# --------------------------------------------------------------------- #
# Execution engine                                                        #
# --------------------------------------------------------------------- #


def _convert(ns: Any, algo: SpecAlgorithm, f: SpecField, value: Any) -> Any:
    """Apply the dispatch-time conversion of the YAML type table."""
    if value is None or f.convert is None:
        return value
    if f.convert == "pin":
        if isinstance(value, list):
            return [ns._require_pin(str(v).upper(), algo.name) for v in value]
        return ns._require_pin(str(value).upper(), algo.name)
    if f.convert == "expr":
        from fleet.sdtm.utils import parse_expression

        if isinstance(value, list):
            return [parse_expression(e) for e in value]
        return parse_expression(value)
    return value


def _takes_target_default(var: SpecVariableBase, algo: SpecAlgorithm, kwarg: str) -> bool:
    """Whether an omitted *kwarg* takes the variable name.

    Not when another member of its exclusive group is given: ``assign``
    with ``value`` is a constant, not a copy of the target column.
    """
    if kwarg not in algo.target_default:
        return False
    if kwarg in algo.exclusive:
        others = (k for k in algo.exclusive if k != kwarg)
        return all(getattr(var, k, None) is None for k in others)
    return True


def _resolve_field(ns: Any, var: SpecVariableBase, f: SpecField, algo: SpecAlgorithm) -> Any:
    """Resolve one field value: target default, then conversion."""
    value = getattr(var, f.kwarg)
    if value is None and _takes_target_default(var, algo, f.kwarg):
        value = var.target
    return _convert(ns, algo, f, value)


def _method(ns: Any, verb: str) -> Any:
    """The bound verb on *ns*, walking the sub-namespaces of ``.adam`` for a dotted name.

    The sub-namespace keeps the dataset name of *ns*: ``adsl.age_years`` in an
    ADLB spec records its lineage under ADLB.
    """
    *path, name = verb.split(".")
    if not path:
        return getattr(ns, name)
    obj = ns.adam
    for part in path:
        obj = getattr(obj, part)
    obj._domain = getattr(ns, "_domain", None)
    return getattr(obj, name)


def _back_to(ns: Any, out: Any) -> Any:
    """*out* on the namespace class of *ns*, so the next block finds the verbs of *ns*."""
    if type(out) is type(ns):
        return out
    back = out._sub_namespace(type(ns))
    back._domain = getattr(ns, "_domain", None)
    return back


def _default_dispatch(ns: Any, var: SpecVariableBase) -> Any:
    """Table-driven executor: the keys become the keyword arguments of the verb."""
    algo = type(var)._algo
    kwargs = {f.kwarg: _resolve_field(ns, var, f, algo) for f in algo.params if not f.extra}
    # Spec-level CT config (`ct: {validate: true|false}`) sets the value check of
    # the verbs with a codelist keyword.
    spec_ct_validate = getattr(ns, "_spec_ct_validate", None)
    if spec_ct_validate is not None and "ct" in kwargs:
        kwargs.setdefault("validate_values", spec_ct_validate)
    method = _method(ns, algo.verb)
    # The spec's own ct.file validator, for an ID it holds; another ID uses the global one.
    private = getattr(ns, "_spec_ct_validator", None)
    if (
        private is not None
        and isinstance(kwargs.get("ct"), str)
        and private.has_codelist(kwargs["ct"])
        and "ct_validator" in inspect.signature(method).parameters
    ):
        kwargs["ct_validator"] = private
    # from_spec put the study's codelists.py classes here; an ID they lack stays a string.
    codelists = getattr(ns, "_spec_codelists", None)
    if codelists and isinstance(kwargs.get("ct"), str):
        kwargs["ct"] = codelists.get(kwargs["ct"], kwargs["ct"])
    out = method(var.target, **kwargs) if algo.takes_target else method(**kwargs)
    return _back_to(ns, out) if "." in algo.verb else out


def _spec_block(var: SpecVariableBase) -> dict[str, Any]:
    """Rebuild the define.yaml ``derivation:`` block from a validated model.

    Only the keys the spec gave are kept (defaults stay implicit), so the
    block round-trips verbatim.  Variable-level metadata
    (``label``/``origin``/…) and ``target`` are stripped — they live at
    the variable level of a define.yaml.
    """
    data = var.model_dump(by_alias=True, exclude_none=True, exclude_unset=True)
    # An explicit null on a required key, or on a key with another default, is a value.
    for f in type(var)._algo.params:
        if (
            (f.required or f.default is not None)
            and f.kwarg in var.model_fields_set
            and getattr(var, f.kwarg, None) is None
        ):
            data[f.name] = None
    data.pop("target", None)
    for meta in _META_FIELDS:
        data.pop(meta, None)
    return data


def _attach_spec_lineage(ns: Any, var: SpecVariableBase, start: int) -> None:
    """Give the lineage nodes of the spec target(s) the validated block.

    The verb records its own name, which is the algorithm.  The block is
    attached as ``VariableNode.spec`` so ``to_spec_yaml()`` round-trips it
    verbatim, pinned frames and codelist classes included.  By-product
    columns (an auto-generated ``--DTF`` flag) get no block.
    """
    lineage = getattr(ns, "_lineage", None)
    if not lineage:
        return
    targets = {var.target}
    extra = getattr(var, "targets", None)
    if extra:
        targets.update(extra)
    block = _spec_block(var)
    # A record does not change: the nodes of this variable are replaced by copies.
    ns._lineage = [
        *lineage[:start],
        *(
            replace(node, spec=dict(block)) if node.name in targets else node
            for node in lineage[start:]
        ),
    ]


def execute_variable(ns: Any, var: SpecVariableBase) -> Any:
    """Execute one validated spec variable against namespace *ns*.

    Args:
        ns: An SDTM/ADaM namespace instance.
        var: A validated per-verb model from :func:`parse_variable_spec`.

    Returns:
        The namespace returned by the dispatched verb.
    """
    algo = type(var)._algo
    fn = algo.dispatch or _default_dispatch
    start = len(getattr(ns, "_lineage", []))
    out = fn(ns, var)
    _attach_spec_lineage(out, var, start)
    return out


def written_columns(var: SpecVariableBase) -> list[str]:
    """The columns the block writes: its variable, then the by-products that are on."""
    return [var.target, *(c for c, kwarg in type(var)._algo.by_products if getattr(var, kwarg))]


def is_identity_copy(var: SpecVariableBase) -> bool:
    """True when the derivation reads its own target column (in-place op).

    Used by the ``from_spec`` overwrite guard: ``source: USUBJID`` on a
    variable named ``USUBJID`` is a declared carry-through, not an
    accidental overwrite.
    """
    algo = type(var)._algo
    if algo.identity is None:
        return False
    value = getattr(var, algo.identity, None)
    if value is None and _takes_target_default(var, algo, algo.identity):
        value = var.target
    return isinstance(value, str) and value == var.target


# --------------------------------------------------------------------- #
# Reverse mapping (lineage → derivation block, for to_spec_yaml)          #
# --------------------------------------------------------------------- #

#: Captured kwargs that never appear in a spec block: validators, runtime
#: switches, and lineage bookkeeping.
_REVERSE_IGNORED_KWARGS: frozenset[str] = _ALWAYS_EXCLUDED | {"fk", "verb"}


def _build_block(algo: SpecAlgorithm, captured: dict[str, Any], node: Any) -> dict | None:
    """Build a derivation block from captured kwargs, or ``None``.

    Fails (returns ``None``) when a required key is missing or when a
    captured non-default kwarg has no YAML key — an emitted block must
    reproduce the call faithfully or not at all.
    """
    remaining = dict(captured)
    fields: dict[str, Any] = {}
    for f in algo.params:
        if f.extra:
            continue
        if f.kwarg in remaining:
            value = remaining.pop(f.kwarg)
        elif (f.kwarg == algo.identity or f.kwarg in algo.target_default) and len(
            node.sources
        ) == 1:
            value = node.sources[0]
        elif f.required:
            return None
        else:
            continue
        if f.kwarg in algo.target_default and value == node.name:
            continue  # implicit — the spec defaults it to the target
        try:
            if f.default is not None and bool(value == f.default):
                continue
        except Exception:
            pass
        fields[f.name] = value
    if remaining:
        return None
    return {"algorithm": algo.name, **fields}


def _dotted_algorithm(standard: str, node: Any) -> SpecAlgorithm | None:
    """The dotted algorithm (``occds.treatment_emergent``) whose method the node records."""
    from fleet.core.lineage import defining_method_path

    cls = _namespace_class(standard)
    for algo in algorithms(standard):
        if (
            "." in algo.verb
            and algo.verb.rsplit(".", 1)[1] == node.verb
            and defining_method_path(cls, algo.verb) == node.method
        ):
            return algo
    return None


def derivation_from_lineage(standard: str, node: Any) -> tuple[str, dict | None, dict]:
    """Reverse-map one lineage ``VariableNode`` to a spec derivation block.

    Resolution order:

    1. ``node.spec`` (set by ``from_spec`` execution and ``@derivation``
       objects) round-trips verbatim.
    2. ``node.params`` (captured verb kwargs) become the keys of the block
       of the verb the node records: one verb, one block.
    3. Anything else — unknown verb, unserialisable arguments (Polars
       expressions, DataFrames), spec-inexpressible kwargs — yields a
       ``"stub"`` status so the caller can emit a placeholder.

    Args:
        standard: ``"sdtm"`` or ``"adam"``.
        node: A :class:`~fleet.core.dag.VariableNode`.

    Returns:
        tuple: ``(status, block, meta)`` where *status* is ``"ok"``
            (block usable), ``"stub"`` (not expressible), or
            ``"byproduct"`` (auto-generated side column, e.g. a
            ``--DTF`` flag — no block needed); *block* is the
            ``derivation:`` dict or ``None``; *meta* holds
            variable-level metadata (``label``/``origin``/…) captured
            alongside the call.

    Examples:
        Rebuild a block from an inline pipeline's lineage::

            from fleet.core import spec_registry
            from fleet.core.lineage import latest_lineage_of

            ns = raw_df.sdtm.assign("DOMAIN", value="DM")
            node = latest_lineage_of(ns)[0]
            status, block, _ = spec_registry.derivation_from_lineage("sdtm", node)
            assert status == "ok" and block == {"algorithm": "assign", "value": "DM"}
    """
    from fleet.core.lineage import UNSERIALISABLE

    if node.spec:
        return ("ok", dict(node.spec), {})
    if node.verb == "source":
        # source() is carry-through sugar: a define.yaml writes it as assign.
        src = node.sources[0] if node.sources else node.name
        block: dict[str, Any] = {"algorithm": "assign"}
        if src != node.name:
            block["source"] = src
        return ("ok", block, {})
    params = node.params
    if params is None:
        return ("stub", None, {})

    captured = dict(params)
    target = captured.pop("target", None)
    if isinstance(target, str) and target != node.name:
        # Node created as a side effect of deriving another target
        # (e.g. the auto-generated DTF flag of a date verb).
        return ("byproduct", None, {})

    meta = {
        k: captured.pop(k)
        for k in _META_FIELDS
        if k in captured and captured.get(k) is not UNSERIALISABLE
    }
    captured = {k: v for k, v in captured.items() if k not in _REVERSE_IGNORED_KWARGS}
    if any(v is UNSERIALISABLE for v in captured.values()):
        return ("stub", None, meta)

    algo = get_algorithm(standard, node.verb) or _dotted_algorithm(standard, node)
    if algo is not None:
        if algo.fixed_target and node.name != algo.fixed_target:
            return ("byproduct", None, {})
        block = _build_block(algo, captured, node)
        if block is not None:
            return ("ok", block, meta)
    return ("stub", None, meta)


# --------------------------------------------------------------------- #
# Define-XML method text (single choke point for both spec paths)          #
# --------------------------------------------------------------------- #

#: ``{key}`` placeholders inside a method text template.
_TEMPLATE_KEYS_RE = re.compile(r"{(\w+)}")


def _fmt_value(value: Any) -> str:
    """Render one value as reviewer-readable prose (no Python reprs).

    A list of ``case_when`` branches reads "if <condition> then <value>";
    an expression stays verbatim.
    """
    if isinstance(value, dict):
        return "; ".join(f"{k} → {v}" for k, v in value.items())
    if isinstance(value, (list, tuple)):
        if value and all(isinstance(v, dict) and set(v) == {"condition", "value"} for v in value):
            return "; ".join(f"if {v['condition']} then {v['value']}" for v in value)
        return ", ".join(str(v) for v in value)
    return str(value)


def _is_study_day(algorithm: str, params: Mapping[str, Any], target: str | None) -> bool:
    """Whether a ``duration`` block follows the study-day rule of the verb.

    The verb applies the SDTMIG study-day rule (no day 0) to a ``*DY``
    target in days when ``add_one`` is not given.

    References:
        SDTMIG 3.4, section 4.4.4 (Use of the Study Day Variables).
    """
    return (
        algorithm == "duration"
        and bool(target)
        and str(target).endswith("DY")
        and params.get("unit", "days") in (None, "days")
        and params.get("add_one") is None
    )


def render_method_text(
    standard: str,
    algorithm: str,
    params: Mapping[str, Any],
    *,
    target: str | None = None,
    variable: Callable[[str], str] = str,
) -> str | None:
    """Reviewer-facing derivation text for a Define-XML ``MethodDef``.

    The single text source both spec paths share: the spec-driven
    generator passes the validated ``derivation:`` block, the inline
    path passes the block reverse-mapped from lineage — identical input,
    identical submission text.  Fleet verb docstrings are never used
    (API-shaped, generic, and unstable across Fleet versions).

    Resolution: the first ``method_text`` shape of the verb whose keys are
    all given in the block (defaults filled), or the ``method_text``
    function of a sub-namespace verb, otherwise text synthesised
    from the registry ``description`` plus the given keys.

    Args:
        standard: ``"sdtm"`` or ``"adam"``.
        algorithm: Algorithm name from the derivation block.
        params: The derivation block minus ``algorithm``.
        target: Variable name, available to templates as ``{target}``.
        variable: Names a column for the reader (``WEIGHT`` to
            ``ADSL.WEIGHT``), used by the ``method_text`` functions.

    Returns:
        str | None: The rendered text, or ``None`` for an unregistered
        algorithm (caller decides the fallback).

    Examples:
        Render the text for a change-from-baseline derivation::

            from fleet.core.spec_registry import render_method_text

            text = render_method_text("adam", "chg", {})
            assert text == "Change from baseline: AVAL - BASE."
    """
    algo = get_algorithm(standard, algorithm)
    if algo is None:
        return None

    if callable(algo.method_text) and all(f.name in params for f in algo.params if f.required):
        block = {f.name: params.get(f.name, f.default) for f in algo.params}
        return algo.method_text(block, variable)

    given = {k for k, v in params.items() if v is not None}
    if _is_study_day(algorithm, params, target):
        return _STUDY_DAY_TEXT.format(start=params.get("start"), end=params.get("end"))
    values: dict[str, Any] = {"target": target or ""}
    for f in algo.params:
        raw = params.get(f.name)
        if raw is None and f.kwarg in algo.target_default:
            raw = target
        if raw is None:
            raw = f.default
        values[f.name] = None if raw is None else _fmt_value(raw)
    for keys, template in () if callable(algo.method_text) else algo.method_text:
        if keys <= given and all(
            values.get(k) is not None for k in _TEMPLATE_KEYS_RE.findall(template)
        ):
            return template.format(**values)

    base = (algo.description or f"Fleet '{algo.name}' derivation.").rstrip(".")
    shown = [
        f"{f.name.replace('_', ' ')}: {_fmt_value(params[f.name])}"
        for f in algo.params
        if params.get(f.name) is not None
    ]
    if shown:
        return f"{base} ({'; '.join(shown)})."
    return f"{base}."


def render_formal_expression(
    standard: str,
    algorithm: str,
    params: Mapping[str, Any],
    *,
    target: str | None = None,
) -> str | None:
    """Machine-readable provenance for ``FormalExpression Context="Python/Fleet"``.

    Renders the faithful Fleet call — the verb, plus the block's keys as
    keyword arguments in signature order — so a reviewer can reproduce the
    derivation.  The method is named after the class that defines it on
    the *standard*'s namespace, so the path is the one runtime lineage
    records in ``VariableNode.method`` for the same derivation.

    Args:
        standard: ``"sdtm"`` or ``"adam"``.
        algorithm: Algorithm name from the derivation block.
        params: The derivation block minus ``algorithm``.
        target: Variable name, rendered as the first positional argument
            for target-taking verbs.

    Returns:
        str | None: e.g. ``fleet.sdtm.namespace.SDTMNamespace.assign('AEREL',
        source='AEREL_')``, or ``None`` for an unregistered algorithm.
    """
    algo = get_algorithm(standard, algorithm)
    if algo is None:
        return None
    from fleet.core.lineage import defining_method_path

    # The public class from_spec runs on, so the path is the one lineage records
    # and stays stable when Fleet moves a verb between its internal mixins.
    dotted = defining_method_path(_namespace_class(standard), algo.verb)
    args: list[str] = []
    if target and algo.takes_target:
        args.append(repr(target))
    for f in algo.params:
        value = params.get(f.name)
        # An explicit null on a required key, or with another default, is part of the call.
        if value is not None or (f.name in params and (f.required or f.default is not None)):
            args.append(f"{f.kwarg}={value!r}")
    return f"{dotted}({', '.join(args)})"


# --------------------------------------------------------------------- #
# Custom dispatchers (non-tabular call shapes)                             #
# --------------------------------------------------------------------- #


def is_frame_callable(ref: str) -> bool:
    """Whether a ``callable:`` reference is a frame ``@derivation`` (it may write several columns)."""
    from fleet.core._resolve_callable import resolve_callable

    try:
        return getattr(resolve_callable(ref), "kind", None) == "frame"
    except Exception:
        return False


def _dispatch_from_callable(ns: Any, var: SpecVariableBase) -> Any:
    """``from_callable:``: the callable of an earlier variable wrote this target.

    The function does not run again (ADR-0054).  The target must be in the
    frame, and the named variable must come from a ``callable:`` block.
    ``from_spec`` holds back a block that names a later ``callable:`` block
    (a column the function changed that is earlier in the frame) and checks
    it after that block ran.
    """
    from fleet.core.exceptions import SpecError

    first = str(var.from_callable)
    node = next(
        (
            n
            for n in reversed(getattr(ns, "_lineage", []))
            if n.name == first and n.spec and n.spec.get("callable")
        ),
        None,
    )
    if node is None:
        raise SpecError(
            f"from_callable: {first!r} names no variable derived earlier by a callable: "
            f"block. Put the callable: block of {first} before {var.target}."
        )
    if var.target not in ns._lazy.collect_schema().names():
        raise SpecError(
            f"from_callable: the callable {node.spec['callable']!r} of {first} does not "
            f"write {var.target}. Add {var.target} to its targets, or give "
            f"{var.target} its own derivation."
        )
    return ns


def _dispatch_derivation(ns: Any, var: SpecVariableBase) -> Any:
    """``callable:`` resolves a registered Derivation or dotted path; else the expression."""
    if var.from_callable:
        return _dispatch_from_callable(ns, var)
    if var.callable:
        from fleet.core._resolve_callable import resolve_callable

        fn = resolve_callable(var.callable)
        if hasattr(fn, "kind"):
            if fn.targets and var.target not in fn.targets:
                from fleet.core.exceptions import SpecError

                raise SpecError(
                    f"callable {var.callable!r} writes {fn.targets}, not {var.target}. "
                    f"Name the function {var.target}, or end its expression with "
                    f".alias({var.target!r})."
                )
            return ns.derivation(fn)
        return ns._materialise_then(fn(ns.to_frame()))
    return _default_dispatch(ns, var)


def _dispatch_nsv(ns: Any, var: SpecVariableBase) -> Any:
    """NSV: label/origin/evaluator come from variable-level metadata."""
    return ns.nsv(
        var.target,
        source=var.source,
        value=var.value if var.source is None else None,
        label=var.label or "",
        origin=var.origin or "Derived",
        evaluator=var.evaluator,
    )


def _dispatch_pick(ns: Any, var: SpecVariableBase) -> Any:
    """pick(): multi-target verb; fall back to the variable name.

    A ``source:`` name in an event is a pinned dataset (ADR-0008 rule 3).
    """
    events = [
        {**e, "source": ns._require_pin(e["source"].upper(), "pick")}
        if isinstance(e, dict) and isinstance(e.get("source"), str)
        else e
        for e in var.events or []
    ]
    return ns.pick(
        var.targets or [var.target],
        events=events,
        by=var.by,
        order_by=var.order_by,
        mode=var.mode,
    )


# --------------------------------------------------------------------- #
# Define-XML method text shared by both standards                         #
# --------------------------------------------------------------------- #

_ASSIGN_TEXT = (
    ({"value", "ct"}, "Set to the controlled terminology value '{value}' for all records."),
    ({"value"}, "Set to '{value}' for all records."),
    ({"source", "ct"}, "Value of {source} mapped to controlled terminology."),
    (set(), "Direct copy of {source}."),
)
_DATE_TEXT = ((set(), "ISO 8601 date/time derived from {source} (imputation: {impute})."),)
_MERGE_TEXT = ((set(), "Records merged from {dataset} (join key: {on})."),)
_DURATION_TEXT = ((set(), "Duration from {start} to {end}, in {unit}."),)
#: ``duration`` on a ``*DY`` target in days is a study day (no day 0), not a span.
_STUDY_DAY_TEXT = "Study day of {end} relative to {start}."
_DERIVATION_TEXT = (({"expression"}, "Derived as: {expression}."),)
#: ``from_callable: <first target>`` names the variable whose ``callable:`` writes
#: this target too: the frame function runs one time (ADR-0054, LIN-F02).
_CALLABLE_FIELD = (("callable", str | None, None), ("from_callable", str | None, None))


# --------------------------------------------------------------------- #
# SDTM verbs                                                              #
# --------------------------------------------------------------------- #

spec_verb(
    "assign",
    standard="sdtm",
    exclusive=("source", "value"),
    target_default=("source",),
    identity="source",
    description="Copy a column or set a constant, with optional controlled terminology.",
    method_text=_ASSIGN_TEXT,
)

spec_verb(
    "date",
    standard="sdtm",
    exclusive=("source", "value"),
    target_default=("source",),
    identity="source",
    description="Parse, convert, impute, and flag a date/datetime column (ISO 8601).",
    method_text=_DATE_TEXT,
)

spec_verb(
    "condition_add",
    standard="sdtm",
    description="Set a value where a condition holds (null otherwise).",
    method_text=((set(), "Set to '{then_value}' where {condition}; null otherwise."),),
)

spec_verb("case_when", standard="sdtm", description="Multi-branch conditional derivation.")

spec_verb(
    "ae_aerel",
    standard="sdtm",
    description="Map raw relationship values onto AEREL controlled terms.",
)

spec_verb(
    "merge",
    standard="sdtm",
    required=("dataset", "on"),
    takes_target=False,
    exclude=("validate",),
    description="Join a pinned reference dataset into the pipeline.",
    method_text=_MERGE_TEXT,
)

spec_verb(
    "group_by",
    standard="sdtm",
    takes_target=False,
    description="Aggregate the frame by group columns.",
)

spec_verb(
    "notsubmitted",
    standard="sdtm",
    overwrite_guard=False,
    description="Null out a variable that is not submitted.",
)

spec_verb(
    "multiple_responses",
    standard="sdtm",
    target_default=("source",),
    identity="source",
    description="Explode a delimited multi-response field into rows.",
)

spec_verb("seq", standard="sdtm", description="Assign the --SEQ sequence number within each group.")

spec_verb(
    "nsv",
    standard="sdtm",
    exclude=("label", "origin", "evaluator"),
    exclusive=("source", "value"),
    identity="source",
    dispatch=_dispatch_nsv,
    description="Declare a Non-Standard Variable (SUPPQUAL qualifier).",
)

spec_verb(
    "duration",
    standard="sdtm",
    description="Compute the duration between two dates.",
    method_text=_DURATION_TEXT,
)

spec_verb(
    "derivation",
    standard="sdtm",
    one_of=("expression", "callable", "from_callable"),
    extra=_CALLABLE_FIELD,
    dispatch=_dispatch_derivation,
    description=(
        "Derive a column from a Polars expression string, or run a registered or "
        "importable study derivation (callable)."
    ),
    method_text=_DERIVATION_TEXT,
)


# --------------------------------------------------------------------- #
# ADaM verbs                                                              #
# --------------------------------------------------------------------- #

spec_verb(
    "assign",
    standard="adam",
    exclusive=("source", "value"),
    target_default=("source",),
    identity="source",
    description="Copy a column or set a constant, with optional controlled terminology.",
    method_text=_ASSIGN_TEXT,
)

spec_verb(
    "derivation",
    standard="adam",
    one_of=("expression", "callable", "from_callable"),
    extra=_CALLABLE_FIELD,
    dispatch=_dispatch_derivation,
    description=(
        "Derive a column from a Polars expression string, or run a registered or "
        "importable study derivation (callable)."
    ),
    method_text=_DERIVATION_TEXT,
)

spec_verb(
    "recode",
    standard="adam",
    target_default=("source",),
    identity="source",
    description="Map source values onto new values via a lookup dict.",
    method_text=((set(), "Values of {source} recoded as: {recode_map}."),),
)

spec_verb("case_when", standard="adam", description="Multi-branch conditional derivation.")

spec_verb(
    "merge",
    standard="adam",
    required=("dataset", "on"),
    takes_target=False,
    exclude=("validate",),
    description="SQL-style join against a pinned dataset.",
    method_text=_MERGE_TEXT,
)

spec_verb(
    "whereclauses",
    standard="adam",
    takes_target=False,
    description="Filter rows by a boolean expression.",
)

spec_verb(
    "duration",
    standard="adam",
    description="Compute the duration between two dates (a study day is end minus start).",
    method_text=_DURATION_TEXT,
)

spec_verb(
    "baseline",
    standard="adam",
    description="Propagate the baseline value to all records in a group.",
    method_text=((set(), "Value of {aval} at the baseline record ({baseline_flag} = 'Y')."),),
)

spec_verb(
    "chg",
    standard="adam",
    description="Change from baseline (AVAL - BASE).",
    method_text=(
        (
            {"post_baseline"},
            "Change from baseline: {aval} - {base}, on the records where {post_baseline}; "
            "null on the other records.",
        ),
        (set(), "Change from baseline: {aval} - {base}."),
    ),
)

spec_verb(
    "pchg",
    standard="adam",
    description="Percent change from baseline.",
    method_text=(
        (
            {"post_baseline"},
            "Percent change from baseline: 100 * ({aval} - {base}) / {base}, on the "
            "records where {post_baseline}; null on the other records.",
        ),
        (set(), "Percent change from baseline: 100 * ({aval} - {base}) / {base}."),
    ),
)

spec_verb("flag", standard="adam", description="Derive a Y/null flag from criteria.")

spec_verb(
    "bmi",
    standard="adam",
    description="Body Mass Index from weight and height.",
    method_text=((set(), "Body Mass Index (kg/m2) from {weight} and {height}."),),
)

spec_verb(
    "nrind",
    standard="adam",
    description="Reference-range indicator (LOW/NORMAL/HIGH).",
    method_text=((set(), "Reference range indicator: {value} compared with {low} and {high}."),),
)

spec_verb(
    "on_treatment",
    standard="adam",
    description="On-treatment flag from analysis vs treatment dates.",
    method_text=((set(), "Set to 'Y' when {adt} falls between {trtsdt} and {trtedt}."),),
)

spec_verb(
    "shift",
    standard="adam",
    description="Shift-table category ('NORMAL to HIGH').",
    method_text=((set(), "Shift from {baseline_cat} to {post_cat}."),),
)

spec_verb("seq", standard="adam", description="Assign the ASEQ sequence number within each group.")

spec_verb(
    "bsa",
    standard="adam",
    description="Body Surface Area.",
    method_text=((set(), "Body Surface Area ({method} formula) from {weight} and {height}."),),
)

spec_verb(
    "map",
    standard="adam",
    description="Mean Arterial Pressure.",
    method_text=((set(), "Mean Arterial Pressure from {systolic} and {diastolic}."),),
)

spec_verb(
    "qtc",
    standard="adam",
    description="Corrected QT interval.",
    method_text=(
        (
            set(),
            "QT interval corrected using the {method} formula, from {qt} (ms) and {rr} ({rr_unit}).",
        ),
    ),
)

spec_verb(
    "atoxgr",
    standard="adam",
    description="Toxicity grade via criteria-file grading.",
    method_text=(
        (
            set(),
            "Toxicity grade from {term_var} using the criteria {system}, direction {direction}.",
        ),
    ),
)

spec_verb(
    "combine_grades",
    standard="adam",
    description="Combine directional toxicity grades into one column.",
    method_text=(
        (
            set(),
            "Signed toxicity grade from {low_var} and {high_var}: a low grade of 1 or more "
            "is negative and takes precedence over the high grade; 0 when neither direction "
            "has a grade.",
        ),
    ),
)

spec_verb(
    "date",
    standard="adam",
    exclusive=("source", "value"),
    target_default=("source",),
    identity="source",
    description="Parse, convert, impute, and flag an analysis date column.",
    method_text=_DATE_TEXT,
)

spec_verb(
    "pick",
    standard="adam",
    extra=(("targets", list[str] | None, None),),
    dispatch=_dispatch_pick,
    description="Select the first/last matching event per group.",
)

spec_verb(
    "first_date",
    standard="adam",
    description="Earliest event date per subject from a pinned dataset.",
    method_text=((set(), "Earliest {date_col} per subject from {from_dataset}."),),
)

spec_verb(
    "last_date",
    standard="adam",
    description="Latest event date per subject from a pinned dataset.",
    method_text=((set(), "Latest {date_col} per subject from {from_dataset}."),),
)

spec_verb(
    "count_events",
    standard="adam",
    description="Count matching records per subject from a pinned dataset.",
    method_text=((set(), "Count of qualifying records per subject from {from_dataset}."),),
)


def _trtemfl_text() -> tuple[tuple[set[str], str], ...]:
    """Method text shapes of ``treatment_emergent``, most specific first."""
    shapes: list[tuple[set[str], str]] = []
    for offset in (True, False):
        for window in (True, False):
            for ended in (True, False):
                ref = "{trtsdt} + {offset_days} days" if offset else "{trtsdt}"
                text = "Set to 'Y' when {start_date} is on or after " + ref
                if window:
                    text += " and on or before {trtedt} + {end_window} days"
                text += ", or when {start_date} is missing; null when {trtsdt} is missing"
                text += " or {end_date} is before {trtsdt}." if ended else "."
                keys = {"offset_days"} if offset else set()
                shapes.append((keys | ({"end_window"} if window else set()), text))
    return tuple(shapes)


spec_verb(
    "occds.treatment_emergent",
    standard="adam",
    description="Treatment-emergent flag, as admiral derive_var_trtemfl.",
    method_text=_trtemfl_text(),
)


#: The other sub-namespace verbs: ``algorithm:`` value → description (issue #90).
#: The YAML keys come from the signature, the method text from ``_method_text``.
_SUB_NAMESPACE_VERBS: dict[str, str] = {
    "adsl.age_from_dates": "Age from a birth date and a reference date.",
    "adsl.age_years": "Age in years from an age and its unit (AGE, AGEU).",
    "metabolic.bmi_category_adult": "WHO adult BMI class.",
    "metabolic.body_fat_pct": "Body fat percentage by the Deurenberg equation.",
    "metabolic.visceral_fat_flag": "Abdominal obesity flag from waist circumference and sex.",
    "metabolic.waist_height_ratio": "Waist-to-height ratio.",
    "metabolic.waist_hip_ratio": "Waist-to-hip ratio.",
    "neuro.cdrsob_total": "CDR Sum of Boxes from the 6 box scores.",
    "neuro.centiloid": "Amyloid PET SUVR on the Centiloid scale.",
    "neuro.mmse_category": "MMSE severity category.",
    "neuro.moca_category": "MoCA category (Normal, MCI, Impaired).",
    "neuro.panss_total": "PANSS total from the three subscales.",
    "occds.onset_recovery": "Flag for an event that started on or after a date and has ended.",
    "onco.aval_resp": "Numeric code of a RECIST response.",
    "onco.best_overall_response": "Best overall response per group (RECIST 1.1).",
    "onco.confirmed_response_flag": "Flag for a CR or PR that a later assessment confirms.",
    "onco.tumor_response_flag": "Flag for a tumor response in a list (CR or PR).",
    "ophtha.affected_eye": "Study eye, fellow eye or both eyes (AFEYE).",
    "ophtha.bcva_criterion": "Flag for a BCVA score that meets a threshold.",
    "ophtha.etdrs_to_logmar": "ETDRS letter score converted to logMAR.",
    "ophtha.logmar_to_etdrs": "logMAR value converted to an ETDRS letter score.",
    "ophtha.study_eye": "Study eye from the FOCID code (OS, OD, OU).",
    "peds.age_days": "Age in days.",
    "peds.age_months": "Age in completed calendar months.",
    "peds.age_years": "Age in completed or decimal years.",
    "peds.bmi_percentile_category": "BMI-for-age class (CDC 2000 or WHO 2007).",
    "peds.corrected_age": "Gestational-corrected age in years.",
    "peds.prematurity_flag": "Flag for a birth before a gestational age in weeks.",
    "pk.amt": "NONMEM dose amount (AMT) on dose records.",
    "pk.anl_flag": "Analysis flag for all records, or for records with no DTYPE.",
    "pk.avalcat": "Concentration as text, with a label for BLQ records.",
    "pk.blq_flag": "Flag for a concentration below the limit of quantification.",
    "pk.blq_impute": "Concentration with the BLQ values replaced.",
    "pk.blqfn": "Numeric BLQ flag (1 or 0).",
    "pk.cmt": "NONMEM compartment number (CMT).",
    "pk.dose_normalized": "Concentration divided by dose.",
    "pk.evid": "NONMEM event identifier (EVID).",
    "pk.log_conc": "Logarithm of a concentration.",
    "pk.mdv": "NONMEM missing dependent variable (MDV).",
    "pk.mrrlt": "Modified relative time: a time before the dose is 0.",
    "pk.nominal_time": "Nominal time, with a unit conversion.",
    "pk.predose_flag": "Flag for a sample in the window before the dose.",
    "vaccine.aval_adis": "Immunogenicity AVAL with the LLOQ and ULOQ rules.",
    "vaccine.event_flag": "Flag for a reactogenicity event in a group.",
    "vaccine.fever_flag": "Fever flag from a body temperature.",
    "vaccine.seroconversion_flag": "Seroconversion flag: a fold rise from baseline.",
    "vaccine.seroresponse_flag": "Flag for a titer at or above a threshold.",
}
for _verb, _description in _SUB_NAMESPACE_VERBS.items():
    spec_verb(_verb, standard="adam", description=_description, method_text=METHOD_TEXT[_verb])

spec_verb(
    "tte.aval",
    standard="adam",
    takes_target=False,
    fixed_target="AVAL",
    by_products=(("AVALU", "avalu"),),
    description="Time-to-event AVAL (and AVALU) from STARTDT and ADT.",
    method_text=METHOD_TEXT["tte.aval"],
)


# --------------------------------------------------------------------- #
# Verbs with no algorithm of their own                                    #
# --------------------------------------------------------------------- #


@dataclass(frozen=True)
class InlineOnly:
    """Why a verb is not an ``algorithm:`` value, and what a define.yaml uses instead.

    Args:
        reason: One or two sentences for the programmer.
        kind: ``"inline_only"``, or ``"callable_only"`` when the YAML form is
            ``algorithm: derivation`` with ``callable:``.
        alternative: The algorithm that does the same work, if one does.
        alternative_params: The keys of *alternative* that the verb fixes.
    """

    reason: str
    kind: Literal["inline_only", "callable_only"] = "inline_only"
    alternative: str | None = None
    alternative_params: Mapping[str, Any] = field(default_factory=dict)


_TRIAL_DESIGN = InlineOnly("It reads the trial design datasets, not one source column.")
_SCAFFOLD = InlineOnly("It builds a trial design dataset; it does not derive a variable.")
_KEEP = InlineOnly("It selects columns. The variables: list of the dataset does that in a spec.")
_VERBS = InlineOnly("It lists the verbs; it derives nothing.")
_STUDY_DAY = InlineOnly(
    "It reads the reference date from a pinned dataset. In a spec, bring that date into the "
    "dataset and use duration with start: and end:; a --DY target in days has no day 0.",
    alternative="duration",
)
_CRITERION = InlineOnly("It writes three variables (CRITy, CRITyFL, CRITyFN) in one call.")
_NEW_RECORDS = InlineOnly("It adds or replaces records; it does not derive one variable.")
_SDTM_FLAG = InlineOnly(
    "It has no SDTM algorithm yet; no CDISC rule prevents one. ADaM has it. Use derivation "
    "with expression: or callable:."
)


_MERGE_REPEATS = (
    "That merge does not stop: a subject with two ADSL records gets two records for each "
    "of its own, and there is a warning only when the subject repeats on both sides. A "
    "variable with predecessor: ADSL.<name> and no derivation: does stop."
)


def _flag_mode(reason: str, **params: Any) -> InlineOnly:
    return InlineOnly(reason, alternative="flag", alternative_params=params)


#: Namespace verbs that deliberately are **not** an ``algorithm:`` value, with
#: the reason (issue #90).  Dotted for a sub-namespace verb.
#: ``fleet.introspect.verb_spec_support`` gives these entries to tools, and the
#: parity test asserts that every public verb of the top-level namespaces is
#: registered above or listed here.
INLINE_ONLY: dict[str, dict[str, InlineOnly]] = {
    "sdtm": {
        "study_day": _STUDY_DAY,
        "export_supp": InlineOnly(
            "It writes the SUPPQUAL dataset at the end; fleet run calls it for the "
            "qualifier variables (algorithm: nsv)."
        ),
        "baseline_flag": InlineOnly(
            "It reads the reference date from a pinned dataset and has no SDTM algorithm yet."
        ),
        "epoch_assign": _TRIAL_DESIGN,
        "element_boundaries": _TRIAL_DESIGN,
        "visit_map": _TRIAL_DESIGN,
        "add_arms": _SCAFFOLD,
        "add_criteria": _SCAFFOLD,
        "add_disease_assessments": _SCAFFOLD,
        "add_elements": _SCAFFOLD,
        "add_milestones": _SCAFFOLD,
        "add_parameters": _SCAFFOLD,
        "add_visits": _SCAFFOLD,
        "fetch_structure": _SCAFFOLD,
        "study_header": _SCAFFOLD,
        "flag": _SDTM_FLAG,
        "criterion": _CRITERION,
        "flag_first": _SDTM_FLAG,
        "flag_last": _SDTM_FLAG,
        "flag_extreme": _SDTM_FLAG,
        "flag_exists": _SDTM_FLAG,
        "flag_relative": _SDTM_FLAG,
        "keep": _KEEP,
        "verbs": _VERBS,
    },
    "adam": {
        "study_day": _STUDY_DAY,
        "source": InlineOnly(
            "It carries several columns in one call. In a spec, each variable has its own "
            "assign block; source: is the variable name when it is left out.",
            alternative="assign",
        ),
        "join_adsl": InlineOnly(
            "It carries several ADSL columns in one call and stops when ADSL repeats a "
            "subject. In a spec, use merge with on: USUBJID and keep:. " + _MERGE_REPEATS,
            alternative="merge",
            alternative_params={"dataset": "ADSL"},
        ),
        "merge_adsl": InlineOnly(
            "It is merge for ADSL (by= is the on: key) and stops when ADSL repeats a "
            "subject. " + _MERGE_REPEATS,
            alternative="merge",
            alternative_params={"dataset": "ADSL"},
        ),
        "transform": InlineOnly(
            "It runs a study function. In a spec, name that function in callable:.",
            kind="callable_only",
            alternative="derivation",
        ),
        "derive_summary_records": _NEW_RECORDS,
        "derive_locf_records": _NEW_RECORDS,
        "derive_param": _NEW_RECORDS,
        "criterion": _CRITERION,
        "flag_first": _flag_mode("It is flag with criteria: first.", criteria="first"),
        "flag_last": _flag_mode("It is flag with criteria: last.", criteria="last"),
        "flag_extreme": _flag_mode("It is flag; the mode= value (max or min) goes to criteria:."),
        "flag_exists": _flag_mode("It is flag with criteria: exists.", criteria="exists"),
        "flag_relative": _flag_mode(
            "It is flag; the when= value (before or after) goes to criteria:."
        ),
        "keep": _KEEP,
        "verbs": _VERBS,
        "adsl.merge": InlineOnly(
            "It is merge that stops when a key repeats in the right dataset. In a spec, merge "
            "has this rule only when from_spec runs on df.adam.adsl. On df.adam, a repeated "
            "key adds records, with no message when the key is one time in the pipeline.",
            alternative="merge",
        ),
        "tte.param": InlineOnly(
            "It adds the records of one parameter from several event and censor datasets."
        ),
        "tte.km_data": InlineOnly(
            "It returns a plain frame for the survival packages and ends the chain."
        ),
        "adsl.derive_period": InlineOnly(
            "It writes a set of variables for each period (APxxSDT, APxxEDT, TRTxxP). In a "
            "spec, each of them has its own assign block."
        ),
        "onco.filter_pd": InlineOnly(
            "It removes the records after the first PD; it does not derive a variable."
        ),
    },
}

#: The names of :data:`INLINE_ONLY`, per standard.
SPEC_UNSUPPORTED: dict[str, set[str]] = {
    standard: set(entries) for standard, entries in INLINE_ONLY.items()
}

_PIPELINE_STEP = InlineOnly("It is a step of the pipeline; it does not derive a variable.")
_UNDECLARED = InlineOnly("No spec form is declared for this verb.")
#: Public methods that are not derivation verbs, so no define.yaml names them.
PIPELINE_STEPS: dict[str, InlineOnly] = {
    **dict.fromkeys(
        (
            "to_frame",
            "to_dataset_json",
            "write_parquet",
            "inspect",
            "explain",
            "trail",
            "validate",
            "compare",
            "select",
            "from_spec",
            "to_spec_yaml",
            "pin",
            "repin",
            "pins",
            "fk_policy",
            "resume",
        ),
        _PIPELINE_STEP,
    ),
    "nodup": InlineOnly("It removes records. In a spec, write it under row_steps:."),
}


def inline_only(standard: str, verb: str) -> InlineOnly | None:
    """Why *verb* is not an ``algorithm:`` value, or ``None`` when it is one or does not exist.

    A shared verb reached through a sub-namespace (``occds.flag_first``) gives
    the answer of the shared verb.

    Args:
        standard: ``"sdtm"`` or ``"adam"``.
        verb: The verb name, dotted for a sub-namespace verb.

    Returns:
        InlineOnly | None: The declared entry.
    """
    entries = INLINE_ONLY[standard]
    if verb in _DECLARED[standard] or _namespace_method(standard, verb) is None:
        return None
    name = verb.rpartition(".")[2]
    if verb not in entries and name in _DECLARED[standard]:
        return None
    return entries.get(verb) or entries.get(name) or PIPELINE_STEPS.get(name) or _UNDECLARED


def registered_name(standard: str, verb: str) -> str | None:
    """The ``algorithm:`` value of *verb*, or ``None`` when it has none.

    A shared verb reached through a sub-namespace (``onco.derivation``) has
    the name of the shared verb (``derivation``).
    """
    if verb in _DECLARED[standard]:
        return verb
    if verb in INLINE_ONLY[standard]:
        return None
    name = verb.rpartition(".")[2]
    if "." in verb and name in _DECLARED[standard] and _namespace_method(standard, verb):
        return name
    return None


def coverage_matrix() -> list[dict[str, Any]]:
    """Return the machine-readable algorithm ↔ verb coverage matrix.

    Returns:
        list[dict]: One row per registered verb with keys ``standard``,
            ``algorithm``, ``verb``, ``params`` (YAML key list) and
            ``required`` (YAML key list).

    Examples:
        List which ADaM verbs are spec-executable::

            from fleet.core.spec_registry import coverage_matrix

            adam_rows = [r for r in coverage_matrix() if r["standard"] == "adam"]
            print({r["algorithm"]: r["verb"] for r in adam_rows})
    """
    rows: list[dict[str, Any]] = []
    for standard in ("sdtm", "adam"):
        for algo in algorithms(standard):
            rows.append(
                {
                    "standard": standard,
                    "algorithm": algo.name,
                    "verb": algo.verb,
                    "params": [f.name for f in algo.params],
                    "required": [f.name for f in algo.params if f.required],
                }
            )
    return rows


# --------------------------------------------------------------------- #
# JSON-schema generation                                                   #
# --------------------------------------------------------------------- #

_SCHEMA_STRIP_FIELDS: tuple[str, ...] = ("target", *_META_FIELDS)


def derivation_json_schema() -> tuple[dict[str, Any], dict[str, Any]]:
    """Build the JSON-schema fragment for the define.yaml derivation block.

    Returns:
        tuple: ``(derivation_def, model_defs)`` where *derivation_def* is
            the schema object for ``$defs.derivation`` and *model_defs*
            maps model names to their per-verb schemas (to be merged
            into the document's top-level ``$defs``).

    The per-verb schemas are generated from the registry models via
    Pydantic (``TypeAdapter(...).json_schema()``), then stripped of the
    ``target`` and variable-level metadata fields, which live at the
    variable level of a define.yaml rather than inside ``derivation``.
    """
    model_defs: dict[str, Any] = {}
    branches: list[dict[str, Any]] = []
    for standard in ("sdtm", "adam"):
        schema = _adapter(standard).json_schema(by_alias=True, ref_template="#/$defs/{model}")
        model_defs.update(schema.pop("$defs", {}))
        branches.append(schema)

    for model_schema in model_defs.values():
        props = model_schema.get("properties", {})
        for name in _SCHEMA_STRIP_FIELDS:
            props.pop(name, None)
        required = [r for r in model_schema.get("required", []) if r not in _SCHEMA_STRIP_FIELDS]
        if required:
            model_schema["required"] = required
        else:
            model_schema.pop("required", None)

    # A bare `callable:` block without `algorithm:` is accepted by
    # from_spec (`algorithm: derivation` is injected automatically).
    branches.append(
        {
            "type": "object",
            "description": (
                "Shorthand callable block — `algorithm: derivation` is "
                "injected automatically when only `callable:` is present."
            ),
            "required": ["callable"],
            "properties": {"callable": {"type": "string"}},
            "additionalProperties": False,
        }
    )

    derivation_def = {
        "title": "Derivation",
        "description": (
            "Describes how a variable is derived by the Fleet pipeline "
            "engine. The algorithm is the verb; the keys are its keyword "
            "arguments. Validated per verb: unknown keys are rejected. "
            "Generated from fleet.core.spec_registry — do not edit by hand; "
            "run `python -m fleet.define_xml.schema_builder` to regenerate."
        ),
        "anyOf": branches,
    }
    return derivation_def, dict(sorted(model_defs.items()))
