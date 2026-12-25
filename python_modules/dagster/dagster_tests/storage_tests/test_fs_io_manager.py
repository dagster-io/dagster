import os
import pickle
import shutil
import tempfile
from datetime import datetime

import dagster as dg
import pytest
from dagster import AssetsDefinition, DagsterInstance, MetadataValue, PartitionsDefinition
from dagster._core.definitions.assets.graph.asset_graph import AssetGraph
from dagster._core.definitions.partitions.mapping import UpstreamPartitionsResult
from dagster._core.definitions.partitions.subset import PartitionsSubset
from dagster._core.instance import DynamicPartitionsStore
from dagster._core.storage.fs_io_manager import fs_io_manager
from dagster._core.storage.io_manager import IOManagerDefinition
from dagster_shared import seven
from upath import UPath


def define_job(io_manager: IOManagerDefinition):
    @dg.op
    def op_a(_context):
        return [1, 2, 3]

    @dg.op
    def op_b(_context, _df):
        return 1

    @dg.job(resource_defs={"io_manager": io_manager})
    def asset_job():
        op_b(op_a())

    return asset_job


def test_fs_io_manager():
    with tempfile.TemporaryDirectory() as tmpdir_path:
        io_manager = fs_io_manager.configured({"base_dir": tmpdir_path})
        job_def = define_job(io_manager)

        result = job_def.execute_in_process()
        assert result.success

        handled_output_events = list(filter(lambda evt: evt.is_handled_output, result.all_events))
        assert len(handled_output_events) == 2

        filepath_a = os.path.join(tmpdir_path, result.run_id, "op_a", "result")
        metadata = handled_output_events[0].event_specific_data.metadata
        assert metadata["path"] == MetadataValue.path(filepath_a)
        assert os.path.isfile(filepath_a)
        with open(filepath_a, "rb") as read_obj:
            assert pickle.load(read_obj) == [1, 2, 3]

        loaded_input_events = list(filter(lambda evt: evt.is_loaded_input, result.all_events))
        metadata = loaded_input_events[0].event_specific_data.metadata
        assert len(loaded_input_events) == 1
        assert loaded_input_events[0].event_specific_data.upstream_step_key == "op_a"

        filepath_b = os.path.join(tmpdir_path, result.run_id, "op_b", "result")
        metadata = handled_output_events[1].event_specific_data.metadata
        assert metadata["path"] == MetadataValue.path(filepath_b)
        assert os.path.isfile(filepath_b)
        with open(filepath_b, "rb") as read_obj:
            assert pickle.load(read_obj) == 1


def test_fs_io_manager_base_dir():
    with tempfile.TemporaryDirectory() as tmpdir_path:
        instance = DagsterInstance.ephemeral(tempdir=tmpdir_path)
        io_manager = dg.fs_io_manager
        job_def = define_job(io_manager)

        result = job_def.execute_in_process(instance=instance)
        assert result.success
        assert result.output_for_node("op_a") == [1, 2, 3]

        with open(
            os.path.join(instance.storage_directory(), result.run_id, "op_a", "result"),
            "rb",
        ) as read_obj:
            assert pickle.load(read_obj) == [1, 2, 3]


# lamdba functions can't be pickled (pickle.PicklingError)
lam = lambda x: x * x


