"""Contract tests for ``fleet.introspect`` (ADR-0001).

``fleet.introspect`` is the only Fleet surface protocol adapters may
consume.  Three things are pinned here: the exported names (a shipped
client declares a *minimum* Fleet version against them), the import
boundary of ``fleet.lsp_server`` (an AST sweep, so nothing slips back
into the registries), and the ``initialize`` handshake the client reads
to enforce that minimum.
"""

from __future__ import annotations

import ast
import dataclasses
import inspect
import subprocess
import sys
from pathlib import Path

import pytest

import fleet
from fleet import introspect

LSP_SERVER_SOURCE = Path(fleet.__file__).parent / "lsp_server.py"

#: The contract.  Additive-only within a major version: entries may be
#: added, never removed or renamed (ADR-0001).
EXPECTED_ALL = [
    "AlgorithmDoc",
    "AlgorithmInfo",
    "DerivationProblem",  # c1-608: from_spec()'s reasons, per block key
    "ParamInfo",
    "Standard",
    "VerbSupport",  # ADR-0080
    "algorithm_doc",
    "algorithms",
    "check_derivation",  # c1-608
    "define_schema",
    "get_algorithm",
    "load_spec_yaml",  # ADR-0008: tools parse define.yaml with Fleet's loader (on: stays a key)
    "renamed_algorithm",  # c1-615: the fleet migrate --spec hint
    "standard_of",  # c1-614: one rule for the standard of a spec
    "suggest_algorithm",
    "verb_spec_support",  # ADR-0080
]

#: Fleet modules ``lsp_server.py`` is allowed to import.  The adapter
#: speaks the surface and nothing else.
ALLOWED_IMPORTS = {"fleet", "fleet.introspect"}

#: Grandfathered reaches past the surface, each with a stated reason —
#: same pattern as ``_POSITIONAL_ALLOWANCE`` in ``test_api_conventions``.
#: Empty by design: a new entry here is a reviewed decision.
IMPORT_ALLOWANCE: dict[str, str] = {}


def _fleet_imports(source: Path) -> set[str]:
    """Every ``fleet`` module imported by *source*, including local imports.

    *source* is a top-level module of the ``fleet`` package, so a relative
    ``from .core import ...`` resolves against ``fleet`` itself — it is the
    natural spelling from inside the package and must not slip the sweep.
    ``from fleet import X`` counts as ``fleet.X`` (``__version__`` excepted),
    and a private name counts as ``module._name``.
    """
    tree = ast.parse(source.read_text(encoding="utf-8"))
    modules: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            if node.level:
                module = f"fleet.{node.module}" if node.module else "fleet"
            else:
                module = node.module or ""
            if module != "fleet" and not module.startswith("fleet."):
                continue
            for alias in node.names:
                name = alias.name
                if name.startswith("_") and name != "__version__":
                    modules.add(f"{module}.{name}")
                elif module == "fleet" and name != "__version__":
                    modules.add(f"fleet.{name}")
                else:
                    modules.add(module)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == "fleet" or alias.name.startswith("fleet."):
                    modules.add(alias.name)
    return modules


# ------------------------------------------------------------------ #
# The exported contract                                                #
# ------------------------------------------------------------------ #


def test_all_pins_the_contract() -> None:
    assert introspect.__all__ == EXPECTED_ALL


def test_every_exported_name_exists() -> None:
    missing = [name for name in introspect.__all__ if not hasattr(introspect, name)]
    assert missing == []


def test_surface_is_not_reexported_from_the_package_root() -> None:
    """Analysts get ``fleet.sdtm`` / ``fleet.adam``; tooling opts in explicitly."""
    leaked = [name for name in introspect.__all__ if name in getattr(fleet, "__all__", [])]
    assert leaked == []


# ------------------------------------------------------------------ #
# Algorithm catalogue                                                  #
# ------------------------------------------------------------------ #


