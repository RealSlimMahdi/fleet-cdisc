"""
ADaM Ophthalmology namespace extension (admiralophtha-inspired).

Accessed via ``df.adam.ophtha`` on any Polars DataFrame.

Key derivations, inspired by pharmaverse/admiralophtha (not ports; values can differ):
  - ``etdrs_to_logmar``   — ETDRS score → LogMAR (Beck et al. formula)
  - ``logmar_to_etdrs``   — LogMAR → ETDRS (inverse)
  - ``study_eye``         — SC FOCID code (OS/OD/OU) → LEFT/RIGHT/BILATERAL
  - ``affected_eye``      — derive AFEYE from laterality and study eye
  - ``bcva_criterion``    — flag records meeting a BCVA threshold criterion

Usage
-----
    import fleet  # triggers registration

    adbcva = (
        bcva_df.adam.ophtha
        .etdrs_to_logmar("LOGMAR", source="ETDRS")
        .study_eye("STUDYEYE", source="SCSTRESC")
        .bcva_criterion("BCVACR1FL", value_col="ETDRS", threshold=70,
                        direction="ge")
        .to_frame()
    )
"""

from __future__ import annotations

from typing import Self

import polars as pl

from fleet.adam._mixins import SharedADaMVerbsMixin
from fleet.adam.utils import read_number, sas_round
from fleet.core.exceptions import DerivationError


