"""
Render data models and ARD → display shaping utilities.

Phase 1 (display contract) and Phase 2 (shaping) live here.

Display contract (derived from NEST AET01 / pharma conventions)
----------------------------------------------------------------

**Summary table layout:**

    ┌───────────────────────────────────────────────────────────────┐
    │  Title                                                       │
    │  Subtitle                                                    │
    ├──────────────────────┬──────────────┬──────────────┬─────────┤
    │                      │ Placebo      │ Drug A       │ Total   │
    │                      │ (N=xx)       │ (N=xx)       │ (N=xx)  │
    ├──────────────────────┼──────────────┼──────────────┼─────────┤
    │ Subjects with any AE │  xx (xx.x%)  │  xx (xx.x%)  │  ...    │  ← header row
    │ ≥1 SAE               │  xx (xx.x%)  │  ... ...     │  ...    │  ← header row
    ├──────────────────────┼──────────────┼──────────────┼─────────┤
    │ SOC Label            │  xx (xx.x%)  │  xx (xx.x%)  │  ...    │  ← group2 stub
    │   PT Label           │  xx (xx.x%)  │  xx (xx.x%)  │  ...    │  ← data row
    │   PT Label           │  xx (xx.x%)  │  ...         │  ...    │
    │ SOC Label            │  xx (xx.x%)  │  ...         │  ...    │
    │   PT Label           │  xx (xx.x%)  │  ...         │  ...    │
    ├──────────────────────┴──────────────┴──────────────┴─────────┤
    │  Footnote 1                                                  │
    │  Footnote 2                                                  │
    └──────────────────────────────────────────────────────────────┘

**Listing layout:**

    ┌──────────┬───────────┬──────────┬──────────┐
    │  Title   │           │          │          │
    │  Subtitle│           │          │          │
    ├──────────┼───────────┼──────────┼──────────┤
    │ Subject  │ Treatment │ SOC      │ PT       │
    ├──────────┼───────────┼──────────┼──────────┤
    │ 01-001   │ Placebo   │ ...      │ ...      │
    │ 01-002   │ Drug A    │ ...      │ ...      │
    ├──────────┴───────────┴──────────┴──────────┤
    │  Footnote                                   │
    └─────────────────────────────────────────────┘

**Column roles** (ARD → display mapping):

  - ``group1_level``     → column headers (one column per arm)
  - Big-N (stat_name=N)  → appended to arm header as "(N=xx)"
  - ``variable``         → row type discriminator:
      - ``""`` + stat_name ``"N"``   → big-N (consumed into headers, not rendered as row)
      - ``""`` + other stat          → header row (no indent, label from variable_level)
      - non-empty                    → hierarchy row
  - ``variable_level``   → left-stub row label
  - ``stat_fmt`` / ``stat`` → cell values (formatted string preferred)

**Row types and indentation:**

  - ``header``:  ``variable == ""`` — no indent, not bold, separator above hierarchy
  - ``group``:   parent stub row — level-0 indent, bold (SOC or PARAMCD);
    a count parent (SOC) carries its own n (%) cells, a parent of
    continuous rows (PARAMCD) stays blank
  - ``section``: variable-label heading above a flat block — level-0 indent, bold
  - ``data``:    level row under a group/section — level-1 indent
  - ``flat``:    level row without a section — level-0 indent, not bold
  - ``stat``:    one statistic of a continuous level — one deeper than its level row

**Stat handling for display:**

  - Count cells: ``n`` and ``pct`` merge into ``"n (xx.x%)"``; a nonzero
    percentage that would display as zero renders ``"n (<0.1%)"``.
    With ``n_events`` the cell is ``"n (xx.x%) E"`` and a footnote
    explains the form.  With a per-cell denominator (``N`` on a level
    row, as LBT04) the cell is ``"n/N (xx.x%)"``, and ``"n/N"`` when
    n or N is 0.
  - Continuous cells (any stat beyond N/n/pct/n_events): the level
    becomes a stub row and every statistic gets its own display row
    (label from ``stat_label``, order following the ARD) — the
    universal pharma layout for VS/LB/EG summaries.
"""

from __future__ import annotations

import math
import re
from collections.abc import Callable
from dataclasses import dataclass, field, replace

import polars as pl

from .._ard import level_text
from .._specs import SchemaError

# ------------------------------------------------------------------ #
# Phase 1 — Display contract models                                    #
# ------------------------------------------------------------------ #