@pytest.mark.parametrize("standard", ["sdtm", "adam"])
def test_algorithms_returns_populated_algorithm_info(standard: str) -> None:
    entries = introspect.algorithms(standard)

    assert isinstance(entries, tuple)
    assert entries, f"no {standard} algorithms registered"
    assert all(isinstance(entry, introspect.AlgorithmInfo) for entry in entries)
    assert all(entry.standard == standard for entry in entries)
    assert all(isinstance(entry.params, tuple) for entry in entries)


def test_algorithms_exposes_parameter_metadata() -> None:
    algo = introspect.get_algorithm("sdtm", "assign")

    assert algo is not None
    assert algo.name == "assign"
    assert all(isinstance(param, introspect.ParamInfo) for param in algo.params)
    assert "ct" in {param.name for param in algo.params}


def test_required_parameters_stay_flagged() -> None:
    """Completions sort required params first, so the flag must survive the copy."""
    algo = introspect.get_algorithm("sdtm", "duration")

    assert algo is not None
    assert {param.name for param in algo.params if param.required} == {"start", "end"}


def test_get_algorithm_knows_only_verb_names() -> None:
    """The verb is the algorithm (ADR-0008): an old spec name is unknown."""
    assert introspect.get_algorithm("sdtm", "date") is not None
    assert introspect.get_algorithm("sdtm", "assign_dtc") is None


def test_get_algorithm_returns_none_for_unknown_name() -> None:
    assert introspect.get_algorithm("sdtm", "not_an_algorithm") is None


def test_algorithm_doc_returns_summary_and_verb_path() -> None:
    doc = introspect.algorithm_doc("assign")

    assert doc is not None
    assert doc.summary
    assert doc.verb_path.startswith("fleet.")


def test_algorithm_doc_returns_none_for_unknown_name() -> None:
    assert introspect.algorithm_doc("not_an_algorithm") is None


@pytest.mark.parametrize(
    ("name", "standard", "verb_path"),
    [
        ("seq", "sdtm", "fleet.sdtm.namespace.SDTMNamespace.seq"),
        ("seq", "adam", "fleet.adam.namespace.AdamNamespace.seq"),
        ("date", "sdtm", "fleet.sdtm.namespace.SDTMNamespace.date"),
        ("date", "adam", "fleet.adam.namespace.AdamNamespace.date"),
    ],
)
def test_algorithm_doc_names_the_verb_of_the_standard(
    name: str, standard: str, verb_path: str
) -> None:
    """c1-780: an ADaM hover names the verb that runs in ADaM, not the SDTM verb."""
    doc = introspect.algorithm_doc(name, standard=standard)

    assert doc is not None
    assert doc.verb_path == verb_path


def test_algorithm_doc_refuses_an_unknown_standard() -> None:
    with pytest.raises(ValueError, match="sdtm.*adam|adam.*sdtm"):
        introspect.algorithm_doc("seq", standard="send")  # type: ignore[arg-type]


def test_parameter_text_keeps_an_e_g_example_whole() -> None:
    """c1-780: the first sentence of a parameter text does not end at "(e.g."."""
    algo = introspect.get_algorithm("sdtm", "assign")

    assert algo is not None
    ct = next(param for param in algo.params if param.name == "ct")
    assert ct.description.endswith('(e.g. ``"C66731"``).')


def test_no_parameter_text_ends_inside_an_abbreviation() -> None:
    cut = [
        (algo.standard, algo.name, param.name)
        for standard in ("sdtm", "adam")
        for algo in introspect.algorithms(standard)
        for param in algo.params
        if param.description.endswith(("e.g.", "i.e."))
    ]
    assert cut == []


def test_suggest_algorithm_finds_the_near_miss() -> None:
    assert introspect.suggest_algorithm("sdtm", "asign") == "assign"


def test_suggest_algorithm_returns_none_when_nothing_is_close() -> None:
    assert introspect.suggest_algorithm("sdtm", "zzzzzzzz") is None


def test_suggest_algorithm_ignores_case() -> None:
    """c1-615: CHG is a near miss of chg."""
    assert introspect.suggest_algorithm("adam", "CHG") == "chg"


def test_suggest_algorithm_adds_the_sub_namespace() -> None:
    assert introspect.suggest_algorithm("adam", "aval_resp") == "onco.aval_resp"


