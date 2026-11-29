"""
ADaM OCCDS namespace extension (one-row-per-event occurrence datasets).

Accessed via ``df.adam.occds`` on any Polars DataFrame.

Usage
-----
    import fleet  # triggers registration

    adae = (
        ae_sdtm.adam.occds
        .source("USUBJID")
        .source("AETERM")
        .treatment_emergent("TRTEMFL", start_date="ASTDT", end_date="AENDT",
                             trtsdt="TRTSDT", trtedt="TRTEDT", end_window=30)
        .seq("ASEQ", by=["USUBJID"])
        .flag("ANL01FL", criteria="max", value_col="AESEV",
              by=["USUBJID", "AEBODSYS"])
        .to_frame()
    )
"""

from __future__ import annotations

from typing import Self

import polars as pl

from fleet.adam._mixins import SharedADaMVerbsMixin
from fleet.core.dtc import date_part, to_day
from fleet.core.exceptions import DerivationError


@pl.api.register_lazyframe_namespace("occds")
class OCCDSNamespace(SharedADaMVerbsMixin):
    """
    Immutable pipeline builder for OCCDS (one-row-per-event) derivations.

    Covers occurrence datasets: ADAE, ADCM, ADMH, ADEX, etc.  Also
    registered as the ``occds`` LazyFrame namespace, so
    ``pl.scan_parquet(...).occds`` starts a fully lazy OCCDS pipeline.

    Inherits shared verbs from ``SharedADaMVerbsMixin``
    (assign, case_when, merge, source, derivation, whereclauses, ...)
    and adds OCCDS-specific verbs for event sequencing, worst-record
    flagging, and treatment-emergent classification.  Discover the full
    set with ``.verbs()``.
    """

    # ------------------------------------------------------------------ #
    # OCCDS-specific verbs                                                 #
    # ------------------------------------------------------------------ #

    def treatment_emergent(
        self,
        target: str = "TRTEMFL",
        *,
        start_date: str,
        end_date: str | None,
        trtsdt: str,
        trtedt: str | None = None,
        end_window: int | None = None,
        offset_days: int = 0,
    ) -> Self:
        """Set *target* to ``"Y"`` for treatment-emergent events, as admiral ``derive_var_trtemfl``.

        The cases are taken in this order; the first that applies decides:

        1. *trtsdt* missing: null (the subject is not treated).
        2. *end_date* before *trtsdt*: null (the event ended before treatment).
        3. *start_date* missing: ``"Y"`` (a missing start cannot show the
           event began before treatment).
        4. *start_date* on or after *trtsdt* (+ *offset_days*), and, when
           *end_window* is given, on or before *trtedt* + *end_window* days,
           with a missing *trtedt* read as still on treatment: ``"Y"``.
        5. Otherwise: null.

        ``--DTC`` text is read by its date portion.  A text value with no
        complete date (``2023-06``, ``10JAN2024``) raises: a partial start
        is not a missing start (case 3).  Impute it first, as the admiral
        ADAE template does: ``.date("ASTDT", source="AESTDTC",
        min_date="TRTSDT")`` (first day, not before TRTSDT) and
        ``.date("AENDT", source="AEENDTC", impute="last")``.  Pass
        ``end_date=None`` when the data hold no event end date; the SAP
        decides the window.

        When *start_date* and *trtsdt* are both date-times (``ASTDTM``,
        ``TRTSDTM``), case 4 compares the times: an event at 07:00 on the
        first dose day, with the dose at 08:00, gets null.  With a date or a
        text on one side, the days are compared.  Cases 1 to 3 and the end
        window stay at date level.

        Args:
            target: Name of the output flag column (default ``"TRTEMFL"``).
            start_date: Event start date column (``ASTDT``).
            end_date: Event end date column (``AENDT``), or ``None``.
            trtsdt: Treatment start date column.
            trtedt: Treatment end date column; given with *end_window*.
            end_window: Days after *trtedt* in which an event still counts;
                given with *trtedt*.  ``0`` stops at the last dose date.
            offset_days: Days added to *trtsdt* before the start-date
                comparison of case 4 (a Fleet extension; admiral has none).

        Returns:
            Self: The namespace with *target* appended.

        Raises:
            DerivationError: When only one of *trtedt* and *end_window* is
                given, *end_window* is negative, or a text date column holds
                a value with no complete date.

        References:
            admiral ``derive_var_trtemfl`` (pharmaverse), Details; the admiral
            ADAE template imputes ASTDT with ``min_dates = exprs(TRTSDT)``.
            CDISC gives no rule for missing dates; check the SAP. ADR-0012,
            ADR-0022 (date-time inputs).

        Examples:
            TEAE up to 30 days after the last dose::

                adae = (
                    ae_raw.adam.occds
                    .treatment_emergent("TRTEMFL", start_date="ASTDT", end_date="AENDT",
                                        trtsdt="TRTSDT", trtedt="TRTEDT", end_window=30)
                    .to_frame()
                )
        """
        if (trtedt is None) != (end_window is None):
            raise DerivationError(
                f"treatment_emergent('{target}'): give trtedt= and end_window= together "
                "(admiral end_window). end_window=0 stops at the last dose date; without "
                "both, an event after the last dose still counts."
            )
        if end_window is not None and end_window < 0:
            raise DerivationError(
                f"treatment_emergent('{target}'): end_window={end_window} must be 0 or more days."
            )
        schema = self._lazy.collect_schema()
        self._refuse_partial_dates(
            f"treatment_emergent('{target}')",
            [c for c in (start_date, end_date, trtsdt, trtedt) if c is not None],
        )

        def day(name: str) -> pl.Expr:
            return to_day(pl.col(name), schema.get(name), verb="treatment_emergent").cast(pl.Date)

        start, trt_start = day(start_date), day(trtsdt)
        # Two date-times: the time decides on the first dose day (ADR-0022).
        timed = all(isinstance(schema.get(c), pl.Datetime) for c in (start_date, trtsdt))
        start_cmp, trt_cmp = (pl.col(start_date), pl.col(trtsdt)) if timed else (start, trt_start)
        ref = trt_cmp + pl.duration(days=offset_days) if offset_days else trt_cmp
        in_window = start_cmp >= ref
        if trtedt is not None:
            last = day(trtedt) + pl.duration(days=end_window)
            in_window = in_window & (last.is_null() | (start <= last))
        ended_before = day(end_date) < trt_start if end_date is not None else pl.lit(False)
        flag = (
            pl.when(trt_start.is_null())
            .then(None)
            .when(ended_before.fill_null(False))
            .then(None)
            .when(start.is_null())
            .then(pl.lit("Y"))
            .when(in_window)
            .then(pl.lit("Y"))
            .otherwise(None)
        )
        return self._chain(flag.cast(pl.String).alias(target))

    def _refuse_partial_dates(self, verb: str, columns: list[str]) -> None:
        """Raise when a text date column holds a value with no complete date.

        A partial (``2023-06``) or unreadable (``10JAN2024``) value would
        read as a missing date and change the flag with no message.  Only the
        text columns are read, once, at the verb call.
        """
        schema = self._lazy.collect_schema()
        texts = [c for c in dict.fromkeys(columns) if schema.get(c) == pl.String]
        if not texts:
            return

        def problem(name: str) -> pl.Expr:
            col = pl.col(name)
            return (col.str.strip_chars().fill_null("") != "") & date_part(col).is_null()

        probe = (
            self._lazy.select(
                *(problem(c).sum().alias(f"n{i}") for i, c in enumerate(texts)),
                *(
                    pl.col(c)
                    .filter(problem(c))
                    .unique(maintain_order=True)
                    .head(5)
                    .implode()
                    .alias(f"v{i}")
                    for i, c in enumerate(texts)
                ),
            )
            .collect()
            .row(0, named=True)
        )
        bad = [
            f"{probe[f'n{i}']} value(s) of {c}, e.g. {probe[f'v{i}']}"
            for i, c in enumerate(texts)
            if probe[f"n{i}"]
        ]
        if bad:
            raise DerivationError(
                f"{verb}: {'; '.join(bad)} have no complete date. A partial date is not a "
                "missing date. Impute it first and pass the result: "
                '.date("ASTDT", source="AESTDTC", min_date="TRTSDT") for a start (first '
                'day, not before TRTSDT), .date("AENDT", source="AEENDTC", impute="last") '
                "for an end."
            )

    def onset_recovery(
        self,
        target: str,
        *,
        start_date: str,
        end_date: str,
        ref_date: str,
    ) -> Self:
        """Flag events that started on/after the reference date and have recovered.

        Sets *target* to ``"Y"`` when *start_date* >= *ref_date* and
        *end_date* is not missing.  A blank text end date (``""`` or
        spaces) is missing, as in SAS.  ``--DTC`` text is read by its date
        portion (a partial or blank start gives no flag); a number raises.

        Args:
            target: Name of the output flag column.
            start_date: Event start date column.
            end_date: Event end date column.
            ref_date: Reference date column (e.g. ``"TRTSDT"``).

        Returns:
            Self: The namespace with *target* appended.

        Examples:
            Derive recovery flag for adverse events::

                adae = (
                    ae_raw.adam.occds
                    .onset_recovery("RCVRYFL", start_date="AESTDTC",
                                    end_date="AEENDTC", ref_date="TRTSDT")
                    .to_frame()
                )
        """
        schema = self._lazy.collect_schema()

        def day(name: str) -> pl.Expr:
            return to_day(pl.col(name), schema.get(name), verb="onset_recovery").cast(pl.Date)

        has_end = pl.col(end_date).cast(pl.String).str.strip_chars().fill_null("") != ""
        cond = (day(start_date) >= day(ref_date)) & has_end
        return self._chain(pl.when(cond).then(pl.lit("Y")).otherwise(pl.lit(None)).alias(target))
