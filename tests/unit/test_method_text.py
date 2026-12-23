"""The method text of a verb says what the verb does, and stays so (ADR-0081).

The text goes into the Define-XML of a submission.  Three checks keep it
next to the code:

1. **Each key counts.**  A column key is named in the text.  For another key,
   ``_VARIANTS`` gives a value that changes the result: the text must change
   too.  A new keyword of a verb fails until it has a variant.
2. **Each change is read.**  ``goldens/method_text.yaml`` holds a fingerprint
   of the verb code next to the accepted texts.
3. **A frozen spec replays.**  The spec of a run, frozen again, gives the
   same block and the same data.
"""

from __future__ import annotations

import importlib.util
import warnings
from pathlib import Path
from typing import Any, get_args

import polars as pl
import pytest

from fleet.core import spec_registry
from tests.unit.test_spec_parity import (
    _SUB_BLOCKS,
    ADAM_CASES,
    SDTM_CASES,
    _sub_frame,
    _sub_target,
)

SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "gen_method_text.py"

_TRTEMFL = "occds.treatment_emergent"
_BASE: dict[str, dict[str, Any]] = {
    **{algorithm: keys for algorithm, keys, _ in _SUB_BLOCKS},
    _TRTEMFL: {"start_date": "ASTDT", "end_date": "AENDT", "trtsdt": "TRTSDT"},
}

#: Columns that a variant needs besides those of ``_SUB_FRAMES``.
_EXTRA_COLUMNS: dict[str, list[pl.Expr]] = {
    "neuro": [pl.lit(0.25).alias("B7")],
    "occds": [
        pl.lit("2024-01-03").str.to_date().alias("TRTEDT"),
        pl.lit("2023-12-30").str.to_date().alias("EARLY"),
    ],
    "ophtha": [pl.lit(0.123).alias("L3")],
    "peds": [pl.lit(2000).alias("AGED5")],
    "pk": [pl.lit(1.26).alias("C2")],
    "vaccine": [pl.lit(12.34).alias("S2"), pl.Series("SEV", ["N", "N", "MILD"])],
}

#: S1 has two NE and S2 one SD between two PR.
_BETWEEN = pl.from_repr("""
┌─────────┬───────┬────────────┐
│ USUBJID ┆ AVALC ┆ ADT        │
│ ---     ┆ ---   ┆ ---        │
│ str     ┆ str   ┆ date       │
╞═════════╪═══════╪════════════╡
│ S1      ┆ PR    ┆ 2024-01-01 │
│ S1      ┆ NE    ┆ 2024-01-10 │
│ S1      ┆ NE    ┆ 2024-01-12 │
│ S1      ┆ PR    ┆ 2024-02-15 │
│ S2      ┆ PR    ┆ 2024-01-01 │
│ S2      ┆ SD    ┆ 2024-01-10 │
│ S2      ┆ PR    ┆ 2024-02-15 │
│ S3      ┆ CR    ┆ 2024-01-01 │
│ S3      ┆ CR    ┆ 2024-02-15 │
└─────────┴───────┴────────────┘
""")

#: S1 has a response after the first PD, S2 an early SD.
_AFTER_PD = pl.from_repr("""
┌─────────┬───────┬────────────┬────────────┐
│ USUBJID ┆ AVALC ┆ ADT        ┆ RANDDT     │
│ ---     ┆ ---   ┆ ---        ┆ ---        │
│ str     ┆ str   ┆ date       ┆ date       │
╞═════════╪═══════╪════════════╪════════════╡
│ S1      ┆ PD    ┆ 2024-02-01 ┆ 2024-01-01 │
│ S1      ┆ PR    ┆ 2024-03-05 ┆ 2024-01-01 │
│ S2      ┆ SD    ┆ 2024-01-10 ┆ 2024-01-01 │
└─────────┴───────┴────────────┴────────────┘
""")