@dataclass
class RenderMetadata:
    """Metadata for rendering a TLG output.

    Args:
        title: Table/listing title (e.g. "Table 14.3.1.1").
        subtitle: Subtitle line (e.g. "Summary of AEs — Safety Population").
        footnotes: List of footnote strings.
        page_by: ARD variable to page-break on (e.g. ``"PARAMCD"``).
            Tables only: :func:`paginate` and the table renderers honour
            it; a listing has no page_by.
        population: Population label (e.g. "Safety Population").
        datasource: Data source label (e.g. "ADAE").
    """

    title: str = ""
    subtitle: str = ""
    footnotes: list[str] = field(default_factory=list)
    page_by: str | None = None
    population: str = ""
    datasource: str = ""


@dataclass
class ColumnHeader:
    """A single column header in the display table.

    Args:
        label: Arm label (e.g. "Placebo").
        big_n: Subject count for denominator display.
    """

    label: str
    big_n: int | None = None

    @property
    def display(self) -> str:
        """Header text with optional (N=xx) suffix."""
        if self.big_n is not None:
            return f"{self.label}\n(N={self.big_n})"
        return self.label


@dataclass
class TableRow:
    """A single row in the display table.

    Args:
        label: Left-stub text.
        row_type: One of ``"header"``, ``"group"``, ``"section"``,
            ``"data"``, ``"flat"``, ``"stat"``.
        indent: Indentation level (0, 1, 2).
        cells: Mapping from arm label → formatted cell string.
        bold: Whether the row label should be bold.
        variable: Source ARD variable this row belongs to (used by
            :func:`paginate` to honour ``page_by``).
    """

    label: str
    row_type: str  # "header", "group", "section", "data", "flat", "stat"
    indent: int = 0
    cells: dict[str, str] = field(default_factory=dict)
    bold: bool = False
    variable: str = ""


@dataclass
class TableModel:
    """Display-ready wide-format table model.

    This is the intermediate representation between ARD and rendered output.
    Renderers (HTML, PDF, slides) consume this model — not the raw ARD.

    Args:
        metadata: Title, subtitle, footnotes, etc.
        columns: Ordered list of column headers.
        rows: Ordered list of table rows.
        stub_label: Label for the left-stub column (e.g. "" or "Term").
    """

    metadata: RenderMetadata
    columns: list[ColumnHeader]
    rows: list[TableRow]
    stub_label: str = ""


@dataclass
class ListingModel:
    """Display-ready listing model.

    Args:
        metadata: Title, subtitle, footnotes, etc.
        column_labels: Ordered column display labels.
        data: List of row dicts (label → value).
    """

    metadata: RenderMetadata
    column_labels: list[str]
    data: list[dict[str, str]]


# ------------------------------------------------------------------ #
# Phase 2 — ARD → TableModel shaping                                  #
# ------------------------------------------------------------------ #


def _sub_threshold(pct_str: str) -> str:
    """``"<0.1"``-style display for a formatted percentage of zero.

    The threshold matches the display precision: ``"0.0"`` → ``"<0.1"``,
    ``"0.00"`` → ``"<0.01"``, ``"0"`` → ``"<1"``.
    """
    decimals = len(pct_str.split(".")[1]) if "." in pct_str else 0
    return f"<{10**-decimals:.{decimals}f}" if decimals else "<1"


def _super_threshold(pct_str: str) -> str:
    """``">99.9"``-style display for a percentage below 100 that rounds to 100.

    The threshold matches the display precision: ``"100.0"`` → ``">99.9"``,
    ``"100.00"`` → ``">99.99"``, ``"100"`` → ``">99"``.
    """
    decimals = len(pct_str.split(".")[1]) if "." in pct_str else 0
    return f">{100 - 10**-decimals:.{decimals}f}"


def _rounds_up_to_all(pct_str: str, pct_raw: float | None) -> bool:
    """Whether a percentage below 100 displays as 100 (not all subjects)."""
    try:
        return pct_raw is not None and pct_raw < 100 and float(pct_str) == 100.0
    except ValueError:
        return False


def _formats_to_zero(pct_str: str) -> bool:
    """Whether a formatted percentage string displays as zero."""
    try:
        return float(pct_str) == 0.0
    except ValueError:
        return False


def _merge_n_pct(n_val: str, pct_val: str, pct_raw: float | None = None) -> str:
    """Merge n and pct formatted values into ``"n (xx.x%)"`` string.

    A missing percentage (no denominator) shows the count alone — never
    a fabricated ``0%``.  A zero count shows no percentage, as a SAS
    PROC REPORT shell.  A nonzero count whose percentage displays as
    zero renders the sub-threshold form ``"n (<0.1%)"``.  A percentage
    below 100 that displays as 100 renders ``"n (>99.9%)"``, so that
    ``100.0%`` means all subjects.  A ``%`` that the pct format already
    carries (``"xx.x%"``) is not doubled.

    Args:
        n_val: Formatted n count string.
        pct_val: Formatted percentage string.
        pct_raw: The unrounded percentage, when known.

    Returns:
        str: Merged display string.
    """
    n_str = n_val.strip() if n_val else ""
    pct_str = pct_val.strip().removesuffix("%") if pct_val else ""

    if not n_str:
        return ""
    if _formats_to_zero(n_str):
        return n_str
    if not pct_str:
        return n_str
    if _formats_to_zero(pct_str):
        # n > 0 with a computed denominator ⇒ the true pct is > 0; it
        # merely rounds below the display precision.
        return f"{n_str} ({_sub_threshold(pct_str)}%)"
    if _rounds_up_to_all(pct_str, pct_raw):
        return f"{n_str} ({_super_threshold(pct_str)}%)"
    return f"{n_str} ({pct_str}%)"


