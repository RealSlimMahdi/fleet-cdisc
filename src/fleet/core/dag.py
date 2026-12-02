"""Pipeline DAG — build and query dataset dependency graphs from define.yaml specs.

Usage
-----
    from fleet.core import build_dag

    dag = build_dag(
        "examples/cdiscpilot01/sdtm/define.yaml",
        "examples/cdiscpilot01/adam/define.yaml",
        output_dir="outputs/cdiscpilot01",
    )

    # What needs to run if AE changes?
    dag.impacted_by("ae_raw")        # → ["ae_raw", "AE", "ADAE"]

    # Safe execution order for the whole pipeline
    dag.execution_order()            # → ["dm_raw", "ae_raw", "vs_raw", "ex_raw", "DM", ...]

    # Export the graph for an orchestrator to read
    dag.to_snakemake()               # → {name: {"input": [...], "output": path}}
    dag.to_airflow()                 # → {task_id: [upstream_task_ids]}
    dag.to_dict()                    # → JSON-serializable adjacency dict
"""

from __future__ import annotations

import dataclasses
import warnings
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from fleet.core.define_spec import load_define_spec

#: File extension per supported export format (spec key ``output_format``).
_OUTPUT_FORMAT_EXT: dict[str, str] = {
    "parquet": ".parquet",
    "xpt": ".xpt",
    "dataset-json": ".json",
}

# ─────────────────────────────────────────────────────────── data model ── #


@dataclass(frozen=True)
class PinDependency:
    """A cross-domain dependency recorded when a verb consumes a pinned domain.

    A record does not change: to add to it, make a copy with
    ``dataclasses.replace`` (ADR-0079).

    Attributes:
        target_col: Output column produced by the verb (e.g. ``"AESTDY"``).
        target_domain: Domain of the pipeline that consumed the pin
            (e.g. ``"AE"``).
        verb: Fleet verb that triggered the pin access
            (e.g. ``"study_day"``).
        source_domain: Pinned domain that was consulted (e.g. ``"DM"``).
        source_cols: Columns read from the pinned frame
            (e.g. ``["RFSTDTC"]``).
        join_key: Join key(s) used to align frames
            (e.g. ``["USUBJID"]``).
        relationship: Semantic tag — ``"derivation"``, ``"fk_check"``,
            or ``"carry_forward"``.
    """

    target_col: str
    target_domain: str | None
    verb: str
    source_domain: str
    source_cols: list[str]
    join_key: list[str]
    relationship: str = "derivation"


@dataclass(frozen=True)
class VariableNode:
    """A single derived variable inside a dataset node.

    A record does not change: a later verb adds a new record, or puts a
    copy made with ``dataclasses.replace`` in its own lineage (ADR-0079).

    Captures variable-level lineage so the DAG is navigable down to the
    individual column: each entry records the verb that produced the
    column, the source columns it consumed, and a dotted Python path to
    the verb method (suitable for IDE / MkDocs cross-linking).

    Attributes:
        name: Output column name (e.g. ``"TRTSDT"``).
        verb: Fleet verb that produced the column (e.g. ``"first_date"``).
        sources: Upstream column names consumed by the verb.
        method: Fully-qualified Python path to the verb method
            (e.g. ``"fleet.adam.adsl_namespace.ADSLNamespace.first_date"``).
        domain: Optional CDISC domain code (e.g. ``"DM"``, ``"ADAE"``).
            Set automatically when the producing namespace has domain
            context; ``None`` otherwise.
        pin_sources: Cross-domain dependencies recorded by pin-consuming
            verbs.  Empty for purely intra-frame derivations.
        params: Verb keyword arguments captured at call time (only
            YAML-serialisable, non-default values).  ``None`` when the
            producing verb did not expose its parameters.  Consumed by
            ``to_spec_yaml()`` to reconstruct ``derivation:`` blocks.
        spec: Ready-made define.yaml ``derivation:`` block when the
            variable was produced by ``from_spec()`` (the validated spec
            fields round-trip verbatim).  Takes precedence over *params*.
        sources_declared: ``False`` when the sources are unknown: a frame
            ``@derivation`` with no ``sources=``.  ``trail()`` then shows
            ``(not declared)``, not ``(literal)``.
    """

    name: str
    verb: str
    sources: list[str]
    method: str
    domain: str | None = None
    pin_sources: list[PinDependency] = field(default_factory=list)
    params: dict[str, Any] | None = None
    spec: dict[str, Any] | None = None
    sources_declared: bool = True

    @property
    def cdisc_ref(self) -> str:
        """Full-derivation CDISC notation for this variable.

        Format: ``[DOMAIN].VAR ← verb(src1, src2)`` when *domain* is set,
        or ``VAR ← verb(src1, src2)`` otherwise.
        """
        prefix = f"[{self.domain}].{self.name}" if self.domain else self.name
        args = ", ".join(self.sources) if self.sources else ""
        return f"{prefix} ← {self.verb}({args})"