_FLAG = {"flag_value": "1"}
_BOXES = ["B1", "B2", "B3", "B4", "B5", "B7"]
_DECIMAL = {"unit": "decimal"}
_FBB = {"tracer": "18F-Florbetaben", "pipeline": "AVID FBB SUVR PIPELINE"}
_C2 = {"conc_col": "C2"}
_BLQ_VARIANTS: list[tuple[dict, dict]] = [
    ({"text_col": None}, {}),
    ({"numeric_below_lloq": False}, {}),
    ({"blq_text": "^ND$"}, {}),
    ({"numeric_below_lloq": False, "text_col": None}, {}),
]

#: ``algorithm`` → ``(changed keys, keys of the base block)``.  Each change must
#: change the data, so a variant that proves nothing fails.
_VARIANTS: dict[str, list[tuple[dict, dict]]] = {
    "adsl.age_from_dates": [(_DECIMAL, {}), ({"round_digits": 1}, _DECIMAL)],
    "adsl.age_years": [({"round_digits": 1}, {})],
    "metabolic.bmi_category_adult": [
        ({"labels": {"Low": 26.0, "High": 50.0}}, {}),
        ({"labels": {}}, {}),
    ],
    "metabolic.body_fat_pct": [
        ({"sex_male_value": "X"}, {}),
        ({"sex_female_value": "X"}, {}),
        ({"round_digits": 0}, {}),
    ],
    "metabolic.visceral_fat_flag": [
        ({"sex_male_value": "X"}, {}),
        ({"sex_female_value": "X"}, {"female_threshold": 80.0}),
        ({"male_threshold": 110.0}, {}),
        ({"female_threshold": 80.0}, {}),
        (_FLAG, {}),
    ],
    "metabolic.waist_height_ratio": [({"round_digits": 0}, {})],
    "metabolic.waist_hip_ratio": [({"round_digits": 0}, {})],
    "neuro.cdrsob_total": [
        ({"round_digits": 0}, {"domain_cols": _BOXES}),
        ({"round_digits": None}, {"domain_cols": _BOXES}),
    ],
    "neuro.centiloid": [
        ({"slope": 100.0, "intercept": 1.0}, {}),
        (_FBB, {}),
        ({"round_digits": 0}, {}),
    ],
    "neuro.mmse_category": [
        ({"normal_threshold": 25}, {}),
        ({"mild_threshold": 25}, {"normal_threshold": 27}),
        ({"moderate_threshold": 5}, {}),
    ],
    "neuro.moca_category": [({"normal_threshold": 25}, {}), ({"mci_threshold": 10}, {})],
    _TRTEMFL: [
        ({"trtedt": "TRTEDT", "end_window": 0}, {}),
        ({"offset_days": 10}, {}),
        ({"end_date": None}, {"end_date": "EARLY"}),
    ],
    "occds.onset_recovery": [({"sequelae_recovered": False}, {})],
    "onco.best_overall_response": [
        ({"min_sd_days": 0}, {}),
        ({"by": ["AVALC"]}, {}),
        ({"stop_at_pd": False}, {}),
    ],
    "onco.confirmed_response_flag": [
        ({"confirmation_days": 60}, {}),
        ({"responses": ["CR"]}, {"max_nr_ne": 2}),
        ({"by": ["USUBJID", "ADT"]}, {}),
        (_FLAG, {}),
        ({"max_nr_ne": 2}, {}),
        ({"max_nr_ne": None}, {}),
        ({"max_nr_sd": 1}, {}),
        ({"max_nr_sd": None}, {}),
    ],
    "onco.tumor_response_flag": [
        ({"responses": ["CR", "PR", "SD"]}, {}),
        ({"responses": []}, {}),
        (_FLAG, {}),
    ],
    "ophtha.affected_eye": [({"loc_values": ["LID"]}, {})],
    "ophtha.bcva_criterion": [
        ({"threshold": 50.0}, {}),
        ({"direction": "gt"}, {"threshold": 85.0}),
        ({"direction": "le"}, {}),
        ({"direction": "lt"}, {}),
        (_FLAG, {}),
    ],
    "ophtha.etdrs_to_logmar": [({"round_digits": 0}, {})],
    "ophtha.logmar_to_etdrs": [({"round_digits": 0}, {"source": "L3"})],
    "peds.age_years": [(_DECIMAL, {}), ({"round_digits": 1}, _DECIMAL)],
    "peds.bmi_percentile_category": [
        ({"reference": "WHO2007"}, {}),
        ({"sex_male_value": "X"}, {}),
        ({"sex_female_value": "X"}, {}),
    ],
    "peds.corrected_age": [
        ({"preterm_weeks": 36}, {}),
        ({"term_weeks": 37}, {}),
        ({"max_age_years": 1}, {}),
        ({"max_age_years": None}, {"age_days_col": "AGED5"}),
        ({"round_digits": 1}, {}),
    ],
    "peds.prematurity_flag": [({"threshold": 41}, {}), (_FLAG, {})],
    "pk.anl_flag": [({"exclude_dtype": False}, {})],
    "pk.avalcat": [*_BLQ_VARIANTS, ({"blq_label": "LOW"}, {}), ({"digits": 2}, _C2)],
    "pk.blq_flag": _BLQ_VARIANTS,
    "pk.blq_impute": [
        *[(change, {"method": "zero"}) for change, _ in _BLQ_VARIANTS],
        ({"method": "zero"}, {}),
        ({"method": "lloq"}, {}),
        ({"method": "missing"}, {}),
    ],
    "pk.blqfn": [
        *[(change, {"text_col": "PCSTRESC"}) for change, _ in _BLQ_VARIANTS],
    ],
    "pk.cmt": [({"dose_cmt": 5}, {}), ({"conc_cmt": 7}, {})],
    "pk.evid": [({"conc_indicator": 3}, {}), ({"from_col": "EVID"}, {})],
    "pk.log_conc": [({"base": "10"}, {}), ({"base": "e"}, {})],
    "pk.mdv": [
        ({"evid_col": None}, {"evid_col": "EVID"}),
        ({"conc_col": None}, {"evid_col": "EVID"}),
    ],
    "pk.nominal_time": [({"input_unit": "min"}, {}), ({"output_unit": "d"}, {})],
    "pk.predose_flag": [({"window_hrs": 0.25}, {}), ({"include_zero": False}, {})],
    "tte.aval": [
        ({"unit": "days"}, {}),
        ({"unit": "months"}, {}),
        ({"unit": "years"}, {}),
        ({"add_one": False}, {}),
        ({"avalu": False}, {}),
    ],
    "vaccine.aval_adis": [
        ({"uloq_col": None}, {}),
        ({"orres_col": None}, {}),
        ({"lloq_rule": "lloq"}, {}),
        ({"round_digits": 0}, {"stresn_col": "S2"}),
    ],
    "vaccine.event_flag": [
        ({"cutoff": 0.5}, {}),
        ({"inclusive": False}, {"cutoff": 3.0}),
        ({"by": ["USUBJID", "SIZE"]}, {}),
        ({"severity_col": None}, {"severity_col": "SEV"}),
        ({"severity_values": ["SEVERE"]}, {"severity_col": "SEV"}),
        ({"severity_values": []}, {"severity_col": "SEV"}),
        (_FLAG, {}),
        ({"no_event_value": "0"}, {}),
    ],
    "vaccine.fever_flag": [({"threshold": 41.0}, {}), ({"inclusive": True}, {}), (_FLAG, {})],
    "vaccine.seroconversion_flag": [
        ({"lloq_col": None}, {"fold_rise": 3.0}),
        ({"fold_rise": 9.0}, {}),
        ({"seronegative_fold": 0.5}, {}),
        (_FLAG, {}),
    ],
    "vaccine.seroresponse_flag": [({"threshold": 5.0}, {}), (_FLAG, {})],
}

