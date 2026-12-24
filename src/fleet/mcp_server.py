"""Fleet MCP server — expose existing Fleet public APIs as MCP tools.

Launched with ``fleet mcp --stdio`` (requires the ``mcp`` extra).  Every
tool is a thin, JSON-friendly wrapper over an API that already exists in
Fleet — nothing is duplicated here.  The tool functions are plain module
functions so they can be called (and tested) without a running server;
:func:`create_server` registers them on a ``FastMCP`` instance whose tool
descriptions come straight from the docstrings below.

Examples:
    Serve Fleet to any MCP-capable assistant::

        uv run fleet mcp --stdio

    Call a tool function directly (no server needed)::

        from fleet.mcp_server import fleet_execution_order

        order = fleet_execution_order(
            ["examples/cdiscpilot01/sdtm/define.yaml"]
        )
"""

from __future__ import annotations

import functools
import inspect
import json
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

try:  # mcp >= 2 renamed FastMCP; the three calls made here are unchanged.
    from mcp.server.mcpserver import MCPServer as FastMCP
    from mcp.server.mcpserver.exceptions import ToolError
except ImportError:  # mcp 1.x
    from mcp.server.fastmcp import FastMCP
    from mcp.server.fastmcp.exceptions import ToolError

if TYPE_CHECKING:
    import polars as pl

#: Set by ``fleet mcp --trust-study-engine``: ``fleet_validate`` may start the
#: engine that a study config names.
_TRUST_STUDY_ENGINE = False


def _load_frame(path: str) -> pl.DataFrame:
    """Load a dataset file (CSV / Parquet / XPT / SAS) as a DataFrame."""
    from fleet.io import load_raw_data

    p = Path(path)
    if not p.is_file():
        raise FileNotFoundError(f"dataset file not found: {p}")
    return load_raw_data(p).collect()


def fleet_execution_order(spec_paths: list[str]) -> list[str]:
    """Return the safe topological execution order for a study pipeline.

    Builds the dataset dependency DAG from one or more ``define.yaml``
    spec files (SDTM, ADaM, or a mix) and returns every node — raw
    sources and derived datasets — in an order that respects ``inputs:``
    dependencies.

    Args:
        spec_paths: Paths to ``define.yaml`` files spanning the pipeline.

    Returns:
        list[str]: Node names in safe execution order
            (e.g. ``["dm_raw", "DM", "ADSL", ...]``).
    """
    from fleet.core.dag import build_dag

    return build_dag(*spec_paths).execution_order()


def fleet_impacted_by(spec_paths: list[str], node: str) -> list[str]:
    """Return every pipeline node that must re-run when *node* changes.

    Args:
        spec_paths: Paths to ``define.yaml`` files spanning the pipeline.
        node: Name of the changed node (raw source like ``dm_raw`` or
            dataset like ``DM``).

    Returns:
        list[str]: The impacted nodes (including *node* itself) in safe
            re-run order.
    """
    from fleet.core.dag import build_dag

    return build_dag(*spec_paths).impacted_by(node)


def fleet_lineage(dag_json_path: str, dataset: str) -> dict[str, Any]:
    """Return one dataset's node record from a ``pipeline_dag.json`` file.

    The file is written by ``build_dag(...).generate(path)``; dataset
    records carry ``inputs`` and ``path``.  A record carries per-variable
    lineage (producing verb, source columns, dotted method path) only when
    ``dag.inject_lineage(namespace, dataset)`` ran before ``generate``.

    Args:
        dag_json_path: Path to a generated ``pipeline_dag.json``.
        dataset: Node name to look up (e.g. ``"ADSL"``).

    Returns:
        dict: The node record (``node_type``, ``path``, ``inputs``, and
            ``variables`` when runtime lineage was captured).

    Raises:
        ValueError: The file has no ``nodes`` mapping, so it is not a
            ``pipeline_dag.json``, or *dataset* is not one of its nodes.
    """
    payload = json.loads(Path(dag_json_path).read_text(encoding="utf-8"))
    nodes = payload.get("nodes") if isinstance(payload, dict) else None
    if not isinstance(nodes, dict):
        raise ValueError(f"{dag_json_path} is not a pipeline_dag.json (no 'nodes' key)")
    node = nodes.get(dataset)
    if node is None:
        raise ValueError(f"dataset {dataset!r} not in {dag_json_path}. Known: {sorted(nodes)}")
    return node


