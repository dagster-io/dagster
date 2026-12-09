"""Scan a real DuckDB file with soda-core 3 and check the asset check results.

soda-core 3 returns results as dicts from ``Scan.get_scan_results()`` and has no
``has_errors``; these tests run the component against it end to end.
"""

import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from dagster import AssetCheckSeverity, AssetKey, AssetSpec, Definitions, asset
from dagster_soda import SodaScanComponent

pytestmark = pytest.mark.filterwarnings("ignore::dagster.PreviewWarning")

# Installed by the package's ``test`` dependency group; skipped only if someone runs the
# tests without it.
duckdb = pytest.importorskip("duckdb")
pytest.importorskip("soda.execution.data_source")


@pytest.fixture
def project(tmp_path: Path) -> Path:
    con = duckdb.connect(str(tmp_path / "wh.duckdb"))
    con.execute(
        "create table orders as select * from "
        "(values (1, 10.0, 'a'), (2, 20.0, null)) t(id, amount, customer)"
    )
    con.close()
    (tmp_path / "configuration.yml").write_text(
        "data_source wh:\n  type: duckdb\n  path: wh.duckdb\n"
    )
    checks = tmp_path / "checks"
    checks.mkdir()
    (checks / "orders.yml").write_text(
        "checks for orders:\n"
        "  - row_count > 0\n"
        "  - missing_count(customer) = 0:\n"
        "      name: customer present\n"
        "  - min(amount) >= ${MIN_AMOUNT}\n"
    )
    return tmp_path


def _evaluations(project: Path, **attributes):
    component = SodaScanComponent(
        checks_paths=["checks"],
        configuration_path="configuration.yml",
        data_source_name="wh",
        **attributes,
    )
    defs = component.build_defs(SimpleNamespace(project_root=project))  # ty: ignore[invalid-argument-type]
    result = (
        Definitions(assets=[AssetSpec("orders")], asset_checks=list(defs.asset_checks or []))
        .resolve_implicit_global_asset_job_def()
        .execute_in_process(raise_on_error=False)
    )
    return result.get_asset_check_evaluations()


def _run(project: Path, **attributes) -> dict[str, bool]:
    return {e.check_name: e.passed for e in _evaluations(project, **attributes)}


def _scan_errors(project: Path, **attributes) -> list[str]:
    """The ``error`` metadata of the evaluations, which is set only when the scan itself failed."""
    return [
        e.metadata["error"].value
        for e in _evaluations(project, **attributes)
        if "error" in e.metadata
    ]


def test_directory_is_expanded_and_results_are_read_from_the_dict_results(project: Path) -> None:
    results = _run(
        project,
        working_directory=".",
        variables={"MIN_AMOUNT": "1"},
        asset_key_map={"orders": "orders"},
    )
    assert sorted(results.values()) == [False, True, True]
    assert results["customer_present"] is False  # a check with `name:` is matched by that name
    assert results["row_count___0"] is True


def test_scan_variable_changes_the_outcome(project: Path) -> None:
    # working_directory makes the relative DuckDB path resolve, so the scan itself succeeds.
    passing = {"MIN_AMOUNT": "1"}
    failing = {"MIN_AMOUNT": "100"}
    assert _scan_errors(project, working_directory=".", variables=passing) == []
    assert _scan_errors(project, working_directory=".", variables=failing) == []

    results = _run(project, working_directory=".", variables=failing)
    assert set(results) == {"row_count___0", "customer_present", "min_amount_____100"}
    assert results["row_count___0"] is True  # unchanged by the variable
    assert results["min_amount_____100"] is False

    assert _run(project, working_directory=".", variables=passing)["min_amount_____1"] is True


def test_variable_in_the_dataset_name_is_substituted(project: Path) -> None:
    (project / "checks" / "orders.yml").write_text("checks for ${TABLE}:\n  - row_count > 0\n")
    results = _run(
        project,
        working_directory=".",
        variables={"TABLE": "orders"},
        asset_key_map={"orders": "orders"},
    )
    assert results == {"row_count___0": True}


def test_variable_value_cannot_change_the_checks_structure(project: Path) -> None:
    (project / "checks" / "orders.yml").write_text("checks for orders:\n  - row_count > ${N}\n")
    # A value containing YAML syntax is substituted as text, not parsed as YAML.
    component = SodaScanComponent(
        checks_paths=["checks"],
        configuration_path="configuration.yml",
        data_source_name="wh",
        variables={"N": "0\nchecks for other:\n  - row_count > 0"},
    )
    defs = component.build_defs(SimpleNamespace(project_root=project))  # ty: ignore[invalid-argument-type]
    (checks_def,) = defs.asset_checks or []
    assert len(list(checks_def.check_specs)) == 1


