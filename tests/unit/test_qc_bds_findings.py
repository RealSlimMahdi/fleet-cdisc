"""QC report of 9 November 2026, part 3: ADaM BDS verbs (BDS-F01 to BDS-F16, SDTM-F05)."""

from __future__ import annotations

import warnings

import polars as pl
import pytest

import fleet  # noqa: F401
from fleet.core.exceptions import DerivationError, VerbUsageError


@pytest.mark.parametrize("n_rows", [0, 2])
def test_atoxgr_with_no_term_to_grade_gives_null(n_rows: int) -> None:
    """BDS-F01: no row has a term with criteria: every row gets a null grade, no error."""
    adlb = pl.from_repr("""\
┌─────────┬─────────┬───────┬───────┬───────┬──────────┐
│ USUBJID ┆ PARAMCD ┆ AVAL  ┆ AVALU ┆ ANRLO ┆ ATOXDSCL │
│ ---     ┆ ---     ┆ ---   ┆ ---   ┆ ---   ┆ ---      │
│ str     ┆ str     ┆ f64   ┆ str   ┆ f64   ┆ str      │
╞═════════╪═════════╪═══════╪═══════╪═══════╪══════════╡
│ 1001    ┆ ALT     ┆ 30.0  ┆ U/L   ┆ 10.0  ┆ null     │
│ 1002    ┆ ALT     ┆ 500.0 ┆ U/L   ┆ 10.0  ┆ null     │
└─────────┴─────────┴───────┴───────┴───────┴──────────┘
""").head(n_rows)

    out = adlb.adam.atoxgr(
        "ATOXGRL", system="ctcae_v5", direction="L", term_var="ATOXDSCL", unit_var="AVALU"
    ).to_frame()

    assert out.height == n_rows
    assert out.schema["ATOXGRL"] == pl.String
    assert out["ATOXGRL"].null_count() == n_rows


ADRS_MISSING_VISIT = """\
┌─────────┬─────────┬───────┐
│ USUBJID ┆ AVISITN ┆ AVALC │
│ ---     ┆ ---     ┆ ---   │
│ str     ┆ i64     ┆ str   │
╞═════════╪═════════╪═══════╡
│ 1001    ┆ 1       ┆ SD    │
│ 1001    ┆ 2       ┆ PD    │
│ 1001    ┆ null    ┆ SD    │
└─────────┴─────────┴───────┘
"""


def test_flag_relative_sorts_a_missing_order_value_last() -> None:
    """BDS-F02: a missing AVISITN sorts after the PD record, as admiral (ADR-0020)."""
    adrs = pl.from_repr(ADRS_MISSING_VISIT)
    is_pd = pl.col("AVALC") == "PD"

    out = (
        adrs.adam.flag_relative(
            "ANL01FL", when="before", condition=is_pd, order_by="AVISITN", by=["USUBJID"]
        )
        .flag_relative("ANL02FL", when="after", condition=is_pd, order_by="AVISITN", by=["USUBJID"])
        .to_frame()
    )

    assert out["ANL01FL"].to_list() == ["Y", "Y", None]
    assert out["ANL02FL"].to_list() == [None, "Y", "Y"]


def test_sdtm_flag_relative_and_flag_last_agree_on_a_missing_date() -> None:
    """SDTM-F05: flag_relative and flag_last put the record with no ADT last."""
    rs = pl.from_repr("""\
┌─────────┬────────────┬───────┐
│ USUBJID ┆ ADT        ┆ AVALC │
│ ---     ┆ ---        ┆ ---   │
│ str     ┆ date       ┆ str   │
╞═════════╪════════════╪═══════╡
│ S1      ┆ 2024-01-01 ┆ SD    │
│ S1      ┆ 2024-02-01 ┆ PD    │
│ S1      ┆ null       ┆ SD    │
└─────────┴────────────┴───────┘
""")

    out = (
        rs.sdtm.flag_relative(
            "ANL02FL", when="before", condition=pl.col("AVALC") == "PD", order_by="ADT"
        )
        .flag_last("LASTFL", order_by="ADT")
        .to_frame()
    )

    assert out["ANL02FL"].to_list() == ["Y", "Y", None]
    assert out["LASTFL"].to_list() == [None, None, "Y"]


ADRS_TIE = """\
┌─────────┬────────────┬───────┐
│ USUBJID ┆ ADT        ┆ AVALC │
│ ---     ┆ ---        ┆ ---   │
│ str     ┆ date       ┆ str   │
╞═════════╪════════════╪═══════╡
│ 1001    ┆ 2020-01-01 ┆ SD    │
│ 1001    ┆ 2020-01-02 ┆ SD    │
│ 1001    ┆ 2020-01-02 ┆ PD    │
└─────────┴────────────┴───────┘
"""


def test_flag_relative_warns_on_a_tie_of_the_order_keys() -> None:
    """BDS-F09: two records of one subject on one ADT: the verb warns with the count."""
    adrs = pl.from_repr(ADRS_TIE)

    with pytest.warns(UserWarning, match=r"1 record\(s\) tie on \['USUBJID', 'ADT'\]"):
        out = adrs.adam.flag_relative(
            "ANL01FL",
            when="before",
            condition=pl.col("AVALC") == "PD",
            order_by="ADT",
            inclusive=False,
        ).to_frame()

    assert out["ANL01FL"].to_list() == ["Y", "Y", None]


