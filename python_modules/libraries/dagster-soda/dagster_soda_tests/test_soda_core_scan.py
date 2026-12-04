"""Scan a real DuckDB file with soda-core 3 and check the asset check results.

soda-core 3 returns results as dicts from ``Scan.get_scan_results()`` and has no
``has_errors``; these tests run the component against it end to end.
"""

import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from dagster import AssetSpec, Definitions
from dagster_soda import SodaScanComponent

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


def _run(project: Path, **attributes) -> dict[str, bool]:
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
    return {e.check_name: e.passed for e in result.get_asset_check_evaluations()}


def test_directory_is_expanded_and_results_are_read_from_the_dict_results(project: Path) -> None:
    results = _run(
        project, working_directory=".", variables={"MIN_AMOUNT": "1"}, asset_key_map={"orders": "orders"}
    )
    assert sorted(results.values()) == [False, True, True]
    assert results["customer_present"] is False  # a check with `name:` is matched by that name
    assert results["row_count___0"] is True


def test_scan_variable_changes_the_outcome(project: Path) -> None:
    results = _run(project, variables={"MIN_AMOUNT": "100"})
    assert results["min_amount_____100"] is False


def test_working_directory_resolves_a_relative_database_path(
    project: Path, tmp_path_factory: pytest.TempPathFactory
) -> None:
    elsewhere = tmp_path_factory.mktemp("elsewhere")
    cwd = os.getcwd()
    os.chdir(elsewhere)
    try:
        results = _run(project, working_directory=".", variables={"MIN_AMOUNT": "1"})
    finally:
        os.chdir(cwd)
    assert results["row_count___0"] is True
    assert os.getcwd() == cwd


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
