"""Spec-path parity: registry ↔ enums ↔ JSON schema ↔ runtime behaviour.

Three layers of guarantees, all driven by ``fleet.core.spec_registry``
(the single source of truth for spec-executable algorithms):

1. **Sync tests** — the published JSON schema must exactly match the
   registry, so no copy of verb knowledge can drift again.
2. **Reverse parity** — every public namespace verb is either the target
   of a registered algorithm or explicitly listed in
   ``SPEC_UNSUPPORTED`` (the machine-checked coverage matrix).
3. **Functional round-trips** — every registered algorithm executes from a
   minimal YAML spec and produces the expected column/values (replaces
   the old substring scan of the dispatch source).
"""

from __future__ import annotations

import inspect
import json
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date

import polars as pl
import pytest
import yaml

import fleet  # noqa: F401 — triggers namespace registration
from fleet.adam.namespace import AdamNamespace
from fleet.adam.transforms import clear_transforms
from fleet.core import spec_registry
from fleet.core.derivation import derivation
from fleet.core.lineage import lineage_of
from fleet.sdtm.namespace import SDTMNamespace

# ──────────────────────────────────────────────────────────────────────
# 1. Sync: the JSON schema must match the registry
# ──────────────────────────────────────────────────────────────────────


def test_json_schema_in_sync() -> None:
    """The shipped JSON schema equals a fresh build from the registry.

    Regenerate with: ``uv run python -m fleet.define_xml.schema_builder``.
    """
    from fleet.define_xml.schema_builder import SCHEMA_PATH, build_schema

    shipped = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    assert shipped == build_schema(), (
        "define_spec_schema.json is stale — regenerate it with "
        "`uv run python -m fleet.define_xml.schema_builder`."
    )


def test_schema_enum_covers_registry() -> None:
    """Every registered algorithm validates against the derivation schema."""
    import jsonschema

    from fleet.define_xml.schema_builder import SCHEMA_PATH

    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    validator = jsonschema.Draft202012Validator(
        {"$ref": "#/$defs/derivation", "$defs": schema["$defs"]}
    )
    # An unknown algorithm must be rejected.
    assert list(validator.iter_errors({"algorithm": "frobnicate"}))
    # A known algorithm with a misspelled key must be rejected (C6).
    assert list(validator.iter_errors({"algorithm": "recode", "recod_map": {}}))


# ──────────────────────────────────────────────────────────────────────
# 2. Reverse parity: public verbs ↔ registry ↔ SPEC_UNSUPPORTED
# ──────────────────────────────────────────────────────────────────────

#: Chaining / IO / debugging / configuration methods — not derivation
#: verbs, so they are outside the spec-coverage question entirely.
_INFRASTRUCTURE: set[str] = {
    "to_frame",
    "to_dataset_json",
    "write_parquet",
    "inspect",
    "explain",
    "trail",
    "validate",
    "compare",  # QC step: reports against a base, derives nothing
    "select",
    "nodup",
    "from_spec",
    "to_spec_yaml",
    "pin",
    "repin",
    "pins",
    "fk_policy",
    "resume",  # continues the lineage of an earlier chain; derives nothing
}


def _public_verbs(namespace_cls: type) -> set[str]:
    """Public callables on the namespace class (properties excluded)."""
    return {
        name
        for name in dir(namespace_cls)
        if not name.startswith("_") and callable(getattr(namespace_cls, name, None))
    }


@pytest.mark.parametrize(
    ("namespace_cls", "standard"),
    [(SDTMNamespace, "sdtm"), (AdamNamespace, "adam")],
)
def test_every_public_verb_is_registered_or_allowlisted(namespace_cls: type, standard: str) -> None:
    """The coverage matrix is complete: verb → algorithm or explicit opt-out."""
    public = _public_verbs(namespace_cls)
    registry_verbs = {a.verb for a in spec_registry.algorithms(standard)}
    allowlisted = spec_registry.SPEC_UNSUPPORTED[standard]

    unaccounted = public - registry_verbs - allowlisted - _INFRASTRUCTURE
    assert not unaccounted, (
        f"{namespace_cls.__name__} verbs with no spec story: {sorted(unaccounted)}. "
        "Register them in fleet.core.spec_registry or add them to SPEC_UNSUPPORTED."
    )

    # Every registry verb must actually exist on the namespace (a dotted
    # verb on its sub-namespace, ADR-0008).
    missing = {v for v in registry_verbs if spec_registry._namespace_method(standard, v) is None}
    assert not missing, f"Registry references verbs missing on {namespace_cls.__name__}: {missing}"

    # The allowlist must stay honest: no overlap, no stale entries.
    assert not (allowlisted & registry_verbs), "SPEC_UNSUPPORTED overlaps registered verbs"
    stale = {v for v in allowlisted if spec_registry._namespace_method(standard, v) is None}
    assert not stale, f"SPEC_UNSUPPORTED lists verbs that no longer exist: {stale}"


def _sub_namespaces() -> list[str]:
    from fleet.core.lineage import sub_namespace_class

    names = [n for n in dir(AdamNamespace) if isinstance(getattr(AdamNamespace, n), property)]
    return [n for n in names if sub_namespace_class(AdamNamespace, n) not in (None, AdamNamespace)]


@pytest.mark.parametrize("sub", _sub_namespaces())
def test_every_sub_namespace_verb_is_registered_or_has_a_reason(sub: str) -> None:
    """#89: a new verb of ``df.adam.onco`` fails here until its spec story is written."""
    from fleet.core.lineage import sub_namespace_class

    cls = sub_namespace_class(AdamNamespace, sub)
    assert cls is not None
    own = {
        f"{sub}.{verb}"
        for verb in _public_verbs(cls)
        if getattr(cls, verb) is not getattr(AdamNamespace, verb, None)
    }
    declared = {a.verb for a in spec_registry.algorithms("adam")}
    missing = own - declared - spec_registry.SPEC_UNSUPPORTED["adam"]
    assert not missing, (
        f"no spec story for {sorted(missing)}: add each to _SUB_NAMESPACE_VERBS with a "
        "function in _method_text.py, or to INLINE_ONLY with a reason."
    )


def test_coverage_matrix_shape() -> None:
    """The published matrix has one well-formed row per canonical algorithm."""
    matrix = spec_registry.coverage_matrix()
    keys = {"standard", "algorithm", "verb", "params", "required"}
    assert all(keys <= set(row) for row in matrix)
    per_standard = {
        s: {r["algorithm"] for r in matrix if r["standard"] == s} for s in ("sdtm", "adam")
    }
    assert per_standard["sdtm"] == set(spec_registry.algorithm_names("sdtm"))
    assert per_standard["adam"] == set(spec_registry.algorithm_names("adam"))


# ──────────────────────────────────────────────────────────────────────
# 2b. The verb is the algorithm: YAML keys == verb keywords (ADR-0008)
# ──────────────────────────────────────────────────────────────────────

_NAMESPACES: dict[str, type] = {"sdtm": SDTMNamespace, "adam": AdamNamespace}

#: Keyword arguments no spec exposes: validators and runtime switches.
_NEVER_IN_YAML = {"ct_validator", "validate_values", "check_uniqueness"}


def _all_algorithms() -> list[spec_registry.SpecAlgorithm]:
    return [algo for standard in ("sdtm", "adam") for algo in spec_registry.algorithms(standard)]


def _signature_facts(algo: spec_registry.SpecAlgorithm) -> dict[str, inspect.Parameter]:
    verb = spec_registry._namespace_method(algo.standard, algo.verb)
    params = [p for name, p in inspect.signature(verb).parameters.items() if name != "self"]
    if algo.takes_target:
        params = params[1:]  # the first argument is the variable name
    return {p.name: p for p in params if p.kind not in (p.VAR_POSITIONAL, p.VAR_KEYWORD)}


@pytest.mark.parametrize("algo", _all_algorithms(), ids=lambda a: f"{a.standard}.{a.name}")
def test_yaml_keys_are_the_verb_keywords(algo: spec_registry.SpecAlgorithm) -> None:
    """ADR-0008: the ``algorithm:`` value is the verb, the keys are its keywords.

    1. The algorithm name is the verb name.
    2. Every keyword of the verb is a YAML key, except the ones the
       declaration excludes and the validators no spec exposes.
    3. A YAML key is the keyword without a trailing underscore (``else``).
    4. ``required`` and ``default`` come from the signature. A declared
       ``required`` may make the spec stricter, a ``target_default`` makes
       the key optional, nothing else may differ.
    """
    assert algo.name == algo.verb
    sig = _signature_facts(algo)
    excluded = set(algo.exclude) | _NEVER_IN_YAML
    expected = {name for name in sig if name not in excluded}
    declared = {f.kwarg for f in algo.params if not f.extra}
    assert declared == expected, (
        f"{algo.standard}.{algo.name}: YAML keys {sorted(declared)} != "
        f"verb keywords {sorted(expected)}"
    )
    for f in algo.params:
        if f.extra:
            continue
        sp = sig[f.kwarg]
        assert f.name == (f.kwarg[:-1] if f.kwarg.endswith("_") else f.kwarg)
        if f.kwarg in algo.target_default:
            assert not f.required, f"{f.kwarg} defaults to the target, so it is optional"
            continue
        if f.kwarg in algo.required:
            assert f.required, f"{f.kwarg} is declared required"
            continue
        sig_required = sp.default is inspect.Parameter.empty
        assert f.required == sig_required, f"{f.kwarg}: required differs from the signature"
        if not sig_required:
            assert f.default == sp.default, f"{f.kwarg}: default differs from the signature"


