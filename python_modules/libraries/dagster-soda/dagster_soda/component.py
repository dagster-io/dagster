"""Soda Core component for running data quality scans and mapping SodaCL checks to Dagster asset checks."""

import os
import re
import threading
from collections.abc import Iterator
from pathlib import Path
from typing import Any

from dagster import (
    AssetCheckResult,
    AssetCheckSeverity,
    AssetCheckSpec,
    AssetKey,
    Definitions,
    MetadataValue,
    multi_asset_check,
)
from dagster._annotations import preview
from dagster._core.definitions.asset_checks.asset_checks_definition import AssetChecksDefinition
from dagster._core.execution.context.asset_check_execution_context import AssetCheckExecutionContext
from dagster.components import Component, ComponentLoadContext, Model, Resolvable
from dagster.components.scaffold.scaffold import scaffold_with
from dagster_shared.yaml_utils import safe_load_yaml
from pydantic import Field
from soda.scan import Scan

from dagster_soda.scaffolder import SodaScanComponentScaffolder

SODACL_CHECKS_FOR_PREFIX = "checks for "
# Characters invalid in Dagster check names
INVALID_CHECK_NAME_CHARS = re.compile(r"[^a-zA-Z0-9_]")


def _sanitize_check_name(name: str) -> str:
    """Convert a string to a valid Dagster check name."""
    return INVALID_CHECK_NAME_CHARS.sub("_", name)[:100].strip("_") or "check"


# ``os.chdir`` is process-wide, so scans that change directory must not overlap.
_WORKING_DIRECTORY_LOCK = threading.Lock()


def _add_configuration(scan: Any, config_path: str) -> None:
    """Add configuration to scan - supports both soda-core v3 and v4 API."""
    if hasattr(scan, "add_configuration_yaml_file"):
        scan.add_configuration_yaml_file(config_path)
    elif hasattr(scan, "add_configuration"):
        scan.add_configuration(file_path=config_path)
    else:
        raise AttributeError("Scan has neither add_configuration_yaml_file nor add_configuration")


def _add_sodacl_file(scan: Any, checks_path: str) -> None:
    """Add SodaCL YAML file to scan - supports both soda-core v3 and v4 API."""
    if hasattr(scan, "add_sodacl_yaml_file"):
        scan.add_sodacl_yaml_file(checks_path)
    elif hasattr(scan, "add_sodacl"):
        scan.add_sodacl(file_path=checks_path)
    else:
        raise AttributeError("Scan has neither add_sodacl_yaml_file nor add_sodacl")


def _field(obj: Any, *names: str) -> Any:
    """Read the first present field from a Soda result: an object attribute or a dict key.

    soda-core 3 returns ``Scan.get_scan_results()`` as a dict of plain dicts; other
    versions return objects, so both shapes are read.
    """
    for name in names:
        value = obj.get(name) if isinstance(obj, dict) else getattr(obj, name, None)
        if value:
            return value
    return None


def _resolve_checks_paths(checks_paths: list[str], base_dir: Path) -> list[Path]:
    """Resolve check paths against ``base_dir``, expanding a directory to its SodaCL files.

    ``soda scan`` accepts a directory and scans every ``.yml`` / ``.yaml`` file in it.
    """
    resolved: list[Path] = []
    for checks_path in checks_paths:
        path = Path(checks_path)
        if not path.is_absolute():
            path = base_dir / path
        if path.is_dir():
            resolved.extend(
                sorted(f for f in path.iterdir() if f.is_file() and f.suffix in (".yml", ".yaml"))
            )
        elif path.exists():
            resolved.append(path)
    return resolved


def _substitute_variables(value: Any, variables: dict[str, str] | None) -> Any:
    """Replace ``${NAME}`` in the strings (and mapping keys) of a parsed YAML document.

    Substituting after parsing means a variable value can never change the document's
    structure, whatever characters it contains.
    """
    if not variables:
        return value
    if isinstance(value, str):
        for name, replacement in variables.items():
            value = value.replace("${" + name + "}", str(replacement))
        return value
    if isinstance(value, list):
        return [_substitute_variables(item, variables) for item in value]
    if isinstance(value, dict):
        return {
            _substitute_variables(k, variables): _substitute_variables(v, variables)
            for k, v in value.items()
        }
    return value