def _pct_display(pct_str: str, pct_raw: float | None) -> str:
    """Standalone percentage display, identical in behaviour to merged cells."""
    pct_str = pct_str.strip().removesuffix("%")
    if not pct_str:
        return ""
    if pct_raw is not None and pct_raw > 0 and _formats_to_zero(pct_str):
        return f"{_sub_threshold(pct_str)}%"
    if _rounds_up_to_all(pct_str, pct_raw):
        return f"{_super_threshold(pct_str)}%"
    return f"{pct_str}%"


#: Count-type stat names — everything else is a continuous statistic.
_COUNT_STAT_NAMES = frozenset({"N", "n", "pct", "n_events"})

#: Footnote added when count cells carry an event count.
EVENTS_FOOTNOTE = "n (%) E: n = number of subjects, E = number of events."

#: Display-row identity: (group2, group2_level, variable, variable_level).
_RowKey = tuple[str, str, str, str]


def _collect_cell_stats(
    vl_rows: pl.DataFrame,
    arm_order: list[str],
) -> tuple[list[str], dict[str, str], dict[str, dict[str, tuple[str, float | None]]]]:
    """Per-arm statistics for one display key.

    Returns:
        Tuple of (stat order, stat_name → stat_label, arm → stat_name →
        (formatted string, raw value)).
    """
    stat_order: list[str] = []
    stat_labels: dict[str, str] = {}
    per_arm: dict[str, dict[str, tuple[str, float | None]]] = {arm: {} for arm in arm_order}
    for sr in vl_rows.iter_rows(named=True):
        sname = sr["stat_name"]
        if sname not in stat_labels:
            stat_order.append(sname)
            stat_labels[sname] = sr["stat_label"] or sname
        arm = sr["group1_level"]
        if arm not in per_arm:
            continue
        # Prefer stat_fmt, fall back to stat
        sfmt = sr.get("stat_fmt") or ""
        raw = sr["stat"]
        if not sfmt and raw is not None and math.isfinite(raw):
            sfmt = level_text(raw)
        per_arm[arm][sname] = (sfmt, raw)
    return stat_order, stat_labels, per_arm


def _count_cell(stats: dict[str, tuple[str, float | None]]) -> str:
    """One count cell: ``n (%)``, ``n/N (%)``, plus the event count."""
    n_str = stats.get("n", ("", None))[0].strip()
    pct_str, pct_raw = stats.get("pct", ("", None))
    if "N" in stats:
        # Per-cell denominator (LBT04): the reader must see N.
        den_str = stats["N"][0].strip()
        if not n_str or _formats_to_zero(n_str) or not den_str or _formats_to_zero(den_str):
            return f"{n_str or '0'}/{den_str or '0'}"
        merged = _merge_n_pct(den_str, pct_str, pct_raw)
        return f"{n_str}/{merged}"
    cell = _merge_n_pct(n_str, pct_str, pct_raw) if "pct" in stats else n_str
    events = stats.get("n_events", ("", None))[0].strip()
    if events and cell and not _formats_to_zero(cell):
        cell = f"{cell} {events}"
    return cell


def _merged_cells(
    arm_order: list[str],
    per_arm: dict[str, dict[str, tuple[str, float | None]]],
) -> dict[str, str]:
    """One display string per arm for a count-type key (n/pct merge)."""
    cells: dict[str, str] = {}
    for arm in arm_order:
        stats = per_arm.get(arm, {})
        if not stats:
            cells[arm] = ""
        elif "n" in stats:
            cells[arm] = _count_cell(stats)
        elif "pct" in stats:
            cells[arm] = _pct_display(*stats["pct"])
        else:
            cells[arm] = next(iter(stats.values()), ("", None))[0]
    return cells


