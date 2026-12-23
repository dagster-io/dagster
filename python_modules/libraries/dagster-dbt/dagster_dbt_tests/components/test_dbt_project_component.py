import json
import os
import shutil
import stat
import tempfile
from collections.abc import Callable, Iterator, Mapping
from dataclasses import dataclass
from functools import cached_property
from pathlib import Path
from typing import Any
from unittest.mock import MagicMock, patch

import dagster as dg
import pytest
from click.testing import CliRunner
from dagster import AssetKey, AssetSpec, BackfillPolicy
from dagster._core.definitions.assets.definition.asset_spec import (
    SYSTEM_METADATA_KEY_AUTO_CREATED_STUB_ASSET,
)
from dagster._core.definitions.backfill_policy import BackfillPolicyType
from dagster._core.definitions.metadata.source_code import (
    CodeReferencesMetadataValue,
    LocalFileCodeReference,
)
from dagster._core.instance_for_test import instance_for_test
from dagster._core.test_utils import ensure_dagster_tests_import, new_cwd
from dagster._utils.env import environ
from dagster._utils.test.definitions import scoped_definitions_load_context
from dagster.components.core.component_tree import ComponentTree
from dagster.components.core.load_defs import build_component_defs
from dagster.components.resolved.context import ResolutionContext
from dagster.components.resolved.core_models import AssetAttributesModel, OpSpec
from dagster.components.testing.test_cases import TestOpCustomization, TestTranslation
from dagster.components.testing.utils import create_defs_folder_sandbox
from dagster_dbt import DbtCliResource, DbtProject, DbtProjectComponent
from dagster_dbt.asset_utils import build_dbt_specs
from dagster_dbt.cli.app import project_app_typer_click_object
from dagster_dbt.compat import DBT_PYTHON_VERSION
from dagster_dbt.components.dbt_project.component import (
    DbtProjectArgs,
    DbtProjectComponentTranslator,
    _set_resolution_context,
    get_projects_from_dbt_component,
)
from dagster_dbt.dagster_dbt_translator import DagsterDbtTranslator
from dagster_dbt.dbt_project import DagsterDbtProjectPreparer
from dagster_dbt.dbt_project_manager import DbtProjectArgsManager
from dagster_dbt_tests.dbt_projects import (
    IS_FUSION,
    test_dbt_unit_tests_path,
    test_fusion_compatible_jaffle_shop_path,
    test_metadata_path,
)
from dagster_dg_cli.cli import cli as dg_cli
from dagster_shared import check
from packaging import version

ensure_dagster_tests_import()
from dagster_tests.components_tests.integration_tests.component_loader import (
    load_test_component_defs,
)
from dagster_tests.components_tests.utils import (
    build_component_defs_for_test,
    create_project_from_components,
    load_component_for_test,
)

pytestmark = pytest.mark.dbt2

STUB_LOCATION_PATH = Path(__file__).parent / "code_locations" / "dbt_project_location"
COMPONENT_RELPATH = "defs/jaffle_shop_dbt"


def copy_jaffle_shop_location(src: Path, dst: Path) -> Path:
    """Copy a code location that embeds jaffle_shop, swapping in the Fusion-format project
    under dbt v2 (see `dagster_dbt_tests.dbt_projects`). Returns the dbt project path.
    """
    shutil.copytree(src, dst, dirs_exist_ok=True)
    dbt_path = dst / "defs/jaffle_shop_dbt/jaffle_shop"
    if IS_FUSION:
        shutil.rmtree(dbt_path)
        shutil.copytree(
            test_fusion_compatible_jaffle_shop_path,
            dbt_path,
            ignore=shutil.ignore_patterns("target", "dbt_packages", "logs", "*.duckdb*"),
        )
    return dbt_path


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
        dbt_path = copy_jaffle_shop_location(STUB_LOCATION_PATH, Path(temp_dir))
        # make sure a manifest.json file is created
        project = DbtProject(dbt_path)
        project.preparer.prepare(project)
        yield dbt_path


@pytest.fixture(scope="function")
def tmp_dbt_path() -> Iterator[Path]:
    with tempfile.TemporaryDirectory() as temp_dir:
        yield copy_jaffle_shop_location(STUB_LOCATION_PATH, Path(temp_dir))


class TestDbtOpCustomization(TestOpCustomization):
    def test_translation(
        self, attributes: Mapping[str, Any], assertion: Callable[[OpSpec], bool], dbt_path
    ) -> None:
        component = load_component_for_test(
            DbtProjectComponent,
            {
                "project": str(dbt_path),
                "op": attributes,
            },
        )
        op = component.op
        assert op
        assert assertion(op)


@pytest.mark.parametrize(
    "backfill_policy", [None, "single_run", "multi_run", "multi_run_with_max_partitions"]
)
def test_python_params(dbt_path: Path, backfill_policy: str | None) -> None:
    backfill_policy_arg = {}
    if backfill_policy == "single_run":
        backfill_policy_arg["backfill_policy"] = {"type": "single_run"}
    elif backfill_policy == "multi_run":
        backfill_policy_arg["backfill_policy"] = {"type": "multi_run"}
    elif backfill_policy == "multi_run_with_max_partitions":
        backfill_policy_arg["backfill_policy"] = {"type": "multi_run", "max_partitions_per_run": 3}

    defs = build_component_defs_for_test(
        DbtProjectComponent,
        {
            "project": str(dbt_path),
            "op": {
                "name": "some_op",
                "tags": {"tag1": "value"},
                **backfill_policy_arg,
            },
        },
    )
    assert defs.resolve_asset_graph().get_all_asset_keys() == JAFFLE_SHOP_KEYS
    assets_def = defs.resolve_assets_def("stg_customers")
    assert assets_def.op.name == "some_op"
    assert assets_def.op.tags["tag1"] == "value"

    # Ensure dbt code references are automatically added to the asset
    refs = check.inst(
        assets_def.metadata_by_key[AssetKey("stg_customers")]["dagster/code_references"],
        CodeReferencesMetadataValue,
    )
    assert len(refs.code_references) == 1
    assert isinstance(refs.code_references[0], LocalFileCodeReference)
    assert refs.code_references[0].file_path.endswith("models/staging/stg_customers.sql")

    if backfill_policy is None:
        assert assets_def.backfill_policy is None
    elif backfill_policy == "single_run":
        assert isinstance(assets_def.backfill_policy, BackfillPolicy)
        assert assets_def.backfill_policy.policy_type == BackfillPolicyType.SINGLE_RUN
    elif backfill_policy == "multi_run":
        assert isinstance(assets_def.backfill_policy, BackfillPolicy)
        assert assets_def.backfill_policy.policy_type == BackfillPolicyType.MULTI_RUN
        assert assets_def.backfill_policy.max_partitions_per_run == 1
    elif backfill_policy == "multi_run_with_max_partitions":
        assert isinstance(assets_def.backfill_policy, BackfillPolicy)
        assert assets_def.backfill_policy.policy_type == BackfillPolicyType.MULTI_RUN
        assert assets_def.backfill_policy.max_partitions_per_run == 3


