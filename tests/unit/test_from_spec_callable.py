"""Unit tests for from_spec() callable dispatch."""

from __future__ import annotations

from pathlib import Path

import polars as pl
import pytest
import yaml

import fleet  # noqa: F401 — triggers namespace registration
from fleet.adam.transforms import clear_transforms, register_transform
from fleet.core.derivation import derivation


@pytest.fixture(autouse=True)
def _clean_registry():
    """Ensure each test starts with a clean transform registry."""
    yield
    clear_transforms()


@pytest.fixture
def simple_df():
    return pl.from_repr("""\
┌─────────┬─────┐
│ USUBJID ┆ AGE │
│ ---     ┆ --- │
│ str     ┆ i64 │
╞═════════╪═════╡
│ 01-001  ┆ 45  │
│ 01-002  ┆ 72  │
└─────────┴─────┘
""")


@pytest.fixture
def spec_file(tmp_path: Path):
    """Return a factory that writes a temporary define.yaml and returns its path."""

    def _write(spec_dict: dict) -> Path:
        p = tmp_path / "define.yaml"
        p.write_text(yaml.dump(spec_dict, allow_unicode=True), encoding="utf-8")
        return p

    return _write


# ── algorithm: derivation, callable: with registered Derivation ───────────────────────


class TestFromSpecCallableRegistered:
    def test_column_kind_dispatched(self, simple_df, spec_file):
        @derivation
        def AGEGR1() -> pl.Expr:
            return (
                pl.when(pl.col("AGE") < 65).then(pl.lit("<65")).otherwise(pl.lit(">=65"))
            ).alias("AGEGR1")

        spec = {
            "datasets": [
                {
                    "name": "ADSL",
                    "variables": [
                        {
                            "name": "AGEGR1",
                            "derivation": {"algorithm": "derivation", "callable": "AGEGR1"},
                        }
                    ],
                }
            ]
        }
        result = simple_df.adam.from_spec(spec_file(spec), dataset="ADSL").to_frame()
        assert "AGEGR1" in result.columns
        assert result["AGEGR1"][0] == "<65"

    def test_frame_kind_dispatched(self, simple_df, spec_file):
        @derivation(targets=["MYFLAG"])
        def add_myflag(df: pl.DataFrame) -> pl.DataFrame:
            return df.with_columns(pl.lit("Y").alias("MYFLAG"))

        spec = {
            "datasets": [
                {
                    "name": "ADSL",
                    "variables": [
                        {
                            "name": "MYFLAG",
                            "derivation": {"algorithm": "derivation", "callable": "add_myflag"},
                        }
                    ],
                }
            ]
        }
        result = simple_df.adam.from_spec(spec_file(spec), dataset="ADSL").to_frame()
        assert "MYFLAG" in result.columns

    def test_plain_callable_without_kind(self, simple_df, spec_file):
        """Plain register_transform callables (not Derivation objects) still work."""

        def plain_fn(df: pl.DataFrame) -> pl.DataFrame:
            return df.with_columns(pl.lit("P").alias("PLAIN_COL"))

        register_transform("plain_fn", plain_fn)

        spec = {
            "datasets": [
                {
                    "name": "ADSL",
                    "variables": [
                        {
                            "name": "PLAIN_COL",
                            "derivation": {"algorithm": "derivation", "callable": "plain_fn"},
                        }
                    ],
                }
            ]
        }
        result = simple_df.adam.from_spec(spec_file(spec), dataset="ADSL").to_frame()
        assert "PLAIN_COL" in result.columns


# ── Backward compat: callable: without algorithm: ─────────────────────────


class TestBackwardCompatNoAlgorithm:
    def test_callable_without_algorithm_injected(self, simple_df, spec_file):
        """YAML with callable: but no algorithm: should still dispatch correctly."""

        @derivation
        def MY_COMPAT_VAR() -> pl.Expr:
            return pl.col("AGE").cast(pl.String).alias("MY_COMPAT_VAR")

        spec = {
            "datasets": [
                {
                    "name": "ADSL",
                    "variables": [
                        {
                            "name": "MY_COMPAT_VAR",
                            "derivation": {
                                # No algorithm: key — backward compat
                                "callable": "MY_COMPAT_VAR"
                            },
                        }
                    ],
                }
            ]
        }
        result = simple_df.adam.from_spec(spec_file(spec), dataset="ADSL").to_frame()
        assert "MY_COMPAT_VAR" in result.columns


# ── Dotted import path fallback ──────────────────────────────────────────


