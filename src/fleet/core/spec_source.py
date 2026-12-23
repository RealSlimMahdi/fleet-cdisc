"""Static conversion between inline Fleet programs and ``define.yaml`` derivations.

Two directions, both driven by the spec registry, so a verb and its
algorithm cannot drift apart here:

* :func:`derivations_from_source` parses a program's AST and reverse-maps
  every namespace verb call to a ``derivation:`` block without running
  anything — the mapping ``to_spec_yaml()`` applies to runtime lineage,
  applied to literal arguments instead.
* :func:`program_from_spec` renders one dataset's spec as an inline pipeline
  skeleton, one chained call per derived variable.

Examples:
    Blocks from a program, without executing it::

        >>> rows = derivations_from_source('dm = raw.sdtm.assign("DOMAIN", value="DM")')
        >>> rows[0]["block"]
        {'algorithm': 'assign', 'value': 'DM'}
"""

from __future__ import annotations

import ast
import re
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from fleet.core.dag import VariableNode
from fleet.core.define_spec import load_spec_yaml, standard_of
from fleet.core.lineage import UNSERIALISABLE
from fleet.core.spec_registry import (
    derivation_from_lineage,
    get_algorithm,
    inline_only,
    parse_variable_spec,
    pinned_datasets,
    registered_name,
    render_formal_expression,
    with_codelist,
)

_NAMESPACES = ("sdtm", "adam")
_NAME_RE = re.compile(r"^[A-Z_][A-Z0-9_]{0,7}$")
_NOT_PARAMS = ("algorithm",)
#: Calls on a chain that derive nothing: pipeline plumbing, output and inspection.
_PLUMBING = frozenset(
    {
        "pin",
        "repin",
        "to_frame",
        "inspect",
        "explain",
        "trail",
        "verbs",
        "write_parquet",
        "to_dataset_json",
        "to_spec_yaml",
        "validate",
        "compare",
    }
)

#: Why a verb call with no target variable has no derivation block.
_NO_TARGET = "no target variable: this step joins, filters or reshapes; add it by hand"


def derivations_from_source(source: str) -> list[dict[str, Any]]:
    """Reverse-map every namespace verb call in *source* to a derivation block.

    Static: the program is parsed, never run. A call counts when it hangs
    off ``.sdtm`` / ``.adam`` (through any chain, up to ``to_frame()``).
    A call whose first argument is a CDISC-named string literal derives
    that target.  Any other verb call (``merge``, ``whereclauses``, a list
    target, a non-CDISC target) gets a row with an empty ``name``, so a join
    or a filter is never lost; plumbing, output and inspection calls
    (``pin``, ``to_frame``, ``trail``) get none.  Rows come back in call order.

    Args:
        source: Python source of a program (a whole file or a selection).

    Returns:
        list[dict]: One row per call with ``name``, ``verb``, ``standard``,
            ``line`` (1-based, of the verb), ``status``, ``block``,
            ``reason`` and ``meta`` (captured ``label``/``origin``).
            *status* is ``"ok"`` (``block`` usable), ``"stub"``
            (non-literal or unmatched arguments, or no target variable),
            ``"unsupported"`` (the verb has no spec form) or ``"unknown"``
            (not a registered verb).
    """
    tree = ast.parse(source)
    imported = _imports(tree)
    defined = {
        node.name
        for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)
    }
    calls = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
    ]
    calls.sort(key=lambda call: (call.func.end_lineno or 0, call.func.end_col_offset or 0))
    rows: list[dict[str, Any]] = []
    for call in calls:
        verb = call.func.attr  # type: ignore[attr-defined]
        standard = _chain_standard(call.func.value)  # type: ignore[attr-defined]
        if standard is None or verb in _PLUMBING:
            continue
        path = _verb_path(standard, call.func.value, verb)  # type: ignore[attr-defined]
        target = call.args[0] if call.args else None
        if target is None and (default := _default_target(standard, path, call)):
            rows.append(_row(standard, call, default, path))
        elif (
            isinstance(target, ast.Constant)
            and isinstance(target.value, str)
            and _NAME_RE.match(target.value)
        ):
            rows.append(_row(standard, call, target.value, path))
        elif verb == "derivation" and isinstance(target, ast.Name | ast.Attribute):
            rows.append(_callable_row(standard, call, target, imported, defined))
        else:
            rows.append(
                {
                    "name": "",
                    "verb": verb,
                    "standard": standard,
                    "line": call.func.end_lineno,
                    "status": "stub" if registered_name(standard, verb) else "unknown",
                    "block": None,
                    "reason": _NO_TARGET,
                    "meta": {},
                }
            )
    return rows


