"""
ADaM Oncology namespace extension (admiralonco-inspired).

Accessed via ``df.adam.onco`` on any Polars DataFrame.

Key derivations, inspired by pharmaverse/admiralonco (not ports; values can differ):
  - ``aval_resp``             — RECIST response text → numeric code
  - ``tumor_response_flag``   — flag responders ("CR"/"PR") as "Y"
  - ``best_overall_response`` — best (most favourable) response per group,
                                with a protocol minimum for SD
  - ``confirmed_response_flag``— flag a CR or PR that a later assessment confirms
  - ``filter_pd``             — keep only records up to first PD per group

``best_overall_response`` reads every record. Run ``filter_pd`` first, on a
copy, so that a response after the first PD does not set BOR. The verbs read
every row, so filter a vertical ADRS to one parameter first (OVRLRESP is a
PARAMCD value, not a column). The response values are the RECIST 1.1 codes
below, plus ``ND`` and ``UNK`` (no response); iRECIST codes are not
supported, and another value raises.

Usage
-----
    import fleet  # triggers registration

    ovr = adrs.filter(pl.col("PARAMCD") == "OVRLRESP")
    bor = (
        ovr.adam.onco
        .best_overall_response("BOR", source="AVALC", date_col="ADT",
                               reference_date="RANDDT", min_sd_days=42,
                               by=["USUBJID"])
        .to_frame()
        .select("USUBJID", "BOR")
        .unique()
    )
    ovr = (
        ovr.join(bor, on="USUBJID", how="left")
        .adam.onco
        .aval_resp("AVAL", source="AVALC")
        .tumor_response_flag("RSPFL", source="AVALC")
        .to_frame()
    )
"""

from __future__ import annotations

import warnings
from typing import Self

import polars as pl

from fleet.adam._mixins import SharedADaMVerbsMixin
from fleet.core.dtc import warn_on_collect
from fleet.core.exceptions import DerivationError
from fleet.core.joins import require_columns

# RECIST / RECIST-like response order (lower = more favourable)
_RESP_TO_NUM: dict[str, int] = {
    "CR": 1,
    "PR": 2,
    "SD": 3,
    "NON-CR/NON-PD": 4,
    "PD": 5,
    "NE": 6,
    "MISSING": 7,
}

_NUM_TO_RESP: dict[int, str] = {v: k for k, v in _RESP_TO_NUM.items()}

#: Values that carry no response: not done, unknown. They rank nothing.
_NO_RESPONSE = frozenset({"ND", "UNK"})


def _resp_num_expr(source: str) -> pl.Expr:
    """Return an expression mapping *source* to its RECIST numeric rank."""
    return pl.col(source).cast(pl.String).replace_strict(_RESP_TO_NUM, default=None)


def _check_columns(verb: str, names: list[str], cols: list[str]) -> None:
    """Raise a DerivationError that names the verb and each missing column."""
    require_columns(f"{verb}()", cols, names, where="the frame")


def _is_number(value: object) -> bool:
    """True for an int or a float; a bool is not a number here."""
    return isinstance(value, int | float) and not isinstance(value, bool)


def _check_responses(verb: str, values: pl.Series, extra: list | None = None) -> None:
    """Raise on a non-null response value that is not a known RECIST code or in *extra*.

    A numeric column with numeric *extra* values is compared as numbers:
    the known values are *extra* and the AVAL codes 1 to 7 of ``aval_resp``.
    As text, 1.0 is not equal to ``"1"``, so each number was unknown.
    """
    if extra and values.dtype.is_numeric() and all(_is_number(v) for v in extra):
        codes = {float(v) for v in [*extra, *_NUM_TO_RESP]}
        numbers = values.cast(pl.Float64).drop_nulls().unique().sort().to_list()
        unknown_codes = [v for v in numbers if v not in codes]
        if unknown_codes:
            raise DerivationError(
                f"{verb}(): unknown response values {unknown_codes}; known: the values of "
                f"responses= ({extra}) and the AVAL codes 1 to 7 of aval_resp. Recode them first."
            )
        return
    known = set(_RESP_TO_NUM) | _NO_RESPONSE | set(extra or [])
    unknown = sorted({v for v in values.cast(pl.String).drop_nulls() if v not in known})
    if unknown:
        raise DerivationError(
            f"{verb}(): unknown response values {unknown}; known: "
            f"{', '.join([*_RESP_TO_NUM, *sorted(_NO_RESPONSE)])}. Recode them first "
            "(trim blanks, upper case); iRECIST codes are not supported."
        )