def _load_sodacl(yaml_path: Path, variables: dict[str, str] | None = None) -> dict[Any, Any]:
    """Parse a SodaCL file with the scan variables substituted.

    Soda reports a check and its dataset with the scan variables already substituted, so
    ``${NAME}`` is substituted here too for the names to match the results.
    """
    parsed = safe_load_yaml(yaml_path.read_text(encoding="utf-8")) or {}
    substituted = _substitute_variables(parsed, variables)
    return substituted if isinstance(substituted, dict) else {}


def _soda_check_name(check_def: str, config: Any) -> str:
    """The name Soda reports for a check that has no ``name:``.

    Soda appends the ``warn`` then ``fail`` thresholds to the check line, in that order
    whatever the YAML order: ``row_count`` with ``warn: when < 10`` is reported as
    ``row_count warn when < 10``.
    """
    name = check_def
    if isinstance(config, dict):
        for threshold in ("warn", "fail"):
            condition = config.get(threshold)
            if isinstance(condition, str):
                name += f" {threshold} {condition}"
    return name


def _parse_check_identifiers_from_yaml(
    yaml_path: Path, dataset: str, variables: dict[str, str] | None = None
) -> list[str]:
    """Extract individual check identifiers for a dataset from a SodaCL YAML file."""
    parsed = _load_sodacl(yaml_path, variables)
    key = f"{SODACL_CHECKS_FOR_PREFIX}{dataset}"
    if key not in parsed:
        return []

    checks_raw = parsed[key]
    if not isinstance(checks_raw, list):
        return []

    identifiers: list[str] = []
    for i, item in enumerate(checks_raw):
        if isinstance(item, dict):
            for check_def, config in item.items():
                if isinstance(config, dict) and "name" in config:
                    identifiers.append(_sanitize_check_name(str(config["name"])))
                else:
                    identifiers.append(
                        _sanitize_check_name(_soda_check_name(str(check_def), config))
                        or f"soda_{i}"
                    )
                break
        elif isinstance(item, str):
            identifiers.append(_sanitize_check_name(item) or f"soda_{i}")
        else:
            identifiers.append(f"soda_{i}")

    seen: set[str] = set()
    deduped: list[str] = []
    for base_ident in identifiers:
        unique_ident = base_ident
        suffix = 0
        while unique_ident in seen:
            suffix += 1
            unique_ident = f"{base_ident}_{suffix}"
        seen.add(unique_ident)
        deduped.append(unique_ident)

    return deduped


def _collect_check_identifiers_for_dataset(
    checks_paths: list[str],
    project_root: Path,
    dataset: str,
    variables: dict[str, str] | None = None,
) -> list[str]:
    """Collect check identifiers for a dataset from all YAML files."""
    all_identifiers: list[str] = []
    seen: set[str] = set()

    for yaml_path in _resolve_checks_paths(checks_paths, project_root):
        identifiers = _parse_check_identifiers_from_yaml(yaml_path, dataset, variables)
        for base_ident in identifiers:
            unique_ident = base_ident
            suffix = 0
            while unique_ident in seen:
                suffix += 1
                unique_ident = f"{base_ident}_{suffix}"
            seen.add(unique_ident)
            all_identifiers.append(unique_ident)

    return all_identifiers


def _scan_error_message(scan: Any) -> str | None:
    """Return a description of the errors a finished scan reported, or None if it had none.

    Newer soda-core versions expose ``has_errors``; soda-core 3 exposes ``has_error_logs``.
    """
    if callable(getattr(scan, "has_errors", None)) and scan.has_errors() is True:
        get_tracebacks = getattr(scan, "get_error_traceback_str_list", None)
        tracebacks = get_tracebacks() if callable(get_tracebacks) else []
        return (
            "; ".join(str(t) for t in tracebacks)
            if isinstance(tracebacks, list) and tracebacks
            else "unknown"
        )
    if callable(getattr(scan, "has_error_logs", None)) and scan.has_error_logs() is True:
        get_logs_text = getattr(scan, "get_error_logs_text", None)
        return str(get_logs_text()) if callable(get_logs_text) else "unknown"
    return None


