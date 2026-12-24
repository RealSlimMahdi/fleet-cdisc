"""Unified validation service."""

from collections.abc import Mapping
from pathlib import Path

import polars as pl

from fleet.validation.models import ValidationResult
from fleet.validation.providers import OfficialRulesEngineProvider, ValidationProvider
from fleet.validation.run_setup import check_ig_version


class ValidationService:
    """Single entrypoint for SDTM/ADaM dataset validation.

    Each method refuses an IG version that Fleet does not support with
    :class:`~fleet.core.exceptions.ValidationSetupError`, before the engine
    starts: the engine runs no rule for it and the result would read as valid.
    """

    def __init__(
        self,
        provider: ValidationProvider | None = None,
        rules_engine_path: Path | None = None,
    ) -> None:
        if provider is not None:
            self.provider = provider
        else:
            self.provider = OfficialRulesEngineProvider(rules_engine_path=rules_engine_path)

    def validate_sdtm(
        self,
        df: pl.DataFrame | pl.LazyFrame,
        domain: str,
        version: str,
        custom_rules: Path | str | None = None,
        timeout: float = 300,
        authority: str | None = None,
    ) -> ValidationResult:
        if isinstance(df, pl.LazyFrame):
            df = df.collect()
        resolved = Path(custom_rules) if custom_rules is not None else None
        return self.provider.validate_sdtm(
            df=df,
            domain=domain,
            version=check_ig_version("sdtm", version),
            custom_rules=resolved,
            timeout=timeout,
            authority=authority,
        )

    def validate_adam(
        self,
        df: pl.DataFrame | pl.LazyFrame,
        dataset: str,
        version: str,
        custom_rules: Path | str | None = None,
        timeout: float = 300,
        authority: str | None = None,
    ) -> ValidationResult:
        if isinstance(df, pl.LazyFrame):
            df = df.collect()
        resolved = Path(custom_rules) if custom_rules is not None else None
        return self.provider.validate_adam(
            df=df,
            dataset=dataset,
            version=check_ig_version("adam", version),
            custom_rules=resolved,
            timeout=timeout,
            authority=authority,
        )

    def validate_datasets(
        self,
        datasets: Mapping[str, pl.DataFrame],
        standard: str,
        version: str,
        custom_rules: Path | str | None = None,
        timeout: float = 300,
        define_xml: Path | str | None = None,
        authority: str | None = None,
    ) -> dict[str, ValidationResult]:
        """Validate several datasets of one standard together, in one engine run.

        Args:
            datasets: Dataset name (``"AE"``) to its frame.
            standard: ``"sdtm"`` or ``"adam"``.
            version: IG version, ``"3.4"`` or ``"3-4"``.
            custom_rules: Directory of custom CORE rules.
            timeout: Seconds before the engine run is stopped.
            define_xml: A Define-XML file CORE checks with the datasets
                (``-dxp``).  Opt-in: no define is passed by default.
            authority: An agency whose rules are added (``"pmda"``), or ``None``.

        Returns:
            dict[str, ValidationResult]: One result per dataset name.

        Examples:
            The engine sees DM and AE together::

                results = ValidationService().validate_datasets(
                    {"DM": dm, "AE": ae}, standard="sdtm", version="3.4"
                )
                results["AE"].print_report()
        """
        resolved = Path(custom_rules) if custom_rules is not None else None
        define = Path(define_xml).resolve() if define_xml is not None else None
        return self.provider.validate_datasets(
            datasets,
            standard=standard,
            version=check_ig_version(standard, version),  # type: ignore[arg-type]
            custom_rules=resolved,
            timeout=timeout,
            authority=authority,
            define_xml=define,
        )