# don't run this test on python 3.12
@pytest.mark.skipif(
    seven.IS_PYTHON_3_12 or seven.IS_PYTHON_3_13 or seven.IS_PYTHON_3_14,
    reason="Test fails consistently on Python 3.12-14, further investigation required.",
)
def test_fs_io_manager_unpicklable():
    @dg.op
    def unpicklable_local_func_output():
        # locally defined functions can't be pickled (AttributeError)
        def local_func():
            return 1

        return local_func

    @dg.op
    def unpicklable_lambda_output():
        return lam

    @dg.op
    def recursion_limit_output():
        # a will exceed the recursion limit of 1000 and can't be pickled (RecursionError)
        a = []
        for _ in range(2000):
            a = [a]
        return a

    @dg.op
    def op_b(_i):
        return 1

    @dg.graph
    def local_func_graph():
        op_b(unpicklable_local_func_output())

    @dg.graph
    def lambda_graph():
        op_b(unpicklable_lambda_output())

    @dg.graph
    def recursion_limit_graph():
        op_b(recursion_limit_output())

    with tempfile.TemporaryDirectory() as tmp_dir:
        with dg.instance_for_test(temp_dir=tmp_dir) as instance:
            io_manager = fs_io_manager.configured({"base_dir": tmp_dir})

            local_func_job = local_func_graph.to_job(resource_defs={"io_manager": io_manager})
            with pytest.raises(
                dg.DagsterInvariantViolationError, match=r"Object .* is not picklable. .*"
            ):
                local_func_job.execute_in_process(instance=instance)

            lambda_job = lambda_graph.to_job(resource_defs={"io_manager": io_manager})
            with pytest.raises(
                dg.DagsterInvariantViolationError, match=r"Object .* is not picklable. .*"
            ):
                lambda_job.execute_in_process(instance=instance)

            recursion_job = recursion_limit_graph.to_job(resource_defs={"io_manager": io_manager})
            with pytest.raises(
                dg.DagsterInvariantViolationError,
                match=r"Object .* exceeds recursion limit and is not picklable. .*",
            ):
                recursion_job.execute_in_process(instance=instance)


def get_assets_job(io_manager_def, partitions_def=None):
    asset1_key_prefix = ["one", "two", "three"]

    @dg.asset(key_prefix=["one", "two", "three"], partitions_def=partitions_def)
    def asset1():
        return [1, 2, 3]

    @dg.asset(
        key_prefix=["four", "five"],
        ins={"asset1": dg.AssetIn(key_prefix=asset1_key_prefix)},
        partitions_def=partitions_def,
    )
    def asset2(asset1):
        return asset1 + [4]

    return dg.Definitions(
        assets=[asset1, asset2],
        resources={"io_manager": io_manager_def},
    ).resolve_implicit_job_def_def_for_assets([asset1.key, asset2.key])


def test_fs_io_manager_handles_assets():
    with tempfile.TemporaryDirectory() as tmpdir_path:
        io_manager_def = fs_io_manager.configured({"base_dir": tmpdir_path})
        job_def = get_assets_job(io_manager_def)

        result = job_def.execute_in_process()
        assert result.success

        handled_output_events = list(
            filter(lambda evt: evt.is_handled_output, result.all_node_events)
        )
        assert len(handled_output_events) == 2

        filepath_a = os.path.join(tmpdir_path, "one", "two", "three", "asset1")
        assert os.path.isfile(filepath_a)
        with open(filepath_a, "rb") as read_obj:
            assert pickle.load(read_obj) == [1, 2, 3]

        loaded_input_events = list(filter(lambda evt: evt.is_loaded_input, result.all_node_events))
        assert len(loaded_input_events) == 1
        assert loaded_input_events[0].event_specific_data.upstream_step_key.endswith("asset1")

        filepath_b = os.path.join(tmpdir_path, "four", "five", "asset2")
        assert os.path.isfile(filepath_b)
        with open(filepath_b, "rb") as read_obj:
            assert pickle.load(read_obj) == [1, 2, 3, 4]


def test_fs_io_manager_partitioned():
    with tempfile.TemporaryDirectory() as tmpdir_path:
        io_manager_def = fs_io_manager.configured({"base_dir": tmpdir_path})
        job_def = get_assets_job(
            io_manager_def,
            partitions_def=dg.DailyPartitionsDefinition(start_date="2020-02-01"),
        )

        result = job_def.execute_in_process(partition_key="2020-05-03")
        assert result.success

        handled_output_events = list(
            filter(lambda evt: evt.is_handled_output, result.all_node_events)
        )
        assert len(handled_output_events) == 2

        filepath_a = os.path.join(tmpdir_path, "one", "two", "three", "asset1", "2020-05-03")
        assert os.path.isfile(filepath_a)
        with open(filepath_a, "rb") as read_obj:
            assert pickle.load(read_obj) == [1, 2, 3]

        loaded_input_events = list(filter(lambda evt: evt.is_loaded_input, result.all_node_events))
        assert len(loaded_input_events) == 1
        assert loaded_input_events[0].event_specific_data.upstream_step_key.endswith("asset1")

        filepath_b = os.path.join(tmpdir_path, "four", "five", "asset2", "2020-05-03")
        assert os.path.isfile(filepath_b)
        with open(filepath_b, "rb") as read_obj:
            assert pickle.load(read_obj) == [1, 2, 3, 4]