def program_from_spec(spec_path: str | Path, dataset: str) -> str:
    """Render *dataset*'s ``define.yaml`` derivations as an inline pipeline skeleton.

    One chained call per variable carrying a ``derivation:`` block, in spec
    order, rendered by the registry (:func:`render_formal_expression`) so
    the call is the one ``from_spec`` would make. Inputs and pinned datasets
    become placeholder loads and ``.pin()`` calls to fill in.

    Args:
        spec_path: Path to the ``define.yaml``.
        dataset: Dataset name declared in it (e.g. ``"ADSL"``).

    Returns:
        str: A Python program to review, never run blind.

    Raises:
        ValueError: When *dataset* is not declared in the spec, or the spec
            has no ``study.standard`` (SDTMIG or ADAMIG).
    """
    path = Path(spec_path)
    data = load_spec_yaml(path.read_text(encoding="utf-8")) or {}
    datasets = [ds for ds in data.get("datasets", []) if isinstance(ds, dict)]
    entry = next(
        (ds for ds in datasets if str(ds.get("name", "")).upper() == dataset.upper()), None
    )
    if entry is None:
        known = ", ".join(str(ds.get("name")) for ds in datasets)
        raise ValueError(f"dataset {dataset!r} not in {path}. Known: {known}")
    study = data.get("study") if isinstance(data.get("study"), dict) else {}
    standard = standard_of(study.get("standard"), path)
    if standard is None:
        raise ValueError(
            f"{path}: study.standard is not given; write SDTMIG or ADAMIG so the program "
            "uses the right namespace."
        )

    name = dataset.upper()
    var = name.lower()
    variables = [v for v in entry.get("variables", []) if isinstance(v, dict)]
    inputs = [
        str(i["name"]) for i in entry.get("inputs", []) if isinstance(i, dict) and i.get("name")
    ]
    pinned = [
        p
        for p in pinned_datasets(standard, [v.get("derivation") for v in variables])
        if p not in inputs
    ]
    frames = inputs + pinned

    module = str(data.get("derivations_module") or "")
    imports: list[str] = []
    chain: list[str] = []
    active = ""  # the sub-namespace the chain is on
    for variable in variables:
        derivation = variable.get("derivation")
        if not isinstance(derivation, dict):
            continue
        if derivation.get("from_callable"):
            continue  # the callable of the first target writes it (ADR-0054)
        if derivation.get("callable"):
            chain.append(_callable_call(str(derivation["callable"]), module, imports))
            continue
        if "algorithm" not in derivation:
            continue
        algorithm = str(derivation["algorithm"])
        try:
            block = with_codelist(standard, derivation, variable.get("codelist"))
        except ValueError:
            block = dict(derivation)
        params = {k: v for k, v in block.items() if k not in _NOT_PARAMS}
        text = render_formal_expression(
            standard, algorithm, params, target=str(variable.get("name"))
        )
        if text is None:
            chain.append(
                f"    # {variable.get('name')}: algorithm {algorithm!r} is not registered"
                " — derive inline"
            )
        else:
            text = _pins_as_frames(standard, algorithm, params, text)
            # The call from the namespace: a dotted verb keeps its sub-namespace (.occds).
            algo = get_algorithm(standard, algorithm)
            name_end = text.index("(")
            verb = algo.verb if algo else text[text.rfind(".", 0, name_end) + 1 : name_end]
            active, verb = _step(standard, active, verb)
            chain.append(f"    .{verb}{text[name_end:]}")

    lines = [
        f"# {name}" + (f" — {entry['label']}" if entry.get("label") else ""),
        f"# Generated by Fleet from {path.name}: one call per derived variable, in spec order.",
        "# Review before use: carry-through variables and raw columns are not derived here.",
        "import fleet",
        "import polars as pl",
        *sorted(set(imports)),
        "",
        "# %%",
    ]
    for frame in frames:
        lines.append(
            f'{frame.lower()} = fleet.frame(pl.read_parquet("TODO/{frame.lower()}.parquet"))'
            "  # declared in the spec"
        )
    source = frames[0].lower() if frames else f"{var}_raw"
    if not frames:
        lines.append(
            f'{var}_raw = fleet.frame(pl.read_csv("TODO/{var}_raw.csv"))  # the raw source'
        )
    lines += ["", "# %%", f"{var} = (", f"    {source}.{standard}"]
    for pin in inputs[1:] + pinned:
        lines.append(f'    .pin("{pin}", {pin.lower()})')
    lines += [*chain, "    .to_frame()", ")", ""]
    return "\n".join(lines)