def test_flag_relative_with_unique_keys_does_not_warn() -> None:
    """BDS-F09: a second key that removes the tie gives no warning."""
    adrs = pl.from_repr(ADRS_TIE).with_row_index("RSSEQ", offset=1)

    with warnings.catch_warnings():
        warnings.simplefilter("error")
        out = adrs.adam.flag_relative(
            "ANL01FL",
            when="before",
            condition=pl.col("AVALC") == "PD",
            order_by=["ADT", "RSSEQ"],
            inclusive=False,
        ).to_frame()

    assert out["ANL01FL"].to_list() == ["Y", "Y", None]


def test_flag_first_accepts_one_column_name_for_by() -> None:
    """BDS-F15 sub-case A: by="USUBJID" is read as ["USUBJID"], not as its letters."""
    advs = pl.from_repr("""\
┌─────────┬─────────┬─────────┬───────┐
│ USUBJID ┆ PARAMCD ┆ AVISITN ┆ AVAL  │
│ ---     ┆ ---     ┆ ---     ┆ ---   │
│ str     ┆ str     ┆ i64     ┆ f64   │
╞═════════╪═════════╪═════════╪═══════╡
│ 1001    ┆ SBP     ┆ 0       ┆ 120.0 │
│ 1001    ┆ SBP     ┆ 8       ┆ 130.0 │
└─────────┴─────────┴─────────┴───────┘
""")

    out = advs.adam.flag_first("AFIRSTFL", order_by="AVISITN", by="USUBJID").to_frame()

    assert out["AFIRSTFL"].to_list() == ["Y", None]


ADLB_TIED_MAX = """\
┌─────────┬─────────┬─────────┬──────┐
│ USUBJID ┆ PARAMCD ┆ AVISITN ┆ AVAL │
│ ---     ┆ ---     ┆ ---     ┆ ---  │
│ str     ┆ str     ┆ i64     ┆ f64  │
╞═════════╪═════════╪═════════╪══════╡
│ 1001    ┆ ALT     ┆ 2       ┆ 80.0 │
│ 1001    ┆ ALT     ┆ 1       ┆ 80.0 │
│ 1001    ┆ ALT     ┆ 3       ┆ 40.0 │
│ 1002    ┆ ALT     ┆ 1       ┆ 30.0 │
│ 1002    ┆ ALT     ┆ 2       ┆ 20.0 │
└─────────┴─────────┴─────────┴──────┘
"""


def test_flag_extreme_with_order_by_flags_one_record_per_group() -> None:
    """BDS-F05: the tied maximum records compete on order_by; the first one gets the flag."""
    adlb = pl.from_repr(ADLB_TIED_MAX)

    with warnings.catch_warnings():
        warnings.simplefilter("error")
        out = adlb.adam.flag_extreme(
            "ANL01FL", value_col="AVAL", mode="max", by=["USUBJID", "PARAMCD"], order_by="AVISITN"
        ).to_frame()

    assert out["ANL01FL"].to_list() == [None, "Y", None, "Y", None]


def test_flag_extreme_with_a_tie_and_no_order_by_flags_each_and_warns() -> None:
    """BDS-F05 (Q3-a): with no order_by each tied record keeps the flag, with a warning."""
    adlb = pl.from_repr(ADLB_TIED_MAX)

    with pytest.warns(UserWarning, match=r"1 group\(s\) have more than one record"):
        out = adlb.adam.flag_extreme(
            "ANL01FL", value_col="AVAL", mode="max", by=["USUBJID", "PARAMCD"]
        ).to_frame()

    assert out["ANL01FL"].to_list() == ["Y", "Y", None, "Y", None]


def test_flag_min_with_where_and_order_by() -> None:
    """BDS-F05: where= filters first, then the minimum, then order_by on a tie."""
    adlb = pl.from_repr(ADLB_TIED_MAX)

    out = adlb.adam.flag(
        "ANL02FL",
        criteria="min",
        value_col="AVAL",
        by=["USUBJID"],
        order_by="AVISITN",
        where=pl.col("AVISITN") < 3,
    ).to_frame()

    assert out["ANL02FL"].to_list() == [None, "Y", None, None, "Y"]


def test_baseline_default_group_takes_basetype() -> None:
    """BDS-F04: PERIOD 2 has no baseline record, so its BASE and CHG are null."""
    advs = pl.from_repr("""\
┌─────────┬─────────┬──────────┬───────┬───────┐
│ USUBJID ┆ PARAMCD ┆ BASETYPE ┆ AVAL  ┆ ABLFL │
│ ---     ┆ ---     ┆ ---      ┆ ---   ┆ ---   │
│ str     ┆ str     ┆ str      ┆ f64   ┆ str   │
╞═════════╪═════════╪══════════╪═══════╪═══════╡
│ 1001    ┆ SBP     ┆ PERIOD 1 ┆ 120.0 ┆ Y     │
│ 1001    ┆ SBP     ┆ PERIOD 1 ┆ 130.0 ┆ null  │
│ 1001    ┆ SBP     ┆ PERIOD 2 ┆ 150.0 ┆ null  │
│ 1001    ┆ SBP     ┆ PERIOD 2 ┆ 155.0 ┆ null  │
└─────────┴─────────┴──────────┴───────┴───────┘
""")

    out = advs.adam.baseline("BASE").chg("CHG").to_frame()

    assert out["BASE"].to_list() == [120.0, 120.0, None, None]
    assert out["CHG"].to_list() == [0.0, 10.0, None, None]


