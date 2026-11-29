"""Tests for the defects that a review found in the fixes LIN-F01 to LIN-F08."""

from __future__ import annotations

import warnings

import polars as pl
import pytest
import yaml

import fleet  # noqa: F401
from fleet.core.derivation import derivation

_DM = """\
┌─────────┬────────┐
│ USUBJID ┆ WEIGHT │
│ ---     ┆ ---    │
│ str     ┆ f64    │
╞═════════╪════════╡
│ 1       ┆ 154.0  │
│ 2       ┆ 176.0  │
└─────────┴────────┘
"""

_CALLS: list[str] = []


@derivation(targets=["SAFFL", "ITTFL"])
def revc_pop_flags(df: pl.DataFrame) -> pl.DataFrame:
    """Population flags. WEIGHT is converted from lb to kg."""
    _CALLS.append("revc_pop_flags")
    return df.with_columns(SAFFL=pl.lit("Y"), ITTFL=pl.lit("Y"), WEIGHT=pl.col("WEIGHT") / 2.2046)


@derivation(targets=["SAFFL"], changes_rows=True)
def revc_pop_rows(df: pl.DataFrame) -> pl.DataFrame:
    """Safety flag. Subject 2 is not in the population and is removed."""
    _CALLS.append("revc_pop_rows")
    return df.with_columns(SAFFL=pl.lit("Y")).filter(pl.col("USUBJID") == "1")


def _blocks(text: str) -> dict[str, dict | None]:
    variables = yaml.safe_load(text)["datasets"][0]["variables"]
    return {v["name"]: v.get("derivation") for v in variables}


# ── Defect 1: LIN-F02 with LIN-F03 ────────────────────────────────────────────────────


def test_lin_f02_callable_is_on_the_first_declared_target_and_the_spec_replays(tmp_path):
    """LIN-F02: callable: was on WEIGHT, a column not in targets=, and from_spec stopped."""
    dm = pl.from_repr(_DM)
    with pytest.warns(UserWarning, match=r"changed \['WEIGHT'\]"):
        ns = dm.adam.adsl.derivation(revc_pop_flags)
    inline = ns.to_frame()
    path = tmp_path / "adsl.yaml"
    blocks = _blocks(ns.to_spec_yaml(dataset="ADSL", path=path))
    assert blocks["SAFFL"] == {"algorithm": "derivation", "callable": revc_pop_flags.dotted_path}
    for name in ("WEIGHT", "ITTFL"):
        assert blocks[name] == {"algorithm": "derivation", "from_callable": "SAFFL"}

    _CALLS.clear()
    with pytest.warns(UserWarning, match=r"changed \['WEIGHT'\]"):
        replay = dm.adam.from_spec(path, dataset="ADSL").to_frame()
    assert replay.equals(inline)
    assert replay["WEIGHT"].round(2).to_list() == [69.85, 79.83]
    assert _CALLS == ["revc_pop_flags"]  # one run (ADR-0054)


def test_lin_f02_a_declared_row_change_replays_with_the_inline_rows(tmp_path):
    """LIN-F02: with changes_rows=True, callable: was on USUBJID and from_spec stopped."""
    dm = pl.from_repr(_DM)
    ns = dm.adam.adsl.derivation(revc_pop_rows)
    inline = ns.to_frame()
    assert inline.height == 1
    path = tmp_path / "adsl.yaml"
    blocks = _blocks(ns.to_spec_yaml(dataset="ADSL", path=path))
    assert blocks["SAFFL"] == {"algorithm": "derivation", "callable": revc_pop_rows.dotted_path}
    for name in ("USUBJID", "WEIGHT"):
        assert blocks[name] == {"algorithm": "derivation", "from_callable": "SAFFL"}

    _CALLS.clear()
    replay = dm.adam.from_spec(path, dataset="ADSL").to_frame()
    assert replay.equals(inline)
    assert _CALLS == ["revc_pop_rows"]


def test_lin_f02_from_callable_of_a_block_that_does_not_run_stops(tmp_path):
    """LIN-F02: a from_callable: block whose callable: block is omitted must not pass."""
    from fleet.core.exceptions import SpecError

    dm = pl.from_repr(_DM)
    with pytest.warns(UserWarning, match=r"changed \['WEIGHT'\]"):
        ns = dm.adam.adsl.derivation(revc_pop_flags)
    path = tmp_path / "adsl.yaml"
    ns.to_spec_yaml(dataset="ADSL", path=path)
    with pytest.raises(SpecError, match=r"WEIGHT: from_callable: 'SAFFL' names a callable"):
        dm.adam.from_spec(path, dataset="ADSL", omit=["SAFFL", "ITTFL"]).to_frame()