def _as_date(verb: str, frame: pl.DataFrame, col: str) -> pl.Series:
    """Return *col* as Date; a text value that is not a complete date raises."""
    series = frame.get_column(col)
    if series.dtype == pl.Date:
        return series
    if isinstance(series.dtype, pl.Datetime):
        return series.dt.date()
    text = series.cast(pl.String)
    parsed = text.str.strptime(pl.Date, "%Y-%m-%d", strict=False)
    bad = text.filter(text.is_not_null() & parsed.is_null())
    if bad.len():
        raise DerivationError(
            f"{verb}(): {col} must be a complete date (YYYY-MM-DD); got '{bad[0]}'"
        )
    return parsed


def _warn_no_date(verb: str, frame: pl.DataFrame, grps: list[str], date_col: str) -> None:
    """Warn, with the group values, on records whose date is null: the verb does not read them."""
    no_date = frame.filter(pl.col(date_col).is_null())
    if no_date.height:
        rows = no_date.select(grps).unique(maintain_order=True).rows()
        shown = ", ".join(str(r[0] if len(r) == 1 else r) for r in rows[:5])
        shown += " ..." if len(rows) > 5 else ""
        warnings.warn(
            f"{verb}(): {grps} {shown} have an assessment with no date; it is not read. "
            "Impute the date first.",
            UserWarning,
            stacklevel=3,
        )


def _num_resp_expr(num_expr: pl.Expr) -> pl.Expr:
    """Return an expression mapping a numeric RECIST rank back to text."""
    return num_expr.replace_strict(_NUM_TO_RESP, default=None)


def _warn_response_data(scope: pl.DataFrame, grps: list[str]) -> None:
    """Warn on null responses, same-date assessments and CR followed by PR or SD."""

    def _groups(frame: pl.DataFrame) -> str:
        rows = frame.select(grps).unique(maintain_order=True).rows()
        shown = ", ".join(str(r[0] if len(r) == 1 else r) for r in rows[:5])
        return shown + (" ..." if len(rows) > 5 else "")

    checks = [
        (scope.filter(pl.col("__v").is_null()), "have a null response; it confirms nothing"),
        (
            scope.filter(pl.len().over([*grps, "__dt"]) > 1),
            "have two assessments on one date; their order is unknown",
        ),
        (
            scope.group_by(grps)
            .agg(
                (
                    pl.col("__dt").filter(pl.col("__v") == "CR").min()
                    < pl.col("__dt").filter(pl.col("__v").is_in(["PR", "SD"])).max()
                ).alias("__bad")
            )
            .filter(pl.col("__bad")),
            "have a CR followed by a PR or SD; check the assessments",
        ),
    ]
    for frame, text in checks:
        if frame.height:
            warnings.warn(
                f"confirmed_response_flag(): {grps} {_groups(frame)} {text}.",
                UserWarning,
                stacklevel=3,
            )