@pytest.mark.parametrize(
    ("standard", "verb", "kind", "algorithm", "alternative", "params"),
    [
        ("adam", "chg", "registered", "chg", None, {}),
        ("adam", "onco.aval_resp", "registered", "onco.aval_resp", None, {}),
        ("adam", "occds.derivation", "registered", "derivation", None, {}),
        ("adam", "tte.km_data", "inline_only", None, None, {}),
        ("adam", "join_adsl", "inline_only", None, "merge", {"dataset": "ADSL"}),
        ("adam", "flag_first", "inline_only", None, "flag", {"criteria": "first"}),
        ("adam", "occds.flag_first", "inline_only", None, "flag", {"criteria": "first"}),
        ("adam", "transform", "callable_only", None, "derivation", {}),
        ("adam", "pin", "inline_only", None, None, {}),
        ("sdtm", "flag_first", "inline_only", None, None, {}),
    ],
)
def test_verb_spec_support_answers_for_a_verb(
    standard, verb, kind, algorithm, alternative, params
) -> None:
    support = introspect.verb_spec_support(standard, verb)
    assert support is not None
    assert (support.kind, support.algorithm) == (kind, algorithm)
    assert (support.alternative, support.alternative_params) == (alternative, params)
    assert bool(support.reason) == (kind != "registered")


@pytest.mark.parametrize("verb", ["join_adls", "aval_resp", "onco.blq_flag", "nope.chg", ""])
def test_verb_spec_support_gives_none_for_no_such_verb(verb: str) -> None:
    """None is a misspelled name; an inline-only verb is never None."""
    assert introspect.verb_spec_support("adam", verb) is None


def test_a_fixed_target_is_checked_in_the_editor_and_the_define(tmp_path) -> None:
    """PR 250 review, 7: only the run refused ``tte.aval`` on another variable."""
    from fleet import DefineSpecGenerator
    from fleet.lsp_server import compute_diagnostics

    block = {"algorithm": "tte.aval"}
    assert introspect.check_derivation("adam", block) == ()
    (problem,) = introspect.check_derivation("adam", block, target="TTE")
    assert "writes AVAL, not TTE" in problem.message

    text = """\
fleet_spec_version: 2
study: {id: S1, name: S1, description: d, protocol_name: P, originator: o, standard: ADAMIG, standard_version: '1.1'}
datasets:
  - name: ADTTE
    label: Time to Event
    structure: One record per subject per parameter
    keys: [USUBJID]
    variables:
      - {name: USUBJID, label: Subject, type: text, length: 5, origin: Predecessor, predecessor: ADSL.USUBJID}
      - {name: TTE, label: Value, type: float, length: 8, origin: Derived, derivation: {algorithm: tte.aval}}
"""
    messages = [d["message"] for d in compute_diagnostics(text, "/adam/define.yaml")]
    assert "'tte.aval' writes AVAL, not TTE." in messages
    path = tmp_path / "define.yaml"
    path.write_text(text, encoding="utf-8")
    with pytest.warns(UserWarning, match="tte.aval writes AVAL, not TTE"):
        xml = DefineSpecGenerator(path, enrich_methods=True).to_xml_string()
    assert "TTENamespace" not in xml


def test_a_shared_verb_with_a_prefix_gives_its_own_name() -> None:
    """PR 250 review, 10: ``pk.flag`` is ``flag``, not ``pk.blq_flag``."""
    from fleet.lsp_server import compute_diagnostics

    assert introspect.suggest_algorithm("adam", "pk.flag") == "flag"
    text = "dataset: ADPC\nvariables:\n  - {target: FL, algorithm: pk.flag, criteria: first}\n"
    messages = [d["message"] for d in compute_diagnostics(text, "/adam/define.yaml")]
    assert messages == ["Unknown algorithm 'pk.flag'. Did you mean 'flag'?"]