def test_assign_model_has_the_verb_keywords() -> None:
    """The DM.SEX block of ADR-0008 validates: ``ct`` and ``ct_map`` are the keys."""
    var = spec_registry.parse_variable_spec(
        "sdtm",
        {
            "target": "SEX",
            "algorithm": "assign",
            "source": "sex",
            "ct": "C66731",
            "ct_map": {"F": "F", "M": "M"},
        },
    )
    assert var.source == "sex"
    assert var.ct == "C66731"
    assert var.ct_map == {"F": "F", "M": "M"}
    keys = set(spec_registry.model_for("sdtm", "assign").model_fields)
    assert {"algorithm", "target", "source", "value", "ct", "ct_map"} <= keys
    assert not {"ct_validator", "validate_values", "ct_codelist", "ct_mapping"} & keys


def test_else_is_written_without_the_underscore() -> None:
    """``else_`` of case_when is ``else:`` in YAML, and comes back as ``else`` in a block."""
    var = spec_registry.parse_variable_spec(
        "sdtm",
        {
            "target": "ARMCD",
            "algorithm": "case_when",
            "when": [{"condition": 'pl.col("ARM") == "Placebo"', "value": "Pbo"}],
            "else": "X",
        },
    )
    assert var.else_ == "X"
    assert spec_registry._spec_block(var)["else"] == "X"
    with pytest.raises(Exception, match="else_"):
        spec_registry.parse_variable_spec(
            "sdtm", {"target": "ARMCD", "algorithm": "case_when", "when": [], "else_": "X"}
        )


def test_assign_source_and_value_exclude_each_other() -> None:
    """One assign cannot both copy a column and set a constant."""
    with pytest.raises(Exception, match="source, value"):
        spec_registry.parse_variable_spec(
            "sdtm", {"target": "DOMAIN", "algorithm": "assign", "source": "dom", "value": "DM"}
        )


def test_derivation_needs_an_expression_or_a_callable() -> None:
    """``derivation`` with neither key is a load-time error, not a null column."""
    with pytest.raises(Exception, match="expression, callable"):
        spec_registry.parse_variable_spec("adam", {"target": "AVAL", "algorithm": "derivation"})


def test_old_spec_names_are_not_algorithms() -> None:
    """The hard cut of ADR-0008: the old spec vocabulary is gone from the registry."""
    for standard, old in (
        ("sdtm", "assign_ct"),
        ("sdtm", "hardcode_no_ct"),
        ("sdtm", "if_then_else"),
        ("adam", "source"),
        ("adam", "lookup"),
        ("adam", "study_day"),
    ):
        assert spec_registry.get_algorithm(standard, old) is None


# ──────────────────────────────────────────────────────────────────────
# 3. Functional round-trips: minimal spec → execute → expected output
# ──────────────────────────────────────────────────────────────────────


@dataclass
class Case:
    """One minimal spec → execution → assertion round-trip."""

    algorithm: str
    frame: Callable[[], pl.DataFrame]
    variables: list[dict]
    check: Callable[[pl.DataFrame], object]
    pins: dict[str, Callable[[], pl.DataFrame]] = field(default_factory=dict)
    setup: Callable[[], None] | None = None


def _subjects() -> pl.DataFrame:
    return pl.from_repr("""\
┌─────────┬─────┐
│ USUBJID ┆ AGE │
│ ---     ┆ --- │
│ str     ┆ i64 │
╞═════════╪═════╡
│ S1      ┆ 70  │
│ S2      ┆ 50  │
└─────────┴─────┘
""")


def _register_sdtm_callable() -> None:
    @derivation
    def SPEC_RT_SDTM() -> pl.Expr:
        return pl.col("AGE").cast(pl.String).alias("SPEC_RT_SDTM")


def _register_adam_callable() -> None:
    @derivation
    def SPEC_RT_ADAM() -> pl.Expr:
        return pl.col("AGE").cast(pl.String).alias("SPEC_RT_ADAM")


SDTM_CASES: list[Case] = [
    Case(
        "assign",
        lambda: pl.from_repr("""\
┌────────────┐
│ subject_id │
│ ---        │
│ str        │
╞════════════╡
│ A          │
│ B          │
└────────────┘
"""),
        [{"target": "USUBJID", "algorithm": "assign", "source": "subject_id"}],
        lambda df: df["USUBJID"].to_list() == ["A", "B"],
    ),
    Case(
        "assign",
        lambda: pl.from_repr("""\
┌─────────┐
│ sex_raw │
│ ---     │
│ str     │
╞═════════╡
│ male    │
│ female  │
└─────────┘
"""),
        [
            {
                "target": "SEX",
                "algorithm": "assign",
                "source": "sex_raw",
                "ct": "C66731",
                "ct_map": {"male": "M", "female": "F"},
            }
        ],
        lambda df: df["SEX"].to_list() == ["M", "F"],
    ),
    Case(
        "date",
        lambda: pl.from_repr("""\
┌────────────┐
│ birth_date │
│ ---        │
│ str        │
╞════════════╡
│ 2024-01-02 │
└────────────┘
"""),
        [{"target": "BRTHDTC", "algorithm": "date", "source": "birth_date"}],
        lambda df: df["BRTHDTC"].to_list() == ["2024-01-02"],
    ),
    Case(
        "assign",
        lambda: _subjects(),
        [{"target": "SEX", "algorithm": "assign", "value": "M", "ct": "C66731"}],
        lambda df: df["SEX"].to_list() == ["M", "M"],
    ),
    Case(
        "assign",
        lambda: _subjects(),
        [{"target": "DOMAIN", "algorithm": "assign", "value": "DM"}],
        lambda df: df["DOMAIN"].to_list() == ["DM", "DM"],
    ),
    Case(
        "condition_add",
        lambda: _subjects(),
        [
            {
                "target": "AGEGRP",
                "algorithm": "condition_add",
                "condition": 'pl.col("AGE") > 64',
                "then_value": "ELDERLY",
            }
        ],
        lambda df: df["AGEGRP"].to_list() == ["ELDERLY", None],
    ),
    Case(
        "case_when",
        lambda: _subjects(),
        [
            {
                "target": "AGEGR1",
                "algorithm": "case_when",
                "when": [{"condition": 'pl.col("AGE") > 64', "value": ">=65"}],
                "else": "<65",
            }
        ],
        lambda df: df["AGEGR1"].to_list() == [">=65", "<65"],
    ),
    Case(
        "ae_aerel",
        lambda: pl.from_repr("""\
┌─────────────────┐
│ ae_relationship │
│ ---             │
│ str             │
╞═════════════════╡
│ related         │
└─────────────────┘
"""),
        [
            {
                "target": "AEREL",
                "algorithm": "ae_aerel",
                "aerel_map": {"related": "RELATED"},
            }
        ],
        lambda df: df["AEREL"].to_list() == ["RELATED"],
    ),
    Case(
        "merge",
        lambda: _subjects(),
        [{"target": "EXTRA", "algorithm": "merge", "dataset": "SUPP", "on": "USUBJID"}],
        lambda df: df["EXTRA"].to_list() == ["x", "y"],
        pins={
            "SUPP": lambda: pl.from_repr("""\
┌─────────┬───────┐
│ USUBJID ┆ EXTRA │
│ ---     ┆ ---   │
│ str     ┆ str   │
╞═════════╪═══════╡
│ S1      ┆ x     │
│ S2      ┆ y     │
└─────────┴───────┘
""")
        },
    ),
    Case(
        "group_by",
        lambda: pl.from_repr("""\
┌─────────┬─────┐
│ USUBJID ┆ val │
│ ---     ┆ --- │
│ str     ┆ i64 │
╞═════════╪═════╡
│ S1      ┆ 1   │
│ S1      ┆ 5   │
│ S2      ┆ 3   │
└─────────┴─────┘
"""),
        [
            {
                "target": "VAL",
                "algorithm": "group_by",
                "by": ["USUBJID"],
                "agg": ["pl.col('val').max()"],
            }
        ],
        lambda df: df.height == 2,
    ),
    Case(
        "notsubmitted",
        lambda: pl.from_repr("""\
┌─────────┐
│ scratch │
│ ---     │
│ str     │
╞═════════╡
│ a       │
│ b       │
└─────────┘
"""),
        [{"target": "scratch", "algorithm": "notsubmitted"}],
        lambda df: df["scratch"].to_list() == [None, None],
    ),
    Case(
        "multiple_responses",
        lambda: pl.from_repr("""\
┌─────────┬────────────┐
│ USUBJID ┆ ae_terms   │
│ ---     ┆ ---        │
│ str     ┆ str        │
╞═════════╪════════════╡
│ S1      ┆ fever|rash │
└─────────┴────────────┘
"""),
        [
            {
                "target": "AETERM",
                "algorithm": "multiple_responses",
                "source": "ae_terms",
                "delimiter": "|",
            }
        ],
        lambda df: sorted(df["AETERM"].to_list()) == ["fever", "rash"],
    ),
    Case(
        "seq",
        lambda: pl.from_repr("""\
┌─────────┐
│ USUBJID │
│ ---     │
│ str     │
╞═════════╡
│ S1      │
│ S1      │
│ S2      │
└─────────┘
"""),
        [
            {
                "target": "AESEQ",
                "algorithm": "seq",
                "by": ["USUBJID"],
                "order_by": ["USUBJID"],
            }
        ],
        lambda df: df["AESEQ"].to_list() == [1, 2, 1],
    ),
    Case(
        "nsv",
        lambda: pl.from_repr("""\
┌─────────┬─────────────┐
│ USUBJID ┆ safety_flag │
│ ---     ┆ ---         │
│ str     ┆ str         │
╞═════════╪═════════════╡
│ S1      ┆ Y           │
└─────────┴─────────────┘
"""),
        [
            {
                "target": "SAFETY",
                "algorithm": "nsv",
                "source": "safety_flag",
                "label": "Safety Population Flag",
            }
        ],
        lambda df: df["SAFETY"].to_list() == ["Y"],
    ),
    Case(
        "duration",
        lambda: pl.from_repr("""\
┌────────────┬────────────┐
│ AESTDTC    ┆ AEENDTC    │
│ ---        ┆ ---        │
│ str        ┆ str        │
╞════════════╪════════════╡
│ 2024-01-01 ┆ 2024-01-05 │
└────────────┴────────────┘
"""),
        [
            {
                "target": "AEDUR",
                "algorithm": "duration",
                "start": "AESTDTC",
                "end": "AEENDTC",
            }
        ],
        lambda df: df["AEDUR"].to_list() == [5],
    ),
    Case(
        "derivation",
        lambda: _subjects(),
        [{"target": "SPEC_RT_SDTM", "algorithm": "derivation", "callable": "SPEC_RT_SDTM"}],
        lambda df: df["SPEC_RT_SDTM"].to_list() == ["70", "50"],
        setup=_register_sdtm_callable,
    ),
]


