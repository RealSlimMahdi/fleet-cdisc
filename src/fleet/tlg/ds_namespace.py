"""
Disposition TLG sub-namespace — disposition, deaths, enrollment, deviations.

Accessed via ``df.tlg.ds`` on any Polars DataFrame containing ADaM ADSL (or
ADDV) data.  Covers the standard disposition table family:

* ``t_summary``      → DST01  (subject disposition by EOSSTT / DCSREAS)
* ``t_deaths``       → DTHT01 (deaths and primary cause of death)
* ``t_enrollment``   → ENT01  (enrollment by site / region / investigator)
* ``t_deviations``   → PDT01  (major protocol deviations by DVDECOD)

All tables emit an ARD in the {cards} long layout.
"""

from __future__ import annotations

from typing import ClassVar

import polars as pl
from pydantic import Field

from ._ard import prepare_frame, restrict_to_population, summarize_ard, summarize_spec
from ._builder import BuilderVerbsMixin
from ._specs import (
    ADSL_ARM_FALLBACK,
    MissingLevel,
    OverallStat,
    Row,
    SummarySpecBase,
    TLGSpec,
    resolve_filter,
)


class _ADSLArmSpec(SummarySpecBase):
    """A subject-level DS table: the default arm is the ADSL arm.

    ``TRT01A``, else ``TRT01P`` when ADSL has no ``TRT01A``.

    References:
        ADaMIG 1.3, section 3.1.4: ADSL carries the arm as TRTxxP and
        TRTxxA; TRTA and TRTP are BDS and OCCDS variables.  ADR-0046.
    """

    arm_fallback: ClassVar[tuple[str, ...]] = ADSL_ARM_FALLBACK

    columns: list[str] = Field(
        default_factory=lambda: ["TRT01A"],
        description=(
            "Column-grouping variable: the ADSL arm.  When not set, ``TRT01A``, else ``TRT01P``."
        ),
    )


class DSDispositionSpec(_ADSLArmSpec):
    """Spec for subject disposition (DST01: EOSSTT → DCSREAS).

    A null ``EOSSTT`` counts in a ``"Missing"`` row.  A null
    ``DCSREAS`` (a completer) makes no row.  Each default row has a
    label, so the rendered table prints a heading above the status rows
    and a heading above the reason rows.  The default arm is
    ``TRT01A``, else ``TRT01P`` (ADR-0046).
    """

    context: ClassVar[str] = "t_ds_disposition"

    missing: MissingLevel | None = Field(
        default_factory=lambda: MissingLevel(columns=["EOSSTT"]),
    )
    rows: list[Row] = Field(
        default_factory=lambda: [
            Row(field="EOSSTT", label="End of Study Status"),
            Row(field="DCSREAS", label="Reason for Discontinuation"),
        ]
    )
    required_columns: list[str] = Field(
        default_factory=lambda: ["USUBJID", "TRT01A", "EOSSTT", "DCSREAS"]
    )


class DSDeathsSpec(_ADSLArmSpec):
    """Spec for deaths and primary cause of death (DTHT01).

    The default arm is ``TRT01A``, else ``TRT01P`` (ADR-0046).
    """

    context: ClassVar[str] = "t_ds_deaths"

    rows: list[Row] = Field(default_factory=lambda: [Row(field="DTHCAT")])
    required_columns: list[str] = Field(
        default_factory=lambda: ["USUBJID", "TRT01A", "DTHFL", "DTHCAT"]
    )


class DSEnrollmentSpec(_ADSLArmSpec):
    """Spec for enrollment by site (ENT01: REGION1 → COUNTRY → SITEID).

    The default arm is ``TRT01A``, else ``TRT01P`` (ADR-0046).
    """

    context: ClassVar[str] = "t_ds_enrollment"

    missing: MissingLevel | None = Field(
        default_factory=lambda: MissingLevel(columns=["SITEID"]),
    )

    rows: list[Row] = Field(default_factory=lambda: [Row(field="SITEID")])
    required_columns: list[str] = Field(default_factory=lambda: ["USUBJID", "TRT01A", "SITEID"])