@dataclass
class PipelineNode:
    """A single node in the pipeline DAG.

    Attributes
    ----------
    name:
        Logical node name — dataset name (e.g. ``"DM"``, ``"ADSL"``) or
        raw source identifier (e.g. ``"dm_raw"``).
    node_type:
        One of ``"raw"``, ``"sdtm"``, ``"adam"``, ``"send"``, ``"unknown"``.
    path:
        For **raw** nodes: the source file path (csv, xpt, sas7bdat, parquet…).
        For **dataset** nodes: the derived output path (resolved from *output_dir*).
        ``None`` if neither the spec nor a convention can determine it.
    inputs:
        Ordered list of upstream node names this node depends on.
    variables:
        Optional variable-level lineage captured at runtime by the
        SDTM/ADaM namespaces; empty for nodes built from spec only.
    """

    name: str
    node_type: str
    path: str | None
    inputs: list[str]
    variables: dict[str, VariableNode] = field(default_factory=dict)


@dataclass
class PipelineDAG:
    """Directed Acyclic Graph of pipeline dataset dependencies.

    Build with :func:`build_dag` rather than constructing directly.
    """

    nodes: dict[str, PipelineNode] = field(default_factory=dict)

    # ── queries ─────────────────────────────────────────────────────────── #

    def execution_order(self) -> list[str]:
        """Return all node names in a safe topological execution order.

        Uses Kahn's algorithm (BFS on in-degree).

        Returns:
            list[str]: Every node name, each after its inputs.

        Raises:
            ValueError: If the graph contains a cycle (should have been
                caught by :func:`build_dag`, but re-checked here for
                safety); the message names the nodes on or after the cycle.

        Examples:
            Run order of the pilot study::

                order = build_dag("sdtm/define.yaml", "adam/define.yaml").execution_order()
        """
        in_degree: dict[str, int] = {n: 0 for n in self.nodes}
        for node in self.nodes.values():
            for upstream in node.inputs:
                if upstream in in_degree:
                    in_degree[node.name] += 1

        queue: deque[str] = deque(n for n, deg in in_degree.items() if deg == 0)
        order: list[str] = []

        while queue:
            n = queue.popleft()
            order.append(n)
            for downstream in self._downstream(n):
                in_degree[downstream] -= 1
                if in_degree[downstream] == 0:
                    queue.append(downstream)

        if len(order) != len(self.nodes):
            stuck = sorted(n for n in self.nodes if n not in order)
            raise ValueError(
                f"DAG contains a cycle — cannot produce a linear execution order. "
                f"Nodes on or after the cycle: {stuck}"
            )

        return order

    def impacted_by(self, name: str) -> list[str]:
        """Return all nodes that must be rerun when *name* changes.

        Performs a BFS downstream from *name*, then returns the results
        in topological execution order so callers get a ready-made run
        schedule.

        Args:
            name: Logical node name (dataset or raw source) that changed.

        Returns:
            list[str]: Topologically-ordered list of node names to rerun,
                inclusive of *name* itself.

        Raises:
            KeyError: If *name* is not a node in this DAG.

        Examples:
            What reruns when the raw AE file changes::

                dag = build_dag("sdtm/define.yaml", "adam/define.yaml")
                assert dag.impacted_by("ae_raw") == ["ae_raw", "AE", "ADAE"]
        """
        if name not in self.nodes:
            raise KeyError(f"Node '{name}' not found in DAG. Available nodes: {sorted(self.nodes)}")

        visited: set[str] = set()
        queue: deque[str] = deque([name])
        while queue:
            n = queue.popleft()
            if n in visited:
                continue
            visited.add(n)
            queue.extend(self._downstream(n))

        return [n for n in self.execution_order() if n in visited]

    def _downstream(self, name: str) -> list[str]:
        """Direct downstream dependents of *name* (nodes that list it in inputs)."""
        return [n.name for n in self.nodes.values() if name in n.inputs]

    # ── lineage injection ───────────────────────────────────────────────── #

    def inject_lineage(self, namespace: Any, dataset_name: str) -> None:
        """Merge variable-level and pin lineage from *namespace* into the DAG.

        Populates ``variables`` on the node named *dataset_name* (when a
        variable was derived more than once, the last derivation wins —
        matching what the materialised frame actually contains) and, for
        each ``PinDependency``, adds the pinned source domain to the
        node's ``inputs`` if it is not already present (creating the
        cross-domain edge in the DAG).

        Declared ``inputs:`` are reconciled against the runtime pin
        evidence in one direction: a runtime pin source missing from the
        declaration emits a ``UserWarning`` *and* the edge is added (the
        DAG follows the evidence).  A declared input with no pin evidence
        is not reported: a pipeline can read an input with no pin
        (``study_day(adsl=...)``, a ``merge``), so the absence of
        evidence is no proof that the input is not used.

        Args:
            namespace: A namespace instance with ``_lineage`` and
                optionally ``_pin_lineage`` attributes.
            dataset_name: The logical node name to attach lineage to.

        Raises:
            KeyError: When *dataset_name* is not a node of the DAG; the
                message names the nodes.
        """
        node = self.nodes.get(dataset_name)
        if node is None:
            raise KeyError(
                f"inject_lineage: no DAG node named {dataset_name!r}. Nodes: {sorted(self.nodes)}."
            )

        from fleet.core.lineage import lineage_of, own_lineage, pin_lineage_of

        declared = list(node.inputs)
        # The records of another dataset, carried by the frame, are not of this node.
        namespace = own_lineage(namespace, dataset_name)

        # Merge intra-frame variable lineage (last write wins per target)
        for vnode in lineage_of(namespace):
            node.variables[vnode.name] = vnode

        # Merge pin lineage → enrich variable nodes + add DAG edges
        for pdep in pin_lineage_of(namespace):
            if pdep.target_col in node.variables:
                vnode = node.variables[pdep.target_col]
                if pdep not in vnode.pin_sources:
                    # A copy: the namespace lineage shares the node.
                    node.variables[pdep.target_col] = dataclasses.replace(
                        vnode, pin_sources=[*vnode.pin_sources, pdep]
                    )
            # Ensure the source domain is an input edge
            if pdep.source_domain in self.nodes and pdep.source_domain not in node.inputs:
                warnings.warn(
                    f"inject_lineage('{dataset_name}'): runtime evidence shows a "
                    f"dependency on '{pdep.source_domain}' (via {pdep.verb}) that is "
                    f"not declared in the spec's inputs: {declared}. "
                    f"Adding the edge; declare it in the define.yaml to silence this.",
                    stacklevel=2,
                )
                node.inputs.append(pdep.source_domain)

    def trace(self, dataset: str, variable: str) -> list[dict[str, Any]]:
        """Return the full recursive provenance chain for a single variable.

        Walks the variable's ``sources`` transitively — including
        cross-domain pin sources into other DAG nodes — collecting every
        upstream *derived* variable exactly once (cycle-safe, deduped).
        Raw/leaf columns appear inside each entry's ``sources`` but do
        not get entries of their own.  Each variable holds its last
        derivation only: when a variable is derived from itself
        (``AVAL`` from ``LBSTRESN``, then ``AVAL.round(2)``), the first
        step is not in the chain.

        Args:
            dataset: Logical node name (e.g. ``"AE"``).
            variable: Column name (e.g. ``"AESTDY"``).

        Returns:
            list[dict]: Depth-first provenance entries from the output
                variable back to its sources, each with ``dataset``,
                ``name``, ``verb``, ``sources``, ``domain``, and
                ``pin_sources``.
        """
        chain: list[dict[str, Any]] = []
        visited: set[tuple[str, str]] = set()
        self._trace_into(dataset, variable, chain, visited)
        return chain

    def _trace_into(
        self,
        dataset: str,
        variable: str,
        chain: list[dict[str, Any]],
        visited: set[tuple[str, str]],
    ) -> None:
        """DFS helper for :meth:`trace` — appends entries in pre-order."""
        key = (dataset, variable)
        if key in visited:
            return
        visited.add(key)

        node = self.nodes.get(dataset)
        if node is None:
            return
        vnode = node.variables.get(variable)
        if vnode is None:
            return  # leaf: raw column or variable without lineage

        chain.append(
            {
                "dataset": dataset,
                "name": vnode.name,
                "verb": vnode.verb,
                "sources": vnode.sources,
                "domain": vnode.domain,
                "pin_sources": [
                    {
                        "source_domain": p.source_domain,
                        "source_cols": p.source_cols,
                        "join_key": p.join_key,
                        "relationship": p.relationship,
                    }
                    for p in vnode.pin_sources
                ],
            }
        )

        # Columns attributed to a pinned domain recurse into that domain,
        # not into the local frame (the local copy is a join artefact).
        pinned_cols: set[str] = set()
        for pdep in vnode.pin_sources:
            for col in pdep.source_cols:
                pinned_cols.add(col)
                self._trace_into(pdep.source_domain, col, chain, visited)

        for src in vnode.sources:
            if src not in pinned_cols:
                self._trace_into(dataset, src, chain, visited)

    # ── export ──────────────────────────────────────────────────────────── #

    def to_dict(self) -> dict:
        """Return a JSON-serializable adjacency representation.

        Shape::

            {
              "dm_raw": {"node_type": "raw",  "path": "datasets/.../dm_raw.csv", "inputs": []},
              "DM":     {"node_type": "sdtm", "path": "outputs/.../dm.parquet",  "inputs": ["dm_raw"]},
              "ADSL":   {"node_type": "adam", "path": "outputs/.../adsl.parquet","inputs": ["DM"]},
              ...
            }
        """
        return {
            name: {
                "node_type": node.node_type,
                "path": node.path,
                "inputs": node.inputs,
                **(
                    {
                        "variables": {
                            v.name: {
                                "verb": v.verb,
                                "sources": v.sources,
                                "method": v.method,
                                "cdisc_ref": v.cdisc_ref,
                                **(
                                    {
                                        "pin_sources": [
                                            {
                                                "source_domain": p.source_domain,
                                                "source_cols": p.source_cols,
                                                "join_key": p.join_key,
                                                "relationship": p.relationship,
                                            }
                                            for p in v.pin_sources
                                        ]
                                    }
                                    if v.pin_sources
                                    else {}
                                ),
                            }
                            for v in node.variables.values()
                        }
                    }
                    if node.variables
                    else {}
                ),
            }
            for name, node in self.nodes.items()
        }

    def to_snakemake(self) -> dict:
        """Return a Snakemake-compatible rule dict.

        Each entry maps a logical name to ``{"input": [...paths...], "output": path}``.
        Drop this into a Snakefile generator to produce concrete rules::

            for name, rule in dag.to_snakemake().items():
                # rule["input"]  → list of input file paths
                # rule["output"] → output file path

        Raw nodes are included with an empty ``input`` list and the source
        file as ``output``, so Snakemake can model them as source checkpoints.
        """
        rules: dict[str, dict] = {}
        for name, node in self.nodes.items():
            input_paths: list[str] = []
            for upstream_name in node.inputs:
                upstream = self.nodes.get(upstream_name)
                if upstream and upstream.path:
                    input_paths.append(upstream.path)
                else:
                    input_paths.append(upstream_name)
            rules[name] = {
                "input": input_paths,
                "output": node.path,
                "node_type": node.node_type,
            }
        return rules

    def to_airflow(self) -> dict:
        """Return an Airflow-compatible task dependency dict.

        Shape::

            {
              "DM":   [],           # no upstream tasks
              "ADSL": ["DM"],
              "ADVS": ["VS", "ADSL"],
            }

        Wire operators in a DAG file with::

            for task_id, upstreams in dag.to_airflow().items():
                for u in upstreams:
                    tasks[u] >> tasks[task_id]
        """
        return {name: list(node.inputs) for name, node in self.nodes.items()}

    def generate(self, output_path: str | Path) -> None:
        """Write the DAG to *output_path* as a JSON file.

        The file contains the full adjacency representation produced by
        :meth:`to_dict` plus the topological execution order, so it is
        self-contained and can be consumed by external tools without needing
        to re-parse the define YAMLs.

        Args:
            output_path: Destination path for the ``.json`` file (e.g.
                ``outputs/cdiscpilot01/pipeline_dag.json``).

        Examples:
            Write the pilot DAG for an orchestrator::

                dag = build_dag(
                    "examples/cdiscpilot01/sdtm/define.yaml",
                    "examples/cdiscpilot01/adam/define.yaml",
                    output_dir="outputs/cdiscpilot01",
                )
                dag.generate("outputs/cdiscpilot01/pipeline_dag.json")
        """
        import json

        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "execution_order": self.execution_order(),
            "nodes": self.to_dict(),
            "snakemake": self.to_snakemake(),
            "airflow": self.to_airflow(),
        }
        out.write_text(json.dumps(payload, indent=2), encoding="utf-8")
        print(f"Pipeline DAG generated: {out}")


