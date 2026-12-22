"""
ARD (Analysis Results Dataset) builder and pool-expansion utilities.

ARD is the standardised computation layer — a long-format DataFrame with
columns aligned to CDISC ARS / pharmaverse {cards}.

The canonical column order follows {cards}::tidy_ard_column_order():
  group1, group1_level, group2, group2_level,
  variable, variable_level,
  stat_name, stat_label, stat,
  fmt_fn, warning, error, context

Polars adaptation notes vs. R {cards}:
  - {cards} uses list-columns for stat, fmt_fun, warning, error.
    In Polars there are no list-columns, so:
      stat     → Float64 (numeric) or Utf8 (string stats via stat_fmt)
      fmt_fn   → Utf8 format specifier (e.g. "xx.x", "xx.x%", "xx")
      warning  → Utf8.  Filled in two cases only: a header-row filter
                 column that is null or blank on every record, and the
                 count of a missing level with ``MissingLevel(label=None)``
                 (ADR-0038).  A null does not mean that a check ran.
      error    → Utf8, always null.  It is reserved for the {cards}
                 layout; no Fleet check fills it.
"""

from __future__ import annotations

import logging
import math
import re
import warnings
from collections.abc import Sequence
from decimal import ROUND_HALF_UP, Decimal
from typing import Any

import polars as pl

from ._specs import (
    NO_CODING_LABEL,
    Column,
    Frequency,
    GroupPool,
    MissingLevel,
    OverallStat,
    Row,
    SchemaError,
    Statistic,
    SummarySpecBase,
    TLGSpec,
    as_frequency,
    blank_filter_columns,
    check_filter_columns,
    check_listing_columns,
    resolve_filter,
)

logger = logging.getLogger("fleet")

# ------------------------------------------------------------------ #
# Canonical ARD schema (aligned with {cards})                          #
# ------------------------------------------------------------------ #

#: Required columns — must always be present.
ARD_REQUIRED_COLUMNS = [
    "variable",
    "stat_name",
    "stat_label",
    "stat",
    "fmt_fn",
    "warning",
    "error",
]

#: Optional group columns — present when grouping is used.
ARD_GROUP_COLUMNS = [
    "group1",
    "group1_level",
    "group2",
    "group2_level",
]

#: Full column order matching {cards}::tidy_ard_column_order().
#: ``variable_label`` is a Polars adaptation: R {cards} carries variable
#: display labels as data-frame attributes, which Polars does not have,
#: so the label travels as an ordinary (optional) column instead.
ARD_COLUMN_ORDER = [
    "group1",
    "group1_level",
    "group2",
    "group2_level",
    "variable",
    "variable_level",
    "variable_label",
    "stat_name",
    "stat_label",
    "stat",
    "fmt_fn",
    "stat_fmt",
    "warning",
    "error",
    "context",
]

#: Full schema with data types.
ARD_SCHEMA: dict[str, pl.DataType] = {
    "group1": pl.Utf8,
    "group1_level": pl.Utf8,
    "group2": pl.Utf8,
    "group2_level": pl.Utf8,
    "variable": pl.Utf8,
    "variable_level": pl.Utf8,
    "variable_label": pl.Utf8,
    "stat_name": pl.Utf8,
    "stat_label": pl.Utf8,
    "stat": pl.Float64,
    "fmt_fn": pl.Utf8,
    "stat_fmt": pl.Utf8,
    "warning": pl.Utf8,
    "error": pl.Utf8,
    "context": pl.Utf8,
}

ARD_COLUMNS = list(ARD_SCHEMA.keys())


# ------------------------------------------------------------------ #
# Default format functions (mirroring {cards}::.default_fmt_fun)       #
# ------------------------------------------------------------------ #

#: Default format specifiers per stat_name.
_DEFAULT_FMT: dict[str, str] = {
    "N": "xx",
    "n": "xx",
    "n_events": "xx",
    "pct": "xx.x",
    "mean": "xx.x",
    "sd": "xx.xx",
    "median": "xx.x",
    "min": "xx.x",
    "max": "xx.x",
    "q1": "xx.x",
    "q3": "xx.x",
    "p": "xx.x",
}


def level_text(value: Any) -> str:
    """Print a row level or a listing value as SAS BEST. and R ``as.character`` do.

    A whole float prints as an integer (``2.0`` gives ``2``), another
    float with 12 significant digits (``13.565999999999999`` gives
    ``13.566``).  Other values print with ``str``.

    Args:
        value: The value to print.

    Returns:
        str: The display text.

    Examples:
        ``level_text(701.0) == "701"``
    """
    if isinstance(value, float) and math.isfinite(value):
        return str(int(value)) if value.is_integer() else f"{value:.12g}"
    return str(value)


def default_fmt_fn(stat_name: str) -> str:
    """Return the default format specifier for a given stat_name.

    Mirrors the logic of ``{cards}::.default_fmt_fun()``:
      - ``"pct"`` → ``"xx.x"``
      - Integer stats (N, n, n_events) → ``"xx"``
      - Other numeric → ``"xx.x"``

    Args:
        stat_name: The statistic identifier.

    Returns:
        str: A format specifier string.
    """
    return _DEFAULT_FMT.get(stat_name, "xx.x")


def _round_half_away(value: float, decimals: int) -> str:
    """Print *value* with *decimals* places, a tie rounded away from zero.

    The value is first read at 15 significant digits, so a binary
    artefact (31.249999999999996 for 31.25) does not break the tie.
    A result that rounds to zero prints without a minus sign.
    """
    if not math.isfinite(value) or abs(value) >= 1e15:
        return f"{value:.{decimals}f}"
    rounded = Decimal(f"{value:.15g}").quantize(
        Decimal(1).scaleb(-decimals), rounding=ROUND_HALF_UP
    )
    return format(abs(rounded) if rounded.is_zero() else rounded, "f")


def apply_fmt_fn(value: float | None, fmt: str) -> str:
    """Apply a format specifier to a numeric value.

    A tie rounds half away from zero, as SAS ``ROUND`` and the {cards}
    default: 31.25 at ``"xx.x"`` prints ``31.3``, -2.25 prints ``-2.3``.
    A value that rounds to zero prints ``0.0``, never ``-0.0``.

    Supported format patterns:
      - ``"xx"``       → integer (e.g. ``"86"``)
      - ``"xx.x"``     → 1 decimal (e.g. ``"75.2"``)
      - ``"xx.xx"``    → 2 decimals (e.g. ``"8.59"``)
      - ``"xx.xxx"``   → 3 decimals
      - ``"xx.x%"``    → 1 decimal with % suffix

    Args:
        value: The numeric value to format (None → ``""``).
        fmt: The format specifier string.

    Returns:
        str: The formatted string.

    References:
        SAS ROUND function (half away from zero); {cards}
        ``round_type`` default; ADR-0037.

    Examples:
        ``apply_fmt_fn(31.25, "xx.x") == "31.3"``
    """
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return ""

    # Count decimal places from the "xx.xxx" pattern
    pct_suffix = fmt.endswith("%")
    clean = fmt.rstrip("%")

    if "." in clean:
        decimals = len(clean.split(".")[1])
    else:
        decimals = 0

    formatted = _round_half_away(float(value), decimals)
    if pct_suffix:
        formatted += "%"
    return formatted


def format_ard(ard: pl.DataFrame) -> pl.DataFrame:
    """Apply ``fmt_fn`` to every row and produce a ``stat_fmt`` column.

    This mirrors ``{cards}::apply_fmt_fn()`` — takes the ARD and produces
    human-readable formatted strings from the numeric ``stat`` column.
    A tie rounds half away from zero (SAS ``ROUND``), see
    :func:`apply_fmt_fn`.

    Args:
        ard: An ARD DataFrame with ``stat`` and ``fmt_fn`` columns.

    Returns:
        pl.DataFrame: The ARD with ``stat_fmt`` column populated.
    """
    if "fmt_fn" not in ard.columns or "stat" not in ard.columns:
        return ard

    formatted = []
    stat_vals = ard["stat"].to_list()
    fmt_vals = ard["fmt_fn"].to_list()

    for val, fmt in zip(stat_vals, fmt_vals):
        if fmt is None:
            formatted.append("" if val is None else str(val))
        else:
            formatted.append(apply_fmt_fn(val, fmt))

    return ard.with_columns(pl.Series("stat_fmt", formatted, dtype=pl.Utf8))


# ------------------------------------------------------------------ #
# ARD validation                                                       #
# ------------------------------------------------------------------ #


def validate_ard(df: pl.DataFrame, *, strict: bool = True) -> list[str]:
    """Validate that *df* conforms to the Fleet ARD schema.

    Checks required column presence, data types, and structural integrity.
    Group columns (``group1``, ``group2``, etc.) are optional — matching
    {cards} where not all ARDs have grouping.

    Args:
        df: A DataFrame to validate as ARD.
        strict: When ``True`` (default), columns outside the ARD schema
            are flagged.  Pass ``strict=False`` for post-processing
            workflows (the standard {cards} pattern of annotating an ARD
            with extra columns) — unknown columns are then accepted and
            ignored, while the known columns are still fully checked.

    Returns:
        list[str]: Diagnostic messages (empty if valid).

    Examples:
        Validate an ARD after computation::

            from fleet.tlg._ard import validate_ard

            issues = validate_ard(ard)
            assert issues == [], issues

        Accept a post-processed ARD carrying annotation columns::

            issues = validate_ard(annotated_ard, strict=False)
    """
    issues: list[str] = []

    # Required columns must be present
    missing_required = [c for c in ARD_REQUIRED_COLUMNS if c not in df.columns]
    if missing_required:
        issues.append(f"Missing required ARD columns: {missing_required}")

    # Check for completely unknown columns (strict mode only)
    if strict:
        known = set(ARD_SCHEMA.keys())
        extra = [c for c in df.columns if c not in known]
        if extra:
            issues.append(
                f"Unexpected columns (not in ARD schema): {extra}. "
                "Pass strict=False to accept post-processing columns."
            )

    # Data types (only check columns that exist)
    for col, expected_dtype in ARD_SCHEMA.items():
        if col in df.columns:
            actual = df[col].dtype
            if actual != expected_dtype:
                issues.append(f"Column '{col}': expected {expected_dtype}, got {actual}")

    # Non-empty check
    if len(df) == 0:
        issues.append("ARD is empty (0 rows)")

    return issues


# ------------------------------------------------------------------ #
# ARD row builder                                                      #
# ------------------------------------------------------------------ #