def _filter_results_for_dataset(scan_results: Any, dataset: str) -> list[Any]:
    """Filter scan results to only include checks for the given dataset."""
    checks = _field(scan_results, "checks", "check_results") or []
    if not isinstance(checks, (list, tuple)):
        return []

    filtered: list[Any] = []
    for check in checks:
        table = _field(check, "table", "table_name")
        dataset_attr = _field(check, "dataset", "dataset_name")
        check_dataset = table or dataset_attr
        if check_dataset and str(check_dataset) == dataset:
            filtered.append(check)

    return filtered


def _get_outcome(soda_check: Any) -> str:
    """Extract outcome (pass, warn, fail) from a Soda check result."""
    outcome = _field(soda_check, "outcome", "result")
    return str(outcome).lower() if outcome else "unknown"


def _get_check_name(soda_check: Any) -> str:
    """Extract check name from a Soda check result."""
    name = _field(soda_check, "name", "check_name", "identity")
    return str(name) if name else "unknown"


def _get_severity(soda_check: Any, default_severity: str = "warn") -> str:
    """Extract severity from a Soda check result."""
    severity = _field(soda_check, "severity") or default_severity
    return str(severity).lower() if severity else "warn"


def _to_dagster_severity(severity: str) -> Any:
    """Convert Soda severity to Dagster AssetCheckSeverity."""
    severity_lower = severity.lower() if severity else "warn"
    if severity_lower in ("error", "fail"):
        return AssetCheckSeverity.ERROR
    return AssetCheckSeverity.WARN


def _result_severity(outcome: str, severity: str, blocking: bool) -> Any:
    """Severity of an asset check result.

    Dagster blocks downstream assets only on a failed ERROR-severity check. For a blocking
    check, a Soda ``fail`` outcome is therefore ERROR and a Soda ``warn`` outcome is always
    WARN, whatever ``default_severity`` says. Non-blocking checks use ``severity``.
    """
    if blocking and outcome == "fail":
        return AssetCheckSeverity.ERROR
    if blocking and outcome == "warn":
        return AssetCheckSeverity.WARN
    return _to_dagster_severity(severity)


def _build_soda_result_map(
    dataset_results: list[Any], context: AssetCheckExecutionContext
) -> dict[str, Any]:
    """Build a map from Dagster-style check name (sanitized) to Soda check result.

    Matches on soda_check.name / check_name / identity and optionally definition.
    Logs a warning when a key collision occurs (duplicate key overwritten).
    """
    result_map: dict[str, Any] = {}
    for soda_check in dataset_results:
        name_key = _sanitize_check_name(_get_check_name(soda_check))
        if name_key and name_key != "check":
            if name_key in result_map:
                context.log.warning(
                    "Duplicate key collision in Soda result map for key: %s", name_key
                )
            result_map[name_key] = soda_check
        definition = _field(soda_check, "definition")
        if definition:
            def_key = _sanitize_check_name(str(definition))
            if def_key and def_key != "check":
                if def_key in result_map:
                    context.log.warning(
                        "Duplicate key collision in Soda result map for key: %s", def_key
                    )
                result_map[def_key] = soda_check
    return result_map