def _vs_frame() -> pl.DataFrame:
    return pl.from_repr("""\
┌─────────┬─────────┬──────────┬──────┐
│ USUBJID ┆ PARAMCD ┆ VISITNUM ┆ AVAL │
│ ---     ┆ ---     ┆ ---      ┆ ---  │
│ str     ┆ str     ┆ i64      ┆ f64  │
╞═════════╪═════════╪══════════╪══════╡
│ S1      ┆ SYSBP   ┆ 1        ┆ 120  │
│ S1      ┆ SYSBP   ┆ 2        ┆ 130  │
│ S2      ┆ SYSBP   ┆ 1        ┆ 110  │
└─────────┴─────────┴──────────┴──────┘
""")


ADAM_CASES: list[Case] = [
    Case(
        "assign",
        lambda: pl.from_repr("""\
┌────────────┐
│ subject_id │
│ ---        │
│ str        │
╞════════════╡
│ A          │
└────────────┘
"""),
        [{"target": "USUBJID", "algorithm": "assign", "source": "subject_id"}],
        lambda df: df["USUBJID"].to_list() == ["A"],
    ),
    Case(
        "derivation",
        lambda: pl.from_repr("""\
┌──────────┐
│ vs_value │
│ ---      │
│ f64      │
╞══════════╡
│ 2.0      │
└──────────┘
"""),
        [{"target": "AVAL", "algorithm": "derivation", "expression": "pl.col('vs_value') * 2"}],
        lambda df: df["AVAL"].to_list() == [4.0],
    ),
    Case(
        "assign",
        lambda: _subjects(),
        [{"target": "STUDYID", "algorithm": "assign", "value": "S01"}],
        lambda df: df["STUDYID"].to_list() == ["S01", "S01"],
    ),
    Case(
        "recode",
        lambda: pl.from_repr("""\
┌─────┐
│ sex │
│ --- │
│ str │
╞═════╡
│ M   │
│ F   │
└─────┘
"""),
        [
            {
                "target": "SEXN",
                "algorithm": "recode",
                "source": "sex",
                "recode_map": {"M": "Male", "F": "Female"},
            }
        ],
        lambda df: df["SEXN"].to_list() == ["Male", "Female"],
    ),
    Case(
        "assign",
        lambda: pl.from_repr("""\
┌────────────┐
│ vsdtc      │
│ ---        │
│ str        │
╞════════════╡
│ 2024-01-01 │
└────────────┘
"""),
        [{"target": "ADTC", "algorithm": "assign", "source": "vsdtc"}],
        lambda df: df["ADTC"].to_list() == ["2024-01-01"],
    ),
    Case(
        "case_when",
        lambda: _subjects(),
        [
            {
                "target": "AGEGR1",
                "algorithm": "case_when",
                "when": [{"condition": 'pl.col("AGE") < 65', "value": "<65"}],
                "else": ">=65",
            }
        ],
        lambda df: df["AGEGR1"].to_list() == [">=65", "<65"],
    ),
    Case(
        "merge",
        lambda: _subjects(),
        [
            {
                "target": "TRTSDT",
                "algorithm": "merge",
                "dataset": "ADSL",
                "on": "USUBJID",
            }
        ],
        lambda df: "TRTSDT" in df.columns,
        pins={
            "ADSL": lambda: pl.from_repr("""\
┌─────────┬────────────┐
│ USUBJID ┆ TRTSDT     │
│ ---     ┆ ---        │
│ str     ┆ date       │
╞═════════╪════════════╡
│ S1      ┆ 2024-01-01 │
│ S2      ┆ 2024-01-02 │
└─────────┴────────────┘
""")
        },
    ),
    Case(
        "whereclauses",
        lambda: _subjects(),
        [{"target": "AGE", "algorithm": "whereclauses", "where": 'pl.col("AGE") > 60'}],
        lambda df: df.height == 1,
    ),
    Case(
        "duration",
        lambda: pl.from_repr("""\
┌────────────┬────────────┐
│ ADT        ┆ TRTSDT     │
│ ---        ┆ ---        │
│ date       ┆ date       │
╞════════════╪════════════╡
│ 2024-01-10 ┆ 2024-01-01 │
└────────────┴────────────┘
"""),
        [
            {
                "target": "ADY",
                "algorithm": "duration",
                "end": "ADT",
                "start": "TRTSDT",
            }
        ],
        lambda df: df["ADY"].to_list() == [10],
    ),
    Case(
        "baseline",
        lambda: _vs_frame().with_columns(
            pl.when(pl.col("VISITNUM") == 1).then(pl.lit("Y")).alias("ABLFL")
        ),
        [
            {
                "target": "BASE",
                "algorithm": "baseline",
                "by": ["USUBJID", "PARAMCD"],
            }
        ],
        lambda df: df.sort("USUBJID", "VISITNUM")["BASE"].to_list() == [120.0, 120.0, 110.0],
    ),
    Case(
        "chg",
        lambda: pl.from_repr("""\
┌──────┬──────┐
│ AVAL ┆ BASE │
│ ---  ┆ ---  │
│ f64  ┆ f64  │
╞══════╪══════╡
│ 130  ┆ 120  │
└──────┴──────┘
"""),
        [{"target": "CHG", "algorithm": "chg"}],
        lambda df: df["CHG"].to_list() == [10.0],
    ),
    Case(
        "pchg",
        lambda: pl.from_repr("""\
┌──────┬──────┐
│ AVAL ┆ BASE │
│ ---  ┆ ---  │
│ f64  ┆ f64  │
╞══════╪══════╡
│ 130  ┆ 100  │
└──────┴──────┘
"""),
        [{"target": "PCHG", "algorithm": "pchg"}],
        lambda df: df["PCHG"].to_list() == [30.0],
    ),
    Case(
        "flag",
        lambda: _vs_frame(),
        [
            {
                "target": "ABLFL",
                "algorithm": "flag",
                "criteria": 'pl.col("VISITNUM") == 1',
            }
        ],
        lambda df: df.sort("USUBJID", "VISITNUM")["ABLFL"].to_list() == ["Y", None, "Y"],
    ),
    Case(
        "bmi",
        lambda: pl.from_repr("""\
┌────────┬────────┐
│ WEIGHT ┆ HEIGHT │
│ ---    ┆ ---    │
│ f64    ┆ f64    │
╞════════╪════════╡
│ 80     ┆ 200    │
└────────┴────────┘
"""),
        [{"target": "BMI", "algorithm": "bmi", "weight": "WEIGHT", "height": "HEIGHT"}],
        lambda df: df["BMI"].to_list() == [20.0],
    ),
    Case(
        "nrind",
        lambda: pl.from_repr("""\
┌──────┬──────────┬──────────┐
│ AVAL ┆ LBSTNRLO ┆ LBSTNRHI │
│ ---  ┆ ---      ┆ ---      │
│ f64  ┆ f64      ┆ f64      │
╞══════╪══════════╪══════════╡
│ 50   ┆ 60       ┆ 140      │
│ 100  ┆ 60       ┆ 140      │
│ 200  ┆ 60       ┆ 140      │
└──────┴──────────┴──────────┘
"""),
        [
            {
                "target": "LBNRIND",
                "algorithm": "nrind",
                "value": "AVAL",
                "low": "LBSTNRLO",
                "high": "LBSTNRHI",
            }
        ],
        lambda df: df["LBNRIND"].to_list() == ["LOW", "NORMAL", "HIGH"],
    ),
    Case(
        "on_treatment",
        lambda: pl.from_repr("""\
┌────────────┬────────────┬────────────┐
│ ADT        ┆ TRTSDT     ┆ TRTEDT     │
│ ---        ┆ ---        ┆ ---        │
│ date       ┆ date       ┆ date       │
╞════════════╪════════════╪════════════╡
│ 2024-01-05 ┆ 2024-01-01 ┆ 2024-02-01 │
│ 2024-03-01 ┆ 2024-01-01 ┆ 2024-02-01 │
└────────────┴────────────┴────────────┘
"""),
        [
            {
                "target": "ONTRTFL",
                "algorithm": "on_treatment",
                "adt": "ADT",
                "trtsdt": "TRTSDT",
                "trtedt": "TRTEDT",
            }
        ],
        lambda df: df["ONTRTFL"].to_list() == ["Y", None],
    ),
    Case(
        "shift",
        lambda: pl.from_repr("""\
┌────────┬────────┐
│ BNRIND ┆ ANRIND │
│ ---    ┆ ---    │
│ str    ┆ str    │
╞════════╪════════╡
│ NORMAL ┆ HIGH   │
└────────┴────────┘
"""),
        [
            {
                "target": "SHIFT1",
                "algorithm": "shift",
                "baseline_cat": "BNRIND",
                "post_cat": "ANRIND",
            }
        ],
        lambda df: df["SHIFT1"].to_list() == ["NORMAL to HIGH"],
    ),
    Case(
        "seq",
        lambda: pl.from_repr("""\
┌─────────┐
│ USUBJID │
│ ---     │
│ str     │
╞═════════╡
│ S1      │
│ S1      │
└─────────┘
"""),
        [{"target": "ASEQ", "algorithm": "seq", "by": ["USUBJID"]}],
        lambda df: df["ASEQ"].to_list() == [1, 2],
    ),
    Case(
        "bsa",
        lambda: pl.from_repr("""\
┌────────┬────────┐
│ WEIGHT ┆ HEIGHT │
│ ---    ┆ ---    │
│ f64    ┆ f64    │
╞════════╪════════╡
│ 80     ┆ 180    │
└────────┴────────┘
"""),
        [{"target": "BSA", "algorithm": "bsa", "weight": "WEIGHT", "height": "HEIGHT"}],
        lambda df: 1.5 < df["BSA"][0] < 2.5,
    ),
    Case(
        "map",
        lambda: pl.from_repr("""\
┌───────┬───────┐
│ SYSBP ┆ DIABP │
│ ---   ┆ ---   │
│ f64   ┆ f64   │
╞═══════╪═══════╡
│ 120   ┆ 80    │
└───────┴───────┘
"""),
        [{"target": "MAP", "algorithm": "map"}],
        lambda df: 90 < df["MAP"][0] < 96,
    ),
    Case(
        "qtc",
        lambda: pl.from_repr("""\
┌─────┬──────┐
│ QT  ┆ RR   │
│ --- ┆ ---  │
│ f64 ┆ f64  │
╞═════╪══════╡
│ 400 ┆ 1000 │
└─────┴──────┘
"""),
        [{"target": "QTCF", "algorithm": "qtc"}],
        lambda df: df["QTCF"][0] == 400.0,
    ),
    Case(
        "atoxgr",
        lambda: pl.from_repr("""\
┌─────────┬─────────┬──────┬───────┬───────┐
│ USUBJID ┆ PARAMCD ┆ AVAL ┆ ANRLO ┆ AVALU │
│ ---     ┆ ---     ┆ ---  ┆ ---   ┆ ---   │
│ str     ┆ str     ┆ f64  ┆ f64   ┆ str   │
╞═════════╪═════════╪══════╪═══════╪═══════╡
│ S1      ┆ Anemia  ┆ 75   ┆ 140   ┆ g/L   │
│ S2      ┆ Anemia  ┆ 150  ┆ 140   ┆ g/L   │
└─────────┴─────────┴──────┴───────┴───────┘
"""),
        [
            {
                "target": "ATOXGRL",
                "algorithm": "atoxgr",
                "direction": "L",
                "term_var": "PARAMCD",
                "unit_var": "AVALU",
            }
        ],
        lambda df: df.sort("USUBJID")["ATOXGRL"].to_list() == ["3", "0"],
    ),
    Case(
        "combine_grades",
        lambda: pl.from_repr("""\
┌─────────┬─────────┬──────────┬──────────┐
│ ATOXGRL ┆ ATOXGRH ┆ ATOXDSCL ┆ ATOXDSCH │
│ ---     ┆ ---     ┆ ---      ┆ ---      │
│ str     ┆ str     ┆ str      ┆ str      │
╞═════════╪═════════╪══════════╪══════════╡
│ 3       ┆ null    ┆ Anemia   ┆ null     │
└─────────┴─────────┴──────────┴──────────┘
"""),
        [{"target": "ATOXGR", "algorithm": "combine_grades"}],
        lambda df: df["ATOXGR"].to_list() == ["-3"],
    ),
    Case(
        "date",
        lambda: pl.from_repr("""\
┌────────────┐
│ vsdtc      │
│ ---        │
│ str        │
╞════════════╡
│ 2024-01-02 │
└────────────┘
"""),
        [{"target": "ADT", "algorithm": "date", "source": "vsdtc"}],
        lambda df: df["ADT"].to_list() == [date(2024, 1, 2)],
    ),
    Case(
        "duration",
        lambda: pl.from_repr("""\
┌────────────┬────────────┐
│ TRTSDT     ┆ TRTEDT     │
│ ---        ┆ ---        │
│ date       ┆ date       │
╞════════════╪════════════╡
│ 2024-01-01 ┆ 2024-01-10 │
└────────────┴────────────┘
"""),
        [
            {
                "target": "TRTDURD",
                "algorithm": "duration",
                "start": "TRTSDT",
                "end": "TRTEDT",
            }
        ],
        lambda df: df["TRTDURD"].to_list() == [10],
    ),
    Case(
        "pick",
        lambda: pl.from_repr("""\
┌─────────┬────────────┐
│ USUBJID ┆ DTHDT      │
│ ---     ┆ ---        │
│ str     ┆ date       │
╞═════════╪════════════╡
│ S1      ┆ 2024-01-01 │
│ S2      ┆ null       │
└─────────┴────────────┘
"""),
        [
            {
                "target": "LSTALVDT",
                "algorithm": "pick",
                "events": [
                    {
                        "when": 'pl.col("DTHDT").is_not_null()',
                        "set": {"LSTALVDT": "DTHDT"},
                    }
                ],
            }
        ],
        lambda df: df.sort("USUBJID")["LSTALVDT"].to_list() == [date(2024, 1, 1), None],
    ),
    Case(
        "first_date",
        lambda: _subjects(),
        [
            {
                "target": "TRTSDT",
                "algorithm": "first_date",
                "from_dataset": "EX",
                "date_col": "EXSTDTC",
            }
        ],
        lambda df: df.sort("USUBJID")["TRTSDT"].to_list() == [date(2024, 1, 1), date(2024, 1, 3)],
        pins={
            "EX": lambda: pl.from_repr("""\
┌─────────┬────────────┐
│ USUBJID ┆ EXSTDTC    │
│ ---     ┆ ---        │
│ str     ┆ str        │
╞═════════╪════════════╡
│ S1      ┆ 2024-01-01 │
│ S1      ┆ 2024-01-05 │
│ S2      ┆ 2024-01-03 │
└─────────┴────────────┘
""")
        },
    ),
    Case(
        "last_date",
        lambda: _subjects(),
        [
            {
                "target": "TRTEDT",
                "algorithm": "last_date",
                "from_dataset": "EX",
                "date_col": "EXSTDTC",
            }
        ],
        lambda df: df.sort("USUBJID")["TRTEDT"].to_list() == [date(2024, 1, 5), date(2024, 1, 3)],
        pins={
            "EX": lambda: pl.from_repr("""\
┌─────────┬────────────┐
│ USUBJID ┆ EXSTDTC    │
│ ---     ┆ ---        │
│ str     ┆ str        │
╞═════════╪════════════╡
│ S1      ┆ 2024-01-01 │
│ S1      ┆ 2024-01-05 │
│ S2      ┆ 2024-01-03 │
└─────────┴────────────┘
""")
        },
    ),
    Case(
        "count_events",
        lambda: _subjects(),
        [
            {
                "target": "NUMAE",
                "algorithm": "count_events",
                "from_dataset": "AE",
                "where": 'pl.col("AESER") == "Y"',
            }
        ],
        lambda df: df.sort("USUBJID")["NUMAE"].to_list() == [1, 0],
        pins={
            "AE": lambda: pl.from_repr("""\
┌─────────┬───────┐
│ USUBJID ┆ AESER │
│ ---     ┆ ---   │
│ str     ┆ str   │
╞═════════╪═══════╡
│ S1      ┆ Y     │
│ S1      ┆ N     │
│ S2      ┆ N     │
└─────────┴───────┘
""")
        },
    ),
    Case(
        "occds.treatment_emergent",
        lambda: pl.from_repr("""\
┌─────────┬────────────┬────────────┬────────────┬────────────┐
│ USUBJID ┆ ASTDT      ┆ AENDT      ┆ TRTSDT     ┆ TRTEDT     │
│ ---     ┆ ---        ┆ ---        ┆ ---        ┆ ---        │
│ str     ┆ date       ┆ date       ┆ date       ┆ date       │
╞═════════╪════════════╪════════════╪════════════╪════════════╡
│ S1      ┆ 2024-01-05 ┆ 2024-01-06 ┆ 2024-01-01 ┆ 2024-01-31 │
│ S2      ┆ 2023-12-01 ┆ 2023-12-02 ┆ 2024-01-01 ┆ 2024-01-31 │
└─────────┴────────────┴────────────┴────────────┴────────────┘
"""),
        [
            {
                "target": "TRTEMFL",
                "algorithm": "occds.treatment_emergent",
                "start_date": "ASTDT",
                "end_date": "AENDT",
                "trtsdt": "TRTSDT",
                "trtedt": "TRTEDT",
                "end_window": 0,
            }
        ],
        lambda df: df.sort("USUBJID")["TRTEMFL"].to_list() == ["Y", None],
    ),
    Case(
        "derivation",
        lambda: _subjects(),
        [{"target": "SPEC_RT_ADAM", "algorithm": "derivation", "callable": "SPEC_RT_ADAM"}],
        lambda df: df["SPEC_RT_ADAM"].to_list() == ["70", "50"],
        setup=_register_adam_callable,
    ),
]


