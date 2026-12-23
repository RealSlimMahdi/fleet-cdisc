#!/usr/bin/env python3
"""Keep the Define-XML method text of each verb next to the code it describes.

``tests/fixtures/goldens/method_text.yaml`` holds, for each algorithm, a
fingerprint of the verb code and the method text for a set of blocks.  When
the code or the text changes, the check fails until a person has read the
text again and accepts it.

Usage
-----
Show what must be read again (exits 1 when there is something):

    uv run python scripts/gen_method_text.py --check

Accept the verbs you compared with their code, by name:

    uv run python scripts/gen_method_text.py --accept pk.blq_flag onco.aval_resp

There is no "accept everything" flag: a name says which rule you read.

The fingerprint reads the tokens of the verb and of the helpers and constants
it uses in its own module, in ``fleet.adam.utils`` and in ``fleet.core.dtc``.
A comment, a docstring or a new layout does not change it.
"""

from __future__ import annotations

import argparse
import ast
import hashlib
import importlib
import inspect
import io
import re
import sys
import textwrap
import tokenize
from pathlib import Path
from typing import Any

import yaml

import fleet

ROOT = Path(__file__).resolve().parent.parent
PACKAGE = Path(fleet.__file__).parent
LOCK = ROOT / "tests" / "fixtures" / "goldens" / "method_text.yaml"
HEADER = (
    "# The method text of each algorithm, and a fingerprint of the code it describes.\n"
    "# Do not edit. Read the text and the verb, then run:\n"
    "#   uv run python scripts/gen_method_text.py --accept <algorithm> ...\n"
)

#: Modules, besides the module of the verb, whose helpers hold clinical rules.
RULE_MODULES = frozenset({"fleet.adam.utils", "fleet.core.dtc"})
#: Helpers that build the plan and hold no rule.
PLUMBING = frozenset(
    {
        "_chain",
        "_materialise_then",
        "_with_lazy",
        "_require_columns",
        "_require_pin",
        "_pin_join_key",
        "_note_row_change",
        "_sub_namespace",
    }
)
_CONSTANTS = (str, int, float, bool, tuple, list, dict, set, frozenset, re.Pattern)
_LAYOUT = {
    tokenize.COMMENT,
    tokenize.NL,
    tokenize.NEWLINE,
    tokenize.INDENT,
    tokenize.DEDENT,
    tokenize.ENDMARKER,
}


def _code_tokens(source: str, tree: ast.Module) -> list[str]:
    """The tokens of *source* with no comment, docstring, layout or trailing comma."""
    docs: set[int] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and ast.get_docstring(node, clean=False) is not None:
            doc = node.body[0]
            docs.update(range(doc.lineno, (doc.end_lineno or doc.lineno) + 1))
    tokens = [
        token.string
        for token in tokenize.generate_tokens(io.StringIO(source).readline)
        if token.type not in _LAYOUT and token.start[0] not in docs
    ]
    return [
        text
        for text, following in zip(tokens, [*tokens[1:], ""])
        if not (text == "," and following in (")", "]", "}"))
    ]


def _constant(value: Any) -> str:
    """A text of *value* that is the same in each run and on each computer.

    A set has no order, and a path constant holds the folder of the install.
    """
    if isinstance(value, set | frozenset):
        return f"set({', '.join(sorted(map(_constant, value)))})"
    if isinstance(value, dict):
        return f"dict({', '.join(f'{_constant(k)}: {_constant(v)}' for k, v in value.items())})"
    if isinstance(value, list | tuple):
        return f"list({', '.join(map(_constant, value))})"
    return repr(value).replace(str(PACKAGE), "<fleet>")


