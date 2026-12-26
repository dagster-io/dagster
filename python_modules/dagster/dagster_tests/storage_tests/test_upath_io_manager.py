import inspect
import json
import pickle
import warnings
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any
from unittest import mock

import dagster as dg
import fsspec.implementations.local
import pytest
from dagster import (
    AssetExecutionContext,
    InitResourceContext,
    InputContext,
    MetadataValue,
    OpExecutionContext,
    OutputContext,
)
from dagster._core.definitions.partitions.definition import (
    DailyPartitionsDefinition,
    HourlyPartitionsDefinition,
)
from dagster._core.events import HandledOutputData
from dagster._core.storage.upath_io_manager import coerce_to_relative_parts
from fsspec.asyn import AsyncFileSystem
from pydantic import (
    Field as PydanticField,
    PrivateAttr,
)
from upath import UPath


class DummyIOManager(dg.UPathIOManager):
    """This IOManager simply outputs the object path without loading or writing anything."""

    def dump_to_path(self, context: OutputContext, obj: str, path: UPath):
        pass

    def load_from_path(self, context: InputContext, path: UPath) -> str:
        return str(path)


class PickleIOManager(dg.UPathIOManager):
    def dump_to_path(self, context: OutputContext, obj: list, path: UPath):
        with path.open("wb") as file:
            pickle.dump(obj, file)

    def load_from_path(self, context: InputContext, path: UPath) -> list:
        with path.open("rb") as file:
            return pickle.load(file)


@pytest.fixture
def dummy_io_manager(tmp_path: Path) -> dg.IOManagerDefinition:
    @dg.io_manager(config_schema={"base_path": dg.Field(str, is_required=False)})
    def dummy_io_manager(init_context: InitResourceContext):
        assert init_context.instance is not None
        base_path = UPath(
            init_context.resource_config.get("base_path", init_context.instance.storage_directory())
        )
        return DummyIOManager(base_path=base_path)

    io_manager_def = dummy_io_manager.configured({"base_path": str(tmp_path)})

    return io_manager_def


@pytest.fixture
def start():
    return datetime(2022, 1, 1)


@pytest.fixture
def hourly(start: datetime):
    return dg.HourlyPartitionsDefinition(start_date=f"{start:%Y-%m-%d-%H:%M}")


@pytest.fixture
def daily(start: datetime):
    return dg.DailyPartitionsDefinition(start_date=f"{start:%Y-%m-%d}")


@pytest.mark.parametrize("json_data", [0, 0.0, [0, 1, 2], {"a": 0}, [{"a": 0}, {"b": 1}, {"c": 2}]])
def test_upath_io_manager_with_json(tmp_path: Path, json_data: Any):
    class JSONIOManager(dg.UPathIOManager):
        extension = ".json"

        def dump_to_path(self, context: OutputContext, obj: Any, path: UPath):
            with path.open("w") as file:
                json.dump(obj, file)

        def load_from_path(self, context: InputContext, path: UPath) -> Any:
            with path.open("r") as file:
                return json.load(file)

    @dg.io_manager(config_schema={"base_path": dg.Field(str, is_required=False)})
    def json_io_manager(init_context: InitResourceContext):
        assert init_context.instance is not None
        base_path = UPath(
            init_context.resource_config.get("base_path", init_context.instance.storage_directory())
        )
        return JSONIOManager(base_path=base_path)

    manager = json_io_manager(dg.build_init_resource_context(config={"base_path": str(tmp_path)}))
    context = dg.build_output_context(
        name="abc",
        step_key="123",
        dagster_type=dg.DagsterType(
            type_check_fn=lambda _, value: True, name="any", typing_type=Any
        ),
    )
    manager.handle_output(context, json_data)

    with manager._get_path(context).open("r") as file:  # noqa: SLF001
        assert json.load(file) == json_data

    context = dg.build_input_context(
        name="abc",
        upstream_output=context,
        dagster_type=dg.DagsterType(
            type_check_fn=lambda _, value: True, name="any", typing_type=Any
        ),
    )
    assert manager.load_input(context) == json_data


def test_upath_io_manager_with_non_any_type_annotation(tmp_path: Path):
    class MyIOManager(dg.UPathIOManager):
        def dump_to_path(self, context: OutputContext, obj: list, path: UPath):
            with path.open("wb") as file:
                pickle.dump(obj, file)

        def load_from_path(self, context: InputContext, path: UPath) -> list:
            with path.open("rb") as file:
                return pickle.load(file)

    @dg.io_manager(config_schema={"base_path": dg.Field(str, is_required=False)})
    def my_io_manager(init_context: InitResourceContext):
        assert init_context.instance is not None
        base_path = UPath(
            init_context.resource_config.get("base_path", init_context.instance.storage_directory())
        )
        return MyIOManager(base_path=base_path)

    manager = my_io_manager(dg.build_init_resource_context(config={"base_path": str(tmp_path)}))

    data = [0, 1, "a", "b"]

    context = dg.build_output_context(
        name="abc",
        step_key="123",
        dagster_type=dg.DagsterType(
            type_check_fn=lambda _, value: isinstance(value, list),
            name="List",
            typing_type=list,
        ),
    )
    manager.handle_output(context, data)

    with manager._get_path(context).open("rb") as file:  # noqa: SLF001
        assert data == pickle.load(file)

    context = dg.build_input_context(
        name="abc",
        upstream_output=context,
        dagster_type=dg.DagsterType(
            type_check_fn=lambda _, value: isinstance(value, list),
            name="List",
            typing_type=list,
        ),
    )
    assert manager.load_input(context) == data


def test_upath_io_manager_multiple_time_partitions(
    daily: DailyPartitionsDefinition,
    hourly: HourlyPartitionsDefinition,
    start: datetime,
    dummy_io_manager: DummyIOManager,
):
    @dg.asset(partitions_def=hourly)
    def upstream_asset(context: AssetExecutionContext) -> str:
        return context.partition_key

    @dg.asset(
        partitions_def=daily,
    )
    def downstream_asset(upstream_asset: dict[str, str]) -> dict[str, str]:
        return upstream_asset

    result = dg.materialize(
        [*upstream_asset.to_source_assets(), downstream_asset],
        partition_key=start.strftime(daily.fmt),
        resources={"io_manager": dummy_io_manager},
    )
    downstream_asset_data = result.output_for_node("downstream_asset", "result")
    assert len(downstream_asset_data) == 24, "downstream day should map to upstream 24 hours"


