"""
TLG specification models — Vega-Lite-inspired declarative specs.

Each TLG output is defined by a Pydantic model that declares field→role
mappings, statistics, and data requirements.  This module holds the base
classes and the building blocks; each domain's spec classes live in its
own namespace module, next to the method that consumes them.  The spec carries both structural validation (column
presence/types) and content validation (required PARAM/PARAMCD values,
flag values, pool arm existence).
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from enum import Enum
from typing import Any, ClassVar, Literal, Self

import polars as pl
import yaml
from pydantic import (
    AliasChoices,
    BaseModel,
    Field,
    ValidationInfo,
    field_validator,
    model_serializer,
    model_validator,
)

from fleet.core.exceptions import SchemaError
from fleet.sdtm.utils import parse_expression

#: The arm of a subject-level (ADSL) table: actual arm, then planned arm
#: (ADaMIG 1.3, section 3.1.4; ADR-0046).
ADSL_ARM_FALLBACK: tuple[str, ...] = ("TRT01A", "TRT01P")


def resolve_filter(value: Any) -> pl.Expr | None:
    """Resolve a spec filter field to a Polars expression.

    Filters may be given as a ``pl.Expr`` (inline use) or as a string
    expression such as ``'pl.col("SAFFL") == "Y"'`` — the string form is
    the YAML-serializable one, parsed through the same AST-whitelisted
    ``parse_expression`` used by the SDTM/ADaM YAML specs.

    Args:
        value: ``None``, a ``pl.Expr``, or an expression string.

    Returns:
        pl.Expr | None: The resolved expression.

    Raises:
        ValueError: If a string expression cannot be parsed.
        TypeError: If the value is neither ``None``, ``str`` nor ``pl.Expr``.
    """
    if value is None:
        return None
    if isinstance(value, pl.Expr):
        return value
    if isinstance(value, str):
        return parse_expression(value)
    raise TypeError(
        f"Filter must be a pl.Expr or an expression string, got {type(value).__name__!r}"
    )


def check_filter_columns(
    expr: pl.Expr | None, columns: Iterable[str], *, field: str, frame: str
) -> None:
    """Raise ``SchemaError`` when a filter names a column that is not in its frame.

    Polars would stop with a ``ColumnNotFoundError`` that does not name the
    spec field; this message names the field, the absent columns and the
    columns that are there.

    Args:
        expr: The resolved filter, or ``None`` (no check).
        columns: The columns of the frame the filter applies to.
        field: The spec field that holds the filter, as the message shows it.
        frame: The frame the filter applies to, as the message shows it.

    Raises:
        SchemaError: When a column of the filter is not in *columns*.

    Examples:
        ``check_filter_columns(expr, adae.columns, field="dataset_filter",
        frame="the analysis dataset")``
    """
    if expr is None:
        return
    available = list(columns)
    absent = [c for c in dict.fromkeys(expr.meta.root_names()) if c not in available]
    if absent:
        raise SchemaError(
            f"{field} names column(s) {absent} that are not in {frame}. "
            f"Available: {sorted(available)}"
        )


def _check_filter_field(value: Any, info: ValidationInfo) -> Any:
    """Shared Pydantic validator body for filter-carrying spec fields.

    Runs string filters through :func:`resolve_filter` at model-validation
    time so a malformed expression fails at construction, naming the
    field — instead of exploding later, mid-computation, without context.
    The original value is returned unchanged (strings stay strings so
    ``to_yaml()`` keeps working).
    """
    try:
        resolve_filter(value)
    except (ValueError, TypeError) as exc:
        raise ValueError(
            f"invalid filter for field '{info.field_name}': {exc}. Pass a "
            "pl.Expr or a parseable expression string such as "
            '\'pl.col("SAFFL") == "Y"\'.'
        ) from exc
    return value


#: ``Row.order_by`` value that sorts the levels by descending subject count.
FREQUENCY_ORDER = "frequency"


class Statistic(str, Enum):  # noqa: UP042
    """Statistics available for summary tables.

    ``N_SUBJECTS`` (n) counts distinct subjects on a count table.  On a
    table with continuous statistics it is the count of non-missing
    values in the cell, as PROC MEANS N (ADR-0016).  ``Q1`` and ``Q3``
    follow SAS QNTLDEF=5.
    """

    N_SUBJECTS = "n_subjects"
    N_EVENTS = "n_events"
    N_PCT = "n_pct"
    MEAN = "mean"
    SD = "sd"
    MEDIAN = "median"
    MIN = "min"
    MAX = "max"
    Q1 = "q1"
    Q3 = "q3"


#: ARD ``stat_name`` values that a ``decimals`` key may name.
DECIMALS_KEYS: tuple[str, ...] = (
    "N",
    "n",
    "n_events",
    "pct",
    "mean",
    "sd",
    "median",
    "min",
    "max",
    "q1",
    "q3",
)

#: Statistic names a user may write for an ARD stat name.
_DECIMALS_ALIASES = {"n_subjects": "n", "n_pct": "pct"}


def check_decimals(value: dict[str, str] | None) -> dict[str, str] | None:
    """Validate a ``decimals`` map: ARD stat names to ``xx.x`` patterns.

    A key that is not an ARD stat name, or a pattern that is not
    ``x+(.x+)?%?``, would change nothing or print the full precision
    without a sign, so it raises.

    Args:
        value: The map, or ``None``.

    Returns:
        dict[str, str] | None: *value* unchanged.

    Raises:
        ValueError: On an unknown key or a bad pattern.

    Examples:
        ``check_decimals({"mean": "xx.xx"}) == {"mean": "xx.xx"}``
    """
    if value is None:
        return value
    for key, pattern in value.items():
        if key not in DECIMALS_KEYS:
            hint = (
                f"use '{_DECIMALS_ALIASES[key]}'"
                if key in _DECIMALS_ALIASES
                else f"use '{key.lower()}'"
                if key.lower() in DECIMALS_KEYS
                else "check the name"
            )
            raise ValueError(
                f"decimals key '{key}' is not an ARD stat name; {hint}. "
                f"Valid: {', '.join(DECIMALS_KEYS)}."
            )
        if not isinstance(pattern, str) or not re.fullmatch(r"x+(\.x+)?%?", pattern):
            raise ValueError(
                f"decimals['{key}'] = {pattern!r} is not a format pattern. "
                "Use x for each digit: 'xx' (integer), 'xx.x' (1 decimal), 'xx.xx'."
            )
    return value


class Frequency(BaseModel):
    """The frequency order of a row: levels by descending count of subjects.

    Set it as :attr:`Row.order_by`.  ``Frequency()`` counts the subjects
    of all columns of the table, as the word ``"frequency"``.
    ``Frequency(column="Xanomeline High Dose")`` counts the subjects of
    one column: an arm or a pool label, as the table shows it.  A tie on
    that count sorts on the count of all columns, then as text.  In a
    nested table, a child row with no order column of its own (PT in
    SOC) takes the frequency order of its parent row.

    YAML form: ``order_by: {frequency: Xanomeline High Dose}``, or
    ``order_by: frequency`` for all columns.

    Examples:
        ``Row(field="AEDECOD", order_by=Frequency(column="Total"))``

    References:
        SAP shells of the AE table by SOC and PT (FDA CDER Standard Safety
        Tables and Figures IG v2.0): "sorted by descending frequency in
        the <arm> column"; QC finding TLG-F17; ADR-0049.
    """

    column: str | None = Field(
        default=None,
        validation_alias=AliasChoices("frequency", "column"),
        description=(
            "The column label whose subject count sorts the levels (an arm "
            "value or a pool label).  ``None`` counts all columns.  A label "
            "that is not a column of the table raises ``SchemaError``."
        ),
    )

    model_config = {"extra": "forbid"}

    @model_serializer
    def _to_yaml(self) -> str | dict[str, str]:
        return FREQUENCY_ORDER if self.column is None else {FREQUENCY_ORDER: self.column}


def as_frequency(order_by: str | Frequency | None) -> Frequency | None:
    """Return the frequency order of a ``Row.order_by`` value, else ``None``.

    Args:
        order_by: The ``Row.order_by`` value.

    Returns:
        Frequency | None: ``Frequency()`` for the word ``"frequency"``,
        the object itself, or ``None`` for an order column.

    Examples:
        ``as_frequency("frequency") == Frequency()``
    """
    if isinstance(order_by, Frequency):
        return order_by
    return Frequency() if order_by == FREQUENCY_ORDER else None


class Row(BaseModel):
    """A row-level field mapping for a summary table.

    Used as an entry in :attr:`TLGSpec.rows` (set inline via
    [`TLGBuilder.rows()`][fleet.tlg.TLGBuilder.rows]).
    """

    field: str = Field(
        ...,
        description="Source column name in the analysis dataset (e.g. ``AEBODSYS``).",
    )
    label: str | None = Field(
        default=None,
        description=(
            "Display label for this row group (the ARD ``variable_label``).  "
            "With no label, the row group has no heading."
        ),
    )
    filter_value: str | None = Field(
        default=None,
        description="Optional value used to subset the row to a single category.",
    )
    order_by: str | Frequency | None = Field(
        default=None,
        description=(
            "Numeric column that orders the levels of *field* (e.g. "
            "``AVISITN`` for ``AVISIT``): each level sorts on the minimum "
            "of the column within its parent, nulls last, ties by text.  "
            "A text order column raises ``SchemaError``: cast it first.  "
            "``None`` takes ``<field>N`` when the dataset has it (ADaMIG: "
            "AVISITN is the sort key of AVISIT), else the text order.  "
            "PARAMCD has no default: set ``order_by='PARAMN'`` (ADR-0049).  "
            "The word ``frequency`` is not a column: it sorts the levels by "
            "the count of subjects in all columns of the table, largest "
            "first, ties by text (the common AE shell for SOC and PT rows).  "
            "``Frequency(column=...)`` sorts on the count of one column "
            "(YAML ``{frequency: <label>}``); see :class:`Frequency`."
        ),
    )
    decimals: dict[str, str] | None = Field(
        default=None,
        description=(
            'Per-row format overrides — ARD ``stat_name`` (e.g. ``"mean"``) '
            'to format string (e.g. ``"xx.xx"``).  Merged over the spec-level '
            ":attr:`SummarySpecBase.decimals` for this row only, so the "
            "pharma one-more-decimal-than-collected rule is expressible per "
            "parameter."
        ),
    )

    model_config = {"extra": "forbid"}

    @field_validator("decimals")
    @classmethod
    def _check_decimals(cls, value: dict[str, str] | None) -> dict[str, str] | None:
        return check_decimals(value)


class Column(BaseModel):
    """A column specification for a listing.

    Used as an entry in :attr:`AEListingSpec.columns`.
    """

    field: str = Field(
        ...,
        description="Source column name in the analysis dataset (e.g. ``USUBJID``).",
    )
    label: str | None = Field(
        default=None,
        description="Display label for this column.",
    )
    format: str | None = Field(
        default=None,
        description=(
            "Display format applied when the listing is built: a Python "
            "format string for a number (e.g. ``'{:.2f}'``), a strftime "
            "pattern for a date (e.g. ``'%d%b%Y'``).  A null or NaN prints "
            "empty; a format that cannot print a value raises.  The plain "
            "form ``'{:.Nf}'`` rounds a tie half away from zero, as SAS "
            "``ROUND`` and the table cells do (ADR-0037)."
        ),
    )

    model_config = {"extra": "forbid"}


class GroupPool(BaseModel):
    """A composite treatment group (pooled arms).

    Used as an entry in :attr:`TLGSpec.pools` (set inline via
    [`TLGBuilder.pools()`][fleet.tlg.TLGBuilder.pools]).
    """

    label: str = Field(
        ...,
        description='Display label for the pooled treatment column (e.g. ``"Total"``).',
    )
    arms: list[str] | Literal["*"] = Field(
        ...,
        description=(
            'List of arm labels to combine, or ``"*"`` to pool every arm present in the data.'
        ),
    )

    model_config = {"extra": "forbid"}


class OverallStat(BaseModel):
    """A whole-dataset aggregate row for summary header sections.

    Each ``OverallStat`` emits a flat ARD row with ``variable=""`` and
    ``variable_level=label``, rendered as a header row above the
    hierarchy.  Used as an entry in :attr:`TLGSpec.header_rows` (set
    inline via
    [`TLGBuilder.header_rows()`][fleet.tlg.TLGBuilder.header_rows]).
    """

    label: str = Field(
        ...,
        description="Display text for the header row (\u2192 ``variable_level``).",
    )
    filter: Any | None = Field(
        default=None,
        description=(
            "Optional filter to subset the dataset before counting — a "
            "``pl.Expr`` or a string expression (the YAML-serializable "
            "form).  ``None`` means count all subjects."
        ),
    )
    statistics: list[Statistic] | None = Field(
        default=None,
        description=(
            "Per-row stat override.  ``None`` inherits from the parent spec's ``statistics`` list."
        ),
    )

    model_config = {"extra": "forbid", "arbitrary_types_allowed": True}

    _validate_filter = field_validator("filter")(_check_filter_field)


#: GDSR label for a coding term that is still null at analysis time.
NO_CODING_LABEL = "No Coding Available"


class Uncoded(BaseModel):
    """The uncoded rule: give a null coding term a visible level.

    GDSR templates recode a missing MedDRA or ATC term to
    ``"No Coding Available"`` instead of dropping the record, so a
    subject whose only events are uncoded is still counted.  A spec
    carries one ``Uncoded`` (or ``None`` to switch the rule off); set
    inline via [`TLGBuilder.uncoded()`][fleet.tlg.TLGBuilder.uncoded].
    """

    columns: list[str] = Field(
        ...,
        description=(
            "Coding columns to fill when null (e.g. ``AEBODSYS`` and "
            "``AEDECOD``).  Names absent from the dataset are skipped."
        ),
    )
    label: str = Field(
        default=NO_CODING_LABEL,
        description="Replacement level written into every null coding column.",
    )

    model_config = {"extra": "forbid"}


#: Display label of the missing level (FDA CDER ST&F IG v2.0, 2.1.2).
MISSING_LABEL = "Missing"


class MissingLevel(BaseModel):
    """The missing-level rule: count a null category under a visible row.

    A subject whose category value is null (or blank) is counted in a
    ``"Missing"`` row, last in the block, so the rows add up to N.  The
    row appears only when a null exists.  ``label=None`` adds no row:
    the count goes to the ARD ``warning`` column of that variable, with
    one ``UserWarning``.  A spec carries one ``MissingLevel`` (or
    ``None`` to switch the rule off); set inline via
    [`TLGBuilder.missing()`][fleet.tlg.TLGBuilder.missing].

    References:
        FDA CDER Standard Safety Tables and Figures IG v2.0, 2.1.2;
        ADR-0038.
    """

    columns: list[str] = Field(
        ...,
        description=(
            "Category columns whose null or blank values get the missing "
            "level (e.g. ``RACE``).  Names absent from the dataset are skipped."
        ),
    )
    label: str | None = Field(
        default=MISSING_LABEL,
        description=(
            "Row label of the missing level.  ``null`` adds no row and "
            "writes the count to the ARD warning column instead."
        ),
    )

    model_config = {"extra": "forbid"}


def blank_filter_columns(expr: pl.Expr | None, df: pl.DataFrame) -> list[str]:
    """Return the columns of *expr* that are null or blank on every record.

    A filter on such a column selects no record, so its row prints 0
    and looks like a true zero.  An empty *df* gives no column.

    Args:
        expr: A resolved filter expression, or ``None``.
        df: The frame the filter runs on.

    Returns:
        list[str]: Column names in first-seen order.

    Examples:
        ``blank_filter_columns(pl.col("AEACN") == "DRUG WITHDRAWN", adae)``
    """
    if expr is None or df.height == 0:
        return []
    out: list[str] = []
    for name in dict.fromkeys(expr.meta.root_names()):
        if name not in df.columns:
            continue
        col = df[name]
        if col.dtype == pl.Utf8:
            col = col.str.strip_chars().replace("", None)
        if col.null_count() == col.len():
            out.append(name)
    return out


class ChoiceOption(BaseModel):
    """One selectable value for an ``interactive:`` axis.

    Each option maps to a value for an *existing* spec field —
    ``filter`` for the ``population``/``dataset_filter`` axes,
    ``statistics`` for the ``stats`` axis.  A widget in the explorer is
    a spec-field editor, never new semantics.
    """

    label: str = Field(
        ...,
        description="Display label for this choice in the explorer widget bar.",
    )
    filter: str | None = Field(
        default=None,
        description=(
            "Filter expression string (the YAML-serializable form, e.g. "
            '``\'pl.col("AESER") == "Y"\'``); ``None`` means no filter. '
            "Used by the ``population``/``dataset_filter`` axes."
        ),
    )
    statistics: list[Statistic] | None = Field(
        default=None,
        description="Statistics list for this choice.  Used by the ``stats`` axis.",
    )
    default: bool = Field(
        default=False,
        description=(
            "Marks the batch default — exactly one option per axis. The "
            "default variant is the submission output."
        ),
    )

    model_config = {"extra": "forbid"}

    _validate_filter = field_validator("filter")(_check_filter_field)


class GroupbyChoice(BaseModel):
    """The ``groupby`` axis of an ``interactive:`` block.

    Each choice is a treatment-arm column name mapped onto the spec's
    ``columns`` field.
    """

    choices: list[str] = Field(
        ...,
        min_length=1,
        description="Candidate treatment-arm columns (e.g. ``[TRTA, TRT01A]``).",
    )
    default: str = Field(
        ...,
        description="The batch-default column.  Must be one of *choices*.",
    )

    model_config = {"extra": "forbid"}

    @model_validator(mode="after")
    def _default_in_choices(self) -> GroupbyChoice:
        """Reject a default column that is not one of the choices."""
        if self.default not in self.choices:
            raise ValueError(
                f"interactive.groupby: default {self.default!r} is not in choices {self.choices!r}."
            )
        return self


class InteractiveBlock(BaseModel):
    """Declared degrees of freedom for the TLG explorer.

    Every axis maps onto one existing :class:`TLGSpec` field
    (``groupby``→``columns``, ``population``→``adsl_filter``,
    ``dataset_filter``→``dataset_filter``, ``stats``→``statistics``), so
    the interactive variant space is spanned by the same engine that
    produces the batch output — no second body of table logic exists.
    An absent axis stays fixed at the spec's value.
    """

    groupby: GroupbyChoice | None = Field(
        default=None,
        description="Treatment-arm column choices (→ spec ``columns``).",
    )
    population: list[ChoiceOption] | None = Field(
        default=None,
        description="ADSL population presets (→ spec ``adsl_filter``).",
    )
    dataset_filter: list[ChoiceOption] | None = Field(
        default=None,
        description="Analysis-dataset filter presets (→ spec ``dataset_filter``).",
    )
    stats: list[ChoiceOption] | None = Field(
        default=None,
        description="Statistics presets (→ spec ``statistics``).",
    )

    model_config = {"extra": "forbid"}

    @model_validator(mode="after")
    def _check_axes(self) -> InteractiveBlock:
        """Require at least one axis, one default per axis, stats lists."""
        if all(v is None for v in (self.groupby, self.population, self.dataset_filter, self.stats)):
            raise ValueError("interactive: declare at least one axis (or drop the block).")
        for axis in ("population", "dataset_filter", "stats"):
            options = getattr(self, axis)
            if options is None:
                continue
            n_default = sum(o.default for o in options)
            if n_default != 1:
                raise ValueError(
                    f"interactive.{axis}: exactly one option must set "
                    f"'default: true' (got {n_default}) — the default variant "
                    "is the batch/submission output."
                )
        if self.stats is not None:
            missing = [o.label for o in self.stats if not o.statistics]
            if missing:
                raise ValueError(
                    f"interactive.stats: options {missing} must declare a 'statistics' list."
                )
        for axis in ("population", "dataset_filter", "stats"):
            labels = [o.label for o in getattr(self, axis) or []]
            twice = sorted({lab for lab in labels if labels.count(lab) > 1})
            if twice:
                raise ValueError(
                    f"interactive.{axis}: option label {twice[0]!r} is used twice; "
                    "the explorer could not tell the options apart."
                )
        return self


class TLGSpec(BaseModel):
    """Base specification for all TLG outputs.

    Subclasses define output-type-specific defaults and required
    columns.  Every field below is also settable inline through the
    fluent [`TLGBuilder`][fleet.tlg.TLGBuilder] — the cross-references
    in each field's description point to the matching builder method.
    """

    #: Spec fields defined on the model but ignored by the owning
    #: template method (e.g. ``rows`` on the fixed-hierarchy shift
    #: table).  ``TLGBuilder.to_spec()`` raises when accumulated builder
    #: state maps onto one of these instead of silently dropping it.
    _unconsumed_spec_fields: ClassVar[frozenset[str]] = frozenset()

    template: str | None = Field(
        default=None,
        description=(
            'Registry template id (e.g. ``"aet01"``).  Carrying it in '
            "the YAML makes the file self-executing: "
            "[`load_spec()`][fleet.tlg.load_spec] resolves the spec "
            "class and [`run_spec()`][fleet.tlg.run_spec] dispatches to "
            "the template's method through the registry."
        ),
    )
    schema_version: Literal[1] = Field(
        default=1,
        description=(
            "TLG spec schema version.  Bump-guarded so a future breaking "
            "layout change can be detected at load time."
        ),
    )
    output_type: str = Field(
        default="base",
        description=(
            "Discriminator distinguishing summary vs listing layouts. "
            "Subclasses override this default."
        ),
    )
    adsl_filter: Any | None = Field(
        default=None,
        description=(
            "Population filter on ADSL — a "
            "``pl.Expr`` or a string expression such as "
            '``\'pl.col("SAFFL") == "Y"\'`` (the YAML-serializable form).  '
            "It selects the subjects for the big N, and only their "
            "analysis records are counted (ADR-0016).  Set inline via "
            "[`TLGBuilder.population()`][fleet.tlg.TLGBuilder.population]."
        ),
    )
    dataset_filter: Any | None = Field(
        default=None,
        description=(
            "Filter applied to the analysis dataset (e.g. ADAE) — a "
            "``pl.Expr`` or a string expression (the YAML-serializable "
            "form).  Set inline via "
            "[`TLGBuilder.filter()`][fleet.tlg.TLGBuilder.filter]."
        ),
    )
    header_rows: list[OverallStat] = Field(
        default_factory=list,
        description=(
            "Whole-dataset aggregate rows rendered above the hierarchy.  "
            "Set inline via "
            "[`TLGBuilder.header_rows()`][fleet.tlg.TLGBuilder.header_rows]."
        ),
    )
    required_columns: list[str] = Field(
        default_factory=list,
        description=(
            "Columns that must be present in the dataset; checked by :meth:`validate_dataframe`."
        ),
    )
    required_flags: dict[str, list[str]] = Field(
        default_factory=dict,
        description=(
            "Per-column lists of values that must be present in the data "
            "(content validation).  Empty by default."
        ),
    )
    interactive: InteractiveBlock | None = Field(
        default=None,
        description=(
            "Declared degrees of freedom for the explorer "
            "(``fleet tlg explore``).  Each axis maps onto one existing "
            "spec field; the all-defaults variant is the batch output.  "
            "Set inline via "
            "[`TLGBuilder.interactive()`][fleet.tlg.TLGBuilder.interactive]."
        ),
    )

    model_config = {"extra": "forbid", "arbitrary_types_allowed": True}

    _validate_filters = field_validator("adsl_filter", "dataset_filter")(_check_filter_field)

    #: interactive axis name → the spec field its choices map onto.
    _INTERACTIVE_AXIS_FIELDS: ClassVar[dict[str, str]] = {
        "groupby": "columns",
        "population": "adsl_filter",
        "dataset_filter": "dataset_filter",
        "stats": "statistics",
    }

    @model_validator(mode="after")
    def _check_unconsumed_fields(self) -> TLGSpec:
        """Reject a value in a field that the template does not use.

        The builder refuses such a field, so a YAML spec must refuse it
        too.  The value is compared with the class default, because
        ``to_yaml`` writes every field.
        """
        fields = type(self).model_fields
        for name in sorted(self._unconsumed_spec_fields):
            if name in fields and not self.uses_default(name):
                raise ValueError(
                    f"{self.template or type(self).__name__} does not use {name}; "
                    f"the value would be silently ignored. Remove {name}."
                    + (
                        " Filter the listing frame with dataset_filter."
                        if name == "adsl_filter"
                        else ""
                    )
                )
        return self

    @field_validator("header_rows")
    @classmethod
    def _unique_header_labels(cls, value: list[OverallStat]) -> list[OverallStat]:
        """Reject two header rows with one label: the table would show one."""
        labels = [h.label for h in value]
        twice = sorted({lab for lab in labels if labels.count(lab) > 1})
        if twice:
            raise ValueError(
                f"header_rows: label {twice[0]!r} is used twice; the table would "
                "show the counts of the last row only. Give each row its own label."
            )
        return value

    @model_validator(mode="after")
    def _check_interactive_applies(self) -> TLGSpec:
        """Reject interactive axes mapping to fields this spec cannot consume.

        Variants are built with ``model_copy(update=...)`` (no
        re-validation), so an axis targeting a missing or unconsumed
        field must fail here, at construction, naming the axis.
        """
        if self.interactive is None:
            return self
        fields = type(self).model_fields
        for axis, target in self._INTERACTIVE_AXIS_FIELDS.items():
            if getattr(self.interactive, axis) is None:
                continue
            if target not in fields or target in self._unconsumed_spec_fields:
                raise ValueError(
                    f"interactive.{axis} maps to spec field {target!r}, which "
                    f"{type(self).__name__} does not consume — the axis would "
                    "be silently ignored. Remove it or target a template that "
                    "consumes it."
                )
        if self.interactive.groupby is not None and "statistics" not in fields:
            raise ValueError(
                "interactive.groupby needs a summary spec — listings have no "
                "column grouping. Remove the axis."
            )
        self._check_interactive_defaults()
        return self

    def _check_interactive_defaults(self) -> None:
        """Reject an axis default that differs from the spec field it maps onto.

        The explorer marks the all-defaults variant as the batch output.
        That claim holds only when each axis default equals the
        top-level field that ``fleet tlg run`` reads.  Filters compare
        as parsed expressions, so a whitespace difference does not count.

        Raises:
            ValueError: Names the axis, its default and the spec value.
        """
        block = self.interactive
        assert block is not None
        mismatches: list[str] = []
        gb = block.groupby
        columns = getattr(self, "columns", None)
        if gb is not None and columns and gb.default != columns[0]:
            mismatches.append(
                f"interactive.groupby default {gb.default!r} differs from columns[0] {columns[0]!r}"
            )
        for axis, field in (("population", "adsl_filter"), ("dataset_filter", "dataset_filter")):
            options = getattr(block, axis)
            if options is None:
                continue
            chosen = next(o for o in options if o.default)
            expected, actual = resolve_filter(chosen.filter), resolve_filter(getattr(self, field))
            if expected is None or actual is None:
                same = expected is None and actual is None
            else:
                same = expected.meta.eq(actual)
            if not same:
                mismatches.append(
                    f"interactive.{axis} default {chosen.label!r} ({chosen.filter!r}) "
                    f"differs from {field} ({getattr(self, field)!r})"
                )
        if block.stats is not None:
            chosen = next(o for o in block.stats if o.default)
            if list(chosen.statistics or []) != list(getattr(self, "statistics", None) or []):
                mismatches.append(
                    f"interactive.stats default {chosen.label!r} differs from statistics"
                )
        if mismatches:
            raise ValueError(
                "; ".join(mismatches) + ". The default variant is the batch output: make each axis "
                "default equal to the spec field."
            )

    @field_validator("schema_version", mode="before")
    @classmethod
    def _coerce_schema_version(cls, value: Any) -> Any:
        """Accept ``schema_version: "1"`` (string form) as version 1."""
        if isinstance(value, str) and value.strip().isdigit():
            return int(value.strip())
        return value

    def validate_dataframe(self, df: pl.DataFrame, *, group_col: str | None = None) -> None:
        """Run structural + content validation against *df*.

        Args:
            df: The analysis DataFrame.
            group_col: Effective treatment-arm column.  When it overrides
                the spec's default arm column (``columns[0]``), the
                default is substituted in the required-columns check so
                ``groupby="TRT01A"`` works on data without ``TRTA``.

        Raises:
            SchemaError: If required columns are missing, required flag
                values are absent, or other data constraints are violated.
        """
        self._validate_structural(df, group_col=group_col)
        self._validate_content(df)

    def _validate_structural(self, df: pl.DataFrame, *, group_col: str | None = None) -> None:
        """Tier 1: check required columns exist."""
        required = list(self.required_columns)
        if group_col:
            arm_names = self._default_arm_names()
            required = [group_col if c in arm_names else c for c in required]
        available = set(df.columns)
        missing = [c for c in required if c not in available]
        if missing:
            raise SchemaError(
                f"{self.__class__.__name__} requires columns {required} "
                f"but DataFrame is missing {missing}. "
                f"Available: {sorted(available)}"
            )
        prefilter_missing = [c for c in self.prefilter_columns() if c not in available]
        if prefilter_missing:
            raise SchemaError(
                f"{self.__class__.__name__}'s prefilter names columns "
                f"{self.prefilter_columns()} but DataFrame is missing "
                f"{prefilter_missing}. Add the column, or set prefilter=None "
                "to switch the rule off (visible in the spec)."
                f"{getattr(self, 'prefilter_hint', '')} "
                f"Available: {sorted(available)}"
            )

    def uses_default(self, name: str) -> bool:
        """Return whether field *name* holds the template's default value.

        A YAML round trip writes every field, so ``model_fields_set``
        cannot tell a default from a user choice; the value can.

        Args:
            name: A field name of the spec.

        Returns:
            bool: ``True`` when the value equals the class default.

        Examples:
            ``DMSummarySpec().uses_default("categorical_vars") is True``
        """
        field = type(self).model_fields[name]
        return getattr(self, name) == field.get_default(call_default_factory=True)

    def _default_arm_names(self) -> set[str]:
        """Arm column names that the effective group column replaces.

        The class default arm (``TRTA``) and the instance's own
        ``columns[0]``: after ``.by("TRT01A")`` the instance holds
        ``TRT01A`` while ``required_columns`` still names ``TRTA``.
        """
        names: set[str] = set()
        field = type(self).model_fields.get("columns")
        default = field.get_default(call_default_factory=True) if field is not None else None
        for value in (default, getattr(self, "columns", None)):
            if value and isinstance(value[0], str):
                names.add(value[0])
        return names

    def prefilter_columns(self) -> list[str]:
        """Return the columns the spec's prefilter names.

        Every one of them is a required column of the template.  A
        listing has no prefilter, so the base returns none; summary
        specs override this.

        Returns:
            list[str]: Column names in first-seen order; empty here.

        Examples:
            ``AEListingSpec().prefilter_columns() == []``
        """
        return []

    def _validate_content(self, df: pl.DataFrame) -> None:
        """Tier 2: check required flag/PARAMCD values exist in data."""
        for col, required_vals in self.required_flags.items():
            if col not in df.columns:
                raise SchemaError(
                    f"{self.__class__.__name__} requires column '{col}' for "
                    f"content validation but it is missing."
                )
            actual = set(df[col].drop_nulls().unique().to_list())
            missing = [v for v in required_vals if v not in actual]
            if missing:
                raise SchemaError(
                    f"{self.__class__.__name__} requires {col} values "
                    f"{required_vals} but data is missing {missing}. "
                    f"Available: {sorted(actual)}"
                )

    def check(self, df: pl.DataFrame, *, group_col: str | None = None) -> list[str]:
        """Pre-validation diagnostic — returns warnings without raising.

        Args:
            df: The DataFrame to check.
            group_col: Effective treatment-arm column.  It replaces the
                default arm column in the required columns, as in
                [`validate_dataframe()`][fleet.tlg.TLGSpec.validate_dataframe].

        Returns:
            list[str]: Diagnostic messages (empty if all checks pass).
        """
        diagnostics: list[str] = []
        available = set(df.columns)
        required = list(self.required_columns)
        if group_col:
            arm_names = self._default_arm_names()
            required = [group_col if c in arm_names else c for c in required]
        missing = [c for c in required if c not in available]
        if missing:
            diagnostics.append(
                f"MISSING COLUMNS: {missing} required by {self.__class__.__name__} are not present."
            )
        prefilter_missing = [c for c in self.prefilter_columns() if c not in available]
        if prefilter_missing:
            diagnostics.append(
                f"MISSING PREFILTER COLUMNS: {prefilter_missing} named by the "
                f"{self.__class__.__name__} prefilter are not present."
            )
        for col, required_vals in self.required_flags.items():
            if col not in available:
                diagnostics.append(f"MISSING FLAG COLUMN: '{col}' not in DataFrame.")
            else:
                actual = set(df[col].drop_nulls().unique().to_list())
                absent = [v for v in required_vals if v not in actual]
                if absent:
                    diagnostics.append(f"MISSING VALUES: {col} missing {absent}.")
        for hdr in getattr(self, "header_rows", []):
            blank = blank_filter_columns(resolve_filter(hdr.filter), df)
            if blank:
                diagnostics.append(
                    f"WARNING: filter column {', '.join(blank)} is null or blank on "
                    f"every record (row '{hdr.label}'); the row counts 0."
                )
        listing_cols = getattr(self, "columns", None)
        if listing_cols and isinstance(listing_cols[0], Column):
            absent = [c.field for c in listing_cols if c.field not in available]
            if absent:
                effect = (
                    "they are left out" if self.uses_default("columns") else "the listing stops"
                )
                diagnostics.append(f"MISSING LISTING COLUMNS: {absent} not present; {effect}.")
            labels = {c.label for c in listing_cols if c.label}
            keys = [s for s in getattr(self, "sort_by", []) if s not in available | labels]
            if keys and not self.uses_default("sort_by"):
                diagnostics.append(
                    f"MISSING SORT KEYS: sort_by {keys} not present; the listing stops."
                )
        return diagnostics

    def to_yaml(self) -> str:
        """Serialize this spec to a YAML string.

        Filters (``adsl_filter``, ``dataset_filter``, ``prefilter``,
        header-row ``filter``) serialize only in their string-expression form.  A
        live ``pl.Expr`` cannot be serialized faithfully, and silently
        dropping it would change the numbers a reloaded spec computes —
        so it raises instead.

        Returns:
            str: YAML representation of the spec.

        Raises:
            ValueError: If any filter field holds a ``pl.Expr``.  Pass
                the filter as a string, e.g. ``'pl.col("SAFFL") == "Y"'``.
        """
        for field_name in ("adsl_filter", "dataset_filter", "prefilter"):
            value = getattr(self, field_name, None)
            if value is not None and not isinstance(value, str):
                raise ValueError(
                    f"{field_name} holds a {type(value).__name__} and cannot be "
                    "YAML-serialized. Use a string expression instead, e.g. "
                    'adsl_filter=\'pl.col("SAFFL") == "Y"\'.'
                )
        for hr in getattr(self, "header_rows", []):
            if hr.filter is not None and not isinstance(hr.filter, str):
                raise ValueError(
                    f"header_rows[{hr.label!r}].filter holds a "
                    f"{type(hr.filter).__name__} and cannot be YAML-serialized. "
                    "Use a string expression instead."
                )
        data = self.model_dump(exclude_none=True, exclude_defaults=False)
        # An explicit None switches a template's default rule off;
        # dropping it would bring the default back on reload.
        for field_name in ("prefilter", "uncoded", "missing"):
            if field_name in self.model_fields_set and getattr(self, field_name, 0) is None:
                data[field_name] = None
        # Convert enums to their values
        data = _enum_to_value(data)
        return yaml.dump(data, default_flow_style=False, sort_keys=False)

    @classmethod
    def from_yaml(cls, yaml_str: str) -> Self:
        """Deserialize a spec from a YAML string.

        Args:
            yaml_str: YAML text.

        Returns:
            Self: The reconstructed spec instance (the class it is called on).
        """
        data = yaml.safe_load(yaml_str)
        return cls.model_validate(data)


class SummarySpecBase(TLGSpec):
    """Shared fields for every summary-table spec.

    Domain specs subclass this and override only their defaults (rows,
    statistics, required columns, the uncoded rule, the prefilter) —
    one declaration of the shared shape instead of nine divergent
    copies.  Every field is also settable inline through
    [`TLGBuilder`][fleet.tlg.TLGBuilder].  The spec is the whole engine
    contract: [`summarize_spec()`][fleet.tlg.summarize_spec] reads every
    engine argument from it (ADR-0005).
    """

    #: The cards ``context`` tag written to every ARD row.  One spec
    #: class serves one template method, so the tag is a class fact,
    #: not a YAML field.
    context: ClassVar[str] = ""
    #: ``True`` when ``rows`` is a hierarchy (SOC → PT, PARAM → visit);
    #: ``False`` when each row field is an independent flat breakdown.
    nested: ClassVar[bool] = False
    #: Extra text for the missing-prefilter-column error (e.g. how to
    #: state a post-baseline rule without ONTRTFL).
    prefilter_hint: ClassVar[str] = ""
    #: Arm columns tried in order when ``columns`` is not set: the first
    #: one in the data is the arm.  Empty: ``columns[0]`` is the arm.
    arm_fallback: ClassVar[tuple[str, ...]] = ()

    output_type: str = "summary"
    rows: list[Row] = Field(
        default_factory=list,
        description=(
            "Row groupings (hierarchy for nested templates).  Set inline "
            "via [`TLGBuilder.rows()`][fleet.tlg.TLGBuilder.rows]."
        ),
    )
    uncoded: Uncoded | None = Field(
        default=None,
        description=(
            "The uncoded rule: coding columns whose nulls become a "
            "visible level before counting.  Each template sets its own "
            "default; ``null`` switches the rule off.  Set inline via "
            "[`TLGBuilder.uncoded()`][fleet.tlg.TLGBuilder.uncoded]."
        ),
    )
    prefilter: Any | None = Field(
        default=None,
        description=(
            "The template's own record filter, applied after "
            "``dataset_filter`` — a ``pl.Expr`` or a string expression "
            '(e.g. ``\'pl.col("ABLFL").ne_missing("Y")\'`` on a '
            "change-from-baseline table).  Each template sets its own "
            "default; ``null`` switches it off.  Every column it names "
            "is a required column.  Set inline via "
            "[`TLGBuilder.prefilter()`][fleet.tlg.TLGBuilder.prefilter]."
        ),
    )

    _validate_prefilter = field_validator("prefilter")(_check_filter_field)
    missing: MissingLevel | None = Field(
        default=None,
        description=(
            "The missing-level rule: category columns whose null or blank "
            'values are counted in a "Missing" row, last in the block, '
            "with big N as the percent base.  Each template sets its own "
            "default; ``null`` switches the rule off.  Set inline via "
            "[`TLGBuilder.missing()`][fleet.tlg.TLGBuilder.missing]."
        ),
    )
    adsl_group_col: str | None = Field(
        default=None,
        description=(
            "Arm column of ADSL for the big N when it differs from the "
            "analysis arm column (e.g. ``TRT01A`` for an ADAE grouped by "
            "``TRTA``).  The arm values must match.  In a crossover the "
            "N is then the period 1 count.  Set inline via "
            "[`TLGBuilder.population()`][fleet.tlg.TLGBuilder.population]; "
            "CLI ``--adsl-groupby``."
        ),
    )
    columns: list[str] = Field(
        default_factory=lambda: ["TRTA"],
        description=(
            "Column-grouping variables (typically a treatment column).  "
            "Exactly one entry — multi-column grouping is not implemented "
            "yet, and the engine would silently read only the first.  "
            "Set inline via [`TLGBuilder.by()`][fleet.tlg.TLGBuilder.by]."
        ),
    )
    statistics: list[Statistic] = Field(
        default_factory=lambda: [Statistic.N_SUBJECTS, Statistic.N_PCT],
        description=(
            "Statistics computed for each row.  Set inline via "
            "[`TLGBuilder.stats()`][fleet.tlg.TLGBuilder.stats]."
        ),
    )
    pools: list[GroupPool] = Field(
        default_factory=list,
        description=(
            "Composite (pooled) treatment groups.  Set inline via "
            "[`TLGBuilder.pools()`][fleet.tlg.TLGBuilder.pools]."
        ),
    )
    column_order: list[str] = Field(
        default_factory=list,
        description=(
            "Explicit ordering of column labels in the rendered output.  "
            "Set inline via "
            "[`TLGBuilder.column_order()`][fleet.tlg.TLGBuilder.column_order]."
        ),
    )
    value_col: str = Field(
        default="AVAL",
        description=(
            "Analysis-value column used for continuous statistics "
            "(mean/SD/median/…).  Summarize ``CHG``, ``PCHG`` or ``BASE`` "
            "by pointing this at the column — no pre-renaming needed.  "
            "When the column is missing but continuous statistics are "
            "requested, the engine raises instead of emitting null stats."
        ),
    )
    label_col: str | None = Field(
        default=None,
        description=(
            "Column holding display labels for the first row field's "
            'values (e.g. ``"PARAM"`` when the row field is '
            '``"PARAMCD"``) so stubs show display names instead of '
            "codes.  ``None`` shows the raw values."
        ),
    )
    decimals: dict[str, str] | None = Field(
        default=None,
        description=(
            "Per-statistic format overrides — ARD ``stat_name`` (e.g. "
            '``"mean"``, ``"sd"``, ``"pct"``) to format string (e.g. '
            '``"xx.xx"``).  Overrides the built-in defaults for this '
            "table; individual rows may override again via "
            ":attr:`Row.decimals`.  A key that is not an ARD stat name "
            "or a pattern that is not ``xx.x`` raises."
        ),
    )

    @field_validator("decimals")
    @classmethod
    def _check_decimals(cls, value: dict[str, str] | None) -> dict[str, str] | None:
        return check_decimals(value)

    def prefilter_columns(self) -> list[str]:
        """Return the columns the spec's prefilter names.

        Every one of them is a required column of the template, so a
        change table's ``ABLFL`` guard makes ``ABLFL`` required and
        ``prefilter=None`` lifts that requirement with it.

        Returns:
            list[str]: Column names in first-seen order; empty when the
                prefilter is ``None``.

        Examples:
            ``LBChgSpec().prefilter_columns() == ["ABLFL", "CHG"]``
        """
        expr = resolve_filter(self.prefilter)
        if expr is None:
            return []
        return list(dict.fromkeys(expr.meta.root_names()))

    def default_group_col(self, columns: Iterable[str]) -> str:
        """Return the arm column of a run that gives no ``groupby``.

        A subject-level template (DM, DS on ADSL) sets
        ``arm_fallback = ("TRT01A", "TRT01P")``: when ``columns`` is not
        set, the first of them in the data is the arm.  In all other
        cases the arm is ``columns[0]``.

        Args:
            columns: Column names of the analysis dataset.

        Returns:
            str: The arm column.  When no fallback column is in the
                data, ``columns[0]``, so the required-columns error
                names it.

        Examples:
            ``DMSummarySpec().default_group_col(["USUBJID", "TRT01P"]) == "TRT01P"``
        """
        if self.arm_fallback and "columns" not in self.model_fields_set:
            present = set(columns)
            found = next((c for c in self.arm_fallback if c in present), None)
            if found is not None:
                return found
        return self.columns[0] if self.columns else "TRTA"

    def check(self, df: pl.DataFrame, *, group_col: str | None = None) -> list[str]:
        """Run the pre-validation diagnostic without computing.

        The base checks (required columns, prefilter columns, required
        flag values) plus one line per row field absent from *df*, for
        which the engine stops.

        Args:
            df: The DataFrame to check.
            group_col: Treatment-arm column.  ``None`` takes the arm a
                run without ``groupby`` takes
                ([`default_group_col()`][fleet.tlg.SummarySpecBase.default_group_col]).

        Returns:
            list[str]: Diagnostic messages (empty if all checks pass).

        Examples:
            ``MHSummarySpec().check(admh)``
        """
        group_col = group_col or self.default_group_col(df.columns)
        diagnostics = super().check(df, group_col=group_col)
        available = set(df.columns)
        for row_def in self.rows:
            if row_def.field not in available:
                diagnostics.append(
                    f"MISSING ROW FIELD: Column '{row_def.field}' not present — "
                    f"the '{row_def.label or row_def.field}' rows cannot be built "
                    "and the table stops."
                )
        return diagnostics

    def leaf_rank(self) -> tuple[list[str], str] | None:
        """Return the rank that reduces the last row level, or ``None``.

        A worst-case table (greatest intensity, highest grade) counts a
        subject once at the worst value of its last row field.  The
        engine applies the rank after the pools, at the last depth only,
        and prints the levels of that field in the order of the rank.

        Returns:
            tuple[list[str], str] | None: The values from least to most
                severe and the spec field name that holds them; ``None``
                for a table without a reduction.

        Examples:
            ``AESeveritySpec().leaf_rank() == (["MILD", "MODERATE", "SEVERE"], "severity_order")``
        """
        return None

    @field_validator("columns")
    @classmethod
    def _single_group_column(cls, value: list[str]) -> list[str]:
        """Reject multi-column (or empty) grouping loudly.

        The engine reads only ``columns[0]``; accepting more would
        silently discard the rest of the grouping.
        """
        if len(value) != 1:
            raise ValueError(
                f"'columns' must contain exactly one treatment-arm column "
                f"(got {value!r}). Multi-column grouping is not implemented "
                "— the engine would silently read only the first entry. "
                "Move additional grouping into the row hierarchy ('rows') "
                "or file a feature request."
            )
        return value


def check_listing_columns(spec: TLGSpec, available: set[str]) -> None:
    """Raise when a listing column that the user set is not in the data.

    The default columns of a listing template that the data lacks are
    left out.  A column the user named is a request: a typo must stop
    the listing, as SAS stops on an unknown variable.

    Args:
        spec: A listing spec with a ``columns`` list of ``Column``.
        available: Column names of the listing frame.

    Raises:
        SchemaError: If ``columns`` differs from the template default and
            names an absent column.

    Examples:
        ``check_listing_columns(AEListingSpec(columns=[Column(field="AEDECODE")]), set(adae.columns))``
    """
    if spec.uses_default("columns"):
        return
    absent = [c.field for c in getattr(spec, "columns", []) if c.field not in available]
    if absent:
        raise SchemaError(
            f"Listing column(s) {absent} are not in the analysis dataset. "
            f"Available: {sorted(available)}"
        )


def change_from_baseline_prefilter(value_col: str) -> str:
    """Return the prefilter every change-from-baseline table starts from.

    Drops the baseline record (``ABLFL`` is ``Y``; ADaM codes the flag
    as Y / null, so the test is null-safe) and records with no change
    value, so the paired n counts subjects with a change at the visit.

    Args:
        value_col: The change column the table summarises (``CHG``,
            ``PCHG``).

    Returns:
        str: The expression string, YAML-serialisable.

    Examples:
        ``change_from_baseline_prefilter("CHG")`` gives
        ``'pl.col("ABLFL").ne_missing("Y") & pl.col("CHG").is_not_null()'``.
    """
    return f'pl.col("ABLFL").ne_missing("Y") & pl.col("{value_col}").is_not_null()'


def _enum_to_value(obj: Any) -> Any:
    """Recursively convert Enum instances to their ``.value``."""
    if isinstance(obj, Enum):
        return obj.value
    if isinstance(obj, dict):
        return {k: _enum_to_value(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_enum_to_value(v) for v in obj]
    return obj
