"""Regression tests for the review of the QC fixes (batch B)."""

from __future__ import annotations

import polars as pl
import pytest

import fleet  # noqa: F401
from fleet.core.exceptions import DerivationError


def test_bds_f14_shift_missing_value_none_round_trips_through_the_spec(tmp_path):
    """BDS-F14: shift(missing_value=None) gives the same SHIFT1 inline and from the spec."""
    adlb = pl.from_repr("""\
┌─────────┬────────┬────────┐
│ USUBJID ┆ BNRIND ┆ ANRIND │
│ ---     ┆ ---    ┆ ---    │
│ str     ┆ str    ┆ str    │
╞═════════╪════════╪════════╡
│ 1001    ┆ null   ┆ LOW    │
│ 1002    ┆ HIGH   ┆ null   │
│ 1003    ┆ NORMAL ┆ HIGH   │
└─────────┴────────┴────────┘
""")
    inline = adlb.adam.shift("SHIFT1", baseline_cat="BNRIND", post_cat="ANRIND", missing_value=None)
    assert inline.to_frame()["SHIFT1"].to_list() == [None, None, "NORMAL to HIGH"]

    path = tmp_path / "adlb.yaml"
    text = inline.to_spec_yaml(dataset="ADLB", path=path)
    assert "missing_value: null" in text

    again = adlb.adam.from_spec(str(path), dataset="ADLB")
    assert again.to_frame()["SHIFT1"].to_list() == [None, None, "NORMAL to HIGH"]
    # The block read from the spec is written again with the null.
    assert again.to_spec_yaml(dataset="ADLB") == text

    # The default is not written, and it still gives the admiral text.
    default = adlb.adam.shift("SHIFT1", baseline_cat="BNRIND", post_cat="ANRIND")
    assert "missing_value" not in default.to_spec_yaml(dataset="ADLB")
    assert default.to_frame()["SHIFT1"].to_list()[:2] == ["NULL to LOW", "HIGH to NULL"]


def _adlb_with_nan() -> pl.DataFrame:
    """One subject, AVAL NaN on day 2 and above 100 on day 3."""
    return pl.from_repr("""\
┌─────────┬─────┬───────┐
│ USUBJID ┆ ADY ┆ AVAL  │
│ ---     ┆ --- ┆ ---   │
│ str     ┆ i64 ┆ f64   │
╞═════════╪═════╪═══════╡
│ 1001    ┆ 1   ┆ 50.0  │
│ 1001    ┆ 2   ┆ NaN   │
│ 1001    ┆ 3   ┆ 120.0 │
│ 1001    ┆ 4   ┆ 60.0  │
└─────────┴─────┴───────┘
""")


def test_bds_f07_flag_relative_condition_stops_on_nan():
    """BDS-F07: flag(criteria='after', condition=) stops when a NaN record is the landmark."""
    with pytest.raises(DerivationError, match="NaN"):
        _adlb_with_nan().adam.flag(
            "POSTFL",
            criteria="after",
            by=["USUBJID"],
            order_by=["ADY"],
            condition=pl.col("AVAL") > 100,
        )


def test_bds_f07_a_condition_that_handles_nan_runs():
    """BDS-F07: the NaN guard stops only a condition that is true on a NaN record."""
    adlb = _adlb_with_nan()
    guarded = pl.col("AVAL").is_not_nan() & (pl.col("AVAL") > 100)
    filled = pl.col("AVAL").fill_nan(None) > 100

    last = adlb.adam.flag(
        "LASTFL", criteria="last", by=["USUBJID"], order_by=["ADY"], where=guarded
    ).to_frame()
    assert last["LASTFL"].to_list() == [None, None, "Y", None]

    direct = adlb.adam.flag("HIFL", criteria=filled).to_frame()
    assert direct["HIFL"].to_list() == [None, None, "Y", None]

    after = adlb.adam.flag(
        "POSTFL", criteria="after", by=["USUBJID"], order_by=["ADY"], condition=filled
    ).to_frame()
    assert after["POSTFL"].to_list() == [None, None, "Y", "Y"]

    crit = adlb.adam.criterion(1, condition=filled, description="AVAL > 100").to_frame()
    assert crit["CRIT1FL"].to_list() == ["N", None, "Y", "N"]

    # The condition with no guard still stops: Polars reads NaN > 100 as true.
    with pytest.raises(DerivationError, match=r"is true on records with a NaN value"):
        adlb.adam.flag(
            "LASTFL",
            criteria="last",
            by=["USUBJID"],
            order_by=["ADY"],
            where=pl.col("AVAL") > 100,
        )


