"""The spec and the code give the same dataset, with ``fleet.compare`` as the judge (#138).

Two directions:

1. **Spec to code to run.** Each dataset of the CDISCPILOT01 ``define.yaml``
   files is rendered with ``program_from_spec()``, its loads are filled with
   the frames ``from_spec()`` reads, and the two results are compared.
2. **Code to spec to run.** Each namespace chain of each example program is
   converted with ``derivations_from_source()``, its ``ok`` blocks become a
   ``define.yaml``, and ``from_spec()`` must give the inline values of the
   converted variables.

A mismatch fails with the variable and the ``fleet.compare`` listing.
"""

from __future__ import annotations

import ast
import re
import runpy
import warnings
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import polars as pl
import pytest
import yaml

import fleet
from fleet.core.exceptions import SpecError
from fleet.core.spec_source import derivations_from_source, program_from_spec

REPO_ROOT = Path(__file__).resolve().parents[2]
EXAMPLES = REPO_ROOT / "examples"
PILOT = EXAMPLES / "cdiscpilot01"

pytestmark = pytest.mark.skipif(not EXAMPLES.exists(), reason="examples/ is not shipped here")

_STANDARD = {"sdtm": "SDTMIG", "adam": "ADAMIG"}


def _compare(base: pl.DataFrame, candidate: pl.DataFrame, **kwargs: Any) -> Any:
    """``fleet.compare`` by row position: both sides come from the same input rows."""
    return fleet.compare(
        base.with_row_index("_ROW"), candidate.with_row_index("_ROW"), keys="_ROW", **kwargs
    )


@pytest.fixture
def in_scratch(tmp_path, monkeypatch) -> Path:
    """A working directory that sees ``examples/`` and keeps the example outputs out of the repo."""
    (tmp_path / "examples").symlink_to(EXAMPLES, target_is_directory=True)
    monkeypatch.chdir(tmp_path)
    monkeypatch.syspath_prepend(str(REPO_ROOT))
    return tmp_path


# ── 1. spec → code → run ─────────────────────────────────────────────────────

#: The frames each pilot program loads, by its variable name in the program:
#: the raw CSV for SDTM, the frame the spec-driven example gives ``from_spec``
#: for ADaM.  The base of an ADaM dataset already carries its ADSL variables:
#: ``program_from_spec`` does not derive carry-through variables.
_PILOT_INPUTS = {
    "DM": {"dm_raw": "raw/dm_raw.csv"},
    "AE": {"ae_raw": "raw/ae_raw.csv"},
    "VS": {"vs_raw": "raw/vs_raw.csv"},
    "EX": {"ex_raw": "raw/ex_raw.csv"},
    "ADSL": {"dm": "dm", "ex": "ex"},
    "ADVS": {"vs": "vs_with_adsl", "adsl": "adsl"},
    "ADAE": {"ae": "ae_with_trt", "adsl": "adsl"},
    "ADEX": {"ex": "ex_with_adsl", "adsl": "adsl"},
}


def _pilot_spec(dataset: str) -> Path:
    return PILOT / ("adam" if dataset.startswith("AD") else "sdtm") / "define.yaml"


def test_every_pilot_dataset_is_covered():
    declared = {
        str(ds["name"])
        for standard in ("sdtm", "adam")
        for ds in yaml.safe_load((PILOT / standard / "define.yaml").read_text())["datasets"]
    }
    assert declared == set(_PILOT_INPUTS)


@pytest.mark.filterwarnings("ignore")
@pytest.mark.parametrize("dataset", list(_PILOT_INPUTS))
def test_a_program_from_the_spec_gives_the_from_spec_dataset(dataset, in_scratch):
    spec = _pilot_spec(dataset)
    standard = "adam" if dataset.startswith("AD") else "sdtm"
    built: dict[str, Any] = {}
    if standard == "adam":
        built = runpy.run_path(str(EXAMPLES / "cdiscpilot01_spec_driven.py"))
    frames = {
        name: pl.read_csv(PILOT / ref) if ref.endswith(".csv") else built[ref]
        for name, ref in _PILOT_INPUTS[dataset].items()
    }

    code = program_from_spec(spec, dataset)
    body = code[code.index(f"{dataset.lower()} = (") :]
    scope: dict[str, Any] = {"fleet": fleet, "pl": pl, **frames}
    exec(body, scope)  # noqa: S102 — the generated program, with frames in place of the loads

    base, *pins = frames
    ns = getattr(fleet.frame(frames[base]), standard)
    for pin in pins:
        ns = ns.pin(pin.upper(), frames[pin])
    expected = ns.from_spec(spec, dataset=dataset, overwrite=True).to_frame()

    report = _compare(
        expected, scope[dataset.lower()], base_name="from_spec", candidate_name="program"
    )
    assert report.is_equal, report.to_text()