ADVS_NO_ADT = """\
┌─────────┬────────────┬────────────┬────────────┐
│ USUBJID ┆ ADT        ┆ TRTSDT     ┆ TRTEDT     │
│ ---     ┆ ---        ┆ ---        ┆ ---        │
│ str     ┆ date       ┆ date       ┆ date       │
╞═════════╪════════════╪════════════╪════════════╡
│ 1001    ┆ null       ┆ 2020-01-01 ┆ 2020-01-10 │
│ 1001    ┆ 2020-01-05 ┆ 2020-01-01 ┆ 2020-01-10 │
│ 1002    ┆ null       ┆ null       ┆ null       │
└─────────┴────────────┴────────────┴────────────┘
"""


def test_on_treatment_missing_adt_with_a_start_is_on_treatment() -> None:
    """BDS-F06: a missing ADT and a treatment start give Y, as admiral derive_var_ontrtfl."""
    advs = pl.from_repr(ADVS_NO_ADT)

    out = advs.adam.on_treatment("ONTRTFL", adt="ADT", trtsdt="TRTSDT", trtedt="TRTEDT")

    assert out.to_frame()["ONTRTFL"].to_list() == ["Y", "Y", None]


def test_on_treatment_missing_adt_null_keeps_a_null_flag() -> None:
    """BDS-F06: missing_adt="null" keeps the null flag of a record with no ADT."""
    advs = pl.from_repr(ADVS_NO_ADT)

    out = advs.adam.on_treatment(
        "ONTRTFL", adt="ADT", trtsdt="TRTSDT", trtedt="TRTEDT", missing_adt="null"
    )

    assert out.to_frame()["ONTRTFL"].to_list() == [None, "Y", None]


ADLB_SHIFT = """\
┌─────────┬────────┬────────┐
│ USUBJID ┆ BNRIND ┆ ANRIND │
│ ---     ┆ ---    ┆ ---    │
│ str     ┆ str    ┆ str    │
╞═════════╪════════╪════════╡
│ 1001    ┆ null   ┆ LOW    │
│ 1002    ┆ NORMAL ┆ null   │
│ 1003    ┆ NORMAL ┆ HIGH   │
└─────────┴────────┴────────┘
"""


def test_shift_reads_a_missing_category_as_null_text() -> None:
    """BDS-F14: a missing category reads as "NULL", as admiral derive_var_shift."""
    adlb = pl.from_repr(ADLB_SHIFT)

    out = adlb.adam.shift("SHIFT1", baseline_cat="BNRIND", post_cat="ANRIND").to_frame()

    assert out["SHIFT1"].to_list() == ["NULL to LOW", "NORMAL to NULL", "NORMAL to HIGH"]


def test_shift_missing_value_none_keeps_a_null_shift() -> None:
    """BDS-F14: missing_value=None keeps a null shift."""
    adlb = pl.from_repr(ADLB_SHIFT)

    out = adlb.adam.shift(
        "SHIFT1", baseline_cat="BNRIND", post_cat="ANRIND", missing_value=None
    ).to_frame()

    assert out["SHIFT1"].to_list() == [None, None, "NORMAL to HIGH"]


@pytest.mark.parametrize("verb", ["bmi", "bsa"])
def test_bmi_bsa_refuse_a_height_in_metres(verb: str) -> None:
    """BDS-F16 sub-case A: a height under 3 cannot be in cm, so the verb stops."""
    advs = pl.from_repr("""\
┌─────────┬────────┬────────┐
│ USUBJID ┆ WEIGHT ┆ HEIGHT │
│ ---     ┆ ---    ┆ ---    │
│ str     ┆ f64    ┆ f64    │
╞═════════╪════════╪════════╡
│ 1001    ┆ 70.0   ┆ 1.7    │
│ 1002    ┆ 70.0   ┆ 170.0  │
└─────────┴────────┴────────┘
""")

    with pytest.raises(DerivationError, match=r"1 HEIGHT value\(s\) are under 3"):
        getattr(advs.adam, verb)("X", weight="WEIGHT", height="HEIGHT").to_frame()