def test_upath_io_manager_multiple_static_partitions(dummy_io_manager: DummyIOManager):
    upstream_partitions_def = dg.StaticPartitionsDefinition(["A", "B"])

    @dg.asset(partitions_def=upstream_partitions_def)
    def upstream_asset(context: AssetExecutionContext) -> str:
        return context.partition_key

    @dg.asset(ins={"upstream_asset": dg.AssetIn(partition_mapping=dg.AllPartitionMapping())})
    def downstream_asset(upstream_asset: dict[str, str]) -> dict[str, str]:
        return upstream_asset

    result = dg.materialize(
        assets=[upstream_asset, downstream_asset],
        resources={"io_manager": dummy_io_manager},
        partition_key="A",
    )
    downstream_asset_data = result.output_for_node("downstream_asset", "result")
    assert set(downstream_asset_data.keys()) == {"A", "B"}


def test_upath_io_manager_load_multiple_inputs(dummy_io_manager: DummyIOManager):
    upstream_partitions_def = dg.MultiPartitionsDefinition(
        {
            "a": dg.StaticPartitionsDefinition(["a", "b"]),
            "1": dg.StaticPartitionsDefinition(["1"]),
        }
    )

    @dg.asset(partitions_def=upstream_partitions_def)
    def upstream_asset(context: AssetExecutionContext) -> str:
        return context.partition_key

    @dg.asset
    def downstream_asset(upstream_asset):
        return upstream_asset

    result = dg.materialize(
        assets=[upstream_asset, downstream_asset],
        resources={"io_manager": dummy_io_manager},
        partition_key=dg.MultiPartitionKey({"a": "a", "1": "1"}),
    )
    downstream_asset_data = result.output_for_node("downstream_asset", "result")
    assert set(downstream_asset_data.keys()) == {"1|a", "1|b"}


def test_upath_io_manager_multiple_partitions_from_non_partitioned_run(tmp_path: Path):
    my_io_manager = PickleIOManager(UPath(tmp_path))

    upstream_partitions_def = dg.StaticPartitionsDefinition(["A", "B"])

    @dg.asset(partitions_def=upstream_partitions_def, io_manager_def=my_io_manager)
    def upstream_asset(context: AssetExecutionContext) -> str:
        return context.partition_key

    @dg.asset(
        ins={"upstream_asset": dg.AssetIn(partition_mapping=dg.AllPartitionMapping())},
        io_manager_def=my_io_manager,
    )
    def downstream_asset(upstream_asset: dict[str, str]) -> dict[str, str]:
        return upstream_asset

    for partition_key in ["A", "B"]:
        dg.materialize(
            [upstream_asset],
            partition_key=partition_key,
        )

    result = dg.materialize([upstream_asset.to_source_asset(), downstream_asset])

    downstream_asset_data = result.output_for_node("downstream_asset", "result")
    assert set(downstream_asset_data.keys()) == {"A", "B"}


def test_upath_io_manager_static_partitions_with_dot():
    partitions_def = dg.StaticPartitionsDefinition(["0.0-to-1.0", "1.0-to-2.0"])

    dumped_path: UPath | None = None

    class TrackingIOManager(dg.UPathIOManager):
        def dump_to_path(self, context: OutputContext, obj: list, path: UPath):
            nonlocal dumped_path
            dumped_path = path

        def load_from_path(self, context: InputContext, path: UPath):
            pass

    @dg.io_manager(config_schema={"base_path": dg.Field(str, is_required=False)})
    def tracking_io_manager(init_context: InitResourceContext):
        assert init_context.instance is not None
        base_path = UPath(
            init_context.resource_config.get("base_path", init_context.instance.storage_directory())
        )
        return TrackingIOManager(base_path=base_path)

    @dg.asset(partitions_def=partitions_def)
    def my_asset(context: AssetExecutionContext) -> str:
        return context.partition_key

    dg.materialize(
        assets=[my_asset],
        resources={"io_manager": tracking_io_manager},
        partition_key="0.0-to-1.0",
    )

    assert dumped_path is not None
    assert "0.0-to-1.0" == dumped_path.name


def test_upath_io_manager_with_extension_static_partitions_with_dot():
    partitions_def = dg.StaticPartitionsDefinition(["0.0-to-1.0", "1.0-to-2.0"])

    dumped_path: UPath | None = None

    class TrackingIOManager(dg.UPathIOManager):
        extension = ".ext"

        def dump_to_path(self, context: OutputContext, obj: list, path: UPath):
            nonlocal dumped_path
            dumped_path = path

        def load_from_path(self, context: InputContext, path: UPath):
            pass

    @dg.io_manager(config_schema={"base_path": dg.Field(str, is_required=False)})
    def tracking_io_manager(init_context: InitResourceContext):
        assert init_context.instance is not None
        base_path = UPath(
            init_context.resource_config.get("base_path", init_context.instance.storage_directory())
        )
        return TrackingIOManager(base_path=base_path)

    @dg.asset(partitions_def=partitions_def)
    def my_asset(context: AssetExecutionContext) -> str:
        return context.partition_key

    dg.materialize(
        assets=[my_asset],
        resources={"io_manager": tracking_io_manager},
        partition_key="0.0-to-1.0",
    )

    assert dumped_path is not None
    assert "0.0-to-1.0.ext" == dumped_path.name
    assert ".ext" == dumped_path.suffix


