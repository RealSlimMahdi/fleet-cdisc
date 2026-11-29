"""Tests for the defects that a review found in the fixes LIN-F01 to LIN-F08."""

from __future__ import annotations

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