def fleet_validate(
    dataset_path: str,
    standard: Literal["sdtm", "adam"] | None = None,
    version: str | None = None,
    custom_rules: str | None = None,
    authority: Literal["pmda", "fda"] | None = None,
) -> dict[str, Any]:
    """Validate a dataset file with the CDISC Rules Engine.

    The inputs come from the run setup, the same as ``fleet validate``.
    The study config is looked for from the dataset's directory, so a
    dataset inside a study uses its IG version and custom rules.  An
    engine that the study config names (``validation.engine_path``) runs
    only when the server was started with ``fleet mcp
    --trust-study-engine``; otherwise the result is "could not run".
    An explicit argument overrides the study config.

    Args:
        dataset_path: Dataset file (parquet / csv / xpt / sas7bdat); the
            file stem is the dataset name.
        standard: ``"sdtm"`` or ``"adam"``.  Default: the configured data
            directory that holds the file, else the file stem (``AD*`` is
            ADaM).
        version: IG version, ``"3-4"`` or ``"3.4"``.  Default: the study
            config, else 3.4 for SDTM and 1.3 for ADaM.
        custom_rules: Directory of custom CORE rules.  Default:
            ``validation.custom_rules`` in the study config.
        authority: Agency whose rules run with the CDISC rules.  Default:
            ``validation.authority`` in the study config, else none.

    Returns:
        dict: ``{"outcome": "pass" | "fail", "status", "dataset", "standard",
            "is_valid", "setup": {input: {value, source}, ...},
            "issues": [{severity, rule_id, message, variable, source, accepted,
            row, usubjid, seq, values, dataset}, ...]}``, or ``{"outcome":
            "could not run", "reason"}`` when the run setup is refused, no
            engine is found, or the engine crashed or timed out.  ``status`` is ``PASS``, ``FINDINGS (n)``,
            ``NOT ASSESSED`` or ``FAIL``; only ``FAIL`` gives ``"fail"``.
            A study-level finding (``dataset`` ``"STUDY"``, such as a domain
            the study lacks) is listed as information, as in ``fleet
            validate``, and does not change ``is_valid``.

    Examples:
        Validate an ADaM dataset of a study from any working directory::

            result = fleet_validate("/study/data/adam/adsl.parquet")
            result["setup"]["ig_version"]  # {"value": "1.3", "source": "study config"}
    """
    from fleet.validation import (
        Severity,
        ValidationService,
        ValidationSetupError,
        build_run_setup,
    )

    path = Path(dataset_path)
    if not path.is_file():
        return _could_not_run(f"dataset file not found: {path}")
    try:
        setup = build_run_setup(
            path=path,
            standard=standard,
            version=version,
            custom_rules=custom_rules,
            authority=authority,
            start=path.resolve().parent,
        )
    except ValidationSetupError as exc:
        return _could_not_run(str(exc))
    if setup.engine.value is None:
        from fleet.validation import missing_engine_reason

        return _could_not_run(missing_engine_reason(setup).removeprefix("Could not run: "))
    if setup.engine.source == "study config" and not _TRUST_STUDY_ENGINE:
        return _could_not_run(
            f"{setup.study_config} names the engine {setup.engine.value}. The MCP server "
            "does not start a program that a study file names, because an assistant "
            "can pass any dataset path. Restart the server with "
            "`fleet mcp --trust-study-engine` for a study you trust."
        )

    name = path.stem.upper()
    try:
        frame = _load_frame(dataset_path)
    except Exception as exc:  # a reader error of any kind: the file cannot be read
        return _could_not_run(f"cannot read the file {path}: {' '.join(str(exc).split())}")
    results = ValidationService(rules_engine_path=setup.engine.value).validate_datasets(
        {name: frame},
        standard=setup.standard.value,
        version=setup.ig_version.value,
        custom_rules=setup.custom_rules.value,
        timeout=setup.timeout.value,
        authority=setup.authority.value,
    )
    result = results[name]
    result.apply_setup(setup)
    if result.could_not_run is not None:
        return _could_not_run(result.could_not_run)
    other_issues = []
    for other, found in results.items():
        if other == name:
            continue
        for issue in (*found.errors, *found.warnings, *found.infos):
            if other.upper() == "STUDY":
                issue.severity = Severity.INFO
                issue.message += " (study-level rule: not assessable in a single-dataset run)"
            other_issues.append(("STUDY" if other.upper() == "STUDY" else other, issue))
    inputs = {
        "standard": setup.standard,
        "ig_version": setup.ig_version,
        "custom_rules": setup.custom_rules,
        "authority": setup.authority,
        "engine": setup.engine,
        "timeout": setup.timeout,
    }
    return {
        "outcome": "pass" if result.is_valid else "fail",
        "status": result.status,
        "dataset": result.dataset_name,
        "standard": setup.standard.value,
        "is_valid": result.is_valid,
        "setup": {
            **{
                key: {"value": None if r.value is None else str(r.value), "source": r.source}
                for key, r in inputs.items()
            },
            "engine_version": setup.engine_version,
            "study_config": None if setup.study_config is None else str(setup.study_config),
        },
        "issues": [
            {**_issue_dict(issue), "dataset": dataset}
            for dataset, issue in (
                *((name, i) for i in (*result.errors, *result.warnings, *result.infos)),
                *other_issues,
            )
        ],
    }


