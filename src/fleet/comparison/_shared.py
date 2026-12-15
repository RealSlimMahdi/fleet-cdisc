"""What the comparison model, the engine and the three renderers share.

Labels of the summary statistics, the print limits and how a value, a key
or a count is spelt in a report.  This module imports nothing else from
:mod:`fleet.comparison`, so the report can import the renderers at the top
level and no import cycle forms.  The names are public within the package;
the package itself does not re-export them, except
:data:`DEFAULT_MAX_PRINT` and :data:`DEFAULT_MAX_PRINT_TOTAL`.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Mapping
from typing import Any, NamedTuple

import polars as pl

from fleet.core.exceptions import ComparisonError, VerbUsageError

#: What the summary statistics describe, and how the renderers label it: each
#: side, then the candidate minus the base and that difference as a percentage
#: of the base.
SIDE_LABELS: dict[str, str] = {
    "base": "Base",
    "candidate": "Candidate",
    "difference": "Difference",
    "percent_difference": "% difference",
}

#: What is measured of each of them, and how the renderers label it.
MEASURE_LABELS: dict[str, str] = {
    "n": "N",
    "mean": "Mean",
    "std": "Std",
    "min": "Min",
    "max": "Max",
}

#: Default print limits of the renderers: differences per variable, and overall.
DEFAULT_MAX_PRINT = 50
DEFAULT_MAX_PRINT_TOTAL = 500

#: What ``max_print`` accepts: a per-variable limit, a ``(per_variable, total)``
#: pair, or ``None`` to print everything.
MaxPrint = int | tuple[int, int] | None


class PrintLimits(NamedTuple):
    """Resolved print limits; ``None`` means no limit."""

    per_variable: int | None
    total: int | None


def normalise_max_print(max_print: MaxPrint) -> PrintLimits:
    """Resolve a ``max_print`` argument into explicit limits, validating its shape.

    ``None`` lifts both limits.  An integer sets the per-variable limit; the
    overall limit is then :data:`DEFAULT_MAX_PRINT_TOTAL` or the per-variable
    limit, whichever is larger.  A pair sets both explicitly.
    """
    if max_print is None:
        return PrintLimits(None, None)
    if isinstance(max_print, bool):
        raise VerbUsageError("max_print must be an int, a (per_variable, total) pair or None")
    if isinstance(max_print, int):
        if max_print < 0:
            raise ComparisonError("max_print must not be negative")
        return PrintLimits(max_print, max(max_print, DEFAULT_MAX_PRINT_TOTAL))
    if (
        isinstance(max_print, tuple)
        and len(max_print) == 2
        and all(isinstance(n, int) and not isinstance(n, bool) for n in max_print)
    ):
        per_variable, total = max_print
        if per_variable < 0 or total < 0:
            raise ComparisonError("max_print limits must not be negative")
        return PrintLimits(per_variable, total)
    raise VerbUsageError("max_print must be an int, a (per_variable, total) pair or None")


def has_measures(row: Mapping[str, Any]) -> bool:
    """True when a statistics row carries the measures, which only a numeric variable does."""
    return row["base_n"] is not None


def empty(schema: dict[str, pl.DataType]) -> pl.DataFrame:
    """A frame with no rows and the given columns, so renderers never branch on ``None``."""
    return pl.DataFrame(schema=schema)


def cap(frame: pl.DataFrame, limit: int | None) -> pl.DataFrame:
    """The first *limit* rows of *frame*; all of them when *limit* is ``None``."""
    return frame if limit is None else frame.head(limit)


def truncate_listing(listing: pl.DataFrame, limits: PrintLimits) -> pl.DataFrame:
    """Keep the first ``per_variable`` differences of each variable within its group, then the first ``total``."""
    shown = listing
    if limits.per_variable is not None:
        rank = pl.int_range(pl.len()).over("group", "variable")
        shown = shown.filter(rank < limits.per_variable)
    if limits.total is not None:
        shown = shown.head(limits.total)
    return shown


def key_label(keys: Iterable[str], values: Iterable[Any]) -> str:
    """Render one observation's key values as ``K1=v1, K2=v2``."""
    return ", ".join(f"{k}={'null' if v is None else v}" for k, v in zip(keys, values))


def plural(count: int, noun: str) -> str:
    """``1 observation`` / ``2 observations``."""
    return f"{count} {noun}" + ("" if count == 1 else "s")


def figure(value: float) -> str:
    """A statistic or a difference with 12 significant digits, as a SAS BEST format prints it."""
    return f"{value:.12g}"


def shown_value(value: str | None) -> str:
    """A listed base or candidate value as the reader must see it.

    A value that would read the same as another one is quoted: an empty
    string, the text ``null``, leading or trailing whitespace, a control
    character, or a leading double quote.  So ``"M "`` against ``M`` shows
    the cause of the difference.  A missing value prints ``null``.
    """
    if value is None:
        return "null"
    if (
        value in ("", "null")
        or value != value.strip()
        or value.startswith('"')
        or any(ord(ch) < 32 or ord(ch) == 127 for ch in value)
    ):
        return json.dumps(value, ensure_ascii=False)
    return value
