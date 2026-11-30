"""Flag / criterion verbs shared by SDTM and ADaM namespaces.

``FlagCriterionMixin`` provides ``flag()`` (with its discoverable
``flag_first`` / ``flag_last`` / ``flag_extreme`` / ``flag_exists`` /
``flag_relative`` wrappers) and ``criterion()`` to any namespace that
exposes ``_chain()`` / ``_materialise_then()`` / ``_with_lazy()``.

Both the SDTM namespace (``df.sdtm``) and all ADaM namespaces inherit
from this mixin.  The keyword criteria modes are implemented as pure
Polars window/join expressions, so they stay lazy and vectorised.
"""

from __future__ import annotations

import difflib
import re
import warnings
from typing import Literal, Self

import polars as pl

from fleet.core.exceptions import DerivationError, VerbUsageError
from fleet.core.joins import require_columns, require_frames

#: Built-in shortcut keywords accepted by ``flag(criteria=...)``.
_FLAG_CRITERIA_KEYWORDS: frozenset[str] = frozenset(
    {
        "first",
        "last",
        "max",
        "min",
        "exists",
        "before",
        "after",
        "exists_after",
        "exists_before",
    }
)

#: Which flag() parameters are consumed by each criteria mode.  A
#: parameter passed with a non-default value outside its modes raises
#: ``VerbUsageError`` instead of being silently ignored.
_FLAG_MODE_PARAMS: dict[str, frozenset[str]] = {
    "by": frozenset({"first", "last", "max", "min", "before", "after"}),
    "order_by": frozenset(
        {"first", "last", "max", "min", "before", "after", "exists_after", "exists_before"}
    ),
    "value_col": frozenset({"max", "min"}),
    "where": frozenset({"first", "last", "max", "min", "expression"}),
    "from_dataset": frozenset({"exists", "exists_after", "exists_before"}),
    "on": frozenset({"exists", "exists_after", "exists_before"}),
    "source_filter": frozenset({"exists", "exists_after", "exists_before"}),
    "condition": frozenset({"before", "after", "exists_after", "exists_before"}),
    "inclusive": frozenset({"before", "after"}),
    "flag_no_ref_groups": frozenset({"before", "after"}),
    "flag_all": frozenset({"first", "last"}),
    "false_value": frozenset(
        {"first", "last", "max", "min", "exists", "before", "after", "expression"}
    ),
}

#: Defaults used to detect explicitly-passed parameters (identity check).
_FLAG_PARAM_DEFAULTS: dict[str, object] = {
    "by": None,
    "order_by": None,
    "value_col": None,
    "where": None,
    "from_dataset": None,
    "on": None,
    "source_filter": None,
    "condition": None,
    "inclusive": True,
    "flag_no_ref_groups": True,
    "flag_all": False,
    "false_value": None,
}