def build_ard_row(
    *,
    group1: str = "",
    group1_level: str = "",
    group2: str = "",
    group2_level: str = "",
    variable: str,
    variable_level: str = "",
    variable_label: str = "",
    stat_name: str,
    stat_label: str,
    stat: float | int | str | None,
    fmt_fn: str | None = None,
    warning: str | None = None,
    error: str | None = None,
    context: str = "",
) -> dict[str, str | float | int | None]:
    """Build a single ARD row as a dict (public API).

    Args:
        group1: Primary grouping variable name (e.g. ``"TRTA"``).
        group1_level: Level within group1 (e.g. ``"Placebo"``).
        group2: Secondary grouping variable name (e.g. ``"SEX"``).
        group2_level: Level within group2 (e.g. ``"F"``).
        variable: Analysis variable name (e.g. ``"AEDECOD"``).
        variable_level: Level of the analysis variable (e.g. ``"HEADACHE"``).
        variable_label: Display label for *variable* (e.g. ``"Preferred
            Term"``); ``""`` when no label applies.
        stat_name: Short stat identifier (e.g. ``"n"``, ``"pct"``).
        stat_label: Human-readable label (e.g. ``"n (%)"``, ``"N"``).
        stat: The computed statistic value.
        fmt_fn: Format specifier (e.g. ``"xx.x"``).  If ``None``,
            ``default_fmt_fn(stat_name)`` is used.
        warning: Warning message from computation (``None`` if clean).
        error: Error message from computation (``None`` if clean).
        context: TLG context identifier (e.g. ``"t_ae_summary"``).

    Returns:
        dict: A single ARD row.
    """
    return {
        "group1": group1,
        "group1_level": group1_level,
        "group2": group2,
        "group2_level": group2_level,
        "variable": variable,
        "variable_level": variable_level,
        "variable_label": variable_label,
        "stat_name": stat_name,
        "stat_label": stat_label,
        "stat": stat,
        "fmt_fn": fmt_fn if fmt_fn is not None else default_fmt_fn(stat_name),
        "stat_fmt": None,
        "warning": warning,
        "error": error,
        "context": context,
    }


# ------------------------------------------------------------------ #
# Pool expansion                                                       #
# ------------------------------------------------------------------ #


def expand_pools(
    df: pl.DataFrame,
    pools: list[GroupPool],
    group_col: str,
    *,
    strict: bool = True,
) -> pl.DataFrame:
    """Expand a DataFrame by stacking pooled treatment groups.

    For each ``GroupPool``, filters *df* to the constituent arms, relabels
    the group column with the pool label, and concatenates onto the
    original DataFrame.

    Args:
        df: The analysis DataFrame.
        pools: Pool definitions to expand.
        group_col: Column containing treatment arm labels.
        strict: When ``True``, a pool referencing arms absent from *df*
            raises.  ``summarize_ard`` passes ``False`` after validating
            pools against the population arm universe, so an arm with
            zero analysis records does not fail the expansion.

    Returns:
        pl.DataFrame: Original rows plus duplicated rows for each pool.

    Raises:
        SchemaError: If *strict* and a pool references arms not present
            in the data.
    """
    if not pools:
        return df

    actual_arms = set(df[group_col].drop_nulls().unique().to_list())
    parts = [df]

    for pool in pools:
        if pool.arms == "*":
            # "*" pools every arm present; a null is not an arm.
            pool_df = df.filter(pl.col(group_col).is_not_null()).with_columns(
                pl.lit(pool.label).alias(group_col)
            )
        else:
            missing = [a for a in pool.arms if a not in actual_arms]
            if missing and strict:
                raise SchemaError(
                    f"Pool '{pool.label}' references arm(s) {missing} but "
                    f"{group_col} contains only {sorted(actual_arms)}"
                )
            pool_df = df.filter(pl.col(group_col).is_in(pool.arms)).with_columns(
                pl.lit(pool.label).alias(group_col)
            )
        parts.append(pool_df)

    return pl.concat(parts, how="vertical_relaxed")


def check_text_arm(frame: pl.DataFrame, group_col: str, source: str) -> None:
    """Raise when the arm column is not text.

    A numeric arm (TRTAN) prints its codes as column headers, and a
    Float64 code from an XPT file gives the level ``1.0``.

    Args:
        frame: The dataset that holds the arm column.
        group_col: The arm column.
        source: The dataset name for the message (``"adsl"``).

    Raises:
        SchemaError: If the column is not String, Categorical or Enum.

    Examples:
        ``check_text_arm(adae, "TRTA", "the analysis dataset")``
    """
    dtype = frame.schema[group_col]
    if dtype.base_type() not in (pl.String, pl.Categorical, pl.Enum, pl.Null):
        raise SchemaError(
            f"The arm column '{group_col}' in {source} is {dtype}; it must be text. "
            "Use the text arm (TRTA, not TRTAN) and set column_order for the "
            "display order."
        )


def enum_arms(frame: pl.DataFrame | None, group_col: str) -> list[str] | None:
    """Return the categories of an Enum arm column, or ``None``.

    The categories give the column order, and an arm with no subject
    keeps its column with N=0, as a SAS format with PRELOADFMT.

    Args:
        frame: The dataset, or ``None``.
        group_col: The arm column.

    Returns:
        list[str] | None: The categories in their order.

    Examples:
        ``enum_arms(adsl, "TRT01A")``
    """
    if frame is None or group_col not in frame.columns:
        return None
    dtype = frame.schema[group_col]
    if isinstance(dtype, pl.Enum):
        return dtype.categories.to_list()
    return None


def order_arms(
    arms: set[str],
    pools: Sequence[GroupPool],
    categories: Sequence[str] | None,
    column_order: Sequence[str] | None,
    known: set[str],
) -> list[str]:
    """Order the columns of a table: arms first, then pools.

    The arms follow the Enum *categories* when given, else text order.
    The pools follow, in their definition order.  *column_order* then
    moves its entries to the front.

    Args:
        arms: Arm and pool labels of the table.
        pools: Pool definitions.
        categories: Enum categories of the arm column, or ``None``.
        column_order: The requested order, or ``None``.
        known: Every arm and pool label that *column_order* may name
            (arms emptied by a filter included).

    Returns:
        list[str]: The column order.

    Raises:
        SchemaError: If *column_order* names a label that is not in
            *known*.

    References:
        SAS PROC REPORT ``ORDER=``; ADR-0049.

    Examples:
        ``order_arms({"A", "B", "Total"}, pools, None, ["B"], {"A", "B", "Total"})``
    """
    pool_labels = [p.label for p in pools]
    plain = arms - set(pool_labels)
    rank = {c: i for i, c in enumerate(categories or [])}
    ordered = sorted(plain, key=lambda a: (rank.get(a, len(rank)), a))
    ordered += [p for p in dict.fromkeys(pool_labels) if p in arms]
    if not column_order:
        return ordered
    unknown = [c for c in column_order if c not in known]
    if unknown:
        real_arms = sorted(known - set(pool_labels))
        raise SchemaError(
            f"column_order {unknown[0]!r} is not an arm or pool. "
            f"Arms: {', '.join(real_arms)}."
            + (f" Pools: {', '.join(pool_labels)}." if pool_labels else "")
        )
    return [a for a in column_order if a in ordered] + [a for a in ordered if a not in column_order]


def nan_to_null(df: pl.DataFrame, value_col: str) -> pl.DataFrame:
    """Count a NaN value as missing, and refuse an infinite value.

    SAS has no NaN: PROC MEANS and R ``mean(na.rm = TRUE)`` leave the
    value out.  A NaN becomes null with one ``UserWarning`` that gives
    the count.  An infinite value has no SAS form and would print
    ``inf``, so it raises.

    Args:
        df: The analysis dataset.
        value_col: The analysis-value column.

    Returns:
        pl.DataFrame: *df* with NaN set to null.

    Raises:
        SchemaError: If *value_col* holds ``inf`` or ``-inf``.

    References:
        SAS PROC MEANS (missing values are left out); ADR-0050.

    Examples:
        ``adlb = nan_to_null(adlb, "AVAL")``
    """
    if value_col not in df.columns or not df.schema[value_col].is_float():
        return df
    col = pl.col(value_col)
    n_inf = df.select(col.is_infinite().sum()).item()
    if n_inf:
        raise SchemaError(
            f"{value_col} has {n_inf} infinite value(s) (inf or -inf). SAS has no "
            "infinite value: correct the derivation, or set the value to null."
        )
    n_nan = df.select(col.is_nan().sum()).item()
    if n_nan:
        warnings.warn(
            f"{value_col} has {n_nan} NaN value(s); they count as missing (null), "
            "as SAS and R mean(na.rm = TRUE) leave them out.",
            UserWarning,
            stacklevel=3,
        )
        df = df.with_columns(col.fill_nan(None))
    return df


