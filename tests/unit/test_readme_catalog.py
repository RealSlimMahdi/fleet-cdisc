"""The README namespace catalog lists the live verbs of each namespace (c1-180)."""

import re
from pathlib import Path

import polars as pl
import pytest

import fleet  # noqa: F401

README = Path(__file__).resolve().parents[2] / "README.md"

_ADAM = ["adsl", "occds", "onco", "ophtha", "peds", "vaccine", "metabolic", "neuro", "pk", "tte"]


def _block_verbs(text: str, accessor: str) -> list[str]:
    m = re.search(rf"<code>{re.escape(accessor)}</code></b>[^\n]*\n\n([^\n]*)\n", text)
    assert m, f"no README block for {accessor}"
    return re.findall(r"`([a-z_0-9]+)`", m.group(1))


def _namespaces() -> dict[str, object]:
    adam = pl.DataFrame().adam
    return {"df.adam": adam} | {f"df.adam.{n}": getattr(adam, n) for n in _ADAM}


@pytest.mark.skipif(not README.exists(), reason="README.md is not shipped here")
def test_each_specific_list_matches_verbs():
    text = README.read_text(encoding="utf-8").split("AUTO:NAMESPACES:BEGIN", 1)[1]
    live = {acc: set(ns.verbs()["verb"].to_list()) for acc, ns in _namespaces().items()}
    shared = set.intersection(*live.values())
    intro = text.split("<details>", 1)[0]
    assert set(re.findall(r"`([a-z_0-9]+)`", intro)) - {"fleet"} == shared
    for acc, verbs in live.items():
        assert set(_block_verbs(text, acc)) == verbs - shared, acc


LLMS = README.parent / "llms.txt"


def _llms_section(text: str, heading: str) -> str:
    m = re.search(rf"^## {re.escape(heading)}\n(.*?)(?=^## |\Z)", text, re.M | re.S)
    assert m, f"no llms.txt section {heading!r}"
    return m.group(1)


@pytest.mark.skipif(not LLMS.exists(), reason="llms.txt is not shipped here")
def test_llms_verb_sections_match_verbs():
    from fleet.sdtm._tdd_mixin import TrialDesignMixin

    text = LLMS.read_text(encoding="utf-8")
    live = {acc: set(ns.verbs()["verb"].to_list()) for acc, ns in _namespaces().items()}
    shared = set.intersection(*live.values())
    sdtm = set(pl.DataFrame().sdtm.verbs()["verb"].to_list()) - set(vars(TrialDesignMixin))
    expected = {
        "SDTM verbs": sdtm,
        "Shared ADaM verbs (available on all sub-namespaces)": shared,
        "ADaM verbs": live["df.adam"] - shared,
        "ADSL verbs": live["df.adam.adsl"] - shared,
        "OCCDS verbs": live["df.adam.occds"] - shared,
    }
    for heading, verbs in expected.items():
        listed = set(re.findall(r"^- `([a-z_0-9]+)\(", _llms_section(text, heading), re.M))
        assert listed == verbs, heading


@pytest.mark.skipif(not LLMS.exists(), reason="llms.txt is not shipped here")
def test_llms_mapping_table_names_namespaces_that_have_the_verb():
    text = LLMS.read_text(encoding="utf-8")
    live = {acc[3:]: set(ns.verbs()["verb"].to_list()) for acc, ns in _namespaces().items()}
    live["sdtm"] = set(pl.DataFrame().sdtm.verbs()["verb"].to_list())
    shared = set.intersection(*(v for k, v in live.items() if k != "sdtm"))
    rows = re.findall(r"^\| [^|]+ \| ([^|]+) \| ([^|]+) \| [^|]+ \|$", text, re.M)
    rows = [r for r in rows if r[0] not in ("Fleet Verb", "---")]
    assert rows
    for verb_cell, ns_cell in rows:
        verbs = set(re.findall(r"`([a-z_0-9]+)`", verb_cell))
        named = re.findall(r"`([a-z.]+)`", ns_cell)
        for ns in named:
            assert verbs <= live[ns], f"{ns} has not {verbs}"
        if "all sub-ns" in ns_cell:
            assert verbs <= shared, f"{verbs} are not on every ADaM namespace"
        elif verbs <= shared and any(ns.startswith("adam") for ns in named):
            raise AssertionError(f"{verbs} are on every ADaM namespace, not only {ns_cell}")
