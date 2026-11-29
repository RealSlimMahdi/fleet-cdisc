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


def _dm_typed() -> pl.DataFrame:
    """DM with an integer AGE, a Date BRTHDT and an all-null column of dtype Null."""
    dm = pl.from_repr("""\
┌─────────┬─────┬────────────┬───────┐
│ USUBJID ┆ AGE ┆ BRTHDT     ┆ ARMCD │
│ ---     ┆ --- ┆ ---        ┆ ---   │
│ str     ┆ i64 ┆ date       ┆ str   │
╞═════════╪═════╪════════════╪═══════╡
│ 1001    ┆ 90  ┆ 1930-01-01 ┆ A     │
│ 1002    ┆ 40  ┆ 1980-01-01 ┆ B     │
└─────────┴─────┴────────────┴───────┘
""")
    return dm.with_columns(pl.lit(None).alias("AGEGR1N"))


@pytest.mark.parametrize(
    ("target", "then_value"),
    [("BRTHDT", "x"), ("AGE", 89.5), ("ARMCD", 1), ("AGE", ">89")],
)
def test_sdtm_f18_condition_add_stops_when_the_target_type_cannot_hold_the_value(
    target, then_value
):
    """SDTM-F18: text for a Date column or 89.5 for an integer column stops; no type changes."""
    with pytest.raises(DerivationError, match=rf"condition_add\('{target}'\).*cannot hold"):
        _dm_typed().sdtm.condition_add(target, condition=pl.col("AGE") > 89, then_value=then_value)


def test_sdtm_f18_condition_add_keeps_the_type_and_fills_a_null_typed_column():
    """SDTM-F18: a value of the target type runs, and a target of dtype Null takes the value."""
    dm = _dm_typed()
    over_89 = pl.col("AGE") > 89

    age = dm.sdtm.condition_add("AGE", condition=over_89, then_value=89).to_frame()
    assert age.schema["AGE"] == pl.Int64
    assert age["AGE"].to_list() == [89, 40]

    grp = dm.sdtm.condition_add("AGEGR1N", condition=over_89, then_value=1).to_frame()
    assert grp["AGEGR1N"].to_list() == [1, None]


def test_sdtm_f18_notsubmitted_gives_text_for_a_column_of_dtype_null():
    """SDTM-F18: notsubmitted leaves no column of dtype Null; a typed column keeps its type."""
    out = _dm_typed().sdtm.notsubmitted("AGEGR1N", "AGE").to_frame()
    assert out.schema["AGEGR1N"] == pl.String
    assert out.schema["AGE"] == pl.Int64


def test_sdtm_f13_baseline_flag_compares_a_date_frame_column_with_a_text_pin():
    """SDTM-F13: a pl.Date RFXSTDTC in the frame and a text RFXSTDTC in the pinned DM run."""
    vs = pl.from_repr("""\
┌─────────┬──────────┬───────┬────────────┬──────────┬────────────┐
│ USUBJID ┆ VSTESTCD ┆ VSSEQ ┆ VSDTC      ┆ VSSTRESC ┆ RFXSTDTC   │
│ ---     ┆ ---      ┆ ---   ┆ ---        ┆ ---      ┆ ---        │
│ str     ┆ str      ┆ i64   ┆ str        ┆ str      ┆ date       │
╞═════════╪══════════╪═══════╪════════════╪══════════╪════════════╡
│ 1001    ┆ SYSBP    ┆ 1     ┆ 2024-01-01 ┆ 120      ┆ 2024-01-03 │
│ 1001    ┆ SYSBP    ┆ 2     ┆ 2024-01-05 ┆ 130      ┆ 2024-01-03 │
│ 1002    ┆ SYSBP    ┆ 1     ┆ 2024-01-01 ┆ 110      ┆ 2024-01-04 │
│ 1002    ┆ SYSBP    ┆ 2     ┆ 2024-01-05 ┆ 115      ┆ 2024-01-04 │
└─────────┴──────────┴───────┴────────────┴──────────┴────────────┘
""")
    dm = pl.from_repr("""\
┌─────────┬──────────────────┐
│ USUBJID ┆ RFXSTDTC         │
│ ---     ┆ ---              │
│ str     ┆ str              │
╞═════════╪══════════════════╡
│ 1001    ┆ 2024-01-03T08:00 │
│ 1002    ┆ 2024-01-06       │
└─────────┴──────────────────┘
""")
    # 1001 has the same day in the frame and in DM; 1002 differs on its 2 rows.
    with pytest.warns(UserWarning, match=r"2 row\(s\) hold a RFXSTDTC in the frame that differs"):
        out = (
            vs.sdtm.pin(DM=dm)
            .baseline_flag("VSBLFL", date_col="VSDTC", testcd_col="VSTESTCD", ref_col="RFXSTDTC")
            .to_frame()
        )
    # The flag uses the pinned DM: 6 January for 1002, so its 5 January record is the baseline.
    assert out["VSBLFL"].to_list() == ["Y", None, None, "Y"]