def test_bmi_bsa_give_null_for_a_weight_or_height_not_above_zero() -> None:
    """BDS-F16 sub-cases B and C: a negative weight or a height of 0 gives null, not NaN or 0."""
    advs = pl.from_repr("""\
┌─────────┬────────┬────────┐
│ USUBJID ┆ WEIGHT ┆ HEIGHT │
│ ---     ┆ ---    ┆ ---    │
│ str     ┆ f64    ┆ f64    │
╞═════════╪════════╪════════╡
│ 1001    ┆ 70.0   ┆ 170.0  │
│ 1002    ┆ -5.0   ┆ 170.0  │
│ 1003    ┆ 70.0   ┆ 0.0    │
└─────────┴────────┴────────┘
""")

    out = (
        advs.adam.bmi("BMI", weight="WEIGHT", height="HEIGHT", round_digits=6)
        .bsa("BSA", weight="WEIGHT", height="HEIGHT", round_digits=6)
        .to_frame()
    )

    assert out["BMI"].to_list() == [24.221453, None, None]
    assert out["BSA"].to_list() == [1.818119, None, None]


def test_bmi_reads_text_columns_as_bsa_does() -> None:
    """BDS-F16 sub-case D: bmi casts text weight and height to numbers, as bsa."""
    advs = pl.from_repr("""\
┌─────────┬────────┬────────┐
│ USUBJID ┆ WEIGHT ┆ HEIGHT │
│ ---     ┆ ---    ┆ ---    │
│ str     ┆ str    ┆ str    │
╞═════════╪════════╪════════╡
│ 1001    ┆ 70     ┆ 170    │
└─────────┴────────┴────────┘
""")

    out = advs.adam.bmi("BMI", weight="WEIGHT", height="HEIGHT", round_digits=6).to_frame()

    assert out["BMI"].to_list() == [24.221453]


def test_bmi_refuses_round_digits_as_text() -> None:
    """BDS-F15 sub-case E: round_digits="1" gives a VerbUsageError that names the argument."""
    advs = pl.from_repr("""\
┌─────────┬────────┬────────┐
│ USUBJID ┆ WEIGHT ┆ HEIGHT │
│ ---     ┆ ---    ┆ ---    │
│ str     ┆ f64    ┆ f64    │
╞═════════╪════════╪════════╡
│ 1001    ┆ 70.0   ┆ 170.0  │
└─────────┴────────┴────────┘
""")

    with pytest.raises(VerbUsageError, match=r"bmi\('BMI'\): round_digits= is a whole number"):
        advs.adam.bmi("BMI", weight="WEIGHT", height="HEIGHT", round_digits="1")


def test_nan_baseline_gives_missing_base_chg_pchg_and_criterion() -> None:
    """BDS-F07 sub-case A: a NaN baseline AVAL is missing: BASE, CHG, PCHG and CRIT1FL null."""
    nan_base = pl.from_repr("""\
┌─────────┬─────────┬─────────┬───────┬───────┐
│ USUBJID ┆ PARAMCD ┆ AVISITN ┆ AVAL  ┆ ABLFL │
│ ---     ┆ ---     ┆ ---     ┆ ---   ┆ ---   │
│ str     ┆ str     ┆ i64     ┆ f64   ┆ str   │
╞═════════╪═════════╪═════════╪═══════╪═══════╡
│ 1001    ┆ SBP     ┆ 0       ┆ NaN   ┆ Y     │
│ 1001    ┆ SBP     ┆ 8       ┆ 130.0 ┆ null  │
└─────────┴─────────┴─────────┴───────┴───────┘
""")

    out = (
        nan_base.adam.baseline("BASE")
        .chg("CHG")
        .pchg("PCHG")
        .criterion(1, condition=pl.col("CHG") > 0, description="Increase from baseline")
        .to_frame()
    )

    for col in ("BASE", "CHG", "PCHG", "CRIT1FL", "CRIT1FN"):
        assert out[col].to_list() == [None, None], col


def test_pchg_reads_a_nan_aval_as_missing() -> None:
    """BDS-F07: pchg with AVAL NaN and BASE 1 gives null, not NaN."""
    adlb = pl.from_repr("""\
┌─────────┬──────┬──────┐
│ USUBJID ┆ AVAL ┆ BASE │
│ ---     ┆ ---  ┆ ---  │
│ str     ┆ f64  ┆ f64  │
╞═════════╪══════╪══════╡
│ 1001    ┆ NaN  ┆ 1.0  │
└─────────┴──────┴──────┘
""")

    assert adlb.adam.pchg("PCHG").to_frame()["PCHG"].to_list() == [None]


NAN_LAST = """\
┌─────────┬─────────┬─────────┬───────┐
│ USUBJID ┆ PARAMCD ┆ AVISITN ┆ AVAL  │
│ ---     ┆ ---     ┆ ---     ┆ ---   │
│ str     ┆ str     ┆ i64     ┆ f64   │
╞═════════╪═════════╪═════════╪═══════╡
│ 1002    ┆ SBP     ┆ 0       ┆ 150.0 │
│ 1002    ┆ SBP     ┆ 8       ┆ 90.0  │
│ 1002    ┆ SBP     ┆ 16      ┆ NaN   │
└─────────┴─────────┴─────────┴───────┘
"""