def _stat_rows(
    stat_order: list[str],
    stat_labels: dict[str, str],
    arm_order: list[str],
    per_arm: dict[str, dict[str, tuple[str, float | None]]],
    *,
    indent: int,
    variable: str,
) -> list[TableRow]:
    """One display row per statistic — the continuous-cell layout.

    ``n`` and ``pct`` still merge into a single ``"n (%)"`` row; every
    other statistic gets its own row labelled from ``stat_label``, in
    the ARD's statistic order.
    """
    rows: list[TableRow] = []
    merge_n_pct = "n" in stat_order and "pct" in stat_order
    for sname in stat_order:
        if merge_n_pct and sname == "pct":
            continue  # consumed into the "n (%)" row
        if merge_n_pct and sname == "n":
            label = stat_labels.get("pct", "n (%)")
            cells = {
                arm: _merge_n_pct(
                    per_arm.get(arm, {}).get("n", ("", None))[0],
                    *per_arm.get(arm, {}).get("pct", ("", None)),
                )
                for arm in arm_order
            }
        else:
            label = stat_labels[sname]
            cells = {arm: per_arm.get(arm, {}).get(sname, ("", None))[0] for arm in arm_order}
            if sname == "pct":
                cells = {
                    arm: _pct_display(*per_arm.get(arm, {}).get(sname, ("", None)))
                    for arm in arm_order
                }
        rows.append(
            TableRow(
                label=label,
                row_type="stat",
                indent=indent,
                cells=cells,
                variable=variable,
            )
        )
    return rows


def _ordered_display_keys(row_keys: list[_RowKey]) -> list[_RowKey]:
    """Group children directly under their parent stub, preserving order.

    Nested ARDs emit all parent rows first and all child rows after —
    for display each parent must be followed by its own children.
    """
    variable_set = {k[2] for k in row_keys}
    consumed: set[_RowKey] = set()
    ordered: list[_RowKey] = []

    def _children_of(parent_var: str, parent_level: str) -> list[_RowKey]:
        return [k for k in row_keys if k[0] == parent_var and k[1] == parent_level]

    for key in row_keys:
        if key in consumed:
            continue
        g2, _g2l, variable, variable_level = key
        if not g2 and variable in {k[0] for k in row_keys if k[0]}:
            # Explicit parent stub: emit it, then its children.
            ordered.append(key)
            consumed.add(key)
            for child in _children_of(variable, variable_level):
                ordered.append(child)
                consumed.add(child)
        elif g2 and g2 not in variable_set:
            # Child without explicit parent rows (synthetic parent):
            # keep all children of the same parent level together.
            for child in _children_of(g2, _g2l):
                if child not in consumed:
                    ordered.append(child)
                    consumed.add(child)
        else:
            ordered.append(key)
            consumed.add(key)
    return ordered