def _issue_dict(issue: Any) -> dict[str, Any]:
    """One finding as the MCP tool returns it, with the record the engine names."""
    return {
        "severity": issue.severity.value,
        "rule_id": issue.rule_id,
        "message": issue.message,
        "variable": issue.variable,
        "source": issue.source,
        "accepted": issue.accepted,
        "row": issue.row,
        "usubjid": issue.usubjid,
        "seq": issue.seq,
        "values": issue.values,
    }


def _could_not_run(reason: str) -> dict[str, Any]:
    return {"outcome": "could not run", "reason": reason}


def fleet_ct_terms(codelist: str, ct_path: str | None = None) -> list[str]:
    """Return the valid submission values of a controlled-terminology codelist.

    Asks the process-wide ``CTValidator`` cache first, then the
    ``codelists.py`` classes of the study found from the working
    directory (``fleet init ct``).  Pass *ct_path* to load a CT file
    (YAML/CSV) into the cache first.  *ct_path* must be a local file:
    a URL is refused.

    Args:
        codelist: NCI concept ID (e.g. ``C66731``), or the key the CT file
            uses for the codelist.
        ct_path: Optional CT file to load before the lookup.

    Returns:
        list[str]: Sorted valid coded values.

    Raises:
        ValueError: *ct_path* is not a file, or the codelist is not loaded.
    """
    from fleet.ct.terms import study_codelist_classes, terms_for
    from fleet.ct.validator import get_validator

    validator = get_validator()
    if ct_path:
        if not Path(ct_path).is_file():
            raise ValueError(f"ct_path must be a file: {ct_path}")
        validator.load_ct_file(ct_path)
    terms = terms_for(codelist, validator=validator, study_classes=study_codelist_classes())
    if terms is None:
        if ct_path:
            held = sorted(validator.get_cache_info()["codelists_loaded"])  # type: ignore[arg-type]
            raise ValueError(
                f"codelist {codelist!r} is not in {Path(ct_path).name}. "
                f"It holds {len(held)} codelists: {', '.join(held)}"
            )
        raise ValueError(
            f"codelist {codelist!r} is not loaded. Pass ct_path=<CT yaml/csv> to load it, "
            "or run `fleet init ct` in the study."
        )
    return sorted(terms)


