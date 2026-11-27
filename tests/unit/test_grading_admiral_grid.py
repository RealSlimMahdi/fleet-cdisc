"""Fleet grades equal admiral 1.4.1 on a frozen grid (no R needed in CI).

The grid comes from ``scripts/regen_admiral_grading_grid.R``: every entry of
the 8 admiral tables, random rows and rows on each cut-off, every BNRIND,
SEX, age band and unit spelling.  Where admiral drops a row (a population
filter that evaluates to NA), Fleet keeps it with a null grade.  Where Fleet
follows the CTCAE text and admiral does not (ADR-0014), the rows are in
``ACCEPTED``.
"""

from __future__ import annotations

import warnings
from pathlib import Path

import polars as pl
import pytest

import fleet  # noqa: F401
from fleet.adam.grading import GradingSystem

GRID = Path(__file__).parents[1] / "fixtures" / "goldens" / "grading" / "admiral_grid.parquet"

_TERM = pl.col("TERM").str.to_uppercase()
_ABNORMAL = pl.col("BNRIND").is_in(["HIGH", "H"])
_LIVER = [
    "ALANINE AMINOTRANSFERASE INCREASED",
    "ASPARTATE AMINOTRANSFERASE INCREASED",
    "ALKALINE PHOSPHATASE INCREASED",
    "GGT INCREASED",
    "BLOOD BILIRUBIN INCREASED",
]
_CTCAE = [f"ctcae_v{v}{u}" for v in (4, 5, 6) for u in ("", "_uscv")]

#: Accepted differences from admiral (ADR-0014): finding -> (systems, rows).
ACCEPTED: dict[str, tuple[list[str], pl.Expr]] = {
    # Abnormal baseline and no BASE: null grade; admiral gives "0".
    "BDS-F03": (
        _CTCAE[2:],
        _TERM.is_in(_LIVER) & _ABNORMAL & pl.col("BASE").is_null(),
    ),
    # Triglycerides at exactly 150 mg/dL (1.71 mmol/L): grade 1; admiral gives "0".
    "BDS-F08": (_CTCAE, (_TERM == "HYPERTRIGLYCERIDEMIA") & pl.col("AVAL").is_in([150.0, 1.71])),
    # GGT at exactly 2.0 x an abnormal baseline: grade 1; admiral gives "0".
    "BDS-F10": (
        ["ctcae_v5", "ctcae_v5_uscv"],
        (_TERM == "GGT INCREASED") & _ABNORMAL & (pl.col("AVAL") == 2 * pl.col("BASE")),
    ),
}


def _accepted(system: str) -> pl.Expr:
    rules = [rows for systems, rows in ACCEPTED.values() if system in systems]
    return pl.any_horizontal(rules).fill_null(False) if rules else pl.lit(False)


@pytest.fixture(scope="module")
def grid() -> pl.DataFrame:
    return pl.read_parquet(GRID)


@pytest.mark.parametrize("system", [s.value for s in GradingSystem])
@pytest.mark.parametrize(
    ("direction", "target", "kept"), [("L", "ATOXGRL", "KEPT_L"), ("H", "ATOXGRH", "KEPT_H")]
)
def test_fleet_grades_equal_admiral(
    grid: pl.DataFrame, system: str, direction: str, target: str, kept: str
) -> None:
    rows = grid.filter(pl.col("SYSTEM") == system).drop("ATOXGRL", "ATOXGRH")
    expected = grid.filter(pl.col("SYSTEM") == system).select(
        "ROWID", pl.when(pl.col(kept)).then(pl.col(target)).alias("EXPECTED")
    )

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")  # BDS-F03 warns on the rows with no BASE
        out = rows.adam.atoxgr(
            target, system=system, direction=direction, term_var="TERM", unit_var="AVALU"
        ).to_frame()

    assert out["ROWID"].to_list() == rows["ROWID"].to_list()
    diff = out.join(expected, on="ROWID").filter(
        pl.col(target).ne_missing(pl.col("EXPECTED")) & ~_accepted(system)
    )
    assert diff.height == 0, diff.select(
        "ROWID",
        "TERM",
        "AVAL",
        "ANRLO",
        "ANRHI",
        "BASE",
        "BNRIND",
        "SEX",
        "BRTHDT",
        "AVALU",
        target,
        "EXPECTED",
    ).head(10)


@pytest.mark.parametrize("finding", sorted(ACCEPTED))
def test_each_accepted_difference_is_on_the_grid(grid: pl.DataFrame, finding: str) -> None:
    """Each accepted difference changes at least one grid row, so the list is not stale."""
    systems, rows = ACCEPTED[finding]
    n_changed = 0
    for system in systems:
        part = grid.filter((pl.col("SYSTEM") == system) & rows & pl.col("KEPT_H"))
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            out = (
                part.drop("ATOXGRL", "ATOXGRH")
                .adam.atoxgr(
                    "ATOXGRH", system=system, direction="H", term_var="TERM", unit_var="AVALU"
                )
                .to_frame()
            )
        n_changed += out["ATOXGRH"].ne_missing(part["ATOXGRH"]).sum()
    assert n_changed > 0