def ard_to_table_model(
    ard: pl.DataFrame,
    metadata: RenderMetadata | None = None,
) -> TableModel:
    """Shape a long-format ARD into a display-ready ``TableModel``.

    This is the core Phase 2 shaping function.  It:
    1. Extracts big-N from ``stat_name == "N"`` rows → column headers.
    2. Identifies header rows (``variable == ""``) → ``TableRow(row_type="header")``.
    3. Emits parent stubs (``"group"``), flat-block headings
       (``"section"`` from ``variable_label``), and level rows.
    4. Merges ``n`` + ``pct`` count stats into single display cells;
       expands continuous statistics into one display row per statistic
       under the level stub (the universal pharma layout).

    Args:
        ard: An ARD DataFrame in the {cards} long layout.
        metadata: Optional render metadata.  If ``None``, a blank
            ``RenderMetadata`` is used.

    Returns:
        TableModel: A display-ready table model suitable for any renderer.

    References:
        ADR-0039 (SOC row count, ``n (%) E`` and ``n/N (%)`` cells).

    Examples:
        Shape an ARD for rendering::

            spec = AESummarySpec(adsl_group_col="TRT01A")
            ard = adae.tlg.ae.t_summary(spec=spec, adsl=adsl)
            model = ard_to_table_model(ard, RenderMetadata(title="Table 14.3.1.1"))
    """
    meta = metadata or RenderMetadata()
    # The group columns are optional in the ARD schema.
    ard = ard.with_columns(
        pl.lit("", dtype=pl.Utf8).alias(c)
        for c in ("group2", "group2_level")
        if c not in ard.columns
    )

    # ── 1. Extract column order (arms) ──
    # Respect the order already present in the ARD (set by column_order in spec)
    arm_order: list[str] = []
    seen: set[str] = set()
    for val in ard["group1_level"].to_list():
        if val and val not in seen:
            arm_order.append(val)
            seen.add(val)

    # ── 2. Extract big-N for column headers ──
    big_n_rows = ard.filter((pl.col("stat_name") == "N") & (pl.col("variable") == ""))
    big_n_map: dict[str, int] = {}
    for row in big_n_rows.iter_rows(named=True):
        arm = row["group1_level"]
        val = row["stat"]
        if arm and val is not None and math.isfinite(val):
            big_n_map[arm] = int(val)

    columns = [ColumnHeader(label=arm, big_n=big_n_map.get(arm)) for arm in arm_order]

    # ── 3. Get non-big-N rows ──
    data_rows = ard.filter(~((pl.col("stat_name") == "N") & (pl.col("variable") == "")))

    # ── 4. Display-row identity in appearance order ──
    # Nested ARDs emit the same child level once per parent, so the
    # parent lineage must be part of the display-row identity or cells
    # from different parents collapse into one row (last-write-wins).
    row_keys: list[_RowKey] = []
    row_keys_seen: set[_RowKey] = set()
    var_labels: dict[str, str] = {}
    has_var_label = "variable_label" in ard.columns
    for row in data_rows.iter_rows(named=True):
        key = (
            row.get("group2") or "",
            row.get("group2_level") or "",
            row["variable"],
            row["variable_level"],
        )
        if key not in row_keys_seen:
            row_keys.append(key)
            row_keys_seen.add(key)
        if has_var_label and row["variable"] not in var_labels:
            var_labels[row["variable"]] = row.get("variable_label") or ""

    variable_set = {k[2] for k in row_keys}
    parent_vars = {k[0] for k in row_keys if k[0]}
    explicit_parents = parent_vars & variable_set
    # A parent of continuous rows (PARAMCD) keeps a blank stub; a count
    # parent (SOC) prints its own subject count.
    continuous_parents = set(
        data_rows.filter(~pl.col("stat_name").is_in(list(_COUNT_STAT_NAMES)))
        .select(pl.col("group2").fill_null(""), pl.col("group2_level").fill_null(""))
        .iter_rows()
    )
    stat_names = set(data_rows["stat_name"].unique().to_list())
    if {"n", "n_events"} <= stat_names and EVENTS_FOOTNOTE not in meta.footnotes:
        meta = replace(meta, footnotes=[*meta.footnotes, EVENTS_FOOTNOTE])

    # Stub column heading: one line per hierarchy level, top level first
    # and each child indented ("System Organ Class" / "  Preferred Term").
    # Non-breaking spaces survive the renderers' whitespace collapsing.
    stub_label = ""
    for k in row_keys:
        if not k[0] and k[2] in explicit_parents:
            parent = k[2]
            lines = [var_labels.get(parent, "")]
            for child in dict.fromkeys(kk[2] for kk in row_keys if kk[0] == parent):
                if child != parent and var_labels.get(child):
                    lines.append("  " + var_labels[child])
            stub_label = "\n".join(line for line in lines if line.strip())
            break

    # ── 5. Build display rows ──
    table_rows: list[TableRow] = []
    current_section: str | None = None
    current_synth_parent: tuple[str, str] | None = None

    for g2, g2l, variable, variable_level in _ordered_display_keys(row_keys):
        vl_rows = data_rows.filter(
            (pl.col("group2").fill_null("") == g2)
            & (pl.col("group2_level").fill_null("") == g2l)
            & (pl.col("variable") == variable)
            & (pl.col("variable_level") == variable_level)
        )
        stat_order, stat_labels, per_arm = _collect_cell_stats(vl_rows, arm_order)
        continuous = any(s not in _COUNT_STAT_NAMES for s in stat_order)
        empty_cells = {arm: "" for arm in arm_order}

        # ── Structure: header / group stub / synthetic parent / section ──
        if variable == "":
            # Header row (OverallStat)
            current_section = None
            current_synth_parent = None
            row_type, indent, bold = "header", 0, False
        elif variable in explicit_parents and not g2:
            # Parent stub row: SOC prints its count, PARAMCD stays blank.
            current_section = None
            current_synth_parent = None
            table_rows.append(
                TableRow(
                    label=variable_level,
                    row_type="group",
                    indent=0,
                    cells=dict(empty_cells)
                    if (variable, variable_level) in continuous_parents
                    else _merged_cells(arm_order, per_arm),
                    bold=True,
                    variable=variable,
                )
            )
            continue
        elif g2:
            # Child level inside a hierarchy.
            current_section = None
            if g2 not in explicit_parents:
                # No explicit parent rows — synthesise the stub from the
                # parent level so children don't float unanchored.
                if current_synth_parent != (g2, g2l):
                    table_rows.append(
                        TableRow(
                            label=g2l,
                            row_type="group",
                            indent=0,
                            cells=dict(empty_cells),
                            bold=True,
                            variable=g2,
                        )
                    )
                    current_synth_parent = (g2, g2l)
            else:
                current_synth_parent = None
            row_type, indent, bold = "data", 1, False
        else:
            # Flat block — emit the variable label as a section heading.
            current_synth_parent = None
            section_label = var_labels.get(variable, "")
            if section_label:
                if current_section != variable:
                    table_rows.append(
                        TableRow(
                            label=section_label,
                            row_type="section",
                            indent=0,
                            cells=dict(empty_cells),
                            bold=True,
                            variable=variable,
                        )
                    )
                    current_section = variable
                row_type, indent, bold = "data", 1, False
            else:
                current_section = None
                row_type, indent, bold = "flat", 0, False

        # ── Cells: merged count cell, or one row per statistic ──
        if continuous:
            table_rows.append(
                TableRow(
                    label=variable_level,
                    row_type=row_type,
                    indent=indent,
                    cells=dict(empty_cells),
                    bold=bold,
                    variable=variable,
                )
            )
            table_rows += _stat_rows(
                stat_order,
                stat_labels,
                arm_order,
                per_arm,
                indent=indent + 1,
                variable=variable,
            )
        else:
            table_rows.append(
                TableRow(
                    label=variable_level,
                    row_type=row_type,
                    indent=indent,
                    cells=_merged_cells(arm_order, per_arm),
                    bold=bold,
                    variable=variable,
                )
            )

    return TableModel(metadata=meta, columns=columns, rows=table_rows, stub_label=stub_label)