#: Keys that no variant can show in the text, with the reason.
_EXEMPT: dict[tuple[str, str], str] = {
    ("tte.aval", "avalu"): "it adds AVALU; the text is the method of AVAL",
    ("neuro.centiloid", "ref_region"): "the calibration table holds one region",
}


def _frame(algorithm: str) -> pl.DataFrame:
    if algorithm == "onco.confirmed_response_flag":
        return _BETWEEN
    if algorithm == "onco.best_overall_response":
        return _AFTER_PD
    space = algorithm.partition(".")[0]
    return _sub_frame(algorithm).with_columns(_EXTRA_COLUMNS.get(space, []))


def _run(algorithm: str, block: dict[str, Any]) -> pl.DataFrame:
    var = spec_registry.parse_variable_spec(
        "adam", {"target": _sub_target(algorithm), "algorithm": algorithm, **block}
    )
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        return spec_registry.execute_variable(_frame(algorithm).adam, var).to_frame()


def _text(algorithm: str, block: dict[str, Any]) -> str:
    text = spec_registry.render_method_text("adam", algorithm, block, target=_sub_target(algorithm))
    assert text is not None
    return text


def is_column_key(algorithm: str, field: spec_registry.SpecField) -> bool:
    """Whether the key holds one column name, or a list of them."""
    value = _BASE[algorithm].get(field.name, field.default)
    values = value if isinstance(value, list) else [value]
    named = field.name.endswith("_col") or all(v in _frame(algorithm).columns for v in values)
    return bool(values) and named