def test_upath_io_manager_absolute_partition_key_lands_under_base(tmp_path: Path):
    """An absolute partition key has its leading '/' escaped so the
    storage path stays under the base path. Universal behavior on
    UPathIOManager; subclasses backed by hierarchical filesystems layer
    on additional escaping of '.' and '..' path segments.
    """
    partitions_def = dg.DynamicPartitionsDefinition(name="absolute_partition_test")

    dumped_path: UPath | None = None

    class TrackingIOManager(dg.UPathIOManager):
        def dump_to_path(self, context: OutputContext, obj: Any, path: UPath) -> None:
            nonlocal dumped_path
            dumped_path = path

        def load_from_path(self, context: InputContext, path: UPath) -> Any:
            return None

    io_manager = TrackingIOManager(base_path=UPath(tmp_path))

    @dg.asset(partitions_def=partitions_def)
    def my_asset(context: AssetExecutionContext) -> list:
        return [context.partition_key]

    instance = dg.DagsterInstance.ephemeral()
    instance.add_dynamic_partitions("absolute_partition_test", ["/etc/passwd"])

    result = dg.materialize(
        assets=[my_asset],
        resources={"io_manager": io_manager},
        partition_key="/etc/passwd",
        instance=instance,
    )
    assert result.success
    assert dumped_path is not None
    assert dumped_path == UPath(tmp_path) / "my_asset" / "%2Fetc" / "passwd"


def test_coerce_to_relative_parts_escapes_absolute_paths():
    """An absolute UPath is reshaped to relative parts with the leading
    '/' encoded on the first component, so distinct absolute and relative
    inputs map to distinct results.
    """
    assert coerce_to_relative_parts(UPath("/etc/passwd")) == ("%2Fetc", "passwd")
    assert coerce_to_relative_parts(UPath("etc/passwd")) == ("etc", "passwd")
    assert coerce_to_relative_parts(UPath("/foo")) == ("%2Ffoo",)
    assert coerce_to_relative_parts(UPath("foo")) == ("foo",)
    # absolute and relative inputs map to distinct results
    assert coerce_to_relative_parts(UPath("/foo")) != coerce_to_relative_parts(UPath("foo"))


@pytest.mark.parametrize(
    "partition_key,expected_partition_suffix",
    [
        ("../escape", ("..", "escape")),
        ("a/../b", ("a", "..", "b")),
    ],
)
def test_upath_io_manager_base_class_passes_dot_segments_through(
    tmp_path: Path, partition_key: str, expected_partition_suffix: tuple[str, ...]
):
    """The base UPathIOManager does not escape '..' path segments — only
    subclasses backed by hierarchical filesystems override
    make_safe_partition_path to add that escaping. On a base-class
    subclass (proxy for a flat-keyspace IO manager) the joined path
    handed to dump_to_path contains the segments verbatim.
    """
    dumped_path: UPath | None = None

    class TrackingIOManager(dg.UPathIOManager):
        def dump_to_path(self, context: OutputContext, obj: Any, path: UPath) -> None:
            nonlocal dumped_path
            dumped_path = path

        def load_from_path(self, context: InputContext, path: UPath) -> Any:
            return None

        def make_directory(self, path: UPath) -> None:
            pass

    partitions_def = dg.DynamicPartitionsDefinition(name="base_class_partitions")
    io_manager = TrackingIOManager(base_path=UPath(tmp_path))

    @dg.asset(partitions_def=partitions_def)
    def my_asset(context: AssetExecutionContext) -> list:
        return [context.partition_key]

    instance = dg.DagsterInstance.ephemeral()
    instance.add_dynamic_partitions("base_class_partitions", [partition_key])

    result = dg.materialize(
        assets=[my_asset],
        resources={"io_manager": io_manager},
        partition_key=partition_key,
        instance=instance,
    )
    assert result.success
    assert dumped_path is not None
    # The literal '..' segment is present in .parts — base class does not
    # escape it to '%2E%2E' (which is what PickledObjectFilesystemIOManager
    # would do).
    assert dumped_path.parts[-len(expected_partition_suffix) :] == expected_partition_suffix
    assert ".." in dumped_path.parts


def test_partitioned_io_manager_preserves_single_partition_dependency(
    daily: DailyPartitionsDefinition, dummy_io_manager: DummyIOManager
):
    @dg.asset(partitions_def=daily)
    def upstream_asset():
        return 42

    @dg.asset(partitions_def=daily)
    def daily_asset(upstream_asset: str):
        return upstream_asset

    result = dg.materialize(
        [upstream_asset, daily_asset],
        partition_key="2022-01-01",
        resources={"io_manager": dummy_io_manager},
    )
    assert result.output_for_node("daily_asset").endswith("2022-01-01")


def test_skip_type_check_for_multiple_partitions_with_no_type_annotation(
    start: datetime,
    daily: DailyPartitionsDefinition,
    hourly: HourlyPartitionsDefinition,
    dummy_io_manager: DummyIOManager,
):
    @dg.asset(partitions_def=hourly)
    def upstream_asset(context: AssetExecutionContext) -> str:
        return context.partition_key

    @dg.asset(
        partitions_def=daily,
    )
    def downstream_asset(upstream_asset):
        return upstream_asset

    result = dg.materialize(
        [*upstream_asset.to_source_assets(), downstream_asset],
        partition_key=start.strftime(daily.fmt),
        resources={"io_manager": dummy_io_manager},
    )
    assert isinstance(result.output_for_node("downstream_asset"), dict)


def test_skip_type_check_for_multiple_partitions_with_any_type(
    start: datetime,
    daily: DailyPartitionsDefinition,
    hourly: HourlyPartitionsDefinition,
    dummy_io_manager: DummyIOManager,
):
    @dg.asset(partitions_def=hourly)
    def upstream_asset(context: AssetExecutionContext) -> str:
        return context.partition_key

    @dg.asset(
        partitions_def=daily,
    )
    def downstream_asset(upstream_asset: Any):
        return upstream_asset

    result = dg.materialize(
        [*upstream_asset.to_source_assets(), downstream_asset],
        partition_key=start.strftime(daily.fmt),
        resources={"io_manager": dummy_io_manager},
    )
    assert isinstance(result.output_for_node("downstream_asset"), dict)