def _parts(fn: Any, owner: type, seen: dict[str, str]) -> None:
    """Add the tokens of *fn*, and of the rule helpers and constants it uses, to *seen*."""
    fn = inspect.unwrap(getattr(fn, "__func__", fn))
    key = f"{fn.__module__}.{fn.__qualname__}"
    if key in seen:
        return
    source = textwrap.dedent(inspect.getsource(fn))
    tree = ast.parse(source)
    seen[key] = " ".join(_code_tokens(source, tree))

    names = dict(fn.__globals__)
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module in RULE_MODULES:
            module = importlib.import_module(node.module)
            names.update({a.asname or a.name: getattr(module, a.name) for a in node.names})
    used = [names.get(n.id) for n in ast.walk(tree) if isinstance(n, ast.Name)]
    constants = {
        n.id: names[n.id] for n in ast.walk(tree) if isinstance(n, ast.Name) and n.id in names
    }
    for name, value in constants.items():
        if isinstance(value, _CONSTANTS) and not name.startswith("__"):
            seen[f"{fn.__module__}.{name}"] = _constant(value)
    used += [
        getattr(owner, n.attr, None)
        for n in ast.walk(tree)
        if isinstance(n, ast.Attribute)
        and isinstance(n.value, ast.Name)
        and n.value.id in ("self", "cls")
        and n.attr.startswith("_")
        and n.attr not in PLUMBING
    ]
    for value in used:
        helper = inspect.unwrap(getattr(value, "__func__", value)) if callable(value) else None
        if inspect.isfunction(helper) and (
            helper.__module__ == fn.__module__ or helper.__module__ in RULE_MODULES
        ):
            _parts(helper, owner, seen)


def fingerprint(standard: str, algorithm: str) -> str:
    """A short hash of the code that decides the values of *algorithm*."""
    from fleet.core import spec_registry
    from fleet.core.lineage import defining_method_path

    algo = spec_registry.get_algorithm(standard, algorithm)
    assert algo is not None, algorithm
    path = defining_method_path(spec_registry._namespace_class(standard), algo.verb)
    module, cls, name = path.rsplit(".", 2)
    owner = getattr(importlib.import_module(module), cls)
    parts: dict[str, str] = {}
    _parts(getattr(owner, name), owner, parts)
    text = "\n".join(f"{key}: {parts[key]}" for key in sorted(parts))
    return hashlib.sha256(text.encode()).hexdigest()[:16]


def current() -> dict[str, dict[str, Any]]:
    """``standard/algorithm`` → the fingerprint and the texts of the code as it is now."""
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from fleet.core.spec_registry import algorithm_names, render_method_text
    from tests.unit.test_method_text import blocks_to_review

    out: dict[str, dict[str, Any]] = {}
    for standard in ("sdtm", "adam"):
        for name in algorithm_names(standard):
            texts = {
                yaml.safe_dump(
                    block, default_flow_style=True, sort_keys=False, width=10_000
                ).strip(): (render_method_text(standard, name, block, target=target))
                for target, block in blocks_to_review(standard, name)
            }
            out[f"{standard}/{name}"] = {"code": fingerprint(standard, name), "text": texts}
    return out


def load() -> dict[str, dict[str, Any]]:
    """The accepted state, empty when there is no file."""
    return (yaml.safe_load(LOCK.read_text(encoding="utf-8")) or {}) if LOCK.exists() else {}


def problems(now: dict[str, dict[str, Any]], accepted: dict[str, dict[str, Any]]) -> list[str]:
    """What a person must read again, one line per algorithm."""
    out = []
    for key, entry in now.items():
        old = accepted.get(key)
        if old is None:
            out.append(f"{key}: new, its method text was never accepted")
        elif old["code"] != entry["code"]:
            out.append(f"{key}: the code of the verb changed, read its method text again")
        elif old["text"] != entry["text"]:
            out.append(f"{key}: the method text changed, compare it with the verb")
    out += [f"{key}: is no longer an algorithm" for key in accepted if key not in now]
    return out


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    group = parser.add_mutually_exclusive_group(required=True)
    group.add_argument("--check", action="store_true", help="exit 1 when a text must be read")
    group.add_argument("--accept", nargs="+", metavar="ALGORITHM", help="algorithms you reviewed")
    args = parser.parse_args()

    now, accepted = current(), load()
    if args.check:
        found = problems(now, accepted)
        for line in found:
            print(line)
        if found:
            print("\nThen: uv run python scripts/gen_method_text.py --accept <algorithm> ...")
        return 1 if found else 0

    for name in args.accept:
        keys = [k for k in {*now, *accepted} if name in (k, k.partition("/")[2])]
        if not keys:
            parser.error(f"{name!r} is not an algorithm")
        for key in sorted(keys):
            if key not in now:
                del accepted[key]
                continue
            accepted[key] = now[key]
            print(f"{key}")
            for block, text in now[key]["text"].items():
                print(f"  {block}\n    {text}")
    body = yaml.safe_dump(accepted, sort_keys=True, allow_unicode=True, width=10_000)
    LOCK.write_text(HEADER + body, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