def test_fs_io_manager_partitioned_no_partitions():
    with tempfile.TemporaryDirectory() as tmpdir_path:
        io_manager_def = fs_io_manager.configured({"base_dir": tmpdir_path})

        class NoPartitionsPartitionMapping(dg.PartitionMapping):
            def get_upstream_mapped_partitions_result_for_partitions(
                self,
                downstream_partitions_subset: PartitionsSubset | None,
                downstream_partitions_def: dg.PartitionsDefinition | None,
                upstream_partitions_def: PartitionsDefinition,
                current_time: datetime | None = None,
                dynamic_partitions_store: DynamicPartitionsStore | None = None,
            ) -> UpstreamPartitionsResult:
                return UpstreamPartitionsResult(
                    partitions_subset=upstream_partitions_def.empty_subset(),
                    required_but_nonexistent_subset=upstream_partitions_def.empty_subset(),
                )

            def validate_partition_mapping(
                self,
                upstream_partitions_def: PartitionsDefinition,
                downstream_partitions_def: dg.PartitionsDefinition | None,
            ):
                pass

            def get_downstream_partitions_for_partitions(
                self,
                upstream_partitions_subset,
                upstream_partitions_def,
                downstream_partitions_def,
                current_time: datetime | None = None,
                dynamic_partitions_store: DynamicPartitionsStore | None = None,
            ):
                raise NotImplementedError()

            @property
            def description(self) -> str:
                raise NotImplementedError()

        partitions_def = dg.DailyPartitionsDefinition(start_date="2020-02-01")

        @dg.asset(partitions_def=partitions_def)
        def asset1(): ...

        @dg.asset(
            partitions_def=partitions_def,
            ins={"asset1": dg.AssetIn(partition_mapping=NoPartitionsPartitionMapping())},
        )
        def asset2(asset1):
            assert asset1 is None

        assert dg.materialize(
            [asset1.to_source_assets()[0], asset2],
            partition_key="2020-02-01",
            resources={"io_manager": io_manager_def},
        ).success


def test_fs_io_manager_partitioned_multi_asset():
    with tempfile.TemporaryDirectory() as tmpdir_path:
        io_manager_def = fs_io_manager.configured({"base_dir": tmpdir_path})

        partitions = dg.StaticPartitionsDefinition(["A"])

        @dg.multi_asset(
            partitions_def=partitions,
            outs={
                "out_1": dg.AssetOut(key=dg.AssetKey("upstream_asset_1")),
                "out_2": dg.AssetOut(key=dg.AssetKey("upstream_asset_2")),
            },
        )
        def upstream_asset() -> tuple[dg.Output[int], dg.Output[int]]:
            return (dg.Output(1, output_name="out_1"), dg.Output(2, output_name="out_2"))

        @dg.asset(
            partitions_def=partitions,
        )
        def downstream_asset(upstream_asset_1: int) -> int:
            del upstream_asset_1
            return 2

        foo_job = dg.Definitions(
            assets=[upstream_asset, downstream_asset],
            resources={"io_manager": io_manager_def},
            jobs=[dg.define_asset_job("TheJob")],
        ).resolve_job_def("TheJob")

        result = foo_job.execute_in_process(partition_key="A")
        assert result.success

        handled_output_events = list(
            filter(lambda evt: evt.is_handled_output, result.all_node_events)
        )
        assert len(handled_output_events) == 3