def _step(standard: str, active: str, verb: str) -> tuple[str, str]:
    """The sub-namespace after *verb*, and the call as typed from the *active* one.

    A dotted verb leaves the chain on its sub-namespace: ``.pk.evid()`` is
    followed by ``.mdv()``, and a BDS verb or another sub-namespace by ``.adam``.
    """
    path, _, name = verb.rpartition(".")
    if not active or path == active:
        return path, name if active else verb
    if not path and registered_name(standard, f"{active}.{verb}"):
        return active, verb  # a shared verb
    return path, f"adam.{verb}"


def _pins_as_frames(standard: str, algorithm: str, params: dict[str, Any], text: str) -> str:
    """Write each pinned dataset name of a rendered call as its frame variable.

    ``from_spec`` resolves ``from_dataset: EX`` through the pin; the inline
    verb takes the frame itself, so the program passes ``ex``.
    """
    algo = get_algorithm(standard, algorithm)
    for param in algo.params if algo else ():
        value = params.get(param.name)
        if param.convert == "pin" and isinstance(value, str):
            text = text.replace(f"{param.kwarg}={value!r}", f"{param.kwarg}={value.lower()}")
    return text


#: A dotted Python name (``study.derivations.bmi``); spec text must match it to become code.
_DOTTED = re.compile(r"[A-Za-z_][\w.]*", re.ASCII)


def _callable_call(ref: str, module: str, imports: list[str]) -> str:
    """``.derivation(NAME)`` for a ``callable:`` reference, imported the way ``from_spec`` resolves it."""
    package, _, name = ref.rpartition(".")
    package = package or module
    if not (_DOTTED.fullmatch(package or "x") and _DOTTED.fullmatch(name)):
        # Spec text is not code: a reference that is not a dotted name is not copied in.
        return f"    # TODO: callable: {ref!r} is not a dotted Python name; write the call by hand"
    if package:
        imports.append(f"from {package} import {name}")
        return f"    .derivation({name})"
    return f"    .derivation({name})  # TODO: import {name} from the study's derivations module"


def _imports(tree: ast.AST) -> dict[str, str]:
    """Local name → dotted path, from the program's own import statements."""
    names: dict[str, str] = {}
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            for alias in node.names:
                names[alias.asname or alias.name] = f"{node.module}.{alias.name}"
        elif isinstance(node, ast.Import):
            for alias in node.names:
                root = alias.name.partition(".")[0]
                names[alias.asname or root] = alias.name if alias.asname else root
    return names


def _callable_row(
    standard: str,
    call: ast.Call,
    target: ast.Name | ast.Attribute,
    imported: dict[str, str],
    defined: set[str],
) -> dict[str, Any]:
    """A ``Derivation`` object dispatched bare — ``.derivation(AGEGR1)`` — as a ``callable:`` block.

    The reference is the dotted path the program itself imports it from,
    or the registered short name. The stanza takes the object's name, which
    Fleet's bare ``@derivation`` form makes the target; an object named
    outside the CDISC pattern (``add_pop_flags``) may produce several
    targets, so it is reported instead of guessed.
    """
    dotted = ast.unparse(target)
    root, _, rest = dotted.partition(".")
    if root in imported:
        dotted = imported[root] + (f".{rest}" if rest else "")
    name = dotted.rpartition(".")[2]
    row: dict[str, Any] = {
        "name": name,
        "verb": "derivation",
        "standard": standard,
        "line": call.func.end_lineno,
        "status": "stub",
        "block": None,
        "reason": "",
        "meta": {},
    }
    if not _NAME_RE.match(name):
        row["reason"] = (
            "a study-specific derivation whose targets are only known at runtime; "
            "run the pipeline and freeze it with to_spec_yaml()"
        )
    elif "." not in dotted and name in defined:
        row["reason"] = (
            "a study-specific derivation defined in this file; move it to the "
            "derivations package (fleet derivation add) so the spec can reference it"
        )
    else:
        row.update(status="ok", block={"algorithm": "derivation", "callable": dotted})
    return row


