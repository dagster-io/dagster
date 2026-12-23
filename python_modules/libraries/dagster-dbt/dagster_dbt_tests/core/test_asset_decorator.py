import copy
import multiprocessing
import os
from collections.abc import Iterator, Mapping, Sequence
from functools import partial
from pathlib import Path
from typing import Any

import pytest
from dagster import (
    AssetKey,
    AssetSelection,
    AutoMaterializePolicy,
    AutomationCondition,
    BackfillPolicy,
    DagsterInvalidDefinitionError,
    Definitions,
    DependencyDefinition,
    Jitter,
    NodeInvocation,
    OpDefinition,
    PartitionMapping,
    PartitionsDefinition,
    RetryPolicy,
    TimeWindowPartitionMapping,
    asset,
    define_asset_job,
    materialize,
)
from dagster._check import CheckError
from dagster._core.definitions.dependency import BlockingAssetChecksDependencyDefinition
from dagster._core.definitions.partitions.definition import (
    DailyPartitionsDefinition,
    MonthlyPartitionsDefinition,
    MultiPartitionsDefinition,
    StaticPartitionsDefinition,
)
from dagster._core.definitions.partitions.mapping import (
    DimensionPartitionMapping,
    LastPartitionMapping,
    MultiPartitionMapping,
    StaticPartitionMapping,
)
from dagster._core.definitions.tags import build_kind_tag, has_kind
from dagster._core.definitions.utils import DEFAULT_IO_MANAGER_KEY
from dagster._core.execution.context.compute import AssetExecutionContext
from dagster._core.types.dagster_type import DagsterType, Nothing
from dagster_dbt.asset_decorator import dbt_assets
from dagster_dbt.asset_specs import build_dbt_asset_specs
from dagster_dbt.asset_utils import (
    DBT_DEFAULT_EXCLUDE,
    DBT_DEFAULT_SELECT,
    DUPLICATE_ASSET_KEY_ERROR_MESSAGE,
)
from dagster_dbt.compat import DBT_PYTHON_VERSION
from dagster_dbt.core.resource import DbtCliResource
from dagster_dbt.dagster_dbt_translator import DagsterDbtTranslator, DagsterDbtTranslatorSettings
from dagster_dbt.dbt_project import DbtProject
from packaging import version

from dagster_dbt_tests.dbt_projects import (
    IS_FUSION,
    test_dbt_alias_path,
    test_dbt_functions_path,
    test_dbt_model_versions_path,
    test_dbt_python_interleaving_path,
    test_dbt_semantic_models_path,
    test_dbt_unit_tests_path,
    test_jaffle_shop_path,
    test_meta_config_path,
)


def test_manifest_argument(
    test_jaffle_shop_manifest_path: Path, test_jaffle_shop_manifest: dict[str, Any]
) -> None:
    for manifest_param in [
        test_jaffle_shop_manifest,
        test_jaffle_shop_manifest_path,
        os.fspath(test_jaffle_shop_manifest_path),
    ]:

        @dbt_assets(manifest=manifest_param)
        def my_dbt_assets(): ...

        assert my_dbt_assets.keys == {
            AssetKey(key)
            for key in {
                "raw_customers",
                "raw_orders",
                "raw_payments",
                "stg_customers",
                "stg_orders",
                "stg_payments",
                "customers",
                "orders",
            }
        }


@pytest.mark.parametrize(
    ["select", "exclude", "expected_dbt_resource_names"],
    [
        (
            None,
            None,
            {
                "raw_customers",
                "raw_orders",
                "raw_payments",
                "stg_customers",
                "stg_orders",
                "stg_payments",
                "customers",
                "orders",
            },
        ),
        (
            "raw_customers stg_customers",
            None,
            {
                "raw_customers",
                "stg_customers",
            },
        ),
        (
            "raw_customers+",
            None,
            {
                "raw_customers",
                "stg_customers",
                "customers",
            },
        ),
        (
            "resource_type:model",
            None,
            {
                "stg_customers",
                "stg_orders",
                "stg_payments",
                "customers",
                "orders",
            },
        ),
        (
            "raw_customers+,resource_type:model",
            None,
            {
                "stg_customers",
                "customers",
            },
        ),
        (
            None,
            "orders",
            {
                "raw_customers",
                "raw_orders",
                "raw_payments",
                "stg_customers",
                "stg_orders",
                "stg_payments",
                "customers",
            },
        ),
        (
            None,
            "raw_customers+",
            {
                "raw_orders",
                "raw_payments",
                "stg_orders",
                "stg_payments",
                "orders",
            },
        ),
        (
            None,
            "raw_customers stg_customers",
            {
                "raw_orders",
                "raw_payments",
                "stg_orders",
                "stg_payments",
                "customers",
                "orders",
            },
        ),
        (
            None,
            "resource_type:model",
            {
                "raw_customers",
                "raw_orders",
                "raw_payments",
            },
        ),
        (
            None,
            "tag:does-not-exist",
            {
                "raw_customers",
                "raw_orders",
                "raw_payments",
                "stg_customers",
                "stg_orders",
                "stg_payments",
                "customers",
                "orders",
            },
        ),
    ],
    ids=[
        "--select fqn:*",
        "--select raw_customers stg_customers",
        "--select raw_customers+",
        "--select resource_type:model",
        "--select raw_customers+,resource_type:model",
        "--exclude orders",
        "--exclude raw_customers+",
        "--exclude raw_customers stg_customers",
        "--exclude resource_type:model",
        "--exclude tag:does-not-exist",
    ],
)
def test_selections(
    test_jaffle_shop_manifest: dict[str, Any],
    select: str | None,
    exclude: str | None,
    expected_dbt_resource_names: set[str],
) -> None:
    select = select or DBT_DEFAULT_SELECT

    expected_asset_keys = {AssetKey(key) for key in expected_dbt_resource_names}
    expected_specs = build_dbt_asset_specs(
        manifest=test_jaffle_shop_manifest,
        select=select,
        exclude=exclude or DBT_DEFAULT_EXCLUDE,
    )

    @dbt_assets(
        manifest=test_jaffle_shop_manifest,
        select=select,
        exclude=exclude or DBT_DEFAULT_EXCLUDE,
    )
    def my_dbt_assets(): ...

    assert len(my_dbt_assets.keys) == len(expected_specs)
    assert my_dbt_assets.keys == {spec.key for spec in expected_specs}
    assert my_dbt_assets.keys == expected_asset_keys
    assert my_dbt_assets.op.tags.get("dagster_dbt/select") == select
    assert my_dbt_assets.op.tags.get("dagster_dbt/exclude") == exclude


def _get_snapshot_id(manifest, _):
    @dbt_assets(
        manifest=manifest,
    )
    def my_dbt_assets(): ...

    defs = Definitions(assets=[my_dbt_assets])
    job = defs.get_implicit_global_asset_job_def()

    return job.get_job_snapshot_id()


def test_snapshot_id(
    test_jaffle_shop_manifest: dict[str, Any],
):
    # we dont make strong guarantees about stable ids, but try to have the basic case stable

    # spawn rather than fork: forked children inherit pytest process state, which can
    # include dead DagsterInstance weakrefs that fail snapshot resolution
    with multiprocessing.get_context("spawn").Pool(1) as pool:
        results = pool.map(partial(_get_snapshot_id, test_jaffle_shop_manifest), range(5))

    assert len(set(results)) == 1

    # this should only update if the dbt project or asset producing code changes
    assert results[0] == "78112ce4276eb84a307025227c30985b5f78b206"


@pytest.mark.parametrize("name", [None, "custom"])
def test_with_custom_name(test_jaffle_shop_manifest: dict[str, Any], name: str | None) -> None:
    @dbt_assets(manifest=test_jaffle_shop_manifest, name=name)
    def my_dbt_assets(): ...

    expected_name = name or "my_dbt_assets"

    assert my_dbt_assets.op.name == expected_name


@pytest.mark.parametrize(
    "partitions_def", [None, DailyPartitionsDefinition(start_date="2023-01-01")]
)
def test_partitions_def(
    test_jaffle_shop_manifest: dict[str, Any], partitions_def: PartitionsDefinition | None
) -> None:
    @dbt_assets(manifest=test_jaffle_shop_manifest, partitions_def=partitions_def)
    def my_dbt_assets(): ...

    assert my_dbt_assets.partitions_def == partitions_def