def test_fs_io_manager_partitioned_graph_backed_asset():
    with tempfile.TemporaryDirectory() as tmpdir_path:
        io_manager_def = fs_io_manager.configured({"base_dir": tmpdir_path})
        partitions_def = dg.StaticPartitionsDefinition(["A"])

        @dg.asset(key_prefix=["the", "cool", "prefix"], partitions_def=partitions_def)
        def one():
            return 1

        @dg.op
        def add_1(inp):
            return inp + 1

        @dg.graph
        def four(inp):
            return add_1(add_1(add_1(inp)))

        four_asset = AssetsDefinition.from_graph(
            four,
            keys_by_input_name={"inp": dg.AssetKey(["the", "cool", "prefix", "one"])},
            partitions_def=partitions_def,
        )

        result = dg.materialize(
            assets=[one, four_asset],
            resources={"io_manager": io_manager_def},
            partition_key="A",
        )

        assert result.success

        handled_output_events = list(
            filter(lambda evt: evt.is_handled_output, result.all_node_events)
        )
        assert len(handled_output_events) == 4

        filepath_a = os.path.join(tmpdir_path, "the", "cool", "prefix", "one", "A")
        assert os.path.isfile(filepath_a)
        with open(filepath_a, "rb") as read_obj:
            assert pickle.load(read_obj) == 1

        loaded_input_events = list(filter(lambda evt: evt.is_loaded_input, result.all_node_events))
        assert len(loaded_input_events) == 3
        assert loaded_input_events[0].event_specific_data.upstream_step_key.endswith("one")

        filepath_b = os.path.join(tmpdir_path, "four", "A")
        assert os.path.isfile(filepath_b)
        with open(filepath_b, "rb") as read_obj:
            assert pickle.load(read_obj) == 4


def test_fs_io_manager_partitioned_self_dep():
    with tempfile.TemporaryDirectory() as tmpdir_path:
        io_manager_def = fs_io_manager.configured({"base_dir": tmpdir_path})

        @dg.asset(
            partitions_def=dg.DailyPartitionsDefinition(start_date="2020-01-01"),
            ins={
                "a": dg.AssetIn(
                    partition_mapping=dg.TimeWindowPartitionMapping(start_offset=-1, end_offset=-1)
                )
            },
        )
        def a(a: int | None) -> int:
            return 1 if a is None else a + 1

        result = dg.materialize(
            [a], partition_key="2020-01-01", resources={"io_manager": io_manager_def}
        )
        assert result.success
        assert result.output_for_node("a") == 1

        result2 = dg.materialize(
            [a], partition_key="2020-01-02", resources={"io_manager": io_manager_def}
        )
        assert result2.success
        assert result2.output_for_node("a") == 2


@pytest.mark.parametrize(
    "partition_key,expected_relative_subpath",
    [
        # leading '/' escaped to '%2F' so pathlib's '/' doesn't drop the base
        ("/etc/passwd", ("%2Fetc", "passwd")),
        # '..' segment escaped to '%2E%2E' so the OS doesn't traverse upward
        # when writing the partition file.
        ("../escape", ("%2E%2E", "escape")),
        ("../../escape", ("%2E%2E", "%2E%2E", "escape")),
        ("nested/../../escape", ("nested", "%2E%2E", "%2E%2E", "escape")),
        # substrings containing dots are untouched — only whole-segment '..'
        # gets escaped.
        ("my..backup", ("my..backup",)),
    ],
)
def test_fs_io_manager_escapes_path_operators_in_partition_keys(
    tmp_path, partition_key, expected_relative_subpath
):
    """PickledObjectFilesystemIOManager escapes path operators ('..',
    leading '/') in partition keys so they're stored as literal directory
    names under the asset's storage directory rather than traversing the
    filesystem or dropping the configured base path.
    """
    partitions_def = dg.DynamicPartitionsDefinition(name="escape_partitions")
    io_manager_def = fs_io_manager.configured({"base_dir": str(tmp_path)})

    @dg.asset(partitions_def=partitions_def)
    def my_asset(context):
        return context.partition_key

    instance = DagsterInstance.ephemeral()
    instance.add_dynamic_partitions("escape_partitions", [partition_key])

    result = dg.materialize(
        assets=[my_asset],
        resources={"io_manager": io_manager_def},
        partition_key=partition_key,
        instance=instance,
    )
    assert result.success

    expected_path = tmp_path.joinpath("my_asset", *expected_relative_subpath)
    assert expected_path.exists(), (
        f"Expected partition data at {expected_path}, but it was not written there."
    )


