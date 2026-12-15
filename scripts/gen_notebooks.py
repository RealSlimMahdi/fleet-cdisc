#!/usr/bin/env python3
"""Generate the Colab notebooks under ``notebooks/`` from the example pages.

Usage
-----
Regenerate every notebook:

    uv run python scripts/gen_notebooks.py

CI stale-check (exits 1 if a notebook is out of date):

    uv run python scripts/gen_notebooks.py --check

The page is the source. Each Python block that runs becomes a code cell; a
block marked ``<!-- docs:no-run: ... -->``, a bash block and a sample output
stay text. The notebook installs Fleet from ``main``, so it runs the code the
docs site shows. Edit the page, never the notebook.
"""

from __future__ import annotations

import argparse
import json
import posixpath
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
OUT_DIR = ROOT / "notebooks"
REPO = "RealSlimMahdi/fleet-cdisc"
#: The "dev" docs version is built from main, the code the notebook installs.
SITE_URL = "https://realslimmahdi.github.io/fleet-cdisc/dev/"
PILOT_CODELISTS = ROOT / "examples" / "cdiscpilot01" / "sdtm" / "codelists.py"

#: Page under docs/ → codelist classes its setup cell writes to metadata/sdtm/codelists.py.
PAGES: dict[str, dict[str, str]] = {
    "examples/full_pipeline.md": {"SEX": "C66731", "VSTESTCD": "C66741"},
    "examples/adtte_pipeline.md": {},
    "examples/tdd_pipeline.md": {},
}

BADGE_IMG = (
    "https://img.shields.io/badge/Open_in_Colab-F9AB00"
    "?style=for-the-badge&logo=googlecolab&logoColor=white"
)

_FENCE_RE = re.compile(
    r"(?:<!--\s*docs:no-run[^>]*-->[ \t]*\n[ \t]*\n)?^```(?P<lang>\w*)[^\n]*\n.*?\n```[ \t]*$",
    re.DOTALL | re.MULTILINE,
)
_NO_RUN_RE = re.compile(r"<!--\s*docs:no-run[^>]*-->[ \t]*\n[ \t]*\n")
_ADMONITION_RE = re.compile(
    r'^!!! \w+(?: "(?P<title>[^"]*)")?\n(?P<body>(?:    .*\n|[ \t]*\n)+)', re.MULTILINE
)
_REL_LINK_RE = re.compile(r"\]\((?!https?://|#)(?P<path>[^)#\s]+)\.md(?P<anchor>#[^)\s]*)?\)")

INSTALL_CELL = f"""\
try:
    import fleet  # noqa: F401
except ModuleNotFoundError:  # Colab: install Fleet from main, the code the docs show
    import subprocess
    import sys

    subprocess.check_call(
        [
            sys.executable,
            "-m",
            "pip",
            "install",
            "-q",
            "fleet-cdisc @ git+https://github.com/{REPO}.git@main",
        ]
    )"""


def colab_url(page: str) -> str:
    """Return the Colab URL of the notebook generated from *page*."""
    return f"https://colab.research.google.com/github/{REPO}/blob/main/notebooks/{Path(page).stem}.ipynb"


def badge(page: str) -> str:
    """Return the Markdown badge line that each page carries under its title."""
    return f"[![Open in Colab]({BADGE_IMG})]({colab_url(page)})"


def _markdown(text: str, page: str) -> str:
    """Make page Markdown readable in Jupyter: no badge, plain notes, absolute links."""
    text = text.replace(badge(page), "")

    def admonition(m: re.Match) -> str:
        lines = [f"> **{m['title']}**" if m["title"] else "> **Note**", ">"]
        lines += [f"> {line[4:]}".rstrip() for line in m["body"].rstrip("\n").splitlines()]
        return "\n".join(lines) + "\n"

    text = _ADMONITION_RE.sub(admonition, text)

    def link(m: re.Match) -> str:
        target = posixpath.normpath(posixpath.join(posixpath.dirname(page), m["path"]))
        path = target.removesuffix("index").rstrip("/")
        return f"]({SITE_URL}{path + '/' if path else ''}{m['anchor'] or ''})"

    return _REL_LINK_RE.sub(link, text).strip()