# ------------------------------------------------------------------ #
# Pagination — model layer, inherited by every renderer                 #
# ------------------------------------------------------------------ #


def _is_stub_only(row: TableRow) -> bool:
    """Whether a row is a stub or heading that must not end a page.

    A group or section row is a stub even when it carries a SOC count.
    """
    return row.row_type in ("group", "section") or all(v == "" for v in row.cells.values())


def _is_heading(row: TableRow) -> bool:
    """Whether a row is a heading that must not end a page."""
    return row.row_type != "stat" and _is_stub_only(row)


def _ancestors(rows: list[TableRow], idx: int) -> list[TableRow]:
    """The rows that ``rows[idx]`` belongs to (by indent), top level first."""
    found: list[TableRow] = []
    level = rows[idx].indent
    for row in reversed(rows[:idx]):
        if level == 0:
            break
        if row.indent < level:
            found.append(row)
            level = row.indent
    return found[::-1]


def _continued(row: TableRow) -> TableRow:
    """An empty-cell copy of a parent row, repeated at the top of a page."""
    return TableRow(
        label=f"{row.label} (continued)",
        row_type=row.row_type,
        indent=row.indent,
        cells=dict.fromkeys(row.cells, ""),
        bold=row.bold,
        variable=row.variable,
    )


def _units(rows: list[TableRow]) -> list[list[int]]:
    """Row indices grouped into units to keep on one page.

    A run of statistic rows is one unit, and stub-only rows join the
    unit that follows them, so a heading never ends a page.
    """
    units: list[list[int]] = []
    pending: list[int] = []
    i = 0
    while i < len(rows):
        if _is_heading(rows[i]):
            pending.append(i)
            i += 1
            continue
        j = i + 1
        if rows[i].row_type == "stat":
            while j < len(rows) and rows[j].row_type == "stat" and rows[j].indent == rows[i].indent:
                j += 1
        units.append(pending + list(range(i, j)))
        pending = []
        i = j
    if pending:
        units.append(pending)
    return units


def _chunk_rows(
    rows: list[TableRow],
    rows_per_page: int | None,
    *,
    row_cost: Callable[[TableRow], float] | None = None,
    budget: float | None = None,
) -> list[list[TableRow]]:
    """Split *rows* into pages by row count and, optionally, by a cost budget.

    A page that starts inside a block repeats the open parent rows as
    empty-cell ``(continued)`` rows, counted in the page.  A statistic
    block stays on one page when it fits, and a heading never ends a
    page.  A unit larger than a page is split row by row.
    """
    cost = row_cost or (lambda _row: 0.0)
    pages: list[list[TableRow]] = []
    page: list[TableRow] = []
    used = 0.0
    real = False  # the page holds at least one row of its own

    def fits(extra_cost: float, extra_rows: int) -> bool:
        within_rows = rows_per_page is None or len(page) + extra_rows <= rows_per_page
        within_budget = budget is None or used + extra_cost <= budget
        return within_rows and within_budget

    def new_page(first: int) -> None:
        nonlocal page, used, real
        pages.append(page)
        page = [_continued(a) for a in _ancestors(rows, first)]
        used = sum(cost(r) for r in page)
        real = False

    def add(i: int) -> None:
        nonlocal used, real
        page.append(rows[i])
        used += cost(rows[i])
        real = True

    for unit in _units(rows):
        unit_cost = sum(cost(rows[i]) for i in unit)
        if real and not fits(unit_cost, len(unit)):
            new_page(unit[0])
        if fits(unit_cost, len(unit)):
            for i in unit:
                add(i)
            continue
        for i in unit:
            if real and not _is_heading(page[-1]) and not fits(cost(rows[i]), 1):
                new_page(i)
            add(i)
    if page:
        pages.append(page)
    return pages