def compute_big_n(
    adsl: pl.DataFrame,
    group_col: str,
    pools: list[GroupPool],
    filter_expr: pl.Expr | None = None,
) -> dict[str, int]:
    """Compute big-N denominators per treatment arm (including pools).

    A subject in the population with a null arm is in no column, as
    PROC FREQ leaves out a missing class level.  The subjects are left
    out of every N, a ``"*"`` pool included, with one ``UserWarning``
    that names the column and the count (ADR-0038).

    ADSL has one record per subject: a duplicate USUBJID + arm record
    raises.  A subject in two arms (a crossover ADSL read by period)
    counts in each arm, with one ``UserWarning``.  An Enum arm column
    gives every category a count, 0 for a category with no subject.

    Args:
        adsl: The ADSL DataFrame.
        group_col: Treatment arm column.
        pools: Pool definitions to expand.
        filter_expr: Optional filter (e.g. ``SAFFL == "Y"``).

    Returns:
        dict[str, int]: Mapping from arm label to subject count.

    Raises:
        SchemaError: If ADSL has a duplicate USUBJID + arm record.

    References:
        SAS PROC FREQ, missing class levels; ADR-0038.  ADaMIG v1.3,
        section 3.1: ADSL has one record per subject; ADR-0050.

    Examples:
        ``compute_big_n(adsl, "TRT01A", [], filter_expr=pl.col("SAFFL") == "Y")``
    """
    categories = enum_arms(adsl, group_col)
    df = adsl.with_columns(pl.col(group_col).cast(pl.Utf8))
    check_filter_columns(filter_expr, df.columns, field="adsl_filter", frame="ADSL")
    if filter_expr is not None:
        df = df.filter(filter_expr)
    dup = df.group_by(["USUBJID", group_col]).len().filter(pl.col("len") > 1)
    if dup.height:
        ids = dup.sort("USUBJID")["USUBJID"].head(5).to_list()
        raise SchemaError(
            f"ADSL has {dup.height} duplicate USUBJID + {group_col} ({', '.join(map(str, ids))}). "
            "ADSL has one record per subject: remove the duplicate records."
        )
    two_arms = (
        df.filter(pl.col(group_col).is_not_null())
        .group_by("USUBJID")
        .agg(pl.col(group_col).n_unique().alias("__k"))
        .filter(pl.col("__k") > 1)
    )
    if two_arms.height:
        ids = two_arms.sort("USUBJID")["USUBJID"].head(5).to_list()
        warnings.warn(
            f"{two_arms.height} subject(s) are in more than one {group_col} arm and "
            f"count in each arm: {ids}. Check ADSL, or use the arm of one period.",
            UserWarning,
            stacklevel=3,
        )
    no_arm = df.filter(pl.col(group_col).is_null())
    if no_arm.height:
        ids = no_arm["USUBJID"].unique(maintain_order=True)
        warnings.warn(
            f"{group_col} is null for {ids.len()} subject(s) in the population; "
            f"they are in no column: {ids.head(5).to_list()}. Set a population "
            "filter (adsl_filter) or correct the arm.",
            UserWarning,
            stacklevel=3,
        )
        df = df.filter(pl.col(group_col).is_not_null())
    # Non-strict: pool membership is validated by callers against the
    # unfiltered arm universe; a filter may legitimately empty an arm.
    df = expand_pools(df, pools, group_col, strict=False)
    counts = df.group_by(group_col).agg(pl.col("USUBJID").n_unique().alias("N")).sort(group_col)
    big_n = dict.fromkeys(categories or [], 0)
    big_n.update(zip(counts[group_col].to_list(), counts["N"].to_list()))
    return big_n


def warn_null_arm(
    df: pl.DataFrame, group_col: str, adsl: pl.DataFrame | None = None, adsl_col: str | None = None
) -> None:
    """Warn when analysis records have a null arm.

    A record with a null arm is in no column, a ``"*"`` pool included,
    as PROC FREQ leaves out a missing class level.  It must not be left
    out without a sign: one ``UserWarning`` names the column, the count
    of records and subjects, and the first subjects (ADR-0038).  A
    subject whose ADSL arm is null also is not named again: the
    population warning of :func:`compute_big_n` names it.

    Args:
        df: The analysis records that count, after every filter.
        group_col: Treatment-arm column of *df*.
        adsl: The population source, or ``None``.
        adsl_col: Arm column of *adsl*.

    References:
        SAS PROC FREQ, "Frequency Missing"; ADR-0038.

    Examples:
        ``warn_null_arm(adae, "TRTA", adsl, "TRT01A")``
    """
    no_arm = df.filter(pl.col(group_col).is_null())
    if no_arm.height and adsl is not None and adsl_col in adsl.columns:
        adsl_null = adsl.filter(pl.col(adsl_col).is_null())["USUBJID"].drop_nulls()
        no_arm = no_arm.filter(~pl.col("USUBJID").is_in(adsl_null.implode()).fill_null(False))
    if no_arm.height:
        ids = no_arm["USUBJID"].unique(maintain_order=True)
        warnings.warn(
            f"{group_col} is null for {no_arm.height} record(s) of {ids.len()} subject(s) "
            f"in the analysis dataset; they are in no column: {ids.head(5).to_list()}. "
            "Set a dataset filter or correct the arm.",
            UserWarning,
            stacklevel=3,
        )


def warn_arm_mismatch(
    df: pl.DataFrame,
    group_col: str,
    adsl: pl.DataFrame,
    adsl_col: str,
    adsl_filter: Any | None = None,
) -> None:
    """Warn when a subject counts in an arm that is not its ADSL arm.

    The numerator of a cell comes from the arm of the analysis record
    (``TRTA``) and the big N from the arm of ADSL (``TRT01A``).  A
    subject with ``TRTA = A`` and ``TRT01A = B`` counts in n of arm A
    and in N of arm B, so n can be larger than N.  In a parallel study
    this is a data error; in a crossover the SAP must support the
    period 1 N (ADR-0046).  The table does not stop: one
    ``UserWarning`` gives the count of subjects and the first subjects.

    Args:
        df: The analysis records that count, after every filter.
        group_col: Arm column of *df*.
        adsl: The population source.
        adsl_col: Arm column of *adsl*.
        adsl_filter: The population filter.

    References:
        ADaMIG v1.3, TRTxxA on ADSL and TRTA on OCCDS/BDS; ADR-0046.

    Examples:
        ``warn_arm_mismatch(adae, "TRTA", adsl, "TRT01A")``
    """
    filter_expr = resolve_filter(adsl_filter)
    population = adsl.filter(filter_expr) if filter_expr is not None else adsl
    adsl_arms = population.select(
        pl.col("USUBJID"), pl.col(adsl_col).cast(pl.Utf8).alias(group_col)
    ).unique()
    moved = (
        df.select(pl.col("USUBJID"), pl.col(group_col).cast(pl.Utf8))
        .drop_nulls()
        .unique(maintain_order=True)
        .join(adsl_arms, on=["USUBJID", group_col], how="anti", maintain_order="left")
    )
    if moved.height:
        ids = moved["USUBJID"].unique(maintain_order=True)
        warnings.warn(
            f"{ids.len()} subject(s) count in a {group_col} arm that is not their ADSL "
            f"arm ({adsl_col}): {ids.head(5).to_list()}. n can be larger than N in that arm, so "
            "the counts and the percentages of these arms are probably wrong. Correct the "
            "data, or check that the SAP supports this N (a crossover study).",
            UserWarning,
            stacklevel=3,
        )


def restrict_to_population(
    df: pl.DataFrame,
    adsl: pl.DataFrame,
    adsl_filter: Any | None = None,
) -> pl.DataFrame:
    """Keep only the analysis records of subjects in the filtered ADSL.

    The population filter defines the denominator, so it must define the
    numerator too: a record of a subject outside the population would
    count in n but not in N (a percentage above 100 at worst).  The ADaM
    IG population flags (SAFFL, ITTFL) select subjects, and the SAS idiom
    is ``where saffl = 'Y'`` on both ADSL and the analysis dataset
    (ADR-0016).

    Records of subjects in ADSL but outside the filter are dropped with
    an INFO note on the ``fleet`` logger.  Records whose subject is not
    in ADSL at all (or whose ``USUBJID`` is null) are dropped with a
    ``UserWarning``: that is a data issue, not a population choice.

    Args:
        df: The analysis dataset.
        adsl: The population source.
        adsl_filter: The population filter (``pl.Expr`` or string);
            ``None`` keeps every ADSL subject.

    Returns:
        pl.DataFrame: *df* without the records outside the population.

    References:
        ADaM IG v1.3, ADSL subject-level population flags; ADR-0016.

    Examples:
        ``restrict_to_population(adae, adsl, 'pl.col("SAFFL") == "Y"')``
    """
    all_ids = adsl["USUBJID"].drop_nulls().unique()
    filter_expr = resolve_filter(adsl_filter)
    check_filter_columns(filter_expr, adsl.columns, field="adsl_filter", frame="ADSL")
    pop_ids = adsl.filter(filter_expr)["USUBJID"] if filter_expr is not None else all_ids
    in_adsl = pl.col("USUBJID").is_in(all_ids.implode())
    in_pop = pl.col("USUBJID").is_in(pop_ids.drop_nulls().unique().implode())

    absent = df.filter(~in_adsl.fill_null(False))
    if absent.height:
        ids = absent["USUBJID"].unique(maintain_order=True)
        warnings.warn(
            f"{ids.len()} subject(s) ({absent.height} record(s)) in the analysis "
            f"dataset are not in ADSL and are left out: {ids.head(5).to_list()}. "
            "Check USUBJID between the datasets.",
            UserWarning,
            stacklevel=3,
        )
    outside = df.filter(in_adsl.fill_null(False) & ~in_pop)
    if outside.height:
        logger.info(
            "NOTE: %d subject(s) (%d record(s)) outside the population "
            "(adsl_filter) are left out of the counts.",
            outside["USUBJID"].n_unique(),
            outside.height,
        )
    return df.filter(in_pop.fill_null(False))


def _quantile_qntldef5(col: pl.Expr, p: float) -> pl.Expr:
    """Quantile by SAS QNTLDEF=5 (PROC UNIVARIATE / PROC MEANS default).

    Sort the non-missing values x(1) <= ... <= x(n).  With n*p = j + g
    (j the integer part): when g > 0 the quantile is x(j+1); when g = 0
    it is the mean of x(j) and x(j+1).  This equals R ``quantile(type =
    2)``.  Polars' own ``quantile`` uses another definition.

    References:
        SAS PROC UNIVARIATE, "Calculating Percentiles", PCTLDEF=5.
    """
    x = col.drop_nulls().sort()
    n = x.len()
    np_ = n.cast(pl.Float64) * p
    j = np_.floor().cast(pl.Int64)
    upper = x.get(j.clip(upper_bound=(n - 1).clip(lower_bound=0)), null_on_oob=True)
    lower = x.get((j - 1).clip(lower_bound=0), null_on_oob=True)
    return (
        pl.when(n == 0)
        .then(None)
        .when(np_ > j)
        .then(upper)
        .otherwise((lower + upper) / 2)
        .cast(pl.Float64)
    )


# ------------------------------------------------------------------ #
# Shared TLG computation helpers                                       #
# ------------------------------------------------------------------ #


def fill_uncoded(
    df: pl.DataFrame,
    columns: Sequence[str],
    label: str = NO_CODING_LABEL,
) -> pl.DataFrame:
    """Fill null or blank coding columns with an explicit level.

    GDSR templates recode missing MedDRA/ATC terms to a visible
    ``"No Coding Available"`` row instead of dropping the records — a
    subject whose only events are uncoded must still be counted.

    A blank string (the SAS missing character value) counts as null, so
    a CSV file and an XPT file give the same table (ADR-0038).  An Enum
    column keeps its category order and gets *label* as its last
    category.

    Args:
        df: The analysis DataFrame.
        columns: Coding columns to fill; names absent from *df* are skipped.
        label: Replacement level for nulls and blanks.

    Returns:
        pl.DataFrame: *df* with nulls and blanks in the given columns filled.
    """
    present = [c for c in columns if c in df.columns]
    if not present:
        return df

    def _fill(c: str) -> pl.Expr:
        text = pl.col(c).cast(pl.Utf8)
        blank = text.is_null() | (text.str.strip_chars() == "")
        filled = pl.when(blank).then(pl.lit(label)).otherwise(text)
        dtype = df.schema[c]
        if isinstance(dtype, pl.Enum):
            dtype = pl.Enum(list(dict.fromkeys([*dtype.categories.to_list(), label])))
        return filled.cast(dtype).alias(c)

    return df.with_columns(_fill(c) for c in present)