def _takes_null(field: spec_registry.SpecField) -> bool:
    """Whether ``null`` in the block is a value of its own, not the default."""
    nullable = field.annotation is None or type(None) in get_args(field.annotation)
    return nullable and (field.required or field.default is not None)


_SUB_ALGORITHMS = [a for a in spec_registry.algorithm_names("adam") if "." in a]


@pytest.mark.parametrize("algorithm", _SUB_ALGORITHMS)
def test_each_key_of_a_verb_is_checked_against_its_text(algorithm: str) -> None:
    """A new keyword of a verb fails here until its effect on the text is stated."""
    algo = spec_registry.get_algorithm("adam", algorithm)
    assert algo is not None
    changes = [change for change, _ in _VARIANTS.get(algorithm, [])]
    varied = {key for change in changes for key in change}
    nulled = {key for change in changes for key, value in change.items() if value is None}
    for field in algo.params:
        if (algorithm, field.name) in _EXEMPT:
            continue
        if _takes_null(field):
            assert field.name in nulled, f"{algorithm}: add a variant with {field.name}: null"
        if is_column_key(algorithm, field):
            block = {**_BASE[algorithm], field.name: "ZZALT"}
            if isinstance(_BASE[algorithm].get(field.name, field.default), list):
                block[field.name] = ["ZZALT"]
            if field.name in ("lloq_col", "text_col", "blq_text"):
                block["numeric_below_lloq"] = True
            assert "ZZALT" in _text(algorithm, block), f"{algorithm}: {field.name} is not named"
        else:
            assert field.name in varied, f"{algorithm}: add a variant for {field.name}"


@pytest.mark.parametrize(
    ("algorithm", "change", "base"),
    [(a, change, base) for a, variants in _VARIANTS.items() for change, base in variants],
    ids=lambda v: str(v),
)
def test_a_key_that_changes_the_data_changes_the_text(
    algorithm: str, change: dict, base: dict
) -> None:
    before = {**_BASE[algorithm], **base}
    after = {**before, **change}
    assert not _run(algorithm, before).equals(_run(algorithm, after)), "the variant proves nothing"
    if any((algorithm, key) in _EXEMPT for key in change):
        return
    assert _text(algorithm, before) != _text(algorithm, after)