def test_every_alternative_is_an_algorithm_with_those_keys() -> None:
    from fleet.core.spec_registry import INLINE_ONLY

    for standard, entries in INLINE_ONLY.items():
        for verb, entry in entries.items():
            if entry.alternative is None:
                assert not entry.alternative_params, verb
                continue
            algo = introspect.get_algorithm(standard, entry.alternative)
            assert algo is not None, verb
            assert set(entry.alternative_params) <= {p.name for p in algo.params}, verb


def test_renamed_algorithm_names_the_current_spelling() -> None:
    assert introspect.renamed_algorithm("hardcode_no_ct") == "assign"
    assert introspect.renamed_algorithm("assign") is None


def test_check_derivation_gives_from_spec_reasons_per_key() -> None:
    """c1-608: the block key and the text of the per-algorithm model."""
    problems = introspect.check_derivation("sdtm", {"algorithm": "assign", "sorce": "sex"})
    assert problems == (
        introspect.DerivationProblem("sorce", "sorce: Extra inputs are not permitted"),
    )
    both = introspect.check_derivation("sdtm", {"algorithm": "assign", "source": "s", "value": 1})
    assert [p.key for p in both] == [None]
    assert introspect.check_derivation("sdtm", {"algorithm": "assign", "source": "sex"}) == ()


@pytest.mark.parametrize(
    ("declared", "path", "expected"),
    [
        ("ADaMIG", "/x/sdtm/define.yaml", "adam"),
        (None, "/work/sdtm/S01/metadata/adam/define.yaml", "adam"),
        (None, "C:\\study\\sdtm\\define.yaml", "sdtm"),
        (None, "/study/define.yaml", None),
    ],
)
def test_standard_of_reads_the_spec_then_the_nearest_folder(declared, path, expected) -> None:
    """c1-614."""
    assert introspect.standard_of(declared, path) == expected


# ------------------------------------------------------------------ #
# Unknown standards fail the same way everywhere                       #
# ------------------------------------------------------------------ #


@pytest.mark.parametrize(
    "call",
    [
        lambda: introspect.algorithms("nope"),
        lambda: introspect.get_algorithm("nope", "assign"),
        lambda: introspect.suggest_algorithm("nope", "assign"),
        lambda: introspect.verb_spec_support("nope", "assign"),
    ],
    ids=["algorithms", "get_algorithm", "suggest_algorithm", "verb_spec_support"],
)
def test_unknown_standard_raises_value_error_naming_the_valid_values(call) -> None:
    """The delegates disagreed (``None`` vs ``KeyError``); the surface does not."""
    with pytest.raises(ValueError, match="sdtm.*adam|adam.*sdtm"):
        call()


# ------------------------------------------------------------------ #
# Define schema                                                        #
# ------------------------------------------------------------------ #


def test_define_schema_returns_the_parsed_schema() -> None:
    schema = introspect.define_schema()

    assert schema["$schema"]
    assert "properties" in schema


def test_define_schema_is_cached() -> None:
    assert introspect.define_schema() is introspect.define_schema()


def test_schema_path_stays_internal() -> None:
    assert "SCHEMA_PATH" not in introspect.__all__


# ------------------------------------------------------------------ #
# DTOs are frozen: they are a contract, not a mutable view             #
# ------------------------------------------------------------------ #


@pytest.mark.parametrize(
    "dto",
    [
        introspect.AlgorithmInfo,
        introspect.ParamInfo,
        introspect.AlgorithmDoc,
        introspect.VerbSupport,
    ],
    ids=lambda dto: dto.__name__,
)
def test_dtos_are_frozen_dataclasses(dto: type) -> None:
    assert dataclasses.is_dataclass(dto)
    assert dto.__dataclass_params__.frozen


def test_algorithm_info_rejects_mutation() -> None:
    algo = introspect.algorithms("adam")[0]

    with pytest.raises(dataclasses.FrozenInstanceError):
        algo.name = "hacked"  # type: ignore[misc]