@pytest.mark.parametrize("json_data", [0, 0.0, [0, 1, 2], {"a": 0}, [{"a": 0}, {"b": 1}, {"c": 2}]])
def test_upath_io_manager_custom_metadata(tmp_path: Path, json_data: Any):
    def get_length(obj: Any) -> int:
        try:
            return len(obj)
        except TypeError:
            return 0

    class MetadataIOManager(dg.UPathIOManager):
        def dump_to_path(self, context: OutputContext, obj: Any, path: UPath):
            return

        def load_from_path(self, context: InputContext, path: UPath) -> Any:
            return

        def get_metadata(self, context: OutputContext, obj: Any) -> dict[str, dg.MetadataValue]:
            return {"length": MetadataValue.int(get_length(obj))}

    @dg.io_manager(config_schema={"base_path": dg.Field(str, is_required=False)})
    def metadata_io_manager(init_context: InitResourceContext):
        assert init_context.instance is not None
        base_path = UPath(
            init_context.resource_config.get("base_path", init_context.instance.storage_directory())
        )
        return MetadataIOManager(base_path=base_path)

    manager = metadata_io_manager(
        dg.build_init_resource_context(config={"base_path": str(tmp_path)})
    )

    @dg.asset
    def my_asset() -> Any:
        return json_data

    result = dg.materialize(
        [my_asset],
        resources={"io_manager": manager},
    )
    handled_output_data = next(
        iter(filter(lambda evt: evt.is_handled_output, result.all_node_events))
    ).event_specific_data
    assert isinstance(handled_output_data, HandledOutputData)
    assert handled_output_data.metadata["length"] == MetadataValue.int(get_length(json_data))


class AsyncJSONIOManager(dg.ConfigurableIOManager, dg.UPathIOManager):
    base_dir: str = PydanticField(None, description="Base directory for storing files.")  # type: ignore

    _base_path: UPath = PrivateAttr()

    def setup_for_execution(self, context: InitResourceContext) -> None:
        self._base_path = UPath(self.base_dir)

    def dump_to_path(self, context: OutputContext, obj: Any, path: UPath):
        with path.open("w") as file:
            json.dump(obj, file)

    async def load_from_path(self, context: InputContext, path: UPath) -> Any:
        fs = self.get_async_filesystem(path)

        if inspect.iscoroutinefunction(fs.open_async):
            # S3FileSystem has this interface
            file = await fs.open_async(str(path), "rb")
            data = await file.read()
        else:
            # AsyncLocalFileSystem has this interface
            async with fs.open_async(str(path), "rb") as file:  # ty: ignore[invalid-context-manager]
                data = await file.read()

        return json.loads(data)

    @staticmethod
    def get_async_filesystem(path: "Path") -> AsyncFileSystem:
        """A helper method, is useful inside an async `load_from_path`.
        The returned `fsspec` FileSystem will have async IO methods.
        https://filesystem-spec.readthedocs.io/en/latest/async.html.
        """
        import morefs.asyn_local

        if isinstance(path, UPath):
            so = path.fs.storage_options.copy()  # ty: ignore[missing-attribute]
            cls = type(path.fs)
            if cls is fsspec.implementations.local.LocalFileSystem:
                cls = morefs.asyn_local.AsyncLocalFileSystem
            so["asynchronous"] = True
            return cls(**so)  # ty: ignore[invalid-explicit-return]
        elif isinstance(path, Path):
            return morefs.asyn_local.AsyncLocalFileSystem()
        else:
            raise dg.DagsterInvariantViolationError(
                f"Path type {type(path)} is not supported by the UPathIOManager"
            )


@pytest.mark.parametrize("json_data", [0, 0.0, [0, 1, 2], {"a": 0}, [{"a": 0}, {"b": 1}, {"c": 2}]])
def test_upath_io_manager_async_load_from_path(tmp_path: Path, json_data: Any):
    manager = AsyncJSONIOManager(base_dir=str(tmp_path))

    @dg.asset(io_manager_def=manager)
    def non_partitioned_asset():
        return json_data

    result = dg.materialize([non_partitioned_asset])

    assert result.output_for_node("non_partitioned_asset") == json_data

    @dg.asset(partitions_def=dg.StaticPartitionsDefinition(["a", "b"]), io_manager_def=manager)
    def partitioned_asset(context: OpExecutionContext):
        return context.partition_key

    result = dg.materialize([partitioned_asset], partition_key="a")

    assert result.output_for_node("partitioned_asset") == "a"


def test_upath_io_manager_async_multiple_time_partitions(
    tmp_path: Path,
    daily: DailyPartitionsDefinition,
    start: datetime,
):
    manager = AsyncJSONIOManager(base_dir=str(tmp_path))

    @dg.asset(partitions_def=daily, io_manager_def=manager)
    def upstream_asset(context: AssetExecutionContext) -> str:
        return context.partition_key

    @dg.asset(
        partitions_def=daily,
        io_manager_def=manager,
        ins={
            "upstream_asset": dg.AssetIn(
                partition_mapping=dg.TimeWindowPartitionMapping(start_offset=-1)
            )
        },
    )
    def downstream_asset(upstream_asset: dict[str, str]):
        return upstream_asset

    for days in range(2):
        dg.materialize(
            [upstream_asset],
            partition_key=(start + timedelta(days=days)).strftime(daily.fmt),
        )

    result = dg.materialize(
        [upstream_asset.to_source_asset(), downstream_asset],
        partition_key=(start + timedelta(days=1)).strftime(daily.fmt),
    )
    downstream_asset_data = result.output_for_node("downstream_asset", "result")
    assert len(downstream_asset_data) == 2, "downstream day should map to 2 upstream days"