#: One small frame per sub-namespace (issue #90).
_SUB_FRAMES: dict[str, str] = {
    "adsl": """
┌────────────┬────────────┬─────┬────────┐
│ BRTHDT     ┆ TRTSDT     ┆ AGE ┆ AGEU   │
│ ---        ┆ ---        ┆ --- ┆ ---    │
│ date       ┆ date       ┆ i64 ┆ str    │
╞════════════╪════════════╪═════╪════════╡
│ 1956-06-01 ┆ 2021-05-31 ┆ 7   ┆ MONTHS │
│ 1956-06-01 ┆ 2021-06-01 ┆ 40  ┆ YEARS  │
└────────────┴────────────┴─────┴────────┘
""",
    "metabolic": """
┌───────┬───────┬───────┬──────┬──────┬─────┐
│ WAIST ┆ HIP   ┆ HGT   ┆ BMI  ┆ AGE  ┆ SEX │
│ ---   ┆ ---   ┆ ---   ┆ ---  ┆ ---  ┆ --- │
│ f64   ┆ f64   ┆ f64   ┆ f64  ┆ f64  ┆ str │
╞═══════╪═══════╪═══════╪══════╪══════╪═════╡
│ 102.0 ┆ 100.0 ┆ 170.0 ┆ 25.0 ┆ 40.0 ┆ M   │
│ 87.0  ┆ 0.0   ┆ 174.0 ┆ 31.0 ┆ 10.0 ┆ F   │
└───────┴───────┴───────┴──────┴──────┴─────┘
""",
    "neuro": """
┌──────┬──────┬──────┬─────┬─────┬─────┬─────┬─────┬──────┐
│ SUVR ┆ MMSE ┆ MOCA ┆ B1  ┆ B2  ┆ B3  ┆ B4  ┆ B5  ┆ B6   │
│ ---  ┆ ---  ┆ ---  ┆ --- ┆ --- ┆ --- ┆ --- ┆ --- ┆ ---  │
│ f64  ┆ i64  ┆ i64  ┆ f64 ┆ f64 ┆ f64 ┆ f64 ┆ f64 ┆ f64  │
╞══════╪══════╪══════╪═════╪═════╪═════╪═════╪═════╪══════╡
│ 1.0  ┆ 24   ┆ 25   ┆ 0.5 ┆ 1.0 ┆ 0.5 ┆ 0.0 ┆ 1.0 ┆ 2.0  │
│ 0.0  ┆ 9    ┆ 17   ┆ 0.5 ┆ 1.0 ┆ 0.5 ┆ 0.0 ┆ 1.0 ┆ null │
└──────┴──────┴──────┴─────┴─────┴─────┴─────┴─────┴──────┘
""",
    "occds": """
┌────────────┬────────────┬────────────┬──────────────────────────────────┐
│ ASTDT      ┆ AENDT      ┆ TRTSDT     ┆ AEOUT                            │
│ ---        ┆ ---        ┆ ---        ┆ ---                              │
│ date       ┆ date       ┆ date       ┆ str                              │
╞════════════╪════════════╪════════════╪══════════════════════════════════╡
│ 2024-01-05 ┆ 2024-01-06 ┆ 2024-01-01 ┆ RECOVERED/RESOLVED WITH SEQUELAE │
│ 2024-01-05 ┆ null       ┆ 2024-01-01 ┆ FATAL                            │
└────────────┴────────────┴────────────┴──────────────────────────────────┘
""",
    "onco": """
┌─────────┬───────┬────────────┬────────────┐
│ USUBJID ┆ AVALC ┆ ADT        ┆ RANDDT     │
│ ---     ┆ ---   ┆ ---        ┆ ---        │
│ str     ┆ str   ┆ date       ┆ date       │
╞═════════╪═══════╪════════════╪════════════╡
│ S1      ┆ PR    ┆ 2024-02-01 ┆ 2024-01-01 │
│ S1      ┆ PR    ┆ 2024-03-05 ┆ 2024-01-01 │
│ S1      ┆ PD    ┆ 2024-05-01 ┆ 2024-01-01 │
│ S2      ┆ SD    ┆ 2024-01-10 ┆ 2024-01-01 │
└─────────┴───────┴────────────┴────────────┘
""",
    "ophtha": """
┌───────┬────────┬───────┬───────┬───────┬──────────┐
│ ETDRS ┆ LOGMAR ┆ FOCID ┆ AELOC ┆ AELAT ┆ STUDYEYE │
│ ---   ┆ ---    ┆ ---   ┆ ---   ┆ ---   ┆ ---      │
│ f64   ┆ f64    ┆ str   ┆ str   ┆ str   ┆ str      │
╞═══════╪════════╪═══════╪═══════╪═══════╪══════════╡
│ 85.0  ┆ 1.6    ┆ OS    ┆ EYE   ┆ LEFT  ┆ LEFT     │
│ 60.0  ┆ 0.0    ┆ OU    ┆ EYE   ┆ RIGHT ┆ LEFT     │
└───────┴────────┴───────┴───────┴───────┴──────────┘
""",
    "peds": """
┌────────────┬────────────┬──────┬──────┬──────┬──────┬─────┐
│ BRTHDT     ┆ ADT        ┆ AGED ┆ GEST ┆ AGEM ┆ BMI  ┆ SEX │
│ ---        ┆ ---        ┆ ---  ┆ ---  ┆ ---  ┆ ---  ┆ --- │
│ date       ┆ date       ┆ i64  ┆ f64  ┆ i64  ┆ f64  ┆ str │
╞════════════╪════════════╪══════╪══════╪══════╪══════╪═════╡
│ 2021-03-01 ┆ 2023-03-01 ┆ 700  ┆ 36.0 ┆ 24   ┆ 10.0 ┆ M   │
│ 2021-03-31 ┆ 2023-04-30 ┆ 700  ┆ 40.0 ┆ 24   ┆ 40.0 ┆ F   │
└────────────┴────────────┴──────┴──────┴──────┴──────┴─────┘
""",
    "pk": """
┌──────────┬──────────┬────────┬──────┬──────┬──────┬───────┐
│ PCSTRESN ┆ PCSTRESC ┆ PCLLOQ ┆ TPT  ┆ EVID ┆ DOSE ┆ DTYPE │
│ ---      ┆ ---      ┆ ---    ┆ ---  ┆ ---  ┆ ---  ┆ ---   │
│ f64      ┆ str      ┆ f64    ┆ f64  ┆ i64  ┆ f64  ┆ str   │
╞══════════╪══════════╪════════╪══════╪══════╪══════╪═══════╡
│ 0.05     ┆ 0.05     ┆ 0.1    ┆ -0.5 ┆ 1    ┆ 2.0  ┆ null  │
│ null     ┆ <0.1     ┆ 0.1    ┆ 0.0  ┆ 0    ┆ 0.0  ┆ COPY  │
│ 4.0      ┆ 4        ┆ 0.1    ┆ 2.0  ┆ 2    ┆ 2.0  ┆ null  │
└──────────┴──────────┴────────┴──────┴──────┴──────┴───────┘
""",
    "tte": """
┌─────────┬────────────┬────────────┐
│ USUBJID ┆ STARTDT    ┆ ADT        │
│ ---     ┆ ---        ┆ ---        │
│ str     ┆ date       ┆ date       │
╞═════════╪════════════╪════════════╡
│ S1      ┆ 2024-01-01 ┆ 2024-01-07 │
│ S2      ┆ 2024-01-01 ┆ 2024-01-14 │
└─────────┴────────────┴────────────┘
""",
    "vaccine": """
┌─────────┬──────┬──────┬──────┬──────┬──────────┬─────────┬────────┬────────┐
│ USUBJID ┆ SIZE ┆ TEMP ┆ AVAL ┆ BASE ┆ ISSTRESN ┆ ISORRES ┆ ISLLOQ ┆ ISULOQ │
│ ---     ┆ ---  ┆ ---  ┆ ---  ┆ ---  ┆ ---      ┆ ---     ┆ ---    ┆ ---    │
│ str     ┆ f64  ┆ f64  ┆ f64  ┆ f64  ┆ f64      ┆ str     ┆ f64    ┆ f64    │
╞═════════╪══════╪══════╪══════╪══════╪══════════╪═════════╪════════╪════════╡
│ V1      ┆ 3.0  ┆ 38.0 ┆ 40.0 ┆ 5.0  ┆ 5.0      ┆ 5       ┆ 10.0   ┆ 100.0  │
│ V1      ┆ 1.0  ┆ 37.9 ┆ 9.0  ┆ 3.0  ┆ null     ┆ <10     ┆ 10.0   ┆ 100.0  │
│ V2      ┆ 1.0  ┆ 40.0 ┆ 80.0 ┆ 10.0 ┆ 200.0    ┆ 200     ┆ 10.0   ┆ 100.0  │
└─────────┴──────┴──────┴──────┴──────┴──────────┴─────────┴────────┴────────┘
""",
}