# ── a missing number ─────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("algorithm", "block"),
    [
        *_BASE.items(),
        *(
            (a, {**_BASE[a], **base, **change})
            for a, variants in _VARIANTS.items()
            for change, base in variants
        ),
    ],
    ids=lambda v: str(v),
)
def test_a_nan_is_read_as_a_missing_value(monkeypatch, algorithm: str, block: dict) -> None:
    """ADR-0064: Polars has NaN above each number, so a NaN titre got a response flag."""
    frame, target = _frame(algorithm), _sub_target(algorithm)
    for column, dtype in frame.schema.items():
        if not dtype.is_numeric():
            continue
        results = []
        for value in (float("nan"), None):
            changed = frame.with_columns(pl.lit(value, dtype=pl.Float64).alias(column))
            monkeypatch.setitem(globals(), "_frame", lambda _, changed=changed: changed)
            try:
                results.append(repr(_run(algorithm, block)[target].to_list()))
            except pl.exceptions.PolarsError as err:
                results.append(type(err).__name__)
        assert results[0] == results[1], f"{algorithm}: NaN in {column}"


# ── the accepted texts ───────────────────────────────────────────────


def variants(algorithm: str) -> list[tuple[dict, dict]]:
    """The ``(change, base)`` pairs of a verb, for the review sheet."""
    return _VARIANTS.get(algorithm, [])


def blocks_to_review(standard: str, algorithm: str) -> list[tuple[str, dict[str, Any]]]:
    """The ``(target, block)`` pairs whose texts ``gen_method_text.py`` stores."""
    skip = {"target", "algorithm", "targets"}
    cases = SDTM_CASES if standard == "sdtm" else ADAM_CASES
    blocks = [
        (str(v["target"]), {k: value for k, value in v.items() if k not in skip})
        for case in cases
        for v in case.variables
        if case.algorithm == algorithm and v["algorithm"] == algorithm
    ]
    for change, base in _VARIANTS.get(algorithm, []) if standard == "adam" else []:
        blocks.append((_sub_target(algorithm), {**_BASE[algorithm], **base, **change}))
    return blocks