def test_upath_io_manager_async_fail_on_missing_partitions(
    tmp_path: Path,
    daily: DailyPartitionsDefinition,
    start: datetime,
):
    manager = AsyncJSONIOManager(base_dir=str(tmp_path))

    @dg.asset(partitions_def=daily, io_manager_def=manager)
    def upstream_asset(context: AssetExecutionContext) -> str:
        return context.partition_key

    @dg.asset(
        partitions_def=daily,
        io_manager_def=manager,
        ins={
            "upstream_asset": dg.AssetIn(
                partition_mapping=dg.TimeWindowPartitionMapping(start_offset=-1)
            )
        },
    )
    def downstream_asset(upstream_asset: dict[str, str]):
        return upstream_asset

    dg.materialize(
        [upstream_asset],
        partition_key=start.strftime(daily.fmt),
    )

    with pytest.raises(RuntimeError):
        dg.materialize(
            [upstream_asset.to_source_asset(), downstream_asset],
            partition_key=(start + timedelta(days=4)).strftime(daily.fmt),
        )


def test_upath_io_manager_async_allow_missing_partitions(
    tmp_path: Path,
    daily: DailyPartitionsDefinition,
    start: datetime,
):
    manager = AsyncJSONIOManager(base_dir=str(tmp_path))

    @dg.asset(partitions_def=daily, io_manager_def=manager)
    def upstream_asset(context: AssetExecutionContext) -> str:
        return context.partition_key

    @dg.asset(
        partitions_def=daily,
        io_manager_def=manager,
        ins={
            "upstream_asset": dg.AssetIn(
                partition_mapping=dg.TimeWindowPartitionMapping(start_offset=-1),
                metadata={"allow_missing_partitions": True},
            )
        },
    )
    def downstream_asset(upstream_asset: dict[str, str]):
        return upstream_asset

    dg.materialize(
        [upstream_asset],
        partition_key=start.strftime(daily.fmt),
    )

    result = dg.materialize(
        [upstream_asset.to_source_asset(), downstream_asset],
        partition_key=(start + timedelta(days=1)).strftime(daily.fmt),
    )
    downstream_asset_data = result.output_for_node("downstream_asset", "result")
    assert len(downstream_asset_data) == 1, "1 partition should be missing"


def test_upath_can_transition_from_non_partitioned_to_partitioned(
    tmp_path: Path, daily: DailyPartitionsDefinition, start: datetime
):
    my_io_manager = PickleIOManager(UPath(tmp_path))

    @dg.asset
    def my_asset():
        return 1

    assert dg.materialize([my_asset], resources={"io_manager": my_io_manager}).success

    @dg.asset(partitions_def=daily)
    def my_asset():
        return 1

    assert dg.materialize(
        [my_asset], resources={"io_manager": my_io_manager}, partition_key=start.strftime(daily.fmt)
    ).success


def test_upath_can_transition_from_partitioned_to_non_partitioned(
    tmp_path: Path, daily: DailyPartitionsDefinition, start: datetime
):
    my_io_manager = PickleIOManager(UPath(tmp_path))

    @dg.asset(partitions_def=daily)
    def my_asset(context: AssetExecutionContext):
        return context.partition_key

    with dg.instance_for_test() as instance:
        assert dg.materialize(
            [my_asset],
            resources={"io_manager": my_io_manager},
            partition_key=start.strftime(daily.fmt),
            instance=instance,
        ).success
        assert dg.materialize(
            [my_asset],
            resources={"io_manager": my_io_manager},
            partition_key=(start + timedelta(days=1)).strftime(daily.fmt),
            instance=instance,
        ).success

        @dg.asset
        def my_asset():
            return "non-partitioned-value"

        @dg.asset
        def downstream_asset(my_asset):
            return my_asset

        result = dg.materialize(
            [my_asset, downstream_asset],
            resources={"io_manager": my_io_manager},
            instance=instance,
        )
        assert result.success
        assert result.output_for_node("downstream_asset") == "non-partitioned-value"

        logs = instance.all_logs(result.run_id)
        assert any(
            "believed to correspond with previously partitioned version" in log.user_message
            for log in logs
            if log.user_message
        )


def test_upath_can_transition_from_multipartitioned_to_non_partitioned(tmp_path: Path):
    my_io_manager = PickleIOManager(UPath(tmp_path))
    multipartitions_def = dg.MultiPartitionsDefinition(
        {
            "a": dg.StaticPartitionsDefinition(["a", "b"]),
            "1": dg.StaticPartitionsDefinition(["1", "2"]),
        }
    )

    @dg.asset(partitions_def=multipartitions_def)
    def my_asset(context: AssetExecutionContext):
        return context.partition_key

    with dg.instance_for_test() as instance:
        assert dg.materialize(
            [my_asset],
            resources={"io_manager": my_io_manager},
            partition_key=dg.MultiPartitionKey({"a": "a", "1": "1"}),
            instance=instance,
        ).success
        assert dg.materialize(
            [my_asset],
            resources={"io_manager": my_io_manager},
            partition_key=dg.MultiPartitionKey({"a": "b", "1": "2"}),
            instance=instance,
        ).success

        @dg.asset
        def my_asset():
            return "departitioned-multi"

        @dg.asset
        def downstream_asset(my_asset):
            return my_asset

        result = dg.materialize(
            [my_asset, downstream_asset],
            resources={"io_manager": my_io_manager},
            instance=instance,
        )
        assert result.success
        assert result.output_for_node("downstream_asset") == "departitioned-multi"


def test_upath_can_transition_from_empty_partition_dir_with_history(
    tmp_path: Path, daily: DailyPartitionsDefinition, start: datetime
):
    my_io_manager = PickleIOManager(UPath(tmp_path))
    partition_key = start.strftime(daily.fmt)

    @dg.asset(partitions_def=daily)
    def my_asset():
        return "partitioned"

    with dg.instance_for_test() as instance:
        assert dg.materialize(
            [my_asset],
            resources={"io_manager": my_io_manager},
            partition_key=partition_key,
            instance=instance,
        ).success
        # Remove the partition file, leaving an empty directory behind.
        (tmp_path / "my_asset" / partition_key).unlink()
        assert (tmp_path / "my_asset").is_dir()

        @dg.asset
        def my_asset():
            return "from-empty-dir"

        @dg.asset
        def downstream_asset(my_asset):
            return my_asset

        result = dg.materialize(
            [my_asset, downstream_asset],
            resources={"io_manager": my_io_manager},
            instance=instance,
        )
        assert result.success
        assert result.output_for_node("downstream_asset") == "from-empty-dir"