class OncoNamespace(SharedADaMVerbsMixin):
    """
    Immutable pipeline builder for ADaM oncology derivations.

    Inherits shared verbs from ``SharedADaMVerbsMixin``.
    Each verb returns a new ``OncoNamespace`` instance;
    ``to_frame()`` materialises the result.
    """

    # ------------------------------------------------------------------ #
    # 1. aval_resp — RECIST text → numeric                                #
    # ------------------------------------------------------------------ #

    def aval_resp(self, target: str, *, source: str) -> Self:
        """Map RECIST response text to numeric codes.

        Mapping: CR=1, PR=2, SD=3, NON-CR/NON-PD=4, PD=5, NE=6,
        MISSING=7.  ND, UNK and null give null; another value raises.

        Args:
            target: Name of the output numeric column.
            source: Column containing RECIST response text.

        Returns:
            Self: The namespace with *target* appended.

        Raises:
            DerivationError: If *source* holds a value that is not a known
                response code (for example ``"PR "``, ``"pr"`` or ``"iCPD"``).

        Examples:
            Map overall response to a numeric code::

                adrs = (
                    adrs.filter(pl.col("PARAMCD") == "OVRLRESP")
                    .adam.onco
                    .aval_resp("AVAL", source="AVALC")
                    .to_frame()
                )

        References:
            RECIST 1.1: Eisenhauer EA et al. New response evaluation criteria in solid
            tumours. Eur J Cancer. 2009;45(2):228-247. The numeric ranks follow
            admiralonco ``aval_resp`` (pharmaverse).
        """
        self._check_source("aval_resp", source)
        return self._chain(_resp_num_expr(source).cast(pl.Float64).alias(target))

    def _check_source(self, verb: str, source: str, extra: list | None = None) -> None:
        """Read the distinct values of *source* and raise on an unknown response."""
        if source in self._lazy.collect_schema().names():
            values = self._lazy.select(pl.col(source).unique()).collect().get_column(source)
            _check_responses(verb, values, extra)

    # ------------------------------------------------------------------ #
    # 2. tumor_response_flag — flag responders                            #
    # ------------------------------------------------------------------ #

    def tumor_response_flag(
        self,
        target: str,
        *,
        source: str,
        responses: list[str] | list[float] | None = None,
        flag_value: str = "Y",
    ) -> Self:
        """Flag records where *source* matches a target response.

        The values of *source* must be known response codes (RECIST 1.1,
        ``ND``, ``UNK``) or values of *responses*; another value raises.
        A numeric *source* (``AVAL``) with numeric *responses* is compared
        as numbers: the known values are *responses* and the AVAL codes
        1 to 7 of ``aval_resp``.

        Args:
            target: Name of the output flag column.
            source: Column containing response text, or the numeric code.
            responses: Values to flag (default ``["CR", "PR"]``).  Give
                numbers for a numeric *source* (``[1, 2]``).
            flag_value: Value to assign for matching records (default ``"Y"``).

        Returns:
            Self: The namespace with *target* appended.

        Raises:
            DerivationError: If *source* holds a value that is not a known
                response code and not in *responses*.

        Examples:
            Flag objective responders (CR or PR)::

                adrs = (
                    adrs.filter(pl.col("PARAMCD") == "OVRLRESP")
                    .adam.onco
                    .tumor_response_flag("RSPFL", source="AVALC")
                    .to_frame()
                )

        References:
            RECIST 1.1 (Eisenhauer EA et al. Eur J Cancer. 2009;45(2):228-247),
            section 4.4: CR and PR are the objective responses. The caller supplies
            the list for another endpoint, for example clinical benefit with SD
            (ADR-0009 keeps the verb as grandfathered); check the SAP.
        """
        rsp = responses if responses is not None else ["CR", "PR"]
        self._check_source("tumor_response_flag", source, rsp)
        return self._chain(
            pl.when(pl.col(source).is_in(rsp))
            .then(pl.lit(flag_value))
            .otherwise(pl.lit(None))
            .alias(target)
        )

    # ------------------------------------------------------------------ #
    # 3. best_overall_response — most favourable response per group       #
    # ------------------------------------------------------------------ #

    def best_overall_response(
        self,
        target: str,
        *,
        source: str,
        date_col: str,
        reference_date: str,
        min_sd_days: int,
        by: list[str] | None = None,
        stop_at_pd: bool = True,
    ) -> Self:
        """Derive best overall response (BOR) per group, up to the first PD.

        The most favourable response is the one with the lowest RECIST rank
        (CR < PR < SD < NON-CR/NON-PD < PD < NE < MISSING). An SD or
        NON-CR/NON-PD assessed before *reference_date* + *min_sd_days*, or
        with a null date, counts as NE. Assessments after the first PD of
        the group are not read: PD and then PR gives PD, as RECIST 1.1. In a
        group with a PD, a record with no date is not read, and the verb
        warns. ``stop_at_pd=False`` reads each record, for a SAP that counts a
        later response. The verb does not remove records after new
        anti-cancer therapy, and it
        reads every parameter, so filter a vertical ADRS to one PARAMCD
        first. A group whose rows hold no known response (null, ``ND``,
        ``UNK``) gets ``MISSING``. A subject with no row gets no value, so
        take the denominator from ADSL. An unknown value raises.

        Args:
            target: Name of the output column.
            source: Column containing RECIST response text.
            date_col: Assessment date column (Date or ISO text).
            reference_date: Start of the SD minimum, for example RANDDT or
                TRTSDT.
            min_sd_days: Protocol minimum duration of SD, in days. ``0``
                switches the rule off; *reference_date* is then not read.
            by: Partition columns (default ``["USUBJID"]``).
            stop_at_pd: ``True`` (default) reads no assessment after the
                first PD; ``False`` reads all of them.

        Returns:
            Self: The namespace with *target* appended.

        Raises:
            DerivationError: If *min_sd_days* is negative, or *source* holds
                a value that is not a known response code.

        Examples:
            Derive BOR per subject up to the first PD, with a 42-day SD minimum::

                ovr = adrs.filter(pl.col("PARAMCD") == "OVRLRESP")
                bor = (
                    ovr.adam.onco
                    .best_overall_response("BOR", source="AVALC",
                                           date_col="ADT",
                                           reference_date="RANDDT",
                                           min_sd_days=42, by=["USUBJID"])
                    .to_frame()
                    .select("USUBJID", "BOR")
                    .unique()
                )
                ovr = ovr.join(bor, on="USUBJID", how="left")

        References:
            RECIST 1.1 (Eisenhauer EA et al. Eur J Cancer. 2009;45(2):228-247),
            section 4.4: best overall response is the best response up to
            progression; section 4.4.3: SD must meet a protocol-specified
            minimum time from the reference date, else BOR is NE or PD. The
            ordering CR < PR < SD < NON-CR/NON-PD < PD < NE follows admiralonco
            ``derive_param_bor`` (``ADT >= reference + minimum``). This verb does
            not apply the confirmation requirement; see
            ``confirmed_response_flag``. ADR-0031, ADR-0082.
        """
        if min_sd_days < 0:
            raise DerivationError(
                f"best_overall_response(): min_sd_days={min_sd_days}. Give 0 or more days."
            )
        grps = by or ["USUBJID"]
        if source in self._lazy.collect_schema().names():
            _check_responses(
                "best_overall_response",
                self._lazy.select(pl.col(source).unique()).collect().get_column(source),
            )
        resp = pl.col(source).cast(pl.String)
        schema = self._lazy.collect_schema()

        def _day(col: str) -> pl.Expr:
            if schema.get(col) == pl.String:
                return pl.col(col).str.to_date("%Y-%m-%d", strict=True)
            return pl.col(col).cast(pl.Date)

        is_pd = resp == "PD"
        if min_sd_days:
            early = (
                _day(date_col) < _day(reference_date) + pl.duration(days=min_sd_days)
            ).fill_null(True)
            resp = (
                pl.when(resp.is_in(["SD", "NON-CR/NON-PD"]) & early)
                .then(pl.lit("NE"))
                .otherwise(resp)
            )
        rank = resp.replace_strict(_RESP_TO_NUM, default=None)
        if not stop_at_pd:
            best = _num_resp_expr(rank.min().over(grps)).fill_null("MISSING")
            return self._chain(best.alias(target))

        day = _day(date_col)
        first_pd = day.filter(is_pd).min().over(grps)
        read = first_pd.is_null() | (day <= first_pd).fill_null(False)
        best_num = pl.when(read).then(rank).min().over(grps)
        best = warn_on_collect(
            _num_resp_expr(best_num).fill_null("MISSING"),
            rank.is_not_null() & day.is_null() & (first_pd.is_not_null() | is_pd),
            lambda n, groups: (
                f"best_overall_response(): {n} assessment(s) have no {date_col}, so their place "
                f"before or after the first PD is not known ({grps[0]} {groups}). In a group with "
                "a dated PD they are not read; a PD with no date does not stop the later ones. "
                "Impute the date first."
            ),
            dtype=pl.String,
            shown=pl.col(grps[0]).cast(pl.String),
        )
        return self._chain(best.alias(target))

    # ------------------------------------------------------------------ #
    # 4. confirmed_response_flag — confirm response sustained N days      #
    # ------------------------------------------------------------------ #

    def confirmed_response_flag(
        self,
        target: str,
        *,
        source: str,
        date_col: str,
        confirmation_days: int = 28,
        responses: list[str] | None = None,
        by: list[str] | None = None,
        flag_value: str = "Y",
        max_nr_ne: int | None = 1,
        max_nr_sd: int | None = 0,
    ) -> Self:
        """Flag each CR or PR record that a later assessment confirms.

        A CR is confirmed by a CR at least *confirmation_days* later. A PR is
        confirmed by a CR or PR at least *confirmation_days* later. All
        assessments after the record, up to and including the first
        confirming one, must be CR or NE for a CR, and CR, PR, NE or SD for a
        PR, with at most *max_nr_ne* NE and at most *max_nr_sd* SD. For a PR,
        no PR may follow a CR in that window. Assessments after the first PD
        of a group are not read, so a ``filter_pd`` before the verb changes
        nothing. Only the confirmed record is flagged.

        The verb warns, with the group values, when a CR is followed by a PR
        or SD, when two assessments of a group have the same date, when
        *source* is null, and when a date is null (the record is not read).

        Args:
            target: Name of the output flag column.
            source: Column containing response text.
            date_col: Assessment date column (Date or ISO text).
            confirmation_days: Minimum gap in days (default ``28``).
            responses: Responses to confirm: ``["CR", "PR"]`` (default) or a
                subset of it.
            by: Partition columns (default ``["USUBJID"]``).
            flag_value: Value to assign (default ``"Y"``).
            max_nr_ne: Maximum number of NE assessments in the window
                (default ``1``). ``None`` gives no limit.
            max_nr_sd: Maximum number of SD assessments in the window of a
                PR (default ``0``). ``None`` gives no limit. SD never
                confirms a CR.

        Returns:
            Self: A fresh namespace wrapping the updated frame.

        Raises:
            DerivationError: If *responses* holds a value other than CR or PR,
                *confirmation_days* is negative, a column is missing, *source* holds an unknown response code,
                or a text date is not a complete date.

        Examples:
            Flag confirmed CR/PR responses::

                adrs = (
                    adrs.filter(pl.col("PARAMCD") == "OVRLRESP")
                    .adam.onco
                    .confirmed_response_flag(
                        "CRSPFL", source="AVALC", date_col="ADT",
                        confirmation_days=28, by=["USUBJID"])
                    .to_frame()
                )

        References:
            RECIST 1.1 (Eisenhauer EA et al. Eur J Cancer. 2009;45(2):228-247),
            section 4.4.3 Table 3, section 4.4.4 and the Appendix FAQ: a CR or PR
            is confirmed by a repeat assessment no less than 4 weeks later. The
            rules for NE and SD between the two follow the admiralonco
            ``crsp_y_cr`` and ``crsp_y_pr`` events (pharmaverse); SD between
            two PR is the ``accept_sd`` option of the deprecated
            ``derive_param_confirmed_resp``. RECIST does not fix them: check the
            SAP. ADR-0030.
        """
        rsp = responses if responses is not None else ["CR", "PR"]
        unknown = sorted(set(rsp) - {"CR", "PR"})
        if unknown or not rsp:
            raise DerivationError(
                f"confirmed_response_flag(): responses={rsp!r}. Only CR and PR can be "
                "confirmed; give ['CR', 'PR'] or a subset."
            )
        if confirmation_days < 0:
            raise DerivationError(
                f"confirmed_response_flag(): confirmation_days={confirmation_days}. Give 0 or more."
            )
        grps = by or ["USUBJID"]
        df = self.to_frame()
        _check_columns("confirmed_response_flag", df.columns, [*grps, date_col, source])
        df = df.with_row_index("__row")
        _check_responses("confirmed_response_flag", df.get_column(source))
        work = df.select(
            "__row",
            *grps,
            _as_date("confirmed_response_flag", df, date_col).alias("__dt"),
            pl.col(source).cast(pl.String).alias("__v"),
        )
        first_pd = (
            work.filter(pl.col("__v") == "PD")
            .group_by(grps)
            .agg(pl.col("__dt").min().alias("__pd"))
        )
        _warn_no_date("confirmed_response_flag", work, grps, "__dt")
        scope = (
            work.join(first_pd, on=grps, how="left", nulls_equal=True)
            .filter(pl.col("__pd").is_null() | (pl.col("__dt") <= pl.col("__pd")))
            .filter(pl.col("__dt").is_not_null())
            .drop("__pd")
        )
        _warn_response_data(scope, grps)

        anchors = scope.filter(pl.col("__v").is_in(rsp))
        later = scope.select(*grps, pl.col("__dt").alias("__dt_j"), pl.col("__v").alias("__v_j"))
        pairs = anchors.join(later, on=grps, how="inner", nulls_equal=True).filter(
            pl.col("__dt_j") > pl.col("__dt")
        )
        is_cr = pl.col("__v") == "CR"
        far = pl.col("__dt_j") >= pl.col("__dt") + pl.duration(days=confirmation_days)
        confirms = far & pl.when(is_cr).then(pl.col("__v_j") == "CR").otherwise(
            pl.col("__v_j").is_in(["CR", "PR"])
        )
        upper = pairs.filter(confirms).group_by("__row").agg(pl.col("__dt_j").min().alias("__up"))
        window = pairs.join(upper, on="__row").filter(pl.col("__dt_j") <= pl.col("__up"))

        v_j = pl.col("__v_j")
        n_ne = (v_j == "NE").sum()
        n_sd = (v_j == "SD").sum()
        allowed_pr = ["CR", "PR", "NE"] + (["SD"] if max_nr_sd != 0 else [])
        cr_ok = v_j.is_in(["CR", "NE"]).fill_null(False).all()
        pr_ok = v_j.is_in(allowed_pr).fill_null(False).all()
        no_pr_after_cr = (
            pl.col("__dt_j").filter(v_j == "CR").min() > pl.col("__dt_j").filter(v_j == "PR").max()
        ).fill_null(True)
        rule = pl.when(pl.col("__v").first() == "CR").then(cr_ok).otherwise(pr_ok & no_pr_after_cr)
        if max_nr_ne is not None:
            rule = rule & (n_ne <= max_nr_ne)
        if max_nr_sd is not None:
            rule = rule & (n_sd <= max_nr_sd)
        confirmed = (
            window.group_by("__row")
            .agg(rule.alias("__ok"))
            .filter(pl.col("__ok"))
            .select("__row", pl.lit(flag_value).alias(target))
        )
        out = df.drop(target, strict=False).join(confirmed, on="__row", how="left")
        from fleet.core.lineage import append_verb_node

        return append_verb_node(
            self._materialise_then(out.sort("__row").drop("__row")),
            target,
            "confirmed_response_flag",
            [source, date_col, *grps],
            {
                "target": target,
                "source": source,
                "date_col": date_col,
                "confirmation_days": confirmation_days,
                "responses": responses,
                "by": by,
                "flag_value": flag_value,
                "max_nr_ne": max_nr_ne,
                "max_nr_sd": max_nr_sd,
            },
        )

    # ------------------------------------------------------------------ #
    # 5. filter_pd — keep records up to first PD per group               #
    # ------------------------------------------------------------------ #

    def filter_pd(
        self,
        *,
        response_col: str,
        date_col: str,
        by: list[str] | None = None,
    ) -> Self:
        """Keep records up to and including the first PD per group.

        Groups without any PD observation are fully retained.  A record
        with no date is not read: it is dropped from a group with a PD, and
        the verb warns with the group values.  Materialises the pipeline
        before filtering.

        Args:
            response_col: Column containing response text.
            date_col: Assessment date column (Date, or complete ISO text).
            by: Partition columns (default ``["USUBJID"]``).

        Returns:
            Self: A fresh namespace wrapping the filtered frame.

        Raises:
            DerivationError: If a column is missing, *response_col* holds an
                unknown response code, or a text date is not complete.

        Examples:
            Filter to records up to first progressive disease::

                adrs = (
                    adrs.filter(pl.col("PARAMCD") == "OVRLRESP")
                    .adam.onco
                    .filter_pd(response_col="AVALC", date_col="ADT",
                               by=["USUBJID"])
                    .to_frame()
                )

        References:
            admiralonco ``filter_pd`` (pharmaverse): records up to and including the
            first progressive disease, as RECIST 1.1 uses for response endpoints.
        """
        grps = by or ["USUBJID"]
        df = self.to_frame()
        _check_columns("filter_pd", df.columns, [*grps, response_col, date_col])
        _check_responses("filter_pd", df.get_column(response_col))
        work = df.with_columns(_as_date("filter_pd", df, date_col).alias("_dt"))
        _warn_no_date("filter_pd", work, grps, "_dt")

        # First PD date per group
        pd_dates = (
            work.filter(pl.col(response_col).cast(pl.String) == "PD")
            .group_by(grps)
            .agg(pl.col("_dt").min().alias("_first_pd"))
        )

        joined = work.join(pd_dates, on=grps, how="left", nulls_equal=True)
        filtered = joined.filter(
            pl.col("_first_pd").is_null() | (pl.col("_dt") <= pl.col("_first_pd"))
        ).drop("_first_pd", "_dt")

        from fleet.core.lineage import record_row_step

        return record_row_step(self._materialise_then(filtered), "filter_pd", {})