def test_fs_io_manager_none():
    with tempfile.TemporaryDirectory() as tmpdir_path:
        io_manager_def = fs_io_manager.configured({"base_dir": tmpdir_path})

        @dg.asset
        def asset1() -> None:
            pass

        @dg.asset(deps=[asset1])
        def asset2() -> None:
            pass

        result = dg.materialize(
            dg.with_resources([asset1, asset2], resource_defs={"io_manager": io_manager_def})
        )

        assert not os.path.exists(os.path.join(tmpdir_path, "asset1"))
        assert not os.path.exists(os.path.join(tmpdir_path, "asset2"))
        handled_output_events = list(
            filter(lambda evt: evt.is_handled_output, result.all_node_events)
        )
        assert len(handled_output_events) == 0


def test_fs_io_manager_ops_none():
    with tempfile.TemporaryDirectory() as tmpdir_path:
        io_manager_def = fs_io_manager.configured({"base_dir": tmpdir_path})

        @dg.op
        def op1() -> None:
            pass

        @dg.op(ins={"abc": dg.In(dg.Nothing)})
        def op2() -> None:
            pass

        @dg.job(resource_defs={"io_manager": io_manager_def})
        def job1():
            op2(op1())

        result = job1.execute_in_process()

        handled_output_events = list(
            filter(lambda evt: evt.is_handled_output, result.all_node_events)
        )
        assert len(handled_output_events) == 0


def test_fs_io_manager_none_value_no_metadata():
    with tempfile.TemporaryDirectory() as tmpdir_path:
        io_manager_def = fs_io_manager.configured({"base_dir": tmpdir_path})

        @dg.asset
        def asset1():
            pass

        result = dg.materialize(
            dg.with_resources([asset1], resource_defs={"io_manager": io_manager_def})
        )

        assert os.path.exists(os.path.join(tmpdir_path, "asset1"))
        handled_output_events = list(
            filter(lambda evt: evt.is_handled_output, result.all_node_events)
        )
        assert len(handled_output_events) == 1
        metadata = handled_output_events[0].event_specific_data.metadata
        assert "path" not in metadata


def test_multipartitions_fs_io_manager():
    with tempfile.TemporaryDirectory() as tmpdir_path:
        io_manager_def = fs_io_manager.configured({"base_dir": tmpdir_path})
        multipartitions_def = dg.MultiPartitionsDefinition(
            {
                "a": dg.StaticPartitionsDefinition(["a", "b"]),
                "1": dg.StaticPartitionsDefinition(["1", "2"]),
            }
        )

        @dg.asset(
            partitions_def=multipartitions_def,
            io_manager_def=io_manager_def,
        )
        def asset1():
            return 1

        @dg.asset(io_manager_def=io_manager_def, partitions_def=multipartitions_def)
        def asset2(asset1):
            return asset1

        my_job = dg.define_asset_job("my_job", [asset1, asset2]).resolve(
            asset_graph=AssetGraph.from_assets([asset1, asset2])
        )

        result = my_job.execute_in_process(partition_key=dg.MultiPartitionKey({"a": "a", "1": "1"}))

        handled_output_events = list(
            filter(lambda evt: evt.is_handled_output, result.all_node_events)
        )
        assert len(handled_output_events) == 2