# ── 2. code → spec → run ─────────────────────────────────────────────────────

_VARIABLE = re.compile(r"variable (\w+): ")

#: Converted variables that cannot run from the converted spec, by example.
#: Each reads a column that a step with no spec form made: the conversion
#: reports that step as a stub to write by hand (for example a ``merge``).
_HAND_WRITTEN: dict[str, set[str]] = {
    # The chain joins DS for DSDECOD/DSTERM, derives from them, then drops them.
    "cdiscpilot01_inline.py": {"EOSSTT", "DCSREAS", "DCSREASP"},
}


def _statements(tree: ast.Module) -> Iterator[ast.stmt]:
    """The program's statements, with the body of ``main()`` in place of its call."""
    for stmt in tree.body:
        if isinstance(stmt, ast.FunctionDef) and stmt.name == "main":
            yield from stmt.body
        elif not (isinstance(stmt, ast.If) and "__main__" in ast.unparse(stmt.test)):
            yield stmt


def _chain_input(node: ast.expr) -> tuple[str, str, list[tuple[str, str]]] | None:
    """The innermost receiver of a namespace chain, its standard and its ``.pin()`` calls."""
    found = None
    pins: list[tuple[str, str]] = []
    while isinstance(node, ast.Call | ast.Attribute):
        if isinstance(node, ast.Call):
            func = node.func
            if isinstance(func, ast.Attribute) and func.attr == "pin" and len(node.args) == 2:
                pins.append((ast.literal_eval(node.args[0]), ast.unparse(node.args[1])))
            node = func
            continue
        if node.attr in _STANDARD:
            found = (ast.unparse(node.value), node.attr)
        node = node.value
    return (*found, pins) if found else None


def _as_frame(value: Any) -> pl.DataFrame:
    if isinstance(value, pl.LazyFrame):
        return value.collect()
    return value if isinstance(value, pl.DataFrame) else value.to_frame()


def _converted_chains(path: Path) -> Iterator[dict[str, Any]]:
    """Run *path* one statement at a time and yield each converted chain with its frames.

    Stops after the last chain, so output and validation steps do not run.
    """
    source = path.read_text(encoding="utf-8")
    statements = list(_statements(ast.parse(source)))
    chains = [
        i
        for i, stmt in enumerate(statements)
        if isinstance(stmt, ast.Assign) and _chain_input(stmt.value)
    ]
    scope: dict[str, Any] = {"__name__": "__round_trip__", "__file__": str(path)}
    for i, stmt in enumerate(statements[: chains[-1] + 1] if chains else []):
        chain = None
        if i in chains and isinstance(stmt.targets[0], ast.Name):  # type: ignore[attr-defined]
            rows = derivations_from_source(ast.get_source_segment(source, stmt) or "")
            last = {row["name"]: row for row in rows if row["name"]}
            converted = {name: row for name, row in last.items() if row["status"] == "ok"}
            if converted:
                root, standard, pins = _chain_input(stmt.value)  # type: ignore[attr-defined, misc]
                chain = {
                    "where": f"{path.name}:{stmt.lineno} {stmt.targets[0].id}",  # type: ignore[attr-defined]
                    "target": stmt.targets[0].id,  # type: ignore[attr-defined]
                    "standard": standard,
                    "converted": converted,
                    "input": _as_frame(eval(root, scope)),  # noqa: S307 — the example's own expression
                    "pins": [(name, eval(expr, scope)) for name, expr in pins],  # noqa: S307
                }
        exec(compile(ast.Module([stmt], []), str(path), "exec"), scope)  # noqa: S102
        if chain:
            chain["inline"] = _as_frame(scope[chain["target"]])
            yield chain