@pytest.mark.parametrize(
    "call",
    [
        lambda f: f.adam.flag_last(
            "ANL01FL", order_by="AVISITN", by=["USUBJID"], where=pl.col("AVAL") > 100
        ),
        lambda f: f.adam.flag("X", criteria=pl.col("AVAL") > 2, false_value="N"),
        lambda f: f.adam.criterion(1, condition=pl.col("AVAL") >= 3, description="x"),
    ],
)
def test_a_condition_on_nan_values_stops(call) -> None:
    """BDS-F07 sub-case B: Polars reads NaN > 100 as true, so a condition on NaN stops."""
    with pytest.raises(DerivationError, match=r"NaN value \{'AVAL': 1\}"):
        call(pl.from_repr(NAN_LAST)).to_frame()


def test_derive_locf_records_imputes_a_nan_value() -> None:
    """BDS-F07 sub-case C: a NaN AVAL is missing, so LOCF adds a record for visit 16."""
    visits = pl.from_repr("""\
┌─────────┐
│ AVISITN │
│ ---     │
│ i64     │
╞═════════╡
│ 0       │
│ 8       │
│ 16      │
└─────────┘
""")

    out = (
        pl.from_repr(NAN_LAST)
        .adam.derive_locf_records(dataset_ref=visits, by=["USUBJID", "PARAMCD"], order_by="AVISITN")
        .to_frame()
    )

    assert out["AVISITN"].to_list() == [0, 8, 16, 16]
    assert out["AVAL"].to_list() == [150.0, 90.0, 90.0, None]
    assert out["DTYPE"].to_list() == [None, None, "LOCF", None]


def test_derive_summary_records_mean_skips_a_nan_value() -> None:
    """BDS-F07: the mean of a group that holds a NaN is the mean of the other values."""
    out = (
        pl.from_repr(NAN_LAST)
        .adam.derive_summary_records(by=["USUBJID", "PARAMCD"], set_values_to={"DTYPE": "AVERAGE"})
        .to_frame()
    )

    assert out.filter(pl.col("DTYPE") == "AVERAGE")["AVAL"].to_list() == [120.0]


def test_criterion_refuses_a_condition_that_is_not_true_or_false() -> None:
    """BDS-F15 sub-case B: a number as condition gives a VerbUsageError, not a Polars panic."""
    with pytest.raises(VerbUsageError, match=r"condition= gives Float64, not true or false"):
        pl.from_repr(NAN_LAST).adam.criterion(1, condition=pl.col("AVAL"), description="AVAL")


ADAE_SEV = """\
┌─────────┬──────────────────┐
│ USUBJID ┆ ASEV             │
│ ---     ┆ ---              │
│ str     ┆ str              │
╞═════════╪══════════════════╡
│ 1001    ┆ MILD             │
│ 1002    ┆ Mild             │
│ 1003    ┆ SEVERE           │
│ 1004    ┆ LIFE THREATENING │
│ 1005    ┆ null             │
└─────────┴──────────────────┘
"""


def test_recode_warns_on_values_that_are_not_in_the_map() -> None:
    """BDS-F12: values not in recode_map become null, and the verb names them."""
    adae = pl.from_repr(ADAE_SEV)

    with pytest.warns(UserWarning, match=r"2 value\(s\) of ASEV .*\['LIFE THREATENING', 'Mild'\]"):
        out = adae.adam.recode(
            "ASEVN", source="ASEV", recode_map={"MILD": 1, "MODERATE": 2, "SEVERE": 3}
        ).to_frame()

    assert out["ASEVN"].to_list() == [1, None, 3, None, None]


def test_recode_with_every_value_mapped_does_not_warn() -> None:
    """BDS-F12: a complete map (None on purpose for one value) gives no warning."""
    adae = pl.from_repr(ADAE_SEV)
    severity = {"MILD": 1, "Mild": 1, "SEVERE": 3, "LIFE THREATENING": None}

    with warnings.catch_warnings():
        warnings.simplefilter("error")
        out = adae.adam.recode("ASEVN", source="ASEV", recode_map=severity).to_frame()

    assert out["ASEVN"].to_list() == [1, 1, 3, None, None]


ADVS_WH = """\
┌─────────┬─────────┬────────┬────────┬───────┐
│ USUBJID ┆ PARAMCD ┆ PARAMN ┆ AVISIT ┆ AVAL  │
│ ---     ┆ ---     ┆ ---    ┆ ---    ┆ ---   │
│ str     ┆ str     ┆ i64    ┆ str    ┆ f64   │
╞═════════╪═════════╪════════╪════════╪═══════╡
│ 1001    ┆ WEIGHT  ┆ 1      ┆ WEEK 1 ┆ 70.0  │
│ 1001    ┆ HEIGHT  ┆ 2      ┆ WEEK 1 ┆ 170.0 │
└─────────┴─────────┴────────┴────────┴───────┘
"""
BMI_EXPR = pl.col("W") / (pl.col("H") / 100) ** 2
BMI_SOURCE = {"W": "WEIGHT", "H": "HEIGHT"}