def _chain_standard(node: ast.expr) -> str | None:
    """The namespace a call chain hangs off (``raw.sdtm.…`` → ``"sdtm"``), if any.

    Walks receivers inward through attributes and calls; ``to_frame()`` ends
    the namespace, so frame methods after it are not verbs.
    """
    while True:
        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Attribute) and node.func.attr == "to_frame":
                return None
            node = node.func
        elif isinstance(node, ast.Attribute):
            if node.attr in _NAMESPACES:
                return node.attr
            node = node.value
        else:
            return None


def _verb_path(standard: str, receiver: ast.expr, verb: str) -> str:
    """*verb* with the sub-namespace it is called on: ``occds.treatment_emergent``."""
    node = receiver
    while isinstance(node, ast.Call | ast.Attribute):
        if isinstance(node, ast.Attribute):
            if node.attr in _NAMESPACES:
                break
            path = f"{node.attr}.{verb}"
            if registered_name(standard, path) or inline_only(standard, path):
                return path
            node = node.value
        else:
            node = node.func
    return verb


def _default_target(standard: str, path: str, call: ast.Call) -> str | None:
    """The variable a call with no positional argument writes (``.pk.evid()`` writes EVID)."""
    algo = get_algorithm(standard, registered_name(standard, path) or path)
    if algo is None or any(keyword.arg == "target" for keyword in call.keywords):
        return None
    return algo.fixed_target or algo.default_target


def _refusal(standard: str, target: str, block: dict[str, Any]) -> str:
    """Why ``from_spec`` refuses *block*, or an empty text."""
    try:
        parse_variable_spec(standard, {"target": target, **block})
    except ValidationError as err:
        return f"from_spec refuses the block: {err.errors()[0]['msg']}"
    return ""


def _row(standard: str, call: ast.Call, target: str, path: str) -> dict[str, Any]:
    verb = call.func.attr  # type: ignore[attr-defined]
    row: dict[str, Any] = {
        "name": target,
        "verb": verb,
        "standard": standard,
        "line": call.func.end_lineno,
        "status": "stub",
        "block": None,
        "reason": "",
        "meta": {},
    }
    if len(call.args) > 1:
        row["reason"] = "positional arguments besides the target"
        return row
    params: dict[str, Any] = {"target": target}
    for keyword in call.keywords:
        if keyword.arg is None:
            row["reason"] = "**kwargs expansion"
            return row
        try:
            params[keyword.arg] = ast.literal_eval(keyword.value)
        except ValueError:
            params[keyword.arg] = UNSERIALISABLE
    # A dotted verb is its own algorithm name; flag_first is flag with criteria: first.
    entry = inline_only(standard, path)
    algorithm = registered_name(standard, path)
    if entry is not None and entry.alternative_params:
        algorithm = entry.alternative
        params.update(entry.alternative_params)
    # None given for a default of None is the default, not a value.
    algo = get_algorithm(standard, algorithm) if algorithm else None
    for f in algo.params if algo else ():
        if params.get(f.kwarg, 0) is None and not f.required and f.default is None:
            del params[f.kwarg]
    node = VariableNode(name=target, verb=algorithm or verb, sources=[], method="", params=params)
    status, block, meta = derivation_from_lineage(standard, node)
    row["meta"] = meta
    not_literal = any(value is UNSERIALISABLE for value in params.values())
    problem = _refusal(standard, target, block) if status == "ok" and block else ""
    if status == "ok" and not problem:
        row.update(status="ok", block=block)
    elif problem:
        row["reason"] = problem
    elif entry is not None and not (entry.alternative_params and not_literal):
        row.update(status="unsupported", reason=entry.reason)
    elif algorithm is None:
        row.update(status="unknown", reason="not a spec-executable verb")
    elif not_literal:
        row["reason"] = "an argument is not a literal (expression, callable or variable)"
    else:
        row["reason"] = "the arguments match no spec algorithm"
    return row