def test_backcompat_multipartitions_fs_io_manager():
    src_dir = dg.file_relative_path(
        __file__, "backcompat_multipartitions_fs_io_manager/backcompat_materialization"
    )
    with tempfile.TemporaryDirectory() as test_dir:
        os.mkdir(os.path.join(test_dir, "multipartitioned"))

        io_manager_def = fs_io_manager.configured({"base_dir": test_dir})
        dest_file_path = os.path.join(test_dir, "multipartitioned", "c|2020-04-22")
        shutil.copyfile(src_dir, dest_file_path)

        composite = dg.MultiPartitionsDefinition(
            {
                "abc": dg.StaticPartitionsDefinition(["a", "b", "c", "d", "e", "f"]),
                "date": dg.DailyPartitionsDefinition(start_date="2020-01-01"),
            }
        )

        @dg.asset(
            partitions_def=composite,
            io_manager_def=io_manager_def,
        )
        def multipartitioned(context):
            return 1

        @dg.asset(
            partitions_def=composite,
            io_manager_def=io_manager_def,
        )
        def downstream_of_multipartitioned(multipartitioned):
            return 1

        # Upstream partition was never materialized, so this run should error
        # the error will have the old backcompat path mentioned, because the UPathIOManager will first try to use the normal path, catch the error, and then try to load from the backcompat path, which will cause the actual raised error
        with pytest.raises(FileNotFoundError, match="c/2020-04-21"):
            my_job = dg.define_asset_job(
                "my_job", [multipartitioned, downstream_of_multipartitioned]
            ).resolve(
                asset_graph=AssetGraph.from_assets(
                    [multipartitioned, downstream_of_multipartitioned]
                )
            )
            result = my_job.execute_in_process(
                partition_key=dg.MultiPartitionKey({"abc": "c", "date": "2020-04-21"}),
                asset_selection=[dg.AssetKey("downstream_of_multipartitioned")],
            )

        my_job = dg.define_asset_job(
            "my_job", [multipartitioned, downstream_of_multipartitioned]
        ).resolve(
            asset_graph=AssetGraph.from_assets([multipartitioned, downstream_of_multipartitioned])
        )
        result = my_job.execute_in_process(
            partition_key=dg.MultiPartitionKey({"abc": "c", "date": "2020-04-22"}),
            asset_selection=[dg.AssetKey("downstream_of_multipartitioned")],
        )
        assert result.success

        result = my_job.execute_in_process(
            partition_key=dg.MultiPartitionKey({"abc": "c", "date": "2020-04-22"}),
        )
        assert result.success
        materializations = result.asset_materializations_for_node("multipartitioned")
        assert len(materializations) == 1

        get_path_metadata_entry = lambda materialization: materialization.metadata["path"]
        assert "c/2020-04-22" in get_path_metadata_entry(materializations[0]).path

        materializations = result.asset_materializations_for_node("downstream_of_multipartitioned")
        assert len(materializations) == 1
        assert "c/2020-04-22" in get_path_metadata_entry(materializations[0]).path


# ':' cannot appear in an NTFS file name: it either selects an alternate data stream or is
# rejected outright. Time-window partition keys with a time component contain it.
windows_only = pytest.mark.skipif(os.name != "nt", reason="Windows file naming rules")

hourly = dg.HourlyPartitionsDefinition(start_date="2024-01-01-00:00", end_date="2024-01-01-03:00")


@windows_only
def test_fs_io_manager_time_partition_key_is_stored_in_a_regular_file(tmp_path):
    io_manager = dg.FilesystemIOManager(base_dir=str(tmp_path))

    @dg.asset(partitions_def=hourly)
    def upstream(context):
        return context.partition_key

    @dg.asset(partitions_def=hourly)
    def downstream(upstream):
        return upstream

    result = dg.materialize(
        [upstream, downstream],
        partition_key="2024-01-01-01:00",
        resources={"io_manager": io_manager},
    )

    assert result.success
    assert result.output_for_node("downstream") == "2024-01-01-01:00"
    assert os.listdir(tmp_path / "upstream") == ["2024-01-01-01%3A00"]
    assert (tmp_path / "upstream" / "2024-01-01-01%3A00").stat().st_size > 0


@windows_only
def test_fs_io_manager_multipartition_with_time_dimension_directory(tmp_path):
    # "hour" sorts before "region", so the time key becomes a directory name.
    partitions_def = dg.MultiPartitionsDefinition(
        {"hour": hourly, "region": dg.StaticPartitionsDefinition(["us"])}
    )
    io_manager = dg.FilesystemIOManager(base_dir=str(tmp_path))

    @dg.asset(partitions_def=partitions_def)
    def upstream():
        return 1

    @dg.asset(partitions_def=partitions_def)
    def downstream(upstream):
        return upstream + 1

    result = dg.materialize(
        [upstream, downstream],
        partition_key=dg.MultiPartitionKey({"hour": "2024-01-01-01:00", "region": "us"}),
        resources={"io_manager": io_manager},
    )

    assert result.success
    assert result.output_for_node("downstream") == 2
    assert (tmp_path / "upstream" / "2024-01-01-01%3A00" / "us").stat().st_size > 0