def check_rows_per_page(rows_per_page: int | None) -> None:
    """Raise when *rows_per_page* is below 1.

    Args:
        rows_per_page: The page size, or ``None`` for no splitting.

    Raises:
        SchemaError: If *rows_per_page* is 0 or negative.

    Examples:
        ``check_rows_per_page(40)``
    """
    if rows_per_page is not None and rows_per_page < 1:
        raise SchemaError(f"rows_per_page must be 1 or more, got {rows_per_page}.")


def _paginate(
    model: TableModel,
    *,
    rows_per_page: int | None = None,
    page_by: str | None = None,
    row_cost: Callable[[TableRow], float] | None = None,
    budget: float | None = None,
) -> list[TableModel]:
    """Body of :func:`paginate`, with an optional per-row cost budget (RTF)."""
    check_rows_per_page(rows_per_page)
    effective_page_by = page_by or model.metadata.page_by
    if rows_per_page is None and budget is None and not effective_page_by:
        return [model]
    if effective_page_by and model.rows:
        present = list(dict.fromkeys(r.variable for r in model.rows if r.variable))
        if effective_page_by not in present:
            raise SchemaError(
                f"page_by {effective_page_by!r} is not a row variable of the table. "
                f"Row variables: {', '.join(present) or 'none'}."
            )

    # ── 1. Split into blocks at page_by stub boundaries ──
    blocks: list[list[TableRow]] = [[]]
    for row in model.rows:
        if (
            effective_page_by
            and row.variable == effective_page_by
            and row.row_type in ("group", "section")
            and blocks[-1]
        ):
            blocks.append([])
        blocks[-1].append(row)

    # ── 2. Split blocks by row count and budget ──
    pages_rows: list[list[TableRow]] = []
    for block in blocks:
        if not block:
            continue
        if rows_per_page is None and budget is None:
            pages_rows.append(block)
        else:
            pages_rows.extend(_chunk_rows(block, rows_per_page, row_cost=row_cost, budget=budget))

    if not pages_rows:
        return [model]
    return [
        TableModel(
            metadata=model.metadata,
            columns=model.columns,
            rows=rows,
            stub_label=model.stub_label,
        )
        for rows in pages_rows
    ]


def paginate(
    model: TableModel,
    *,
    rows_per_page: int | None = None,
    page_by: str | None = None,
) -> list[TableModel]:
    """Split a ``TableModel`` into display pages.

    Pagination lives in the model layer so every renderer (HTML, PDF,
    RTF, PPTX) inherits identical page composition: each page repeats
    the title, subtitle, column headers, and footnote blocks.  A page
    that starts inside a block repeats its parent rows (parameter,
    visit, SOC) with the label suffix ``(continued)`` and empty cells;
    these rows count in *rows_per_page*.  The statistic rows of one
    level stay on one page when they fit.

    Args:
        model: The display-ready table model.
        rows_per_page: Maximum body rows per page.  A stub-only row
            (group/section heading) is never left orphaned at the bottom
            of a page.  ``None`` means no row-count splitting; a value
            below 1 raises.
        page_by: ARD variable whose stub rows force a page break (e.g.
            ``"PARAMCD"`` → one page per parameter).  Defaults to
            ``model.metadata.page_by``.  The first page of each block
            has no ``(continued)`` row.  A name that is no row variable
            of the table raises.

    Returns:
        list[TableModel]: One model per page (a single-element list when
        no pagination applies).

    Raises:
        SchemaError: If *rows_per_page* is below 1 or *page_by* is not a
            row variable.

    References:
        ADR-0040 (continued parent rows).  SAS PROC REPORT keeps a block
        together or repeats its parent on the next page.

    Examples:
        One page per lab parameter, at most 20 rows each::

            from fleet.tlg.render import ard_to_table_model, paginate

            model = ard_to_table_model(ard)
            pages = paginate(model, rows_per_page=20, page_by="PARAMCD")
    """
    return _paginate(model, rows_per_page=rows_per_page, page_by=page_by)


def paginate_listing(
    model: ListingModel,
    *,
    rows_per_page: int | None = None,
) -> list[ListingModel]:
    """Split a ``ListingModel`` into display pages of *rows_per_page* rows.

    Args:
        model: The display-ready listing model.
        rows_per_page: Maximum data rows per page; ``None`` disables
            splitting.  A value below 1 raises.

    Returns:
        list[ListingModel]: One model per page.

    Raises:
        SchemaError: If *rows_per_page* is below 1.

    Examples:
        Split a long listing into 40-row pages::

            pages = paginate_listing(model, rows_per_page=40)
    """
    check_rows_per_page(rows_per_page)
    if rows_per_page is None or len(model.data) <= rows_per_page:
        return [model]
    return [
        ListingModel(
            metadata=model.metadata,
            column_labels=model.column_labels,
            data=model.data[i : i + rows_per_page],
        )
        for i in range(0, len(model.data), rows_per_page)
    ]


