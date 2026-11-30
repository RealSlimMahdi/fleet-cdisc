"""The verbs that join keep the row order of the pipeline.

Polars 2 collects a lazy plan on the streaming engine, and a join there
keeps no row order unless ``maintain_order`` asks for one.  A later
``flag(criteria="first")``, ``seq`` or ``baseline_flag`` reads the input
order as its tie-break, as SAS ``FIRST.``/``LAST.`` do, so a join that
moves the rows changes a flag or a sequence number with no error.
"""

from __future__ import annotations

import polars as pl
import pytest

import fleet  # noqa: F401
from tests.helpers import shuffle_rows

N = 200
_IDS = [f"S{i:03d}" for i in range(N)]

# 200 rows, shuffled: enough rows for the streaming engine to move them.
PIPELINE = shuffle_rows(pl.DataFrame({"USUBJID": _IDS, "X": list(range(N))}), seed=1)
# The first 100 subjects, in another order.
DATASET = shuffle_rows(pl.DataFrame({"USUBJID": _IDS[: N // 2], "Y": list(range(N // 2))}), seed=2)

_IN_DATASET = pl.col("USUBJID").is_in(DATASET["USUBJID"].implode())


@pytest.mark.parametrize(
    ("how", "expected"),
    [
        ("left", PIPELINE["USUBJID"]),
        ("full", PIPELINE["USUBJID"]),
        ("inner", PIPELINE.filter(_IN_DATASET)["USUBJID"]),
        ("semi", PIPELINE.filter(_IN_DATASET)["USUBJID"]),
        ("anti", PIPELINE.filter(~_IN_DATASET)["USUBJID"]),
    ],
)
def test_merge_keeps_the_order_of_the_pipeline(how: str, expected: pl.Series) -> None:
    out = PIPELINE.adam.merge(dataset=DATASET, on="USUBJID", how=how).to_frame()

    assert out["USUBJID"].to_list() == expected.to_list()


def test_merge_right_gives_the_order_of_the_dataset() -> None:
    """Polars 1.x gave this order; the streaming engine of Polars 2 does not by itself."""
    out = PIPELINE.adam.merge(dataset=DATASET, on="USUBJID", how="right").to_frame()

    assert out["USUBJID"].to_list() == DATASET["USUBJID"].to_list()


def test_a_flag_after_a_merge_reads_the_order_of_the_pipeline() -> None:
    """Two records tie on the sort key: the first one of the input takes the flag."""
    bds = pl.DataFrame(
        {
            "USUBJID": [i for i in PIPELINE["USUBJID"].to_list() for _ in range(2)],
            "ADY": [1] * (2 * N),
            "REC": list(range(2 * N)),
        }
    )

    out = (
        bds.adam.merge(dataset=DATASET, on="USUBJID", how="left")
        .flag("FIRSTFL", criteria="first", order_by=["ADY"], by=["USUBJID"])
        .to_frame()
    )

    assert out["REC"].to_list() == list(range(2 * N))
    assert out.filter(pl.col("FIRSTFL") == "Y")["REC"].to_list() == list(range(0, 2 * N, 2))


ADSL = pl.from_repr("""\
┌─────────┬─────┬────────────┐
│ USUBJID ┆ AGE ┆ TRTSDT     │
│ ---     ┆ --- ┆ ---        │
│ str     ┆ i64 ┆ date       │
╞═════════╪═════╪════════════╡
│ S1      ┆ 50  ┆ 2024-01-01 │
│ S2      ┆ 60  ┆ 2024-01-02 │
│ S3      ┆ 70  ┆ 2024-01-03 │
│ S4      ┆ 80  ┆ 2024-01-04 │
└─────────┴─────┴────────────┘
""")

AE = pl.from_repr("""\
┌─────────┬───────┬────────────┐
│ USUBJID ┆ AESEQ ┆ AESTDTC    │
│ ---     ┆ ---   ┆ ---        │
│ str     ┆ i64   ┆ str        │
╞═════════╪═══════╪════════════╡
│ S1      ┆ 1     ┆ 2024-01-05 │
│ S1      ┆ 2     ┆ 2024-01-09 │
│ S2      ┆ 1     ┆ 2024-01-07 │
│ S3      ┆ 1     ┆ 2024-01-06 │
│ S3      ┆ 2     ┆ 2024-01-08 │
│ S3      ┆ 3     ┆ 2024-01-11 │
│ S4      ┆ 1     ┆ 2024-01-10 │
└─────────┴───────┴────────────┘
""")

RS = pl.from_repr("""\
┌─────────┬──────────┬────────────┐
│ USUBJID ┆ OVRLRESP ┆ ADT        │
│ ---     ┆ ---      ┆ ---        │
│ str     ┆ str      ┆ date       │
╞═════════╪══════════╪════════════╡
│ S1      ┆ SD       ┆ 2024-02-01 │
│ S1      ┆ PD       ┆ 2024-03-01 │
│ S1      ┆ SD       ┆ 2024-04-01 │
│ S2      ┆ PR       ┆ 2024-02-01 │
│ S2      ┆ CR       ┆ 2024-03-01 │
│ S3      ┆ PD       ┆ 2024-02-01 │
│ S3      ┆ NE       ┆ 2024-03-01 │
└─────────┴──────────┴────────────┘
""")


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_merge_adsl_keeps_the_order_of_the_records(seed: int) -> None:
    ae = shuffle_rows(AE, seed=seed)

    out = ae.adam.merge_adsl(ADSL, by="USUBJID", keep=["AGE"]).to_frame()

    assert out.select("USUBJID", "AESEQ").rows() == ae.select("USUBJID", "AESEQ").rows()


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_the_event_verbs_keep_the_order_of_the_subjects(seed: int) -> None:
    adsl = shuffle_rows(ADSL, seed=seed)

    out = (
        adsl.adam.adsl.first_date("AESTDT", from_dataset=AE, date_col="AESTDTC")
        .last_date("AEENDT", from_dataset=AE, date_col="AESTDTC")
        .count_events("NAE", from_dataset=AE)
        .to_frame()
    )

    assert out["USUBJID"].to_list() == adsl["USUBJID"].to_list()
    assert dict(zip(out["USUBJID"], out["NAE"], strict=True)) == {
        "S1": 2,
        "S2": 1,
        "S3": 3,
        "S4": 1,
    }


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_filter_pd_keeps_the_order_of_the_records(seed: int) -> None:
    rs = shuffle_rows(RS, seed=seed)
    # Records after the first PD of the subject go: S1 on 2024-04-01, S3 on 2024-03-01.
    kept = rs.filter(
        ~(
            ((pl.col("USUBJID") == "S1") & (pl.col("ADT") == pl.date(2024, 4, 1)))
            | ((pl.col("USUBJID") == "S3") & (pl.col("ADT") == pl.date(2024, 3, 1)))
        )
    )

    out = rs.adam.onco.filter_pd(response_col="OVRLRESP", date_col="ADT", by=["USUBJID"]).to_frame()

    assert out.rows() == kept.rows()
