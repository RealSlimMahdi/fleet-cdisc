"""
ADaM Metabolic namespace extension (admiralmetabolic-inspired).

Accessed via ``df.adam.metabolic`` on any Polars DataFrame.

Key derivations, inspired by pharmaverse/admiralmetabolic (not ports; values can differ):
  - ``waist_hip_ratio``    — WAISTHIP = WSTCIR / HIPCIR (per subject/visit)
  - ``waist_height_ratio`` — WAISTHGT = WSTCIR / height (same units)
  - ``body_fat_pct``       — estimated body fat % via Deurenberg formula
  - ``visceral_fat_flag``  — flag excessive waist circumference per sex
  - ``bmi_category_adult`` — adult BMI class label (WHO cut-offs)

Usage
-----
    import fleet  # triggers registration

    advs = (
        vs_long_df.adam.metabolic
        .waist_hip_ratio("WAISTHIP", waist_col="WSTCIR", hip_col="HIPCIR")
        .waist_height_ratio("WAISTHGT", waist_col="WSTCIR", height_col="HEIGHT")
        .to_frame()
    )
"""

from __future__ import annotations

from itertools import pairwise
from typing import Self

import polars as pl

from fleet.adam._mixins import SharedADaMVerbsMixin
from fleet.adam.utils import null_unless_plausible, read_number, sas_round
from fleet.core.exceptions import DerivationError

#: Plausible limits of a waist in cm and of a ratio of two lengths in one unit (ADR-0076).
_WAIST_MIN_CM, _WAIST_MAX_CM = 50.0, 250.0
_RATIO_MAX = 2.0


def _plausible_ratio(verb: str, ratio: pl.Expr) -> pl.Expr:
    """Null and a warning for a ratio above 2: the two lengths are in two units."""
    return null_unless_plausible(
        ratio,
        ratio <= _RATIO_MAX,
        f"{verb}(): {{n}} ratio(s) are above 2, for example {{shown}}. "
        "Give the two columns in the same unit.",
    )