@pytest.mark.parametrize(
    ("dto", "fields"),
    [
        (introspect.ParamInfo, {"name", "required", "description"}),
        (introspect.AlgorithmInfo, {"name", "standard", "description", "params"}),
        (introspect.AlgorithmDoc, {"summary", "verb_path"}),
        (
            introspect.VerbSupport,
            {"kind", "algorithm", "reason", "alternative", "alternative_params"},
        ),
    ],
    ids=lambda value: getattr(value, "__name__", "fields"),
)
def test_dto_field_names_are_part_of_the_contract(dto: type, fields: set[str]) -> None:
    """c1-851: a renamed field breaks a shipped client; fields may only be added."""
    assert fields <= {field.name for field in dataclasses.fields(dto)}


@pytest.mark.parametrize(
    ("function", "params"),
    [
        ("algorithms", ["standard"]),
        ("get_algorithm", ["standard", "name"]),
        ("suggest_algorithm", ["standard", "name"]),
        ("algorithm_doc", ["name", "standard"]),
        ("verb_spec_support", ["standard", "verb"]),
        ("define_schema", []),
    ],
)
def test_function_parameter_names_are_part_of_the_contract(
    function: str, params: list[str]
) -> None:
    """c1-851: keyword names are the contract too; new ones may only be appended."""
    names = list(inspect.signature(getattr(introspect, function)).parameters)
    assert names[: len(params)] == params


# ------------------------------------------------------------------ #
# The import boundary                                                  #
# ------------------------------------------------------------------ #


def test_lsp_server_imports_only_the_surface() -> None:
    """A reach past ``fleet.introspect`` is an unversioned dependency."""
    offenders = sorted(_fleet_imports(LSP_SERVER_SOURCE) - ALLOWED_IMPORTS - set(IMPORT_ALLOWANCE))

    assert offenders == [], (
        f"{LSP_SERVER_SOURCE.name} reaches past the introspection surface: {offenders}. "
        "Add the name to fleet.introspect, or grandfather it in IMPORT_ALLOWANCE with a reason."
    )


@pytest.mark.parametrize(
    ("line", "offender"),
    [
        ("from fleet import core", "fleet.core"),
        ("from fleet import _version", "fleet._version"),
        ("from fleet.introspect import _to_info", "fleet.introspect._to_info"),
        ("from .core.spec_registry import _DECLARED", "fleet.core.spec_registry._DECLARED"),
        ("from . import cli", "fleet.cli"),
    ],
)
def test_the_import_sweep_catches_a_reach_past_the_surface(
    tmp_path: Path, line: str, offender: str
) -> None:
    """c1-851: the sweep itself must see these spellings."""
    source = tmp_path / "adapter.py"
    source.write_text(f"{line}\nfrom fleet import introspect, __version__\n", encoding="utf-8")

    assert _fleet_imports(source) - ALLOWED_IMPORTS == {offender}


def test_introspect_imports_without_the_lsp_extra() -> None:
    """Tooling consumes the surface, but it must not drag in ``pygls``."""
    script = (
        "import sys;"
        "sys.modules['pygls'] = None;"
        "sys.modules['lsprotocol'] = None;"
        "from fleet import introspect;"
        "introspect.algorithms('sdtm');"
        "introspect.get_algorithm('adam', 'chg');"
        "introspect.algorithm_doc('baseline');"
        "introspect.define_schema()"
    )
    result = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True)

    assert result.returncode == 0, result.stderr


# ------------------------------------------------------------------ #
# The handshake a shipped client reads                                 #
# ------------------------------------------------------------------ #


def test_initialize_handshake_announces_the_fleet_version() -> None:
    """#64: the client enforces its minimum from ``serverInfo``, not a shell-out."""
    pytest.importorskip("pygls", reason="lsp extra (pygls) not installed")

    from fleet.lsp_server import create_server

    server = create_server()

    assert server.name == "fleet-lsp"
    assert server.version == fleet.__version__


def test_every_public_name_is_on_the_api_page():
    """c1-641: the introspect API page names every entry of ``__all__``."""
    from pathlib import Path

    import fleet.introspect

    page = (Path(__file__).resolve().parents[2] / "docs" / "api" / "introspect.md").read_text(
        encoding="utf-8"
    )
    missing = [name for name in fleet.introspect.__all__ if f"## {name}\n" not in page]
    assert missing == []