def _script() -> Any:
    spec = importlib.util.spec_from_file_location("gen_method_text", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


@pytest.mark.skipif(not SCRIPT.exists(), reason="scripts/ is not shipped here")
def test_each_method_text_was_read_after_the_last_change_of_its_verb() -> None:
    script = _script()
    found = script.problems(script.current(), script.load())
    assert not found, (
        "\n".join(found) + "\nCompare each text with its verb, then run:\n"
        "  uv run python scripts/gen_method_text.py --accept <algorithm> ..."
    )


@pytest.mark.skipif(not SCRIPT.exists(), reason="scripts/ is not shipped here")
def test_the_fingerprint_follows_the_rule_and_not_the_layout(monkeypatch) -> None:
    """A helper or a constant counts; a comment, a docstring or a line break does not."""
    from fleet.adam import pk_namespace

    script = _script()
    before = script.fingerprint("adam", "pk.blq_flag")
    other = script.fingerprint("adam", "pk.mrrlt")
    amt = script.fingerprint("adam", "pk.amt")
    monkeypatch.setattr(pk_namespace, "_DOSE_EVIDS", (1,))
    assert script.fingerprint("adam", "pk.amt") != amt
    assert script.fingerprint("adam", "pk.blq_flag") == before

    source = script.inspect.getsource
    monkeypatch.setattr(
        script.inspect,
        "getsource",
        lambda fn: (
            source(fn).replace("(conc <", "(conc <=") if fn.__name__ == "_is_blq" else source(fn)
        ),
    )
    assert script.fingerprint("adam", "pk.blq_flag") != before
    assert script.fingerprint("adam", "pk.mrrlt") == other
    monkeypatch.setattr(
        script.inspect,
        "getsource",
        lambda fn: source(fn).replace("t = pl", "# a note\n        t = pl"),
    )
    assert script.fingerprint("adam", "pk.mrrlt") == other


# ── the define ───────────────────────────────────────────────────────

_DEFINE = """\
fleet_spec_version: 2
study: {id: S1, name: S1, description: d, protocol_name: P, originator: o, standard: ADAMIG, standard_version: '1.1'}
datasets:
  - name: ADPC
    label: Concentrations
    structure: One record per sample
    keys: [USUBJID]
    variables:
      - {name: USUBJID, label: Subject, type: text, length: 5, origin: Predecessor, predecessor: ADSL.USUBJID}
      - {name: PCSTRESN, label: Result, type: float, length: 8, origin: Predecessor, predecessor: PC.PCSTRESN}
      - name: BLQFL
        label: BLQ flag
        type: text
        length: 1
        origin: Derived
        derivation: {algorithm: pk.blq_flag, conc_col: PCSTRESN, lloq_col: PCLLOQ, text_col: null}
"""


def test_the_define_names_the_dataset_of_each_variable(tmp_path) -> None:
    """ADR-0083: ``ADPC.PCSTRESN``; a variable that the define does not declare is a gap."""
    from fleet import DefineSpecGenerator

    path = tmp_path / "define.yaml"
    path.write_text(_DEFINE, encoding="utf-8")
    with pytest.warns(UserWarning, match="names PCLLOQ, which the define does not declare in ADPC"):
        xml = DefineSpecGenerator(path, enrich_methods=True).to_xml_string()
    assert "the numeric result ADPC.PCSTRESN and the limit PCLLOQ." in xml
    assert "is lower than PCLLOQ" in xml


@pytest.mark.parametrize("algorithm", sorted(set(_BASE) - {_TRTEMFL}))
def test_a_method_text_keeps_the_standard(algorithm: str) -> None:
    """ADR-0083: words and no code, and it says when the value is missing."""
    blocks = [_BASE[algorithm], *({**_BASE[algorithm], **b, **c} for c, b in variants(algorithm))]
    for block in blocks:
        text = _text(algorithm, block)
        for code in ("null", "pl.", "**", "_col", "==", "('", "None"):
            assert code not in text, f"{code} in: {text}"
        assert text.endswith(".")
        assert "issing" in text or "for all records" in text or "all other" in text
        for short, words in {
            "SD": "stable disease (SD)",
            "NE": "not evaluable (NE)",
            "LLOQ,": "limit of quantification (LLOQ",
            "BCVA": "best corrected visual acuity (BCVA",
        }.items():
            if f" {short}" in text:
                assert words in text or f"for NE and {short}" in text, f"{short}: {text}"


# ── replay ───────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("algorithm", "block"),
    [
        *_BASE.items(),
        *(
            (a, {**_BASE[a], **base, **change})
            for a, variants in _VARIANTS.items()
            for change, base in variants
        ),
    ],
    ids=lambda v: str(v),
)
@pytest.mark.filterwarnings("ignore")
def test_a_frozen_spec_replays_and_freezes_the_same(tmp_path, algorithm: str, block: dict) -> None:
    """Inline, frozen, run, frozen again: one block and one result, a ``null`` included."""
    import yaml

    target = _sub_target(algorithm)
    sub, verb = algorithm.split(".")
    frame = _frame(algorithm)
    ns = getattr(getattr(frame.adam, sub), verb)(*[] if sub == "tte" else [target], **block)
    expected = ns.to_frame()
    seen = []
    for generation in range(2):
        path = tmp_path / f"define{generation}.yaml"
        path.write_text(ns.to_spec_yaml(dataset="ADXX"), encoding="utf-8")
        variables = yaml.safe_load(path.read_text())["datasets"][0]["variables"]
        seen.append(next(v["derivation"] for v in variables if v["name"] == target))
        ns = frame.adam.from_spec(path, dataset="ADXX")
        assert ns.to_frame().equals(expected)
    assert seen[0] == seen[1]
    assert spec_registry.render_formal_expression("adam", algorithm, seen[0], target=target)