def fleet_tlg_catalog() -> list[dict[str, Any]]:
    """List every registered TLG template (id, type, status, domains, title).

    Returns:
        list[dict]: One row per template from ``fleet.tlg.catalog()``.
    """
    from fleet.tlg import catalog

    return catalog().to_dicts()


def fleet_tlg_run(
    spec_path: str,
    data_path: str,
    adsl_path: str | None = None,
    groupby: str | None = None,
    adsl_groupby: str | None = None,
) -> str:
    """Execute a YAML TLG spec against a dataset and return rendered HTML.

    Args:
        spec_path: Path to a ``template:``-carrying TLG spec YAML file.
        data_path: Primary analysis dataset file (e.g. ADAE for ``aet01``).
        adsl_path: ADSL dataset file for population denominators.  A table
            that uses ADSL is refused without it, as ``fleet tlg run``
            refuses it; an ADSL template uses *data_path*.
        groupby: Treatment-arm column (default: the spec's ``columns:``
            field when it declares one, else auto-detect
            TRTA → TRT01A → TRT01P).
        adsl_groupby: ADSL arm column for the big N when ADSL lacks the
            analysis arm (e.g. ``TRT01A`` for an ADAE grouped by ``TRTA``).

    Returns:
        str: The rendered HTML table or listing.

    Raises:
        SchemaError: The table needs ADSL and *adsl_path* is not given.
    """
    from fleet.tlg import (
        GROUPBY_CANDIDATES,
        TEMPLATES,
        OutputType,
        RenderMetadata,
        ard_to_table_model,
        listing_to_model,
        load_spec,
        render_html,
        render_listing_html,
        resolve_groupby,
        resolve_population,
        run_spec,
    )

    spec = load_spec(spec_path)
    meta = TEMPLATES[spec.template]
    is_listing = meta.output_type is OutputType.LISTING
    if adsl_groupby and not is_listing:
        spec = spec.model_copy(update={"adsl_group_col": adsl_groupby})
    df = _load_frame(data_path)
    given = _load_frame(adsl_path) if adsl_path else None
    try:
        adsl = resolve_population(meta, df, given)
    except Exception as exc:  # SchemaError: the table needs ADSL
        raise type(exc)(f"{exc} Pass adsl_path=<ADSL file>.") from None
    if not is_listing:
        groupby, source = resolve_groupby(spec, df.columns, groupby)
        if source == "none":
            raise ValueError(
                "could not auto-detect a treatment-arm column "
                f"(tried {', '.join(GROUPBY_CANDIDATES)}). Pass groupby=<column>."
            )
    result = run_spec(spec, df, adsl=adsl, groupby=None if is_listing else groupby)
    rmeta = RenderMetadata(title=meta.title)
    if is_listing:
        return render_listing_html(listing_to_model(result, rmeta))
    return render_html(ard_to_table_model(result, rmeta))


def fleet_dataset_check(data_path: str, define_yaml: str, dataset: str) -> dict[str, Any]:
    """Check a dataset file against its ``define.yaml`` declaration.

    Runs Fleet's ``DatasetChecker`` (column completeness, dtype
    compatibility, inline-codelist CT values).

    Args:
        data_path: Dataset file (parquet / csv / xpt / sas7bdat).
        define_yaml: Path to the ``define.yaml`` declaring *dataset*.
        dataset: Dataset name in the define (e.g. ``"DM"``).

    Returns:
        dict: ``{"dataset", "is_valid", "missing_columns",
            "extra_columns", "type_mismatches", "errors", "warnings",
            "info"}``.
    """
    from fleet.define_xml import DatasetChecker

    df = _load_frame(data_path)
    result = DatasetChecker(define_yaml).check(df, dataset)
    return {
        "dataset": result.dataset,
        "is_valid": result.is_valid,
        "missing_columns": result.missing_columns,
        "extra_columns": result.extra_columns,
        "type_mismatches": [
            {"variable": m.variable, "define_type": m.define_type, "actual_dtype": m.actual_dtype}
            for m in result.type_mismatches
        ],
        "errors": result.errors,
        "warnings": result.warnings,
        "info": result.info,
    }