def check_rank_values(
    df: pl.DataFrame,
    order_col: str,
    order: Sequence[str],
    order_field: str,
    unranked: Sequence[str] = (),
) -> None:
    """Raise when a non-blank *order_col* value is not in *order*.

    Ranking an unknown value below every listed value would let a
    sponsor term ("POSSIBLY RELATED") lose against "N" without a sign.

    Args:
        df: The analysis DataFrame.
        order_col: Column holding the ranked value.
        order: Values from least to most severe.
        order_field: Spec field name shown in the message.
        unranked: Values that are allowed and rank as a null does.

    Raises:
        SchemaError: If a non-blank value is not in *order* or *unranked*.

    Examples:
        ``check_rank_values(adae, "AESEV", ["MILD", "MODERATE", "SEVERE"], "severity_order")``
    """
    unknown = (
        df.select(pl.col(order_col).cast(pl.Utf8).alias("__v"))
        .filter(pl.col("__v").str.strip_chars() != "")
        .filter(~pl.col("__v").is_in([*order, *unranked]))
        .unique()
        .sort("__v")["__v"]
        .to_list()
    )
    if unknown:
        raise SchemaError(
            f"{order_col} has values {unknown} that are not in {order_field} "
            f"{list(order)}. Set {order_field} in the spec to the study's "
            "terms, from least to most severe."
        )


def worst_case(
    df: pl.DataFrame,
    *,
    by: Sequence[str],
    order_col: str,
    order: Sequence[str],
    order_field: str = "order",
    unranked: Sequence[str] = (),
) -> pl.DataFrame:
    """Reduce to one record per *by* group, keeping the worst *order_col*.

    Implements the GDSR "counted once at greatest intensity / highest
    grade" rule: within each group the record whose *order_col* value
    ranks highest in *order* survives.  A null or blank value ranks
    below everything (it survives only when the group has no ranked
    value); ties keep the original record order.

    Args:
        df: The analysis DataFrame.
        by: Grouping columns (e.g. ``["USUBJID", "AEBODSYS"]``).
        order_col: Column holding the severity/grade value.
        order: Values from least to most severe (explicit clinical rank —
            never alphabetical).
        order_field: Name of the spec field that holds *order*, shown in
            the error message (e.g. ``"relationship_order"``).
        unranked: Values that rank as a null does (the missing-level
            label, e.g. ``"Missing"``).

    Returns:
        pl.DataFrame: One row per group at the worst level.

    Raises:
        SchemaError: If a non-blank *order_col* value is not in *order*.
            Ranking it below every listed value would let a sponsor term
            ("POSSIBLY RELATED") lose against "N" without a sign.
    """
    rank_map = {value: idx for idx, value in enumerate(order)}
    as_text = pl.col(order_col).cast(pl.Utf8)
    check_rank_values(df, order_col, order, order_field, unranked)
    ranked = df.with_columns(
        as_text.replace_strict(rank_map, default=-1, return_dtype=pl.Int32).alias("__worst_rank")
    )
    return (
        ranked.sort("__worst_rank", descending=True, nulls_last=True, maintain_order=True)
        .unique(subset=list(by), keep="first", maintain_order=True)
        .drop("__worst_rank")
    )


def compute_stat(
    stat_type: Statistic,
    level_df: pl.DataFrame,
    arm_n: int,
    *,
    value_col: str = "AVAL",
    count_values: bool = False,
) -> tuple[str, str, float | int | str | None]:
    """Compute a single statistic for a subset of data.

    Percentages are stored unrounded — display precision belongs
    exclusively to ``fmt_fn`` / ``format_ard`` ({cards} stat/format
    separation), so QC against SAS full-precision values stays possible.

    Args:
        stat_type: The statistic to compute.
        level_df: Filtered DataFrame for this analysis level.
        arm_n: Big-N denominator for the arm.
        value_col: Analysis-value column for continuous statistics.
        count_values: When ``True`` (a continuous summary), ``n`` is the
            count of non-missing *value_col* values, as PROC MEANS N.

    Returns:
        Tuple of (stat_name, stat_label, stat_value).
    """
    if stat_type == Statistic.N_SUBJECTS:
        if count_values and value_col in level_df.columns:
            return ("n", "n", level_df[value_col].count())
        n = level_df["USUBJID"].n_unique() if len(level_df) > 0 else 0
        return ("n", "n", n)
    if stat_type == Statistic.N_EVENTS:
        return ("n_events", "Events", len(level_df))
    if stat_type == Statistic.N_PCT:
        n = level_df["USUBJID"].n_unique() if len(level_df) > 0 else 0
        # No denominator → no percentage; never fabricate 0.0.
        pct = n / arm_n * 100 if arm_n > 0 else None
        return ("pct", "n (%)", pct)
    meta = _CONT_STAT_META.get(stat_type)
    if meta is None:
        return (stat_type.value, stat_type.value, None)
    if value_col not in level_df.columns or len(level_df) == 0:
        return (*meta, None)
    values = level_df[value_col]
    if stat_type == Statistic.MEAN:
        return (*meta, values.mean())
    if stat_type == Statistic.SD:
        return (*meta, values.std())
    if stat_type == Statistic.MEDIAN:
        return (*meta, values.median())
    if stat_type == Statistic.MIN:
        return (*meta, values.min())
    if stat_type == Statistic.MAX:
        return (*meta, values.max())
    p = 0.25 if stat_type == Statistic.Q1 else 0.75
    return (*meta, level_df.select(_quantile_qntldef5(pl.col(value_col), p)).item())


def ard_row(
    group1: str,
    group1_level: str,
    variable: str,
    variable_level: str,
    stat_name: str,
    stat_label: str,
    stat: float | int | str | None,
    context: str,
    *,
    group2: str = "",
    group2_level: str = "",
    variable_label: str = "",
    fmt_fn: str | None = None,
    warning: str | None = None,
    error: str | None = None,
) -> dict[str, Any]:
    """Build a single ARD row dict (the {cards} long layout).

    Args:
        group1: Primary grouping variable name.
        group1_level: Level within group1.
        variable: Analysis variable name.
        variable_level: Level of the analysis variable.
        stat_name: Short stat identifier.
        stat_label: Human-readable label.
        stat: The computed statistic value.
        context: TLG context identifier.
        group2: Secondary grouping variable name.
        group2_level: Level within group2.
        variable_label: Display label for *variable* (``""`` when none).
        fmt_fn: Format specifier; uses default if None.
        warning: Warning message from computation.
        error: Error message from computation.

    Returns:
        dict: A single ARD row.
    """
    return {
        "group1": group1,
        "group1_level": group1_level,
        "group2": group2,
        "group2_level": group2_level,
        "variable": variable,
        "variable_level": variable_level,
        "variable_label": variable_label,
        "stat_name": stat_name,
        "stat_label": stat_label,
        "stat": stat,
        "fmt_fn": fmt_fn if fmt_fn is not None else default_fmt_fn(stat_name),
        "stat_fmt": None,
        "warning": warning,
        "error": error,
        "context": context,
    }


def rows_to_ard(rows: list[dict[str, Any]]) -> pl.DataFrame:
    """Convert a list of ARD row dicts to a Polars DataFrame in the {cards} long layout.

    The ARD ``stat`` column is Float64.  A value that cannot be coerced
    to a float raises instead of being silently nulled — a nulled
    statistic would render as an innocent blank cell.

    Args:
        rows: List of dicts (from ``ard_row()``).

    Returns:
        pl.DataFrame: Formatted ARD DataFrame.

    Raises:
        SchemaError: If any row carries a non-numeric ``stat`` value.
    """
    if not rows:
        return pl.DataFrame(schema=ARD_SCHEMA)

    for row in rows:
        v = row["stat"]
        if v is None:
            row["stat"] = None
        elif isinstance(v, (int, float)):
            row["stat"] = float(v)
        else:
            try:
                row["stat"] = float(v)
            except (TypeError, ValueError):
                raise SchemaError(
                    f"Non-numeric stat value {v!r} for stat "
                    f"{row.get('stat_name')!r} (variable "
                    f"{row.get('variable')!r}, level "
                    f"{row.get('variable_level')!r}): the ARD stat column "
                    "is Float64. Convert the value or carry string "
                    "statistics through stat_fmt instead."
                ) from None

    df = pl.DataFrame(rows).cast({"stat": pl.Float64}, strict=False)

    for col in ("warning", "error", "stat_fmt"):
        if col in df.columns and df[col].dtype == pl.Null:
            df = df.with_columns(pl.lit(None, dtype=pl.Utf8).alias(col))

    df = format_ard(df)

    return df


#: Count-type statistics — meaningful at every hierarchy depth.
COUNT_STATS = frozenset({Statistic.N_SUBJECTS, Statistic.N_EVENTS, Statistic.N_PCT})

#: Continuous statistics: (stat_name, stat_label) per Statistic.
_CONT_STAT_META: dict[Statistic, tuple[str, str]] = {
    Statistic.MEAN: ("mean", "Mean"),
    Statistic.SD: ("sd", "SD"),
    Statistic.MEDIAN: ("median", "Median"),
    Statistic.MIN: ("min", "Min"),
    Statistic.MAX: ("max", "Max"),
    Statistic.Q1: ("q1", "Q1"),
    Statistic.Q3: ("q3", "Q3"),
}


def _cont_stat_exprs(value_col: str) -> dict[Statistic, pl.Expr]:
    """Aggregation expressions for continuous statistics on *value_col*."""
    col = pl.col(value_col)
    return {
        Statistic.MEAN: col.mean(),
        Statistic.SD: col.std(),
        Statistic.MEDIAN: col.median(),
        Statistic.MIN: col.min(),
        Statistic.MAX: col.max(),
        Statistic.Q1: _quantile_qntldef5(col, 0.25),
        Statistic.Q3: _quantile_qntldef5(col, 0.75),
    }