def _ae_groups() -> pl.DataFrame:
    """Three AE records of one subject; the first two are one AEGRPID group."""
    return pl.from_repr("""\
┌─────────┬────────┬─────────┬───────┬─────────┬─────────┐
│ STUDYID ┆ DOMAIN ┆ USUBJID ┆ AESEQ ┆ AEGRPID ┆ AETRTEM │
│ ---     ┆ ---    ┆ ---     ┆ ---   ┆ ---     ┆ ---     │
│ str     ┆ str    ┆ str     ┆ i64   ┆ str     ┆ str     │
╞═════════╪════════╪═════════╪═══════╪═════════╪═════════╡
│ S1      ┆ AE     ┆ 1001    ┆ 1     ┆ G1      ┆ Y       │
│ S1      ┆ AE     ┆ 1001    ┆ 2     ┆ G1      ┆ Y       │
│ S1      ┆ AE     ┆ 1001    ┆ 3     ┆ G2      ┆ N       │
└─────────┴────────┴─────────┴───────┴─────────┴─────────┘
""")


_AETRTEM = {"AETRTEM": {"label": "Treatment Emergent Flag"}}


def test_sdtm_f10_export_supp_takes_a_group_idvar():
    """SDTM-F10: IDVAR AEGRPID gives one SUPP record for the records of one group."""
    supp = _ae_groups().sdtm.export_supp(qualifiers=_AETRTEM, idvar="AEGRPID")
    assert supp.select("IDVAR", "IDVARVAL", "QNAM", "QVAL").rows() == [
        ("AEGRPID", "G1", "AETRTEM", "Y"),
        ("AEGRPID", "G2", "AETRTEM", "N"),
    ]


def test_sdtm_f10_export_supp_stops_on_two_values_for_one_group():
    """SDTM-F10: one AEGRPID group with two QVAL values still stops, and so does a repeated AESEQ."""
    ae = _ae_groups()
    two_values = ae.with_columns(pl.Series("AETRTEM", ["Y", "N", "N"]))
    with pytest.raises(DerivationError, match="share USUBJID and AEGRPID, with a different value"):
        two_values.sdtm.export_supp(qualifiers=_AETRTEM, idvar="AEGRPID")

    same_seq = ae.with_columns(pl.lit(1).alias("AESEQ"))
    with pytest.raises(DerivationError, match="more than one record"):
        same_seq.sdtm.export_supp(qualifiers=_AETRTEM, idvar="AESEQ")


def test_sdtm_f09_export_supp_on_an_empty_domain_with_no_idvar_gives_an_empty_supp():
    """SDTM-F09: a frame with a DOMAIN column and no row gives the empty SUPP--, with no idvar."""
    empty = _ae_groups().clear()

    supp = empty.sdtm.export_supp(qualifiers=_AETRTEM)
    assert supp.height == 0
    assert supp.columns == [
        "STUDYID",
        "RDOMAIN",
        "USUBJID",
        "IDVAR",
        "IDVARVAL",
        "QNAM",
        "QLABEL",
        "QVAL",
        "QORIG",
        "QEVAL",
    ]

    # The column checks still run on the empty frame.
    with pytest.raises(DerivationError, match="are not columns of the frame"):
        empty.sdtm.export_supp(qualifiers={"AEXYZ": {"label": "Not a column"}})
    # A known domain other than DM still needs idvar=, with or without rows.
    with pytest.raises(DerivationError, match="give idvar="):
        empty.sdtm.export_supp(qualifiers=_AETRTEM, domain="AE")
    with pytest.raises(DerivationError, match="give idvar="):
        _ae_groups().sdtm.export_supp(qualifiers=_AETRTEM)