@pytest.mark.parametrize("io_manager_key", [None, "my_io_manager_key"])
def test_io_manager_key(
    test_jaffle_shop_manifest: dict[str, Any], io_manager_key: str | None
) -> None:
    @dbt_assets(manifest=test_jaffle_shop_manifest, io_manager_key=io_manager_key)
    def my_dbt_assets(): ...

    expected_io_manager_key = DEFAULT_IO_MANAGER_KEY if io_manager_key is None else io_manager_key

    for output_def in my_dbt_assets.node_def.output_defs:
        if output_def.name in my_dbt_assets.keys_by_output_name:
            assert output_def.io_manager_key == expected_io_manager_key
            assert output_def.dagster_type == Nothing
        else:  # asset checks don't use io managers
            assert output_def.name in my_dbt_assets.check_specs_by_output_name
            assert output_def.io_manager_key == DEFAULT_IO_MANAGER_KEY


@pytest.mark.parametrize(
    ["partitions_def", "backfill_policy", "expected_backfill_policy"],
    [
        (
            DailyPartitionsDefinition(start_date="2023-01-01"),
            BackfillPolicy.multi_run(),
            BackfillPolicy.multi_run(),
        ),
        (
            DailyPartitionsDefinition(start_date="2023-01-01"),
            None,
            BackfillPolicy.single_run(),
        ),
        (
            StaticPartitionsDefinition(partition_keys=["A", "B"]),
            None,
            None,
        ),
        (
            StaticPartitionsDefinition(partition_keys=["A", "B"]),
            BackfillPolicy.single_run(),
            BackfillPolicy.single_run(),
        ),
    ],
    ids=[
        "use explicit backfill policy for time window",
        "time window defaults to single run",
        "non time window has no default backfill policy",
        "non time window backfill policy is respected",
    ],
)
def test_backfill_policy(
    test_jaffle_shop_manifest: dict[str, Any],
    partitions_def: PartitionsDefinition,
    backfill_policy: BackfillPolicy,
    expected_backfill_policy: BackfillPolicy,
) -> None:
    @dbt_assets(
        manifest=test_jaffle_shop_manifest,
        partitions_def=partitions_def,
        backfill_policy=backfill_policy,
    )
    def my_dbt_assets(): ...

    assert my_dbt_assets.backfill_policy == expected_backfill_policy


@pytest.mark.parametrize(
    "retry_policy",
    [
        None,
        RetryPolicy(max_retries=1),
        RetryPolicy(max_retries=2, delay=1, jitter=Jitter.FULL),
    ],
    ids=[
        "no retry policy",
        "retry policy",
        "retry policy with jitter",
    ],
)
def test_retry_policy(
    test_jaffle_shop_manifest: dict[str, Any],
    retry_policy: RetryPolicy | None,
) -> None:
    @dbt_assets(
        manifest=test_jaffle_shop_manifest,
        retry_policy=retry_policy,
    )
    def my_dbt_assets(): ...

    assert isinstance(my_dbt_assets.node_def, OpDefinition)
    assert my_dbt_assets.node_def.retry_policy == retry_policy


def test_op_tags(test_jaffle_shop_manifest: dict[str, Any]):
    op_tags = {"a": "b", "c": "d"}

    @dbt_assets(manifest=test_jaffle_shop_manifest, op_tags=op_tags)
    def my_dbt_assets(): ...

    assert my_dbt_assets.op.tags == {
        **op_tags,
        "dagster_dbt/select": "fqn:*",
    }

    @dbt_assets(manifest=test_jaffle_shop_manifest, op_tags=op_tags, select="raw_customers+")
    def my_dbt_assets_with_select(): ...

    assert my_dbt_assets_with_select.op.tags == {
        **op_tags,
        "dagster_dbt/select": "raw_customers+",
    }

    @dbt_assets(manifest=test_jaffle_shop_manifest, op_tags=op_tags, exclude="raw_customers+")
    def my_dbt_assets_with_exclude(): ...

    assert my_dbt_assets_with_exclude.op.tags == {
        **op_tags,
        "dagster_dbt/select": "fqn:*",
        "dagster_dbt/exclude": "raw_customers+",
    }

    @dbt_assets(
        manifest=test_jaffle_shop_manifest,
        op_tags=op_tags,
        select="raw_customers+",
        exclude="customers",
    )
    def my_dbt_assets_with_select_and_exclude(): ...

    assert my_dbt_assets_with_select_and_exclude.op.tags == {
        **op_tags,
        "dagster_dbt/select": "raw_customers+",
        "dagster_dbt/exclude": "customers",
    }

    with pytest.raises(
        DagsterInvalidDefinitionError,
        match=(
            "To specify a dbt selection, use the 'select' argument, not 'dagster_dbt/select'"
            " with op_tags"
        ),
    ):

        @dbt_assets(
            manifest=test_jaffle_shop_manifest,
            op_tags={"dagster_dbt/select": "raw_customers+"},
        )
        def select_tag(): ...

    with pytest.raises(
        DagsterInvalidDefinitionError,
        match=(
            "To specify a dbt exclusion, use the 'exclude' argument, not 'dagster_dbt/exclude'"
            " with op_tags"
        ),
    ):

        @dbt_assets(
            manifest=test_jaffle_shop_manifest,
            op_tags={"dagster_dbt/exclude": "raw_customers+"},
        )
        def exclude_tag(): ...


def test_pool(test_jaffle_shop_manifest: dict[str, Any]) -> None:
    pool = "custom_pool"

    @dbt_assets(manifest=test_jaffle_shop_manifest, pool=pool)
    def my_dbt_assets(): ...

    assert my_dbt_assets.op.pool == pool


def test_with_asset_key_replacements(test_jaffle_shop_manifest: dict[str, Any]) -> None:
    class CustomDagsterDbtTranslator(DagsterDbtTranslator):
        def get_asset_key(self, dbt_resource_props: Mapping[str, Any]) -> AssetKey:
            return super().get_asset_key(dbt_resource_props).with_prefix("prefix")

    expected_specs = build_dbt_asset_specs(
        manifest=test_jaffle_shop_manifest,
        dagster_dbt_translator=CustomDagsterDbtTranslator(),
    )

    @dbt_assets(
        manifest=test_jaffle_shop_manifest, dagster_dbt_translator=CustomDagsterDbtTranslator()
    )
    def my_dbt_assets(): ...

    assert len(my_dbt_assets.keys) == len(expected_specs)
    assert my_dbt_assets.keys == {spec.key for spec in expected_specs}
    assert my_dbt_assets.keys_by_input_name == {
        "__subset_input__prefix__stg_customers": AssetKey(["prefix", "stg_customers"]),
        "__subset_input__prefix__stg_orders": AssetKey(["prefix", "stg_orders"]),
        "__subset_input__prefix__stg_payments": AssetKey(["prefix", "stg_payments"]),
        "__subset_input__prefix__raw_customers": AssetKey(["prefix", "raw_customers"]),
        "__subset_input__prefix__raw_orders": AssetKey(["prefix", "raw_orders"]),
        "__subset_input__prefix__raw_payments": AssetKey(["prefix", "raw_payments"]),
    }
    assert set(my_dbt_assets.keys_by_output_name.values()) == {
        AssetKey(["prefix", "raw_customers"]),
        AssetKey(["prefix", "raw_orders"]),
        AssetKey(["prefix", "raw_payments"]),
        AssetKey(["prefix", "stg_customers"]),
        AssetKey(["prefix", "stg_orders"]),
        AssetKey(["prefix", "stg_payments"]),
        AssetKey(["prefix", "customers"]),
        AssetKey(["prefix", "orders"]),
    }