def fleet_code_to_spec(source: str) -> list[dict[str, Any]]:
    """Reverse-map the Fleet verb calls in a Python program to define.yaml derivation blocks.

    Static: the program is parsed, never run. Every namespace verb call
    with a CDISC-named target becomes one row, in call order, carrying
    the registry's ``derivation:`` block when the call is spec-expressible.

    Args:
        source: Python source of a program (a whole file or a selection).

    Returns:
        list[dict]: ``{"name", "verb", "standard", "line", "status",
            "block", "reason", "meta"}`` per call. *status* is ``"ok"``
            (``block`` usable), ``"stub"`` (non-literal or unmatched
            arguments), ``"unsupported"`` (the verb has no spec form) or
            ``"unknown"`` (not a registered verb).
    """
    from fleet.core.spec_source import derivations_from_source

    return derivations_from_source(source)


def fleet_spec_to_code(define_yaml: str, dataset: str) -> str:
    """Render one dataset's define.yaml derivations as an inline Fleet program skeleton.

    One chained call per variable with a ``derivation:`` block, in spec
    order, plus placeholder loads for declared inputs and ``.pin()`` calls
    for datasets the derivations look up.

    Args:
        define_yaml: Path to the ``define.yaml``.
        dataset: Dataset name declared in it (e.g. ``"ADSL"``).

    Returns:
        str: A Python program to review before running.
    """
    from fleet.core.spec_source import program_from_spec

    return program_from_spec(define_yaml, dataset)


#: Every function exposed as an MCP tool (docstring = tool description).
TOOLS = (
    fleet_execution_order,
    fleet_impacted_by,
    fleet_lineage,
    fleet_validate,
    fleet_ct_terms,
    fleet_tlg_catalog,
    fleet_tlg_run,
    fleet_dataset_check,
    fleet_code_to_spec,
    fleet_spec_to_code,
)


def _as_tool_error(fn: Callable[..., Any]) -> Callable[..., Any]:
    """*fn*, with any exception raised as a ``ToolError`` that keeps its text.

    mcp 2.x reports a plain exception as "Error executing tool <name>" and
    drops the reason; a ``ToolError`` reaches the assistant as it is.
    """

    @functools.wraps(fn)
    def tool(*args: Any, **kwargs: Any) -> Any:
        try:
            return fn(*args, **kwargs)
        except ToolError:
            raise
        except Exception as exc:
            raise ToolError(str(exc)) from exc

    return tool


def create_server() -> FastMCP:
    """Build the Fleet ``FastMCP`` server with every tool registered.

    The handshake's ``serverInfo.version`` is Fleet's version, and a tool
    error reaches the assistant with its reason.

    Returns:
        FastMCP: Server ready for ``.run(transport="stdio")``.
    """
    import fleet

    options: dict[str, Any] = {
        "instructions": (
            "Fleet CDISC toolkit: pipeline DAG queries, dataset validation, "
            "controlled-terminology lookups, TLG spec execution, and static "
            "conversion between inline programs and define.yaml derivations."
        )
    }
    if "version" in inspect.signature(FastMCP.__init__).parameters:
        options["version"] = fleet.__version__
    server = FastMCP("fleet", **options)
    low_level = getattr(server, "_mcp_server", None)
    if "version" not in options and hasattr(low_level, "version"):
        low_level.version = fleet.__version__  # mcp 1.x: no constructor argument
    for fn in TOOLS:
        server.tool()(_as_tool_error(fn))
    return server


def main(*, trust_study_engine: bool = False) -> None:
    """Run the Fleet MCP server over stdio (entry point for ``fleet mcp``).

    Args:
        trust_study_engine: Let ``fleet_validate`` start the engine that
            ``validation.engine_path`` of a study config names.
    """
    global _TRUST_STUDY_ENGINE
    _TRUST_STUDY_ENGINE = trust_study_engine
    create_server().run(transport="stdio")


if __name__ == "__main__":
    main()