class OphthaNamespace(SharedADaMVerbsMixin):
    """
    Immutable pipeline builder for ADaM ophthalmology derivations.

    Inherits shared verbs from ``SharedADaMVerbsMixin``.
    """

    # ------------------------------------------------------------------ #
    # 1. etdrs_to_logmar — ETDRS score → LogMAR                          #
    # ------------------------------------------------------------------ #

    def etdrs_to_logmar(
        self,
        target: str,
        *,
        source: str,
        round_digits: int | None = None,
    ) -> Self:
        """Convert an ETDRS letter score to LogMAR units.

        Formula (Beck et al.): ``logMAR = -0.02 × ETDRS + 1.7``.

        Args:
            target: Name of the output column.
            source: Column containing the ETDRS letter score.
            round_digits: Decimal places to round to, half away from zero
                (SAS ``ROUND``). The default ``None`` keeps full precision
                (ADR-0025). A QC program that rounds compares with
                ``fleet compare --abs-tol`` (PROC COMPARE ``METHOD=ABSOLUTE CRITERION=``).

        Returns:
            Self: The namespace with *target* appended.

        Examples:
            Convert ETDRS to LogMAR::

                adbcva = (
                    bcva_raw.adam.ophtha
                    .etdrs_to_logmar("LOGMAR", source="ETDRS")
                    .to_frame()
                )

        References:
            Beck RW et al. A computerized method of visual acuity testing. Am J
            Ophthalmol. 2003;135(2):194-205. admiralophtha
            ``convert_etdrs_to_logmar`` (pharmaverse) applies the same formula.
        """
        score = read_number(source, self._lazy.collect_schema().get(source))
        expr = sas_round(-0.02 * score + 1.7, round_digits)
        return self._chain(expr.alias(target))

    # ------------------------------------------------------------------ #
    # 2. logmar_to_etdrs — LogMAR → ETDRS                                #
    # ------------------------------------------------------------------ #

    def logmar_to_etdrs(
        self,
        target: str,
        *,
        source: str,
        round_digits: int | None = None,
    ) -> Self:
        """Convert a LogMAR value back to ETDRS letter score.

        Inverse of the Beck formula: ``ETDRS = (1.7 - logMAR) / 0.02``,
        computed as ``85 - 50 * logMAR``.  The product is taken at 15
        significant digits, the precision of a stored decimal number, so a
        logMAR value with two decimals gives the exact letter score: logMAR
        1.60 gives 5, not 4.999999999999993.  This is not a rounding of the
        result: logMAR 0.123 still gives 78.85 (ADR-0025).

        Args:
            target: Name of the output column.
            source: Column containing the LogMAR value.
            round_digits: Decimal places to round to, half away from zero
                (SAS ``ROUND``). The default ``None`` keeps full precision
                (ADR-0025). A QC program that rounds compares with
                ``fleet compare --abs-tol`` (PROC COMPARE ``METHOD=ABSOLUTE CRITERION=``).

        Returns:
            Self: The namespace with *target* appended.

        Examples:
            Convert LogMAR back to ETDRS::

                adbcva = (
                    bcva_raw.adam.ophtha
                    .logmar_to_etdrs("ETDRS", source="LOGMAR")
                    .to_frame()
                )

        References:
            Beck RW et al. A computerized method of visual acuity testing. Am J
            Ophthalmol. 2003;135(2):194-205. admiralophtha
            ``convert_logmar_to_etdrs`` (pharmaverse) applies the same formula.
        """
        # (1.7 - x) / 0.02 is 4.999999999999993 for x = 1.6, and 85 - 50 * x is
        # 29.999999999999993 for x = 1.1.  The product at 15 digits is exact.
        logmar = read_number(source, self._lazy.collect_schema().get(source))
        letters = 85.0 - (50.0 * logmar).round_sig_figs(15)
        expr = sas_round(letters, round_digits)
        return self._chain(expr.alias(target))

    # ------------------------------------------------------------------ #
    # 3. study_eye — derive STUDYEYE from SC FOCID                       #
    # ------------------------------------------------------------------ #

    def study_eye(
        self,
        target: str,
        *,
        source: str,
    ) -> Self:
        """Map SC FOCID laterality codes to study eye labels.

        OS → LEFT, OD → RIGHT, OU → BILATERAL, other → null. The input is
        the SC records with ``SCTESTCD == "FOCID"``: the verb recodes every
        row, so filter SC first. Another SC test (ACOHORT) gives a null row,
        and a merge of that into ADSL gives two rows per subject.

        Args:
            target: Name of the output column.
            source: Column containing the FOCID code.

        Returns:
            Self: The namespace with *target* appended.

        Examples:
            Derive study eye from the SC FOCID records and merge it into ADSL::

                se = (
                    sc.filter(pl.col("SCTESTCD") == "FOCID")
                    .adam.ophtha
                    .study_eye("STUDYEYE", source="SCSTRESC")
                    .to_frame()
                )
                adsl = (
                    adsl.adam
                    .merge(se, on="USUBJID", keep=["STUDYEYE"], validate="m:1")
                    .to_frame()
                )

        References:
            Ophthalmic convention: OD = oculus dexter (right), OS = oculus sinister
            (left), OU = oculus uterque (both). CDISC SDTM controlled terminology for
            laterality uses LEFT, RIGHT and BILATERAL. admiralophtha
            ``derive_var_studyeye`` (pharmaverse) applies the same mapping.
        """
        return self._chain(
            pl.when(pl.col(source).str.to_uppercase() == "OS")
            .then(pl.lit("LEFT"))
            .when(pl.col(source).str.to_uppercase() == "OD")
            .then(pl.lit("RIGHT"))
            .when(pl.col(source).str.to_uppercase() == "OU")
            .then(pl.lit("BILATERAL"))
            .otherwise(pl.lit(None))
            .alias(target)
        )

    # ------------------------------------------------------------------ #
    # 4. affected_eye — derive AFEYE from laterality and study eye        #
    # ------------------------------------------------------------------ #

    def affected_eye(
        self,
        target: str,
        *,
        loc_col: str,
        lat_col: str,
        study_eye_col: str = "STUDYEYE",
        loc_values: list[str] | None = None,
    ) -> Self:
        """Derive Affected Eye (AFEYE) from laterality and study eye.

        Maps laterality/study-eye combinations to ``"Study Eye"``,
        ``"Fellow Eye"``, or ``"Both Eyes"``.

        Args:
            target: Name of the output column.
            loc_col: Column containing the anatomical location.
            lat_col: Column containing the laterality.
            study_eye_col: Study eye column (default ``"STUDYEYE"``).
            loc_values: Valid location values (default ``["EYE"]``).

        Returns:
            Self: The namespace with *target* appended.

        Examples:
            Derive AFEYE for AE records::

                adae = (
                    ae_raw.adam.ophtha
                    .affected_eye("AFEYE", loc_col="AELOC",
                                  lat_col="AELAT")
                    .to_frame()
                )

        References:
            admiralophtha ``derive_var_afeye`` (pharmaverse): the Study Eye, Fellow
            Eye and Both Eyes rule from laterality, location and study eye.
        """
        locs = [v.upper() for v in (loc_values or ["EYE"])]
        valid_lat = ["LEFT", "RIGHT", "BILATERAL"]

        seye_up = pl.col(study_eye_col).str.to_uppercase()
        lat_up = pl.col(lat_col).str.to_uppercase()
        loc_up = pl.col(loc_col).str.to_uppercase()

        return self._chain(
            pl.when(
                seye_up.is_in(["LEFT", "RIGHT", "BILATERAL"])
                & lat_up.eq(pl.lit("BILATERAL"))
                & loc_up.is_in(locs)
            )
            .then(pl.lit("Both Eyes"))
            .when(seye_up.eq(pl.lit("BILATERAL")) & lat_up.is_in(valid_lat) & loc_up.is_in(locs))
            .then(pl.lit("Study Eye"))
            .when(
                lat_up.eq(seye_up)
                & seye_up.is_in(["LEFT", "RIGHT", "BILATERAL"])
                & lat_up.is_in(valid_lat)
                & loc_up.is_in(locs)
            )
            .then(pl.lit("Study Eye"))
            .when(
                lat_up.ne(seye_up)
                & seye_up.is_in(["LEFT", "RIGHT", "BILATERAL"])
                & lat_up.is_in(valid_lat)
                & loc_up.is_in(locs)
            )
            .then(pl.lit("Fellow Eye"))
            .otherwise(pl.lit(None))
            .alias(target)
        )

    # ------------------------------------------------------------------ #
    # 5. bcva_criterion — flag records meeting a BCVA threshold           #
    # ------------------------------------------------------------------ #

    def bcva_criterion(
        self,
        target: str,
        *,
        value_col: str,
        threshold: float,
        direction: str = "ge",
        flag_value: str = "Y",
    ) -> Self:
        """Flag records meeting a BCVA criterion threshold.

        The score is compared with *threshold* at 15 significant digits, so a
        converted score of exactly 65 letters meets ``>= 65``.

        Args:
            target: Name of the output flag column.
            value_col: Column containing the BCVA score.
            threshold: Numeric threshold value.
            direction: Comparison — ``"ge"`` (≥), ``"gt"`` (>), ``"le"`` (≤),
                ``"lt"`` (<).
            flag_value: Value to assign (default ``"Y"``).

        Returns:
            Self: The namespace with *target* appended.

        Examples:
            Flag records with ETDRS >= 70::

                adbcva = (
                    bcva_raw.adam.ophtha
                    .bcva_criterion("BCVACR1FL", value_col="ETDRS",
                                    threshold=70, direction="ge")
                    .to_frame()
                )

        References:
            No standard fixes the threshold; the caller supplies it from the SAP
            (ADR-0009 keeps the verb as grandfathered). ADR-0025: the value is
            compared at 15 significant digits, as ``nrind`` and admiral ``signif()``.
        """
        direction = direction.lower()
        # NaN is a missing score, not one above every threshold.  The score is compared
        # at 15 significant digits: (1.7 - 0.40) / 0.02 is 64.99999999999999 letters.
        col = pl.col(value_col).cast(pl.Float64).fill_nan(None).round_sig_figs(15)
        if direction == "ge":
            cond = col >= threshold
        elif direction == "gt":
            cond = col > threshold
        elif direction == "le":
            cond = col <= threshold
        elif direction == "lt":
            cond = col < threshold
        else:
            raise DerivationError(f"direction must be one of ge/gt/le/lt, got '{direction}'.")

        return self._chain(
            pl.when(cond).then(pl.lit(flag_value)).otherwise(pl.lit(None)).alias(target)
        )