class MetabolicNamespace(SharedADaMVerbsMixin):
    """
    Immutable pipeline builder for ADaM metabolic / cardiometabolic derivations.

    Inherits shared verbs from ``SharedADaMVerbsMixin``.
    """

    # ------------------------------------------------------------------ #
    # 1. waist_hip_ratio — WSTCIR / HIPCIR                               #
    # ------------------------------------------------------------------ #

    def waist_hip_ratio(
        self,
        target: str,
        *,
        waist_col: str,
        hip_col: str,
        round_digits: int | None = None,
    ) -> Self:
        """Derive waist-to-hip ratio: ``waist_col / hip_col``.

        Both columns must be in the same unit.  A hip circumference of 0
        gives null.  A ratio above 2 means two units: it gives null and a
        warning (ADR-0076).

        Args:
            target: Name of the output column.
            waist_col: Column containing waist circumference.
            hip_col: Column containing hip circumference.
            round_digits: Decimal places to round to, half away from zero
                (SAS ``ROUND``). The default ``None`` keeps full precision
                (ADR-0025). A QC program that rounds compares with
                ``fleet compare --abs-tol`` (PROC COMPARE ``METHOD=ABSOLUTE CRITERION=``).

        Returns:
            Self: The namespace with *target* appended.

        Examples:
            Derive waist-to-hip ratio::

                advs = (
                    vs_raw.adam.metabolic
                    .waist_hip_ratio("WAISTHIP", waist_col="WSTCIR",
                                     hip_col="HIPCIR")
                    .to_frame()
                )

        References:
            admiralmetabolic ``derive_param_waisthip`` (pharmaverse): WAISTHIP =
            WSTCIR / HIPCIR (ADR-0009 keeps the verb as grandfathered). ADR-0025 (full
            precision), ADR-0076 (a ratio above 2 means two units).
        """
        ratio = pl.when(pl.col(hip_col) != 0).then(pl.col(waist_col) / pl.col(hip_col))
        expr = sas_round(_plausible_ratio("waist_hip_ratio", ratio), round_digits)
        return self._chain(expr.alias(target))

    # ------------------------------------------------------------------ #
    # 2. waist_height_ratio — WSTCIR / height                            #
    # ------------------------------------------------------------------ #

    def waist_height_ratio(
        self,
        target: str,
        *,
        waist_col: str,
        height_col: str,
        round_digits: int | None = None,
    ) -> Self:
        """Derive waist-to-height ratio: ``waist_col / height_col``.

        Both columns must be in the same unit.  A height of 0 gives null.
        A ratio above 2 means two units: it gives null and a warning
        (ADR-0076).

        Args:
            target: Name of the output column.
            waist_col: Column containing waist circumference.
            height_col: Column containing height.
            round_digits: Decimal places to round to, half away from zero
                (SAS ``ROUND``). The default ``None`` keeps full precision
                (ADR-0025). A QC program that rounds compares with
                ``fleet compare --abs-tol`` (PROC COMPARE ``METHOD=ABSOLUTE CRITERION=``).

        Returns:
            Self: The namespace with *target* appended.

        Examples:
            Derive waist-to-height ratio::

                advs = (
                    vs_raw.adam.metabolic
                    .waist_height_ratio("WAISTHGT", waist_col="WSTCIR",
                                        height_col="HEIGHT")
                    .to_frame()
                )

        References:
            admiralmetabolic ``derive_param_waisthgt`` (pharmaverse): WAISTHGT =
            WSTCIR / HEIGHT, both in one unit (ADR-0009 keeps the verb as
            grandfathered). ADR-0025 (full precision), ADR-0076 (a ratio above 2 means
            two units).
        """
        ratio = pl.when(pl.col(height_col) != 0).then(pl.col(waist_col) / pl.col(height_col))
        expr = sas_round(_plausible_ratio("waist_height_ratio", ratio), round_digits)
        return self._chain(expr.alias(target))

    # ------------------------------------------------------------------ #
    # 3. body_fat_pct — Deurenberg equation                              #
    # ------------------------------------------------------------------ #

    def body_fat_pct(
        self,
        target: str,
        *,
        bmi_col: str,
        age_col: str,
        sex_col: str,
        sex_male_value: str = "M",
        sex_female_value: str = "F",
        round_digits: int | None = None,
    ) -> Self:
        """Estimate body fat percentage using the Deurenberg formula.

        Adults: ``BF% = 1.2 × BMI + 0.23 × age − 10.8 × sex_num − 5.4``.
        Children aged 15 years or less:
        ``BF% = 1.51 × BMI − 0.70 × age − 3.6 × sex_num + 1.4``.
        sex_num = 1 (male) or 0 (female).  The age is in completed years: a
        decimal age of 15.5 takes the adult equation.  Any other sex value (null,
        ``U``, ``UNDIFFERENTIATED``) gives null, because the equation has no
        value for it.

        Args:
            target: Name of the output column.
            bmi_col: Column containing BMI.
            age_col: Column containing age in completed years.
            sex_col: Column containing sex code.
            sex_male_value: Value indicating male (default ``"M"``).
            sex_female_value: Value indicating female (default ``"F"``).
            round_digits: Decimal places to round to, half away from zero
                (SAS ``ROUND``). The default ``None`` keeps full precision
                (ADR-0025). A QC program that rounds compares with
                ``fleet compare --abs-tol`` (PROC COMPARE ``METHOD=ABSOLUTE CRITERION=``).

        Returns:
            Self: The namespace with *target* appended.

        Examples:
            Estimate body fat percentage::

                advs = (
                    vs_raw.adam.metabolic
                    .body_fat_pct("BFPCT", bmi_col="BMI", age_col="AGE",
                                  sex_col="SEX")
                    .to_frame()
                )

        References:
            Deurenberg P, Weststrate JA, Seidell JC. Body mass index as a measure of
            body fatness: age- and sex-specific prediction formulas. Br J Nutr.
            1991;65(2):105-114 (abstract, PMID 2043597): adults 1.20, 0.23, 10.8 and
            5.4; children aged 15 years and younger 1.51, 0.70, 3.6 and 1.4.
            ADR-0075. CDISC CT C66731 (SEX) also holds U and UNDIFFERENTIATED, for
            which the equation has no value.
        """
        sex = pl.col(sex_col)
        sex_num = (
            pl.when(sex == sex_male_value)
            .then(pl.lit(1.0))
            .when(sex == sex_female_value)
            .then(pl.lit(0.0))
        )
        schema = self._lazy.collect_schema()
        bmi, age = (read_number(c, schema.get(c)) for c in (bmi_col, age_col))
        adult = 1.2 * bmi + 0.23 * age - 10.8 * sex_num - 5.4
        child = 1.51 * bmi - 0.70 * age - 3.6 * sex_num + 1.4
        expr = pl.when(age <= 15).then(child).otherwise(adult)
        expr = sas_round(expr, round_digits)
        return self._chain(expr.alias(target))

    # ------------------------------------------------------------------ #
    # 4. visceral_fat_flag — flag excessive waist circumference           #
    # ------------------------------------------------------------------ #

    def visceral_fat_flag(
        self,
        target: str,
        *,
        waist_col: str,
        sex_col: str,
        sex_male_value: str = "M",
        sex_female_value: str = "F",
        male_threshold: float = 102.0,
        female_threshold: float = 88.0,
        flag_value: str = "Y",
    ) -> Self:
        """Flag subjects with abdominal obesity by waist circumference.

        Default ATP III / NCEP thresholds: male ≥ 102 cm, female ≥ 88 cm.
        Any other sex value (null, ``U``, ``UNDIFFERENTIATED``) gets no flag.

        Args:
            target: Name of the output flag column.
            waist_col: Column containing waist circumference in cm.  A value
                outside 50 to 250 is not in cm: it gets no flag, and the verb
                warns (ADR-0076).
            sex_col: Column containing sex code.
            sex_male_value: Value indicating male (default ``"M"``).
            sex_female_value: Value indicating female (default ``"F"``).
            male_threshold: Threshold for males (default ``102.0``).
            female_threshold: Threshold for females (default ``88.0``).
            flag_value: Value to assign (default ``"Y"``).

        Returns:
            Self: The namespace with *target* appended.

        Examples:
            Flag abdominal obesity::

                advs = (
                    vs_raw.adam.metabolic
                    .visceral_fat_flag("ABDFL", waist_col="WSTCIR",
                                       sex_col="SEX")
                    .to_frame()
                )

        References:
            Grundy SM et al. Diagnosis and management of the metabolic syndrome: an
            AHA/NHLBI scientific statement. Circulation. 2005;112:2735-2752: waist
            circumference >= 102 cm (men) and >= 88 cm (women). NCEP ATP III (2001)
            states the same cut-offs as strictly greater; IDF (2005) uses 94 and 80 cm
            for Europids. Check the SAP for the population. ADR-0076: plausible range
            of the unit.
        """
        raw = pl.col(waist_col).cast(pl.Float64).fill_nan(None)
        waist = null_unless_plausible(
            raw,
            raw.is_between(_WAIST_MIN_CM, _WAIST_MAX_CM),
            f"visceral_fat_flag(): {{n}} value(s) of {waist_col} are not a waist in cm, "
            "for example {shown}. Convert the column to cm first.",
        )
        threshold = (
            pl.when(pl.col(sex_col) == sex_male_value)
            .then(pl.lit(male_threshold))
            .when(pl.col(sex_col) == sex_female_value)
            .then(pl.lit(female_threshold))
        )
        return self._chain(
            pl.when(waist >= threshold)
            .then(pl.lit(flag_value))
            .otherwise(pl.lit(None))
            .alias(target)
        )

    # ------------------------------------------------------------------ #
    # 5. bmi_category_adult — WHO adult BMI class label                   #
    # ------------------------------------------------------------------ #

    def bmi_category_adult(
        self,
        target: str,
        *,
        bmi_col: str,
        labels: dict[str, float] | None = None,
    ) -> Self:
        """Categorise an adult BMI with the WHO cut-offs.

        Default classes: Underweight (< 18.5), Normal weight (18.5 to < 25.0),
        Overweight (25.0 to < 30.0), Obese (>= 30.0).  The BMI is compared at
        15 significant digits.  A null, NaN or infinite BMI gets null.  For a child, use ``peds.bmi_percentile_category``.

        Args:
            target: Name of the output column.
            bmi_col: Column containing the BMI value.
            labels: Optional ``{"label": upper_bound}`` dict, in increasing
                order, to override the default classes.  A BMI that is not
                below the last bound gets null.

        Returns:
            Self: The namespace with *target* appended.

        Raises:
            DerivationError: If the bounds of *labels* do not strictly ascend.

        References:
            WHO. Obesity: preventing and managing the global epidemic. WHO Technical
            Report Series 894 (2000): adult classes at 18.5, 25.0 and 30.0 kg/m2.
            admiral ``derive_vars_cat``: a missing value gets no class.
            ADR-0026: the adult rule lives in ``metabolic``. ADR-0025: the BMI is
            compared with the bounds at 15 significant digits, as ``nrind``, so a BMI
            of exactly 25.0 that is stored as 24.999999999999996 is Overweight.

        Examples:
            Categorise an adult BMI::

                adsl = (
                    dm_raw.adam.metabolic
                    .bmi_category_adult("BMICG", bmi_col="BMI")
                    .to_frame()
                )
        """
        thresholds = (
            list(labels.items())
            if labels is not None
            else [
                ("Underweight", 18.5),
                ("Normal weight", 25.0),
                ("Overweight", 30.0),
                ("Obese", float("inf")),
            ]
        )
        bounds = [upper for _, upper in thresholds]
        if any(lo >= hi for lo, hi in pairwise(bounds)):
            raise DerivationError(
                f"bmi_category_adult('{target}'): the label bounds {bounds} do not strictly "
                "ascend. Give the labels in increasing order of their upper bound."
            )
        # Compare at 15 significant digits: 64 kg / 1.6 m**2 is stored as 24.999999999999996.
        bmi = pl.col(bmi_col).cast(pl.Float64).fill_nan(None).round_sig_figs(15)
        chain = pl.when(bmi.is_null()).then(pl.lit(None, dtype=pl.String))
        for label, upper in thresholds:
            chain = chain.when(bmi < upper).then(pl.lit(label))
        return self._chain(chain.otherwise(pl.lit(None, dtype=pl.String)).alias(target))