@pytest.mark.parametrize(
    "partition_mapping",
    [
        None,
        LastPartitionMapping(),
        TimeWindowPartitionMapping(start_offset=-1, end_offset=-1),
        MultiPartitionMapping(
            {
                "abc": DimensionPartitionMapping(
                    dimension_name="123",
                    partition_mapping=StaticPartitionMapping({"a": "1", "b": "2", "c": "3"}),
                ),
                "weekly": DimensionPartitionMapping(
                    dimension_name="daily",
                    partition_mapping=TimeWindowPartitionMapping(),
                ),
            }
        ),
    ],
)
def test_with_partition_mappings(
    test_meta_config_manifest: dict[str, Any], partition_mapping: PartitionMapping | None
) -> None:
    expected_self_dependency_partition_mapping = TimeWindowPartitionMapping(
        start_offset=-8, end_offset=-9
    )

    class CustomDagsterDbtTranslator(DagsterDbtTranslator):
        def get_partition_mapping(
            self,
            dbt_resource_props: Mapping[str, Any],
            dbt_parent_resource_props: Mapping[str, Any],
        ) -> PartitionMapping | None:
            is_self_dependency = dbt_resource_props == dbt_parent_resource_props
            if is_self_dependency:
                return expected_self_dependency_partition_mapping

            return partition_mapping

    @dbt_assets(
        manifest=test_meta_config_manifest,
        dagster_dbt_translator=CustomDagsterDbtTranslator(),
        partitions_def=DailyPartitionsDefinition(start_date="2023-10-01"),
    )
    def my_dbt_assets(): ...

    dependencies_with_self_dependencies = {
        # Self dependency enabled with `+meta.dagster.has_self_dependency`
        AssetKey("customers"),
    }
    dependencies_without_self_dependencies = set(my_dbt_assets.dependency_keys).difference(
        my_dbt_assets.keys
    )

    assert dependencies_without_self_dependencies
    for input_asset_key in dependencies_without_self_dependencies:
        assert my_dbt_assets.get_partition_mapping(input_asset_key) == partition_mapping

    for self_dependency_asset_key in dependencies_with_self_dependencies:
        assert (
            my_dbt_assets.get_partition_mapping(self_dependency_asset_key)
            == expected_self_dependency_partition_mapping
        )


def test_partitioned_with_group_name(test_jaffle_shop_manifest: dict[str, Any]) -> None:
    class CustomDagsterDbtTranslator(DagsterDbtTranslator):
        def get_group_name(self, dbt_resource_props: Mapping[str, Any]) -> str:
            return "THE_GROUP"

    @dbt_assets(
        manifest=test_jaffle_shop_manifest,
        dagster_dbt_translator=CustomDagsterDbtTranslator(),
        partitions_def=DailyPartitionsDefinition(start_date="2023-10-01"),
    )
    def my_dbt_assets(): ...

    for spec in my_dbt_assets.specs:
        assert spec.group_name == "THE_GROUP"


def test_with_description_replacements(test_jaffle_shop_manifest: dict[str, Any]) -> None:
    expected_description = "customized description"

    class CustomDagsterDbtTranslator(DagsterDbtTranslator):
        def get_description(self, _: Mapping[str, Any]) -> str:  # ty: ignore[incompatible-method-override, lost-keyword-for-regular-parameter]
            return expected_description

    expected_specs_by_key = {
        spec.key: spec
        for spec in build_dbt_asset_specs(
            manifest=test_jaffle_shop_manifest,
            dagster_dbt_translator=CustomDagsterDbtTranslator(),
        )
    }

    @dbt_assets(
        manifest=test_jaffle_shop_manifest, dagster_dbt_translator=CustomDagsterDbtTranslator()
    )
    def my_dbt_assets(): ...

    assert len(my_dbt_assets.descriptions_by_key) == len(expected_specs_by_key)
    for asset_key, description in my_dbt_assets.descriptions_by_key.items():
        assert description == expected_description
        assert expected_specs_by_key[asset_key].description == expected_description


def test_with_subclassed_init(test_jaffle_shop_manifest: dict[str, Any]) -> None:
    class CustomDagsterDbtTranslator(DagsterDbtTranslator):
        def __init__(self):
            pass

    @dbt_assets(
        manifest=test_jaffle_shop_manifest, dagster_dbt_translator=CustomDagsterDbtTranslator()
    )
    def my_dbt_assets(): ...

    expected_specs = build_dbt_asset_specs(manifest=test_jaffle_shop_manifest)
    assert my_dbt_assets.keys == {spec.key for spec in expected_specs}


def test_with_metadata_replacements(test_jaffle_shop_manifest: dict[str, Any]) -> None:
    expected_metadata = {"customized": "metadata"}

    class CustomDagsterDbtTranslator(DagsterDbtTranslator):
        def get_metadata(self, _: Mapping[str, Any]) -> Mapping[str, Any]:  # ty: ignore[incompatible-method-override, lost-keyword-for-regular-parameter]
            return expected_metadata

    expected_specs_by_key = {
        spec.key: spec
        for spec in build_dbt_asset_specs(
            manifest=test_jaffle_shop_manifest,
            dagster_dbt_translator=CustomDagsterDbtTranslator(),
        )
    }

    @dbt_assets(
        manifest=test_jaffle_shop_manifest, dagster_dbt_translator=CustomDagsterDbtTranslator()
    )
    def my_dbt_assets(): ...

    for asset_key, metadata in my_dbt_assets.metadata_by_key.items():
        assert metadata["customized"] == "metadata"
        assert expected_specs_by_key[asset_key].metadata["customized"] == "metadata"


def test_with_tag_replacements(test_jaffle_shop_manifest: dict[str, Any]) -> None:
    expected_tags = {"customized": "tag"}

    class CustomDagsterDbtTranslator(DagsterDbtTranslator):
        def get_tags(self, _: Mapping[str, Any]) -> Mapping[str, str]:  # ty: ignore[incompatible-method-override, lost-keyword-for-regular-parameter]
            return expected_tags

    expected_specs_by_key = {
        spec.key: spec
        for spec in build_dbt_asset_specs(
            manifest=test_jaffle_shop_manifest,
            dagster_dbt_translator=CustomDagsterDbtTranslator(),
        )
    }

    @dbt_assets(
        manifest=test_jaffle_shop_manifest, dagster_dbt_translator=CustomDagsterDbtTranslator()
    )
    def my_dbt_assets(): ...

    for asset_key, tags in my_dbt_assets.tags_by_key.items():
        assert tags["customized"] == "tag"
        assert expected_specs_by_key[asset_key].tags["customized"] == "tag"


def test_with_owner_replacements(test_jaffle_shop_manifest: dict[str, Any]) -> None:
    expected_owners = ["custom@custom.com"]

    class CustomDagsterDbtTranslator(DagsterDbtTranslator):
        def get_owners(self, _: Mapping[str, Any]) -> Sequence[str] | None:  # ty: ignore[incompatible-method-override, lost-keyword-for-regular-parameter]
            return expected_owners

    expected_specs_by_key = {
        spec.key: spec
        for spec in build_dbt_asset_specs(
            manifest=test_jaffle_shop_manifest,
            dagster_dbt_translator=CustomDagsterDbtTranslator(),
        )
    }

    @dbt_assets(
        manifest=test_jaffle_shop_manifest, dagster_dbt_translator=CustomDagsterDbtTranslator()
    )
    def my_dbt_assets(): ...

    for spec in my_dbt_assets.specs:
        assert spec.owners == expected_owners
        assert expected_specs_by_key[spec.key].owners == expected_owners


def test_with_group_replacements(test_jaffle_shop_manifest: dict[str, Any]) -> None:
    expected_group = "customized_group"

    class CustomDagsterDbtTranslator(DagsterDbtTranslator):
        def get_group_name(self, _: Mapping[str, Any]) -> str | None:  # ty: ignore[incompatible-method-override, lost-keyword-for-regular-parameter]
            return expected_group

    expected_specs_by_key = {
        spec.key: spec
        for spec in build_dbt_asset_specs(
            manifest=test_jaffle_shop_manifest,
            dagster_dbt_translator=CustomDagsterDbtTranslator(),
        )
    }

    @dbt_assets(
        manifest=test_jaffle_shop_manifest,
        dagster_dbt_translator=CustomDagsterDbtTranslator(),
    )
    def my_dbt_assets(): ...

    for asset_key, group in my_dbt_assets.group_names_by_key.items():
        assert group == expected_group
        assert expected_specs_by_key[asset_key].group_name == expected_group


def test_with_code_version_replacements(test_jaffle_shop_manifest: dict[str, Any]) -> None:
    expected_code_version = "customized_code_version"

    class CustomDagsterDbtTranslator(DagsterDbtTranslator):
        def get_code_version(self, _: Mapping[str, Any]) -> str | None:  # ty: ignore[incompatible-method-override, lost-keyword-for-regular-parameter]
            return expected_code_version

    @dbt_assets(
        manifest=test_jaffle_shop_manifest,
        dagster_dbt_translator=CustomDagsterDbtTranslator(),
    )
    def my_dbt_assets(): ...

    for code_version in my_dbt_assets.code_versions_by_key.values():
        assert code_version == expected_code_version


