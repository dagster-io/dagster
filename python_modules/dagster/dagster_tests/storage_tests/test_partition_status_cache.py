from collections.abc import Sequence

import dagster as dg
import pytest
from dagster._core.asset_graph_view.asset_graph_view import AssetGraphView
from dagster._core.definitions.partitions.context import partition_loading_context
from dagster._core.storage.partition_status_cache import get_validated_partition_keys

from dagster_tests.storage_tests.utils.partition_status_cache import TestPartitionStatusCache


class TestSqlPartitionStatusCache(TestPartitionStatusCache):
    @pytest.fixture
    def instance(self):
        with dg.instance_for_test() as the_instance:
            yield the_instance


def test_validating_dynamic_partition_keys_does_not_load_full_partition_set(monkeypatch):
    partitions_def = dg.DynamicPartitionsDefinition(name="foo")
    all_keys = [f"key_{i}" for i in range(500)]

    with dg.instance_for_test() as instance:
        instance.add_dynamic_partitions("foo", all_keys)

        full_fetches: list[str] = []
        membership_lookups: list[list[str]] = []
        original_get = instance.get_dynamic_partitions
        original_existing = instance.get_existing_dynamic_partitions

        def _spy_get(partitions_def_name):
            full_fetches.append(partitions_def_name)
            return original_get(partitions_def_name)

        def _spy_existing(partitions_def_name, partition_keys):
            membership_lookups.append(sorted(partition_keys))
            return original_existing(partitions_def_name, partition_keys)

        monkeypatch.setattr(instance, "get_dynamic_partitions", _spy_get)
        monkeypatch.setattr(instance, "get_existing_dynamic_partitions", _spy_existing)

        with partition_loading_context(dynamic_partitions_store=instance):
            assert get_validated_partition_keys(partitions_def, {"key_1", "key_2", "nope"}) == {
                "key_1",
                "key_2",
            }
            # validating every key is still one batched lookup, not a fetch of the whole key set
            assert get_validated_partition_keys(partitions_def, {*all_keys, "nope"}) == set(
                all_keys
            )

        assert full_fetches == []
        assert membership_lookups[0] == ["key_1", "key_2", "nope"]
        assert len(membership_lookups) == 2


def test_asset_graph_view_loads_dynamic_partition_keys_once_for_all_assets(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    partitions_def = dg.DynamicPartitionsDefinition(name="foo")

    def _asset(name: str) -> dg.AssetsDefinition:
        @dg.asset(name=name, partitions_def=partitions_def)
        def _the_asset() -> None: ...

        return _the_asset

    defs = dg.Definitions(assets=[_asset(f"asset_{i}") for i in range(5)])
    asset_keys = [dg.AssetKey(f"asset_{i}") for i in range(5)]

    with dg.instance_for_test() as instance:
        instance.add_dynamic_partitions("foo", ["a", "b"])
        for asset_key in asset_keys:
            instance.report_runless_asset_event(dg.AssetMaterialization(asset_key, partition="a"))

        full_fetches: list[str] = []
        original_get = instance.get_dynamic_partitions

        def _spy_get(partitions_def_name: str) -> Sequence[str]:
            full_fetches.append(partitions_def_name)
            return original_get(partitions_def_name)

        monkeypatch.setattr(instance, "get_dynamic_partitions", _spy_get)

        def _materialized_partition_keys() -> list[set[str]]:
            values = instance.event_log_storage.get_asset_status_cache_values(
                [(asset_key, partitions_def) for asset_key in asset_keys],
                AssetGraphView.for_test(defs, instance),
            )
            return [
                set(
                    value.deserialize_materialized_partition_subsets(
                        partitions_def
                    ).get_partition_keys()
                )
                for value in values
                if value
            ]

        assert _materialized_partition_keys() == [{"a"}] * 5
        assert full_fetches == ["foo"]

        # a new view picks up partitions that were added since the previous one
        instance.add_dynamic_partitions("foo", ["c"])
        instance.report_runless_asset_event(dg.AssetMaterialization(asset_keys[0], partition="c"))
        full_fetches.clear()
        assert _materialized_partition_keys() == [{"a", "c"}, *[{"a"}] * 4]
        assert full_fetches == ["foo"]


@pytest.mark.parametrize("change", ["add", "delete"])
def test_status_cache_recovers_from_dynamic_partition_change_within_asset_graph_view(
    change: str,
) -> None:
    partitions_def = dg.DynamicPartitionsDefinition(name="foo")

    @dg.asset(partitions_def=partitions_def)
    def the_asset() -> None: ...

    defs = dg.Definitions(assets=[the_asset])

    with dg.instance_for_test() as instance:

        def _materialized_partition_keys(view: AssetGraphView) -> set[str]:
            [value] = instance.event_log_storage.get_asset_status_cache_values(
                [(the_asset.key, partitions_def)], view
            )
            assert value
            return set(
                value.deserialize_materialized_partition_subsets(
                    partitions_def
                ).get_partition_keys()
            )

        instance.add_dynamic_partitions("foo", ["a"] if change == "add" else ["a", "b"])
        for partition_key in ["a", "b"]:
            instance.report_runless_asset_event(
                dg.AssetMaterialization(the_asset.key, partition=partition_key)
            )

        # the view remembers whether "b" exists, and "b" changes before the first status is stored
        view = AssetGraphView.for_test(defs, instance)
        view.get_inner_queryer_for_back_compat().has_dynamic_partition("foo", "b")
        if change == "add":
            instance.add_dynamic_partitions("foo", ["b"])
        else:
            instance.delete_dynamic_partition("foo", "b")
        _materialized_partition_keys(view)

        expected = {"a", "b"} if change == "add" else {"a"}
        assert _materialized_partition_keys(AssetGraphView.for_test(defs, instance)) == expected


def test_validating_partition_fn_keys_calls_the_function_once():
    calls = []

    def _partition_fn(_current_time):
        calls.append(1)
        return ["a", "b", "c"]

    partitions_def = dg.DynamicPartitionsDefinition(_partition_fn)

    # a partition_fn definition re-runs the user's function on every membership check, so it must
    # stay on the bulk path no matter how few keys are being validated
    assert get_validated_partition_keys(partitions_def, {"a", "nope"}) == {"a"}
    assert len(calls) == 1