def test_upath_roundtrip_partitioned_non_partitioned_partitioned(
    tmp_path: Path, daily: DailyPartitionsDefinition, start: datetime
):
    my_io_manager = PickleIOManager(UPath(tmp_path))
    partition_key = start.strftime(daily.fmt)

    @dg.asset(partitions_def=daily)
    def my_asset():
        return "v1-partitioned"

    with dg.instance_for_test() as instance:
        assert dg.materialize(
            [my_asset],
            resources={"io_manager": my_io_manager},
            partition_key=partition_key,
            instance=instance,
        ).success

        @dg.asset
        def my_asset():
            return "v2-non-partitioned"

        @dg.asset
        def downstream_non_partitioned(my_asset):
            return my_asset

        res2 = dg.materialize(
            [my_asset, downstream_non_partitioned],
            resources={"io_manager": my_io_manager},
            instance=instance,
        )
        assert res2.success
        assert res2.output_for_node("downstream_non_partitioned") == "v2-non-partitioned"

        @dg.asset(partitions_def=daily)
        def my_asset():
            return "v3-partitioned"

        @dg.asset(partitions_def=daily)
        def downstream_partitioned(my_asset):
            return my_asset

        res3 = dg.materialize(
            [my_asset, downstream_partitioned],
            resources={"io_manager": my_io_manager},
            partition_key=partition_key,
            instance=instance,
        )
        assert res3.success
        assert res3.output_for_node("downstream_partitioned") == "v3-partitioned"


def test_upath_non_partitioned_overwrite_does_not_warn(tmp_path: Path):
    my_io_manager = PickleIOManager(UPath(tmp_path))

    @dg.asset
    def my_asset():
        return "v1"

    with dg.instance_for_test() as instance:
        assert dg.materialize(
            [my_asset], resources={"io_manager": my_io_manager}, instance=instance
        ).success

        @dg.asset
        def my_asset():
            return "v2"

        @dg.asset
        def downstream_asset(my_asset):
            return my_asset

        result = dg.materialize(
            [my_asset, downstream_asset],
            resources={"io_manager": my_io_manager},
            instance=instance,
        )
        assert result.success
        assert result.output_for_node("downstream_asset") == "v2"

        logs = instance.all_logs(result.run_id)
        assert not any(
            "believed to correspond with previously partitioned version" in log.user_message
            for log in logs
            if log.user_message
        )


def test_upath_can_transition_from_partitioned_to_non_partitioned_memory_fs(
    daily: DailyPartitionsDefinition, start: datetime
):
    base_path = UPath("memory://test_upath_departition_memory_fs")
    my_io_manager = PickleIOManager(base_path)

    @dg.asset(partitions_def=daily)
    def my_asset():
        return "partitioned"

    multipartitions_def = dg.MultiPartitionsDefinition(
        {
            "a": dg.StaticPartitionsDefinition(["a"]),
            "1": dg.StaticPartitionsDefinition(["1"]),
        }
    )

    @dg.asset(partitions_def=multipartitions_def)
    def my_multi_asset():
        return "multi-partitioned"

    with dg.instance_for_test() as instance:
        assert dg.materialize(
            [my_asset],
            resources={"io_manager": my_io_manager},
            partition_key=start.strftime(daily.fmt),
            instance=instance,
        ).success
        assert dg.materialize(
            [my_multi_asset],
            resources={"io_manager": my_io_manager},
            partition_key=dg.MultiPartitionKey({"a": "a", "1": "1"}),
            instance=instance,
        ).success

        @dg.asset
        def my_asset():
            return "non-partitioned"

        @dg.asset
        def downstream_asset(my_asset):
            return my_asset

        @dg.asset
        def my_multi_asset():
            return "non-partitioned-multi"

        @dg.asset
        def downstream_multi_asset(my_multi_asset):
            return my_multi_asset

        with warnings.catch_warnings():
            warnings.simplefilter("error", FutureWarning)
            result = dg.materialize(
                [my_asset, downstream_asset, my_multi_asset, downstream_multi_asset],
                resources={"io_manager": my_io_manager},
                instance=instance,
            )
        assert result.success
        assert result.output_for_node("downstream_asset") == "non-partitioned"
        assert result.output_for_node("downstream_multi_asset") == "non-partitioned-multi"


def test_upath_unrelated_directory_without_partition_history_not_deleted(tmp_path: Path):
    my_io_manager = PickleIOManager(UPath(tmp_path))
    unrelated_dir = tmp_path / "foo"
    unrelated_dir.mkdir()
    unrelated_file = unrelated_dir / "keep.txt"
    unrelated_file.write_text("important")

    empty_dir = tmp_path / "empty_foo"
    empty_dir.mkdir()

    @dg.asset
    def foo():
        return "overwrite-attempt"

    @dg.asset
    def empty_foo():
        return "overwrite-attempt"

    with dg.instance_for_test() as instance:
        with pytest.raises(IsADirectoryError):
            dg.materialize([foo], resources={"io_manager": my_io_manager}, instance=instance)
        with pytest.raises(IsADirectoryError):
            dg.materialize([empty_foo], resources={"io_manager": my_io_manager}, instance=instance)

    assert unrelated_dir.is_dir()
    assert unrelated_file.read_text() == "important"
    assert empty_dir.is_dir()