@scaffold_with(SodaScanComponentScaffolder)
@preview
class SodaScanComponent(Component, Model, Resolvable):
    """A Dagster component that runs Soda Core scans and maps SodaCL check results to Dagster asset checks."""

    checks_paths: list[str] = Field(description="List of paths to SodaCL YAML check files.")
    configuration_path: str = Field(description="Path to the Soda configuration.yml file.")
    data_source_name: str = Field(
        description="The name of the data source connection defined in the configuration."
    )
    asset_key_map: dict[str, str] | None = Field(
        default_factory=dict, description="Mapping of Soda dataset names to Dagster AssetKeys."
    )
    default_severity: str = Field(
        default="warn", description="Default severity level (e.g., warn, error) if not specified."
    )
    blocking: bool = Field(
        default=False,
        description=(
            "When true, the checks are blocking: a failed check stops downstream assets in the "
            "run, as a non-zero ``soda scan`` exit code stops a pipeline. A check whose Soda "
            "outcome is ``fail`` is reported with ERROR severity (the severity Dagster requires "
            "to block); a ``warn`` outcome never blocks."
        ),
    )
    blocking_by_asset_key: dict[str, bool] | None = Field(
        default=None,
        description=(
            "Per-asset override of ``blocking``, keyed by asset key (for example "
            "``warehouse/orders``). Assets not listed use ``blocking``."
        ),
    )
    variables: dict[str, str] | None = Field(
        default=None,
        description=(
            "Scan variables, the equivalent of ``soda scan -v NAME=value``. They resolve "
            "``${NAME}`` in the SodaCL checks and the configuration."
        ),
    )
    working_directory: str | None = Field(
        default=None,
        description=(
            "Directory the scan runs in, relative to the project root. Relative paths inside "
            "the Soda configuration (for example a DuckDB ``path:``) resolve against it, as they "
            "do when ``soda scan`` is run from that directory. The configuration and checks "
            "paths are resolved against it too."
        ),
    )

    def _parse_datasets_from_yaml(self, yaml_path: Path) -> list[str]:
        """Extract dataset names from a SodaCL YAML file."""
        datasets: list[str] = []
        parsed = _load_sodacl(yaml_path, self.variables)

        for key in parsed.keys():
            if isinstance(key, str) and key.startswith(SODACL_CHECKS_FOR_PREFIX):
                dataset_name = key[len(SODACL_CHECKS_FOR_PREFIX) :].strip()
                if dataset_name:
                    datasets.append(dataset_name)

        return datasets

    def _base_dir(self, project_root: Path) -> Path:
        """Directory the configuration and checks paths resolve against."""
        if not self.working_directory:
            return project_root
        working_directory = Path(self.working_directory)
        return (
            working_directory
            if working_directory.is_absolute()
            else project_root / working_directory
        )

    def _is_blocking(self, asset_key: AssetKey) -> bool:
        return (self.blocking_by_asset_key or {}).get(asset_key.to_user_string(), self.blocking)

    def _run_scan(self, config_path: Path, checks_files: list[Path]) -> Any:
        scan = Scan()
        scan.set_data_source_name(self.data_source_name)
        if self.variables:
            scan.add_variables({k: str(v) for k, v in self.variables.items()})
        _add_configuration(scan, str(config_path))
        for checks_file in checks_files:
            _add_sodacl_file(scan, str(checks_file))
        scan.execute()
        return scan

    def _resolve_asset_key(self, soda_dataset: str) -> AssetKey:
        """Map Soda dataset name to Dagster AssetKey using asset_key_map."""
        asset_key_map = self.asset_key_map or {}
        if soda_dataset in asset_key_map:
            return AssetKey.from_user_string(asset_key_map[soda_dataset])
        return AssetKey.from_user_string(soda_dataset)

    def build_defs(self, context: ComponentLoadContext) -> Definitions:
        """Builds Dagster Definitions containing asset checks from SodaCL configuration.

        For each dataset defined in the check files (and optionally filtered by
        ``asset_key_map``), creates a multi-asset check that runs the Soda scan
        and maps SodaCL check results to Dagster asset check results.

        Args:
            context: The component load context providing project root and paths.

        Returns:
            Definitions containing one asset check per configured dataset.
        """
        project_root = context.project_root
        asset_key_map = self.asset_key_map or {}
        check_defs: list[AssetChecksDefinition] = []
        seen_datasets: set[str] = set()

        for yaml_path in _resolve_checks_paths(self.checks_paths, self._base_dir(project_root)):
            datasets = self._parse_datasets_from_yaml(yaml_path)

            for soda_dataset in datasets:
                if soda_dataset in seen_datasets:
                    continue
                seen_datasets.add(soda_dataset)

                # Only produce checks for datasets in asset_key_map (or all if map is empty)
                if asset_key_map and soda_dataset not in asset_key_map:
                    continue

                check_identifiers = _collect_check_identifiers_for_dataset(
                    self.checks_paths,
                    self._base_dir(project_root),
                    soda_dataset,
                    self.variables,
                )
                if not check_identifiers:
                    continue

                def _create_multi_check(
                    dataset: str,
                    proj_root: Path,
                    spec_names: list[str],
                ) -> AssetChecksDefinition:
                    asset_key = self._resolve_asset_key(dataset)
                    blocking = self._is_blocking(asset_key)
                    specs = [
                        AssetCheckSpec(name=name, asset=asset_key, blocking=blocking)
                        for name in spec_names
                    ]

                    @multi_asset_check(
                        specs=specs,
                        name=f"soda_scan_{dataset.replace('.', '_')}",
                        description=f"SodaCL checks for dataset {dataset}",
                    )
                    def _multi_check(
                        context: AssetCheckExecutionContext,
                    ) -> Iterator[AssetCheckResult]:
                        def _yield_failed_all(message: str) -> Iterator[AssetCheckResult]:
                            for check_name in spec_names:
                                yield AssetCheckResult(
                                    passed=False,
                                    asset_key=asset_key,
                                    check_name=check_name,
                                    metadata={
                                        "error": MetadataValue.text(message),
                                    },
                                )

                        try:
                            base_dir = self._base_dir(proj_root)
                            config_path = Path(self.configuration_path)
                            if not config_path.is_absolute():
                                config_path = base_dir / config_path

                            resolved_checks_paths = _resolve_checks_paths(
                                self.checks_paths, base_dir
                            )

                            if self.working_directory:
                                with _WORKING_DIRECTORY_LOCK:
                                    previous_cwd = os.getcwd()
                                    os.chdir(base_dir)
                                    try:
                                        scan = self._run_scan(config_path, resolved_checks_paths)
                                    finally:
                                        os.chdir(previous_cwd)
                            else:
                                scan = self._run_scan(config_path, resolved_checks_paths)

                            error_message = _scan_error_message(scan)
                            if error_message:
                                yield from _yield_failed_all(
                                    f"Soda scan reported errors: {error_message}"
                                )
                                return

                            if hasattr(scan, "get_scan_results"):
                                scan_results = scan.get_scan_results()
                            elif hasattr(scan, "build_scan_results"):
                                scan_results = scan.build_scan_results()
                            else:
                                raise AttributeError(
                                    "Scan has neither get_scan_results nor build_scan_results; "
                                    "this version of soda-core is not supported"
                                )
                            dataset_results = _filter_results_for_dataset(scan_results, dataset)
                        except Exception as e:
                            yield from _yield_failed_all(
                                f"Soda scan failed: {type(e).__name__}: {e}"
                            )
                            return

                        result_map = _build_soda_result_map(dataset_results, context)

                        for check_name in spec_names:
                            soda_check = result_map.get(check_name)
                            if soda_check is None:
                                context.log.warning(
                                    "No matching Soda result for check '%s'; yielding failed result.",
                                    check_name,
                                )
                                yield AssetCheckResult(
                                    passed=False,
                                    asset_key=asset_key,
                                    check_name=check_name,
                                    metadata={
                                        "error": MetadataValue.text(
                                            f"No matching Soda result for check '{check_name}'"
                                        ),
                                    },
                                )
                                continue

                            outcome = _get_outcome(soda_check)
                            severity = _get_severity(soda_check, self.default_severity)
                            passed = outcome == "pass"

                            metadata: dict[str, Any] = {
                                "soda_outcome": outcome,
                                "severity": severity,
                            }
                            soda_check_name = _get_check_name(soda_check)
                            if soda_check_name != "unknown":
                                metadata["soda_check_name"] = soda_check_name
                            else:
                                context.log.warning(
                                    "Check name resolved to unknown for spec '%s'",
                                    check_name,
                                )
                            definition = _field(soda_check, "definition")
                            if definition:
                                metadata["check_definition"] = str(definition)

                            yield AssetCheckResult(
                                passed=passed,
                                asset_key=asset_key,
                                check_name=check_name,
                                severity=_result_severity(outcome, severity, blocking),
                                metadata={
                                    k: MetadataValue.text(str(v)) for k, v in metadata.items()
                                },
                            )

                    return _multi_check

                check_defs.append(
                    _create_multi_check(
                        soda_dataset,
                        project_root,
                        check_identifiers,
                    )
                )

        return Definitions(asset_checks=check_defs)
