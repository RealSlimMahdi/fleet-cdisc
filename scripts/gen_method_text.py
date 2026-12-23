#!/usr/bin/env python3
"""Keep the Define-XML method text of each verb next to the code it describes.

``tests/fixtures/goldens/method_text.yaml`` is the review sheet.  Each verb has
one text, with ``{option}`` in the place of a column, a number or a value of the
study, and then only the sentences that another option changes.  A fingerprint
of the verb code is next to it.  When the code or a text changes, the check
fails until a person has read the text again and accepts it.

``method_text_older.yaml`` holds the verbs whose text is still a template
(issue #252), one full text for each block.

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
import difflib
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
GOLDENS = ROOT / "tests" / "fixtures" / "goldens"
LOCK = GOLDENS / "method_text.yaml"
OLDER = GOLDENS / "method_text_older.yaml"
_RUN = (
    "# Do not edit. Read the text and the verb, then run:\n"
    "#   uv run python scripts/gen_method_text.py --accept <algorithm> ...\n"
)
HEADER = (
    "# The Define-XML method text of each verb, for review.\n"
    "#   text     the text. {option} is a column, a number or a value that the study gives.\n"
    "#   uses     the other options of this text. They are not the defaults of Fleet.\n"
    "#   options  only what changes when the study gives another option.\n"
    "#   code, rendered   fingerprints of the verb and of the full texts.\n" + _RUN
)
OLDER_HEADER = "# The older method texts, still to review (issue #252).\n" + _RUN

#: Options whose value goes into the text as it is, besides columns and numbers.
_AS_GIVEN = frozenset(
    {"flag_value", "no_event_value", "sex_male_value", "sex_female_value", "blq_label"}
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


class _Number(float):
    """A number that prints as its option (``{threshold}``) and compares as the number."""

    option: str

    def __str__(self) -> str:
        return self.option

    def __format__(self, spec: str) -> str:
        return self.option


def _placeholders(algorithm: str, block: dict[str, Any]) -> dict[str, Any]:
    """The block with ``{option}`` for each column, number and value of the study."""
    from fleet.core.spec_registry import get_algorithm
    from tests.unit.test_method_text import is_column_key

    algo = get_algorithm("adam", algorithm)
    assert algo is not None
    out: dict[str, Any] = {}
    for f in algo.params:
        value = block.get(f.name, f.default)
        named = f"{{{f.name}}}"
        if isinstance(value, str) and (f.name in _AS_GIVEN or is_column_key(algorithm, f)):
            value = named
        elif type(value) in (int, float):
            value = _Number(value)
            value.option = named
        out[f.name] = value
    return out


def _sentences(text: str) -> list[str]:
    return [part for line in text.split("\n") for part in re.split(r"(?<=[.]) (?=[A-Z'{])", line)]


def _template(algorithm: str, block: dict[str, Any]) -> str:
    """The text with ``{option}``; ``{n} year(s)``, because the number is not known."""
    from fleet.core.spec_registry import render_method_text

    text = render_method_text("adam", algorithm, _placeholders(algorithm, block))
    assert text is not None
    return re.sub(
        r"(\{\w+\} (?:decimal place|significant digit|year|hour|day))s?\b", r"\1(s)", text
    )


def _changes(before: str, after: str) -> list[dict[str, str]]:
    """The sentences of *before* that *after* replaces."""
    old, new = _sentences(before), _sentences(after)
    out = []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, old, new, False).get_opcodes():
        if tag != "equal":
            change = {"instead_of": "\n".join(old[i1:i2]), "text": "\n".join(new[j1:j2])}
            out.append({key: value or "(nothing)" for key, value in change.items()})
    return out


def _yaml(value: Any) -> str:
    return (
        yaml.safe_dump(value, default_flow_style=True, width=10_000).strip().removesuffix("\n...")
    )


def _given(block: dict[str, Any], base: dict[str, Any]) -> str:
    """``unit: decimal``: the options of *block* that differ from *base*."""
    return ", ".join(f"{k}: {_yaml(v)}" for k, v in block.items() if k not in base or base[k] != v)


def _review(algorithm: str) -> dict[str, Any]:
    """One entry of the review sheet."""
    from fleet.core.spec_registry import render_method_text
    from tests.unit.test_method_text import blocks_to_review, variants

    blocks = [block for _, block in blocks_to_review("adam", algorithm)]
    base = blocks[0]
    text = _template(algorithm, base)
    uses = {
        name: value
        for name, value in _placeholders(algorithm, base).items()
        if value is not None
        and not isinstance(value, _Number)
        and value != f"{{{name}}}"
        and name != "blq_text"
    }
    options: list[dict[str, Any]] = []
    for change, extra in variants(algorithm):
        before = {**base, **extra}
        changes = _changes(_template(algorithm, before), _template(algorithm, {**before, **change}))
        if not changes:
            continue
        option = {"option": _given({**before, **change}, before)}
        # The other option is named when it changes the text by itself.
        if extra and _template(algorithm, before) != text:
            option["together_with"] = _given(before, base)
        entry = {**option, "changes": changes}
        if entry not in options:
            options.append(entry)
    full = "\n\n".join(str(render_method_text("adam", algorithm, block)) for block in blocks)
    return {
        "rendered": hashlib.sha256(full.encode()).hexdigest()[:16],
        "text": text,
        **({"uses": uses} if uses else {}),
        **({"options": options} if options else {}),
    }


def current() -> dict[str, dict[str, Any]]:
    """``standard/algorithm`` → the fingerprint and the texts of the code as it is now."""
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from fleet.core._method_text import METHOD_TEXT
    from fleet.core.spec_registry import algorithm_names, render_method_text
    from tests.unit.test_method_text import blocks_to_review

    out: dict[str, dict[str, Any]] = {}
    for standard in ("sdtm", "adam"):
        for name in algorithm_names(standard):
            code = {"code": fingerprint(standard, name)}
            if name in METHOD_TEXT:
                out[f"{standard}/{name}"] = {**code, **_review(name)}
                continue
            texts = {
                yaml.safe_dump(
                    block, default_flow_style=True, sort_keys=False, width=10_000
                ).strip(): (render_method_text(standard, name, block, target=target))
                for target, block in blocks_to_review(standard, name)
            }
            out[f"{standard}/{name}"] = {**code, "text": texts}
    return out


def load() -> dict[str, dict[str, Any]]:
    """The accepted state, empty when there is no file."""
    out: dict[str, dict[str, Any]] = {}
    for path in (LOCK, OLDER):
        if path.exists():
            out |= yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return out


class _Dumper(yaml.SafeDumper):
    """Writes a text of several lines as a block, so it reads as in the define."""


_Dumper.add_representer(
    str,
    lambda dumper, text: dumper.represent_scalar(
        "tag:yaml.org,2002:str", text, style="|" if "\n" in text else None
    ),
)


def save(accepted: dict[str, dict[str, Any]]) -> None:
    """Write the review sheet, and the older texts in their own file."""
    from fleet.core._method_text import METHOD_TEXT

    for path, header, reviewed in ((LOCK, HEADER, True), (OLDER, OLDER_HEADER, False)):
        entries = {
            key: accepted[key]
            for key in sorted(accepted)
            if (key.partition("/")[2] in METHOD_TEXT) is reviewed
        }
        body = "\n".join(
            yaml.dump({k: v}, Dumper=_Dumper, sort_keys=False, allow_unicode=True, width=10_000)
            for k, v in entries.items()
        )
        path.write_text(f"{header}\n{body}", encoding="utf-8")


def problems(now: dict[str, dict[str, Any]], accepted: dict[str, dict[str, Any]]) -> list[str]:
    """What a person must read again, one line per algorithm."""
    out = []
    for key, entry in now.items():
        old = accepted.get(key)
        if old is None:
            out.append(f"{key}: new, its method text was never accepted")
        elif old["code"] != entry["code"]:
            out.append(f"{key}: the code of the verb changed, read its method text again")
        elif old != entry:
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
            print(f"{key}\n{now[key]['text']}\n")
    save(accepted)
    return 0


if __name__ == "__main__":
    sys.exit(main())