# ── Defect 2: LIN-F01, a row step is a reader ─────────────────────────────────────────

_ADVS = """\
┌─────────┬────────┐
│ USUBJID ┆ AVAL   │
│ ---     ┆ ---    │
│ str     ┆ f64    │
╞═════════╪════════╡
│ 1       ┆ 120.44 │
│ 2       ┆ 120.6  │
└─────────┴────────┘
"""


def _stub_names(text: str) -> list[str]:
    return [
        name
        for name, block in _blocks(text).items()
        if block and str(block.get("callable", "")).startswith("TODO_")
    ]


def test_lin_f01_a_column_changed_after_a_row_step_read_it_is_a_stub():
    """LIN-F01: a where on AVAL before a round of AVAL froze to a spec that kept one row."""
    advs = pl.from_repr(_ADVS)
    ns = (
        advs.adam.derivation("F", expression="pl.lit('Y')")
        .whereclauses(where="AVAL > 120.2")
        .derivation("AVAL", expression="pl.col('AVAL').round(0)")
    )
    assert ns.to_frame().height == 2
    with pytest.warns(UserWarning, match="AVAL is changed after the row step whereclauses read"):
        text = ns.to_spec_yaml(dataset="ADVS")
    assert _stub_names(text) == ["AVAL"]


def test_lin_f01_a_row_step_after_the_last_change_is_no_hazard(tmp_path):
    """LIN-F01: a where that reads the last value of AVAL must freeze with no stub."""
    advs = pl.from_repr(_ADVS)
    ns = advs.adam.derivation("AVAL", expression="pl.col('AVAL').round(0)").whereclauses(
        where="AVAL > 120.2"
    )
    path = tmp_path / "advs.yaml"
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        text = ns.to_spec_yaml(dataset="ADVS", path=path)
    assert _stub_names(text) == []
    replay = advs.adam.from_spec(path, dataset="ADVS", overwrite=True).to_frame()
    assert replay.equals(ns.to_frame())


def test_lin_f01_a_nodup_key_changed_after_the_step_is_a_stub():
    """LIN-F01: nodup reads its subset and order_by columns, as a where reads its columns."""
    advs = pl.from_repr(_ADVS)
    ns = (
        advs.adam.derivation("F", expression="pl.lit('Y')")
        .nodup(subset="F", order_by="AVAL", keep="first")
        .derivation("AVAL", expression="pl.col('AVAL') * -1")
    )
    with pytest.warns(UserWarning, match="AVAL is changed after the row step nodup read"):
        text = ns.to_spec_yaml(dataset="ADVS")
    assert _stub_names(text) == ["AVAL"]


# ── Defect 3: LIN-F01 and LIN-F03, a frame derivation with no sources= is a reader ────


@derivation(targets=["DBL"])
def revc_dbl(df: pl.DataFrame) -> pl.DataFrame:
    """Two times AVAL. The function declares no sources=."""
    return df.with_columns(DBL=pl.col("AVAL") * 2)


@derivation(targets=["DBL"], sources=["USUBJID"])
def revc_dbl_declared(df: pl.DataFrame) -> pl.DataFrame:
    """A constant per subject. The function declares that it reads USUBJID only."""
    return df.with_columns(DBL=pl.lit(2.0))


def test_lin_f01_a_column_changed_after_an_undeclared_frame_derivation_is_a_stub():
    """LIN-F01: DBL read AVAL with no sources=, AVAL was rounded later, and no warning came."""
    advs = pl.from_repr(_ADVS)
    ns = advs.adam.derivation(revc_dbl).derivation("AVAL", expression="pl.col('AVAL').round(0)")
    assert ns.to_frame()["DBL"].to_list() == [240.88, 241.2]
    with pytest.warns(UserWarning, match="AVAL is changed after DBL read it"):
        text = ns.to_spec_yaml(dataset="ADVS")
    assert _stub_names(text) == ["AVAL"]


def test_lin_f01_a_frame_derivation_with_declared_sources_reads_only_them():
    """LIN-F01: with sources=["USUBJID"], a later round of AVAL is no hazard for DBL."""
    advs = pl.from_repr(_ADVS)
    ns = advs.adam.derivation(revc_dbl_declared).derivation(
        "AVAL", expression="pl.col('AVAL').round(0)"
    )
    with warnings.catch_warnings():
        warnings.simplefilter("error")
        text = ns.to_spec_yaml(dataset="ADVS")
    assert _stub_names(text) == []