_BLQ = {"conc_col": "PCSTRESN", "lloq_col": "PCLLOQ"}
_PEDS_DATES = {"birth_date": "BRTHDT", "analysis_date": "ADT"}
_CENTILOID = {"tracer": "18F-Florbetapir", "pipeline": "AVID FBP SUVR PIPELINE"}
_RESPONSE = {"source": "AVALC", "date_col": "ADT"}

#: ``(algorithm, keys of the block, expected column)``, worked out by hand from the rule.
_SUB_BLOCKS: list[tuple[str, dict, list]] = [
    ("adsl.age_from_dates", {}, [64, 65]),
    ("adsl.age_years", {"round_digits": 2}, [0.58, 40.0]),
    ("metabolic.bmi_category_adult", {"bmi_col": "BMI"}, ["Overweight", "Obese"]),
    (
        "metabolic.body_fat_pct",
        {"bmi_col": "BMI", "age_col": "AGE", "sex_col": "SEX", "round_digits": 2},
        [23.0, 41.21],
    ),
    ("metabolic.visceral_fat_flag", {"waist_col": "WAIST", "sex_col": "SEX"}, ["Y", None]),
    (
        "metabolic.waist_height_ratio",
        {"waist_col": "WAIST", "height_col": "HGT", "round_digits": 2},
        [0.6, 0.5],
    ),
    (
        "metabolic.waist_hip_ratio",
        {"waist_col": "WAIST", "hip_col": "HIP", "round_digits": 2},
        [1.02, None],
    ),
    ("neuro.cdrsob_total", {"domain_cols": ["B1", "B2", "B3", "B4", "B5", "B6"]}, [5.0, None]),
    ("neuro.centiloid", {"suvr_col": "SUVR", **_CENTILOID, "round_digits": 2}, [5.81, None]),
    ("neuro.mmse_category", {"score_col": "MMSE"}, ["Normal", "Severe"]),
    ("neuro.moca_category", {"score_col": "MOCA"}, ["MCI", "Impaired"]),
    (
        "neuro.panss_total",
        {"positive_col": "MMSE", "negative_col": "MOCA", "general_col": "B1"},
        [49.5, 26.5],
    ),
    (
        "occds.onset_recovery",
        {
            "start_date": "ASTDT",
            "ref_date": "TRTSDT",
            "outcome_col": "AEOUT",
            "sequelae_recovered": True,
        },
        ["Y", "N"],
    ),
    ("onco.aval_resp", {"source": "AVALC"}, [2.0, 2.0, 5.0, 3.0]),
    (
        "onco.best_overall_response",
        {**_RESPONSE, "reference_date": "RANDDT", "min_sd_days": 42},
        ["PR", "PR", "PR", "NE"],
    ),
    ("onco.confirmed_response_flag", _RESPONSE, ["Y", None, None, None]),
    ("onco.tumor_response_flag", {"source": "AVALC"}, ["Y", "Y", None, None]),
    ("ophtha.affected_eye", {"loc_col": "AELOC", "lat_col": "AELAT"}, ["Study Eye", "Fellow Eye"]),
    ("ophtha.bcva_criterion", {"value_col": "ETDRS", "threshold": 70.0}, ["Y", None]),
    ("ophtha.etdrs_to_logmar", {"source": "ETDRS", "round_digits": 2}, [0.0, 0.5]),
    ("ophtha.logmar_to_etdrs", {"source": "LOGMAR"}, [5.0, 85.0]),
    ("ophtha.study_eye", {"source": "FOCID"}, ["LEFT", "BILATERAL"]),
    ("peds.age_days", _PEDS_DATES, [730, 760]),
    ("peds.age_months", _PEDS_DATES, [24, 24]),
    ("peds.age_years", _PEDS_DATES, [2, 2]),
    (
        "peds.bmi_percentile_category",
        {"bmi_col": "BMI", "age_months_col": "AGEM", "sex_col": "SEX", "reference": "CDC2000"},
        ["Underweight", "Obesity"],
    ),
    (
        "peds.corrected_age",
        {"age_days_col": "AGED", "gestational_weeks_col": "GEST", "round_digits": 2},
        [1.84, 1.92],
    ),
    ("peds.prematurity_flag", {"gestational_weeks_col": "GEST"}, ["Y", None]),
    ("pk.amt", {"dose_col": "DOSE"}, [2.0, None, None]),
    ("pk.anl_flag", {"exclude_dtype": True}, ["Y", None, "Y"]),
    ("pk.avalcat", _BLQ, ["BLQ", "BLQ", "4"]),
    ("pk.blq_flag", _BLQ, ["Y", "Y", None]),
    ("pk.blq_impute", _BLQ, [0.05, 0.05, 4.0]),
    ("pk.blqfn", {**_BLQ, "text_col": None}, [1, 0, 0]),
    ("pk.cmt", {}, [1, 2, None]),
    ("pk.dose_normalized", {"conc_col": "PCSTRESN", "dose_col": "DOSE"}, [0.025, None, 2.0]),
    ("pk.evid", {}, [0, 0, 0]),
    ("pk.log_conc", {"conc_col": "DOSE", "base": "2"}, [1.0, None, 1.0]),
    ("pk.mdv", {"conc_col": "PCSTRESN", "evid_col": None}, [0, 1, 0]),
    ("pk.mrrlt", {"arrlt_col": "TPT"}, [0.0, 0.0, 2.0]),
    ("pk.nominal_time", {"from_col": "TPT", "output_unit": "min"}, [-30.0, 0.0, 120.0]),
    ("pk.predose_flag", {"time_col": "TPT", "include_zero": True}, ["Y", "Y", None]),
    ("tte.aval", {"unit": "weeks"}, [1.0, 2.0]),
    ("vaccine.aval_adis", {}, [5.0, 5.0, 100.0]),
    (
        "vaccine.event_flag",
        {"aval_col": "SIZE", "cutoff": 2.5, "by": ["USUBJID"], "severity_col": None},
        ["Y", "Y", "N"],
    ),
    ("vaccine.fever_flag", {"temp_col": "TEMP", "inclusive": False}, [None, None, "Y"]),
    (
        "vaccine.seroconversion_flag",
        {"aval_col": "AVAL", "base_col": "BASE", "lloq_col": "ISLLOQ"},
        ["Y", None, "Y"],
    ),
    ("vaccine.seroresponse_flag", {"aval_col": "AVAL", "threshold": 40.0}, ["Y", None, "Y"]),
]