# ───────────────────────────────────────────────────────── build_dag() ── #


def build_dag(
    *spec_paths: str | Path,
    output_dir: str | Path | None = None,
) -> PipelineDAG:
    """Build a :class:`PipelineDAG` from one or more ``define.yaml`` spec files.

    A dataset depends on each ``inputs:`` entry and on each dataset a step
    reads through a pin (``from_dataset: EX``), when that dataset is a node.

    Args:
        *spec_paths: Paths to ``define.yaml`` files (SDTM, ADaM, SEND, or
            any mix).  Pass multiple files to span an entire study pipeline.
        output_dir: Directory where derived dataset outputs land.  A
            dataset's ``path`` is resolved from, in order: the per-dataset
            ``output:`` key (relative paths are joined onto *output_dir*),
            then the convention ``{output_dir}/{name.lower()}{ext}`` where
            *ext* follows the per-dataset or spec-level ``output_format:``
            key (``parquet`` → ``.parquet`` by default, ``xpt`` → ``.xpt``,
            ``dataset-json`` → ``.json``).  Defaults to the parent
            directory of the *first* spec file.

    Returns:
        PipelineDAG: Validated, cycle-free DAG ready for querying.

    Raises:
        ValueError: If any ``inputs`` entry references an unknown node, a
            dataset is declared in two spec files, a raw input has two
            paths or the name of a dataset, or the resulting graph
            contains a cycle.
        FileNotFoundError: If a spec path does not exist.
        SpecError: If a spec file declares one dataset twice.

    Examples:
        The pilot study::

            dag = build_dag(
                "examples/cdiscpilot01/sdtm/define.yaml",
                "examples/cdiscpilot01/adam/define.yaml",
                output_dir="outputs/cdiscpilot01",
            )
            dag.impacted_by("ae_raw")
            # ['ae_raw', 'AE', 'ADAE']
            dag.execution_order()
            # ['dm_raw', 'ae_raw', 'vs_raw', 'ex_raw', 'DM', 'AE', 'VS', 'EX',
            #  'ADSL', 'ADVS', 'ADAE', 'ADEX']
    """
    if not spec_paths:
        raise ValueError("At least one spec_path must be provided.")

    resolved = [Path(p) for p in spec_paths]
    for p in resolved:
        if not p.exists():
            raise FileNotFoundError(f"Spec file not found: {p}")

    out_dir = Path(output_dir) if output_dir else resolved[0].parent

    from fleet.core.spec_registry import pinned_datasets

    nodes: dict[str, PipelineNode] = {}
    declared_in: dict[str, Path] = {}
    raw_paths: dict[str, str | None] = {}
    pins: dict[str, list[str]] = {}

    for spec_path in resolved:
        spec = load_define_spec(spec_path)

        standard = spec.study.get("standard", "")
        node_type = _standard_to_node_type(standard)
        spec_format: str = spec.output_format

        for dataset in spec.datasets or []:
            ds_name: str = dataset.name
            if ds_name in declared_in:
                raise ValueError(
                    f"Dataset '{ds_name}' is declared in {declared_in[ds_name]} and in "
                    f"{spec_path}. Keep one declaration."
                )
            declared_in[ds_name] = spec_path
            ds_inputs: list[str] = []

            for inp in dataset.inputs:
                inp_name: str = inp["name"]
                inp_type: str = inp.get("type", "dataset")
                inp_path: str | None = inp.get("path")

                if inp_type == "raw":
                    if inp_name in raw_paths and raw_paths[inp_name] != inp_path:
                        raise ValueError(
                            f"Raw input '{inp_name}' has two paths: "
                            f"{raw_paths[inp_name]!r} and {inp_path!r}."
                        )
                    raw_paths[inp_name] = inp_path
                # Register raw sources on first encounter only
                if inp_type == "raw" and inp_name not in nodes:
                    nodes[inp_name] = PipelineNode(
                        name=inp_name,
                        node_type="raw",
                        path=inp_path,
                        inputs=[],
                    )

                ds_inputs.append(inp_name)

            pins[ds_name] = pinned_datasets(
                node_type, [var.derivation for var in dataset.variables]
            )

            declared_output: str | None = dataset.output
            if declared_output:
                declared = Path(declared_output)
                output_path = str(declared if declared.is_absolute() else out_dir / declared)
            else:
                fmt = dataset.output_format or spec_format
                ext = _OUTPUT_FORMAT_EXT.get(fmt, ".parquet")
                output_path = str(out_dir / f"{ds_name.lower()}{ext}")
            nodes[ds_name] = PipelineNode(
                name=ds_name,
                node_type=node_type,
                path=output_path,
                inputs=list(dict.fromkeys(ds_inputs)),
            )

    clash = sorted(set(raw_paths) & set(declared_in))
    if clash:
        raise ValueError(
            f"Raw input '{clash[0]}' has the name of a dataset declared in "
            f"{declared_in[clash[0]]}. Give the raw input another name (for example "
            f"{clash[0].lower()}_raw)."
        )

    # A dataset that a step reads through a pin (from_dataset: EX) depends on it.
    for ds_name, pinned in pins.items():
        node = nodes[ds_name]
        for name in pinned:
            if name in nodes and name != ds_name and name not in node.inputs:
                node.inputs.append(name)

    _validate(nodes)
    return PipelineDAG(nodes=nodes)