def test_lin_f01_an_undeclared_frame_derivation_on_a_derived_target_is_a_stub():
    """LIN-F01: a function with no sources= that writes DBL again can read the first DBL."""
    advs = pl.from_repr(_ADVS)
    ns = advs.adam.derivation("DBL", expression="pl.col('AVAL') * 3").derivation(revc_dbl)
    with pytest.warns(UserWarning, match="the last step of DBL reads DBL"):
        text = ns.to_spec_yaml(dataset="ADVS")
    assert _stub_names(text) == ["DBL"]


def test_lin_f01_two_expression_derivations_in_a_row_are_two_steps():
    """LIN-F01: only the nodes of one frame function are one step in the order check."""
    advs = pl.from_repr(_ADVS)
    ns = advs.adam.derivation("DBL", expression="pl.col('AVAL') * 2").derivation(
        "AVAL", expression="pl.col('AVAL').round(0)"
    )
    with pytest.warns(UserWarning, match="AVAL is changed after DBL read it"):
        text = ns.to_spec_yaml(dataset="ADVS")
    assert _stub_names(text) == ["AVAL"]


# ── Defect 4: LIN-F05, a named column and a selector in one expression ────────────────

_VS = """\
┌─────────┬────────┬────────┐
│ USUBJID ┆ HEIGHT ┆ WEIGHT │
│ ---     ┆ ---    ┆ ---    │
│ str     ┆ f64    ┆ f64    │
╞═════════╪════════╪════════╡
│ 1       ┆ 170.0  ┆ 154.0  │
└─────────┴────────┴────────┘
"""


def test_lin_f05_a_named_column_and_a_selector_give_both_origins():
    """LIN-F05: HEIGHT plus a regex on WEIGHT recorded HEIGHT only, so a hazard was missed."""
    from fleet.core.lineage import lineage_of

    vs = pl.from_repr(_VS)
    total = pl.col("HEIGHT") + pl.sum_horizontal(pl.col("^WEI.*$"))
    ns = vs.adam.derivation("TOT", expression=total)
    assert lineage_of(ns)[-1].sources == ["HEIGHT", "WEIGHT"]

    ns = ns.derivation("WEIGHT", expression="pl.col('WEIGHT') / 2.2046")
    with pytest.warns(UserWarning, match="WEIGHT is changed after TOT read it"):
        text = ns.to_spec_yaml(dataset="ADVS")
    assert "WEIGHT" in _stub_names(text)


# ── Defect 5: LIN-F03, a cast is a change ─────────────────────────────────────────────


def test_lin_f03_a_frame_derivation_that_only_casts_a_column_records_it():
    """LIN-F03: a cast of AGE from Int64 to Float64 gave no warning and no lineage node."""
    from fleet.core.lineage import latest_lineage_of

    dm = pl.from_repr("""\
┌─────────┬─────┐
│ USUBJID ┆ AGE │
│ ---     ┆ --- │
│ str     ┆ i64 │
╞═════════╪═════╡
│ 1       ┆ 30  │
│ 2       ┆ 70  │
└─────────┴─────┘
""")

    @derivation(targets=["SAFFL"])
    def revc_cast_age(df: pl.DataFrame) -> pl.DataFrame:
        """Safety flag. Also casts AGE to a float."""
        return df.with_columns(SAFFL=pl.lit("Y"), AGE=pl.col("AGE").cast(pl.Float64))

    with pytest.warns(UserWarning, match=r"changed \['AGE'\], not declared in targets="):
        ns = dm.adam.adsl.derivation(revc_cast_age)
    assert [n.name for n in latest_lineage_of(ns)] == ["SAFFL", "AGE"]


# ── Defect 7: LIN-F08, the last age-group example with an upper otherwise() ───────────


def test_lin_f08_no_example_ends_an_age_group_with_an_upper_otherwise():
    """LIN-F08: ``.otherwise(pl.lit(">65"))`` in *Advanced* put a missing AGE in ">65"."""
    import re
    from pathlib import Path

    root = Path(__file__).parents[2]
    trap = re.compile(r"""otherwise\(\s*(pl\.lit\(\s*)?["']\s*>""")
    hits = [
        f"{path.relative_to(root)}:{nr}"
        for folder in ("src", "docs", "examples")
        for path in sorted((root / folder).rglob("*"))
        if path.suffix in (".py", ".md") and path.name != "changelog.md"
        for nr, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1)
        if trap.search(line)
    ]
    assert hits == []