def _from_spec(chain: dict[str, Any], spec: Path, base: pl.DataFrame, blocks: dict) -> pl.DataFrame:
    spec.write_text(
        yaml.safe_dump(
            {
                "study": {"standard": _STANDARD[chain["standard"]]},
                "datasets": [
                    {
                        "name": "RT",
                        "variables": [
                            {"name": name, **chain["converted"][name]["meta"], "derivation": block}
                            for name, block in blocks.items()
                        ],
                    }
                ],
            },
            sort_keys=False,
        ),
        encoding="utf-8",
    )
    ns = getattr(fleet.frame(base), chain["standard"])
    for name, frame in chain["pins"]:
        ns = ns.pin(name, frame)
    return ns.from_spec(spec, dataset="RT", overwrite=True).to_frame()


def _attach(
    base: pl.DataFrame, inline: pl.DataFrame, made: list[str], *, exclude: set[str]
) -> pl.DataFrame:
    """Add the *made* columns of *inline* to *base*, on the row they belong to.

    ``seq(order_by=...)`` sorts the frame, so the rows of *inline* can be in
    another order than *base*.  The columns that both hold name the row.
    """
    keys = [c for c in base.columns if c in inline.columns and c not in exclude]
    if not made or not keys or inline.select(keys).is_duplicated().any():
        return base.with_columns(inline.select(made))
    return base.join(
        inline.select(keys + made), on=keys, how="left", nulls_equal=True, maintain_order="left"
    )


def _round_trip(path: Path, scratch: Path) -> tuple[int, list[str], set[str]]:
    """Compare ``from_spec`` on the converted blocks with the inline run, chain by chain.

    Returns:
        The number of variables compared, the mismatches (each with its
        ``fleet.compare`` listing) and the converted variables that could not run.
    """
    mismatches: list[str] = []
    hand_written: set[str] = set()
    compared = 0
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        for chain in _converted_chains(path):
            inline, base = chain["inline"], chain["input"]
            blocks = {name: row["block"] for name, row in chain["converted"].items()}
            if inline.height != base.height:
                mismatches.append(f"{chain['where']}: rows {base.height} → {inline.height}")
                continue
            # The columns the program made by other steps (stubs, joins) are inputs here:
            # only the converted variables are derived from the spec.
            made = [c for c in inline.columns if c not in base.columns and c not in blocks]
            base = _attach(base, inline, made, exclude=set(blocks))
            while True:
                try:
                    result = _from_spec(chain, scratch / "define.yaml", base, blocks)
                    break
                except SpecError as err:
                    name = _VARIABLE.search(str(err))
                    if name is None or "not found in the frame" not in str(err):
                        raise
                    hand_written.add(name.group(1))
                    del blocks[name.group(1)]
            variables = [v for v in blocks if v in inline.columns]
            if not variables:
                continue
            compared += len(variables)
            report = _compare(
                inline, result, variables=variables, base_name="inline", candidate_name="from_spec"
            )
            if not report.is_equal:
                mismatches.append(f"{chain['where']}\n{report.to_text()}")
    return compared, mismatches, hand_written


@pytest.mark.parametrize(
    "example",
    [
        "full_pipeline_example.py",
        "cdiscpilot01_inline.py",
        "cdiscpilot01_spec_driven.py",
        "adnca_example.py",
        "tdd_example.py",
        "r2r_ae_example.py",
    ],
)
def test_a_spec_from_the_program_gives_the_inline_values(example, in_scratch):
    compared, mismatches, hand_written = _round_trip(EXAMPLES / example, in_scratch)
    assert compared, f"{example}: no converted variable was compared"
    assert not mismatches, "\n\n".join(mismatches)
    assert hand_written == _HAND_WRITTEN.get(example, set())


def test_a_value_changed_after_the_chain_is_a_mismatch_with_its_listing(tmp_path, monkeypatch):
    program = tmp_path / "program.py"
    program.write_text(
        "import polars as pl\n"
        "import fleet\n"
        "raw = fleet.frame(pl.DataFrame({'patient_number': ['01-701-1015']}))\n"
        "dm = raw.sdtm.assign('USUBJID', source='patient_number').to_frame().with_columns(\n"
        "    pl.lit('01-701-1023').alias('USUBJID')\n"
        ")\n",
        encoding="utf-8",
    )
    monkeypatch.chdir(tmp_path)
    compared, mismatches, _ = _round_trip(program, tmp_path)
    assert compared == 1
    assert len(mismatches) == 1
    assert "program.py:4 dm" in mismatches[0]
    assert "USUBJID" in mismatches[0] and "01-701-1023" in mismatches[0]