def _validate_pool_arms(
    pools: list[GroupPool],
    valid_arms: set[str],
    group_col: str,
    source: str,
) -> None:
    """Raise if a pool names an unknown arm or has a label that is in use.

    A pool is a new column.  A label equal to an arm of *valid_arms*
    would replace the column of that arm, and a label used by two pools
    would merge them, so the two cases raise.
    """
    for pool in pools:
        if pool.arms == "*":
            continue
        missing = [a for a in pool.arms if a not in valid_arms]
        if missing:
            raise SchemaError(
                f"Pool '{pool.label}' references arm(s) {missing} not present "
                f"in {source} ({group_col} values: {sorted(valid_arms)})"
            )
    labels = [p.label for p in pools]
    clash = sorted(set(labels) & valid_arms)
    if clash:
        raise SchemaError(
            f"Pool label {clash[0]!r} is also an arm of {group_col} in {source}. "
            "Give the pool its own label, for example 'Total'."
        )
    twice = sorted({label for label in labels if labels.count(label) > 1})
    if twice:
        raise SchemaError(
            f"Pool label {twice[0]!r} is used by two pools. Give each pool its own label."
        )


def _cell_stat(
    stat_type: Statistic,
    cell: dict[str, Any] | None,
    arm_n: int,
    has_value_col: bool,
) -> tuple[str, str, float | int | None]:
    """Extract one statistic from an aggregated cell (``None`` = zero cell).

    Percentages are stored unrounded — display precision belongs
    exclusively to ``fmt_fn`` / ``format_ard``.
    """
    if stat_type == Statistic.N_SUBJECTS:
        return ("n", "n", cell["__n"] if cell else 0)
    if stat_type == Statistic.N_EVENTS:
        return ("n_events", "Events", cell["__n_events"] if cell else 0)
    if stat_type == Statistic.N_PCT:
        n = cell["__n"] if cell else 0
        # No denominator → no percentage; never fabricate 0.0.
        return ("pct", "n (%)", n / arm_n * 100 if arm_n > 0 else None)
    meta = _CONT_STAT_META.get(stat_type)
    if meta is None:
        return (stat_type.value, stat_type.value, None)
    value = cell.get(f"__{stat_type.value}") if (cell is not None and has_value_col) else None
    return (*meta, value)


def _level_rows(
    frame: pl.DataFrame,
    fields: list[str],
    stats: list[Statistic],
    arms: list[str],
    big_n: dict[str, int],
    group_col: str,
    context: str,
    *,
    value_col: str = "AVAL",
    field_labels: dict[str, str] | None = None,
    fmt_overrides: dict[str, str] | None = None,
    count_values: bool = False,
    missing_label: str | None = None,
    order_cols: dict[str, str | Frequency] | None = None,
) -> list[dict[str, Any]]:
    """Stats per arm × level combination of *fields*, with explicit zero cells.

    Levels are enumerated globally (across all arms) from *frame*, so an
    arm without records at a level gets n=0 / pct=0 / null continuous
    rows instead of silently missing.  For two or more fields the last
    field is the ``variable`` and its immediate parent goes to
    ``group2`` / ``group2_level``.

    With *count_values* (a continuous summary) ``n`` follows PROC MEANS:
    at a level with continuous statistics it is the count of non-missing
    *value_col* values; at a parent level it is the count of subjects
    with a non-missing value.  A level equal to *missing_label* sorts
    last within its parent.  A field with an order column in
    *order_cols* sorts on the minimum of that column within its parent
    level (nulls last, ties by text), as SAS sorts BY AVISITN.  A
    :class:`Frequency` order sorts on the count of subjects of the level
    in its column (all columns of the table when it names none), largest
    first, then on the count of all columns, then by text.
    """
    # Deduplicate for select/group_by: a row field may repeat or equal
    # group_col (e.g. a per-arm breakdown) — the lookup tuples below are
    # built from named rows, so duplicates stay consistent either way.
    select_fields = list(dict.fromkeys(fields))
    order_cols = {f: c for f, c in (order_cols or {}).items() if f in select_fields}

    def n_subjects(columns: list[str]) -> pl.Expr:
        # Negative, so that the largest count sorts first.
        n = pl.col("USUBJID").filter(pl.col(group_col).is_in(columns)).n_unique()
        return -n.cast(pl.Int64)

    ord_exprs: list[list[pl.Expr]] = []
    for i, f in enumerate(select_fields):
        order = order_cols.get(f)
        if order is None:
            exprs = []
        elif isinstance(order, Frequency):
            exprs = [n_subjects(arms)]
            if order.column is not None:
                exprs.insert(0, n_subjects([order.column]))
        else:
            exprs = [pl.col(order).min()]
        ord_exprs.append(
            [e.over(select_fields[: i + 1]).alias(f"__ord_{i}_{k}") for k, e in enumerate(exprs)]
        )
    keyed = frame.drop_nulls(subset=select_fields).with_columns(
        e for exprs in ord_exprs for e in exprs
    )
    sort_keys: list[Any] = []
    for i, f in enumerate(select_fields):
        if missing_label is not None:
            sort_keys.append(pl.col(f).cast(pl.Utf8).eq_missing(missing_label))
        sort_keys += [pl.col(e.meta.output_name()) for e in ord_exprs[i]]
        sort_keys.append(pl.col(f))
    ord_names = [e.meta.output_name() for exprs in ord_exprs for e in exprs]
    combos = (
        keyed.select([*select_fields, *ord_names])
        .unique(subset=select_fields)
        .sort(sort_keys, nulls_last=True)
    )
    if combos.height == 0:
        return []

    fmt_overrides = fmt_overrides or {}
    has_value_col = value_col in frame.columns
    n_expr = pl.col("USUBJID").n_unique()
    if count_values and has_value_col:
        if any(s in _CONT_STAT_META for s in stats):
            n_expr = pl.col(value_col).count()
        else:
            n_expr = pl.col("USUBJID").filter(pl.col(value_col).is_not_null()).n_unique()
    aggs = [n_expr.alias("__n"), pl.len().alias("__n_events")]
    if has_value_col:
        cont_exprs = _cont_stat_exprs(value_col)
        aggs += [cont_exprs[s].alias(f"__{s.value}") for s in stats if s in cont_exprs]
    group_keys = list(dict.fromkeys([group_col, *fields]))
    grouped = frame.drop_nulls(subset=select_fields).group_by(group_keys).agg(aggs)
    cells = {
        (row[group_col], *(row[f] for f in fields)): row for row in grouped.iter_rows(named=True)
    }

    variable = fields[-1]
    variable_label = (field_labels or {}).get(variable, "")
    parent = fields[-2] if len(fields) >= 2 else None
    out: list[dict[str, Any]] = []
    combo_list = combos.to_dicts()
    for arm in arms:
        arm_n = big_n.get(arm, 0)
        for combo in combo_list:
            cell = cells.get((arm, *(combo[f] for f in fields)))
            for stat_type in stats:
                sn, sl, sv = _cell_stat(stat_type, cell, arm_n, has_value_col)
                out.append(
                    ard_row(
                        group_col,
                        arm,
                        variable,
                        level_text(combo[variable]),
                        sn,
                        sl,
                        sv,
                        context,
                        group2=parent or "",
                        group2_level=level_text(combo[parent]) if parent else "",
                        variable_label=variable_label,
                        fmt_fn=fmt_overrides.get(sn),
                    )
                )
    return out


def _apply_missing(
    df: pl.DataFrame, missing: MissingLevel | None
) -> tuple[pl.DataFrame, dict[str, str]]:
    """Give a null or blank category value the missing level.

    Returns the frame and, for ``label=None``, one warning text per
    column that holds a null (the count of subjects); each text is also
    raised once as a ``UserWarning``.
    """
    notes: dict[str, str] = {}
    if missing is None:
        return df, notes
    for column in missing.columns:
        if column not in df.columns:
            continue
        as_text = pl.col(column).cast(pl.Utf8)
        is_missing = as_text.is_null() | (as_text.str.strip_chars() == "")
        hit = df.filter(is_missing)
        if hit.height == 0:
            continue
        if missing.label is not None:
            df = df.with_columns(
                pl.when(is_missing).then(pl.lit(missing.label)).otherwise(as_text).alias(column)
            )
            continue
        note = (
            f"{column} is null or blank for {hit['USUBJID'].n_unique()} subject(s); "
            f"they are in no {column} row."
        )
        warnings.warn(note, UserWarning, stacklevel=3)
        notes[column] = note
    return df, notes


def _adsl_arm_error(adsl_col: str, adsl: pl.DataFrame, explicit: bool) -> str:
    """Message for an arm column that ADSL does not hold."""
    candidates = [
        c
        for c in adsl.columns
        if c in ("TRTA", "TRTP", "ARM", "ACTARM")
        or (len(c) == 6 and c.startswith("TRT") and c[3:5].isdigit() and c[5] in "AP")
    ]
    source = "adsl_group_col" if explicit else "The group column"
    hint = (
        ""
        if explicit
        else (
            " ADaM puts the actual arm on ADSL as TRTxxA: name the ADSL arm with "
            "adsl_group_col (YAML adsl_group_col:, builder population(adsl, "
            "group_col=...), CLI --adsl-groupby"
            + (f" {candidates[0]}" if candidates else " <column>")
            + ")."
        )
    )
    return (
        f"{source} '{adsl_col}' not found in adsl.{hint} "
        f"ADSL arm columns found: {candidates}. Available: {sorted(adsl.columns)}"
    )


