import shutil
import tempfile
from collections.abc import Iterator
from pathlib import Path
from unittest.mock import patch

import pytest
from dagster import AssetKey
from dagster._core.instance_for_test import instance_for_test
from dagster._core.test_utils import ensure_dagster_tests_import
from dagster._utils.env import environ
from dagster._utils.test.definitions import scoped_definitions_load_context
from dagster_dbt import DbtProject, DbtProjectComponent
from dagster_dbt.components.dbt_component_utils import (
    DagsterDbtComponentTranslatorSettings,
)

ensure_dagster_tests_import()

from dagster_tests.components_tests.integration_tests.component_loader import (
    load_test_component_defs,
)
from dagster_tests.components_tests.utils import build_component_defs_for_test

STUB_LOCATION_PATH = (
    Path(__file__).parent / "code_locations" / "templated_custom_keys_dbt_project_location"
)
COMPONENT_RELPATH = "defs/jaffle_shop_dbt"

JAFFLE_SHOP_KEYS = {
    AssetKey("customers"),
    AssetKey("orders"),
    AssetKey("raw_customers"),
    AssetKey("raw_orders"),
    AssetKey("raw_payments"),
    AssetKey("stg_customers"),
    AssetKey("stg_orders"),
    AssetKey("stg_payments"),
}

JAFFLE_SHOP_KEYS_WITH_PREFIX = {
    AssetKey(["some_prefix", "customers"]),
    AssetKey(["some_prefix", "orders"]),
    AssetKey(["some_prefix", "raw_customers"]),
    AssetKey(["some_prefix", "raw_orders"]),
    AssetKey(["some_prefix", "raw_payments"]),
    AssetKey(["some_prefix", "stg_customers"]),
    AssetKey(["some_prefix", "stg_orders"]),
    AssetKey(["some_prefix", "stg_payments"]),
}


@pytest.fixture(autouse=True)
def _setup() -> Iterator:
    with (
        instance_for_test() as instance,
        scoped_definitions_load_context(),
        # this file doesn't use `create_defs_folder_sandbox` so we need to mock out the local_state_dir
        tempfile.TemporaryDirectory() as temp_dir,
        patch(
            "dagster.components.utils.project_paths.get_local_defs_state_dir",
            return_value=Path(temp_dir),
        ),
    ):
        yield instance


@pytest.fixture(scope="module")
def dbt_path() -> Iterator[Path]:
    with tempfile.TemporaryDirectory() as temp_dir:
        shutil.copytree(STUB_LOCATION_PATH, temp_dir, dirs_exist_ok=True)
        # make sure a manifest.json file is created
        dbt_path = Path(temp_dir) / "defs/jaffle_shop_dbt/jaffle_shop"
        project = DbtProject(dbt_path)
        project.preparer.prepare(project)
        yield dbt_path


def test_python_attributes_node_rename(dbt_path: Path) -> None:
    defs = build_component_defs_for_test(
        DbtProjectComponent,
        {
            "project": str(dbt_path),
            "translation": {"key": "some_prefix/{{ node.name }}"},
        },
    )
    assert defs.resolve_asset_graph().get_all_asset_keys() == JAFFLE_SHOP_KEYS_WITH_PREFIX


def test_python_attributes_group(dbt_path: Path) -> None:
    defs = build_component_defs_for_test(
        DbtProjectComponent,
        {
            "project": str(dbt_path),
            "translation": {"group_name": "some_group"},
        },
    )
    assert defs.resolve_asset_graph().get_all_asset_keys() == JAFFLE_SHOP_KEYS
    for key in JAFFLE_SHOP_KEYS:
        assert defs.resolve_assets_def(key).get_asset_spec(key).group_name == "some_group"


def test_load_from_path(dbt_path: Path) -> None:
    with instance_for_test(), load_test_component_defs(dbt_path.parent.parent.parent) as defs:
        assert defs.resolve_asset_graph().get_all_asset_keys() == JAFFLE_SHOP_KEYS_WITH_PREFIX


def test_render_vars_root(dbt_path: Path) -> None:
    with environ({"GROUP_AS_ENV": "group_in_env"}):
        defs = build_component_defs_for_test(
            DbtProjectComponent,
            {
                "project": str(dbt_path),
                "translation": {"group_name": "{{ env.GROUP_AS_ENV }}"},
            },
        )
        assert defs.resolve_asset_graph().get_all_asset_keys() == JAFFLE_SHOP_KEYS
        for key in JAFFLE_SHOP_KEYS:
            assert defs.resolve_assets_def(key).get_asset_spec(key).group_name == "group_in_env"


def test_render_vars_asset_key(dbt_path: Path) -> None:
    with environ({"ASSET_KEY_PREFIX": "some_prefix"}):
        defs = build_component_defs_for_test(
            DbtProjectComponent,
            {
                "project": str(dbt_path),
                "translation": {
                    "key": "{{ env.ASSET_KEY_PREFIX }}/{{ node.name }}",
                },
            },
        )
        assert defs.resolve_asset_graph().get_all_asset_keys() == JAFFLE_SHOP_KEYS_WITH_PREFIX


def test_translation_preserves_meta_dagster_asset_key(tmp_path: Path) -> None:
    """meta.dagster.asset_key on a dbt source/node is not overridden by translation key_prefix."""
    (tmp_path / "dbt_project.yml").write_text("name: proj\n")
    component = DbtProjectComponent(
        project=DbtProject(project_dir=tmp_path),
        translation=lambda spec, _props: spec.replace_attributes(
            key=spec.key.with_prefix("translated_prefix"),
            group_name="translated_group",
        ),
        translation_settings=DagsterDbtComponentTranslatorSettings(enable_code_references=False),
    )
    translator = component.translator
    manifest = {
        "sources": {
            "source.proj.raw.users": {
                "unique_id": "source.proj.raw.users",
                "resource_type": "source",
                "source_name": "raw",
                "name": "users",
                "schema": "raw",
                "config": {"meta": {"dagster": {"asset_key": ["your_source_asset"]}}},
                "meta": {},
                "tags": [],
            },
            "source.proj.raw.events": {
                "unique_id": "source.proj.raw.events",
                "resource_type": "source",
                "source_name": "raw",
                "name": "events",
                "schema": "raw",
                "config": {},
                "meta": {"dagster": {"asset_key": ["events_top_level_meta"]}},
                "tags": [],
            },
        },
        "nodes": {
            "model.proj.stg_users": {
                "unique_id": "model.proj.stg_users",
                "resource_type": "model",
                "name": "stg_users",
                "schema": "staging",
                "config": {},
                "meta": {},
                "tags": [],
                "depends_on": {"nodes": ["source.proj.raw.users"]},
            }
        },
    }

    source_spec = translator.get_asset_spec(manifest, "source.proj.raw.users", None)
    events_spec = translator.get_asset_spec(manifest, "source.proj.raw.events", None)
    model_spec = translator.get_asset_spec(manifest, "model.proj.stg_users", None)

    assert source_spec.key == AssetKey(["your_source_asset"])
    assert source_spec.group_name == "translated_group"
    assert events_spec.key == AssetKey(["events_top_level_meta"])
    assert events_spec.group_name == "translated_group"
    assert model_spec.key == AssetKey(["translated_prefix", "stg_users"])
    assert [dep.asset_key for dep in model_spec.deps] == [AssetKey(["your_source_asset"])]
