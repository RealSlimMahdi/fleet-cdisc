"""
SDTM Polars namespace extension.

Registers ``df.sdtm`` on every Polars DataFrame and ``lf.sdtm`` on every
LazyFrame (``pl.scan_parquet(...).sdtm`` chains fully lazily).

Usage
-----
    import fleet  # triggers registration

    result = (
        raw_df.sdtm
        .assign("USUBJID", source="patient_number")
        .assign("SEX", source="sex", ct=SEX)
        .date("BRTHDTC", source="birth_date")
        .assign("DOMAIN", value="DM")
        .to_frame()
    )

    # Or spec-driven:
    result = raw_df.sdtm.from_spec("examples/cdiscpilot01/sdtm/define.yaml", dataset="DM").to_frame()

Discover every available verb programmatically with ``df.sdtm.verbs()``.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Self

import polars as pl

from fleet.core._flag_mixin import FlagCriterionMixin
from fleet.core._pin_mixin import PinMixin
from fleet.core._verb_mixin import SharedVerbsMixin
from fleet.core.define_spec import load_define_spec
from fleet.core.dtc import (
    clock_part,
    date_part,
    datetime_part,
    refuse_number,
    time_groups,
    to_day,
    warn_on_collect,
)
from fleet.core.exceptions import DerivationError
from fleet.core.lineage import adopt_lineage
from fleet.sdtm._tdd_mixin import TrialDesignMixin
from fleet.sdtm.models import NSVMeta
from fleet.sdtm.utils import (
    TIME_LITERAL,
    bad_time,
    dtc_text,
    dtc_with_time,
    guessed_values,
    parse_expression,
    to_char,
)

_SUPP_COLUMNS = (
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
)


_QNAM = re.compile(r"^[A-Z_][A-Z0-9_]{0,7}$")


def _check_supp_meta(meta: list[NSVMeta]) -> None:
    """Raise on a QNAM or QLABEL that breaks the SDTMIG 3.4 SUPPQUAL limits."""
    for m in meta:
        if not _QNAM.match(m.target):
            raise DerivationError(
                f"export_supp(): QNAM '{m.target}' is not valid. A QNAM has at most 8 "
                "characters: upper-case letters, digits and underscores, and no digit first "
                "(SDTMIG 3.4 section 8.4). Rename the column."
            )
        if not 1 <= len(m.label) <= 40:
            raise DerivationError(
                f"export_supp(): QLABEL of {m.target} has {len(m.label)} characters. A QLABEL "
                "has 1 to 40 characters (SDTMIG 3.4 section 8.4): give label=."
            )


def _check_supp_keys(supp: pl.DataFrame, idvar: str | None) -> pl.DataFrame:
    """Return *supp* with one record for each key; raise when a key repeats.

    An IDVAR other than ``--SEQ`` (``--GRPID``) names a group of parent
    records, so the records of one group with the same QVAL are one SUPP
    record.  Two values for one key, or a ``--SEQ`` that repeats, raise
    (SDTMIG 3.4 section 8.4).
    """
    from fleet.core.joins import repeated_keys

    keys = ["STUDYID", "USUBJID", "IDVARVAL", "QNAM"]
    grouped = idvar is not None and not idvar.endswith("SEQ")
    if grouped:
        supp = supp.unique(subset=[*keys, "QVAL"], keep="first", maintain_order=True)
    labels = repeated_keys(supp, keys)
    if labels:
        parent = f"USUBJID and {idvar}" if idvar else "USUBJID"
        differ = ", with a different value" if grouped else ""
        raise DerivationError(
            f"export_supp(): {len(labels)} SUPPQUAL key(s) have more than one record "
            f"({'; '.join(labels[:5])}). The key STUDYID, RDOMAIN, USUBJID, IDVAR, IDVARVAL, "
            f"QNAM is unique (SDTMIG 3.4 section 8.4): two parent records share {parent}"
            f"{differ}."
        )
    return supp


@pl.api.register_dataframe_namespace("sdtm")
@pl.api.register_lazyframe_namespace("sdtm")
class SDTMNamespace(SharedVerbsMixin, PinMixin, FlagCriterionMixin, TrialDesignMixin):
    """
    Immutable pipeline builder for SDTM derivations.

    Each verb adds one step to the plan of one LazyFrame; `to_frame()`
    collects the plan once.  Accepts both ``pl.DataFrame``
    and ``pl.LazyFrame`` inputs, so scanned sources stay lazy end-to-end.
    """

    # -- SharedVerbsMixin configuration --
    _STUDY_DAY_REF_COL: str = "RFSTDTC"
    _STUDY_DAY_REF_PIN: str = "DM"
    _SEQ_DEFAULT_GROUPS: list[str] = ["STUDYID", "USUBJID"]

    _FK_RULES: dict[str, dict[str, str]] = {
        "USUBJID": {"pin": "DM", "ref_col": "USUBJID"},
        # TV holds planned visits only, so an unscheduled visit is never an error.
        "VISITNUM": {
            "pin": "TV",
            "ref_col": "VISITNUM",
            "max_severity": "warn",
            "note": "TV holds planned visits only",
        },
        "VISIT": {
            "pin": "TV",
            "ref_col": "VISIT",
            "max_severity": "warn",
            "note": "TV holds planned visits only",
        },
        "EPOCH": {"pin": "TA", "ref_col": "EPOCH"},
        "ETCD": {"pin": "TE", "ref_col": "ETCD", "allow": "UNPLAN"},
    }

    def __init__(self, df: pl.DataFrame | pl.LazyFrame) -> None:
        self._lazy = df.lazy()
        self._root_lazy = self._lazy  # the start of the chain, for to_spec_yaml()
        self._nsv_meta: list[NSVMeta] = []
        self._domain: str | None = None
        self._pinned: dict[str, tuple[pl.DataFrame, list[str]]] = {}
        self._pin_lineage: list = []
        self._pending_fk_checks: list[tuple[str, str, str, str]] = []
        adopt_lineage(self, df)  # a frame of to_frame() carries its lineage (ADR-0079)

    # ------------------------------------------------------------------ #
    # assign / case_when are inherited from SharedVerbsMixin.             #
    # ------------------------------------------------------------------ #

    # ------------------------------------------------------------------ #
    # 3. date — unified date verb                                          #
    # ------------------------------------------------------------------ #

    def date(
        self,
        target: str,
        *,
        source: str | None = None,
        value: str | None = None,
        output: str | None = None,
        time: str | None = None,
        impute: str = "first",
        impute_time: str | None = None,
        highest: str | None = None,
        flag: bool | str = True,
        min_date: str | None = None,
        max_date: str | None = None,
        format: str | None = None,
    ) -> Self:
        """Parse, convert, impute, and flag a date or datetime column.

        For a DT or DTM target, a partial date is imputed to the first day
        or month by default (ADR-0021).  Give ``highest="n"`` for no
        imputation, as the admiral ``derive_vars_dt`` default.

        Dispatches behavior based on the CDISC suffix of *target* (DTC, DT,
        DTM) or an explicit *output* override.

        For DTC targets: converts raw text to ISO 8601 and never guesses.
        A number raises, as for DT and DTM targets: a SAS date 5000 is not
        the year 5000.  A ``pl.Date`` source writes ``YYYY-MM-DD`` and a
        ``pl.Datetime`` source writes ``YYYY-MM-DDThh:mm:ss``, as SAS
        ``E8601DA.`` and ``E8601DT.`` do (ADR-0059), with a fraction of a
        second only when it is not zero (ADR-0060).
        A valid ISO 8601 value stays as it is, partial dates included
        (SDTMIG 3.4 section 4.4).  ``YYYYMMDD``, ``DD-MON-YYYY``,
        ``DD MON YYYY`` and ``DDMONYYYY`` convert with no *format*.  A slash
        date or a two-digit year raises until *format* names the layout.
        Any other value becomes null, with one warning at collect that
        gives the count and the first values.  With *time*, a blank time
        leaves the date alone, a partial date takes a hyphen for each
        missing component (``2021-03--T08:30``), and a time with no date
        gives ``-----T08:30`` (SDTMIG 3.4 section 4.4.2).  Imputation
        parameters are ignored.

        For DT/DTM targets: delegates to the imputation engine that
        ``.adam.date()`` uses, so both give the same result.  A
        ``pl.Date`` or ``pl.Datetime`` source is read as its ISO 8601 text;
        a number raises, because Fleet does not guess its origin.  With
        *time*, the date and the time first become one ``--DTC`` value
        (``2021-03--T08:30`` for a partial date), which then takes the
        imputation and *highest* (ADR-0045).

        Args:
            target: Name of the output column.
            source: Column name to read values from.  Mutually exclusive
                with *value*.
            value: Literal date value to broadcast.  Mutually exclusive
                with *source*.
            output: Explicit output type: ``"dtc"``, ``"dt"``, or ``"dtm"``.
            time: Time column or literal to combine with date (DTM/DTC).
                On a DTM target, a literal is an imputed time: a record
                with no collected time gets the *TMF* flag ``H``.
            impute: Imputation strategy (DT/DTM only).
            impute_time: Time-part imputation override (DTM only):
                ``"first"``, ``"mid"``, ``"last"``, an ``hh:mm:ss`` literal
                (``hh:mm`` and a ``T`` in front, ``T12:00:00``, are
                accepted), or the name of a ``pl.Time`` column.
            highest: Imputation ceiling, as admiral ``highest_imputation``:
                ``"n"``, ``"D"`` or ``"M"``, and on a DTM target also
                ``"h"``, ``"m"`` and ``"s"``.  ``"Y"`` raises.
            flag: DTF/TMF flag control.
            min_date: Lower bound for an imputed date.  Applies only when
                the bound is inside the possible range of the partial value;
                a complete date never changes.  DT targets only.  A value
                of a bound column that is not a complete date (``2024-01``)
                gives no bound for its record, and one warning at collect.
            max_date: Upper bound for an imputed date, with the same rule.
            format: ``strptime`` layout of the raw text (DTC only), e.g.
                ``"%m/%d/%Y"``.  Use ``%y`` for a two-digit year: it reads
                00-69 as 20xx and 70-99 as 19xx.

        Returns:
            SDTMNamespace: The namespace with *target* appended; call
                ``.to_frame()`` to materialise.

        References:
            SDTMIG 3.4 section 4.4; admiral 1.4.1 ``derive_vars_dt`` and
            ``derive_vars_dtm``; ADR-0021; ADR-0022; ADR-0045; ADR-0059.

        Examples:
            Parse raw date to ISO 8601 DTC::

                ae = (
                    raw_df.sdtm
                    .date("AESTDTC", source="ae_start_date")
                    .to_frame()
                )

            Custom input format::

                ae = (
                    raw_df.sdtm
                    .date("AEENDTC", source="ae_end_date",
                          format="%d/%m/%Y")
                    .to_frame()
                )
        """
        from fleet.adam.utils import (
            _resolve_output_type,
            bound_day,
            dtm_source_text,
            impute_and_flag,
            literal_time_rows,
            source_text,
        )

        # Validate source / value mutual exclusivity
        if source is not None and value is not None:
            raise DerivationError("Cannot specify both source= and value=. Choose one.")
        if source is None and value is None:
            raise DerivationError("Must specify either source= or value=.")

        output_type = _resolve_output_type(target, output)

        # value= path
        if value is not None:
            if flag is True:
                flag = False
            exprs = impute_and_flag(None, target, value=value, output_type=output_type, flag=flag)
            return self._chain(*exprs, verb="date")

        # source= path
        assert source is not None
        self._require_columns(f"date('{target}')", [source])

        if output_type == "dtc":
            return self._dtc(target, source, time=time, format=format)

        # DT/DTM: delegate to imputation engine
        if time is not None and output_type != "dtm":
            raise DerivationError(
                f"time= parameter is only valid for DTM targets, "
                f"but target '{target}' resolves to output='{output_type}'."
            )
        schema = self._lazy.collect_schema()
        if time is not None:
            src = dtm_source_text(
                schema, source=source, target=target, time=time, input_format=format
            )
        else:
            src = source_text(source, schema.get(source), verb=f"date('{target}')")
        stamped = literal_time_rows(schema, source=source, time=time, verb=f"date('{target}')")

        def engine(text: pl.Expr) -> list[pl.Expr]:
            return impute_and_flag(
                text,
                target,
                output_type=output_type,
                impute=impute,
                impute_time=impute_time,
                highest=highest,
                min_date=bound_day(min_date, schema, verb=f"date('{target}', min_date=)"),
                max_date=bound_day(max_date, schema, verb=f"date('{target}', max_date=)"),
                flag=flag,
                stamped=stamped,
            )

        if time is None:
            return self._chain(*engine(src), verb="date")
        # The joined text holds a Python step: write it once, not once per engine read.
        staged = f"__{target}_dtc__"
        return self._chain_staged(
            {staged: src},
            engine(pl.col(staged).alias(source)),
            lineage=engine(src),
            verb="date",
        )

    def _dtc(self, target: str, source: str, *, time: str | None, format: str | None) -> Self:
        """``--DTC`` text from raw text: ISO 8601 or null, never a guess, with warnings."""
        dtype = self._lazy.collect_schema()[source]
        refuse_number(source, dtype, verb=f"date('{target}')")
        raw = pl.col(source)
        if dtype == pl.Date or isinstance(dtype, pl.Datetime):
            raw = to_char(raw, dtype)
        guessed = guessed_values(raw, input_format=format).fill_null(False)
        sample = (
            self._lazy.select(raw.cast(pl.String).filter(guessed).unique(maintain_order=True))
            .head(3)
            .collect()
            .to_series()
            .to_list()
        )
        if sample and format is None:
            raise DerivationError(
                f"date('{target}'): {source} needs a guess to become a date (the order of day "
                "and month, or the century of a two-digit year). Name the layout with "
                "format='%m/%d/%Y' (month first) or format='%d/%m/%Y' (day first); for a "
                "two-digit year use %y, which reads 00-69 as 20xx and 70-99 as 19xx. "
                f"Values: {sample}"
            )
        if sample:
            raise DerivationError(
                f"date('{target}', format='{format}'): {source} gives a year before 1000 with "
                f"this layout, so the year has two digits: use %y in place of %Y. Values: {sample}"
            )

        text = dtc_text(raw, input_format=format)
        given = raw.cast(pl.String).str.strip_chars().fill_null("") != ""
        raw_time = None
        if time is not None:
            raw_time = pl.lit(time) if TIME_LITERAL.match(time) else pl.col(time)
        # The date check wraps the final value, so it runs once: the time
        # step reads the date text at several places.
        value = warn_on_collect(
            text if raw_time is None else dtc_with_time(text, raw, raw_time),
            given & text.is_null(),
            lambda n, values: (
                f"date('{target}'): {n} value(s) of {source} are not ISO 8601 and could not be "
                f"converted, so {target} is null for them (SDTMIG 3.4 section 4.4.1). Name the "
                f"layout with format=. Values: {values}"
            ),
            dtype=pl.String,
            shown=raw.cast(pl.String),
        )
        if raw_time is not None:
            value = warn_on_collect(
                value,
                bad_time(raw_time),
                lambda n, values: (
                    f"date('{target}'): {n} time value(s) of {time} are not hh:mm[:ss], so "
                    f"{target} keeps the date only. Values: {values}"
                ),
                dtype=pl.String,
                shown=raw_time.cast(pl.String),
            )
        return self._chain(value.alias(target), verb="date")

    # ------------------------------------------------------------------ #
    # 5b. nsv — Non-Standard Variable (qualifier) derivation               #
    # ------------------------------------------------------------------ #

    def nsv(
        self,
        target: str,
        *,
        source: str | None = None,
        value: Any | None = None,
        label: str,
        origin: str = "Derived",
        evaluator: str | None = None,
    ) -> Self:
        """Derive a Non-Standard Variable with qualifier metadata.

        Behaves like ``assign(source=...)`` (when *source* is given) or
        ``assign(value=...)`` (when *value* is given) but additionally
        registers SUPPQUAL metadata (label, origin, evaluator) on the
        pipeline.  Use ``export_supp()`` to produce the vertical SUPPQUAL
        structure for SDTM IG ≤3.4.  For a future IG that keeps NSVs in
        the parent domain, ``to_frame()`` keeps them unchanged.

        Args:
            target: Name of the qualifier variable (becomes QNAM in SUPP).
            source: Name of the raw column to copy from.  Mutually
                exclusive with *value*.
            value: A literal value to broadcast.  Mutually exclusive with
                *source*.
            label: Human-readable label (becomes QLABEL in SUPP).
            origin: Variable origin (becomes QORIG in SUPP) — the
                Define-XML 2.1 vocabulary shared with ``origin:`` in a
                define.yaml (``Collected``, ``Derived``, ``Assigned``,
                ``Protocol``, ``Predecessor``).
            evaluator: Optional evaluator (becomes QEVAL in SUPP).

        Returns:
            SDTMNamespace: The namespace with *target* appended; call
                ``.to_frame()`` to materialise.

        Examples:
            Derive population flag NSVs for DM::

                dm = (
                    raw_df.sdtm
                    .assign("DOMAIN", value="DM")
                    .assign("USUBJID", source="patient_number")
                    .nsv("SAFETY", source="safety_flag",
                         label="Safety Population Flag")
                    .nsv("ITT", source="itt_flag",
                         label="Intent to Treat Population Flag")
                    .to_frame()
                )
        """
        if source is None and value is None:
            raise DerivationError("nsv() requires either 'source' or 'value'.")
        if source is not None and value is not None:
            raise DerivationError("nsv() accepts 'source' or 'value', not both.")
        if not str(label or "").strip():
            raise DerivationError(
                f"nsv('{target}'): missing label. QLABEL is required in SUPP-- (SDTMIG 8.4); "
                "give label= (label: on the define.yaml variable)."
            )

        expr = pl.col(source).alias(target) if source else pl.lit(value).alias(target)
        new = self._chain(expr, verb="nsv")
        # Copy-on-write: avoid mutating shared list across copies
        new._nsv_meta = [
            *self._nsv_meta,
            NSVMeta(target=target, label=label, origin=origin, evaluator=evaluator),
        ]
        return new

    # ------------------------------------------------------------------ #
    # 5c. study_day is inherited from SharedVerbsMixin (one shared        #
    # implementation; `dm=` / `adsl=` are documented ref_df aliases).     #
    # ------------------------------------------------------------------ #

    # ------------------------------------------------------------------ #
    # 5d. baseline_flag — last pre-reference-date observation flag        #
    # ------------------------------------------------------------------ #

    def baseline_flag(
        self,
        target: str,
        *,
        date_col: str,
        testcd_col: str | None,
        ref_col: str,
        ref_pin: str = "DM",
        dm: pl.DataFrame | None = None,
        by: list[str] | None = None,
        result_col: str | None = None,
        order_by: str | list[str] | None = None,
    ) -> Self:
        """Flag the last observation with a result before the reference date as baseline.

        Sets *target* to ``"Y"`` for one record (per subject and optional
        grouping variables): the last record with a result strictly before
        the reference date/time, and ``null`` for all other records.  A
        record on the reference date is eligible only when it and the
        reference both have a time and the record time is earlier; a record
        on that date with no time is not eligible, because it may follow
        the dose (SDTMIG "prior to"; sdtm.oak ``derive_blfl``).  Among
        eligible records the latest date, then the latest time, wins.  The
        time decides only when each record of that date has one; an
        hour-only time (``T10``) is ordered as 10:00, with a warning that
        gives the count of such records.  A record with the date
        only ties with the timed records of its date: no midnight is
        invented.

        A record has a result when *result_col* is not null or blank and
        ``--STAT`` (when present) is not ``"NOT DONE"``.  When ``--ORRES`` is
        present and is not *result_col*, it must hold a value too, unless
        ``--DRVFL`` is ``"Y"`` (CG0553).  A tie on the last date and time
        goes to the last record by *order_by*, then input order, as SAS
        ``LAST.`` after PROC SORT; with no *order_by* the tie is broken by
        ``--SEQ`` (when present) and a warning names the groups.

        Args:
            target: Name of the output flag variable
                (e.g. ``"VSBLFL"``).
            date_col: Column containing the observation date
                (e.g. ``"VSDTC"``).
            testcd_col: Test code column to group by (e.g.
                ``"VSTESTCD"``), so each test gets its own flag.  Required:
                pass ``None`` only when the frame holds one test.
            ref_col: Reference date column, in the frame or in the pinned
                DM.  Required, so the call shows the reference: SDTMIG 3.4
                ``--LOBXFL`` uses ``"RFXSTDTC"``; a sponsor ``--BLFL``
                often uses ``"RFSTDTC"``.  The column is read in the order
                of ``study_day``: *dm*, then the pin, then the frame.  A
                frame column that differs from the pin gives a warning.
            ref_pin: Pinned domain for the reference date
                (default ``"DM"``).
            dm: Optional explicit DataFrame override.
            by: Additional grouping columns beyond USUBJID and
                *testcd_col*, such as ``--CAT``, ``--SCAT``, ``--SPEC`` and
                ``--METHOD``.
            result_col: Result column (default ``--STRESC`` when present,
                else ``--ORRES``; the prefix comes from *target*).
            order_by: Column(s) that break a tie on the last date and time
                (default ``--SEQ`` when present).

        Returns:
            SDTMNamespace: The namespace with *target* appended; call
                ``.to_frame()`` to materialise.

        Raises:
            DerivationError: When no result column is found or named, or
                *date_col*, *testcd_col* or a *by* column is not in the
                frame, or the pinned domain has no *ref_col*.

        References:
            SDTMIG 3.4, ``--LOBXFL``: the last non-missing value prior to
            RFXSTDTC; CDISC CORE FB2603/FB2604 (one flag per group);
            admiral ``ad_advs.R`` order (ADT, VISITNUM, VSSEQ); sdtm.oak
            ``derive_blfl`` (no default for ``ref_var``);
            ``docs/adr/0051-baseline-flag-names-its-reference-and-test-code.md``;
            ``docs/adr/0061-baseline-flag-reads-the-reference-and-the-time-as-sas.md``.

        Examples:
            Flag the last value before first exposure::

                vs = (
                    vs_raw.sdtm
                    .assign("DOMAIN", value="VS")
                    .assign("USUBJID", source="patient_number")
                    .assign("VSTESTCD", source="vstestcd")
                    .assign("VSORRES", source="vsresult")
                    .date("VSDTC", source="vs_date")
                    .pin("DM", dm_df)
                    .baseline_flag("VSLOBXFL", date_col="VSDTC",
                                   testcd_col="VSTESTCD", ref_col="RFXSTDTC")
                    .to_frame()
                )
        """
        import warnings

        from fleet.core.lineage import record_pin_lineage, sanitise_params

        # The call as given, for to_spec_yaml (result_col is resolved below).
        call_params = sanitise_params(
            {
                "target": target,
                "date_col": date_col,
                "testcd_col": testcd_col,
                "ref_col": ref_col,
                "ref_pin": ref_pin,
                "dm": dm,
                "by": by,
                "result_col": result_col,
                "order_by": order_by,
            }
        )
        self._require_columns(
            f"baseline_flag('{target}')",
            [date_col, *([testcd_col] if testcd_col else []), *(by or [])],
        )
        df = self._lazy.collect()

        prefix = next(
            (target[: -len(s)] for s in ("LOBXFL", "BLFL") if target.endswith(s) and target != s),
            target[:2],
        )
        if result_col is None:
            candidates = (f"{prefix}STRESC", f"{prefix}ORRES")
            result_col = next((c for c in candidates if c in df.columns), None)
            if result_col is None:
                raise DerivationError(
                    f"baseline_flag('{target}'): neither {candidates[0]} nor {candidates[1]} "
                    "is in the frame. Name the result column with result_col=."
                )
        elif result_col not in df.columns:
            raise DerivationError(
                f"baseline_flag('{target}'): result_col={result_col!r} is not in the frame."
            )

        # Resolve reference date
        # The order of study_day (SDTM-F13): dm=, then the pin, then the frame column.
        pinned_ref = self._pinned.get(ref_pin.upper())
        pin_has_ref = pinned_ref is not None and ref_col in pinned_ref[0].columns
        if dm is not None:
            ref_df = dm
            join_key = ["USUBJID"]
        elif pin_has_ref or ref_col not in df.columns:
            ref_df = self._require_pin(ref_pin.upper(), "baseline_flag", columns=[ref_col])
            join_key = self._pin_join_key(ref_pin.upper())
        else:
            ref_df = None
            join_key = []

        # Join reference if needed
        _ref_tmp = f"__pin_{ref_col}__"
        if ref_df is not None:
            from fleet.core.joins import refuse_repeated_keys

            ref_slim = ref_df.select(
                [c for c in dict.fromkeys(join_key + [ref_col]) if c in ref_df.columns]
            )
            if join_key:
                ref_slim = refuse_repeated_keys(
                    "baseline_flag()",
                    ref_slim,
                    join_key,
                    source="DM" if dm is not None else ref_pin.upper(),
                )
            ref_slim = ref_slim.rename({ref_col: _ref_tmp})
            df = df.join(ref_slim, on=join_key, how="left", nulls_equal=True, maintain_order="left")
            ref_col_name = _ref_tmp
            if ref_col in df.columns:
                frame_ref, pin_ref = pl.col(ref_col), pl.col(_ref_tmp)
                if df.schema[ref_col] != df.schema[_ref_tmp]:
                    # A date against a text: the two agree when the day is the same.
                    frame_ref = to_day(frame_ref, df.schema[ref_col], verb="baseline_flag()")
                    pin_ref = to_day(pin_ref, df.schema[_ref_tmp], verb="baseline_flag()")
                n_diff = df.filter(frame_ref.ne_missing(pin_ref)).height
                if n_diff:
                    source = "dm=" if dm is not None else f"the pinned {ref_pin.upper()}"
                    warnings.warn(
                        f"baseline_flag('{target}'): {n_diff} row(s) hold a {ref_col} in the "
                        f"frame that differs from {source}. The flag uses {source}, as "
                        "study_day does; drop the frame column to remove this warning.",
                        stacklevel=2,
                    )
        else:
            ref_col_name = ref_col

        # Build grouping keys
        grp_keys = ["USUBJID"]
        if testcd_col is not None:
            grp_keys.append(testcd_col)
        if by:
            grp_keys.extend(by)
        grp_keys = list(dict.fromkeys(grp_keys))

        # Last record strictly before the reference (Q1 B, 2026-11-02): on the reference
        # date a record is eligible only when both times are known and it is earlier.
        def day_and_time(name: str) -> tuple[pl.Expr, pl.Expr]:
            dtype = df.schema[name]
            if dtype == pl.String:
                return date_part(pl.col(name)), datetime_part(pl.col(name))
            if isinstance(dtype, pl.Datetime):
                return pl.col(name).cast(pl.Date), pl.col(name).cast(pl.Datetime("us"))
            return pl.col(name), pl.lit(None, dtype=pl.Datetime("us"))

        day, time = day_and_time(date_col)
        ref_day, ref_time = day_and_time(ref_col_name)
        before_ref = (day < ref_day) | ((day == ref_day) & (time < ref_time))

        has_result = pl.col(result_col).is_not_null()
        if df.schema[result_col] == pl.String:
            has_result = has_result & (pl.col(result_col).str.strip_chars() != "")
        stat_col, orres_col, drvfl_col = f"{prefix}STAT", f"{prefix}ORRES", f"{prefix}DRVFL"
        if stat_col in df.columns:
            has_result = has_result & (pl.col(stat_col).fill_null("") != "NOT DONE")
        if orres_col in df.columns and orres_col != result_col:
            orres_ok = pl.col(orres_col).cast(pl.String).str.strip_chars().fill_null("") != ""
            if drvfl_col in df.columns:
                orres_ok = orres_ok | (pl.col(drvfl_col).fill_null("") == "Y")
            has_result = has_result & orres_ok

        eligible = before_ref.fill_null(False) & has_result.fill_null(False)
        # The last date first, then the time. No time is invented (SDTM-F04): an hour-only
        # time is ordered as hh:00, and a date with no time ties with each record of that date.
        clock = clock_part(pl.col(date_col)) if df.schema[date_col] == pl.String else time
        if df.schema[date_col] == pl.String:
            parts = time_groups(pl.col(date_col)).struct
            hour_only = parts.field("hour").is_not_null() & parts.field("minute").is_null()
            n_hour_only = df.select((eligible & hour_only.fill_null(False)).sum()).item()
            if n_hour_only:
                warnings.warn(
                    f"baseline_flag('{target}'): {n_hour_only} record(s) before the reference "
                    f"have an hour-only time in {date_col} (for example T10). The minutes are "
                    "imputed as 00 to order the records (T10 is read as 10:00). Complete the "
                    "time before baseline_flag, or pass order_by= to state the SAP rule.",
                    stacklevel=2,
                )
        df = df.with_row_index("__bl_row__").with_columns(
            pl.when(eligible).then(day).alias("__bl_day__"),
            pl.when(eligible).then(clock).alias("__bl_clock__"),
        )

        if order_by is not None:
            tie_cols = [order_by] if isinstance(order_by, str) else list(order_by)
        else:
            tie_cols = [c for c in (f"{prefix}SEQ",) if c in df.columns]
        last_day = (
            df.filter(pl.col("__bl_day__").is_not_null())
            .filter(pl.col("__bl_day__") == pl.col("__bl_day__").max().over(grp_keys))
            .with_columns(
                pl.when(pl.col("__bl_clock__").is_not_null().all().over(grp_keys))
                .then(pl.col("__bl_clock__"))
                .alias("__bl_clock__")
            )
            .filter(pl.col("__bl_clock__").eq_missing(pl.col("__bl_clock__").max().over(grp_keys)))
            .sort([*tie_cols, "__bl_row__"], descending=True, nulls_last=True)
            .group_by(grp_keys, maintain_order=True)
            .agg(pl.col("__bl_row__").first().alias("__bl_win__"), pl.len().alias("__bl_n__"))
        )
        n_ties = last_day.filter(pl.col("__bl_n__") > 1).height
        if n_ties and order_by is None:
            rule = f"the last {tie_cols[0]}" if tie_cols else "the last input record"
            warnings.warn(
                f"baseline_flag('{target}'): {n_ties} group(s) have more than one record with a "
                f"result on the last date and time before the reference. The flag goes to "
                f"{rule}; pass order_by= to state the SAP rule.",
                stacklevel=2,
            )

        df = df.with_columns(
            pl.when(pl.col("__bl_row__").is_in(last_day["__bl_win__"].implode()))
            .then(pl.lit("Y"))
            .otherwise(pl.lit(None, dtype=pl.String))
            .alias(target)
        )

        # Clean up temp columns
        drop_cols = ["__bl_row__", "__bl_day__", "__bl_clock__"]
        if ref_df is not None:
            drop_cols.append(_ref_tmp)
        df = df.drop([c for c in drop_cols if c in df.columns])

        new = self._materialise_then(df)

        # Record variable lineage
        from fleet.core.dag import VariableNode as _VN

        var_lineage: list = list(getattr(new, "_lineage", []))
        var_lineage.append(
            _VN(
                name=target,
                verb="baseline_flag",
                sources=[date_col, ref_col, result_col],
                method="fleet.sdtm.namespace.SDTMNamespace.baseline_flag",
                domain=getattr(new, "_domain", None),
                params=call_params,
            )
        )
        new._lineage = var_lineage

        if ref_df is not None:
            record_pin_lineage(
                new,
                target_col=target,
                verb="baseline_flag",
                source_domain=ref_pin.upper(),
                source_cols=[ref_col],
                join_key=join_key,
                relationship="derivation",
            )
        return new

    # ------------------------------------------------------------------ #
    # 6. condition_add — if condition then value else null                 #
    # ------------------------------------------------------------------ #

    def condition_add(
        self,
        target: str,
        *,
        condition: str | pl.Expr,
        then_value: Any,
    ) -> Self:
        """Set *target* to *then_value* where *condition* is true.

        Other rows keep the current value of *target*, or get null when
        *target* is a new column, as a SAS ``if ... then`` statement.  So
        a chain of calls on one target keeps the value of each call.

        Args:
            target: Name of the output SDTM variable.
            condition: A Polars expression (or string) that evaluates to a
                boolean mask.
            then_value: The value to assign when *condition* is true.

        Returns:
            SDTMNamespace: The namespace with *target* appended; call
                ``.to_frame()`` to materialise.

        Raises:
            DerivationError: When *target* exists and its type cannot hold
                *then_value*: text for a numeric or a date *target*, a
                number for a text *target*, ``89.5`` for an integer
                *target*.  The type of a column does not change with no
                message.  A *target* of type ``Null`` (all null, made with
                ``pl.lit(None)``) has no type yet and takes the type of
                *then_value*.

        References:
            SAS ``if AGE > 89 then AGE = ">89";`` on a numeric AGE gives a
            NOTE and a missing value; the type of AGE does not change. QC
            report of 9 November 2026, SDTM-F18.

        Examples:
            Set ``AEOUT`` to ``"FATAL"`` where the death flag is set::

                ae = (
                    raw_df.sdtm
                    .condition_add(
                        "AEOUT",
                        condition='pl.col("death_flag") == "Y"',
                        then_value="FATAL",
                    )
                    .to_frame()
                )
        """
        cond_expr = condition if isinstance(condition, pl.Expr) else parse_expression(condition)
        schema = self._lazy.collect_schema()
        # A target of dtype Null (all null, no type yet) takes the type of the value.
        typed = target in schema and schema[target] != pl.Null
        if typed and then_value is not None and not isinstance(then_value, pl.Expr):
            old = schema[target]
            new = pl.select(pl.lit(then_value)).dtypes[0]
            try:
                # The type that the column gets: it must be the type that it has.
                merged = (
                    pl.LazyFrame(schema={target: old})
                    .select(pl.when(False).then(pl.lit(then_value)).otherwise(pl.col(target)))
                    .collect()
                    .dtypes[0]
                )
            except pl.exceptions.PolarsError:
                merged = None
            if merged != old or old.is_numeric() != new.is_numeric():
                raise DerivationError(
                    f"condition_add('{target}'): {target} is {old} and then_value is "
                    f"{type(then_value).__name__} ({then_value!r}), which {old} cannot hold. "
                    f"Give a value of that type, use a new target, or cast {target} first."
                )
        current = pl.col(target) if target in schema else pl.lit(None)
        expr = pl.when(cond_expr).then(pl.lit(then_value)).otherwise(current).alias(target)
        return self._chain(expr, verb="condition_add")

    # ------------------------------------------------------------------ #
    # 8. ae_aerel — AE causality string mapping                           #
    # ------------------------------------------------------------------ #

    _DEFAULT_AEREL_MAP: dict[str, str] = {
        "yes": "RELATED",
        "y": "RELATED",
        "related": "RELATED",
        "possibly related": "POSSIBLY RELATED",
        "probable": "PROBABLE",
        "no": "NOT RELATED",
        "n": "NOT RELATED",
        "not related": "NOT RELATED",
        "remote": "REMOTE",
        "unlikely related": "UNLIKELY RELATED",
    }

    def ae_aerel(
        self,
        target: str = "AEREL",
        *,
        source: str = "ae_relationship",
        aerel_map: dict[str, str] | None = None,
    ) -> Self:
        """Map free-text AE causality strings to ``AEREL`` values.

        Mapping is case-insensitive against *aerel_map*, and leading and
        trailing blanks do not count.  A value with no mapping becomes its
        trimmed upper-case text, and one warning lists these values.  The
        default map is Fleet's own convention, not CDISC terminology:
        SDTM IG v3.4 gives AEREL no codelist, so the sponsor defines the
        terms and the map must be complete.  The
        AE relationship table (``AERelationshipSpec.relationship_order``)
        must list the same terms; a term it does not list stops the
        table.

        Args:
            target: Output column name (default ``"AEREL"``).
            source: Raw column containing causality strings.
            aerel_map: Optional ``{raw_text: decoded_value}`` override.

        Returns:
            SDTMNamespace: The namespace with *target* appended; call
                ``.to_frame()`` to materialise.

        References:
            SDTM IG v3.4, AE domain, AEREL (no controlled terminology).

        Examples:
            Derive ``AEREL`` from raw causality using the default mapping::

                ae = (
                    raw_df.sdtm
                    .ae_aerel("AEREL", source="ae_relationship")
                    .to_frame()
                )
        """
        import warnings

        given = aerel_map if aerel_map is not None else self._DEFAULT_AEREL_MAP
        mapping = {k.strip().lower(): v for k, v in given.items()}

        self._require_columns(f"ae_aerel('{target}')", [source])
        raw = to_char(pl.col(source), self._lazy.collect_schema()[source])
        normalised = raw.str.to_lowercase().str.strip_chars()
        unmapped = (
            self._lazy.select(raw.str.strip_chars().alias("v"))
            .filter((pl.col("v") != "") & ~pl.col("v").str.to_lowercase().is_in(list(mapping)))
            .unique()
            .sort("v")
            .collect()["v"]
            .to_list()
        )
        if unmapped:
            warnings.warn(
                f"ae_aerel('{target}'): {len(unmapped)} value(s) have no mapping: {unmapped}; "
                "pass aerel_map=. They are kept in upper case.",
                stacklevel=2,
            )
        expr = normalised.replace_strict(
            mapping,
            default=normalised.str.to_uppercase(),
            return_dtype=pl.String,
        ).alias(target)
        return self._chain(expr, verb="ae_aerel")

    # ------------------------------------------------------------------ #
    # 9. seq — --SEQ sequence number (with SDTM naming convention check)  #
    # ------------------------------------------------------------------ #

    def seq(
        self,
        target: str,
        *,
        order_by: list[str] | None = None,
        by: list[str] | None = None,
        start_at: int = 1,
        check_uniqueness: bool = False,
    ) -> Self:
        """Derive the ``--SEQ`` sequence number variable.

        Generates a 1-based integer sequence that uniquely identifies each
        record within the domain, per subject.  The dataset is sorted by
        *order_by* columns within each *by* partition before numbering
        — this follows the sdtm.oak ``derive_seq()`` pattern and ensures
        deterministic, reproducible sequence values.

        Args:
            target: Name of the output ``--SEQ`` variable (e.g. ``"AESEQ"``,
                ``"VSSEQ"``).  A warning is emitted if the name does not end
                in ``SEQ``.
            order_by: Columns that define the sort order within each group.
                Records that tie keep their input order, as PROC SORT
                EQUALS.  When ``None``, the current row order is preserved.
            by: Subject-level grouping columns (default
                ``["STUDYID", "USUBJID"]``).  The sequence restarts at
                *start_at* for each unique combination.
            start_at: First sequence value (default ``1``).
            check_uniqueness: If ``True``, emit a warning when the
                combination of *by* + *order_by* does not uniquely
                identify each row.

        Returns:
            SDTMNamespace: A fresh namespace with *target* appended.  Call
                ``.to_frame()`` to materialise.

        Examples:
            Derive ``AESEQ`` ordered by start date within each subject::

                ae = (
                    raw_df.sdtm
                    .assign("DOMAIN", value="AE")
                    .assign("USUBJID", source="patient_number")
                    .assign("AETERM", source="ae_term")
                    .assign("AESTDTC", source="ae_start_date")
                    .seq("AESEQ", order_by=["AESTDTC"])
                    .to_frame()
                )
        """
        import warnings

        if not target.endswith("SEQ"):
            warnings.warn(
                f"Target variable '{target}' does not end in 'SEQ'. "
                "SDTM --SEQ variables should follow the naming convention.",
                stacklevel=2,
            )

        return super().seq(
            target,
            order_by=order_by,
            by=by,
            start_at=start_at,
            check_uniqueness=check_uniqueness,
        )

    # ------------------------------------------------------------------ #
    # 10. merge is inherited from SharedVerbsMixin (canonical join verb). #
    # ------------------------------------------------------------------ #

    # ------------------------------------------------------------------ #
    # 10. group_by — aggregate records                                     #
    # ------------------------------------------------------------------ #

    def group_by(
        self,
        *,
        by: list[str],
        agg: list[pl.Expr],
    ) -> Self:
        """Group by *by* and apply *agg* aggregations (lazily).

        The groups come out in the order of their first record, so the
        same input gives the same row order at each run.

        Args:
            by: Column(s) to group by.
            agg: List of Polars aggregation expressions.

        Returns:
            SDTMNamespace: A fresh namespace continuing from the grouped
                plan.

        Raises:
            DerivationError: When a column of *by* is not in the frame.

        Examples:
            Compute max vital-sign result per subject and test::

                vs_agg = (
                    raw_df.sdtm
                    .group_by(
                        by=["USUBJID", "VSTESTCD"],
                        agg=[pl.col("VSSTRESN").max().alias("AVAL")],
                    )
                    .to_frame()
                )
        """
        self._require_columns("group_by(by=...)", by)
        return self._with_lazy(self._lazy.group_by(by, maintain_order=True).agg(agg))

    # ------------------------------------------------------------------ #
    # 13. notsubmitted — mark variable as null / not-submitted            #
    # ------------------------------------------------------------------ #

    def notsubmitted(self, *targets: str) -> Self:
        """Mark one or more variables as not submitted (set to null).

        Useful to explicitly null out eCRF fields that are not included in
        the SDTM submission.

        An existing column keeps its type; a new column is text.  A column
        of type ``Null`` has no SAS type, so it is never written: an
        existing column of type ``Null`` becomes text.

        Args:
            *targets: One or more variable names to null out.

        Returns:
            SDTMNamespace: The namespace with each *target* set to null;
                call ``.to_frame()`` to materialise.

        Examples:
            Null out internal scratch fields before submission::

                dm = (
                    raw_df.sdtm
                    .assign("USUBJID", source="subject_id")
                    .notsubmitted("_raw_id", "_site_code")
                    .to_frame()
                )
        """
        schema = self._lazy.collect_schema()
        # Keep the type of an existing column; a new column is text (SDTM-F18).
        exprs = [
            pl.lit(None, dtype=pl.String if schema.get(t, pl.Null) == pl.Null else schema[t]).alias(
                t
            )
            for t in targets
        ]
        return self._chain(*exprs, verb="notsubmitted")

    # ------------------------------------------------------------------ #
    # 14. multiple_responses — expand multi-value eCRF fields             #
    # ------------------------------------------------------------------ #

    def multiple_responses(
        self,
        target: str,
        *,
        source: str,
        delimiter: str = "|",
    ) -> Self:
        """Explode a delimited multi-response field into separate rows.

        Splits *source* on *delimiter* and explodes, lazily, as part of
        the accumulated plan.  One row per response.  Blanks around a
        response are removed, and an empty response gives no row, as SAS
        ``scan()``.  A value with no response keeps one row with a null.

        Not for non-result qualifiers such as DM RACE: DM has one record
        per subject.  For two races, set RACE to ``"MULTIPLE"`` with
        ``assign`` or ``case_when``, put RACE1, RACE2, ... in columns, and
        write them to SUPPDM with ``nsv`` and ``export_supp`` (SDTMIG 3.4
        section 4.2.8.3).

        Args:
            target: Name of the output column for the split values.
            source: Name of the raw column containing delimited responses.
            delimiter: Separator between responses (default ``"|"``).

        Returns:
            SDTMNamespace: A fresh namespace with one row per response.

        Examples:
            Explode pipe-delimited AE terms into separate rows::

                ae = (
                    raw_df.sdtm
                    .multiple_responses(
                        "AETERM", source="ae_terms", delimiter="|",
                    )
                    .to_frame()
                )
        """
        tokens = (
            pl.col(source)
            .str.split(delimiter)
            .list.eval(pl.element().str.strip_chars())
            .list.eval(pl.element().filter(pl.element() != ""))
        )
        from fleet.core.lineage import append_verb_node

        params = {"target": target, "source": source, "delimiter": delimiter}
        return append_verb_node(
            self._with_lazy(
                self._lazy.with_columns(tokens.alias("__split__"))
                .explode("__split__", empty_as_null=True)
                .with_columns(pl.col("__split__").alias(target))
                .drop("__split__")
            ),
            target,
            "multiple_responses",
            [source],
            params,
        )

    # ------------------------------------------------------------------ #
    # Spec-driven pipeline: from_spec() is inherited from                  #
    # SharedVerbsMixin and executes through fleet.core.spec_registry.      #
    # ------------------------------------------------------------------ #

    # ------------------------------------------------------------------ #
    # Terminal operations                                                  #
    # ------------------------------------------------------------------ #

    def export_supp(
        self,
        *,
        qualifiers: dict[str, dict[str, str]] | None = None,
        spec: str | Path | None = None,
        dataset: str | None = None,
        idvar: str | None = None,
        domain: str | None = None,
    ) -> pl.DataFrame:
        """Export Non-Standard Variables as a vertical SUPPQUAL DataFrame.

        Produces the CDISC SUPPQUAL structure (STUDYID, RDOMAIN, USUBJID,
        IDVAR, IDVARVAL, QNAM, QLABEL, QVAL, QORIG, QEVAL) for SDTM
        IG ≤3.4 submissions.

        Resolution order (first match wins):

        1. **qualifiers** dict — explicit metadata per qualifier column.
        2. **spec** + **dataset** — reads ``role: qualifier`` variables
           from a ``define.yaml``.
        3. **Pipeline metadata** — uses ``_nsv_meta`` populated by prior
           ``nsv()`` calls in the chain.

        Args:
            qualifiers: Explicit qualifier metadata mapping.  Keys are
                column names (QNAM), values are dicts with ``"label"``
                and optionally ``"origin"`` and ``"evaluator"`` keys.
            spec: Path to a ``define.yaml`` file.  Used with *dataset*
                to discover ``role: qualifier`` variables.
            dataset: Dataset name within the spec (e.g. ``"DM"``).
            idvar: Name of the identifying variable column (e.g.
                ``"AESEQ"``).  Required for every RDOMAIN except DM;
                for DM, IDVAR and IDVARVAL are null.
            domain: Explicit RDOMAIN value.  When ``None``, inferred
                from the ``DOMAIN`` column in the frame.

        Returns:
            pl.DataFrame: Vertical SUPPQUAL frame with columns STUDYID,
                RDOMAIN, USUBJID, IDVAR, IDVARVAL, QNAM, QLABEL, QVAL,
                QORIG, QEVAL.  A null or blank value gives no record.  A
                float is written with no ``.0`` end and a date as ISO 8601.
                A frame with no row gives an empty frame, after the column
                checks; *idvar* is not asked for when the empty frame
                gives no DOMAIN value and *domain* is not given.

        Raises:
            DerivationError: When no source gives qualifier metadata, a
                qualifier or *idvar* is not a column, *idvar* is missing
                for a domain other than DM, RDOMAIN is unknown, DOMAIN
                holds more than one value and *domain* is not given,
                STUDYID or USUBJID is not a column, a QNAM is not 1 to 8
                upper-case letters, digits or underscores with no digit
                first, a QLABEL is not 1 to 40 characters, or the *spec*
                dataset is not found.  Also when a qualifier is Boolean, a
                SUPP record comes from a parent record with a null *idvar*,
                or the SUPPQUAL key repeats.  With an *idvar* that is not
                ``--SEQ`` (``--GRPID``), the parent records of one group
                with the same value give one SUPP record; two values for
                one group raise.  A QVAL over 200 characters gives a
                warning.

        References:
            SDTMIG 3.4 section 8.4 (SUPPQUAL: STUDYID, RDOMAIN and
            USUBJID are Req; QNAM and QLABEL limits; IDVARVAL is the value
            of IDVAR in the parent record; the key STUDYID, RDOMAIN,
            USUBJID, IDVAR, IDVARVAL, QNAM is unique) and section 4.5.3.2
            (text over 200 characters);
            ``docs/adr/0060-export-supp-writes-only-records-that-suppqual-can-hold.md``.

        Examples:
            Export from pipeline metadata (Pattern A)::

                ns = (
                    raw_df.sdtm
                    .assign("DOMAIN", value="DM")
                    .assign("USUBJID", source="patient_number")
                    .nsv("SAFETY", source="safety_flag",
                         label="Safety Population Flag")
                )
                suppdm = ns.export_supp()

            Export from define.yaml spec (Pattern D)::

                dm = raw_df.sdtm.from_spec("define.yaml", dataset="DM").to_frame()
                suppdm = dm.sdtm.export_supp(spec="define.yaml", dataset="DM")

            Export an AE qualifier linked by AESEQ::

                suppae = ae.sdtm.export_supp(
                    qualifiers={"AETOXGR": {"label": "AE Toxicity Grade"}},
                    idvar="AESEQ",
                )

            Export with explicit qualifier dict (Pattern C)::

                suppdm = dm.sdtm.export_supp(
                    qualifiers={
                        "COMPLT16": {"label": "Completers of Week 16",
                                     "origin": "Derived"},
                        "SAFETY": {"label": "Safety Population Flag",
                                   "origin": "Derived"},
                    },
                )
        """
        # Resolve qualifier metadata from one of three sources
        meta: list[NSVMeta] = self._resolve_supp_meta(qualifiers, spec, dataset)

        if not meta:
            if qualifiers is None and spec is None:
                raise DerivationError(
                    "export_supp(): no NSV metadata. Pass qualifiers= or spec=, or call "
                    "export_supp() before to_frame(), which drops the nsv() metadata."
                )
            # qualifiers={} or a spec dataset with no qualifier: a legal empty SUPP
            return pl.DataFrame(schema=dict.fromkeys(_SUPP_COLUMNS, pl.String))

        df = self._lazy.collect()

        domains = (
            df["DOMAIN"].drop_nulls().unique().sort().to_list() if "DOMAIN" in df.columns else []
        )
        if domain:
            rdomain = domain
        elif len(domains) == 1:
            rdomain = domains[0]
        elif domains:
            raise DerivationError(
                f"export_supp(): DOMAIN holds {' and '.join(domains)}; export one domain or "
                "pass domain=."
            )
        elif df.height == 0 and "DOMAIN" in df.columns:
            # No parent record, so no SUPP record and no RDOMAIN value to write (SDTM-F09).
            rdomain = "--"
        else:
            raise DerivationError(
                "export_supp(): RDOMAIN is unknown, because the frame has no DOMAIN value. "
                "Pass domain=."
            )
        keys_absent = [c for c in ("STUDYID", "USUBJID") if c not in df.columns]
        if keys_absent:
            raise DerivationError(
                f"export_supp(): the frame has no {' and no '.join(keys_absent)}. SUPP{rdomain} "
                "needs STUDYID and USUBJID (Req in SUPPQUAL): add them before export_supp()."
            )
        absent = [m.target for m in meta if m.target not in df.columns]
        if absent:
            raise DerivationError(
                f"export_supp(): qualifier(s) {absent} are not columns of the frame. "
                f"Available: {df.columns}"
            )
        _check_supp_meta(meta)
        if idvar is not None and idvar not in df.columns:
            raise DerivationError(f"export_supp(): idvar '{idvar}' is not a column of the frame.")
        # With no row and no DOMAIN value the domain is not known (it can be DM), so
        # a missing idvar is not an error: the result is the empty SUPP-- (SDTM-F09).
        if idvar is None and rdomain not in ("DM", "--"):
            raise DerivationError(
                f"export_supp(): give idvar= (for example {rdomain}SEQ) for RDOMAIN "
                f"{rdomain}. Only DM may have no IDVAR (SDTMIG 3.4 section 8.4)."
            )
        booleans = [m.target for m in meta if df.schema[m.target] == pl.Boolean]
        if booleans:
            raise DerivationError(
                f"export_supp(): qualifier(s) {booleans} are Boolean. SAS has no Boolean, and "
                "a SUPP-- flag is text: map it to 'Y'/'N' first (codelist NY)."
            )
        if df.height == 0:
            return pl.DataFrame(schema=dict.fromkeys(_SUPP_COLUMNS, pl.String))

        qual_cols = [m.target for m in meta]
        label_map = {m.target: m.label for m in meta}
        origin_map = {m.target: m.origin for m in meta}
        eval_map = {m.target: m.evaluator for m in meta}

        base_cols = ["STUDYID", "USUBJID"]
        id_cols = [idvar] if idvar is not None and idvar not in base_cols else []

        # Each qualifier becomes text before the unpivot, so mixed types keep their value.
        supp = df.select(
            *base_cols,
            *id_cols,
            *(to_char(pl.col(c), df.schema[c]).alias(c) for c in qual_cols),
        ).unpivot(
            on=qual_cols,
            index=base_cols + id_cols,
            variable_name="QNAM",
            value_name="QVAL",
        )

        # SDTMIG 3.4: no SUPP record with a null QVAL; a blank is missing too.
        supp = supp.filter(pl.col("QVAL").is_not_null() & (pl.col("QVAL").str.strip_chars() != ""))
        long = supp.filter(pl.col("QVAL").str.len_chars() > 200)
        if long.height:
            import warnings

            warnings.warn(
                f"export_supp(): {long.height} QVAL value(s) are over 200 characters "
                f"(QNAM {sorted(set(long['QNAM'].to_list()))}). Split the text into QNAM, "
                "QNAM1, ... (SDTMIG 3.4 section 4.5.3.2).",
                stacklevel=2,
            )

        # Add SUPPQUAL metadata columns
        supp = supp.with_columns(
            pl.lit(rdomain).cast(pl.String).alias("RDOMAIN"),
            pl.col("QNAM").replace_strict(label_map, default=None).cast(pl.String).alias("QLABEL"),
            pl.col("QNAM")
            .replace_strict(origin_map, default="Derived")
            .cast(pl.String)
            .alias("QORIG"),
            pl.col("QNAM").replace_strict(eval_map, default=None).cast(pl.String).alias("QEVAL"),
        )

        if idvar is not None:
            supp = supp.with_columns(
                pl.lit(idvar).alias("IDVAR"),
                to_char(pl.col(idvar), df.schema[idvar]).alias("IDVARVAL"),
            )
            if id_cols:
                supp = supp.drop(idvar)
            no_id = supp.filter(pl.col("IDVARVAL").is_null()).height
            if no_id:
                raise DerivationError(
                    f"export_supp(): {no_id} SUPP record(s) come from a parent record with no {idvar}. "
                    "IDVARVAL is the value of IDVAR in the parent record (SDTMIG 3.4 "
                    "section 8.4), so a record with none cannot be merged back."
                )
        else:
            supp = supp.with_columns(
                pl.lit(None, dtype=pl.String).alias("IDVAR"),
                pl.lit(None, dtype=pl.String).alias("IDVARVAL"),
            )

        supp = _check_supp_keys(supp, idvar)
        return supp.select(_SUPP_COLUMNS)

    def _resolve_supp_meta(
        self,
        qualifiers: dict[str, dict[str, str]] | None,
        spec: str | Path | None,
        dataset: str | None,
    ) -> list[NSVMeta]:
        """Resolve NSV metadata from qualifiers dict, spec file, or pipeline."""
        # Priority 1: explicit qualifiers dict
        if qualifiers is not None:
            return [
                NSVMeta(
                    target=name,
                    label=info.get("label", ""),
                    origin=info.get("origin", "Derived"),
                    evaluator=info.get("evaluator"),
                )
                for name, info in qualifiers.items()
            ]

        # Priority 2: spec file
        if spec is not None:
            spec_data = load_define_spec(spec)
            if not spec_data.datasets:
                raise DerivationError(f"export_supp(spec='{spec}'): the spec has no datasets.")
            ds = spec_data.select(dataset)
            meta = []
            for var in ds.variables:
                is_qual = (
                    var.role == "qualifier" or (var.derivation or {}).get("algorithm") == "nsv"
                )
                if is_qual:
                    meta.append(
                        NSVMeta(
                            target=var.name,
                            label=var.label or "",
                            origin=var.origin or "Derived",
                            evaluator=var.evaluator,
                        )
                    )
            return meta

        # Priority 3: pipeline metadata
        return list(self._nsv_meta)