def test_derive_param_refuses_text_for_a_numeric_paramn() -> None:
    """BDS-F13 sub-case A: text "3" for the Int64 PARAMN stops; before, PARAMN became text."""
    advs = pl.from_repr(ADVS_WH)

    with pytest.raises(DerivationError, match=r"gives '3' \(str\) for PARAMN, which is Int64"):
        advs.adam.derive_param(
            by=["USUBJID", "AVISIT"],
            parameter_filter=BMI_SOURCE,
            analysis_value=BMI_EXPR,
            set_values_to={"PARAMCD": "BMI", "PARAMN": "3"},
        )

    out = advs.adam.derive_param(
        by=["USUBJID", "AVISIT"],
        parameter_filter=BMI_SOURCE,
        analysis_value=BMI_EXPR,
        set_values_to={"PARAMCD": "BMI", "PARAMN": 3},
    ).to_frame()
    assert out.schema["PARAMN"] == pl.Int64
    assert out["PARAMN"].to_list() == [1, 2, 3]


def test_derive_param_needs_paramcd() -> None:
    """BDS-F13 sub-case B: set_values_to with no PARAMCD stops, as admiral."""
    with pytest.raises(DerivationError, match="set_values_to needs PARAMCD"):
        pl.from_repr(ADVS_WH).adam.derive_param(
            by=["USUBJID", "AVISIT"],
            parameter_filter=BMI_SOURCE,
            analysis_value=BMI_EXPR,
            set_values_to={"PARAM": "Body Mass Index (kg/m2)"},
        )


def test_derive_summary_records_refuses_a_number_for_a_text_column() -> None:
    """BDS-F13 sub-case C: AVISIT 99 (int) for the text AVISIT stops."""
    with pytest.raises(DerivationError, match=r"gives 99 \(int\) for AVISIT, which is String"):
        pl.from_repr(ADVS_WH).adam.derive_summary_records(
            by=["USUBJID", "PARAMCD"], set_values_to={"DTYPE": "AVERAGE", "AVISIT": 99}
        )


def test_derive_param_keeps_a_categorical_paramcd() -> None:
    """BDS-F13: a Categorical PARAMCD stays Categorical."""
    advs = pl.from_repr(ADVS_WH).with_columns(pl.col("PARAMCD").cast(pl.Categorical))

    out = advs.adam.derive_param(
        by=["USUBJID", "AVISIT"],
        parameter_filter=BMI_SOURCE,
        analysis_value=BMI_EXPR,
        set_values_to={"PARAMCD": "BMI"},
    ).to_frame()

    assert out.schema["PARAMCD"] == pl.Categorical
    assert out["PARAMCD"].cast(pl.String).to_list() == ["WEIGHT", "HEIGHT", "BMI"]


ADVS_SBP = """\
┌─────────┬─────────┬─────────┬───────┐
│ USUBJID ┆ PARAMCD ┆ AVISITN ┆ AVAL  │
│ ---     ┆ ---     ┆ ---     ┆ ---   │
│ str     ┆ str     ┆ i64     ┆ f64   │
╞═════════╪═════════╪═════════╪═══════╡
│ 1001    ┆ SBP     ┆ 0       ┆ 120.0 │
│ 1001    ┆ SBP     ┆ 8       ┆ 130.0 │
└─────────┴─────────┴─────────┴───────┘
"""


@pytest.mark.parametrize(
    ("call", "error", "message"),
    [
        (
            lambda f: f.adam.derive_summary_records(
                by=["USUBJIDX"], set_values_to={"DTYPE": "AVERAGE"}
            ),
            DerivationError,
            r"derive_summary_records\(by=\.\.\.\).*did you mean 'USUBJID'",
        ),
        (
            lambda f: f.adam.derive_param(
                by=["USUBJIDX"],
                parameter_filter={"S": "SBP"},
                analysis_value=pl.col("S"),
                set_values_to={"PARAMCD": "X"},
            ),
            DerivationError,
            r"derive_param\(by=\.\.\.\).*did you mean 'USUBJID'",
        ),
        (
            lambda f: f.adam.derive_param(
                by=["USUBJID", "AVISITN"],
                parameter_filter={"AVISITN": "SBP"},
                analysis_value=pl.col("AVISITN"),
                set_values_to={"PARAMCD": "X"},
            ),
            DerivationError,
            r"alias\(es\) \['AVISITN'\] .* by",
        ),
        (
            lambda f: f.adam.flag_exists("X", from_dataset=f.select("PARAMCD"), on=["USUBJID"]),
            DerivationError,
            r"'USUBJID' not found in from_dataset",
        ),
        (
            lambda f: f.adam.atoxgr("G", direction="L", term_var="TX", unit_var="U"),
            DerivationError,
            r"atoxgr.*'TX'",
        ),
        (
            lambda f: f.adam.nodup(
                subset="USUBJID", order_by=["AVISITN", "AVAL"], keep="first", descending=[True]
            ),
            DerivationError,
            r"descending.*one value for each order_by column",
        ),
        (
            lambda f: f.adam.derive_locf_records(
                dataset_ref={"AVISITN": [0, 1]}, by="USUBJID", order_by="AVISITN"
            ),
            VerbUsageError,
            r"dataset_ref.*DataFrame",
        ),
        (
            lambda f: f.adam.qtc("Q", qt="AVAL", rr="AVAL", method=None),
            DerivationError,
            r"Unknown QTc method 'None'\. Supported: Fridericia, Bazett",
        ),
        (
            lambda f: f.adam.baseline("BASE", by=123),
            VerbUsageError,
            r"baseline\('BASE'\): by= is a column name or a list of names",
        ),
    ],
)
def test_a_wrong_argument_gives_a_fleet_error(call, error, message) -> None:
    """BDS-F15: a wrong argument gives a Fleet error that names the verb, not a raw error."""
    with pytest.raises(error, match=message):
        call(pl.from_repr(ADVS_SBP)).to_frame()