def resolve_arms(
    data_arms: set[str],
    group_col: str,
    *,
    adsl: pl.DataFrame | None,
    adsl_group_col: str | None,
    adsl_filter: Any | None,
    pools: list[GroupPool],
    column_order: Sequence[str] | None,
    known_arms: set[str],
    categories: Sequence[str] | None,
) -> tuple[list[str], dict[str, int]]:
    """Return the column order and the big N of a table.

    The arm universe comes from *adsl* when given: the arms of the
    filtered population.  An arm with no analysis record keeps its
    column, and an arm in the data but absent from ADSL raises.  An arm
    that ``adsl_filter`` empties (a screen-failure arm under
    ``SAFFL == "Y"``) has no column, as SAS ``where saffl = 'Y'`` gives
    (ADR-0016); an INFO note on the ``fleet`` logger names it.  Such an
    arm keeps its column with N=0 only when it is an Enum category or
    *column_order* names it (ADR-0049).  Without *adsl* the arms are
    the arms of the data and there is no big N.

    Args:
        data_arms: Arms of the analysis records that are counted.
        group_col: Arm column of the analysis dataset.
        adsl: The population, or ``None``.
        adsl_group_col: Arm column of *adsl* when it differs.
        adsl_filter: The population filter.
        pools: Pool definitions.
        column_order: The requested column order, or ``None``.
        known_arms: Arms that *column_order* may name (the arms of the
            unfiltered analysis dataset).
        categories: Enum categories of the arm column, or ``None``.

    Returns:
        tuple[list[str], dict[str, int]]: The column order and the big
            N per column (empty without *adsl*).

    Raises:
        SchemaError: On an arm column absent from *adsl*, an unknown
            pool arm, a pool label equal to an arm or used twice, an
            arm without a denominator, or an unknown *column_order*
            entry.

    Examples:
        ``arms, big_n = resolve_arms({"A"}, "TRTA", adsl=adsl, adsl_group_col="TRT01A", ...)``
    """
    if adsl is not None:
        adsl_col = adsl_group_col or group_col
        if adsl_col not in adsl.columns:
            raise SchemaError(_adsl_arm_error(adsl_col, adsl, adsl_group_col is not None))
        adsl_arms = set(adsl[adsl_col].cast(pl.Utf8).drop_nulls().unique().to_list())
        _validate_pool_arms(pools, adsl_arms, adsl_col, source="adsl")
        big_n = compute_big_n(adsl, adsl_col, pools, filter_expr=resolve_filter(adsl_filter))
        unknown = sorted(a for a in data_arms if a not in big_n)
        if unknown:
            raise SchemaError(
                f"Arm(s) {unknown} in the analysis dataset have no denominator "
                f"in ADSL (after adsl_filter). Align {group_col} between the "
                "datasets or filter the analysis dataset to the population."
            )
        # An arm that adsl_filter empties is not in the population: it has
        # a column (N=0) only when an Enum or column_order asks for it.
        # A pool always keeps its column.
        keep_empty = set(categories or []) | set(column_order or [])
        left_out = sorted(adsl_arms - set(big_n) - keep_empty)
        if left_out:
            logger.info(
                "NOTE: arm(s) %s of %s have no subject in the population "
                "(adsl_filter) and get no column.",
                left_out,
                adsl_col,
            )
        universe = set(big_n) | (adsl_arms & keep_empty) | {p.label for p in pools}
        big_n = {arm: big_n.get(arm, 0) for arm in universe}
    else:
        big_n = {}
        _validate_pool_arms(pools, data_arms, group_col, source="the analysis dataset")
        universe = data_arms | {p.label for p in pools}
    arms = order_arms(universe, pools, categories, column_order, known_arms | universe)
    return arms, big_n