def test_scan_errors_are_reported_not_hidden_as_missing_results(project: Path) -> None:
    # The table does not exist, so the scan logs an error and produces no check results.
    (project / "checks" / "orders.yml").write_text("checks for missing_table:\n  - row_count > 0\n")
    errors = _scan_errors(project, working_directory=".")
    assert errors
    assert all(error.startswith("Soda scan reported errors") for error in errors)


def test_working_directory_resolves_a_relative_database_path(
    project: Path, tmp_path_factory: pytest.TempPathFactory
) -> None:
    elsewhere = tmp_path_factory.mktemp("elsewhere")
    cwd = os.getcwd()
    os.chdir(elsewhere)
    try:
        results = _run(project, working_directory=".", variables={"MIN_AMOUNT": "1"})
        # The component must restore the working directory itself.
        assert os.getcwd() == str(elsewhere)
    finally:
        os.chdir(cwd)
    assert results["row_count___0"] is True


def test_blocking_defaults_off_and_can_be_set_per_asset_key(project: Path) -> None:
    def blocking(**attributes) -> bool:
        component = SodaScanComponent(
            checks_paths=["checks"],
            configuration_path="configuration.yml",
            data_source_name="wh",
            **attributes,
        )
        defs = component.build_defs(SimpleNamespace(project_root=project))  # ty: ignore[invalid-argument-type]
        (checks_def,) = defs.asset_checks or []
        return all(spec.blocking for spec in checks_def.check_specs)

    assert blocking() is False
    assert blocking(blocking=True) is True
    assert blocking(blocking=True, blocking_by_asset_key={"orders": False}) is False
    assert blocking(blocking_by_asset_key={"orders": True}) is True


def test_blocking_check_failure_stops_the_downstream_asset(project: Path) -> None:
    def run(**attributes):
        component = SodaScanComponent(
            checks_paths=["checks"],
            configuration_path="configuration.yml",
            data_source_name="wh",
            working_directory=".",
            variables={"MIN_AMOUNT": "100"},  # min(amount) >= 100 fails
            **attributes,
        )
        defs = component.build_defs(SimpleNamespace(project_root=project))  # ty: ignore[invalid-argument-type]

        @asset
        def orders() -> None: ...

        @asset(deps=[orders])
        def downstream() -> None: ...

        return (
            Definitions(assets=[orders, downstream], asset_checks=list(defs.asset_checks or []))
            .resolve_implicit_global_asset_job_def()
            .execute_in_process(raise_on_error=False)
        )

    blocked = run(blocking=True)
    assert AssetKey("downstream") not in {
        e.asset_key for e in blocked.get_asset_materialization_events()
    }
    failed = [e for e in blocked.get_asset_check_evaluations() if not e.passed]
    assert failed and all(e.severity == AssetCheckSeverity.ERROR for e in failed)

    not_blocked = run()
    assert AssetKey("downstream") in {
        e.asset_key for e in not_blocked.get_asset_materialization_events()
    }


def test_blocking_warn_outcome_does_not_block_but_fail_outcome_does(project: Path) -> None:
    def run(checks: str):
        (project / "checks" / "orders.yml").write_text(checks)
        component = SodaScanComponent(
            checks_paths=["checks"],
            configuration_path="configuration.yml",
            data_source_name="wh",
            working_directory=".",
            blocking=True,
            default_severity="error",
        )
        defs = component.build_defs(SimpleNamespace(project_root=project))  # ty: ignore[invalid-argument-type]

        @asset
        def orders() -> None: ...

        @asset(deps=[orders])
        def downstream() -> None: ...

        result = (
            Definitions(assets=[orders, downstream], asset_checks=list(defs.asset_checks or []))
            .resolve_implicit_global_asset_job_def()
            .execute_in_process(raise_on_error=False)
        )
        ran = AssetKey("downstream") in {
            e.asset_key for e in result.get_asset_materialization_events()
        }
        return ran, [e for e in result.get_asset_check_evaluations() if not e.passed]

    # orders has 2 rows: the warn threshold trips without the check failing.
    ran, failed = run("checks for orders:\n  - row_count:\n      warn: when < 10\n")
    assert ran
    assert [e.severity for e in failed] == [AssetCheckSeverity.WARN]

    ran, failed = run("checks for orders:\n  - row_count > 10\n")
    assert not ran
    assert [e.severity for e in failed] == [AssetCheckSeverity.ERROR]


def test_unnamed_check_with_warn_and_fail_thresholds_matches_soda_results(project: Path) -> None:
    (project / "checks" / "orders.yml").write_text(
        "checks for orders:\n"
        "  - row_count:\n"
        "      fail: when > 100\n"
        "      warn: when < 10\n"
        "  - min(amount) >= 1:\n"
        "      warn: when < 5\n"
    )
    evaluations = _evaluations(project, working_directory=".")
    assert not [e for e in evaluations if "error" in e.metadata]
    assert {e.check_name: e.passed for e in evaluations} == {
        "row_count_warn_when___10_fail_when___100": False,  # warn outcome
        "min_amount_____1_warn_when___5": True,
    }