def test_all_assets_have_a_distinct_code_version(test_jaffle_shop_manifest: dict[str, Any]) -> None:
    @dbt_assets(
        manifest=test_jaffle_shop_manifest,
        dagster_dbt_translator=DagsterDbtTranslator(),
    )
    def my_dbt_assets(): ...

    code_versions = list(my_dbt_assets.code_versions_by_key.values())
    assert len(code_versions) == len(set(code_versions))


def test_with_auto_materialize_policy_replacements(
    test_jaffle_shop_manifest: dict[str, Any],
) -> None:
    expected_auto_materialize_policy = AutoMaterializePolicy.eager()

    class CustomDagsterDbtTranslator(DagsterDbtTranslator):
        def get_auto_materialize_policy(  # ty: ignore[incompatible-method-override, lost-keyword-for-regular-parameter]
            self, _: Mapping[str, Any]
        ) -> AutoMaterializePolicy | None:
            return expected_auto_materialize_policy

    expected_specs_by_key = {
        spec.key: spec
        for spec in build_dbt_asset_specs(
            manifest=test_jaffle_shop_manifest,
            dagster_dbt_translator=CustomDagsterDbtTranslator(),
        )
    }

    @dbt_assets(
        manifest=test_jaffle_shop_manifest, dagster_dbt_translator=CustomDagsterDbtTranslator()
    )
    def my_dbt_assets(): ...

    for (
        asset_key,
        auto_materialize_policy,
    ) in my_dbt_assets.auto_materialize_policies_by_key.items():
        assert auto_materialize_policy == expected_auto_materialize_policy
        assert (
            expected_specs_by_key[asset_key].auto_materialize_policy
            == expected_auto_materialize_policy
        )


def test_with_automation_condition_replacements(test_jaffle_shop_manifest: dict[str, Any]) -> None:
    expected_automation_condition = AutomationCondition.eager()

    class CustomDagsterDbtTranslator(DagsterDbtTranslator):
        def get_automation_condition(self, _: Mapping[str, Any]) -> AutomationCondition | None:  # ty: ignore[incompatible-method-override, lost-keyword-for-regular-parameter]
            return expected_automation_condition

    expected_specs_by_key = {
        spec.key: spec
        for spec in build_dbt_asset_specs(
            manifest=test_jaffle_shop_manifest,
            dagster_dbt_translator=CustomDagsterDbtTranslator(),
        )
    }

    @dbt_assets(
        manifest=test_jaffle_shop_manifest, dagster_dbt_translator=CustomDagsterDbtTranslator()
    )
    def my_dbt_assets(): ...

    for asset_key, automation_condition in my_dbt_assets.automation_conditions_by_key.items():
        assert automation_condition == expected_automation_condition
        assert (
            expected_specs_by_key[asset_key].automation_condition == expected_automation_condition
        )


def test_with_varying_partitions_defs(test_jaffle_shop_manifest: dict[str, Any]) -> None:
    daily_partitions = DailyPartitionsDefinition(start_date="2023-01-01")
    override_keys = {AssetKey("customers"), AssetKey("orders")}

    class CustomDagsterDbtTranslator(DagsterDbtTranslator):
        def get_partitions_def(
            self, dbt_resource_props: Mapping[str, Any]
        ) -> PartitionsDefinition | None:
            asset_key = super().get_asset_key(dbt_resource_props)
            if asset_key in override_keys:
                return daily_partitions
            else:
                return None

    @dbt_assets(
        manifest=test_jaffle_shop_manifest, dagster_dbt_translator=CustomDagsterDbtTranslator()
    )
    def my_dbt_assets(): ...

    assert set(my_dbt_assets.keys) > override_keys

    for spec in my_dbt_assets.specs:
        partitions_def = spec.partitions_def
        if spec.key in override_keys:
            assert partitions_def == daily_partitions, spec.key
        else:
            assert partitions_def is None, spec.key


def _make_daily_monthly_manifest() -> dict[str, Any]:
    def _model_node(name: str) -> dict[str, Any]:
        return {
            "resource_type": "model",
            "name": name,
            "unique_id": f"model.p.{name}",
            "fqn": ["p", name],
            "package_name": "p",
            "schema": "s",
            "tags": [],
            "meta": {},
            "description": "",
            "columns": {},
            "original_file_path": f"models/{name}.sql",
            "config": {"enabled": True, "materialized": "incremental"},
            "depends_on": {"nodes": []},
        }

    nodes = {
        "model.p.daily_model": _model_node("daily_model"),
        "model.p.monthly_model": _model_node("monthly_model"),
    }
    return {
        "metadata": {"adapter_type": "duckdb", "project_name": "p"},
        "nodes": nodes,
        "sources": {},
        "metrics": {},
        "exposures": {},
        "semantic_models": {},
        "saved_queries": {},
        "unit_tests": {},
        "macros": {},
        "selectors": {},
        "groups": {},
        "docs": {},
        "parent_map": {k: [] for k in nodes},
        "child_map": {k: [] for k in nodes},
    }


def test_with_mixed_distinct_partitions_defs_loads_single_partition_jobs(tmp_path: Path) -> None:
    """A @dbt_assets with one daily and one monthly model must load when each job selects one."""
    (tmp_path / "dbt_project.yml").write_text("name: p\n")
    daily_partitions = DailyPartitionsDefinition(start_date="2026-01-01")
    monthly_partitions = MonthlyPartitionsDefinition(start_date="2026-01-01")
    partitions_by_model = {
        "daily_model": daily_partitions,
        "monthly_model": monthly_partitions,
    }

    class MixedPartitionsTranslator(DagsterDbtTranslator):
        def get_partitions_def(
            self, dbt_resource_props: Mapping[str, Any]
        ) -> PartitionsDefinition | None:
            return partitions_by_model[dbt_resource_props["name"]]

    @dbt_assets(
        manifest=_make_daily_monthly_manifest(),
        dagster_dbt_translator=MixedPartitionsTranslator(),
    )
    def my_dbt_assets(context: AssetExecutionContext, dbt: DbtCliResource):
        yield from dbt.cli(["build"], context=context).stream()

    defs = Definitions(
        assets=[my_dbt_assets],
        jobs=[
            define_asset_job("daily_job", selection=["daily_model"]),
            define_asset_job("monthly_job", selection=["monthly_model"]),
        ],
        resources={"dbt": DbtCliResource(project_dir=tmp_path)},
    )

    assert defs.resolve_job_def("daily_job").partitions_def == daily_partitions
    assert defs.resolve_job_def("monthly_job").partitions_def == monthly_partitions