def _sub_frame(algorithm: str) -> pl.DataFrame:
    return pl.from_repr(_SUB_FRAMES[algorithm.partition(".")[0]])


def _sub_target(algorithm: str) -> str:
    return "AVAL" if algorithm == "tte.aval" else "OUT"


ADAM_CASES += [
    Case(
        algorithm,
        lambda algorithm=algorithm: _sub_frame(algorithm),
        [{"target": _sub_target(algorithm), "algorithm": algorithm, **keys}],
        lambda df, algorithm=algorithm, expected=expected: (
            df[_sub_target(algorithm)].to_list() == expected
        ),
    )
    for algorithm, keys, expected in _SUB_BLOCKS
]


@pytest.mark.parametrize(("algorithm", "keys"), [b[:2] for b in _SUB_BLOCKS], ids=lambda v: str(v))
def test_a_sub_namespace_block_is_the_inline_call(algorithm: str, keys: dict) -> None:
    """The block and the inline call give one column, and the lineage gives the block back."""
    frame, target = _sub_frame(algorithm), _sub_target(algorithm)
    sub, verb = algorithm.split(".")
    args = [] if algorithm == "tte.aval" else [target]
    inline = getattr(getattr(frame.adam, sub), verb)(*args, **keys)
    var = spec_registry.parse_variable_spec(
        "adam", {"target": target, "algorithm": algorithm, **keys}
    )
    spec = spec_registry.execute_variable(frame.adam, var)
    assert spec.to_frame()[target].equals(inline.to_frame()[target], null_equal=True)

    node = next(n for n in lineage_of(inline) if n.name == target)
    assert spec_registry.derivation_from_lineage("adam", node)[:2] == (
        "ok",
        {"algorithm": algorithm, **keys},
    )
    text = spec_registry.render_method_text("adam", algorithm, keys, target=target)
    assert text and "None" not in text and "_col" not in text