@windows_only
def test_fs_io_manager_loads_partition_written_to_alternate_data_stream(tmp_path):
    # Earlier releases passed the key through unchanged, which on NTFS wrote the value to the
    # "00" stream of a file named "2024-01-01-01". That data must remain loadable.
    (tmp_path / "upstream").mkdir()
    with open(tmp_path / "upstream" / "2024-01-01-01:00", "wb") as file:
        pickle.dump("written by an earlier release", file)

    @dg.asset(partitions_def=hourly)
    def upstream():
        return "unused"

    @dg.asset(partitions_def=hourly)
    def downstream(upstream):
        return upstream

    result = dg.materialize(
        [upstream.to_source_asset(), downstream],
        partition_key="2024-01-01-01:00",
        resources={"io_manager": dg.FilesystemIOManager(base_dir=str(tmp_path))},
    )

    assert result.success
    assert result.output_for_node("downstream") == "written by an earlier release"


@pytest.mark.parametrize(
    "base_dir",
    ["memory://fs_io_manager_colon"] + ([] if os.name == "nt" else [tempfile.gettempdir()]),
)
def test_fs_io_manager_keeps_colon_where_the_filesystem_allows_it(base_dir):
    io_manager = dg.FilesystemIOManager(base_dir=base_dir).create_io_manager(None)
    path = io_manager.make_safe_partition_path(UPath(base_dir) / "a", "2024-01-01-01:00")

    assert path.name == "2024-01-01-01:00"


@windows_only
@pytest.mark.parametrize(
    "partition_key", ["2024-01-01-01:00", "a:b", "2024-01-01T01:00:00+00:00", "ab:"]
)
def test_fs_io_manager_missing_partition_with_colon_can_be_skipped(tmp_path, partition_key):
    partitions_def = dg.StaticPartitionsDefinition([partition_key])

    @dg.asset(partitions_def=partitions_def)
    def upstream():
        return "unused"

    @dg.asset(
        partitions_def=partitions_def,
        ins={"upstream": dg.AssetIn(metadata={"allow_missing_partitions": True})},
    )
    def downstream(upstream):
        return upstream

    result = dg.materialize(
        [upstream.to_source_asset(), downstream],
        partition_key=partition_key,
        resources={"io_manager": dg.FilesystemIOManager(base_dir=str(tmp_path))},
    )

    assert result.success
    assert result.output_for_node("downstream") is None


@windows_only
def test_fs_io_manager_missing_multipartition_with_colon_can_be_skipped(tmp_path):
    # "a" sorts first, so the legacy lookup is for a "us|<time>" name, which Windows rejects.
    partitions_def = dg.MultiPartitionsDefinition(
        {"a": dg.StaticPartitionsDefinition(["us"]), "hour": hourly}
    )

    @dg.asset(partitions_def=partitions_def)
    def upstream():
        return "unused"

    @dg.asset(
        partitions_def=partitions_def,
        ins={"upstream": dg.AssetIn(metadata={"allow_missing_partitions": True})},
    )
    def downstream(upstream):
        return upstream

    result = dg.materialize(
        [upstream.to_source_asset(), downstream],
        partition_key=dg.MultiPartitionKey({"a": "us", "hour": "2024-01-01-01:00"}),
        resources={"io_manager": dg.FilesystemIOManager(base_dir=str(tmp_path))},
    )

    assert result.success
    assert result.output_for_node("downstream") is None


@windows_only
def test_fs_io_manager_legacy_permission_error_propagates(tmp_path, monkeypatch):
    from upath import UPath

    partitions_def = dg.StaticPartitionsDefinition(["2024-01-01-01:00"])

    @dg.asset(partitions_def=partitions_def)
    def upstream():
        return "unused"

    @dg.asset(
        partitions_def=partitions_def,
        ins={"upstream": dg.AssetIn(metadata={"allow_missing_partitions": True})},
    )
    def downstream(upstream):
        return upstream

    io_manager = dg.FilesystemIOManager(base_dir=str(tmp_path))
    path_cls = type(UPath(str(tmp_path)))
    original_open = path_cls.open

    def fake_open(self, mode="r", *args, **kwargs):
        if self.name == "2024-01-01-01:00" and mode == "rb":
            raise PermissionError("access denied on legacy ADS stream")
        return original_open(self, mode, *args, **kwargs)

    monkeypatch.setattr(path_cls, "open", fake_open)

    with pytest.raises(PermissionError, match="access denied on legacy ADS stream"):
        dg.materialize(
            [upstream.to_source_asset(), downstream],
            partition_key="2024-01-01-01:00",
            resources={"io_manager": io_manager},
        )