def test_load_from_path(dbt_path: Path) -> None:
    with load_test_component_defs(dbt_path.parent.parent.parent) as defs:
        assert defs.resolve_asset_graph().get_all_asset_keys() == JAFFLE_SHOP_KEYS

        for asset_node in defs.resolve_asset_graph().asset_nodes:
            assert asset_node.tags["foo"] == "bar"

            assert asset_node.metadata["something"] == 1


def test_project_prepare_cli(dbt_path: Path) -> None:
    src_path = dbt_path.parent.parent.parent
    with create_project_from_components(str(src_path)) as res:
        p, _ = res
        result = CliRunner().invoke(
            project_app_typer_click_object,
            [
                "prepare-and-package",
                "--components",
                str(p),
            ],
        )
        assert result.exit_code == 0

        projects = get_projects_from_dbt_component(p)

        assert projects

        for p in projects:
            assert p.manifest_path.exists()


def test_dbt_subclass_additional_scope_fn(dbt_path: Path) -> None:
    @dataclass
    class DebugDbtProjectComponent(DbtProjectComponent):
        @classmethod
        def get_additional_scope(cls) -> Mapping[str, Any]:
            return {
                "get_tags_for_node": lambda node: {
                    "model_id": str(node.get("name", "")).replace("_", "-")
                }
            }

    defs = build_component_defs_for_test(
        DebugDbtProjectComponent,
        {
            "project": str(dbt_path),
            "translation": {"tags": "{{ get_tags_for_node(node) }}"},
        },
    )
    assets_def = defs.resolve_assets_def(AssetKey("stg_customers"))
    assert assets_def.get_asset_spec(AssetKey("stg_customers")).tags["model_id"] == "stg-customers"


def test_target_path_from_component_string(dbt_path: Path) -> None:
    component = load_component_for_test(
        DbtProjectComponent,
        {
            "project": {
                "project_dir": str(dbt_path),
                "target_path": "tmp_dbt_target",
            }
        },
    )
    assert isinstance(component.dbt_project.target_path, Path)
    assert component.dbt_project.target_path == Path("tmp_dbt_target")


class TestDbtTranslation(TestTranslation):
    def test_translation(
        self,
        dbt_path: Path,
        attributes: Mapping[str, Any],
        assertion: Callable[[AssetSpec], bool],
        key_modifier: Callable[[AssetKey], AssetKey] | None,
    ) -> None:
        defs = build_component_defs_for_test(
            DbtProjectComponent,
            {
                "project": str(dbt_path),
                "translation": attributes,
            },
        )
        key = AssetKey("stg_customers")

        if key_modifier:
            key = key_modifier(key)

        assets_def = defs.resolve_assets_def(key)
        assert assertion(assets_def.get_asset_spec(key))


def test_subselection(dbt_path: Path) -> None:
    defs = build_component_defs_for_test(
        DbtProjectComponent,
        {"project": str(dbt_path), "select": "raw_customers"},
    )
    assert defs.resolve_asset_graph().get_all_asset_keys() == {AssetKey("raw_customers")}


def test_exclude(dbt_path: Path) -> None:
    defs = build_component_defs_for_test(
        DbtProjectComponent,
        {"project": str(dbt_path), "exclude": "customers"},
    )
    assert defs.resolve_asset_graph().get_all_asset_keys() == JAFFLE_SHOP_KEYS - {
        AssetKey("customers")
    }


@pytest.mark.skipif(
    DBT_PYTHON_VERSION is not None and DBT_PYTHON_VERSION < version.parse("1.8.0"),
    reason="dbt unit test support is only available in `dbt-core>=1.8.0`",
)
@pytest.mark.parametrize(
    "exclude, expected_unit_tests",
    [(None, ["test_first_order"]), ("resource_type:unit_test", [])],
    ids=["no-exclude", "exclude"],
)
def test_exclude_unit_tests(
    tmp_path: Path, exclude: str | None, expected_unit_tests: list[str]
) -> None:
    # Both projects have a unit test on `customers`.
    src = test_fusion_compatible_jaffle_shop_path if IS_FUSION else test_dbt_unit_tests_path
    dbt_path = tmp_path / "project"
    shutil.copytree(
        src,
        dbt_path,
        ignore=shutil.ignore_patterns("target", "dbt_packages", "logs", "*.duckdb*"),
    )
    project = DbtProject(dbt_path)
    project.preparer.prepare(project)

    unit_tests_run: list[str] = []

    class RecordingDbtProjectComponent(DbtProjectComponent):
        def execute(self, context: dg.AssetExecutionContext, dbt: DbtCliResource) -> Iterator:
            dbt_cli_invocation = dbt.cli(self.get_cli_args(context), context=context)
            yield from dbt_cli_invocation.stream()
            run_results = dbt_cli_invocation.get_artifact("run_results.json")
            unit_tests_run.extend(
                result["unique_id"].split(".")[-1]
                for result in run_results["results"]
                if result["unique_id"].startswith("unit_test.")
            )

    defs = build_component_defs_for_test(
        RecordingDbtProjectComponent,
        {"project": str(dbt_path), **({"exclude": exclude} if exclude else {})},
    )

    job = defs.get_implicit_global_asset_job_def()
    # the subset leaves out `orders`; the full run first builds the tables it reads
    subset = dg.AssetSelection.assets("customers").upstream().resolve(defs.resolve_asset_graph())
    with instance_for_test() as instance:
        for asset_selection in [None, list(subset)]:
            unit_tests_run.clear()
            result = job.execute_in_process(instance=instance, asset_selection=asset_selection)
            assert result.success
            assert unit_tests_run == expected_unit_tests


DEPENDENCY_ON_DBT_PROJECT_LOCATION_PATH = (
    Path(__file__).parent / "code_locations" / "dependency_on_dbt_project_location"
)