def summarize_ard(
    df: pl.DataFrame,
    *,
    rows: Sequence[str | Row],
    stats: list[Statistic],
    context: str,
    group_col: str = "TRTA",
    pools: list[GroupPool] | None = None,
    column_order: list[str] | None = None,
    adsl: pl.DataFrame | None = None,
    adsl_filter: Any | None = None,
    dataset_filter: Any | None = None,
    prefilter: Any | None = None,
    header_rows: list[OverallStat] | None = None,
    nested: bool = False,
    value_col: str = "AVAL",
    label_col: str | None = None,
    decimals: dict[str, str] | None = None,
    missing: MissingLevel | None = None,
    leaf_rank: tuple[Sequence[str], str] | None = None,
    adsl_group_col: str | None = None,
) -> pl.DataFrame:
    """Build an ARD in the {cards} long layout: the single shared TLG engine.

    The layout follows {cards}, but the names differ: ``fmt_fn`` (not
    ``fmt_fun``), ``pct`` on 0 to 100 (not ``p`` on 0 to 1), and big-N
    rows with ``variable=""``.  Convert the ARD before you give it to R
    tools such as gtsummary.

    Every summary table (categorical counts and continuous statistics)
    goes through this function: big-N rows, header rows (``OverallStat``),
    then stats per arm × row level, with explicit zero cells.

    Denominator rules (loud, never silently wrong):
      - Percentages (``n_pct``) require *adsl*; omitting it raises.
      - The arm universe comes from *adsl* when given — an arm with zero
        analysis records keeps its column (N row + zero cells) instead of
        vanishing, and an arm in the data but absent from ADSL raises.
        An arm with no subject after *adsl_filter* has no column, unless
        it is an Enum category or *column_order* names it.
      - Without *adsl* no big-N rows are emitted (there is no population).

    Args:
        df: Analysis dataset.
        rows: Row fields — names or ``Row`` objects (honouring
            ``Row.filter_value``), e.g. ``["AEBODSYS", "AEDECOD"]``.
            Levels sort by ``Row.order_by``, else by ``<field>N`` when
            the dataset has it (AVISIT by AVISITN), else as text.
            ``order_by="frequency"`` sorts by descending subject count;
            ``Frequency(column=...)`` counts one column.  A text order
            column, or a ``Frequency`` column that is not a column of
            the table, raises ``SchemaError``.
        stats: Statistics computed per arm × level.  ``n_pct`` with a
            continuous statistic raises: there n counts values, not
            subjects (ADR-0016).
        context: ARD context tag written to every row.
        group_col: Treatment-arm column.  A record with a null arm is
            in no column, with one ``UserWarning`` (ADR-0038).
        pools: Composite arms; ``None`` for none.
        column_order: Explicit arm ordering; remaining arms keep their
            order: arms first (Enum category order, else text order),
            then pools.  A name that is not an arm or pool raises.
        adsl: Population source for big-N denominators and the arm
            universe.  Analysis records of subjects outside the filtered
            ADSL are left out of every count (ADR-0016).
        adsl_filter: Population filter (``pl.Expr`` or expression
            string).  It selects the ADSL subjects for N and, through
            them, the analysis records for n.  Requires *adsl*.
        dataset_filter: Filter applied to *df* before counting
            (``pl.Expr`` or expression string).
        prefilter: Extra *df* filter (e.g. ``DTHFL == "Y"``), a
            ``pl.Expr`` or an expression string.
        header_rows: ``OverallStat`` aggregate rows emitted above the
            hierarchy (``variable=""``, ``variable_level=label``).
        nested: When ``True``, *rows* is a hierarchy: count statistics
            are emitted at every depth and continuous statistics only at
            the deepest level, computed per level *combination* (e.g.
            PT-within-SOC, visit-within-parameter) with the parent level
            in ``group2`` / ``group2_level``.  When ``False`` each field
            is summarized as an independent flat breakdown.
        value_col: Analysis-value column for continuous statistics
            (default ``"AVAL"``).  Point at ``CHG``/``PCHG``/``BASE`` to
            summarize those without pre-renaming.  Missing while
            continuous statistics are requested raises.
        label_col: Column holding display labels for the first row
            field's values (e.g. ``"PARAM"`` for ``"PARAMCD"`` stubs).
            The mapped label replaces the raw value in
            ``variable_level`` / ``group2_level``.
            One code has one label and one label has one code, else
            the table raises.
        decimals: Per-statistic format overrides — ARD ``stat_name``
            (e.g. ``"mean"``) to format string (e.g. ``"xx.xx"``).
            ``Row.decimals`` overrides again for that row's leaf level.
        missing: The missing-level rule.  A null or blank value of its
            columns is counted under ``missing.label``, last in the
            block; with ``label=None`` the count goes to the ARD
            ``warning`` column (ADR-0038).
        leaf_rank: ``(order, order_field)`` of a worst-case table.  At
            the last depth of a nested hierarchy each subject is counted
            once, at the worst value of the last row field, within its
            arm (pools included) and its parent levels.  Parent levels
            and header rows count every record; no ``n_events`` is
            emitted at the reduced level.  The levels of the last row
            field print in the order of *order*, unless the field has an
            order column (``Row.order_by`` or ``<field>N``).
        adsl_group_col: Arm column of *adsl* when it differs from
            *group_col* (an ADAE with ``TRTA``, an ADSL with
            ``TRT01A``).  The arm values must match.
            A subject whose analysis arm is not its ADSL arm counts in
            n of one arm and in N of the other: one ``UserWarning``
            gives the count of these subjects (ADR-0046).

    Returns:
        pl.DataFrame: Validated ARD in the {cards} long layout.

    Raises:
        SchemaError: On missing group column, missing percentage
            denominator, ``n_pct`` in one statistic list with a continuous
            statistic, missing or non-numeric *value_col* with
            continuous statistics requested, an infinite *value_col*
            value, missing *label_col*, a row field absent from *df*,
            a numeric arm column, an unknown *column_order* entry,
            unknown arms/pools, or ARD schema violations.

    References:
        ADaMIG v1.3 (TRTxxA on ADSL, TRTA on OCCDS/BDS; AVISITN is the
        sort key of AVISIT); FDA CDER
        Standard Safety Tables and Figures IG v2.0, 2.1.2 (missing row);
        ADR-0038; ADR-0049 (row and column order); ADR-0050 (NaN, inf).

    Examples:
        ``summarize_ard(adae, rows=["AEBODSYS", "AEDECOD"], stats=[Statistic.N_PCT],
        context="t_ae", adsl=adsl, adsl_group_col="TRT01A")``
    """
    pools = pools or []
    header_rows = header_rows or []
    row_defs = [r if isinstance(r, Row) else Row(field=r) for r in rows]

    if group_col not in df.columns:
        raise SchemaError(
            f"Group column '{group_col}' not found in the analysis dataset. "
            f"Available: {sorted(df.columns)}"
        )
    absent_rows = [r.field for r in row_defs if r.field not in df.columns]
    if absent_rows:
        raise SchemaError(
            f"Row field(s) {absent_rows} are not in the analysis dataset. "
            f"Available: {sorted(df.columns)}"
        )
    absent_order = [
        r.order_by
        for r in row_defs
        if isinstance(r.order_by, str)
        and as_frequency(r.order_by) is None
        and r.order_by not in df.columns
    ]
    if absent_order:
        raise SchemaError(
            f"Row order_by column(s) {absent_order} are not in the analysis dataset. "
            f"Available: {sorted(df.columns)}"
        )
    order_cols: dict[str, str | Frequency] = {}
    for i, r in enumerate(row_defs):
        frequency = as_frequency(r.order_by)
        order_col = (r.order_by if isinstance(r.order_by, str) else None) or f"{r.field}N"
        if frequency is not None:
            order_cols[r.field] = frequency
        elif order_col in df.columns:
            dtype = df.schema[order_col]
            if not (dtype.is_numeric() or dtype.is_temporal()):
                # A text AVISITN sorts Week 12 before Week 2 (ADR-0049).
                raise SchemaError(
                    f"The order column '{order_col}' of '{r.field}' is {dtype}; it must be "
                    f"numeric. Cast it: pl.col('{order_col}').cast(pl.Float64)"
                )
            order_cols[r.field] = order_col
        elif (
            nested
            and i > 0
            and isinstance(order_cols.get(row_defs[i - 1].field), Frequency)
            and not (leaf_rank is not None and i == len(row_defs) - 1)
        ):
            # PT in SOC takes the frequency order of SOC; a ranked level
            # (severity) keeps the order of its rank.
            order_cols[r.field] = order_cols[row_defs[i - 1].field]
    check_text_arm(df, group_col, "the analysis dataset")
    adsl_col = adsl_group_col or group_col
    if adsl is not None and adsl_col in adsl.columns:
        check_text_arm(adsl, adsl_col, "adsl")
    categories = enum_arms(adsl, adsl_col) or enum_arms(df, group_col)
    df = df.with_columns(pl.col(group_col).cast(pl.Utf8))
    known_arms = set(df[group_col].drop_nulls().unique().to_list())

    dataset_filter_expr = resolve_filter(dataset_filter)
    check_filter_columns(
        dataset_filter_expr, df.columns, field="dataset_filter", frame="the analysis dataset"
    )
    if dataset_filter_expr is not None:
        df = df.filter(dataset_filter_expr)
    prefilter_expr = resolve_filter(prefilter)
    if prefilter_expr is not None:
        df = df.filter(prefilter_expr)
    if leaf_rank is not None and row_defs:
        check_rank_values(
            df,
            row_defs[-1].field,
            leaf_rank[0],
            leaf_rank[1],
            [missing.label] if missing is not None and missing.label else (),
        )
    if adsl is not None:
        if "USUBJID" not in adsl.columns:
            raise SchemaError(f"adsl has no USUBJID column. Available: {sorted(adsl.columns)}")
        df = restrict_to_population(df, adsl, adsl_filter)
    elif adsl_filter is not None:
        raise SchemaError(
            "adsl_filter is set but no adsl was given. The population filter "
            "selects ADSL subjects, so it cannot apply without ADSL: pass "
            "adsl=..., or filter the analysis dataset with dataset_filter."
        )

    pct_requested = Statistic.N_PCT in stats or any(
        Statistic.N_PCT in (hdr.statistics or stats) for hdr in header_rows
    )
    if pct_requested and adsl is None:
        raise SchemaError(
            "Percentage statistics (n_pct) require an ADSL population for "
            "the denominator — pass adsl=... . A percentage computed "
            "without a population denominator would be silently wrong."
        )

    cont_requested = sorted(
        {
            s.value
            for s in [*stats, *(s for hdr in header_rows for s in (hdr.statistics or stats))]
            if s in _CONT_STAT_META
        }
    )
    for stat_list in [stats, *(hdr.statistics for hdr in header_rows if hdr.statistics)]:
        if Statistic.N_PCT in stat_list and any(s in _CONT_STAT_META for s in stat_list):
            raise SchemaError(
                "n_pct does not apply to rows with continuous statistics: there n is "
                "the count of non-missing values (PROC MEANS N), not a count of "
                "subjects, so the percentage could pass 100. Remove n_pct, or make a "
                "count table of the subjects with a value."
            )
    if cont_requested and value_col not in df.columns:
        raise SchemaError(
            f"Continuous statistics {cont_requested} require the value "
            f"column '{value_col}', which is not in the analysis dataset. "
            f"Available: {sorted(df.columns)}. Pass value_col=... to point "
            "at the analysis value (e.g. CHG), or drop the continuous "
            "statistics."
        )
    if cont_requested and not df[value_col].dtype.is_numeric():
        raise SchemaError(
            f"Continuous statistics {cont_requested} need a numeric {value_col}; "
            f"{value_col} is {df[value_col].dtype}. Cast it: "
            f"pl.col('{value_col}').cast(pl.Float64)"
        )
    if cont_requested:
        df = nan_to_null(df, value_col)
    if label_col is not None and label_col not in df.columns:
        raise SchemaError(
            f"label_col '{label_col}' not found in the analysis dataset. "
            f"Available: {sorted(df.columns)}"
        )

    warn_null_arm(df, group_col, adsl, adsl_col)
    data_arms = set(df[group_col].drop_nulls().unique().to_list())
    arms, big_n = resolve_arms(
        data_arms,
        group_col,
        adsl=adsl,
        adsl_group_col=adsl_group_col,
        adsl_filter=adsl_filter,
        pools=pools,
        column_order=column_order,
        known_arms=known_arms,
        categories=categories,
    )
    if adsl is not None:
        warn_arm_mismatch(df, group_col, adsl, adsl_col, adsl_filter)
    unknown_sort = sorted(
        {
            o.column
            for o in order_cols.values()
            if isinstance(o, Frequency) and o.column is not None and o.column not in arms
        }
    )
    if unknown_sort:
        raise SchemaError(
            f"Row order_by Frequency column(s) {unknown_sort} are not columns of the "
            f"table. Columns: {arms}. Name an arm or a pool label as the table shows it."
        )

    df, missing_notes = _apply_missing(df, missing)
    missing_label = missing.label if missing is not None else None
    df = expand_pools(df, pools, group_col, strict=False)

    ard_rows: list[dict[str, Any]] = []
    table_fmt = decimals or {}

    # Big-N rows exist only when a population is given.
    if adsl is not None:
        ard_rows += [
            ard_row(
                group_col,
                arm,
                "",
                "",
                "N",
                "N",
                big_n.get(arm),
                context,
                fmt_fn=table_fmt.get("N"),
            )
            for arm in arms
        ]

    # Header rows (OverallStat) — whole-dataset aggregates above the hierarchy.
    for hdr in header_rows:
        hdr_df = df
        hdr_filter = resolve_filter(hdr.filter)
        check_filter_columns(
            hdr_filter,
            hdr_df.columns,
            field=f"the filter of header row '{hdr.label}'",
            frame="the analysis dataset",
        )
        hdr_warning = None
        if hdr_filter is not None:
            blank = blank_filter_columns(hdr_filter, hdr_df)
            if blank:
                hdr_warning = (
                    f"filter column {', '.join(blank)} is null or blank on every "
                    f"record (row '{hdr.label}')"
                )
                warnings.warn(hdr_warning, UserWarning, stacklevel=2)
            hdr_df = hdr_df.filter(hdr_filter)
        effective_stats = hdr.statistics or stats
        hdr_values = value_col in hdr_df.columns and any(
            s in _CONT_STAT_META for s in effective_stats
        )
        for arm in arms:
            arm_hdr = hdr_df.filter(pl.col(group_col) == arm)
            arm_n = big_n.get(arm, 0)
            for stat_type in effective_stats:
                sn, sl, sv = compute_stat(
                    stat_type, arm_hdr, arm_n, value_col=value_col, count_values=hdr_values
                )
                ard_rows.append(
                    ard_row(
                        group_col,
                        arm,
                        "",
                        hdr.label,
                        sn,
                        sl,
                        sv,
                        context,
                        fmt_fn=table_fmt.get(sn),
                        warning=hdr_warning,
                    )
                )

    present = row_defs
    field_labels = {r.field: (r.label or "") for r in row_defs}
    if nested:
        fields = [r.field for r in present]
        if len(fields) > 2:
            raise SchemaError(
                f"Nested row hierarchies support at most 2 levels — the ARD "
                f"schema carries one parent (group2/group2_level) per row, so "
                f"deeper lineages would emit indistinguishable duplicate rows. "
                f"Got {fields}. Reduce the hierarchy or pass nested=False."
            )
        for depth in range(len(fields)):
            is_leaf = depth == len(fields) - 1
            depth_stats = stats if is_leaf else [s for s in stats if s in COUNT_STATS]
            if is_leaf and leaf_rank is not None:
                # One reduced record per subject: an event count means nothing here.
                depth_stats = [s for s in depth_stats if s != Statistic.N_EVENTS]
            if not depth_stats:
                continue
            # A row's filter_value scopes that row's own depth and its
            # descendants — never its ancestors' counts.
            frame = df
            for row_def in present[:depth]:
                if row_def.filter_value is not None:
                    frame = frame.filter(pl.col(row_def.field) == row_def.filter_value)
            if is_leaf and leaf_rank is not None:
                order, order_field = leaf_rank
                frame = worst_case(
                    frame,
                    by=["USUBJID", group_col, *fields[:-1]],
                    order_col=fields[-1],
                    order=order,
                    order_field=order_field,
                    unranked=[missing_label] if missing_label else (),
                )
            depth_order = order_cols
            if is_leaf and leaf_rank is not None and fields[-1] not in order_cols:
                # The ranked levels print in the order of the spec, not as text.
                rank = {value: idx for idx, value in enumerate(leaf_rank[0])}
                frame = frame.with_columns(
                    pl.col(fields[-1])
                    .cast(pl.Utf8)
                    .replace_strict(rank, default=None, return_dtype=pl.Int32)
                    .alias("__rank_order")
                )
                depth_order = {**order_cols, fields[-1]: "__rank_order"}
            if present[depth].filter_value is not None:
                frame = frame.filter(pl.col(fields[depth]) == present[depth].filter_value)
            ard_rows += _level_rows(
                frame,
                fields[: depth + 1],
                depth_stats,
                arms,
                big_n,
                group_col,
                context,
                value_col=value_col,
                field_labels=field_labels,
                fmt_overrides={**table_fmt, **(present[depth].decimals or {})},
                count_values=bool(cont_requested),
                missing_label=missing_label,
                order_cols=depth_order,
            )
    else:
        for row_def in present:
            frame = df
            if row_def.filter_value is not None:
                frame = frame.filter(pl.col(row_def.field) == row_def.filter_value)
            ard_rows += _level_rows(
                frame,
                [row_def.field],
                stats,
                arms,
                big_n,
                group_col,
                context,
                value_col=value_col,
                field_labels=field_labels,
                fmt_overrides={**table_fmt, **(row_def.decimals or {})},
                count_values=bool(cont_requested),
                missing_label=missing_label,
                order_cols=order_cols,
            )

    ard = rows_to_ard(ard_rows)
    for column, note in missing_notes.items():
        ard = ard.with_columns(
            pl.when(pl.col("variable") == column)
            .then(pl.lit(note))
            .otherwise(pl.col("warning"))
            .alias("warning")
        )
    if label_col is not None and present:
        ard = _apply_label_col(ard, df, present[0].field, label_col)
    issues = validate_ard(ard)
    if issues:
        raise SchemaError("ARD output failed schema validation:\n  " + "\n  ".join(issues))
    return ard