def test_a_given_none_is_written_as_null(tmp_path) -> None:
    """``max_nr_ne=None`` is no limit; the default of 1 would lose the flag on replay."""
    frame = pl.from_repr("""
┌─────────┬───────┬────────────┐
│ USUBJID ┆ AVALC ┆ ADT        │
│ ---     ┆ ---   ┆ ---        │
│ str     ┆ str   ┆ date       │
╞═════════╪═══════╪════════════╡
│ S1      ┆ PR    ┆ 2024-01-01 │
│ S1      ┆ NE    ┆ 2024-01-10 │
│ S1      ┆ NE    ┆ 2024-01-20 │
│ S1      ┆ PR    ┆ 2024-02-15 │
└─────────┴───────┴────────────┘
""")
    inline = frame.adam.onco.confirmed_response_flag(
        "CRSPFL", source="AVALC", date_col="ADT", max_nr_ne=None
    )
    path = tmp_path / "define.yaml"
    path.write_text(inline.to_spec_yaml(dataset="ADRS"), encoding="utf-8")
    replay = frame.adam.from_spec(path, dataset="ADRS").to_frame()
    assert replay["CRSPFL"].to_list() == ["Y", None, None, None]


def test_a_spec_mixes_verbs_of_several_sub_namespaces(tmp_path) -> None:
    """A dotted block hands the chain back, so chg still runs after it, in the same dataset."""
    path = tmp_path / "spec.yaml"
    path.write_text(
        "dataset: ADLB\n"
        "variables:\n"
        "  - {target: SRSFL, algorithm: vaccine.seroresponse_flag, aval_col: AVAL, threshold: 40}\n"
        "  - {target: LOGC, algorithm: pk.log_conc, conc_col: AVAL, base: '10'}\n"
        "  - {target: CHG, algorithm: chg}\n",
        encoding="utf-8",
    )
    ns = _sub_frame("vaccine.x").adam("ADLB").from_spec(path)
    assert isinstance(ns, AdamNamespace)
    assert ns.to_frame()["CHG"].to_list() == [35.0, 6.0, 70.0]
    assert {node.domain for node in lineage_of(ns)} == {"ADLB"}


def test_tte_aval_writes_aval_and_lists_avalu(tmp_path) -> None:
    """AVALU is a by-product: the frozen spec has one block, on AVAL, and it runs again."""
    frame = _sub_frame("tte.aval")
    inline = frame.adam.tte.aval(unit="weeks")
    text = inline.to_spec_yaml(dataset="ADTTE")
    variables = {v["name"]: v for v in yaml.safe_load(text)["datasets"][0]["variables"]}
    assert variables["AVAL"]["derivation"] == {"algorithm": "tte.aval", "unit": "weeks"}
    assert "derivation" not in variables["AVALU"]
    path = tmp_path / "define.yaml"
    path.write_text(text, encoding="utf-8")
    assert frame.adam.from_spec(path, dataset="ADTTE").to_frame().equals(inline.to_frame())


@pytest.mark.parametrize(
    ("algorithm", "keys", "expected"),
    [
        ("vaccine.fever_flag", {"temp_col": "TEMP"}, "the temperature is 38.0 or higher"),
        (
            "vaccine.fever_flag",
            {"temp_col": "TEMP", "inclusive": False},
            "the temperature is higher than 38.0",
        ),
        (
            "pk.blq_flag",
            {**_BLQ, "text_col": None},
            "is below the limit when the numeric result is lower than PCLLOQ.",
        ),
        (
            "vaccine.seroconversion_flag",
            {"aval_col": "AVAL", "base_col": "BASE", "lloq_col": None},
            "the titer divided by the baseline is 4 or higher",
        ),
        ("neuro.centiloid", {"suvr_col": "SUVR", **_CENTILOID}, "Formula: 183.07 × SUVR - 177.26."),
        ("neuro.centiloid", {"suvr_col": "SUVR", "tracer": "X"}, "are not known"),
        (
            "onco.confirmed_response_flag",
            {**_RESPONSE, "max_nr_sd": 1},
            "At most 1 of them can be SD.",
        ),
    ],
)
def test_method_text_follows_the_value_of_a_key(algorithm: str, keys: dict, expected: str) -> None:
    """The define states the rule that ran, not the default of the verb."""
    text = spec_registry.render_method_text("adam", algorithm, keys, target="OUT")
    assert text is not None and expected in text


def _adam_spec(tmp_path, dataset: str, *variables: str):
    path = tmp_path / "spec.yaml"
    lines = "".join(f"  - {{{v}}}\n" for v in variables)
    path.write_text(f"dataset: {dataset}\nvariables:\n{lines}", encoding="utf-8")
    return path


def test_no_blq_rule_is_stated_as_no_blq_record() -> None:
    """PR 250 review, 1: "Y when no rule applies" was the opposite of the data."""
    keys = {**_BLQ, "text_col": None, "numeric_below_lloq": False}
    for verb, value in {
        "blq_flag": "Missing for all records.",
        "blqfn": "Set to 0 for all records.",
        "blq_impute": "Derived from the numeric result PCSTRESN, with no change.",
        "avalcat": "The numeric result is written as text",
    }.items():
        text = spec_registry.render_method_text("adam", f"pk.{verb}", keys)
        assert text is not None and value in text, verb
        assert "no rule for a result below the limit, so no result is below it" in text, verb