def _codelists_cell(classes: dict[str, str]) -> str:
    """Return a setup cell that writes the named pilot codelist classes to the study path."""
    source = PILOT_CODELISTS.read_text(encoding="utf-8")
    chunks = []
    for concept in classes.values():
        m = re.search(rf"^class {concept}:\n.*?(?=^class |\Z)", source, re.DOTALL | re.MULTILINE)
        if m is None:
            raise SystemExit(f"{PILOT_CODELISTS}: no class {concept}")
        chunks.append(m.group(0).rstrip() + "\n")
    aliases = "".join(f"{name} = {concept}\n" for name, concept in classes.items())
    module = "\n\n".join(chunks) + "\n\n" + aliases
    if "'''" in module or "\\" in module:
        raise SystemExit("codelist text contains ''' or a backslash and cannot be embedded")
    return (
        "# Colab setup: in a study, `fleet init ct` writes this file.\n"
        "# These classes are copied from examples/cdiscpilot01/sdtm/codelists.py.\n"
        "from pathlib import Path\n\n"
        'Path("metadata/sdtm").mkdir(parents=True, exist_ok=True)\n'
        f"Path(\"metadata/sdtm/codelists.py\").write_text('''\\\n{module}''')"
    )


def _cell(kind: str, source: str, index: int) -> dict:
    cell = {
        "cell_type": kind,
        "id": f"cell-{index:02d}",
        "metadata": {},
        "source": source.splitlines(keepends=True),
    }
    if kind == "code":
        cell |= {"execution_count": None, "outputs": []}
    return cell


def build(page: str) -> str:
    """Return the notebook JSON text generated from the docs page *page*."""
    text = (ROOT / "docs" / page).read_text(encoding="utf-8")
    if badge(page) not in text:
        raise SystemExit(f"docs/{page}: add this line under the title:\n{badge(page)}")
    title, _, body = text.partition("\n")
    cells: list[tuple[str, str]] = [
        (
            "markdown",
            f"{title}\n\nGenerated from [docs/{page}]({SITE_URL}{page[:-3]}/) by "
            "`scripts/gen_notebooks.py`. Run the cells in order.",
        ),
        ("code", INSTALL_CELL),
    ]
    if PAGES[page]:
        cells.append(("code", _codelists_cell(PAGES[page])))
    pending = ""
    pos = 0
    for m in _FENCE_RE.finditer(body):
        block = m.group(0)
        if m["lang"] == "python" and not _NO_RUN_RE.match(block):
            pending += body[pos : m.start()]
            if md := _markdown(pending, page):
                cells.append(("markdown", md))
            code = block.split("\n", 1)[1].rsplit("\n", 1)[0]
            cells.append(("code", code))
            pending = ""
        else:
            pending += body[pos : m.start()] + _NO_RUN_RE.sub("", block)
        pos = m.end()
    if md := _markdown(pending + body[pos:], page):
        cells.append(("markdown", md))
    notebook = {
        "cells": [_cell(kind, src, i) for i, (kind, src) in enumerate(cells)],
        "metadata": {
            "colab": {"provenance": []},
            "kernelspec": {"display_name": "Python 3", "language": "python", "name": "python3"},
            "language_info": {"name": "python"},
        },
        "nbformat": 4,
        "nbformat_minor": 5,
    }
    return json.dumps(notebook, indent=1, ensure_ascii=False) + "\n"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--check", action="store_true", help="exit 1 if a notebook is stale")
    args = parser.parse_args()
    stale = []
    for page in PAGES:
        out = OUT_DIR / f"{Path(page).stem}.ipynb"
        text = build(page)
        if args.check:
            if not out.exists() or out.read_text(encoding="utf-8") != text:
                stale.append(out.relative_to(ROOT).as_posix())
        else:
            OUT_DIR.mkdir(exist_ok=True)
            out.write_text(text, encoding="utf-8")
            print(f"wrote {out.relative_to(ROOT)}")
    if stale:
        print(
            "Stale notebooks: " + ", ".join(stale) + "\n"
            "Regenerate with: uv run python scripts/gen_notebooks.py",
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