class TestDottedImportFallback:
    def test_unregistered_raises_value_error(self, simple_df):
        from fleet.core._resolve_callable import resolve_callable

        with pytest.raises(ValueError, match="not registered"):
            resolve_callable("COMPLETELY_UNKNOWN_FUNCTION_XYZ")

    def test_dotted_path_resolved(self):
        """A dotted path that is importable should be resolved successfully."""
        from fleet.core._resolve_callable import resolve_callable

        # polars itself is importable; use a simple attribute as test
        result = resolve_callable("polars.col")
        assert result is pl.col


# ── SDTM from_spec callable dispatch ─────────────────────────────────────


class TestSDTMFromSpecCallable:
    def test_column_kind_dispatched(self, simple_df, spec_file):
        @derivation
        def SDTM_DRV() -> pl.Expr:
            return pl.col("AGE").cast(pl.String).alias("SDTM_DRV")

        spec = {
            "datasets": [
                {
                    "name": "DM",
                    "variables": [
                        {
                            "name": "SDTM_DRV",
                            "derivation": {"algorithm": "derivation", "callable": "SDTM_DRV"},
                        }
                    ],
                }
            ]
        }
        result = simple_df.sdtm.from_spec(spec_file(spec), dataset="DM").to_frame()
        assert "SDTM_DRV" in result.columns


# ── LIN-F02: a frame derivation with two targets runs one time per from_spec ──────────


class TestMultiTargetFrameDerivation:
    """LIN-F02: the second target re-ran the callable, so WEIGHT was divided two times."""

    @pytest.fixture
    def dm(self) -> pl.DataFrame:
        return pl.from_repr("""\
┌─────────┬────────┐
│ USUBJID ┆ WEIGHT │
│ ---     ┆ ---    │
│ str     ┆ f64    │
╞═════════╪════════╡
│ 1       ┆ 154.0  │
│ 2       ┆ 176.0  │
└─────────┴────────┘
""")

    @pytest.fixture
    def pop_flags(self):
        @derivation(targets=["SAFFL", "ITTFL"])
        def pop_flags(df: pl.DataFrame) -> pl.DataFrame:
            """Population flags. WEIGHT is converted from lb to kg."""
            return df.with_columns(
                SAFFL=pl.lit("Y"), ITTFL=pl.lit("Y"), WEIGHT=pl.col("WEIGHT") / 2.2046
            )

        return pop_flags

    @staticmethod
    def _spec(ittfl: dict) -> dict:
        return {
            "datasets": [
                {
                    "name": "ADSL",
                    "variables": [
                        {
                            "name": "SAFFL",
                            "derivation": {"algorithm": "derivation", "callable": "pop_flags"},
                        },
                        {"name": "ITTFL", "derivation": ittfl},
                    ],
                }
            ]
        }

    def test_to_spec_yaml_names_the_first_target(self, dm, pop_flags):
        with pytest.warns(UserWarning, match=r"changed \['WEIGHT'\]"):
            ns = dm.adam.adsl.derivation(pop_flags)
        text = ns.to_spec_yaml(dataset="ADSL")
        blocks = {
            v["name"]: v.get("derivation") for v in yaml.safe_load(text)["datasets"][0]["variables"]
        }
        # SAFFL is the first declared target; WEIGHT is a column the function also
        # changed (LIN-F03).
        assert blocks["SAFFL"] == {"algorithm": "derivation", "callable": pop_flags.dotted_path}
        for name in ("WEIGHT", "ITTFL"):
            assert blocks[name] == {"algorithm": "derivation", "from_callable": "SAFFL"}

    def test_from_callable_does_not_run_the_function_again(self, dm, pop_flags, spec_file):
        inline = dm.adam.adsl.derivation(pop_flags).to_frame()
        path = spec_file(self._spec({"algorithm": "derivation", "from_callable": "SAFFL"}))
        result = dm.adam.from_spec(path, dataset="ADSL").to_frame()
        assert result.equals(inline.select(result.columns))
        assert result["WEIGHT"].round(2).to_list() == [69.85, 79.83]

    def test_the_same_callable_on_two_targets_runs_one_time(self, dm, pop_flags, spec_file):
        path = spec_file(self._spec({"algorithm": "derivation", "callable": "pop_flags"}))
        result = dm.adam.from_spec(path, dataset="ADSL").to_frame()
        assert result["WEIGHT"].round(2).to_list() == [69.85, 79.83]

    def test_from_callable_needs_an_earlier_callable(self, dm, pop_flags, spec_file):
        from fleet.core.exceptions import SpecError

        spec = self._spec({"algorithm": "derivation", "from_callable": "AGEGR1"})
        with pytest.raises(SpecError, match="from_callable"):
            dm.adam.from_spec(spec_file(spec), dataset="ADSL").to_frame()