class FlagCriterionMixin:
    """Mixin providing ``flag()``, its wrappers, and ``criterion()``.

    Both SDTM (``df.sdtm``) and all ADaM namespaces inherit from this
    mixin.  The methods rely on ``_chain()``, ``_with_lazy()`` and
    ``_materialise_then()`` which every concrete namespace class must
    provide.
    """

    _lazy: pl.LazyFrame

    # Subclasses must provide these — declared here for type-checker only.
    def _chain(self, *exprs: pl.Expr, verb: str | None = None) -> Self: ...  # noqa: E704
    def _materialise_then(self, df: pl.DataFrame) -> Self: ...  # noqa: E704
    def _with_lazy(self, lf: pl.LazyFrame) -> Self: ...  # noqa: E704

    # ------------------------------------------------------------------ #
    # Flag — generalised "Y" / null flagging                               #
    # ------------------------------------------------------------------ #

    def flag(
        self,
        target: str,
        *,
        criteria: str | pl.Expr,
        by: str | list[str] | None = None,
        order_by: str | list[str] | None = None,
        value_col: str | None = None,
        where: str | pl.Expr | None = None,
        from_dataset: pl.DataFrame | list[pl.DataFrame] | None = None,
        on: list[str] | None = None,
        source_filter: str | pl.Expr | None = None,
        condition: str | pl.Expr | None = None,
        inclusive: bool = True,
        flag_no_ref_groups: bool = True,
        flag_all: bool = False,
        flag_value: str = "Y",
        false_value: str | None = None,
    ) -> Self:
        """Set *target* to *flag_value* for records matching *criteria*.

        Supports row-level boolean expressions and built-in shortcuts:

        - ``"first"`` / ``"last"`` — rank-based edge detection within groups.
        - ``"max"`` / ``"min"`` — value-based extreme within groups.
        - ``"exists"`` — set-membership from external dataset(s).
        - ``"before"`` / ``"after"`` — relative to a landmark condition.
        - ``"exists_after"`` / ``"exists_before"`` — temporal/self-join flag.

        Parameters that are irrelevant to the selected criteria mode
        raise :class:`~fleet.core.exceptions.VerbUsageError` instead of
        being silently ignored.  The ``flag_first`` / ``flag_last`` /
        ``flag_extreme`` / ``flag_exists`` / ``flag_relative`` wrappers
        expose each mode with only its own parameters.

        Args:
            target: Name of the output flag column.
            criteria: A Polars expression, or one of ``"first"``,
                ``"last"``, ``"max"``, ``"min"``, ``"exists"``,
                ``"before"``, ``"after"``, ``"exists_after"``,
                ``"exists_before"``.
            by: Partition columns, one name or a list (default
                ``["USUBJID"]``), for
                ``"first"``/``"last"``, ``"max"``/``"min"`` and
                ``"before"``/``"after"``.  An expression flags each row
                on its own, so *by* raises there and in the exists modes.
            order_by: Sort column(s) required for ``"first"``/``"last"``
                and ``"before"``/``"after"``.  For ``"max"``/``"min"`` it
                is optional: the records at the extreme value compete on it,
                and the first one gets the flag (with no *order_by*, each
                one gets the flag, with a warning).  On a tie among candidates,
                ``"last"`` takes the last input record and ``"first"`` the
                first (SAS ``LAST.``/``FIRST.``); add a sequence variable
                to remove the dependence on input order.  For
                ``"first"``/``"last"`` and ``"before"``/``"after"`` a missing
                value sorts last in each key, as admiral (ADR-0020):
                ``"last"`` takes a record with a missing key, ``"first"``
                takes one only when every candidate misses it, and such a
                record is after the landmark.  SAS sorts a missing value
                first, so a QC program with PROC SORT differs on such a
                group.  ``"before"``/``"after"`` warn when records tie on
                *by* and *order_by*.
                ``"exists_after"``/``"exists_before"`` take one column
                only; build one ordered key (ADTM) for date and time.
            value_col: Value column required for ``"max"``/``"min"``.
            where: Optional pre-filter — only matching rows are candidates;
                rows that fail it take no part, even on a tie.
            from_dataset: External dataset(s) for ``"exists"`` and
                ``"exists_after"``/``"exists_before"`` criteria.
            on: Join key columns for ``"exists"`` criteria.
            source_filter: Filter applied to *from_dataset* before key
                extraction or join; an expression string is parsed as
                *where* is.
            condition: Boolean expression (or expression string) identifying landmark rows for
                ``"before"``/``"after"`` or the current-row condition for
                ``"exists_after"``/``"exists_before"``.
            inclusive: Whether the landmark row itself is included in the
                flag (for ``"before"``/``"after"``). Default ``True``.
            flag_no_ref_groups: If ``False``, groups without a landmark
                condition match get ``None`` instead of being flagged
                (for ``"before"``/``"after"``). Default ``True``.
            flag_all: If ``True``, all tied extreme values receive the
                flag (for ``"first"``/``"last"``). Default ``False``.
            flag_value: Value to assign when condition is met (default
                ``"Y"``).
            false_value: Value to assign when condition is not met.
                Default ``None`` (null).

        Returns:
            Self: The namespace with *target* appended; call
                ``.to_frame()`` to materialise.

        Raises:
            VerbUsageError: When a parameter irrelevant to the selected
                criteria mode is passed.
            DerivationError: When a mode-required parameter is missing,
                or a bare-identifier *criteria* matches neither a
                keyword nor a column.

        References:
            admiral ``derive_var_extreme_flag`` (pharmaverse): the order of
            ``"first"``/``"last"``, a missing value last in each key (ADR-0020).
            admiral ``derive_var_relative_flag``: the same order for
            ``"before"``/``"after"``.

        Examples:
            First observation per group::

                advs = (
                    vs_raw.adam
                    .flag("ABLFL", criteria="first", order_by="AVISITN",
                          by=["USUBJID", "PARAMCD"])
                    .to_frame()
                )

            Existence flag from external dataset::

                adsl = (
                    dm.adam.adsl
                    .flag("VSEVALFL", criteria="exists",
                          from_dataset=advs, on=["USUBJID"],
                          source_filter=pl.col("AVISIT") == "BASELINE")
                    .to_frame()
                )

            Relative flag — before first PD::

                result = (
                    response.adam
                    .flag("ANL02FL", criteria="before",
                          condition=pl.col("AVALC") == "PD",
                          order_by="AVISITN", by=["USUBJID"],
                          inclusive=True)
                    .to_frame()
                )

            Population flag from the treatment start date (a population
            flag is never blank, so non-members get ``"N"``)::

                adsl = (
                    adsl.adam.adsl
                    .flag("SAFFL", criteria=pl.col("TRTSDT").is_not_null(),
                          false_value="N")
                    .to_frame()
                )
        """
        from fleet.sdtm.utils import parse_expression

        grps = [by] if isinstance(by, str) else list(by or ["USUBJID"])
        order_cols: list[str] | None = None
        if order_by is not None:
            order_cols = [order_by] if isinstance(order_by, str) else list(order_by)

        criteria_lower = criteria.lower() if isinstance(criteria, str) else None
        mode = criteria_lower if criteria_lower in _FLAG_CRITERIA_KEYWORDS else "expression"
        if mode == "expression":
            # Keyword typos ("frist") must surface as a did-you-mean error
            # before any parameter validation blames the wrong thing.
            self._check_flag_criteria_typo(target, criteria)
        self._validate_flag_params(
            target,
            criteria,
            mode,
            {
                "by": by,
                "order_by": order_by,
                "value_col": value_col,
                "where": where,
                "from_dataset": from_dataset,
                "on": on,
                "source_filter": source_filter,
                "condition": condition,
                "inclusive": inclusive,
                "flag_no_ref_groups": flag_no_ref_groups,
                "flag_all": flag_all,
                "false_value": false_value,
            },
        )

        where_expr: pl.Expr | None = None
        if where is not None:
            where_expr = where if isinstance(where, pl.Expr) else parse_expression(str(where))
            self._refuse_nan(f"flag('{target}')", where_expr)
        # A string condition or source filter is parsed as where= is.
        if isinstance(condition, str):
            condition = parse_expression(condition, self._lazy.collect_schema())
        if isinstance(source_filter, str):
            source_filter = parse_expression(source_filter)

        false_lit = pl.lit(false_value) if false_value is not None else pl.lit(None)

        if mode in ("first", "last"):
            return self._flag_ranked(
                target,
                criteria_lower=mode,
                grps=grps,
                order_cols=order_cols,
                where_expr=where_expr,
                flag_all=flag_all,
                flag_value=flag_value,
                false_lit=false_lit,
            )
        elif mode in ("max", "min"):
            return self._flag_extreme(
                target,
                criteria_lower=mode,
                grps=grps,
                value_col=value_col,
                order_cols=order_cols,
                where_expr=where_expr,
                flag_value=flag_value,
                false_lit=false_lit,
            )
        elif mode == "exists":
            return self._flag_exists(
                target,
                grps=grps,
                from_dataset=from_dataset,
                on=on,
                source_filter=source_filter,
                flag_value=flag_value,
                false_lit=false_lit,
            )
        elif mode in ("before", "after"):
            return self._flag_relative(
                target,
                criteria_lower=mode,
                grps=grps,
                order_cols=order_cols,
                condition=condition,
                inclusive=inclusive,
                flag_no_ref_groups=flag_no_ref_groups,
                flag_value=flag_value,
                false_value=false_value,
            )
        elif mode in ("exists_after", "exists_before"):
            return self._flag_temporal_exists(
                target,
                criteria_lower=mode,
                from_dataset=from_dataset,
                on=on,
                order_cols=order_cols,
                condition=condition,
                source_filter=source_filter,
                flag_value=flag_value,
            )
        else:
            return self._flag_expression(
                target,
                criteria=criteria,
                where_expr=where_expr,
                flag_value=flag_value,
                false_lit=false_lit,
            )

    # ------------------------------------------------------------------ #
    # Discoverable per-mode wrappers                                       #
    # ------------------------------------------------------------------ #

    def flag_first(
        self,
        target: str,
        *,
        order_by: str | list[str],
        by: str | list[str] | None = None,
        where: str | pl.Expr | None = None,
        flag_all: bool = False,
        flag_value: str = "Y",
        false_value: str | None = None,
    ) -> Self:
        """Flag the first record per group (``flag(criteria="first")``).

        Args:
            target: Name of the output flag column.
            order_by: Sort column(s) defining "first" within each group.
                A tie goes to the first input record.  A missing value sorts
                last, as admiral: it is first only when every candidate
                misses it.
            by: Partition columns, one name or a list (default ``["USUBJID"]``).
            where: Optional pre-filter — only matching rows are candidates.
            flag_all: Flag every tied extreme record instead of one.
            flag_value: Value assigned to flagged records (default ``"Y"``).
            false_value: Value assigned otherwise (default null).

        Returns:
            Self: The namespace with *target* appended; call
                ``.to_frame()`` to materialise.

        Examples:
            Baseline flag on the first visit per subject/parameter::

                advs = (
                    vs_raw.adam
                    .flag_first("ABLFL", order_by="AVISITN",
                                by=["USUBJID", "PARAMCD"])
                    .to_frame()
                )
        """
        return self.flag(
            target,
            criteria="first",
            order_by=order_by,
            by=by,
            where=where,
            flag_all=flag_all,
            flag_value=flag_value,
            false_value=false_value,
        )

    def flag_last(
        self,
        target: str,
        *,
        order_by: str | list[str],
        by: str | list[str] | None = None,
        where: str | pl.Expr | None = None,
        flag_all: bool = False,
        flag_value: str = "Y",
        false_value: str | None = None,
    ) -> Self:
        """Flag the last record per group (``flag(criteria="last")``).

        Args:
            target: Name of the output flag column.
            order_by: Sort column(s) defining "last" within each group.
                A tie goes to the last input record.  A missing value sorts
                last, as admiral, so a record with a missing key is last.
            by: Partition columns, one name or a list (default ``["USUBJID"]``).
            where: Optional pre-filter — only matching rows are candidates.
            flag_all: Flag every tied extreme record instead of one.
            flag_value: Value assigned to flagged records (default ``"Y"``).
            false_value: Value assigned otherwise (default null).

        Returns:
            Self: The namespace with *target* appended; call
                ``.to_frame()`` to materialise.

        Examples:
            Last analysis-eligible record per subject/parameter::

                advs = (
                    vs_raw.adam
                    .flag_last("ANL01FL", order_by="ADT",
                               by=["USUBJID", "PARAMCD"])
                    .to_frame()
                )
        """
        return self.flag(
            target,
            criteria="last",
            order_by=order_by,
            by=by,
            where=where,
            flag_all=flag_all,
            flag_value=flag_value,
            false_value=false_value,
        )

    def flag_extreme(
        self,
        target: str,
        *,
        value_col: str,
        mode: Literal["max", "min"] = "max",
        by: str | list[str] | None = None,
        order_by: str | list[str] | None = None,
        where: str | pl.Expr | None = None,
        flag_value: str = "Y",
        false_value: str | None = None,
    ) -> Self:
        """Flag the extreme-valued record per group (``criteria="max"/"min"``).

        Args:
            target: Name of the output flag column.
            value_col: Column whose extreme value is flagged.
            mode: ``"max"`` (default) or ``"min"``.
            by: Partition columns, one name or a list (default ``["USUBJID"]``).
            order_by: Sort column(s) that choose one record when several
                records have the extreme value: the first of them in this
                order gets the flag, as ``flag_first`` (a missing value
                last, then input order).  With no *order_by*, each tied
                record gets the flag and the verb warns with the count of
                tied groups.
            where: Optional pre-filter — only matching rows are candidates.
            flag_value: Value assigned to flagged records (default ``"Y"``).
            false_value: Value assigned otherwise (default null).

        Returns:
            Self: The namespace with *target* appended; call
                ``.to_frame()`` to materialise.

        References:
            ADaMIG 1.3, section 3.3.8: an analysis flag (ANLzzFL) selects
            one record for an analysis.  admiral ``derive_var_extreme_flag``
            with ``order = exprs(desc(AVAL), AVISITN), mode = "first"``.
            ADR-0013: one flagged record per group.

        Examples:
            Worst-severity record per subject and term, the first in time
            on a tie::

                adae = (
                    ae_df.adam.occds
                    .flag_extreme("ANL01FL", value_col="AESEVN",
                                  by=["USUBJID", "AETERM"],
                                  order_by=["ASTDT", "AESEQ"])
                    .to_frame()
                )
        """
        return self.flag(
            target,
            criteria=mode,
            value_col=value_col,
            by=by,
            order_by=order_by,
            where=where,
            flag_value=flag_value,
            false_value=false_value,
        )

    def flag_exists(
        self,
        target: str,
        *,
        from_dataset: pl.DataFrame | list[pl.DataFrame],
        on: list[str],
        source_filter: str | pl.Expr | None = None,
        flag_value: str = "Y",
        false_value: str | None = None,
    ) -> Self:
        """Flag records with a match in external dataset(s) (``criteria="exists"``).

        Args:
            target: Name of the output flag column.
            from_dataset: External dataset(s) to look up keys in.
            on: Join key columns.
            source_filter: Filter applied to *from_dataset* before key
                extraction.
            flag_value: Value assigned when a match exists (default ``"Y"``).
            false_value: Value assigned otherwise (default null).

        Returns:
            Self: The namespace with *target* appended; call
                ``.to_frame()`` to materialise.

        Examples:
            Subjects with a baseline vital-signs record::

                adsl = (
                    dm.adam.adsl
                    .flag_exists("VSEVALFL", from_dataset=advs,
                                 on=["USUBJID"],
                                 source_filter=pl.col("AVISIT") == "BASELINE")
                    .to_frame()
                )
        """
        return self.flag(
            target,
            criteria="exists",
            from_dataset=from_dataset,
            on=on,
            source_filter=source_filter,
            flag_value=flag_value,
            false_value=false_value,
        )

    def flag_relative(
        self,
        target: str,
        *,
        when: Literal["before", "after"],
        condition: str | pl.Expr,
        order_by: str | list[str],
        by: str | list[str] | None = None,
        inclusive: bool = True,
        flag_no_ref_groups: bool = True,
        flag_value: str = "Y",
        false_value: str | None = None,
    ) -> Self:
        """Flag records before/after a landmark (``criteria="before"/"after"``).

        Args:
            target: Name of the output flag column.
            when: ``"before"`` or ``"after"`` the first landmark record.
            condition: Boolean expression identifying landmark rows.
            order_by: Sort column(s) defining record order within groups.
                A missing value sorts last, as admiral (ADR-0020), so a
                record with a missing key is after the landmark.  Records
                that tie on *by* and *order_by* keep their input order, and
                the verb warns with their count: add a key (``--SEQ``).
            by: Partition columns, one name or a list (default ``["USUBJID"]``).
            inclusive: Whether the landmark row itself is flagged.
            flag_no_ref_groups: If ``True`` (default), every record of a
                group with no landmark gets *flag_value*, in both
                directions, as admiral ``derive_var_relative_flag``.  Pass
                ``False`` for a post-event flag, so that such a group gets
                *false_value*.
            flag_value: Value assigned to flagged records (default ``"Y"``).
            false_value: Value assigned otherwise (default null).

        Returns:
            Self: The namespace with *target* appended; call
                ``.to_frame()`` to materialise.

        References:
            admiral ``derive_var_relative_flag`` (pharmaverse): the order,
            a missing value last (ADR-0020), and the tie warning.

        Examples:
            Analysis flag for records up to first disease progression::

                adrs = (
                    rs_df.adam
                    .flag_relative("ANL02FL", when="before",
                                   condition=pl.col("AVALC") == "PD",
                                   order_by="AVISITN", by=["USUBJID"])
                    .to_frame()
                )
        """
        return self.flag(
            target,
            criteria=when,
            condition=condition,
            order_by=order_by,
            by=by,
            inclusive=inclusive,
            flag_no_ref_groups=flag_no_ref_groups,
            flag_value=flag_value,
            false_value=false_value,
        )

    # ------------------------------------------------------------------ #
    # Internal validation / dispatch helpers                               #
    # ------------------------------------------------------------------ #

    def _validate_flag_params(
        self,
        target: str,
        criteria: str | pl.Expr,
        mode: str,
        passed: dict[str, object],
    ) -> None:
        """Reject parameters that the selected criteria mode does not use."""
        irrelevant = [
            name
            for name, value in passed.items()
            if value is not _FLAG_PARAM_DEFAULTS[name] and mode not in _FLAG_MODE_PARAMS[name]
        ]
        if not irrelevant:
            return
        crit_repr = repr(criteria) if isinstance(criteria, str) else "<expression>"
        raise VerbUsageError(
            f"flag('{target}', criteria={crit_repr}): parameter(s) "
            f"{', '.join(sorted(irrelevant))} are not used by criteria mode "
            f"'{mode}' and would be silently ignored. Remove them, or pick the "
            "matching mode (see flag_first/flag_last/flag_extreme/flag_exists/"
            "flag_relative for per-mode signatures)."
        )

    def _check_flag_criteria_typo(self, target: str, criteria: str | pl.Expr) -> None:
        """Reject bare-identifier criteria that match neither keyword nor column.

        A string like ``"frist"`` would otherwise fall through to
        expression parsing and blame a nonexistent *column* when the user
        typo'd a *keyword*.  Reports both interpretations.
        """
        if not isinstance(criteria, str):
            return
        bare = criteria.strip()
        if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", bare):
            return
        schema_names = self._lazy.collect_schema().names()
        if bare in schema_names:
            return
        parts = [
            f"flag('{target}', criteria={criteria!r}): {bare!r} is neither a "
            "criteria keyword nor a column in the frame."
        ]
        kw_hit = difflib.get_close_matches(bare.lower(), sorted(_FLAG_CRITERIA_KEYWORDS), n=1)
        if kw_hit:
            parts.append(f"Did you mean criteria='{kw_hit[0]}'?")
        col_hit = difflib.get_close_matches(bare, schema_names, n=1)
        if col_hit:
            parts.append(f"Or the column '{col_hit[0]}'?")
        parts.append(f"Valid keywords: {sorted(_FLAG_CRITERIA_KEYWORDS)}.")
        raise DerivationError(" ".join(parts))

    def _refuse_nan(self, label: str, condition: pl.Expr, *, or_false: bool = False) -> None:
        """Stop when *condition* is true on a record with NaN in a column it reads (ADR-0064).

        Polars orders NaN above each number, so ``AVAL > 100`` is true for
        NaN; SAS and R read the value as missing.  The verb cannot rewrite the
        condition, so it reads the columns and stops.  A condition that
        handles NaN itself (``is_not_nan()``, ``fill_nan(None)``) is not true
        on these records and runs.

        With *or_false* a false result stops too: ``criterion`` writes "N"
        for false, and a criterion on a missing value is missing (ADR-0033),
        so only a null result (``fill_nan(None)``) is right there.
        """
        schema = self._lazy.collect_schema()
        cols = [
            c
            for c in dict.fromkeys(condition.meta.root_names())
            if c in schema and schema[c].is_float()
        ]
        if not cols:
            return
        result = condition.cast(pl.Boolean)
        hit = result.is_not_null() if or_false else result.fill_null(False)
        counts = (
            self._lazy.select([(pl.col(c).is_nan() & hit).sum().alias(c) for c in cols])
            .collect()
            .row(0, named=True)
        )
        bad = {c: n for c, n in counts.items() if n}
        if bad:
            gives = "gives true or false" if or_false else "is true"
            raise DerivationError(
                f"{label}: the condition {gives} on records with a NaN value {bad}. Polars "
                "orders NaN above each number, so 'AVAL > 100' is true for NaN. Make them "
                "missing first: derivation('AVAL', expression=pl.col('AVAL').fill_nan(None))."
            )

    def _flag_ranked(
        self,
        target,
        *,
        criteria_lower,
        grps,
        order_cols,
        where_expr,
        flag_all,
        flag_value,
        false_lit,
    ) -> Self:
        """Handle first/last rank-based flag criteria.

        The order is admiral's (``dplyr::arrange``): ascending on each key,
        a missing value last, then input order.  ``"first"`` takes the first
        record of that order and ``"last"`` the last one, so a record with a
        missing key is the last record, and it is first only when every
        candidate of the group misses that key.
        """
        if not order_cols:
            raise DerivationError(f"flag criteria='{criteria_lower}' requires order_by.")
        last = criteria_lower == "last"
        eligible = pl.lit(True) if where_expr is None else where_expr.fill_null(False)

        if flag_all:
            # "last" reads admiral's order backwards: descending, so missing values come first.
            def ordered(expr: pl.Expr) -> pl.Expr:
                return expr.over(
                    grps,
                    order_by=[*order_cols, pl.int_range(pl.len()).alias("__tie")],
                    descending=last,
                    nulls_last=not last,
                )

            # Every candidate whose keys equal the winner's, a missing value equal to a missing one.
            row_cond = eligible & pl.all_horizontal(
                pl.col(c).eq_missing(ordered(pl.col(c).filter(eligible).first()))
                for c in order_cols
            )
        else:
            # One global sort instead of an ordered window: a window is slow with many
            # small groups (issue #207). Candidates go to the end of their group for
            # "last", to the front for "first"; a tie keeps input order.
            # is_null() before each key puts a missing value last, whatever the key type.
            null_keys = [
                k
                for i, c in enumerate(order_cols)
                for k in (pl.col(c).is_null().alias(f"__null_{i}"), pl.col(c))
            ]
            position = pl.int_range(pl.len())
            sort_keys = [*grps, eligible if last else ~eligible, *null_keys, position]
            group = pl.struct(grps).sort_by(sort_keys)
            edge = group.is_last_distinct() if last else group.is_first_distinct()
            row_cond = edge.sort_by(position.sort_by(sort_keys)) & eligible
        expr = pl.when(row_cond).then(pl.lit(flag_value)).otherwise(false_lit).alias(target)
        return self._chain(expr, verb="flag")

    def _flag_extreme(
        self,
        target,
        *,
        criteria_lower,
        grps,
        value_col,
        order_cols,
        where_expr,
        flag_value,
        false_lit,
    ) -> Self:
        """Handle max/min value-based extreme flag criteria.

        With *order_cols*, the records at the extreme value compete on that
        order in ``_flag_ranked``, so one record per group gets the flag.
        """
        if not value_col:
            raise DerivationError(f"flag criteria='{criteria_lower}' requires value_col.")
        if where_expr is not None:
            masked_val = pl.when(where_expr).then(pl.col(value_col)).otherwise(pl.lit(None))
            agg_val = (
                masked_val.max().over(grps)
                if criteria_lower == "max"
                else masked_val.min().over(grps)
            )
            row_cond = where_expr & (pl.col(value_col) == agg_val)
        else:
            agg_val = (
                pl.col(value_col).max().over(grps)
                if criteria_lower == "max"
                else pl.col(value_col).min().over(grps)
            )
            row_cond = pl.col(value_col) == agg_val
        if order_cols:
            return self._flag_ranked(
                target,
                criteria_lower="first",
                grps=grps,
                order_cols=order_cols,
                where_expr=row_cond,
                flag_all=False,
                flag_value=flag_value,
                false_lit=false_lit,
            )
        n_tied = (
            self._lazy.filter(row_cond)
            .group_by(grps)
            .len()
            .filter(pl.col("len") > 1)
            .select(pl.len())
            .collect()
            .item()
        )
        if n_tied:
            warnings.warn(
                f"flag('{target}', criteria='{criteria_lower}'): {n_tied} group(s) have more "
                "than one record at the extreme value, and each one gets the flag. Give "
                "order_by= to flag one record.",
                stacklevel=4,
            )
        expr = pl.when(row_cond).then(pl.lit(flag_value)).otherwise(false_lit).alias(target)
        return self._chain(expr, verb="flag")

    def _flag_exists(
        self,
        target,
        *,
        grps,
        from_dataset,
        on,
        source_filter,
        flag_value,
        false_lit,
    ) -> Self:
        """Handle exists set-membership flag criteria."""
        if from_dataset is None or on is None:
            raise DerivationError("flag criteria='exists' requires from_dataset and on.")
        require_frames(f"flag('{target}', criteria='exists')", from_dataset)
        datasets = from_dataset if isinstance(from_dataset, list) else [from_dataset]
        on = [on] if isinstance(on, str) else list(on)
        for ds in datasets:
            require_columns(
                f"flag('{target}', criteria='exists', on=...)", on, ds.columns, where="from_dataset"
            )
        key_frames: list[pl.DataFrame] = []
        for ds in datasets:
            keys = [on] if isinstance(on, str) else list(on)
            require_columns(
                f"flag('{target}', criteria='exists')", keys, ds.columns, where="from_dataset"
            )
            filtered = ds
            if source_filter is not None:
                filtered = ds.filter(source_filter)
            key_frames.append(filtered.select(on).unique())
        all_keys = pl.concat(key_frames).unique()

        if len(on) == 1:
            is_member = pl.col(on[0]).is_in(all_keys[on[0]].implode(), nulls_equal=True)
        else:
            is_member = pl.struct(on).is_in(
                all_keys.select(pl.struct(on)).to_series().implode(), nulls_equal=True
            )
        expr = pl.when(is_member).then(pl.lit(flag_value)).otherwise(false_lit).alias(target)
        return self._chain(expr, verb="flag")

    def _flag_relative(
        self,
        target,
        *,
        criteria_lower,
        grps,
        order_cols,
        condition,
        inclusive,
        flag_no_ref_groups,
        flag_value,
        false_value,
    ) -> Self:
        """Handle before/after relative-to-landmark flag criteria (one window).

        The condition is evaluated into a temporary column first, so a
        condition with its own ``.over()`` is not nested in the window;
        the row position and the landmark then come from one
        ``over(by, order_by=...)``.  Lineage keeps the condition columns.
        """
        import dataclasses

        if condition is None:
            raise DerivationError(f"flag criteria='{criteria_lower}' requires condition.")
        if not order_cols:
            raise DerivationError(f"flag criteria='{criteria_lower}' requires order_by.")
        # A NaN record must not be the landmark (ADR-0064).
        self._refuse_nan(f"flag('{target}')", condition)

        keys = [*grps, *order_cols]
        n_rows, n_keys = self._lazy.select(pl.len(), pl.struct(keys).n_unique()).collect().row(0)
        if n_keys < n_rows:
            warnings.warn(
                f"flag('{target}', criteria='{criteria_lower}'): {n_rows - n_keys} record(s) "
                f"tie on {keys}. A tie keeps the input row order, so the flag of a record "
                "that ties with the landmark depends on that order. Add a key to order_by.",
                stacklevel=4,
            )

        tmp = "__flag_landmark__"
        staged = self._with_lazy(self._lazy.with_columns(condition.cast(pl.Boolean).alias(tmp)))
        pos = pl.int_range(pl.len())
        landmark = pl.when(pl.col(tmp)).then(pos).otherwise(None).min()

        norm_false = pl.lit(false_value) if false_value else pl.lit(None, dtype=pl.String)
        no_ref = pl.lit(flag_value) if flag_no_ref_groups else norm_false
        # A missing value sorts last, as _flag_ranked and admiral (ADR-0020).
        null_keys = [
            k
            for i, c in enumerate(order_cols)
            for k in (pl.col(c).is_null().alias(f"__null_{i}"), pl.col(c))
        ]
        if criteria_lower == "before":
            flagged = (pos <= landmark) if inclusive else (pos < landmark)
        else:
            flagged = (pos >= landmark) if inclusive else (pos > landmark)

        expr = (
            pl.when(landmark.is_null())
            .then(no_ref)
            .when(flagged)
            .then(pl.lit(flag_value))
            .otherwise(norm_false)
            .over(grps, order_by=[*null_keys, pl.int_range(pl.len()).alias("__tie")])
            .alias(target)
        )
        out = staged._chain(expr, verb="flag")
        lineage = list(out._lineage)
        node = lineage[-1]
        roots = [c for c in condition.meta.root_names() if c not in node.sources]
        lineage[-1] = dataclasses.replace(
            node, sources=[*(s for s in node.sources if s != tmp), *roots]
        )
        out._lineage = lineage
        return out._with_lazy(out._lazy.drop(tmp))

    def _flag_temporal_exists(
        self,
        target,
        *,
        criteria_lower,
        from_dataset,
        on,
        order_cols,
        condition,
        source_filter,
        flag_value,
    ) -> Self:
        """Handle exists_after/exists_before via one aggregate join.

        "Any source record strictly after t" is equivalent to
        "max(source times) > t" (and symmetrically with min for
        exists_before), so a per-key aggregate left join replaces the
        former per-row scan.
        """
        if from_dataset is None or condition is None:
            raise DerivationError(
                f"flag criteria='{criteria_lower}' requires from_dataset and condition."
            )
        if on is None:
            raise DerivationError(f"flag criteria='{criteria_lower}' requires on.")
        require_frames(f"flag('{target}', criteria='{criteria_lower}')", from_dataset)

        src = from_dataset if isinstance(from_dataset, pl.DataFrame) else pl.concat(from_dataset)
        if source_filter is not None:
            src = src.filter(source_filter)

        if len(order_cols) > 1:
            raise VerbUsageError(
                f"flag criteria='{criteria_lower}' takes one order_by column, got "
                f"{order_cols}. Build one ordered key column first, for example "
                "pl.concat_str([pl.col('ADT').cast(pl.String), pl.col('ATM')]) or ADTM, "
                "and pass it as order_by."
            )
        if order_cols:
            time_col = order_cols[0]
        else:
            schema_names = self._lazy.collect_schema().names()
            common_time = [
                c
                for c in ["AVISITN", "ADY", "ADT", "ADTM"]
                if c in schema_names and c in src.columns
            ]
            if not common_time:
                raise DerivationError(
                    f"flag criteria='{criteria_lower}' requires order_by or a "
                    "common temporal column (AVISITN, ADY, ADT, ADTM)."
                )
            time_col = common_time[0]

        tmp = "__flag_src_time__"
        if criteria_lower == "exists_after":
            src_agg = src.group_by(on).agg(pl.col(time_col).max().alias(tmp))
            cmp = pl.col(tmp) > pl.col(time_col)
        else:
            src_agg = src.group_by(on).agg(pl.col(time_col).min().alias(tmp))
            cmp = pl.col(tmp) < pl.col(time_col)

        flag_expr = (
            pl.when(condition & cmp).then(pl.lit(flag_value)).otherwise(pl.lit(None)).alias(target)
        )
        lf = (
            self._lazy.join(
                src_agg.lazy(), on=on, how="left", maintain_order="left", nulls_equal=True
            )
            .with_columns(flag_expr)
            .drop(tmp)
        )
        return self._with_lazy(lf)

    def _flag_expression(
        self,
        target,
        *,
        criteria,
        where_expr,
        flag_value,
        false_lit,
    ) -> Self:
        """Handle direct expression-based flag criteria."""
        from fleet.sdtm.utils import parse_expression

        if isinstance(criteria, pl.Expr):
            row_cond = criteria
        else:
            row_cond = parse_expression(str(criteria), self._lazy.collect_schema())
        self._refuse_nan(f"flag('{target}')", row_cond)
        final_cond = (where_expr & row_cond) if where_expr is not None else row_cond
        expr = pl.when(final_cond).then(pl.lit(flag_value)).otherwise(false_lit).alias(target)
        return self._chain(expr, verb="flag")

    # ------------------------------------------------------------------ #
    # Criterion — CRITy / CRITyFL / CRITyFN triple-output                 #
    # ------------------------------------------------------------------ #

    def criterion(
        self,
        number: int,
        *,
        condition: str | pl.Expr,
        description: str,
    ) -> Self:
        """Derive criterion flag triple: CRITy, CRITyFL, CRITyFN.

        Produces three columns following CDISC ADaM conventions:

        - ``CRIT{number}`` — the criterion description (constant string).
        - ``CRIT{number}FL`` — ``"Y"`` if condition is met, ``"N"`` if not.
        - ``CRIT{number}FN`` — ``1`` if met, ``0`` if not.

        When the condition is null (for example AVAL is missing), FL and FN are
        null, as admiral ``derive_vars_crit_flag()``. For a SAP rule "missing is
        not met", pass ``condition=(...).fill_null(False)``.

        References:
            admiral ``derive_vars_crit_flag(values_yn = TRUE,
            create_numeric_flag = TRUE)``, which asserts a positive
            ``crit_nr`` and a description; ADaMIG 1.3 CRITy (text, y a
            positive integer); ADR-0033.

        Args:
            number: Criterion number, 1 or more (e.g. 1 → CRIT1, CRIT1FL,
                CRIT1FN).
            condition: Boolean Polars expression defining the criterion, or
                an expression string as for ``where=``.
            description: Human-readable description stored in CRITy.

        Returns:
            Self: The namespace with three new columns appended; call
                ``.to_frame()`` to materialise.

        Raises:
            VerbUsageError: When *number* is below 1 or *description* is
                blank.

        Examples:
            Flag records where AVAL >= 10::

                adlb = (
                    lb_df.adam
                    .criterion(1, condition=pl.col("AVAL") >= 10,
                               description="AVAL >= 10")
                    .to_frame()
                )
        """
        if isinstance(number, bool) or not isinstance(number, int) or number < 1:
            raise VerbUsageError(
                f"criterion({number!r}): the criterion number is a positive integer "
                "(ADaMIG CRITy), for example criterion(1, ...)."
            )
        if not isinstance(description, str) or not description.strip():
            raise VerbUsageError(
                f"criterion({number}): description= is required; CRIT{number} holds it."
            )
        if isinstance(condition, str):
            from fleet.sdtm.utils import parse_expression

            condition = parse_expression(condition, self._lazy.collect_schema())
        kind = self._lazy.select(condition.alias("__c")).collect_schema()["__c"]
        if kind not in (pl.Boolean, pl.Null):
            raise VerbUsageError(
                f"criterion({number}): condition= gives {kind}, not true or false. Write a "
                "comparison, for example pl.col('AVAL') >= 10."
            )
        self._refuse_nan(f"criterion({number})", condition, or_false=True)
        col_crit = f"CRIT{number}"
        col_fl = f"CRIT{number}FL"
        col_fn = f"CRIT{number}FN"

        desc_expr = pl.lit(description).alias(col_crit)
        fl_expr = (
            pl.when(condition).then(pl.lit("Y")).when(~condition).then(pl.lit("N")).alias(col_fl)
        )
        fn_expr = pl.when(condition).then(pl.lit(1)).when(~condition).then(pl.lit(0)).alias(col_fn)

        return self._chain(desc_expr, fl_expr, fn_expr, verb="criterion")