def test_with_mixed_distinct_partitions_defs_executes_single_model_selection(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Executing a single-model selection of a mixed definition must reach the dbt call.

    The definition holds one daily and one monthly model. Selecting one model with its own
    partition key must run, rather than being rejected by the execution-time partitions check.
    """
    (tmp_path / "dbt_project.yml").write_text("name: p\n")
    daily_partitions = DailyPartitionsDefinition(start_date="2026-01-01")
    monthly_partitions = MonthlyPartitionsDefinition(start_date="2026-01-01")
    partitions_by_model = {
        "daily_model": daily_partitions,
        "monthly_model": monthly_partitions,
    }

    class MixedPartitionsTranslator(DagsterDbtTranslator):
        def get_partitions_def(
            self, dbt_resource_props: Mapping[str, Any]
        ) -> PartitionsDefinition | None:
            return partitions_by_model[dbt_resource_props["name"]]

    @dbt_assets(
        manifest=_make_daily_monthly_manifest(),
        dagster_dbt_translator=MixedPartitionsTranslator(),
    )
    def my_dbt_assets(context: AssetExecutionContext, dbt: DbtCliResource):
        yield from dbt.cli(["build"], context=context).stream()

    invocations: list[list[str]] = []

    class _StubInvocation:
        def __init__(self, args: list[str]) -> None:
            self._args = args

        def stream(self) -> Iterator:
            invocations.append(self._args)
            return iter(())

    monkeypatch.setattr(
        DbtCliResource, "cli", lambda self, args, **kwargs: _StubInvocation(list(args))
    )

    defs = Definitions(
        assets=[my_dbt_assets],
        jobs=[
            define_asset_job("daily_job", selection=["daily_model"]),
            define_asset_job("monthly_job", selection=["monthly_model"]),
        ],
        resources={"dbt": DbtCliResource(project_dir=tmp_path)},
    )

    for job_name in ["daily_job", "monthly_job"]:
        invocations.clear()
        result = defs.resolve_job_def(job_name).execute_in_process(partition_key="2026-01-01")
        assert result.success
        assert invocations, f"{job_name} never reached the dbt call"


def test_with_mixed_distinct_partitions_defs_selecting_both_raises(tmp_path: Path) -> None:
    """Selecting assets with distinct partitions defs together must still fail.

    Covers:
    - explicit define_asset_job (rejected by core with DagsterInvalidDefinitionError)
    - implicit global asset job with partition_key (rejected by core with CheckError)
    - implicit global asset job without partition_key calling dbt.cli (rejected by
      _validate_no_mixed_partitions_defs with DagsterInvalidDefinitionError)
    """
    (tmp_path / "dbt_project.yml").write_text("name: p\n")
    daily_partitions = DailyPartitionsDefinition(start_date="2026-01-01")
    monthly_partitions = MonthlyPartitionsDefinition(start_date="2026-01-01")
    multi_partitions = MultiPartitionsDefinition(
        {"date": daily_partitions, "symbol": StaticPartitionsDefinition(["XRP/USDT"])}
    )

    for other_partitions, other_key in [
        (monthly_partitions, "2026-01-01"),
        (multi_partitions, "2026-01-01|XRP/USDT"),
    ]:
        partitions_by_model = {
            "daily_model": daily_partitions,
            "monthly_model": other_partitions,
        }

        class MixedPartitionsTranslator(DagsterDbtTranslator):
            def get_partitions_def(
                self, dbt_resource_props: Mapping[str, Any]
            ) -> PartitionsDefinition | None:
                return partitions_by_model[dbt_resource_props["name"]]

        @dbt_assets(
            manifest=_make_daily_monthly_manifest(),
            dagster_dbt_translator=MixedPartitionsTranslator(),
        )
        def my_dbt_assets(context: AssetExecutionContext, dbt: DbtCliResource):
            yield from dbt.cli(["build"], context=context).stream()

        defs = Definitions(
            assets=[my_dbt_assets],
            jobs=[
                define_asset_job("mixed_job", selection=["daily_model", "monthly_model"]),
            ],
            resources={"dbt": DbtCliResource(project_dir=tmp_path)},
        )

        with pytest.raises(DagsterInvalidDefinitionError) as exc_info:
            defs.resolve_job_def("mixed_job")
        assert "different partitions definitions" in str(exc_info.value.__cause__)

        implicit_job = defs.resolve_implicit_global_asset_job_def()
        with pytest.raises(
            CheckError, match="There is no PartitionsDefinition shared by all the provided assets"
        ):
            implicit_job.execute_in_process(
                asset_selection=[AssetKey("daily_model"), AssetKey("monthly_model")],
                partition_key=other_key,
            )

        with pytest.raises(
            DagsterInvalidDefinitionError,
            match="more than one distinct partitions definition",
        ):
            implicit_job.execute_in_process(
                asset_selection=[AssetKey("daily_model"), AssetKey("monthly_model")],
            )


def test_dbt_meta_auto_materialize_policy(test_meta_config_manifest: dict[str, Any]) -> None:
    expected_auto_materialize_policy = AutoMaterializePolicy.eager()
    expected_specs_by_key = {
        spec.key: spec for spec in build_dbt_asset_specs(manifest=test_meta_config_manifest)
    }

    @dbt_assets(manifest=test_meta_config_manifest)
    def my_dbt_assets(): ...

    auto_materialize_policies = my_dbt_assets.auto_materialize_policies_by_key.items()
    assert auto_materialize_policies

    for asset_key, auto_materialize_policy in auto_materialize_policies:
        assert auto_materialize_policy == expected_auto_materialize_policy
        assert (
            expected_specs_by_key[asset_key].auto_materialize_policy
            == expected_auto_materialize_policy
        )


def test_dbt_meta_asset_key(test_meta_config_manifest: dict[str, Any]) -> None:
    expected_specs_by_key = {
        spec.key: spec for spec in build_dbt_asset_specs(manifest=test_meta_config_manifest)
    }

    @dbt_assets(manifest=test_meta_config_manifest)
    def my_dbt_assets(): ...

    # Assert that source asset keys are set properly.
    assert AssetKey(["customized", "source", "jaffle_shop", "main", "raw_customers"]) in set(
        my_dbt_assets.keys_by_input_name.values()
    )

    # Assert that models asset keys are set properly.
    assert {
        AssetKey(["customized", "staging", "customers"]),
        AssetKey(["customized", "staging", "orders"]),
        AssetKey(["customized", "staging", "payments"]),
    }.issubset(my_dbt_assets.keys)
    assert {
        AssetKey(["customized", "staging", "customers"]),
        AssetKey(["customized", "staging", "orders"]),
        AssetKey(["customized", "staging", "payments"]),
    }.issubset(expected_specs_by_key.keys())


def test_dbt_config_group(test_meta_config_manifest: dict[str, Any]) -> None:
    expected_specs_by_key = {
        spec.key: spec for spec in build_dbt_asset_specs(manifest=test_meta_config_manifest)
    }

    @dbt_assets(manifest=test_meta_config_manifest)
    def my_dbt_assets(): ...

    assert my_dbt_assets.group_names_by_key == {
        asset_key: spec.group_name or "default" for asset_key, spec in expected_specs_by_key.items()
    }
    assert my_dbt_assets.group_names_by_key == {
        AssetKey(["customers"]): "default",
        # If a model has a Dagster group name specified under `meta`, use that.
        AssetKey(["customized", "staging", "customers"]): "customized_dagster_group",
        # If a model has a dbt group name specified under `group`, use that.
        AssetKey(["customized", "staging", "orders"]): "customized_dbt_model_group",
        # If a model has both a Dagster group and dbt group, use the Dagster group.
        AssetKey(["customized", "staging", "payments"]): "customized_dagster_group",
        AssetKey(["orders"]): "default",
        AssetKey(["raw_customers"]): "customized_dbt_seed_group",
        AssetKey(["raw_orders"]): "customized_dbt_seed_group",
        AssetKey(["raw_payments"]): "customized_dbt_seed_group",
    }


def test_dbt_config_tags(test_meta_config_manifest: dict[str, Any]) -> None:
    expected_specs_by_key = {
        spec.key: spec for spec in build_dbt_asset_specs(manifest=test_meta_config_manifest)
    }

    @dbt_assets(manifest=test_meta_config_manifest)
    def my_dbt_assets(): ...

    assert expected_specs_by_key[AssetKey("customers")].tags == {
        "foo": "",
        "bar-baz": "",
        **build_kind_tag("duckdb"),
        **build_kind_tag("dbt"),
    }
    assert my_dbt_assets.tags_by_key[AssetKey("customers")] == {
        "foo": "",
        "bar-baz": "",
        **build_kind_tag("duckdb"),
        **build_kind_tag("dbt"),
    }
    for asset_key in my_dbt_assets.keys - {AssetKey("customers")}:
        assert has_kind(my_dbt_assets.tags_by_key[asset_key], "duckdb")
        assert expected_specs_by_key[asset_key].tags == {
            **build_kind_tag("duckdb"),
            **build_kind_tag("dbt"),
        }


def test_dbt_meta_owners(test_meta_config_manifest: dict[str, Any]) -> None:
    expected_dbt_model_owners = ["kafka@amerika.com"]
    expected_dbt_seed_owners = ["kafka@judgment.com"]
    expected_dagster_owners = ["kafka@castle.com"]
    expected_specs_by_key = {
        spec.key: spec for spec in build_dbt_asset_specs(manifest=test_meta_config_manifest)
    }

    @dbt_assets(manifest=test_meta_config_manifest)
    def my_dbt_assets(): ...

    owners_by_key = {spec.key: spec.owners for spec in my_dbt_assets.specs}
    assert owners_by_key == {
        asset_key: spec.owners for asset_key, spec in expected_specs_by_key.items()
    }
    assert owners_by_key == {
        AssetKey(["customers"]): [],
        # If a model has Dagster owners specified under `meta`, use that.
        AssetKey(["customized", "staging", "customers"]): [],
        # If a model has a dbt owner specified under `group`, use that.
        AssetKey(["customized", "staging", "orders"]): expected_dbt_model_owners,
        # If a model has both Dagster owners and a dbt owner, use the Dagster owner.
        AssetKey(["customized", "staging", "payments"]): expected_dagster_owners,
        AssetKey(["orders"]): [],
        AssetKey(["raw_customers"]): expected_dbt_seed_owners,
        AssetKey(["raw_orders"]): expected_dbt_seed_owners,
        AssetKey(["raw_payments"]): expected_dbt_seed_owners,
    }


def test_dbt_with_downstream_asset_via_definition(test_meta_config_manifest: dict[str, Any]):
    @dbt_assets(manifest=test_meta_config_manifest)
    def my_dbt_assets(): ...

    @asset(deps=[my_dbt_assets])
    def downstream_of_dbt():
        return None

    assert len(list(downstream_of_dbt.input_names)) == 8
    for input_name in downstream_of_dbt.input_names:
        input_dagster_type = downstream_of_dbt.op.ins[input_name].dagster_type

        assert isinstance(input_dagster_type, DagsterType) and input_dagster_type.is_nothing


def test_dbt_with_downstream_asset(test_meta_config_manifest: dict[str, Any]):
    @dbt_assets(manifest=test_meta_config_manifest)
    def my_dbt_assets(): ...

    @asset(deps=[AssetKey("orders"), AssetKey(["customized", "staging", "payments"])])
    def downstream_of_dbt():
        return None

    assert len(list(downstream_of_dbt.input_names)) == 2
    for input_name in downstream_of_dbt.input_names:
        input_dagster_type = downstream_of_dbt.op.ins[input_name].dagster_type

        assert isinstance(input_dagster_type, DagsterType) and input_dagster_type.is_nothing


def test_dbt_with_custom_resource_key(test_meta_config_manifest: dict[str, Any]) -> None:
    dbt_resource_key = "my_custom_dbt_resource_key"

    @dbt_assets(manifest=test_meta_config_manifest, required_resource_keys={dbt_resource_key})
    def my_dbt_assets(context: AssetExecutionContext):
        dbt = getattr(context.resources, dbt_resource_key)

        yield from dbt.cli(["build"], context=context).stream()

    result = materialize(
        [my_dbt_assets],
        resources={dbt_resource_key: DbtCliResource(project_dir=os.fspath(test_meta_config_path))},
    )
    assert result.success


def test_dbt_with_dotted_dependency_names(test_dbt_alias_manifest: dict[str, Any]) -> None:
    @dbt_assets(manifest=test_dbt_alias_manifest)
    def my_dbt_assets(context: AssetExecutionContext, dbt: DbtCliResource):
        yield from dbt.cli(["build"], context=context).stream()

    result = materialize(
        [my_dbt_assets],
        resources={"dbt": DbtCliResource(project_dir=os.fspath(test_dbt_alias_path))},
    )
    assert result.success


def test_dbt_with_model_versions(test_dbt_model_versions_manifest: dict[str, Any]) -> None:
    @dbt_assets(manifest=test_dbt_model_versions_manifest)
    def my_dbt_assets(context: AssetExecutionContext, dbt: DbtCliResource):
        yield from dbt.cli(["build"], context=context).stream()

    assert {
        AssetKey(["stg_customers_v1"]),
        AssetKey(["stg_customers_v2"]),
    }.issubset(my_dbt_assets.keys)

    result = materialize(
        [my_dbt_assets],
        resources={"dbt": DbtCliResource(project_dir=os.fspath(test_dbt_model_versions_path))},
    )
    assert result.success


def test_dbt_with_python_interleaving(
    test_dbt_python_interleaving_manifest: dict[str, Any],
) -> None:
    @dbt_assets(manifest=test_dbt_python_interleaving_manifest)
    def my_dbt_assets(context: AssetExecutionContext, dbt: DbtCliResource):
        yield from dbt.cli(["build"], context=context).stream()

    assert set(my_dbt_assets.keys_by_input_name.values()) == {
        AssetKey(["dagster", "python_augmented_customers"]),
        # these inputs are necessary for copies of this asset to properly reflect the dependencies
        # of this asset when it is automatically subset
        AssetKey("raw_customers"),
        AssetKey("raw_orders"),
        AssetKey("raw_payments"),
        AssetKey("stg_orders"),
        AssetKey("stg_payments"),
    }

    @asset(key_prefix="dagster", deps=["raw_customers"])
    def python_augmented_customers(): ...

    defs = Definitions(
        assets=[my_dbt_assets, python_augmented_customers],
        resources={"dbt": DbtCliResource(project_dir=os.fspath(test_dbt_python_interleaving_path))},
    )
    global_job = defs.resolve_implicit_global_asset_job_def()
    # my_dbt_assets gets split up
    assert global_job.dependencies == {
        # no dependencies for the first invocation of my_dbt_assets
        NodeInvocation(name="my_dbt_assets", alias="my_dbt_assets_2"): {},
        # the python augmented customers asset depends on the second invocation of my_dbt_assets
        NodeInvocation(name="dagster__python_augmented_customers"): {
            "raw_customers": DependencyDefinition(node="my_dbt_assets_2", output="raw_customers")
        },
        # the second invocation of my_dbt_assets depends on the first, and the python step
        NodeInvocation(name="my_dbt_assets"): {
            "__subset_input__stg_orders": BlockingAssetChecksDependencyDefinition(
                asset_check_dependencies=[
                    DependencyDefinition(
                        node="my_dbt_assets_2",
                        output="stg_orders_accepted_values_stg_orders_status__placed__shipped__completed__return_pending__returned",
                    ),
                    DependencyDefinition(
                        node="my_dbt_assets_2",
                        output="stg_orders_not_null_stg_orders_order_id",
                    ),
                    DependencyDefinition(
                        node="my_dbt_assets_2",
                        output="stg_orders_unique_stg_orders_order_id",
                    ),
                ],
                other_dependency=DependencyDefinition(node="my_dbt_assets_2", output="stg_orders"),
            ),
            "__subset_input__stg_payments": BlockingAssetChecksDependencyDefinition(
                asset_check_dependencies=[
                    DependencyDefinition(
                        node="my_dbt_assets_2",
                        output="stg_payments_accepted_values_stg_payments_payment_method__credit_card__coupon__bank_transfer__gift_card",
                    ),
                    DependencyDefinition(
                        node="my_dbt_assets_2",
                        output="stg_payments_not_null_stg_payments_payment_id",
                    ),
                    DependencyDefinition(
                        node="my_dbt_assets_2",
                        output="stg_payments_unique_stg_payments_payment_id",
                    ),
                ],
                other_dependency=DependencyDefinition(
                    node="my_dbt_assets_2", output="stg_payments"
                ),
            ),
            "dagster_python_augmented_customers": DependencyDefinition(
                node="dagster__python_augmented_customers", output="result"
            ),
        },
    }
    # two distinct node definitions, but 3 nodes overall
    assert len(global_job.all_node_defs) == 2
    assert len(global_job.nodes) == 3

    result = global_job.execute_in_process()
    assert result.success

    # now make sure that if you just select these two, we still get a valid dependency graph where
    # customers executes after its parent "stg_orders", even though the python step is not selected
    # update: now this all just executes in one step!
    subset_job = global_job.get_subset(
        asset_selection={AssetKey("stg_orders"), AssetKey("customers")}
    )
    assert subset_job.dependencies == {
        # no dependencies for the first invocation of my_dbt_assets
        NodeInvocation(name="my_dbt_assets", alias=None): {},
    }
    result = subset_job.execute_in_process()
    assert result.success
    assert len(result.asset_materializations_for_node("my_dbt_assets")) == 2


@pytest.mark.parametrize("select", ["fqn:*", "tag:test"])
def test_dbt_with_semantic_models_and_saved_queries(
    test_dbt_semantic_models_manifest: dict[str, Any], select: str
) -> None:
    @dbt_assets(manifest=test_dbt_semantic_models_manifest, select=select)
    def my_dbt_assets(context: AssetExecutionContext, dbt: DbtCliResource):
        yield from dbt.cli(["build"], context=context).stream()

    result = materialize(
        [my_dbt_assets],
        resources={"dbt": DbtCliResource(project_dir=os.fspath(test_dbt_semantic_models_path))},
    )
    assert result.success


@pytest.mark.skipif(
    DBT_PYTHON_VERSION is not None and DBT_PYTHON_VERSION < version.parse("1.8.0"),
    reason="dbt unit test support is only available in `dbt-core>=1.8.0`",
)
@pytest.mark.parametrize("select", ["fqn:*", "tag:test"])
def test_dbt_with_unit_tests(test_dbt_unit_tests_manifest: dict[str, Any], select: str) -> None:
    @dbt_assets(
        manifest=test_dbt_unit_tests_manifest,
        select=select,
    )
    def my_dbt_assets(context: AssetExecutionContext, dbt: DbtCliResource):
        yield from dbt.cli(["build"], context=context).stream()

    result = materialize(
        [my_dbt_assets],
        resources={"dbt": DbtCliResource(project_dir=os.fspath(test_dbt_unit_tests_path))},
    )
    assert result.success


@pytest.mark.skipif(
    DBT_PYTHON_VERSION is not None and DBT_PYTHON_VERSION < version.parse("1.8.0"),
    reason="dbt unit test support is only available in `dbt-core>=1.8.0`",
)
@pytest.mark.parametrize(
    "selection",
    # the subset leaves out `orders`, and builds the upstream seeds and views `customers` reads
    [None, AssetSelection.assets("customers").upstream()],
    ids=["full", "subset"],
)
def test_dbt_exclude_unit_tests(
    test_dbt_unit_tests_manifest: dict[str, Any],
    selection: AssetSelection | None,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # Unit tests aren't asset checks, so the definition's exclude is what keeps them out of a run.
    # A subset builds its own --select, and dbt adds the selected models' unit tests back.
    unit_tests_run: list[str] = []
    if selection is not None:
        # Eager selection would also run the orders -> customers relationships test, which fails
        # when `orders` isn't already in the DuckDB file.
        monkeypatch.setenv("DBT_INDIRECT_SELECTION", "cautious")

    @dbt_assets(manifest=test_dbt_unit_tests_manifest, exclude="resource_type:unit_test")
    def my_dbt_assets(context: AssetExecutionContext, dbt: DbtCliResource):
        dbt_cli_invocation = dbt.cli(["build"], context=context)
        yield from dbt_cli_invocation.stream()

        run_results = dbt_cli_invocation.get_artifact("run_results.json")
        unit_tests_run.extend(
            result["unique_id"]
            for result in run_results["results"]
            if result["unique_id"].startswith("unit_test.")
        )

    result = materialize(
        [my_dbt_assets],
        resources={"dbt": DbtCliResource(project_dir=os.fspath(test_dbt_unit_tests_path))},
        selection=selection,
    )
    assert result.success
    assert unit_tests_run == []


@pytest.mark.dbt2
def test_dbt_selector_subset(test_jaffle_shop_manifest: dict[str, Any]) -> None:
    # `selector` can't be combined with `exclude`, so a subset of a selector-based definition
    # selects only the subsetted nodes and gets no `--exclude`.
    dbt_args: list[str] = []

    @dbt_assets(
        manifest=test_jaffle_shop_manifest,
        selector="raw_customer_child_models",
        # Without dbt-core, selection is evaluated with the dbt CLI, which needs the project.
        project=DbtProject(project_dir=test_jaffle_shop_path) if IS_FUSION else None,
    )
    def my_dbt_assets(context: AssetExecutionContext, dbt: DbtCliResource):
        dbt_cli_invocation = dbt.cli(["build"], context=context)
        yield from dbt_cli_invocation.stream()
        args = dbt_cli_invocation.process.args
        assert isinstance(args, list)
        dbt_args.extend(str(arg) for arg in args)

    assert my_dbt_assets.keys == {AssetKey("stg_customers"), AssetKey("customers")}

    # the selector leaves out the seeds `stg_customers` reads
    dbt = DbtCliResource(project_dir=os.fspath(test_jaffle_shop_path))
    dbt.cli(["seed"], manifest=test_jaffle_shop_manifest).wait()

    result = materialize(
        [my_dbt_assets],
        resources={"dbt": dbt},
        selection=AssetSelection.assets("stg_customers"),
    )
    assert result.success
    assert {event.asset_key for event in result.get_asset_materialization_events()} == {
        AssetKey("stg_customers")
    }
    assert "--select" in dbt_args
    assert "--selector" not in dbt_args
    assert "--exclude" not in dbt_args


@pytest.mark.dbt2
@pytest.mark.skipif(
    DBT_PYTHON_VERSION is not None and DBT_PYTHON_VERSION < version.parse("1.11.0"),
    reason="dbt udf support is only available in `dbt-core>=1.11.0`",
)
@pytest.mark.parametrize("select", ["fqn:*", "tag:test"])
def test_dbt_with_functions(test_dbt_functions_manifest: dict[str, Any], select: str) -> None:
    @dbt_assets(
        manifest=test_dbt_functions_manifest,
        select=select,
        # Without dbt-core, selection is evaluated with the dbt CLI, which needs the project.
        project=DbtProject(project_dir=test_dbt_functions_path) if IS_FUSION else None,
    )
    def my_dbt_assets(context: AssetExecutionContext, dbt: DbtCliResource):
        # duckdb can't create the Python UDF
        yield from dbt.cli(["build", "--exclude", "is_positive_int"], context=context).stream()

    # A singular test that calls a function is still a check on its one model.
    [check_spec] = [
        spec
        for spec in my_dbt_assets.check_specs
        if spec.name == "assert_doubled_order_id_matches_function"
    ]
    assert check_spec.asset_key == AssetKey(["doubled_orders"])
    assert list(check_spec.additional_deps) == []

    result = materialize(
        [my_dbt_assets],
        resources={"dbt": DbtCliResource(project_dir=os.fspath(test_dbt_functions_path))},
    )
    assert result.success


def test_dbt_with_invalid_self_dependencies(
    test_asset_key_exceptions_manifest: dict[str, Any],
) -> None:
    expected_error_message = "\n".join(
        [
            "The following dbt resources have the asset key `['jaffle_shop', 'stg_customers']`:",
            "  - `model.test_dagster_asset_key_exceptions.stg_customers` (models/staging/stg_customers.sql)",
            "  - `source.test_dagster_asset_key_exceptions.jaffle_shop.stg_customers` (models/sources.yml)",
        ]
    )

    with pytest.raises(
        DagsterInvalidDefinitionError,
        match=DUPLICATE_ASSET_KEY_ERROR_MESSAGE,
    ) as exc_info:

        @dbt_assets(manifest=test_asset_key_exceptions_manifest)
        def my_dbt_assets(): ...

    assert expected_error_message in str(exc_info.value)


def test_dbt_with_duplicate_asset_keys(test_meta_config_manifest: dict[str, Any]) -> None:
    class CustomDagsterDbtTranslator(DagsterDbtTranslator):
        def get_asset_key(self, dbt_resource_props: Mapping[str, Any]) -> AssetKey:
            asset_key = super().get_asset_key(dbt_resource_props)
            if asset_key in [AssetKey("orders"), AssetKey("customers")]:
                return AssetKey(["duplicate"])

            return asset_key

    expected_error_message = "\n".join(
        [
            "The following dbt resources have the asset key `['duplicate']`:",
            "  - `model.test_dagster_meta_config.customers` (models/customers.sql)",
            "  - `model.test_dagster_meta_config.orders` (models/orders.sql)",
        ]
    )

    with pytest.raises(
        DagsterInvalidDefinitionError,
        match=DUPLICATE_ASSET_KEY_ERROR_MESSAGE,
    ) as exc_info:

        @dbt_assets(
            manifest=test_meta_config_manifest,
            dagster_dbt_translator=CustomDagsterDbtTranslator(),
        )
        def my_dbt_assets(): ...

    assert expected_error_message in str(exc_info.value)


def test_dbt_with_duplicate_source_asset_keys(
    test_duplicate_source_asset_key_manifest: dict[str, Any],
) -> None:
    expected_error_message = "\n".join(
        [
            "The following dbt resources have the asset key `['duplicate']`:",
            "  - `source.test_dagster_duplicate_source_asset_key.jaffle_shop.raw_customers` (models/sources.yml)",
            "  - `source.test_dagster_duplicate_source_asset_key.jaffle_shop.raw_orders` (models/sources.yml)",
            "  - `source.test_dagster_duplicate_source_asset_key.jaffle_shop.raw_payments` (models/sources.yml)",
        ]
    )

    with pytest.raises(
        DagsterInvalidDefinitionError,
        match=DUPLICATE_ASSET_KEY_ERROR_MESSAGE,
    ) as exc_info:

        @dbt_assets(manifest=test_duplicate_source_asset_key_manifest)
        def my_dbt_assets_with_duplicate_source_asset_keys(): ...

    assert expected_error_message in str(exc_info.value)

    # Duplicate dbt model asset keys are still not allowed.
    class CustomDagsterDbtTranslator(DagsterDbtTranslator):
        def get_asset_key(self, dbt_resource_props: Mapping[str, Any]) -> AssetKey:
            asset_key = super().get_asset_key(dbt_resource_props)
            if asset_key in [AssetKey("orders"), AssetKey("customers")]:
                return AssetKey(["duplicate"])

            return asset_key

    with pytest.raises(
        DagsterInvalidDefinitionError,
        match=DUPLICATE_ASSET_KEY_ERROR_MESSAGE,
    ):

        @dbt_assets(
            manifest=test_duplicate_source_asset_key_manifest,
            dagster_dbt_translator=CustomDagsterDbtTranslator(
                settings=DagsterDbtTranslatorSettings(enable_duplicate_source_asset_keys=True)
            ),
        )
        def my_dbt_assets_with_duplicate_model_asset_keys(): ...

    @dbt_assets(
        manifest=test_duplicate_source_asset_key_manifest,
        dagster_dbt_translator=DagsterDbtTranslator(
            settings=DagsterDbtTranslatorSettings(enable_duplicate_source_asset_keys=True)
        ),
    )
    def my_dbt_assets(): ...

    assert set(my_dbt_assets.keys_by_input_name.values()) == {
        AssetKey(["duplicate"]),
        AssetKey(["stg_customers"]),
        AssetKey(["stg_orders"]),
        AssetKey(["stg_payments"]),
    }
    assert set(my_dbt_assets.keys_by_output_name.values()) == {
        AssetKey(["stg_customers"]),
        AssetKey(["stg_orders"]),
        AssetKey(["stg_payments"]),
        AssetKey(["customers"]),
        AssetKey(["orders"]),
    }


def test_dbt_enable_source_metadata_with_multiple_assets_defs(
    test_asset_checks_manifest: dict[str, Any],
) -> None:

    @dbt_assets(
        manifest=test_asset_checks_manifest,
        select="stg_customers",
        dagster_dbt_translator=DagsterDbtTranslator(),
    )
    def stg_customers_assets(): ...

    @dbt_assets(
        manifest=test_asset_checks_manifest,
        select="stg_customers_again",
        dagster_dbt_translator=DagsterDbtTranslator(),
    )
    def stg_customers_again_assets(): ...

    asset_graph = Definitions(
        assets=[stg_customers_assets, stg_customers_again_assets],
    ).resolve_asset_graph()

    # The shared source resolves to a single stub node referenced by both models.
    raw_customers_key = AssetKey(["jaffle_shop", "raw_customers"])
    assert raw_customers_key in asset_graph.get_all_asset_keys()
    assert {AssetKey(["stg_customers"]), AssetKey(["stg_customers_again"])} <= {
        child for child in asset_graph.get(raw_customers_key).child_keys
    }


def with_renamed_dbt_project(manifest: dict[str, Any], new_project: str) -> dict[str, Any]:
    """Copy a manifest as if its sources belonged to a different dbt project.

    The source AssetKeys are unchanged (they derive from source name + table) but each source
    unique_id embeds the new project name, mirroring a single source referenced by two distinct
    dbt projects.
    """
    renamed = copy.deepcopy(manifest)
    old_project = renamed["metadata"]["project_name"]
    unique_id_remap: dict[str, str] = {}

    renamed_sources: dict[str, Any] = {}
    for unique_id, source_props in renamed["sources"].items():
        new_unique_id = unique_id.replace(f"source.{old_project}.", f"source.{new_project}.", 1)
        unique_id_remap[unique_id] = new_unique_id
        source_props["unique_id"] = new_unique_id
        source_props["package_name"] = new_project
        renamed_sources[new_unique_id] = source_props
    renamed["sources"] = renamed_sources

    for node_props in renamed["nodes"].values():
        depends_on = node_props.get("depends_on", {}).get("nodes")
        if depends_on:
            node_props["depends_on"]["nodes"] = [
                unique_id_remap.get(dep, dep) for dep in depends_on
            ]

    # dbt's node selector resolves the graph from parent_map/child_map, so remap those too.
    for graph_key in ("parent_map", "child_map"):
        graph = renamed.get(graph_key)
        if graph:
            renamed[graph_key] = {
                unique_id_remap.get(node, node): [unique_id_remap.get(edge, edge) for edge in edges]
                for node, edges in graph.items()
            }

    renamed["metadata"]["project_name"] = new_project
    renamed["metadata"]["project_id"] = f"project_id_{new_project}"
    return renamed


def test_dbt_enable_source_metadata_across_distinct_manifests(
    test_asset_checks_manifest: dict[str, Any],
) -> None:
    # A single source can be referenced by models built from two different dbt projects (e.g. one
    # feeding a model and another feeding a snapshot). Each project's manifest gives that source a
    # different unique_id and project_id, since the project identity is embedded in them. Such
    # dbt-namespaced dep metadata must be omitted from source deps so the two projects produce
    # identical metadata and the shared stub asset resolves instead of raising a conflict.
    manifest_a = test_asset_checks_manifest
    manifest_b = with_renamed_dbt_project(manifest_a, "other_project")

    @dbt_assets(manifest=manifest_a, select="stg_customers")
    def project_a_assets(): ...

    @dbt_assets(manifest=manifest_b, select="stg_customers_again")
    def project_b_assets(): ...

    # Resolves without raising "Conflicting metadata found on AssetDeps".
    asset_graph = Definitions(
        assets=[project_a_assets, project_b_assets],
    ).resolve_asset_graph()

    raw_customers_key = AssetKey(["jaffle_shop", "raw_customers"])
    assert {AssetKey(["stg_customers"]), AssetKey(["stg_customers_again"])} <= set(
        asset_graph.get(raw_customers_key).child_keys
    )

    # Value-stable source metadata survives on the deps; dbt-namespaced metadata (which differs
    # per project) does not.
    for assets_def in (project_a_assets, project_b_assets):
        for spec in assets_def.specs:
            for dep in spec.deps:
                if dep.asset_key == raw_customers_key:
                    assert "dagster/table_name" in dep.metadata
                    assert not any(key.startswith("dagster_dbt/") for key in dep.metadata)


def test_dbt_enable_source_metadata_dedupes_collapsed_sources(
    test_duplicate_source_asset_key_manifest: dict[str, Any],
) -> None:

    manifest = copy.deepcopy(test_duplicate_source_asset_key_manifest)
    # Make stg_customers reference all three sources, exercising the per-spec case.
    stg_customers_id = "model.test_dagster_duplicate_source_asset_key.stg_customers"
    manifest["nodes"][stg_customers_id]["depends_on"]["nodes"] = [
        "source.test_dagster_duplicate_source_asset_key.jaffle_shop.raw_customers",
        "source.test_dagster_duplicate_source_asset_key.jaffle_shop.raw_orders",
        "source.test_dagster_duplicate_source_asset_key.jaffle_shop.raw_payments",
    ]

    class CollapseSourcesTranslator(DagsterDbtTranslator):
        def get_asset_key(self, dbt_resource_props: Mapping[str, Any]) -> AssetKey:
            if dbt_resource_props["resource_type"] == "source":
                return AssetKey(["raw_data"])
            return super().get_asset_key(dbt_resource_props)

    @dbt_assets(
        manifest=manifest,
        dagster_dbt_translator=CollapseSourcesTranslator(
            settings=DagsterDbtTranslatorSettings(
                enable_duplicate_source_asset_keys=True,
                enable_source_metadata=True,
            )
        ),
    )
    def my_dbt_assets(): ...

    raw_data_key = AssetKey(["raw_data"])

    # (a) The three collapsed source deps within stg_customers's spec are deduped to one.
    stg_customers_spec = next(
        spec for spec in my_dbt_assets.specs if spec.key == AssetKey(["stg_customers"])
    )
    stg_customers_parents = [dep.asset_key for dep in stg_customers_spec.deps]
    assert stg_customers_parents.count(raw_data_key) == 1

    # All deps to the colliding key carry no source-specific metadata, regardless of
    # which source produced them.
    for spec in my_dbt_assets.specs:
        for dep in spec.deps:
            if dep.asset_key == raw_data_key:
                assert not dep.metadata, (
                    f"Expected empty metadata on dep to colliding key for spec {spec.key}, "
                    f"got {dep.metadata}"
                )

    # (b) The full graph resolves without conflicting stub metadata across specs.
    asset_graph = Definitions(assets=[my_dbt_assets]).resolve_asset_graph()
    raw_data_node = asset_graph.get(raw_data_key)
    assert {
        AssetKey(["stg_customers"]),
        AssetKey(["stg_orders"]),
        AssetKey(["stg_payments"]),
    } <= set(raw_data_node.child_keys)