def test_upath_preserves_nested_asset_key_when_parent_asset_materialized(
    tmp_path: Path, daily: DailyPartitionsDefinition, start: datetime
):
    my_io_manager = PickleIOManager(UPath(tmp_path))

    @dg.asset(key_prefix=["foo"])
    def bar():
        return "bar-value"

    @dg.asset
    def foo():
        return "foo-value"

    @dg.asset(ins={"bar": dg.AssetIn(key=dg.AssetKey(["foo", "bar"]))})
    def downstream_bar(bar):
        return bar

    # Case 1: AssetKey(["foo"]) had no prior partitions.
    with dg.instance_for_test() as instance:
        assert dg.materialize(
            [bar], resources={"io_manager": my_io_manager}, instance=instance
        ).success
        with pytest.raises(IsADirectoryError):
            dg.materialize([foo], resources={"io_manager": my_io_manager}, instance=instance)

        assert (tmp_path / "foo" / "bar").is_file()
        bar_res = dg.materialize(
            [bar.to_source_asset(), downstream_bar],
            resources={"io_manager": my_io_manager},
            instance=instance,
        )
        assert bar_res.success
        assert bar_res.output_for_node("downstream_bar") == "bar-value"

    # Case 2: AssetKey(["foo"]) previously had partitions alongside AssetKey(["foo", "bar"]).
    base_dir_2 = tmp_path / "case2"
    my_io_manager_2 = PickleIOManager(UPath(base_dir_2))

    @dg.asset(partitions_def=daily)
    def foo(context: AssetExecutionContext):
        return context.partition_key

    with dg.instance_for_test() as instance:
        assert dg.materialize(
            [foo],
            resources={"io_manager": my_io_manager_2},
            partition_key=start.strftime(daily.fmt),
            instance=instance,
        ).success
        assert dg.materialize(
            [bar], resources={"io_manager": my_io_manager_2}, instance=instance
        ).success

        @dg.asset
        def foo():
            return "foo-non-partitioned"

        result = dg.materialize(
            [foo],
            resources={"io_manager": my_io_manager_2},
            instance=instance,
            raise_on_error=False,
        )
        assert not result.success

        assert (base_dir_2 / "foo").is_dir()
        assert (base_dir_2 / "foo" / "bar").is_file()

        logs = instance.all_logs(result.run_id)
        assert any(
            "containing non-partition entries" in log.user_message
            for log in logs
            if log.user_message
        )

        bar_res = dg.materialize(
            [bar.to_source_asset(), downstream_bar],
            resources={"io_manager": my_io_manager_2},
            instance=instance,
        )
        assert bar_res.success
        assert bar_res.output_for_node("downstream_bar") == "bar-value"


def test_upath_custom_directory_backed_io_manager_preserves_directory(tmp_path: Path):
    class DirectoryIOManager(dg.UPathIOManager):
        extension = None

        def dump_to_path(self, context: OutputContext, obj: Any, path: UPath):
            path.mkdir(parents=True, exist_ok=True)
            (path / "data.json").write_text(json.dumps(obj))

        def load_from_path(self, context: InputContext, path: UPath) -> Any:
            return json.loads((path / "data.json").read_text())

    io_manager = DirectoryIOManager(base_path=UPath(tmp_path))

    @dg.asset
    def dir_asset():
        return {"version": 1}

    with dg.instance_for_test() as instance:
        assert dg.materialize(
            [dir_asset], resources={"io_manager": io_manager}, instance=instance
        ).success
        sidecar = tmp_path / "dir_asset" / "sidecar.txt"
        sidecar.write_text("preserve-me")

        @dg.asset
        def dir_asset():
            return {"version": 2}

        @dg.asset
        def downstream(dir_asset):
            return dir_asset

        result = dg.materialize(
            [dir_asset, downstream], resources={"io_manager": io_manager}, instance=instance
        )
        assert result.success
        assert result.output_for_node("downstream") == {"version": 2}
        assert sidecar.read_text() == "preserve-me"

        # Even if an asset previously materialized partitioned directories,
        # directory entries are never unlinked as partition files.
        @dg.asset(partitions_def=dg.StaticPartitionsDefinition(["p1"]))
        def partitioned_dir_asset(context: AssetExecutionContext):
            return {"partition": context.partition_key}

        assert dg.materialize(
            [partitioned_dir_asset],
            resources={"io_manager": io_manager},
            partition_key="p1",
            instance=instance,
        ).success

        @dg.asset
        def partitioned_dir_asset():
            return {"partition": None}

        result2 = dg.materialize(
            [partitioned_dir_asset], resources={"io_manager": io_manager}, instance=instance
        )
        assert result2.success
        assert (tmp_path / "partitioned_dir_asset" / "p1" / "data.json").is_file()


def test_upath_with_extension_leaves_partitioned_dir_untouched(
    tmp_path: Path, daily: DailyPartitionsDefinition, start: datetime
):
    class JSONIOManager(dg.UPathIOManager):
        extension = ".json"

        def dump_to_path(self, context: OutputContext, obj: Any, path: UPath):
            with path.open("w") as file:
                json.dump(obj, file)

        def load_from_path(self, context: InputContext, path: UPath) -> Any:
            with path.open("r") as file:
                return json.load(file)

    io_manager = JSONIOManager(base_path=UPath(tmp_path))
    partition_key = start.strftime(daily.fmt)

    @dg.asset(partitions_def=daily)
    def my_asset(context: AssetExecutionContext):
        return {"partition": context.partition_key}

    with dg.instance_for_test() as instance:
        assert dg.materialize(
            [my_asset],
            resources={"io_manager": io_manager},
            partition_key=partition_key,
            instance=instance,
        ).success

        @dg.asset
        def my_asset():
            return {"partition": None}

        @dg.asset
        def downstream_asset(my_asset):
            return my_asset

        result = dg.materialize(
            [my_asset, downstream_asset], resources={"io_manager": io_manager}, instance=instance
        )
        assert result.success
        assert result.output_for_node("downstream_asset") == {"partition": None}

        partition_file = tmp_path / "my_asset" / f"{partition_key}.json"
        assert partition_file.is_file()
        assert json.loads(partition_file.read_text()) == {"partition": partition_key}