def test_bds_f07_criterion_stops_when_a_nan_record_would_get_n():
    """BDS-F07: criterion stops when the condition is false on a NaN record (it would give "N")."""
    with pytest.raises(DerivationError, match=r"gives true or false on records with a NaN"):
        _adlb_with_nan().adam.criterion(1, condition=pl.col("AVAL") < 100, description="AVAL < 100")


def _advs() -> pl.DataFrame:
    """Weight and height of one subject at one visit."""
    return pl.from_repr("""\
┌─────────┬─────────┬────────┬────────┬───────┐
│ USUBJID ┆ PARAMCD ┆ PARAMN ┆ AVISIT ┆ AVAL  │
│ ---     ┆ ---     ┆ ---    ┆ ---    ┆ ---   │
│ str     ┆ str     ┆ i64    ┆ str    ┆ f64   │
╞═════════╪═════════╪════════╪════════╪═══════╡
│ 1001    ┆ WEIGHT  ┆ 1      ┆ WEEK 1 ┆ 70.0  │
│ 1001    ┆ HEIGHT  ┆ 2      ┆ WEEK 1 ┆ 170.0 │
└─────────┴─────────┴────────┴────────┴───────┘
""")


_BMI = {
    "by": ["USUBJID", "AVISIT"],
    "parameter_filter": {"W": "WEIGHT", "H": "HEIGHT"},
    "analysis_value": pl.col("W") / (pl.col("H") / 100) ** 2,
}


def test_bds_f13_set_values_to_fills_a_column_of_dtype_null():
    """BDS-F13: a constant for a column made with pl.lit(None) runs and gives its own type."""
    advs = _advs().with_columns(pl.lit(None).alias("DTYPE"))
    assert advs.schema["DTYPE"] == pl.Null

    summary = advs.adam.derive_summary_records(
        by=["USUBJID", "PARAMCD"], stat="mean", set_values_to={"DTYPE": "AVERAGE"}
    ).to_frame()
    assert summary.schema["DTYPE"] == pl.String
    assert summary["DTYPE"].to_list() == [None, None, "AVERAGE", "AVERAGE"]

    param = advs.adam.derive_param(
        **_BMI, set_values_to={"PARAMCD": "BMI", "DTYPE": "COMPUTED"}
    ).to_frame()
    assert param["DTYPE"].to_list() == [None, None, "COMPUTED"]


def test_bds_f13_set_values_to_names_a_value_the_column_type_cannot_hold():
    """BDS-F13: a code outside an Enum, or 300 for Int8, gives a DerivationError with the names."""
    enum = _advs().with_columns(pl.col("PARAMCD").cast(pl.Enum(["WEIGHT", "HEIGHT"])))
    with pytest.raises(DerivationError, match=r"derive_param\(\).*'BMI' for PARAMCD.*Enum"):
        enum.adam.derive_param(**_BMI, set_values_to={"PARAMCD": "BMI"})

    int8 = _advs().with_columns(pl.col("PARAMN").cast(pl.Int8))
    with pytest.raises(DerivationError, match=r"derive_param\(\).*300 for PARAMN.*Int8"):
        int8.adam.derive_param(**_BMI, set_values_to={"PARAMCD": "BMI", "PARAMN": 300})

    # A value that fits keeps the column type.
    out = int8.adam.derive_param(**_BMI, set_values_to={"PARAMCD": "BMI", "PARAMN": 3})
    assert out.to_frame().schema["PARAMN"] == pl.Int8
