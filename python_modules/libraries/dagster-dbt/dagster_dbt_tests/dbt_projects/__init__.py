from pathlib import Path

from dagster_dbt.compat import DBT_PYTHON_VERSION

# The PyPI `dbt` package (dbt v2, the Fusion engine) ships no `dbt.version`; dbt-core does.
IS_FUSION = DBT_PYTHON_VERSION is None

projects_path = Path(__file__).joinpath("..").resolve()
fusion_compatible_projects_path = projects_path.joinpath("fusion_compatible")

# The dbt Fusion engine rejects YAML shapes that dbt Core <1.10 still requires (unprefixed
# `materialized` in dbt_project.yml, generic-test args outside `arguments:`), so projects
# exercised on both engines keep a Fusion-format copy under `fusion_compatible/`.
FUSION_COMPATIBLE_PROJECTS = frozenset(
    {
        "jaffle_shop",
        "test_dagster_asset_checks",
        "test_dagster_dbt_alias",
        "test_dagster_dbt_colliding_tests",
        "test_dagster_dbt_functions",
        "test_dagster_dbt_source_freshness",
        "test_dagster_exceptions",
    }
)


def _project_path(name: str) -> Path:
    if IS_FUSION and name in FUSION_COMPATIBLE_PROJECTS:
        return fusion_compatible_projects_path.joinpath(name)
    return projects_path.joinpath(name)


test_jaffle_shop_path = _project_path("jaffle_shop")
test_fusion_compatible_jaffle_shop_path = fusion_compatible_projects_path.joinpath("jaffle_shop")
test_pre_packaged_jaffle_shop_path = projects_path.joinpath("pre_packaged_jaffle_shop")
test_asset_checks_path = _project_path("test_dagster_asset_checks")
test_asset_key_exceptions_path = projects_path.joinpath("test_dagster_asset_key_exceptions")
test_dbt_alias_path = _project_path("test_dagster_dbt_alias")
test_dbt_colliding_tests_path = _project_path("test_dagster_dbt_colliding_tests")
test_dbt_functions_path = _project_path("test_dagster_dbt_functions")
test_dbt_model_versions_path = projects_path.joinpath("test_dagster_dbt_model_versions")
test_dbt_python_interleaving_path = projects_path.joinpath("test_dagster_dbt_python_interleaving")
test_dbt_semantic_models_path = projects_path.joinpath("test_dagster_dbt_semantic_models")
test_dbt_source_freshness_path = _project_path("test_dagster_dbt_source_freshness")
test_dbt_snapshot_path = projects_path.joinpath("test_dagster_dbt_snapshot")
test_dbt_unit_tests_path = projects_path.joinpath("test_dagster_dbt_unit_tests")
test_duplicate_source_asset_key_path = projects_path.joinpath(
    "test_dagster_duplicate_source_asset_key"
)
test_exceptions_path = _project_path("test_dagster_exceptions")
test_meta_config_path = projects_path.joinpath("test_dagster_meta_config")
test_metadata_path = projects_path.joinpath("test_dagster_metadata")
test_last_update_freshness_path = projects_path.joinpath("test_dagster_last_update_freshness")
test_last_update_freshness_multiple_assets_defs_path = projects_path.joinpath(
    "test_dagster_last_update_freshness_multiple_assets_defs"
)
test_time_partition_freshness_path = projects_path.joinpath("test_dagster_time_partition_freshness")
test_time_partition_freshness_multiple_assets_defs_path = projects_path.joinpath(
    "test_dagster_time_partition_freshness_multiple_assets_defs"
)
test_dagster_dbt_mixed_freshness_path = projects_path.joinpath("test_dagster_dbt_mixed_freshness")
test_jaffle_with_profile_vars_path = projects_path.joinpath("test_jaffle_with_profile_vars")
test_dependencies_path = projects_path.joinpath("test_dagster_dbt_dependencies")
test_asset_key_prefix_path = projects_path.joinpath("test_dagster_asset_key_prefix")