# ─────────────────────────────────────────────────────────── internals ── #


def _standard_to_node_type(standard: str) -> str:
    return {"SDTMIG": "sdtm", "ADAMIG": "adam", "SENDIG": "send"}.get(standard, "unknown")


def _validate(nodes: dict[str, PipelineNode]) -> None:
    """Validate the graph: all references resolve and there are no cycles."""
    # 1. Check all input references exist
    for node in nodes.values():
        for upstream in node.inputs:
            if upstream not in nodes:
                raise ValueError(
                    f"Node '{node.name}' references unknown input '{upstream}'. "
                    "Declare it in one of the spec files under 'inputs' with type: raw, "
                    "or ensure the dataset is defined in a loaded spec."
                )

    # 2. Cycle detection via DFS coloring (white=0, gray=in-progress, black=done)
    WHITE, GRAY, BLACK = 0, 1, 2
    color: dict[str, int] = {n: WHITE for n in nodes}

    # Build downstream adjacency: for each node, who depends on it?
    downstream: dict[str, list[str]] = {n: [] for n in nodes}
    for node in nodes.values():
        for upstream in node.inputs:
            downstream[upstream].append(node.name)

    def _dfs(n: str, path: list[str]) -> None:
        color[n] = GRAY
        path.append(n)
        for child in downstream[n]:
            if color[child] == GRAY:
                cycle_str = " → ".join(path + [child])
                raise ValueError(f"DAG cycle detected: {cycle_str}")
            if color[child] == WHITE:
                _dfs(child, path)
        path.pop()
        color[n] = BLACK

    for n in list(nodes):
        if color[n] == WHITE:
            _dfs(n, [])
