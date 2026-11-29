"""
ADaM ADSL namespace extension (one-row-per-subject datasets).

Accessed via ``df.adam.adsl`` on any Polars DataFrame.

Usage
-----
    import fleet  # triggers registration

    adsl = (
        dm_sdtm.adam.adsl
        .source("USUBJID")
        .assign("STUDYID", value="MYSTUDY01")
        .first_date("AESTDT", from_dataset=ae_sdtm, date_col="AESTDTC",
                    where='pl.col("AESER") == "Y"')
        .duration("TRTDURD", start="TRTSDT", end="TRTEDT")
        .count_events("NUMAE",  from_dataset=ae_sdtm)
        .flag("SAFFL",   criteria='pl.col("TRTSDT").is_not_null()', false_value="N")
        .flag("PPROTFL", criteria='pl.col("COMPLFL") == "Y"', false_value="N")
        .to_frame()
    )
"""

from __future__ import annotations

import difflib
import warnings
from typing import Any, Literal, Self

import polars as pl

from fleet.adam._mixins import SharedADaMVerbsMixin
from fleet.core.dtc import to_day
from fleet.core.exceptions import DerivationError, VerbUsageError
from fleet.core.joins import name_hints, require_columns


@pl.api.register_lazyframe_namespace("adsl")
class ADSLNamespace(SharedADaMVerbsMixin):
    """
    Immutable pipeline builder for ADSL (one-row-per-subject) derivations.

    Also registered as the ``adsl`` LazyFrame namespace, so
    ``pl.scan_parquet(...).adsl`` starts a fully lazy ADSL pipeline.

    Inherits shared verbs from ``SharedADaMVerbsMixin``
    (assign, case_when, merge, source, derivation, whereclauses, ...)
    and adds ADSL-specific verbs that pull summary statistics from
    event-level datasets (AE, CM, MH, EX…).  Discover the full set with
    ``.verbs()``.
    """

    def __init__(self, df: pl.DataFrame | pl.LazyFrame) -> None:
        super().__init__(df)
        self._domain = "ADSL"

    # ------------------------------------------------------------------ #
    # ADSL-specific verbs.                                                 #
    # first_date / last_date / count_events moved to                       #
    # SharedADaMVerbsMixin so the spec path (from_spec) can dispatch them. #
    # ------------------------------------------------------------------ #

    # ------------------------------------------------------------------ #
    # ADSL: merge — one record per subject                                #
    # ------------------------------------------------------------------ #

    def merge(
        self,
        dataset: pl.DataFrame | pl.LazyFrame | None = None,
        *,
        on: str | list[str] | None = None,
        how: str = "left",
        keep: list[str] | None = None,
        where: str | pl.Expr | None = None,
        validate: Literal["m:1", "1:m", "1:1"] | None = None,
    ) -> Self:
        """Join *dataset* into the ADSL pipeline; a repeated key in *dataset* raises.

        The shared ``merge``, with one more rule.  ADSL holds one record
        per subject, so each *on* key must occur one time in *dataset*
        (after *where*).  A DS frame with two records for subject S1 would
        give two ADSL records for S1, and each subject count (N) would be
        too high.  The check runs at ``to_frame()`` and names the repeated
        keys, as ``merge_adsl`` does for a repeated subject in ADSL.
        Filter *dataset* to one record per key with *where*, or select
        one record first.

        ``how="semi"`` and ``how="anti"`` add no record, so they are not
        checked.

        Args:
            dataset: The ``pl.DataFrame`` / ``pl.LazyFrame`` to merge in.
            on: Key column name(s) for the join.
            how: Join strategy (default ``"left"``): ``"left"``,
                ``"inner"``, ``"full"``, ``"right"``, ``"semi"`` or ``"anti"``.
            keep: Optional columns of *dataset* to bring in, besides the
                *on* key(s).
            where: Optional filter applied to *dataset* before the join.
            validate: ``None`` and ``"m:1"`` check *dataset* only.
                ``"1:1"`` and ``"1:m"`` also check that each key occurs
                one time in the pipeline.

        Returns:
            Self: The namespace continuing from the joined plan.

        Raises:
            VerbUsageError: As the shared ``merge``.
            DerivationError: As the shared ``merge``.  At ``to_frame()``,
                when a key occurs more than one time in *dataset*.

        References:
            ADaMIG 1.3 section 3.2: ADSL holds one record per subject.
            ADR-0032 (docs/adr/0032-merge-reads-as-sas-merge-and-stops-on-a-clash.md).

        Examples:
            Merge the end-of-study record of DS, one per subject::

                adsl = (
                    dm.adam.adsl
                    .merge(
                        ds,
                        on="USUBJID",
                        keep=["DSDECOD"],
                        where='pl.col("DSCAT") == "DISPOSITION EVENT"',
                    )
                    .to_frame()
                )
        """
        if how not in ("semi", "anti"):
            validate = "1:1" if validate in ("1:1", "1:m") else "m:1"
        return self._merge_impl(
            dataset,
            on=on,
            how=how,
            keep=keep,
            where=where,
            validate=validate,
            verb="merge",
            note=(
                "ADSL holds one record per subject (ADaMIG 1.3 section 3.2): filter the "
                "right frame to one record per key with where=, or select one record first."
            ),
        )

    # ------------------------------------------------------------------ #
    # ADSL: age_years — unit-aware age conversion                         #
    # ------------------------------------------------------------------ #

    def age_years(
        self,
        target: str = "AAGE",
        *,
        age_col: str = "AGE",
        age_unit_col: str = "AGEU",
        round_digits: int | None = None,
    ) -> Self:
        """Convert age to years, handling common unit strings.

        Recognises *AGEU* values: ``YEARS``, ``MONTHS``, ``WEEKS``, ``DAYS``,
        ``HOURS`` (case-insensitive).  An unknown unit, or an age with no
        unit, produces null and a warning with the count.  The value keeps
        full precision (AGE 7 MONTHS gives 0.5833...).

        Args:
            target: Name of the output column (default ``"AAGE"``).
            age_col: Source age column.
            age_unit_col: Column containing the age unit string.
            round_digits: Decimal places, rounded as SAS ``ROUND`` (half away
                from zero).  Default ``None``: no rounding.

        Returns:
            Self: The namespace with *target* appended.

        References:
            admiral ``compute_age_years`` (pharmaverse): full precision; one year is
            12 months, 365.25/7 weeks, 365.25 days or 8766 hours. CDISC CT
            C66781 (AGEU). ADR-0025: a derived value is rounded only when the
            call says so. ADR-0048: the week and hour divisors.

        Examples:
            Derive age in years from DM variables::

                adsl = (
                    dm_raw.adam.adsl
                    .age_years("AAGE", age_col="AGE", age_unit_col="AGEU")
                    .to_frame()
                )
        """
        from fleet.adam.utils import age_in_years as _age_in_years_expr

        if age_unit_col in self._lazy.collect_schema().names():
            unit = pl.col(age_unit_col).cast(pl.String).str.to_uppercase()
            known = ["YEARS", "MONTHS", "WEEKS", "DAYS", "HOURS"]
            # A missing unit with an age is counted too: its AAGE is null as well.
            unusable = (unit.is_not_null() & ~unit.is_in(known)) | (
                unit.is_null() & pl.col(age_col).is_not_null()
            )
            bad = (
                self._lazy.filter(unusable)
                .select(pl.col(age_unit_col).cast(pl.String))
                .collect()
                .get_column(age_unit_col)
            )
            if bad.len():
                warnings.warn(
                    f"age_years(): {bad.len()} row(s) have an {age_unit_col} that is missing "
                    f"or is not {', '.join(known)} (for example {bad.unique(maintain_order=True).head(3).to_list()}); "
                    f"{target} is null on them.",
                    UserWarning,
                    stacklevel=2,
                )
        return self._chain(
            _age_in_years_expr(
                age_col=age_col,
                age_unit_col=age_unit_col,
                target=target,
                round_digits=round_digits,
            )
        )

    # ------------------------------------------------------------------ #
    # ADSL: age_from_dates — date-based age calculation                   #
    # ------------------------------------------------------------------ #

    def age_from_dates(
        self,
        target: str = "AAGE",
        *,
        birth_date: str = "BRTHDT",
        reference_date: str = "TRTSDT",
        unit: Literal["years", "decimal"] = "years",
        round_digits: int | None = None,
    ) -> Self:
        """Compute age from two date columns, in completed years by default.

        ``unit="years"`` gives whole completed years (Int64): the year
        difference, minus 1 when the birthday of the reference year is not
        yet reached.  A subject born 1956-06-01 is 64 on 2021-05-31.  A 29
        February birthday is reached on 1 March in a non-leap year.
        ``unit="decimal"`` gives days / 365.25 at full precision.  Null when
        either date is missing.

        A reference date before the birth date is a data error.  It gives
        a negative age and one warning at ``to_frame()``.  ``unit="years"``
        then counts the completed years of the span and keeps the sign, as
        admiral: BRTHDT 2001-03-01 and TRTSDT 2000-02-29 give -1 (SAS
        ``FLOOR(YRDIF(...))`` gives -2).

        Args:
            target: Name of the output column (default ``"AAGE"``).
            birth_date: Date-of-birth column (``pl.Date``).
            reference_date: Reference date column (``pl.Date``).
            unit: ``"years"`` (default) or ``"decimal"``.
            round_digits: Decimal places for ``unit="decimal"``, rounded as
                SAS ``ROUND``.  Default ``None``: no rounding.

        Returns:
            Self: The namespace with *target* appended.

        Raises:
            VerbUsageError: When *round_digits* is given with
                ``unit="years"``, or *unit* is unknown.

        References:
            admiral ``derive_vars_aage`` (pharmaverse) and SAS
            ``FLOOR(YRDIF(BRTHDT, TRTSDT, 'AGE'))``: completed years. ICH E7 and
            E11 age bands use completed years. For a reference date before
            birth the two differ, and the verb follows admiral. ADR-0025.

        Examples:
            Derive age from birth and randomisation dates::

                adsl = (
                    dm_raw.adam.adsl
                    .age_from_dates("AAGE", birth_date="BRTHDT",
                                    reference_date="RANDDT")
                    .to_frame()
                )
        """
        from fleet.adam.utils import age_between

        schema = self._lazy.collect_schema()
        reference, birth = (
            to_day(pl.col(c), schema.get(c), verb="age_from_dates").cast(pl.Date)
            for c in (reference_date, birth_date)
        )
        expr = age_between(
            birth, reference, unit=unit, round_digits=round_digits, verb="age_from_dates"
        )
        return self._chain(expr.alias(target))

    # ------------------------------------------------------------------ #
    # ADSL: derive_period — Subperiod / Phase variables                   #
    # ------------------------------------------------------------------ #

    def derive_period(
        self,
        *,
        periods: list[dict[str, Any]],
    ) -> Self:
        """Create standard Subperiod / Phase variables.

        Generates ``AP{nn}SDT``, ``AP{nn}EDT``, and optionally
        ``TRT{nn:02d}P`` columns for each period.  Each entry is checked
        at the call, so a typing error in a key (``"treatmnt"``) stops
        and does not leave ``TRT01P`` out with no message.

        Args:
            periods: List of dicts each with ``"number"`` (a whole number
                from 1 to 99, one time per period), ``"start"`` and
                ``"end"`` (``pl.Date`` columns), and optionally
                ``"treatment"`` (a column name) or ``"treatment_value"``
                (a literal).  No other key is accepted.

        Returns:
            Self: The namespace with period columns appended.

        Raises:
            VerbUsageError: If *periods* is not a list of dictionaries.
            DerivationError: If an entry has an unknown key (with a
                did-you-mean suggestion) or no ``"number"``, ``"start"``
                or ``"end"`` key; if ``"number"`` is not a whole number
                from 1 to 99 or is given two times; if a ``"start"`` or
                ``"end"`` column is absent or is not a date.
            DerivationError: If a ``"treatment"`` column is not in the
                pipeline (with a did-you-mean suggestion), or a period
                gives both ``"treatment"`` and ``"treatment_value"``.

        References:
            ADaMIG 1.3 section 3.2 (ADSL variables): ``APxxSDT``,
            ``APxxEDT`` and ``TRTxxP``, with xx from 01 to 99.

        Examples:
            Define two treatment periods::

                adsl = (
                    dm_raw.adam.adsl
                    .derive_period(
                        periods=[
                            {"number": 1, "start": "AP01SDT",
                             "end": "AP01EDT", "treatment": "TRT01P"},
                            {"number": 2, "start": "AP02SDT",
                             "end": "AP02EDT", "treatment": "TRT02P"},
                        ],
                    )
                    .to_frame()
                )
        """
        call = "derive_period()"
        valid = ("number", "start", "end", "treatment", "treatment_value")
        if not isinstance(periods, list) or not all(isinstance(p, dict) for p in periods):
            raise VerbUsageError(
                f"{call}: periods must be a list of dictionaries, one per period, for example "
                "[{'number': 1, 'start': 'TR01SDT', 'end': 'TR01EDT'}]."
            )
        exprs: list[pl.Expr] = []
        schema = self._lazy.collect_schema()
        names = schema.names()
        seen: set[int] = set()
        for period in periods:
            unknown = sorted(str(key) for key in set(period) - set(valid))
            if unknown:
                raise DerivationError(
                    f"{call}: unknown key(s) {name_hints(unknown, valid)}. "
                    f"Valid keys: {list(valid)}."
                )
            missing = [key for key in ("number", "start", "end") if key not in period]
            if missing:
                raise DerivationError(
                    f"{call}: a period entry has no {missing} key. Each entry needs 'number', "
                    "'start' and 'end'."
                )
            n = period["number"]
            if isinstance(n, bool) or not isinstance(n, int) or not 1 <= n <= 99:
                raise DerivationError(
                    f"{call}: number={n!r} must be a whole number from 1 to 99 "
                    "(ADaMIG 1.3: APxxSDT, with xx from 01 to 99)."
                )
            if n in seen:
                raise DerivationError(f"{call}: period {n} is given two times.")
            seen.add(n)
            prefix = f"AP{n:02d}"
            sdt_col = period["start"]
            edt_col = period["end"]
            for key, col, suffix in (("start", sdt_col, "SDT"), ("end", edt_col, "EDT")):
                require_columns(f"{call}: period {n} {key}", [col], names, where="the pipeline")
                if schema[col] != pl.Date:
                    raise DerivationError(
                        f"{call}: period {n} {key} column {col!r} is {schema[col]}, but "
                        f"{prefix}{suffix} needs a date column. Derive it with .date() first."
                    )

            exprs.append(pl.col(sdt_col).alias(f"{prefix}SDT"))
            exprs.append(pl.col(edt_col).alias(f"{prefix}EDT"))

            trt = period.get("treatment")
            trt_value = period.get("treatment_value")
            trt_target = f"TRT{n:02d}P"
            if trt is not None and trt_value is not None:
                raise DerivationError(
                    f"derive_period(): period {n} gives both 'treatment' and "
                    "'treatment_value'. Give a column or a literal, not both."
                )
            if trt is not None:
                if trt not in names:
                    close = difflib.get_close_matches(str(trt), names, n=1)
                    raise DerivationError(
                        f"derive_period(): period {n} treatment column {trt!r} not found."
                        + (f" Did you mean {close[0]!r}?" if close else "")
                        + " For a literal value, use 'treatment_value'."
                    )
                exprs.append(pl.col(trt).alias(trt_target))
            elif trt_value is not None:
                exprs.append(pl.lit(trt_value).alias(trt_target))

        return self._chain(*exprs)
