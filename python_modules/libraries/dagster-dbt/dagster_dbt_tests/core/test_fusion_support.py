import json
import shutil
from pathlib import Path

import dagster as dg
import pytest
from dagster_dbt import DbtCliResource, DbtProject, dbt_assets
from dagster_dbt.errors import DagsterDbtCliRuntimeError
from dagster_dbt.utils import _select_unique_ids_from_cli

from dagster_dbt_tests.dbt_projects import test_fusion_compatible_jaffle_shop_path


@pytest.fixture(name="project", scope="module")
def project_fixture() -> DbtProject:
    project = DbtProject(test_fusion_compatible_jaffle_shop_path)
    project.preparer.prepare(project)
    return project


@pytest.mark.fusion
@pytest.mark.parametrize("fail", [True, False])
def test_basic(project: DbtProject, fail: bool) -> None:
    @dbt_assets(manifest=project.manifest_path, project=project)
    def the_assets(context: dg.AssetExecutionContext, dbt: DbtCliResource):
        if fail:
            yield from dbt.cli(
                ["build", "--vars", json.dumps({"break_customer_build": "true"})], context=context
            ).stream()
        else:
            yield from dbt.cli(["build"], context=context).stream()

    n_assets = len(list(the_assets.specs))
    n_checks = len(list(the_assets.check_specs))
    assert n_assets == 8
    assert n_checks == 20

    result = dg.materialize(
        [the_assets],
        resources={"dbt": DbtCliResource(project_dir=project.project_dir)},
        raise_on_error=not fail,
    )
    assert result.success == (not fail)

    n_materializations = len(result.get_asset_materialization_events())
    n_check_evaluations = len(result.get_asset_check_evaluations())
    if fail:
        # one asset fails, no materialization
        assert n_materializations == n_assets - 1
        # three checks on that asset, no check evaluations for them
        assert n_check_evaluations == n_checks - 3
    else:
        assert n_materializations == n_assets
        assert n_check_evaluations == n_checks


@pytest.mark.fusion
def test_adapter_backed_postprocessing_is_skipped(
    project: DbtProject, caplog: pytest.LogCaptureFixture
) -> None:
    """Fusion has no dbt Core adapter, so `fetch_column_metadata` and `fetch_row_counts` warn and
    pass events through instead of failing the step.
    """

    @dbt_assets(manifest=project.manifest_path, project=project)
    def the_assets(context: dg.AssetExecutionContext, dbt: DbtCliResource):
        yield from (
            dbt.cli(["build"], context=context).stream().fetch_column_metadata().fetch_row_counts()
        )

    result = dg.materialize(
        [the_assets],
        resources={"dbt": DbtCliResource(project_dir=project.project_dir)},
    )

    assert result.success
    assert all(
        "dagster/row_count" not in event.materialization.metadata
        for event in result.get_asset_materialization_events()
    )
    assert any("dbt Fusion engine does not provide" in record.message for record in caplog.records)


@pytest.mark.fusion
def test_select_from_cli_raises_when_dbt_list_fails(tmp_path: Path) -> None:
    """A failed `dbt list` must not read as an empty selection, or the assets silently vanish."""
    project_dir = tmp_path / "jaffle_shop"
    shutil.copytree(test_fusion_compatible_jaffle_shop_path, project_dir)
    orders = project_dir / "models" / "orders.sql"
    orders.write_text(orders.read_text().replace("ref('stg_orders')", "ref('stg_orders_missing')"))

    with pytest.raises(DagsterDbtCliRuntimeError, match="stg_orders_missing"):
        _select_unique_ids_from_cli(
            select="fqn:*", exclude="", selector="", project=DbtProject(project_dir)
        )


@pytest.mark.fusion
def test_select_from_cli_leaves_no_target_directory(tmp_path: Path) -> None:
    """Selecting with `dbt list` runs on every definitions load, so it must not leave a
    <project>/target/<invocation-id>/ directory behind each time.
    """
    project_dir = tmp_path / "jaffle_shop"
    shutil.copytree(test_fusion_compatible_jaffle_shop_path, project_dir)
    project = DbtProject(project_dir)
    target_dir = project_dir / "target"

    def target_entries() -> set[str]:
        return {p.name for p in target_dir.iterdir()} if target_dir.exists() else set()

    before = target_entries()
    for _ in range(2):
        unique_ids = _select_unique_ids_from_cli(
            select="fqn:*", exclude="", selector="", project=project
        )
        assert unique_ids

    assert target_entries() == before


@pytest.mark.fusion
@pytest.mark.parametrize(
    "exclude, selection, expected_unit_tests",
    [
        # without the exclude, dbt runs the unit test on `customers` alongside the model
        (None, dg.AssetSelection.assets("customers").upstream(), ["test_first_order"]),
        ("resource_type:unit_test", None, []),
        ("resource_type:unit_test", dg.AssetSelection.assets("customers").upstream(), []),
    ],
    ids=["subset-no-exclude", "full", "subset"],
)
def test_exclude_unit_tests(
    project: DbtProject,
    exclude: str | None,
    selection: dg.AssetSelection | None,
    expected_unit_tests: list[str],
) -> None:
    unit_tests_run: list[str] = []

    @dbt_assets(manifest=project.manifest_path, project=project, exclude=exclude)
    def the_assets(context: dg.AssetExecutionContext, dbt: DbtCliResource):
        dbt_cli_invocation = dbt.cli(["build"], context=context)
        yield from dbt_cli_invocation.stream()

        run_results = dbt_cli_invocation.get_artifact("run_results.json")
        unit_tests_run.extend(
            result["unique_id"].split(".")[-1]
            for result in run_results["results"]
            if result["unique_id"].startswith("unit_test.")
        )

    result = dg.materialize(
        [the_assets],
        resources={"dbt": DbtCliResource(project_dir=project.project_dir)},
        selection=selection,
    )
    assert result.success
    assert unit_tests_run == expected_unit_tests