def test_dependency_on_dbt_project(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    location_path = tmp_path / DEPENDENCY_ON_DBT_PROJECT_LOCATION_PATH.name
    dbt_path = copy_jaffle_shop_location(DEPENDENCY_ON_DBT_PROJECT_LOCATION_PATH, location_path)
    # Ensure the location is an importable python module
    monkeypatch.syspath_prepend(str(location_path.parent))

    # there's an order of operations issue here, wherein the dependency on the dbt project only
    # loads the component (and doesn't build definitions), but the dbt project only ensures that
    # the manifest exists during the build process. we should figure out a more systemtic way to
    # fix this issue.
    project = DbtProject(dbt_path)
    project.preparer.prepare(project)

    defs = build_component_defs(location_path / "defs")

    assert AssetKey("downstream_of_customers") in defs.resolve_asset_graph().get_all_asset_keys()
    downstream_of_customers_def = defs.resolve_assets_def("downstream_of_customers")
    assert set(downstream_of_customers_def.asset_deps[AssetKey("downstream_of_customers")]) == {
        AssetKey("customers")
    }

    assert (
        AssetKey("downstream_of_customers_two") in defs.resolve_asset_graph().get_all_asset_keys()
    )
    downstream_of_customers_two_def = defs.resolve_assets_def("downstream_of_customers_two")
    assert set(
        downstream_of_customers_two_def.asset_deps[AssetKey("downstream_of_customers_two")]
    ) == {AssetKey("customers")}

    assert defs.resolve_job_def("run_customers")
    assert defs.resolve_schedule_def("run_customers_schedule")


def test_spec_is_available_in_scope(dbt_path: Path) -> None:
    defs = build_component_defs_for_test(
        DbtProjectComponent,
        {
            "project": str(dbt_path),
            "translation": {"metadata": {"asset_key": "{{ spec.key.path }}"}},
        },
    )
    assets_def = defs.resolve_assets_def(AssetKey("stg_customers"))
    assert assets_def.get_asset_spec(AssetKey("stg_customers")).metadata["asset_key"] == [
        "stg_customers"
    ]


def map_spec(spec: AssetSpec) -> AssetSpec:
    return spec.replace_attributes(tags={"is_custom_spec": "yes"})


def map_spec_to_attributes(spec: AssetSpec):
    return AssetAttributesModel(tags={"is_custom_spec": "yes"})


def map_spec_to_attributes_dict(spec: AssetSpec) -> dict[str, Any]:
    return {"tags": {"is_custom_spec": "yes"}}


@pytest.mark.parametrize("map_fn", [map_spec, map_spec_to_attributes, map_spec_to_attributes_dict])
def test_udf_map_spec(dbt_path: Path, map_fn: Callable[[AssetSpec], Any]) -> None:
    @dataclass
    class DebugDbtProjectComponent(DbtProjectComponent):
        @classmethod
        def get_additional_scope(cls) -> Mapping[str, Any]:
            return {"map_spec": map_fn}

    defs = build_component_defs_for_test(
        DebugDbtProjectComponent,
        {
            "project": str(dbt_path),
            "translation": "{{ map_spec(spec) }}",
        },
    )
    assets_def = defs.resolve_assets_def(AssetKey("stg_customers"))
    assert assets_def.get_asset_spec(AssetKey("stg_customers")).tags["is_custom_spec"] == "yes"


def test_state_path(
    dbt_path: Path,
) -> None:
    comp = load_component_for_test(
        DbtProjectComponent,
        {
            "project": {
                "project_dir": str(dbt_path),
                "state_path": "state",
                "profile": "profile",
                "target": "target",
            },
        },
    )
    state_path = comp.dbt_project.state_path
    assert state_path
    assert Path(state_path).resolve().relative_to(dbt_path.resolve())
    assert comp.dbt_project.state_path
    assert comp.dbt_project.state_path.resolve() == Path(state_path).resolve()
    assert comp.dbt_project.target == "target"
    assert comp.dbt_project.profile == "profile"


@pytest.mark.parametrize(
    ["cli_args", "expected_args"],
    [
        (
            None,
            [
                "build",
            ],
        ),
        (
            ["build", "--foo"],
            ["build", "--foo"],
        ),
        (
            [
                "run",
                {
                    "--vars": {
                        "start_date": "{{ partition_key_range.start }}",
                        "end_date": "{{ foo }}",
                    }
                },
                {"--threads": 2},
            ],
            [
                "run",
                "--vars",
                '{"start_date": "2021-01-01", "end_date": "2021-01-01"}',
                "--threads",
                "2",
            ],
        ),
    ],
)
def test_cli_args(dbt_path: Path, cli_args: list[str] | None, expected_args: list[str]) -> None:
    args = {"cli_args": cli_args} if cli_args else {}

    comp = load_component_for_test(
        DbtProjectComponent,
        {"project": str(dbt_path), **args},
    )
    with (
        dg.build_asset_context(
            partition_key_range=dg.PartitionKeyRange(start="2021-01-01", end="2021-01-01"),
        ) as context,
        _set_resolution_context(ResolutionContext.default().with_scope(foo="2021-01-01")),
    ):
        assert comp.get_cli_args(context) == expected_args


def test_python_interface(dbt_path: Path):
    context = ComponentTree.for_test().load_context
    assert DbtProjectComponent(
        project=DbtProject(dbt_path),
    ).build_defs(context)

    defs = DbtProjectComponent(
        project=DbtProject(dbt_path),
        translation=lambda spec, _: spec.replace_attributes(tags={"python": "rules"}),
    ).build_defs(context)
    assets_def = defs.resolve_assets_def(AssetKey("stg_customers"))
    assert assets_def.get_asset_spec(AssetKey("stg_customers")).tags["python"] == "rules"


def test_settings(dbt_path: Path):
    c = DbtProjectComponent.resolve_from_yaml(f"""
project: {dbt_path!s}
translation_settings:
    enable_source_tests_as_checks: True
    """)
    assert c.translator.settings.enable_source_tests_as_checks

    c = DbtProjectComponent.resolve_from_yaml(f"""
project: {dbt_path!s}
translation:
    group_name: bark
translation_settings:
    enable_source_tests_as_checks: True
    """)
    assert c.translator.settings.enable_source_tests_as_checks


def test_resolution(dbt_path: Path):
    with environ({"DBT_TARGET": "prod"}):
        target = """target: "{{ env.DBT_TARGET }}" """
        c = DbtProjectComponent.resolve_from_yaml(f"""
project:
  project_dir: {dbt_path!s}
  {target}
        """)
    assert c.dbt_project.target == "prod"


def test_disable_prep_if_dev(dbt_path: Path):
    c = DbtProjectComponent.resolve_from_yaml(f"""
project: {dbt_path!s}
prepare_if_dev: False
    """)
    assert not c.prepare_if_dev


def test_subclass_override_get_asset_spec(dbt_path: Path) -> None:
    """Test that we can subclass DbtProjectComponent and override get_asset_spec method."""

    @dataclass
    class CustomDbtProjectComponent(DbtProjectComponent):
        def get_asset_spec(
            self, manifest: Mapping[str, Any], unique_id: str, project: DbtProject | None
        ) -> dg.AssetSpec:
            # Get the base asset spec from the parent implementation
            base_spec = super().get_asset_spec(manifest, unique_id, project)

            # Add custom tags to demonstrate the override works
            custom_tags = {
                "custom_override": "true",
                "model_name": manifest["nodes"][unique_id]["name"],
            }

            # Return the spec with our custom modifications
            return base_spec.replace_attributes(tags={**base_spec.tags, **custom_tags})

    defs = build_component_defs_for_test(CustomDbtProjectComponent, {"project": str(dbt_path)})

    # Test that our custom get_asset_spec method is being used
    assets_def = defs.resolve_assets_def(AssetKey("stg_customers"))
    asset_spec = assets_def.get_asset_spec(AssetKey("stg_customers"))

    # Verify that our custom tags were added
    assert asset_spec.tags["custom_override"] == "true"
    assert asset_spec.tags["model_name"] == "stg_customers"
    # Verify code references are still added automatically
    refs = check.inst(
        assets_def.metadata_by_key[AssetKey("stg_customers")]["dagster/code_references"],
        CodeReferencesMetadataValue,
    )
    assert len(refs.code_references) == 1
    assert isinstance(refs.code_references[0], LocalFileCodeReference)
    assert refs.code_references[0].file_path.endswith("models/staging/stg_customers.sql")

    # Verify that the base functionality still works (e.g., original metadata is preserved)
    assert "dagster-dbt/materialization_type" in asset_spec.metadata
    assert "dagster/table_name" in asset_spec.metadata

    # Test with another asset to ensure it works across different models
    assets_def_orders = defs.resolve_assets_def(AssetKey("stg_orders"))
    asset_spec_orders = assets_def_orders.get_asset_spec(AssetKey("stg_orders"))

    assert asset_spec_orders.tags["custom_override"] == "true"
    assert asset_spec_orders.tags["model_name"] == "stg_orders"


def test_subclass_override_get_asset_spec_translator_metadata(dbt_path: Path) -> None:
    """Regression test: when get_asset_spec is overridden to change asset keys, the
    DAGSTER_DBT_TRANSLATOR_METADATA_KEY embedded in specs must point to
    DbtProjectComponentTranslator, not a plain DagsterDbtTranslator. Otherwise execution
    yields outputs with unprefixed names that don't match the prefixed spec keys.
    """
    from dagster_dbt.asset_utils import DAGSTER_DBT_TRANSLATOR_METADATA_KEY
    from dagster_dbt.components.dbt_project.component import DbtProjectComponentTranslator

    @dataclass
    class PrefixedKeyComponent(DbtProjectComponent):
        def get_asset_spec(
            self, manifest: Mapping[str, Any], unique_id: str, project: DbtProject | None
        ) -> dg.AssetSpec:
            base_spec = super().get_asset_spec(manifest, unique_id, project)
            new_key = dg.AssetKey(["my_db", "my_schema"] + list(base_spec.key.path))
            return base_spec.replace_attributes(key=new_key)

    defs = build_component_defs_for_test(PrefixedKeyComponent, {"project": str(dbt_path)})

    prefixed_key = dg.AssetKey(["my_db", "my_schema", "stg_customers"])
    assets_def = defs.resolve_assets_def(prefixed_key)
    spec = assets_def.get_asset_spec(prefixed_key)

    translator = spec.metadata.get(DAGSTER_DBT_TRANSLATOR_METADATA_KEY)
    assert isinstance(translator, DbtProjectComponentTranslator), (
        f"Expected DbtProjectComponentTranslator in spec metadata, got {type(translator)}. "
        "This means execution will derive output names using the base translator, causing a "
        "mismatch with the prefixed keys registered at definition time."
    )

    # Verify dep keys are also prefixed by the subclass override
    dep_keys = {dep.asset_key for dep in spec.deps}
    for dep_key in dep_keys:
        assert dep_key.path[:2] == ["my_db", "my_schema"], (
            f"Expected dep key {dep_key} to have ['my_db', 'my_schema'] prefix"
        )

    # Also verify via YAML translation path
    defs_yaml = build_component_defs_for_test(
        DbtProjectComponent,
        {
            "project": str(dbt_path),
            "translation": {"key": "my_db/my_schema/{{ node.name }}"},
        },
    )

    yaml_prefixed_key = dg.AssetKey(["my_db", "my_schema", "stg_customers"])
    yaml_assets_def = defs_yaml.resolve_assets_def(yaml_prefixed_key)
    yaml_spec = yaml_assets_def.get_asset_spec(yaml_prefixed_key)

    yaml_translator = yaml_spec.metadata.get(DAGSTER_DBT_TRANSLATOR_METADATA_KEY)
    assert isinstance(yaml_translator, DbtProjectComponentTranslator), (
        f"Expected DbtProjectComponentTranslator in spec metadata (YAML path), got {type(yaml_translator)}."
    )


def test_subclass_with_yaml_translation_translates_dep_keys(dbt_path: Path) -> None:
    """YAML translation applied through a subclass must translate both asset keys AND their
    upstream dependency keys.
    """

    @dataclass
    class TaggingDbtComponent(DbtProjectComponent):
        def get_asset_spec(
            self, manifest: Mapping[str, Any], unique_id: str, project: DbtProject | None
        ) -> dg.AssetSpec:
            base_spec = super().get_asset_spec(manifest, unique_id, project)
            return base_spec.replace_attributes(tags={**base_spec.tags, "custom": "true"})

    defs = build_component_defs_for_test(
        TaggingDbtComponent,
        {
            "project": str(dbt_path),
            "translation": {"key": "my_prefix/{{ node.name }}"},
        },
    )

    # Verify all asset keys are translated with the prefix
    all_keys = defs.resolve_asset_graph().get_all_asset_keys()
    for key in all_keys:
        assert key.path[0] == "my_prefix", f"Asset key {key} missing prefix"

    # Verify that stg_customers depends on translated (prefixed) raw_customers,
    # not the untranslated version
    stg_key = AssetKey(["my_prefix", "stg_customers"])
    assets_def = defs.resolve_assets_def(stg_key)
    spec = assets_def.get_asset_spec(stg_key)
    dep_keys = {dep.asset_key for dep in spec.deps}
    assert AssetKey(["my_prefix", "raw_customers"]) in dep_keys, (
        f"Expected translated dep key ['my_prefix', 'raw_customers'], got {dep_keys}"
    )
    assert AssetKey("raw_customers") not in dep_keys, (
        "Dep key 'raw_customers' should be translated to ['my_prefix', 'raw_customers']"
    )

    # Verify custom tag was applied by the subclass
    assert spec.tags["custom"] == "true"


def test_key_changes_propagate_to_deps_and_checks(dbt_path: Path) -> None:
    """Per-node key changes from a `get_asset_spec` override or YAML `translation` must be
    reflected in upstream deps and asset checks, so lineage stays connected.
    """

    @dataclass
    class FqnKeyComponent(DbtProjectComponent):
        def get_asset_spec(
            self, manifest: Mapping[str, Any], unique_id: str, project: DbtProject | None
        ) -> dg.AssetSpec:
            base_spec = super().get_asset_spec(manifest, unique_id, project)
            fqn = self.get_resource_props(manifest, unique_id)["fqn"]
            return base_spec.replace_attributes(
                key=dg.AssetKey(["custom_dbt", *fqn[1:-1], *base_spec.key.path])
            )

        # Overriding with a passthrough routes checks through the component's super() path.
        def get_asset_check_spec(
            self,
            asset_spec: dg.AssetSpec,
            manifest: Mapping[str, Any],
            unique_id: str,
            project: DbtProject | None,
        ) -> dg.AssetCheckSpec | None:
            return super().get_asset_check_spec(asset_spec, manifest, unique_id, project)

    baseline_defs = build_component_defs_for_test(DbtProjectComponent, {"project": str(dbt_path)})
    baseline_checks = _all_check_specs(baseline_defs)
    assert baseline_checks

    for defs, expected_key in [
        (
            build_component_defs_for_test(FqnKeyComponent, {"project": str(dbt_path)}),
            AssetKey(["custom_dbt", "staging", "stg_customers"]),
        ),
        (
            build_component_defs_for_test(
                DbtProjectComponent,
                {
                    "project": str(dbt_path),
                    "translation": {"key": "{{ node.resource_type }}/{{ node.name }}"},
                },
            ),
            AssetKey(["model", "stg_customers"]),
        ),
    ]:
        specs = [spec for a in _assets_defs(defs) for spec in a.specs]
        spec_keys = {spec.key for spec in specs}
        assert expected_key in spec_keys

        dep_keys = {dep.asset_key for spec in specs for dep in spec.deps}
        assert dep_keys
        assert dep_keys <= spec_keys, f"Deps on missing assets: {dep_keys - spec_keys}"

        check_specs = _all_check_specs(defs)
        assert len(check_specs) == len(baseline_checks)
        assert {c.asset_key for c in check_specs} <= spec_keys
        check_dep_keys = {d.asset_key for c in check_specs for d in c.additional_deps}
        assert check_dep_keys
        assert check_dep_keys <= spec_keys


def test_key_changes_propagate_to_partitioned_self_dep(dbt_path: Path) -> None:
    """A self-dependent model's self-dep must use the asset's own key after a `get_asset_spec`
    override or YAML `translation` changes it.
    """
    self_mapping = dg.TimeWindowPartitionMapping(start_offset=-1, end_offset=-1)

    class SelfDepTranslator(DbtProjectComponentTranslator):
        def get_partitions_def(self, dbt_resource_props):
            return dg.DailyPartitionsDefinition(start_date="2024-01-01")

        def get_partition_mapping(self, dbt_resource_props, dbt_parent_resource_props):
            if dbt_resource_props == dbt_parent_resource_props:
                return self_mapping
            return None

    @dataclass
    class SelfDepComponent(DbtProjectComponent):
        @cached_property
        def translator(self) -> DagsterDbtTranslator:
            return SelfDepTranslator(self, self.translation_settings)

    @dataclass
    class PrefixedSelfDepComponent(SelfDepComponent):
        def get_asset_spec(
            self, manifest: Mapping[str, Any], unique_id: str, project: DbtProject | None
        ) -> dg.AssetSpec:
            base_spec = super().get_asset_spec(manifest, unique_id, project)
            return base_spec.replace_attributes(key=base_spec.key.with_prefix("custom"))

    unique_id = "model.jaffle_shop.customers"
    for component in [
        load_component_for_test(PrefixedSelfDepComponent, {"project": str(dbt_path)}),
        load_component_for_test(
            SelfDepComponent,
            {"project": str(dbt_path), "translation": {"key_prefix": "custom"}},
        ),
    ]:
        project = component.dbt_project
        manifest = json.loads(project.manifest_path.read_text())
        manifest["nodes"][unique_id]["meta"] = {"dagster": {"has_self_dependency": True}}

        specs, _ = build_dbt_specs(
            translator=component.translator,
            manifest=manifest,
            select="fqn:*",
            exclude="",
            selector="",
            io_manager_key=None,
            project=project,
        )
        spec = next(s for s in specs if s.key == AssetKey(["custom", "customers"]))
        self_deps = [dep for dep in spec.deps if dep.partition_mapping == self_mapping]
        assert [dep.asset_key for dep in self_deps] == [spec.key]
        assert all(dep.asset_key.has_prefix(["custom"]) for dep in spec.deps)


def test_basic_component_dev_mode(tmp_dbt_path: Path) -> None:
    with (
        instance_for_test(),
        create_defs_folder_sandbox() as sandbox,
        environ({"DAGSTER_IS_DEV_CLI": "1"}),
    ):
        defs_path = sandbox.scaffold_component(
            component_cls=DbtProjectComponent,
            defs_yaml_contents={
                "type": "dagster_dbt.DbtProjectComponent",
                "attributes": {
                    "project": {"project_dir": str(tmp_dbt_path)},
                },
            },
            defs_path="dbt",
        )

        with (
            scoped_definitions_load_context() as load_context,
            sandbox.load_component_and_build_defs(defs_path=defs_path) as (component, defs),
        ):
            assert isinstance(component, DbtProjectComponent)

            # make sure assets are still loaded even though original project dir is gone
            specs = defs.resolve_all_asset_specs()
            assert len(specs) > 0

            # Verify we have the expected assets from jaffle_shop
            asset_keys = {spec.key for spec in specs}
            assert dg.AssetKey("customers") in asset_keys
            assert dg.AssetKey("orders") in asset_keys

            # Verify the state key was accessed
            assert load_context.accessed_defs_state_info is not None

            expected_key = "DbtProjectComponent[jaffle_shop]"
            assert expected_key in load_context.accessed_defs_state_info.info_mapping


def test_install_deps_flows_from_component_args(dbt_path: Path) -> None:
    """`install_deps` set in the component YAML must reach the preparer; the default stays on."""
    with patch.object(DagsterDbtProjectPreparer, "_prepare_packages") as mock_deps:
        (dbt_path / "packages.yml").write_text("packages: []\n", encoding="utf-8")

        manager = DbtProjectArgsManager(
            DbtProjectArgs(project_dir=str(dbt_path), install_deps=False)
        )
        project = manager.get_project(None)
        project.preparer.prepare(project)
        mock_deps.assert_not_called()

        manager = DbtProjectArgsManager(DbtProjectArgs(project_dir=str(dbt_path)))
        project = manager.get_project(None)
        project.preparer.prepare(project)
        mock_deps.assert_called_once()


def test_dbt_executable_flows_from_component(tmp_dbt_path: Path) -> None:
    """`dbt_executable` set on the component must be what preparation and execution invoke."""
    log_path = tmp_dbt_path.parent / "dbt_invocations.log"
    wrapper = tmp_dbt_path.parent / "dbt_wrapper"
    wrapper.write_text(
        f'#!/bin/sh\necho "$@" >> "{log_path}"\nexec "{shutil.which("dbt")}" "$@"\n',
        encoding="utf-8",
    )
    wrapper.chmod(wrapper.stat().st_mode | stat.S_IXUSR)

    c = DbtProjectComponent.resolve_from_yaml(f"""
project: {tmp_dbt_path!s}
select: raw_customers
dbt_executable: {wrapper!s}
    """)
    assert c.dbt_project.dbt_executable == str(wrapper)

    with tempfile.TemporaryDirectory() as state_dir:
        state_path = Path(state_dir) / "state"
        c.write_state_to_path(state_path)
        assert "parse --quiet" in log_path.read_text(encoding="utf-8")

        defs = c.build_defs_from_state(ComponentTree.for_test().load_context, state_path=state_path)
        result = defs.get_implicit_global_asset_job_def().execute_in_process(
            asset_selection=[AssetKey("raw_customers")]
        )
        assert result.success
        assert "build --select raw_customers" in log_path.read_text(encoding="utf-8")

    # a component built from a Python DbtProject carries the setting on that project, so the
    # project's own preparation (`prepare_if_dev`) and execution see the same binary
    c = DbtProjectComponent(project=DbtProject(tmp_dbt_path), dbt_executable=str(wrapper))
    assert c.dbt_project.dbt_executable == str(wrapper)
    assert DbtCliResource(c.dbt_project).dbt_executable == str(wrapper)
    log_path.unlink()
    c.dbt_project.preparer.prepare(c.dbt_project)
    assert "parse --quiet" in log_path.read_text(encoding="utf-8")

    # a relative path is resolved from the defs.yaml folder, not the invoking process's cwd
    log_path.unlink()
    with (
        instance_for_test(),
        create_defs_folder_sandbox() as sandbox,
        environ({"DAGSTER_IS_DEV_CLI": "1"}),
    ):
        defs_path = sandbox.scaffold_component(
            component_cls=DbtProjectComponent,
            defs_yaml_contents={
                "type": "dagster_dbt.DbtProjectComponent",
                "attributes": {
                    "project": str(tmp_dbt_path),
                    "dbt_executable": "bin/dbt_wrapper",
                },
            },
            defs_path="dbt",
        )
        (defs_path / "bin").mkdir()
        shutil.copy(wrapper, defs_path / "bin" / "dbt_wrapper")
        with (
            scoped_definitions_load_context(),
            sandbox.load_component_and_build_defs(defs_path=defs_path) as (component, _),
        ):
            assert isinstance(component, DbtProjectComponent)
            assert component.dbt_executable == str((defs_path / "bin" / "dbt_wrapper").resolve())
            assert component.dbt_project.dbt_executable == component.dbt_executable
    assert "parse --quiet" in log_path.read_text(encoding="utf-8")

    # a home-relative path is expanded rather than anchored to the defs folder
    c = DbtProjectComponent.resolve_from_yaml(
        f"project: {tmp_dbt_path!s}\ndbt_executable: ~/bin/dbt"
    )
    assert c.dbt_executable == str(Path.home() / "bin" / "dbt")

    # a template that renders None (unset env var) is treated as unset, not as a path
    c = DbtProjectComponent.resolve_from_yaml(
        f"project: {tmp_dbt_path!s}\ndbt_executable: '{{{{ env.DAGSTER_DBT_TEST_UNSET_EXECUTABLE }}}}'"
    )
    assert c.dbt_executable is None

    # the default leaves executable selection to DbtCliResource
    c = DbtProjectComponent.resolve_from_yaml(f"project: {tmp_dbt_path!s}")
    assert c.dbt_project.dbt_executable is None


def test_prepare_does_not_recurse_when_state_nested_in_project_dir() -> None:
    """Regression test: when the dbt project sits at the root of the Dagster project, the local
    state directory ends up nested inside the project dir, so the project snapshot copy's
    destination is a subdirectory of its source. The copy must not recurse into its own
    destination, which previously copied the project into itself unboundedly and filled the disk.
    """
    with tempfile.TemporaryDirectory() as temp_dir:
        project_dir = Path(temp_dir) / "dbt_project"
        project_dir.mkdir()
        (project_dir / "dbt_project.yml").write_text("name: jaffle_shop", encoding="utf-8")
        (project_dir / "models").mkdir()
        (project_dir / "models" / "a.sql").write_text("select 1", encoding="utf-8")

        # state path nested INSIDE the project dir, as happens when the dbt project is at the
        # project root and the defs module (which holds `.local_defs_state`) lives within it
        state_path = project_dir / "defs" / ".local_defs_state" / "key" / "state"
        state_path.parent.mkdir(parents=True)

        manager = DbtProjectArgsManager(DbtProjectArgs(project_dir=str(project_dir)))

        # skip the actual dbt compilation; we are exercising the project-snapshot copy
        with patch.object(DbtProjectArgsManager, "get_project", return_value=MagicMock()):
            manager.prepare(state_path)

        snapshot = state_path.parent / "project"
        assert (snapshot / "dbt_project.yml").exists()
        # the snapshot must NOT contain a recursive copy of its own destination
        assert not (snapshot / "defs" / ".local_defs_state" / "key" / "project").exists()


def test_prepare_excludes_git_directory_from_snapshot() -> None:
    """A dbt project is commonly a git checkout. Its history is dead weight in the snapshot, and
    git writes object and pack files read-only, which on Windows blocks the delete that clears
    the snapshot on the next reload.
    """
    with tempfile.TemporaryDirectory() as temp_dir:
        project_dir = Path(temp_dir) / "dbt_project"
        (project_dir / "models").mkdir(parents=True)
        (project_dir / "dbt_project.yml").write_text("name: jaffle_shop", encoding="utf-8")
        (project_dir / "models" / "a.sql").write_text("select 1", encoding="utf-8")

        git_objects = project_dir / ".git" / "objects" / "ab"
        git_objects.mkdir(parents=True)
        git_object = git_objects / "cdef"
        git_object.write_bytes(b"object")
        os.chmod(git_object, stat.S_IRUSR)

        state_path = Path(temp_dir) / "state_dir" / "state"
        state_path.parent.mkdir(parents=True)

        manager = DbtProjectArgsManager(DbtProjectArgs(project_dir=str(project_dir)))
        with patch.object(DbtProjectArgsManager, "get_project", return_value=MagicMock()):
            manager.prepare(state_path)

        snapshot = state_path.parent / "project"
        assert (snapshot / "dbt_project.yml").exists()
        assert (snapshot / "models" / "a.sql").exists()
        assert not (snapshot / ".git").exists()


def test_prepare_replaces_snapshot_containing_read_only_files() -> None:
    """Regression test: preparing twice must succeed even when the existing snapshot holds
    read-only files. Clearing the snapshot previously failed on Windows, which left the
    directory in place and surfaced as a FileExistsError from the subsequent mkdir.
    """
    with tempfile.TemporaryDirectory() as temp_dir:
        project_dir = Path(temp_dir) / "dbt_project"
        project_dir.mkdir()
        (project_dir / "dbt_project.yml").write_text("name: jaffle_shop", encoding="utf-8")

        state_path = Path(temp_dir) / "state_dir" / "state"
        state_path.parent.mkdir(parents=True)

        manager = DbtProjectArgsManager(DbtProjectArgs(project_dir=str(project_dir)))
        with patch.object(DbtProjectArgsManager, "get_project", return_value=MagicMock()):
            manager.prepare(state_path)

            # a stale read-only artifact of the kind a git checkout leaves behind
            snapshot = state_path.parent / "project"
            stale = snapshot / "stale.txt"
            stale.write_bytes(b"stale")
            os.chmod(stale, stat.S_IRUSR)

            manager.prepare(state_path)

        assert (snapshot / "dbt_project.yml").exists()
        assert not stale.exists()


def test_basic_component_non_dev_mode(tmp_dbt_path: Path) -> None:
    with (
        instance_for_test(),
        create_defs_folder_sandbox() as sandbox,
    ):
        defs_path = sandbox.scaffold_component(
            component_cls=DbtProjectComponent,
            defs_yaml_contents={
                "type": "dagster_dbt.DbtProjectComponent",
                "attributes": {
                    "project": {"project_dir": str(tmp_dbt_path)},
                },
            },
            defs_path="dbt",
        )

        # simulate running refresh-defs-state in CI
        original_env = os.environ.copy()
        with new_cwd(str(sandbox.project_root)), sandbox.activate_venv_for_project():
            result = CliRunner().invoke(dg_cli, ["utils", "refresh-defs-state"])
            assert result.exit_code == 0
        # a side effect of running refresh-defs-state in process is that DAGSTER_IS_DEV_CLI is set to 1,
        # so avoid that by restoring the original environment
        os.environ.clear()
        os.environ.update(original_env)

        # delete the original dbt project directory entirely to simulate a PEX deploy
        shutil.rmtree(tmp_dbt_path)

        with (
            scoped_definitions_load_context() as load_context,
            sandbox.load_component_and_build_defs(defs_path=defs_path) as (component, defs),
        ):
            assert isinstance(component, DbtProjectComponent)

            # make sure assets are still loaded even though original project dir is gone
            specs = defs.resolve_all_asset_specs()
            assert len(specs) > 0

            # Verify we have the expected assets from jaffle_shop
            asset_keys = {spec.key for spec in specs}
            assert dg.AssetKey("customers") in asset_keys
            assert dg.AssetKey("orders") in asset_keys

            # Verify the state key was accessed
            assert load_context.accessed_defs_state_info is not None

            expected_key = "DbtProjectComponent[jaffle_shop]"
            assert expected_key in load_context.accessed_defs_state_info.info_mapping


def test_subclass_with_op_config_schema(dbt_path: Path) -> None:
    """Test that we can subclass DbtProjectComponent and set a custom op_config_schema."""

    @dataclass
    class CustomConfigDbtProjectComponent(DbtProjectComponent):
        @property
        def op_config_schema(self) -> type[dg.Config]:
            class CustomConfig(dg.Config):
                full_refresh: bool = False
                custom_param: str = "default"

            return CustomConfig

        def execute(self, context: dg.AssetExecutionContext, dbt: "DbtCliResource") -> Iterator:
            # Access the config from the context
            config = context.op_config
            context.log.info(f"full_refresh: {config['full_refresh']}")
            context.log.info(f"custom_param: {config['custom_param']}")

            # Use the config to modify execution behavior
            if config["full_refresh"]:
                # In a real implementation, you might modify the dbt CLI args here
                context.log.info("Running with full refresh")

            # Call the parent execute method
            yield from super().execute(context, dbt)

    defs = build_component_defs_for_test(
        CustomConfigDbtProjectComponent,
        {"project": str(dbt_path), "select": "raw_customers"},
    )

    # Verify the component was created with the correct config schema
    assets_def = defs.resolve_assets_def(AssetKey("raw_customers"))

    # Check that the config schema is set on the underlying assets_def
    assert assets_def.op.config_schema is not None

    # Test that we can materialize with custom config
    with instance_for_test() as instance:
        result = defs.get_implicit_global_asset_job_def().execute_in_process(
            instance=instance,
            asset_selection=[AssetKey("raw_customers")],
            run_config={
                "ops": {
                    assets_def.op.name: {
                        "config": {
                            "full_refresh": True,
                            "custom_param": "test_value",
                        }
                    }
                }
            },
        )
        assert result.success


def test_subclass_with_op_config_schema_and_custom_get_asset_spec(dbt_path: Path) -> None:
    """Test subclassing with both op_config_schema and get_asset_spec overrides."""

    @dataclass
    class AdvancedCustomDbtProjectComponent(DbtProjectComponent):
        @property
        def op_config_schema(self) -> type[dg.Config]:
            class AdvancedConfig(dg.Config):
                add_metadata_url: bool = True
                base_url: str = "https://example.com"

            return AdvancedConfig

        def get_asset_spec(
            self, manifest: Mapping[str, Any], unique_id: str, project: DbtProject | None
        ) -> dg.AssetSpec:
            base_spec = super().get_asset_spec(manifest, unique_id, project)
            dbt_props = self.get_resource_props(manifest, unique_id)

            # Add custom metadata to the asset spec
            return base_spec.merge_attributes(
                metadata={
                    "custom_metadata": "added_via_subclass",
                    "model_name": dbt_props["name"],
                }
            )

        def execute(self, context: dg.AssetExecutionContext, dbt: "DbtCliResource") -> Iterator:
            config = context.op_config
            if config["add_metadata_url"]:
                context.log.info(f"Would add URL metadata: {config['base_url']}")

            yield from super().execute(context, dbt)

    defs = build_component_defs_for_test(
        AdvancedCustomDbtProjectComponent,
        {"project": str(dbt_path), "select": "stg_customers"},
    )

    assets_def = defs.resolve_assets_def(AssetKey("stg_customers"))
    asset_spec = assets_def.get_asset_spec(AssetKey("stg_customers"))

    # Verify custom metadata from get_asset_spec override
    assert asset_spec.metadata["custom_metadata"] == "added_via_subclass"
    assert asset_spec.metadata["model_name"] == "stg_customers"

    # Verify config schema is set
    assert assets_def.op.config_schema is not None

    # Test execution with custom config
    with instance_for_test() as instance:
        result = defs.get_implicit_global_asset_job_def().execute_in_process(
            instance=instance,
            asset_selection=[AssetKey("stg_customers")],
            run_config={
                "ops": {
                    assets_def.op.name: {
                        "config": {
                            "add_metadata_url": True,
                            "base_url": "https://custom.example.com",
                        }
                    }
                }
            },
        )
        assert result.success


@pytest.mark.skipif(
    IS_FUSION,
    reason="the test_dagster_metadata project declares source `meta` at the top level, which the"
    " dbt Fusion engine ignores",
)
def test_upstream_source_metadata_flows_to_stub_asset() -> None:
    """Test that source metadata is included on stub assets when enable_source_metadata is True."""
    # Prepare the manifest for test_metadata_path
    project = DbtProject(test_metadata_path)
    project.preparer.prepare(project)

    defs = build_component_defs_for_test(
        DbtProjectComponent,
        {
            "project": str(test_metadata_path),
            "select": "stg_customers",  # This model depends on source 'jaffle_shop.raw_customers'
            "translation_settings": {
                "enable_source_metadata": True,
            },
        },
    )

    # Get all asset specs from the definitions
    all_specs = list(defs.resolve_all_asset_specs())
    specs_by_key = {spec.key: spec for spec in all_specs}

    # The source has a custom asset key configured via meta.dagster.asset_key: ["raw_source_customers"]
    source_key = AssetKey("raw_source_customers")
    assert source_key in specs_by_key, f"Source key {source_key} not found in {specs_by_key.keys()}"

    source_spec = specs_by_key[source_key]

    # Should be marked as auto-created stub asset
    assert source_spec.metadata.get(SYSTEM_METADATA_KEY_AUTO_CREATED_STUB_ASSET) is True

    # Should have the table_name metadata from the source definition that enables remapping
    table_name = "master_jaffle_shop.main.source_raw_customers"
    assert source_spec.metadata["dagster/table_name"] == table_name

    # Now build defs with something matching that table name and verify key is remapped
    upstream_spec = dg.AssetSpec(
        key=AssetKey("foo_upstream_defined"), metadata={"dagster/table_name": table_name}
    )
    defs_combined = dg.Definitions.merge(defs, dg.Definitions(assets=[upstream_spec]))

    all_specs_combined = list(defs_combined.resolve_all_asset_specs())
    specs_by_key_combined = {spec.key: spec for spec in all_specs_combined}

    # should have been remapped, so shouldn't show up here
    assert AssetKey("raw_source_customers") not in specs_by_key_combined
    stg_customers_spec = specs_by_key_combined[AssetKey("stg_customers")]

    # dependency of stg_customers should have been remapped
    deps = list(stg_customers_spec.deps)
    assert len(deps) == 1
    assert deps[0].asset_key == AssetKey("foo_upstream_defined")
    assert deps[0].metadata["dagster/table_name"] == table_name


def test_include_metadata_insights_calls_with_insights(dbt_path: Path) -> None:
    """Test that include_metadata: ['insights'] causes .with_insights() to be called on the event iterator."""
    comp = load_component_for_test(
        DbtProjectComponent,
        {"project": str(dbt_path), "include_metadata": ["insights"]},
    )
    assert "insights" in comp.include_metadata

    # Mock the DbtEventIterator to verify .with_insights() is called
    mock_iterator = MagicMock()
    mock_iterator.with_insights.return_value = iter([])

    mock_dbt = MagicMock(spec=DbtCliResource)
    mock_dbt.cli.return_value.stream.return_value = mock_iterator

    # Call _get_dbt_event_iterator and verify with_insights was chained
    with (
        dg.build_asset_context() as context,
        _set_resolution_context(ResolutionContext.default()),
    ):
        comp._get_dbt_event_iterator(context, mock_dbt)  # noqa: SLF001
    mock_iterator.with_insights.assert_called_once()


def test_include_metadata_without_insights_does_not_call_with_insights(dbt_path: Path) -> None:
    """Test that without 'insights' in include_metadata, .with_insights() is NOT called."""
    comp = load_component_for_test(
        DbtProjectComponent,
        {"project": str(dbt_path), "include_metadata": ["column_metadata"]},
    )

    mock_iterator = MagicMock()
    mock_iterator.fetch_column_metadata.return_value = mock_iterator

    mock_dbt = MagicMock(spec=DbtCliResource)
    mock_dbt.cli.return_value.stream.return_value = mock_iterator

    with (
        dg.build_asset_context() as context,
        _set_resolution_context(ResolutionContext.default()),
    ):
        comp._get_dbt_event_iterator(context, mock_dbt)  # noqa: SLF001
    mock_iterator.with_insights.assert_not_called()
    mock_iterator.fetch_column_metadata.assert_called_once()


def _assets_defs(defs: dg.Definitions) -> list[dg.AssetsDefinition]:
    return [check.inst(a, dg.AssetsDefinition) for a in defs.assets or []]


def _all_check_specs(defs: dg.Definitions) -> list[dg.AssetCheckSpec]:
    return [check_spec for a in _assets_defs(defs) for check_spec in a.check_specs]


def test_execution_validates_the_mapped_specs_not_the_build_time_specs(dbt_path: Path) -> None:
    """A definition whose partitions defs are unified after build time must still run.

    The component builds specs with two distinct partitions defs, and a Definitions-level
    mapping then gives every spec the same partitions def. The final definition is valid, so
    selecting both models must execute rather than be rejected by the execution-time check.
    """
    daily = dg.DailyPartitionsDefinition(start_date="2024-01-01")
    monthly = dg.MonthlyPartitionsDefinition(start_date="2024-01-01")
    partitions_by_model = {"stg_customers": daily, "stg_orders": monthly}
    executed: list[list[str]] = []

    @dataclass
    class RecordingComponent(DbtProjectComponent):
        def get_asset_spec(self, manifest, unique_id, project):
            spec = super().get_asset_spec(manifest, unique_id, project)
            partitions_def = partitions_by_model.get(manifest["nodes"][unique_id]["name"])
            if partitions_def is not None:
                return spec.replace_attributes(partitions_def=partitions_def)
            return spec

        def execute(self, context, dbt):
            executed.append(sorted(key.path[-1] for key in context.selected_asset_keys))
            return iter(())

    defs = build_component_defs_for_test(RecordingComponent, {"project": str(dbt_path)})
    defs = defs.map_resolved_asset_specs(
        func=lambda spec: spec.replace_attributes(partitions_def=daily)
    )

    job = defs.get_implicit_global_asset_job_def()
    result = job.execute_in_process(
        asset_selection=[dg.AssetKey("stg_customers"), dg.AssetKey("stg_orders")],
        partition_key="2024-01-01",
    )

    assert result.success
    assert executed == [["stg_customers", "stg_orders"]]