@pytest.mark.filterwarnings("ignore")
def test_the_confirmation_text_states_the_date_rules() -> None:
    """PR 250 review, 2: a CR on the date of a PR, and an assessment with no date."""
    frame = pl.from_repr("""
┌─────────┬───────┬────────────┐
│ USUBJID ┆ AVALC ┆ ADT        │
│ ---     ┆ ---   ┆ ---        │
│ str     ┆ str   ┆ date       │
╞═════════╪═══════╪════════════╡
│ S1      ┆ PR    ┆ 2024-01-01 │
│ S1      ┆ CR    ┆ 2024-01-29 │
│ S1      ┆ PR    ┆ 2024-01-29 │
│ S2      ┆ PR    ┆ 2024-01-01 │
│ S2      ┆ SD    ┆ null       │
│ S2      ┆ PR    ┆ 2024-01-29 │
└─────────┴───────┴────────────┘
""")
    out = frame.adam.onco.confirmed_response_flag("OUT", **_RESPONSE).to_frame()
    assert out["OUT"].to_list() == [None, None, None, "Y", None, None]
    text = spec_registry.render_method_text("adam", "onco.confirmed_response_flag", _RESPONSE)
    assert text is not None
    assert "each PR must be dated before each CR" in text
    assert "Leave out the assessments with no date, and those after the date of the first" in text


def test_a_list_changed_after_the_call_does_not_change_the_spec() -> None:
    """PR 250 review, 3."""
    responses = ["CR", "PR"]
    ns = _sub_frame("onco.x").adam.onco.confirmed_response_flag(
        "OUT", **_RESPONSE, responses=responses
    )
    responses.remove("PR")
    assert lineage_of(ns)[-1].params["responses"] == ["CR", "PR"]


def test_a_required_null_stays_in_the_second_spec_and_the_formal_expression(tmp_path) -> None:
    """PR 250 review, 4: ``lloq_col: null`` is the plain ratio of the SAP."""
    keys = {"aval_col": "AVAL", "base_col": "BASE", "lloq_col": None}
    frame = _sub_frame("vaccine.x")
    ns = frame.adam.vaccine.seroconversion_flag("OUT", **keys)
    for generation in range(2):
        path = tmp_path / f"{generation}.yaml"
        path.write_text(ns.to_spec_yaml(dataset="ADIS"), encoding="utf-8")
        ns = frame.adam.from_spec(path, dataset="ADIS")
        assert "lloq_col: null" in path.read_text()
    call = spec_registry.render_formal_expression(
        "adam", "vaccine.seroconversion_flag", keys, target="OUT"
    )
    assert call is not None and "lloq_col=None" in call


def test_tte_aval_does_not_overwrite_avalu(tmp_path) -> None:
    """PR 250 review, 5: the overwrite guard reads the by-product too."""
    from fleet.core.exceptions import SpecError

    frame = _sub_frame("tte.aval")
    unit = "target: AVALU, algorithm: assign, value: DAYS"
    with pytest.raises(SpecError, match="overwrite the existing column 'AVALU'"):
        frame.adam.from_spec(
            _adam_spec(tmp_path, "ADTTE", unit, "target: AVAL, algorithm: tte.aval, unit: weeks")
        )
    kept = frame.adam.from_spec(
        _adam_spec(tmp_path, "ADTTE", unit, "target: AVAL, algorithm: tte.aval, avalu: false")
    )
    assert kept.to_frame()["AVALU"].to_list() == ["DAYS", "DAYS"]


def test_the_reason_of_join_adsl_does_not_promise_a_warning(tmp_path, recwarn) -> None:
    """PR 250 review, 6: one ADLB record and two ADSL records give two, with no message."""
    from fleet.core.exceptions import DerivationError

    adlb = pl.DataFrame({"USUBJID": ["S1"]})
    adsl = pl.DataFrame({"USUBJID": ["S1", "S1"], "TRT01P": ["A", "B"]})
    ns = adlb.adam.pin("ADSL", adsl)
    spec = _adam_spec(
        tmp_path, "ADLB", "target: TRT01P, algorithm: merge, dataset: ADSL, on: USUBJID"
    )
    assert ns.from_spec(spec).to_frame().height == 2
    assert not recwarn.list
    with pytest.raises(DerivationError):
        ns.join_adsl("TRT01P").to_frame()
    with pytest.raises(DerivationError):
        ns.adsl.from_spec(spec).to_frame()  # the ADSL namespace has the stricter merge

    for verb in ("join_adsl", "merge_adsl", "adsl.merge"):
        entry = spec_registry.inline_only("adam", verb)
        assert entry is not None and entry.alternative == "merge", verb
    for verb in ("join_adsl", "merge_adsl"):
        entry = spec_registry.inline_only("adam", verb)
        assert entry is not None and "only when the subject repeats on both sides" in entry.reason


def test_round_trip_cases_cover_every_algorithm() -> None:
    """A new registry algorithm without a round-trip test fails here."""
    for standard, cases in (("sdtm", SDTM_CASES), ("adam", ADAM_CASES)):
        covered = {c.algorithm for c in cases}
        registered = set(spec_registry.algorithm_names(standard))
        assert covered == registered, (
            f"{standard} round-trip coverage gap: "
            f"untested={sorted(registered - covered)}, "
            f"unknown={sorted(covered - registered)}"
        )


def _run_case(tmp_path, standard: str, case: Case) -> None:
    dataset_key = "domain" if standard == "sdtm" else "dataset"
    spec = {dataset_key: "TESTDS", "variables": case.variables}
    path = tmp_path / "spec.yaml"
    path.write_text(yaml.dump(spec, allow_unicode=True), encoding="utf-8")

    if case.setup is not None:
        case.setup()
    try:
        frame = case.frame()
        ns = getattr(frame, standard)
        for pin_name, pin_frame in case.pins.items():
            ns = ns.pin(pin_name, pin_frame())
        ns = ns.from_spec(path)
        result = ns.to_frame()
        assert case.check(result) is not False, f"check failed for {case.algorithm}:\n{result}"
        # Each verb that adds a column leaves a lineage node for it (#98).
        targets = {t for v in case.variables for t in v.get("targets", [v["target"]])}
        added = (targets & set(result.columns)) - set(frame.columns)
        missing = added - {node.name for node in lineage_of(ns)}
        assert not missing, f"{case.algorithm} records no lineage node for {sorted(missing)}"
    finally:
        if case.setup is not None:
            clear_transforms()


@pytest.mark.parametrize("case", SDTM_CASES, ids=lambda c: c.algorithm)
def test_sdtm_round_trip(tmp_path, case: Case) -> None:
    """Minimal SDTM spec → from_spec → expected column present and sane."""
    _run_case(tmp_path, "sdtm", case)


@pytest.mark.parametrize("case", ADAM_CASES, ids=lambda c: c.algorithm)
def test_adam_round_trip(tmp_path, case: Case) -> None:
    """Minimal ADaM spec → from_spec → expected column present and sane."""
    _run_case(tmp_path, "adam", case)


def test_seq_and_pin_merge_from_yaml(tmp_path) -> None:
    """seq + pin-resolved merge run end-to-end from the simplified single-dataset YAML."""
    raw = pl.from_repr("""
    ┌────────────┬─────┐
    │ subject_id ┆ val │
    │ ---        ┆ --- │
    │ str        ┆ str │
    ╞════════════╪═════╡
    │ 1          ┆ a   │
    │ 2          ┆ b   │
    └────────────┴─────┘
    """)
    supp = pl.from_repr("""
    ┌─────────┬───────┐
    │ USUBJID ┆ EXTRA │
    │ ---     ┆ ---   │
    │ str     ┆ str   │
    ╞═════════╪═══════╡
    │ 1       ┆ x     │
    │ 2       ┆ y     │
    └─────────┴───────┘
    """)
    spec = tmp_path / "ae.yaml"
    spec.write_text(
        "domain: AE\n"
        "variables:\n"
        "  - target: USUBJID\n"
        "    algorithm: assign\n"
        "    source: subject_id\n"
        "  - target: AESEQ\n"
        "    algorithm: seq\n"
        "    by: [USUBJID]\n"
        "    order_by: [USUBJID]\n"
        "  - target: EXTRA\n"
        "    algorithm: merge\n"
        "    dataset: SUPP\n"
        "    on: USUBJID\n"
    )
    out = raw.sdtm.pin("SUPP", supp, join_on="USUBJID").from_spec(spec, dataset="AE").to_frame()
    assert {"AESEQ", "EXTRA"} <= set(out.columns)


def test_type_checking_only_names_do_not_erase_the_yaml_type() -> None:
    """``expression`` is typed through ``Callable`` imported under TYPE_CHECKING: still a string."""
    (field,) = [
        f
        for f in spec_registry.get_algorithm("adam", "derivation").params
        if f.name == "expression"
    ]
    assert field.annotation == (str | None)
    with pytest.raises(Exception, match="expression"):
        spec_registry.parse_variable_spec(
            "adam", {"target": "AVAL", "algorithm": "derivation", "expression": 42}
        )