def prepare_frame(df: pl.DataFrame, spec: SummarySpecBase) -> pl.DataFrame:
    """Apply a summary spec's record rules to the analysis dataset, in order.

    The order is fixed and shared by every summary table: the uncoded
    rule first (so a dataset filter may name the uncoded label), then
    the dataset filter, then the template's prefilter.  The seam
    (:func:`summarize_spec`) calls it; a composite table that does its
    own work between the filter and the engine calls it first and then
    passes no ``dataset_filter`` to :func:`summarize_ard`.  A prefilter
    that keeps no record of a non-empty frame gives a ``UserWarning``
    with the values of its columns, as a SAS log NOTE for a WHERE with
    no match.

    Args:
        df: The analysis dataset.
        spec: A summary spec carrying ``uncoded``, ``dataset_filter``
            and ``prefilter``.

    Returns:
        pl.DataFrame: *df* with the three rules applied.

    Examples:
        A composite table prepares its frame, then does its own work::

            df = prepare_frame(adae, spec)
            df = worst_case(df, by=["USUBJID", "TRTA", "AEBODSYS"], order_col="AESEV")
    """
    if spec.uncoded is not None:
        df = fill_uncoded(df, spec.uncoded.columns, spec.uncoded.label)
    dataset_filter = resolve_filter(spec.dataset_filter)
    check_filter_columns(
        dataset_filter, df.columns, field="dataset_filter", frame="the analysis dataset"
    )
    if dataset_filter is not None:
        df = df.filter(dataset_filter)
    prefilter = resolve_filter(spec.prefilter)
    if prefilter is not None:
        before = df
        df = df.filter(prefilter)
        if before.height and not df.height:
            seen = "; ".join(
                f"{c} values: "
                + ", ".join(level_text(v) for v in before[c].unique(maintain_order=True).head(10))
                for c in dict.fromkeys(prefilter.meta.root_names())
                if c in before.columns
            )
            warnings.warn(
                f"prefilter {spec.prefilter} kept 0 of {before.height} records; {seen}. "
                "Set the prefilter to the study's values, or prefilter=None.",
                UserWarning,
                stacklevel=3,
            )
    return df


def _format_listing_column(series: pl.Series, fmt: str, field: str) -> pl.Series:
    """Print one listing column through its ``Column.format``.

    A fixed-decimal format (``'{:.2f}'``) rounds a tie half away from
    zero, as the table cells do: 0.125 prints ``0.13`` (ADR-0037).  A
    format with a width or a sign (``'{:8.2f}'``) keeps the Python rule.
    """
    temporal = series.dtype.is_temporal()
    fixed = None if temporal else re.fullmatch(r"\{:\.(\d+)f\}", fmt)
    if not temporal and "{" not in fmt:
        raise SchemaError(
            f"Listing column '{field}' format {fmt!r} is not a Python format string; "
            "use e.g. '{:.2f}' for a number or '%Y-%m-%d' for a date."
        )
    out: list[str | None] = []
    for value in series.to_list():
        if value is None or (isinstance(value, float) and math.isnan(value)):
            out.append(None)
            continue
        try:
            if fixed and isinstance(value, (int, float, Decimal)) and not isinstance(value, bool):
                out.append(_round_half_away(float(value), int(fixed.group(1))))
            else:
                out.append(value.strftime(fmt) if temporal else fmt.format(value))
        except (ValueError, TypeError, IndexError, KeyError, AttributeError) as exc:
            raise SchemaError(
                f"Listing column '{field}' format {fmt!r} cannot print {value!r}: {exc}"
            ) from None
    return pl.Series(series.name, out, dtype=pl.Utf8)


def listing_frame(
    df: pl.DataFrame,
    spec: TLGSpec,
    *,
    fallback: dict[str, str] | None = None,
) -> pl.DataFrame:
    """Sort, format, select and label the records of a listing.

    The order follows PROC SORT BY then PROC PRINT VAR: the frame is
    sorted on ``sort_by`` first, so a key need not be a displayed
    column, and ties keep the input order.  A sort key may name a field
    or a column label.  Each column with a ``Column.format`` prints
    through it (a Python format string for a number, a strftime pattern
    for a date); a null or NaN prints empty.

    Args:
        df: The filtered listing records.
        spec: A listing spec with ``columns`` and ``sort_by``.
        fallback: Default column to use when a default column is absent
            (``{"PARAM": "PARAMCD"}``).

    Returns:
        pl.DataFrame: The listing, columns renamed to their labels.

    Raises:
        SchemaError: If a column or sort key that the user set is not in
            *df*, or a format cannot print a value.

    Examples:
        ``listing = listing_frame(adae.filter(pl.col("AESER") == "Y"), AEListingSpec())``
    """
    available = set(df.columns)
    columns: list[Column] = list(getattr(spec, "columns", []))
    sort_by: list[str] = list(getattr(spec, "sort_by", []))
    if fallback and spec.uses_default("columns"):
        columns = [
            c.model_copy(update={"field": fallback[c.field]})
            if c.field in fallback and c.field not in available and fallback[c.field] in available
            else c
            for c in columns
        ]
    if fallback and spec.uses_default("sort_by"):
        sort_by = [
            fallback[s] if s in fallback and s not in available and fallback[s] in available else s
            for s in sort_by
        ]
    check_listing_columns(spec, available)
    label_to_field = {c.label: c.field for c in columns if c.label}
    keys = [s if s in available else label_to_field.get(s, s) for s in sort_by]
    if not spec.uses_default("sort_by"):
        unknown = [s for s, k in zip(sort_by, keys) if k not in available]
        if unknown:
            raise SchemaError(
                f"sort_by {unknown} are not in the analysis dataset. Available: {sorted(available)}"
            )
    keys = [k for k in dict.fromkeys(keys) if k in available]
    if keys:
        df = df.sort(keys, maintain_order=True)
    present = [c for c in columns if c.field in available]
    df = df.with_columns(
        _format_listing_column(df[c.field], c.format, c.field) for c in present if c.format
    )
    df = df.select(list(dict.fromkeys(c.field for c in present)))
    rename_map = {c.field: c.label for c in present if c.label}
    return df.rename(rename_map) if rename_map else df


def summarize_spec(
    df: pl.DataFrame,
    spec: SummarySpecBase,
    *,
    groupby: str | None = None,
    adsl: pl.DataFrame | None = None,
) -> pl.DataFrame:
    """Build a summary ARD from a spec — the seam every forwarding table uses.

    The spec is the whole engine contract: every :func:`summarize_ard`
    argument is read from its fields, and the cards ``context`` tag and
    the ``nested`` flag from its class.  The group column is *groupby*,
    else :meth:`SummarySpecBase.default_group_col` (the spec's first
    column, or the first ``arm_fallback`` column in the data); the frame is
    validated against the spec, then prepared by :func:`prepare_frame`.

    Args:
        df: The analysis dataset.
        spec: A summary spec (any :class:`SummarySpecBase` subclass).
        groupby: Treatment-arm column; overrides ``spec.columns[0]``.
        adsl: ADSL for big-N denominators and the arm universe.

    Returns:
        pl.DataFrame: Validated ARD in the {cards} long layout.

    Raises:
        SchemaError: If the frame fails the spec's validation, or on any
            engine refusal (see :func:`summarize_ard`).

    Examples:
        ``ard = summarize_spec(admh, MHSummarySpec(adsl_group_col="TRT01A"), adsl=adsl)``
    """
    group_col = groupby or spec.default_group_col(df.columns)
    spec.validate_dataframe(df, group_col=group_col)
    return summarize_ard(
        prepare_frame(df, spec),
        rows=spec.rows,
        stats=spec.statistics,
        context=spec.context,
        group_col=group_col,
        pools=spec.pools,
        column_order=spec.column_order,
        adsl=adsl,
        adsl_filter=spec.adsl_filter,
        header_rows=spec.header_rows,
        nested=spec.nested,
        value_col=spec.value_col,
        label_col=spec.label_col,
        decimals=spec.decimals,
        missing=spec.missing,
        leaf_rank=spec.leaf_rank(),
        adsl_group_col=spec.adsl_group_col,
    )


def _apply_label_col(
    ard: pl.DataFrame,
    df: pl.DataFrame,
    field: str,
    label_col: str,
) -> pl.DataFrame:
    """Replace *field*'s coded levels with display labels from *label_col*.

    Applied to ``variable_level`` (where the field is the variable) and
    ``group2_level`` (where it is the parent).  Codes without a label
    pass through unchanged.  ADaM maps one code to one label (PARAMCD to
    PARAM), so a code with two labels raises: a mean over two units
    must not print under one unit.  A label of two codes raises also: the
    rows of the two codes would have one key in the ARD, and the table
    would show one of them.
    """
    pairs = (
        df.select(pl.col(field), pl.col(label_col).cast(pl.Utf8))
        .drop_nulls()
        .unique(maintain_order=True)
    )
    conflicts = (
        pairs.group_by(field, maintain_order=True)
        .agg(pl.col(label_col))
        .filter(pl.col(label_col).list.len() > 1)
    )
    if conflicts.height:
        code, labels = conflicts.row(0)
        raise SchemaError(
            f"{field} {level_text(code)!r} has {len(labels)} {label_col} labels: "
            f"{labels}. ADaM maps one {field} to one {label_col}: give each "
            f"label its own {field}."
        )
    shared = (
        pairs.group_by(label_col, maintain_order=True)
        .agg(pl.col(field))
        .filter(pl.col(field).list.len() > 1)
    )
    if shared.height:
        label, codes = shared.row(0)
        raise SchemaError(
            f"{label_col} {label!r} is the label of {len(codes)} {field} values: "
            f"{[level_text(c) for c in codes]}. Their rows would merge in the table: "
            f"give each {field} its own {label_col}, or remove label_col."
        )
    mapping = {
        level_text(code): label
        for code, label in zip(pairs[field].to_list(), pairs[label_col].to_list())
    }
    if not mapping:
        return ard
    return ard.with_columns(
        pl.when(pl.col("variable") == field)
        .then(pl.col("variable_level").replace(mapping))
        .otherwise(pl.col("variable_level"))
        .alias("variable_level"),
        pl.when(pl.col("group2") == field)
        .then(pl.col("group2_level").replace(mapping))
        .otherwise(pl.col("group2_level"))
        .alias("group2_level"),
    )