def _paginate_listing(
    model: ListingModel,
    *,
    rows_per_page: int | None,
    row_cost: Callable[[dict[str, str]], float],
    budget: float,
) -> list[ListingModel]:
    """Split a listing by row count and a per-row cost budget (RTF).

    Each page holds at least one row, so a row taller than the budget
    still gets a page.
    """
    check_rows_per_page(rows_per_page)
    pages: list[list[dict[str, str]]] = []
    page: list[dict[str, str]] = []
    used = 0.0
    for row in model.data:
        cost = row_cost(row)
        full = rows_per_page is not None and len(page) >= rows_per_page
        if page and (full or used + cost > budget):
            pages.append(page)
            page, used = [], 0.0
        page.append(row)
        used += cost
    if page or not pages:
        pages.append(page)
    return [
        ListingModel(metadata=model.metadata, column_labels=model.column_labels, data=data)
        for data in pages
    ]


def listing_to_model(
    listing: pl.DataFrame,
    metadata: RenderMetadata | None = None,
) -> ListingModel:
    """Shape a listing DataFrame into a display-ready ``ListingModel``.

    Args:
        listing: A Polars DataFrame from ``l_listing()``.
        metadata: Optional render metadata.

    Returns:
        ListingModel: A display-ready listing model.

    Examples:
        Shape a listing for rendering::

            listing = adae.tlg.ae.template("ael01").to_listing()
            model = listing_to_model(listing, RenderMetadata(title="Listing 16.2.7"))
    """
    meta = metadata or RenderMetadata()
    col_labels = list(listing.columns)

    data: list[dict[str, str]] = []
    for row in listing.iter_rows(named=True):
        data.append({col: _cell_text(v) for col, v in row.items()})

    return ListingModel(metadata=meta, column_labels=col_labels, data=data)


def _cell_text(value: object) -> str:
    """Listing cell text: empty for null or NaN, SAS BEST.-like for a float."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return ""
    return level_text(value)


# ------------------------------------------------------------------ #
# Count cell alignment (fixed-width renderers)                         #
# ------------------------------------------------------------------ #

#: ``n``, ``n (xx.x%)``, ``n/N (xx.x%)``, each with an optional event count.
_COUNT_CELL_RE = re.compile(r"(\d+)(?:/(\d+))?(?: \(([<>]?\d+(?:\.\d+)?)%\))?(?: (\d+))?")

#: Padding character: a non-breaking space, which HTML and Word keep.
_PAD = "\u00a0"


def count_cell_aligner(model: TableModel) -> Callable[[str, str], str]:
    """Return a function that pads the count cells of a column to one width.

    A renderer with a fixed-width font centres each cell.  When all the
    count cells of a column have the same width, the counts and the
    decimal points are in one vertical line, as a SAS fixed-width format
    (``put(n, 3.) || ' (' || put(pct, 5.1) || '%)'``).  The count, the
    denominator, the percentage and the event count are each padded on
    the left to the largest width in the column.  A cell that is not a
    count cell (a mean, a range, an empty cell) is not changed, and the
    model is not changed.

    Args:
        model: The full table model (all pages), so that each page has
            the same widths.

    Returns:
        Callable[[str, str], str]: ``pad(column_label, cell_text)``
            gives the padded text.

    Examples:
        ``pad = count_cell_aligner(model)`` then ``pad("A", "8 (6.7%)")``
        gives ``"  8 ( 6.7%)"`` when the column also holds
        ``"113 (94.2%)"`` (the padding is a non-breaking space).
    """
    widths: dict[str, list[int]] = {}
    for col in model.columns:
        col_widths = [0, 0, 0, 0]
        for row in model.rows:
            match = _COUNT_CELL_RE.fullmatch(row.cells.get(col.label, ""))
            if match:
                col_widths = [max(w, len(g or "")) for w, g in zip(col_widths, match.groups())]
        widths[col.label] = col_widths

    def pad(column_label: str, text: str) -> str:
        match = _COUNT_CELL_RE.fullmatch(text)
        if not match or column_label not in widths:
            return text
        n, den, pct, events = match.groups()
        wn, wd, wp, we = widths[column_label]
        out = n.rjust(wn, _PAD)
        if wd:
            out += f"/{den.rjust(wd, _PAD)}" if den else _PAD * (wd + 1)
        if wp:
            out += f" ({pct.rjust(wp, _PAD)}%)" if pct else _PAD * (wp + 4)
        if we:
            out += f" {events.rjust(we, _PAD)}" if events else _PAD * (we + 1)
        return out

    return pad