def test_upath_cloud_subclass_with_relative_base_path_does_not_delete_cwd_dir(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    daily: DailyPartitionsDefinition,
    start: datetime,
):
    class CloudLikeIOManager(dg.UPathIOManager):
        def __init__(self):
            self.store: dict[str, Any] = {}
            super().__init__(base_path=UPath("."))

        def path_exists(self, path: UPath) -> bool:
            return path.as_posix() in self.store

        def unlink(self, path: UPath) -> None:
            self.store.pop(path.as_posix(), None)

        def make_directory(self, path: UPath) -> None:
            return None

        def dump_to_path(self, context: OutputContext, obj: Any, path: UPath):
            self.store[path.as_posix()] = obj

        def load_from_path(self, context: InputContext, path: UPath) -> Any:
            return self.store[path.as_posix()]

    monkeypatch.chdir(tmp_path)
    partition_key = start.strftime(daily.fmt)

    # Create a real local directory in CWD whose name collides with the asset key
    # and even contains a file matching the materialized partition key.
    local_dir = tmp_path / "my_asset"
    local_dir.mkdir()
    local_partition_like = local_dir / partition_key
    local_partition_like.write_text("local-do-not-delete")
    local_extra = local_dir / "keep.txt"
    local_extra.write_text("keep")

    io_manager = CloudLikeIOManager()
    assert not io_manager._uses_native_upath_ops()  # noqa: SLF001

    @dg.asset(partitions_def=daily)
    def my_asset(context: AssetExecutionContext):
        return context.partition_key

    with dg.instance_for_test() as instance:
        assert dg.materialize(
            [my_asset],
            resources={"io_manager": io_manager},
            partition_key=partition_key,
            instance=instance,
        ).success

        @dg.asset
        def my_asset():
            return "cloud-non-partitioned"

        @dg.asset
        def downstream_asset(my_asset):
            return my_asset

        result = dg.materialize(
            [my_asset, downstream_asset], resources={"io_manager": io_manager}, instance=instance
        )
        assert result.success
        assert result.output_for_node("downstream_asset") == "cloud-non-partitioned"

    assert local_dir.is_dir()
    assert local_partition_like.read_text() == "local-do-not-delete"
    assert local_extra.read_text() == "keep"


@pytest.mark.parametrize("base_path_cls", [UPath, Path])
def test_upath_symlink_to_dir_not_deleted_and_no_oserror(
    tmp_path: Path,
    base_path_cls: type[Path],
    daily: DailyPartitionsDefinition,
    start: datetime,
):
    storage_dir = tmp_path / "storage"
    storage_dir.mkdir()
    target_dir = tmp_path / "real_target"
    target_dir.mkdir()
    partition_key = start.strftime(daily.fmt)
    (target_dir / partition_key).write_text("target-partition-data")
    (target_dir / "other.txt").write_text("target-other-data")

    symlink_path = storage_dir / "my_asset"
    symlink_path.symlink_to(target_dir, target_is_directory=True)

    io_manager = DummyIOManager(base_path=base_path_cls(storage_dir))

    @dg.asset(partitions_def=daily)
    def my_asset():
        return "partitioned"

    with dg.instance_for_test() as instance:
        assert dg.materialize(
            [my_asset],
            resources={"io_manager": io_manager},
            partition_key=partition_key,
            instance=instance,
        ).success

        @dg.asset
        def my_asset():
            return "non-partitioned"

        result = dg.materialize([my_asset], resources={"io_manager": io_manager}, instance=instance)
        assert result.success

    assert symlink_path.is_symlink()
    assert target_dir.is_dir()
    assert (target_dir / partition_key).read_text() == "target-partition-data"
    assert (target_dir / "other.txt").read_text() == "target-other-data"


def test_upath_transition_blocks_path_traversal_and_handles_file_symlinks(tmp_path: Path):
    base_dir = tmp_path / "storage"
    base_dir.mkdir()
    outside_file = tmp_path / "outside_secret"
    outside_file.write_text("do-not-delete")

    # Base UPathIOManager does not escape '..' segments; cleanup must still never
    # delete files outside the asset directory.
    io_manager = DummyIOManager(base_path=UPath(base_dir))
    dyn_partitions = dg.DynamicPartitionsDefinition(name="traversal_test")

    @dg.asset(partitions_def=dyn_partitions)
    def my_asset():
        return "v1"

    with dg.instance_for_test() as instance:
        instance.add_dynamic_partitions("traversal_test", ["../../outside_secret", "safe_key"])
        assert dg.materialize(
            [my_asset],
            resources={"io_manager": io_manager},
            partition_key="../../outside_secret",
            instance=instance,
        ).success
        assert dg.materialize(
            [my_asset],
            resources={"io_manager": io_manager},
            partition_key="safe_key",
            instance=instance,
        ).success

        # Create a symlink-to-file for safe_key inside my_asset pointing to outside_file.
        asset_dir = base_dir / "my_asset"
        asset_dir.mkdir(parents=True, exist_ok=True)
        (asset_dir / "safe_key").symlink_to(outside_file)

        @dg.asset
        def my_asset():
            return "v2"

        result = dg.materialize([my_asset], resources={"io_manager": io_manager}, instance=instance)
        assert result.success

    # The symlink inside my_asset was unlinked and empty my_asset dir removed,
    # while the external target file and traversal target remain completely untouched.
    assert outside_file.read_text() == "do-not-delete"
    assert not asset_dir.exists()


def test_upath_io_manager_storage_options():
    base_path = UPath("memory://dagster-storage-options/base", some_option="value")

    # `UPath._kwargs` warns on universal-pathlib 0.2.x and no longer exists on >=0.3.0
    with warnings.catch_warnings():
        warnings.simplefilter("error", DeprecationWarning)
        storage_options = DummyIOManager(base_path=base_path).storage_options

    assert storage_options == {"some_option": "value"}

    storage_options["some_option"] = "changed"
    assert DummyIOManager(base_path=base_path).storage_options == {"some_option": "value"}


def test_upath_io_manager_storage_options_before_0_2():
    # universal-pathlib < 0.2.0 has no `storage_options` and exposes the options as `_kwargs`
    legacy_kwargs = {"some_option": "value"}
    legacy_path = mock.Mock(spec=UPath)
    del legacy_path.storage_options
    legacy_path._kwargs = legacy_kwargs  # noqa: SLF001

    storage_options = DummyIOManager(base_path=legacy_path).storage_options
    assert storage_options == {"some_option": "value"}

    storage_options["some_option"] = "changed"
    assert legacy_kwargs == {"some_option": "value"}