ADLB_LIVER_NO_BASE = """\
┌─────────┬────────────────────────────────────┬───────┬────────┬───────┬──────┬────────┐
│ USUBJID ┆ ATOXDSCH                           ┆ AVAL  ┆ AVALU  ┆ ANRHI ┆ BASE ┆ BNRIND │
│ ---     ┆ ---                                ┆ ---   ┆ ---    ┆ ---   ┆ ---  ┆ ---    │
│ str     ┆ str                                ┆ f64   ┆ str    ┆ f64   ┆ f64  ┆ str    │
╞═════════╪════════════════════════════════════╪═══════╪════════╪═══════╪══════╪════════╡
│ 1001    ┆ Alanine aminotransferase increased ┆ 801.0 ┆ U/L    ┆ 40.0  ┆ null ┆ HIGH   │
│ 1002    ┆ Blood bilirubin increased          ┆ 400.0 ┆ umol/L ┆ 21.0  ┆ null ┆ HIGH   │
│ 1003    ┆ Alanine aminotransferase increased ┆ 801.0 ┆ U/L    ┆ 40.0  ┆ null ┆ NORMAL │
└─────────┴────────────────────────────────────┴───────┴────────┴───────┴──────┴────────┘
"""


@pytest.mark.parametrize("system", ["ctcae_v5", "ctcae_v5_uscv", "ctcae_v6", "ctcae_v6_uscv"])
def test_atoxgr_abnormal_baseline_and_no_base_gives_null_with_a_warning(system: str) -> None:
    """BDS-F03 (Q1): BNRIND HIGH and no BASE: the grade is null, and one warning counts them."""
    adlb = pl.from_repr(ADLB_LIVER_NO_BASE)

    with pytest.warns(UserWarning, match=r"2 record\(s\) have an abnormal BNRIND and no BASE"):
        out = adlb.adam.atoxgr(
            "ATOXGRH", system=system, direction="H", term_var="ATOXDSCH", unit_var="AVALU"
        ).to_frame()

    assert out["ATOXGRH"].to_list() == [None, None, "4"]


@pytest.mark.parametrize("missing_base", ["null", "uln"])
def test_atoxgr_v6_alp_with_no_base_gives_null_with_a_warning(missing_base: str) -> None:
    """BDS-F03 (decision of 29 November 2026): CTCAE v6 ALP reads the baseline only, and warns."""
    adlb = pl.from_repr("""
┌─────────┬────────────────────────────────┬───────┬───────┬───────┬───────┬────────┐
│ USUBJID ┆ ATOXDSCH                       ┆ AVAL  ┆ AVALU ┆ ANRHI ┆ BASE  ┆ BNRIND │
│ ---     ┆ ---                            ┆ ---   ┆ ---   ┆ ---   ┆ ---   ┆ ---    │
│ str     ┆ str                            ┆ f64   ┆ str   ┆ f64   ┆ f64   ┆ str    │
╞═════════╪════════════════════════════════╪═══════╪═══════╪═══════╪═══════╪════════╡
│ 1001    ┆ Alkaline phosphatase increased ┆ 900.0 ┆ U/L   ┆ 120.0 ┆ null  ┆ HIGH   │
│ 1002    ┆ Alkaline phosphatase increased ┆ 900.0 ┆ U/L   ┆ 120.0 ┆ null  ┆ NORMAL │
│ 1003    ┆ Alkaline phosphatase increased ┆ 900.0 ┆ U/L   ┆ 120.0 ┆ 100.0 ┆ NORMAL │
│ 1004    ┆ Alkaline phosphatase increased ┆ 100.0 ┆ U/L   ┆ 120.0 ┆ null  ┆ NORMAL │
└─────────┴────────────────────────────────┴───────┴───────┴───────┴───────┴────────┘
""")

    with pytest.warns(UserWarning, match=r"2 record\(s\) have no BASE, so their grade is null"):
        out = adlb.adam.atoxgr(
            "ATOXGRH",
            system="ctcae_v6",
            direction="H",
            term_var="ATOXDSCH",
            unit_var="AVALU",
            missing_base=missing_base,
        ).to_frame()

    assert out["ATOXGRH"].to_list() == [None, None, "1", "0"]


def test_atoxgr_missing_base_uln_grades_against_uln() -> None:
    """BDS-F03 (Q1-a): missing_base="uln" applies the ULN rule when BASE is missing."""
    adlb = pl.from_repr(ADLB_LIVER_NO_BASE)

    with warnings.catch_warnings():
        warnings.simplefilter("error")
        out = adlb.adam.atoxgr(
            "ATOXGRH",
            system="ctcae_v5",
            direction="H",
            term_var="ATOXDSCH",
            unit_var="AVALU",
            missing_base="uln",
        ).to_frame()

    assert out["ATOXGRH"].to_list() == ["4", "4", "4"]
    assert out["BNRIND"].to_list() == ["HIGH", "HIGH", "NORMAL"]