class DSDeviationsSpec(SummarySpecBase):
    """Spec for major protocol deviations (PDT01: DVDECOD)."""

    context: ClassVar[str] = "t_ds_deviations"

    missing: MissingLevel | None = Field(
        default_factory=lambda: MissingLevel(columns=["DVDECOD"]),
    )

    rows: list[Row] = Field(default_factory=lambda: [Row(field="DVDECOD")])
    required_columns: list[str] = Field(default_factory=lambda: ["USUBJID", "TRTA", "DVDECOD"])


class DSTLGNamespace(BuilderVerbsMixin):
    """Disposition tables and diagnostics.

    Accessed as ``df.tlg.ds``.  Covers the four disposition
    tables — disposition (DST01), deaths (DTHT01), enrollment (ENT01),
    and protocol deviations (PDT01).  Every method emits an ARD in the
    {cards} long layout and accepts an inline spec override.

    Args:
        df: A Polars DataFrame containing ADaM ADSL (or ADDV for
            deviations) subject-level data.
    """

    _builder_specs = {
        "t_summary": DSDispositionSpec,
        "t_deaths": DSDeathsSpec,
        "t_enrollment": DSEnrollmentSpec,
        "t_deviations": DSDeviationsSpec,
    }

    def __init__(self, df: pl.DataFrame) -> None:
        self._df = df

    # ------------------------------------------------------------------ #
    # DST01 — disposition                                                  #
    # ------------------------------------------------------------------ #

    def t_summary(
        self,
        *,
        groupby: str | None = None,
        adsl: pl.DataFrame | None = None,
        spec: DSDispositionSpec | None = None,
    ) -> pl.DataFrame:
        """Produce a subject-disposition ARD (DST01).

        Counts subjects by end-of-study status (``EOSSTT``) and, as a
        separate flat block, discontinuation reason (``DCSREAS``), per
        treatment arm.

        Args:
            groupby: Treatment arm column.  Overrides ``spec.columns[0]``.
            adsl: ADSL DataFrame for big-N denominators.  Defaults to the
                primary DataFrame.
            spec: Optional ``DSDispositionSpec`` override.

        Returns:
            pl.DataFrame: A disposition ARD in the {cards} long layout.

        Examples:
            Zero-config disposition table, by TRT01A::

                ard = adsl.tlg.ds.t_summary()
        """
        return summarize_spec(
            self._df,
            spec or DSDispositionSpec(),
            groupby=groupby,
            adsl=adsl if adsl is not None else self._df,
        )

    # ------------------------------------------------------------------ #
    # DTHT01 — deaths                                                      #
    # ------------------------------------------------------------------ #

    def t_deaths(
        self,
        *,
        groupby: str | None = None,
        adsl: pl.DataFrame | None = None,
        spec: DSDeathsSpec | None = None,
    ) -> pl.DataFrame:
        """Produce a deaths ARD (DTHT01).

        Emits a ``"Total Number of Deaths"`` headline row (n / % of the
        arm population) followed by primary cause of death (``DTHCAT``)
        rows whose percentages use the **deaths** denominator, matching
        the NEST template.  Deaths with a missing cause (the last row
        field) appear as an explicit ``"Unknown"`` level instead of
        vanishing.

        Every arm and pool of the headline block keeps its column in
        the cause block: an arm without any death shows 0, and a pool
        counts the deaths of its arms.

        A cause cell has its own denominator, the deaths of the arm.  The
        ARD carries it as a per-cell ``N`` row (label ``"N deaths"``) next
        to each cause percentage, and the table prints ``n/N (%)``
        (ADR-0039).

        Args:
            groupby: Treatment arm column.  Overrides ``spec.columns[0]``.
            adsl: ADSL DataFrame for big-N denominators.  Defaults to the
                primary DataFrame.
            spec: Optional ``DSDeathsSpec`` override.

        Returns:
            pl.DataFrame: A deaths ARD in the {cards} long layout.

        Examples:
            Death counts and causes, by TRT01A::

                ard = adsl.tlg.ds.t_deaths()
        """
        spec = spec or DSDeathsSpec()
        group_col = groupby or spec.default_group_col(self._df.columns)
        spec.validate_dataframe(self._df, group_col=group_col)
        population = adsl if adsl is not None else self._df
        # The dataset filter must bite before deaths are identified, so the
        # numerators, the deaths denominator, and the cause rows agree.
        analysis = prepare_frame(self._df, spec)
        # A death outside the population must not decide the cause block's arms.
        analysis = restrict_to_population(analysis, population, spec.adsl_filter)
        deaths_filter = pl.col("DTHFL") == "Y" if "DTHFL" in analysis.columns else None
        deaths = analysis.filter(deaths_filter) if deaths_filter is not None else analysis

        # Headline block: total deaths against the population denominator.
        total = summarize_ard(
            analysis,
            rows=[],
            stats=spec.statistics,
            context=spec.context,
            group_col=group_col,
            pools=spec.pools,
            column_order=spec.column_order,
            adsl=population,
            adsl_filter=spec.adsl_filter,
            prefilter=deaths_filter,
            header_rows=[OverallStat(label="Total Number of Deaths"), *spec.header_rows],
            value_col=spec.value_col,
            label_col=spec.label_col,
            decimals=spec.decimals,
            missing=spec.missing,
            adsl_group_col=spec.adsl_group_col,
        )

        death_ids = deaths["USUBJID"].unique().to_list()
        if not death_ids:
            return total

        # Cause block: percentages among deaths, not the full population.
        # The deaths are the population of this block, so every arm and
        # pool keeps its column: an arm with no death shows 0.  The
        # columns are the columns of the headline block, in its order.
        is_death = pl.col("USUBJID").is_in(death_ids)
        headline_n = total.filter((pl.col("variable") == "") & (pl.col("stat_name") == "N"))
        population_filter = resolve_filter(spec.adsl_filter)
        cause_df = analysis
        cause_field = spec.rows[-1].field if spec.rows else None
        if cause_field is not None and cause_field in cause_df.columns:
            cause_df = cause_df.with_columns(pl.col(cause_field).fill_null("Unknown"))
        causes = summarize_ard(
            cause_df,
            rows=spec.rows,
            stats=spec.statistics,
            context=spec.context,
            group_col=group_col,
            pools=spec.pools,
            column_order=headline_n["group1_level"].to_list(),
            adsl=population,
            adsl_filter=is_death if population_filter is None else is_death & population_filter,
            prefilter=deaths_filter,
            value_col=spec.value_col,
            label_col=spec.label_col,
            decimals=spec.decimals,
            missing=spec.missing,
            adsl_group_col=spec.adsl_group_col,
        )
        # The headline block already carries the population N rows.  The
        # deaths denominator of the cause block goes to each cause cell
        # as a per-cell N row, so the table prints n/N (%) (ADR-0039).
        is_big_n = (pl.col("variable") == "") & (pl.col("stat_name") == "N")
        deaths_n = causes.filter(is_big_n).select(
            "group1_level",
            pl.col("stat").alias("__n"),
            pl.col("fmt_fn").alias("__fmt_fn"),
            pl.col("stat_fmt").alias("__stat_fmt"),
        )
        is_pct = pl.col("stat_name") == "pct"
        body = causes.filter(~is_big_n).with_row_index("__row")
        per_cell_n = (
            body.filter(is_pct)
            .join(deaths_n, on="group1_level", how="left", maintain_order="left")
            .with_columns(
                stat_name=pl.lit("N"),
                stat_label=pl.lit("N deaths"),
                stat=pl.col("__n"),
                fmt_fn=pl.col("__fmt_fn"),
                stat_fmt=pl.col("__stat_fmt"),
            )
            .select(body.columns)
        )
        body = body.with_columns(
            stat_label=pl.when(is_pct).then(pl.lit("n / N (%)")).otherwise(pl.col("stat_label"))
        )
        causes = (
            pl.concat(
                [per_cell_n.with_columns(__o=pl.lit(0)), body.with_columns(__o=pl.lit(1))],
                how="vertical_relaxed",
            )
            .sort("__row", "__o")
            .drop("__row", "__o")
        )
        return pl.concat([total, causes], how="vertical_relaxed")

    # ------------------------------------------------------------------ #
    # ENT01 — enrollment by site                                           #
    # ------------------------------------------------------------------ #

    def t_enrollment(
        self,
        *,
        groupby: str | None = None,
        adsl: pl.DataFrame | None = None,
        spec: DSEnrollmentSpec | None = None,
    ) -> pl.DataFrame:
        """Produce an enrollment-by-site ARD (ENT01).

        Counts enrolled subjects per site (``SITEID``) within each
        treatment arm.

        Args:
            groupby: Treatment arm column.  Overrides ``spec.columns[0]``.
            adsl: ADSL DataFrame for big-N denominators.  Defaults to the
                primary DataFrame.
            spec: Optional ``DSEnrollmentSpec`` override.

        Returns:
            pl.DataFrame: An enrollment ARD in the {cards} long layout.

        Examples:
            Enrollment counts per site, by TRT01A::

                ard = adsl.tlg.ds.t_enrollment()
        """
        return summarize_spec(
            self._df,
            spec or DSEnrollmentSpec(),
            groupby=groupby,
            adsl=adsl if adsl is not None else self._df,
        )

    # ------------------------------------------------------------------ #
    # PDT01 — protocol deviations                                          #
    # ------------------------------------------------------------------ #

    def t_deviations(
        self,
        *,
        groupby: str | None = None,
        adsl: pl.DataFrame | None = None,
        spec: DSDeviationsSpec | None = None,
    ) -> pl.DataFrame:
        """Produce a protocol-deviations ARD (PDT01).

        Counts subjects with major protocol deviations by category
        (``DVDECOD``) per treatment arm.  The primary DataFrame is ADDV —
        it is record-level, so it is never used as its own denominator;
        percentages require the ADSL population.

        Args:
            groupby: Treatment arm column.  Overrides ``spec.columns[0]``.
            adsl: ADSL DataFrame for big-N denominators.  Required when
                percentage statistics are requested.
            spec: Optional ``DSDeviationsSpec`` override.

        Returns:
            pl.DataFrame: A deviations ARD in the {cards} long layout.

        Examples:
            Deviation counts over ADDV::

                spec = DSDeviationsSpec(adsl_group_col="TRT01A")
                ard = addv.tlg.ds.t_deviations(spec=spec, adsl=adsl)
        """
        return summarize_spec(self._df, spec or DSDeviationsSpec(), groupby=groupby, adsl=adsl)

    # ------------------------------------------------------------------ #
    # Pre-validation diagnostic                                            #
    # ------------------------------------------------------------------ #

    def check(
        self,
        *,
        groupby: str | None = None,
        spec: TLGSpec | None = None,
    ) -> list[str]:
        """Run pre-validation diagnostics without computing.

        Args:
            groupby: Treatment arm column.  ``None`` checks the arm that
                the table takes without ``groupby``.
            spec: Optional spec to check against.  Defaults to
                ``DSDispositionSpec``.

        Returns:
            list[str]: Diagnostic messages (empty if all checks pass).

        Examples:
            Check ADSL readiness for disposition tables::

                report = adsl.tlg.ds.check()
        """
        spec = spec or DSDispositionSpec()
        return spec.check(self._df, group_col=groupby)