def test_atoxgr_refuses_an_unknown_missing_base() -> None:
    """BDS-F03: missing_base takes "null" or "uln"."""
    with pytest.raises(VerbUsageError, match="missing_base"):
        pl.from_repr(ADLB_LIVER_NO_BASE).adam.atoxgr(
            "G", direction="H", term_var="ATOXDSCH", unit_var="AVALU", missing_base="0"
        )


@pytest.mark.parametrize(
    ("system", "aval", "unit"),
    [
        ("ctcae_v5_uscv", 150.0, "mg/dL"),
        ("ctcae_v5", 1.71, "mmol/L"),
        ("ctcae_v4_uscv", 150.0, "mg/dL"),
        ("ctcae_v6", 1.71, "mmol/L"),
    ],
)
def test_atoxgr_triglycerides_at_the_lower_limit_are_grade_1(
    system: str, aval: float, unit: str
) -> None:
    """BDS-F08 (Q1): CTCAE "150 mg/dL - 300 mg/dL; 1.71 mmol/L - 3.42 mmol/L": 150 is grade 1."""
    adlb = pl.DataFrame(
        {"ATOXDSCH": ["Hypertriglyceridemia"] * 2, "AVAL": [aval, aval * 0.999], "AVALU": unit}
    )

    out = adlb.adam.atoxgr(
        "ATOXGRH", system=system, direction="H", term_var="ATOXDSCH", unit_var="AVALU"
    ).to_frame()

    assert out["ATOXGRH"].to_list() == ["1", "0"]


@pytest.mark.parametrize("system", ["ctcae_v5", "ctcae_v5_uscv"])
def test_atoxgr_ggt_at_two_times_baseline_is_grade_1(system: str) -> None:
    """BDS-F10 (Q1): GGT at exactly 2.0 x an abnormal baseline is grade 1, as ALP."""
    adlb = pl.from_repr("""\
┌─────────┬────────────────────────────────┬───────┬───────┬───────┬──────┬────────┐
│ USUBJID ┆ ATOXDSCH                       ┆ AVAL  ┆ AVALU ┆ ANRHI ┆ BASE ┆ BNRIND │
│ ---     ┆ ---                            ┆ ---   ┆ ---   ┆ ---   ┆ ---  ┆ ---    │
│ str     ┆ str                            ┆ f64   ┆ str   ┆ f64   ┆ f64  ┆ str    │
╞═════════╪════════════════════════════════╪═══════╪═══════╪═══════╪══════╪════════╡
│ 1001    ┆ GGT increased                  ┆ 120.0 ┆ U/L   ┆ 40.0  ┆ 60.0 ┆ HIGH   │
│ 1001    ┆ Alkaline phosphatase increased ┆ 120.0 ┆ U/L   ┆ 40.0  ┆ 60.0 ┆ HIGH   │
│ 1002    ┆ GGT increased                  ┆ 119.0 ┆ U/L   ┆ 40.0  ┆ 60.0 ┆ HIGH   │
└─────────┴────────────────────────────────┴───────┴───────┴───────┴──────┴────────┘
""")

    out = adlb.adam.atoxgr(
        "ATOXGRH", system=system, direction="H", term_var="ATOXDSCH", unit_var="AVALU"
    ).to_frame()

    assert out["ATOXGRH"].to_list() == ["1", "1", "0"]


def test_atoxgr_matches_the_indicator_without_case() -> None:
    """BDS-F11: BNRIND "High" is abnormal, as "HIGH": both take the baseline rule."""
    adlb = pl.from_repr("""\
┌─────────┬────────────────────────────────────┬───────┬───────┬───────┬───────┬────────┐
│ USUBJID ┆ ATOXDSCH                           ┆ AVAL  ┆ AVALU ┆ ANRHI ┆ BASE  ┆ BNRIND │
│ ---     ┆ ---                                ┆ ---   ┆ ---   ┆ ---   ┆ ---   ┆ ---    │
│ str     ┆ str                                ┆ f64   ┆ str   ┆ f64   ┆ f64   ┆ str    │
╞═════════╪════════════════════════════════════╪═══════╪═══════╪═══════╪═══════╪════════╡
│ 1001    ┆ Alanine aminotransferase increased ┆ 801.0 ┆ U/L   ┆ 40.0  ┆ 100.0 ┆ HIGH   │
│ 1002    ┆ Alanine aminotransferase increased ┆ 801.0 ┆ U/L   ┆ 40.0  ┆ 100.0 ┆ High   │
└─────────┴────────────────────────────────────┴───────┴───────┴───────┴───────┴────────┘
""")

    out = adlb.adam.atoxgr(
        "ATOXGRH", system="ctcae_v5", direction="H", term_var="ATOXDSCH", unit_var="AVALU"
    ).to_frame()

    assert out["ATOXGRH"].to_list() == ["3", "3"]
