import os
from decimal import Decimal
from unittest.mock import MagicMock

import duckdb
import polars as pl
import pytest
from dagster import (
    AssetExecutionContext,
    AssetIn,
    AssetKey,
    Out,
    TimeWindowPartitionMapping,
    asset,
    build_output_context,
    graph,
    instance_for_test,
    materialize,
    op,
)
from dagster._check import CheckError
from dagster._core.definitions.partitions.definition import (
    DailyPartitionsDefinition,
    DynamicPartitionsDefinition,
    MultiPartitionsDefinition,
    StaticPartitionsDefinition,
)
from dagster._core.definitions.partitions.utils import MultiPartitionKey
from dagster._core.storage.db_io_manager import TableSlice
from dagster_duckdb_polars import DuckDBPolarsIOManager, duckdb_polars_io_manager
from dagster_duckdb_polars.duckdb_polars_type_handler import DuckDBPolarsTypeHandler


def test_handle_output_empty_dataframe():
    handler = DuckDBPolarsTypeHandler()
    df = pl.DataFrame({"a": pl.Series([], dtype=pl.Int64), "b": pl.Series([], dtype=pl.Int64)})
    connection = MagicMock()
    output_context = build_output_context()

    handler.handle_output(
        output_context,
        TableSlice(
            table="my_table",
            schema="my_schema",
            database="my_db",
            columns=None,
            partition_dimensions=[],
        ),
        df,
        connection,
    )

    connection.execute.assert_not_called()


@pytest.fixture
def io_managers(tmp_path):
    return [
        duckdb_polars_io_manager.configured(
            {"database": os.path.join(tmp_path, "unit_test.duckdb")}
        ),
        DuckDBPolarsIOManager(database=os.path.join(tmp_path, "unit_test.duckdb")),
    ]


@op(out=Out(metadata={"schema": "a_df"}))
def a_df() -> pl.DataFrame:
    return pl.DataFrame({"a": [1, 2, 3], "b": [4, 5, 6]})


@op(out=Out(metadata={"schema": "add_one"}))
def add_one(df: pl.DataFrame):
    return df + 1


@graph
def add_one_to_dataframe():
    add_one(a_df())


def test_duckdb_io_manager_with_ops(tmp_path, io_managers):
    for io_manager in io_managers:
        resource_defs = {"io_manager": io_manager}

        job = add_one_to_dataframe.to_job(resource_defs=resource_defs)

        # run the job twice to ensure that tables get properly deleted
        for _ in range(2):
            res = job.execute_in_process()

            assert res.success
            duckdb_conn = duckdb.connect(database=os.path.join(tmp_path, "unit_test.duckdb"))

            out_df = pl.DataFrame(duckdb_conn.sql("SELECT * FROM a_df.result").to_arrow_table())
            assert out_df["a"].to_list() == [1, 2, 3]

            out_df = pl.DataFrame(duckdb_conn.sql("SELECT * FROM add_one.result").to_arrow_table())
            assert out_df["a"].to_list() == [2, 3, 4]

            duckdb_conn.close()


@asset(key_prefix=["my_schema"])
def b_df() -> pl.DataFrame:
    return pl.DataFrame({"a": [1, 2, 3], "b": [4, 5, 6]})


@asset(key_prefix=["my_schema"])
def b_plus_one(b_df: pl.DataFrame):
    return b_df + 1


def test_duckdb_io_manager_with_assets(tmp_path, io_managers):
    for io_manager in io_managers:
        resource_defs = {"io_manager": io_manager}

        # materialize asset twice to ensure that tables get properly deleted
        for _ in range(2):
            res = materialize([b_df, b_plus_one], resources=resource_defs)
            assert res.success

            duckdb_conn = duckdb.connect(database=os.path.join(tmp_path, "unit_test.duckdb"))

            out_df = pl.DataFrame(duckdb_conn.sql("SELECT * FROM my_schema.b_df").to_arrow_table())
            assert out_df["a"].to_list() == [1, 2, 3]

            out_df = pl.DataFrame(
                duckdb_conn.sql("SELECT * FROM my_schema.b_plus_one").to_arrow_table()
            )
            assert out_df["a"].to_list() == [2, 3, 4]

            duckdb_conn.close()


@pytest.mark.parametrize("schema", ["public", "Invoice.public"])
def test_failed_refresh_preserves_previous_rows(tmp_path, schema):
    database = str(tmp_path / "invoice.duckdb")
    manager = DuckDBPolarsIOManager(database=database, schema=schema)

    def refresh(amount, precision):
        @asset
        def invoices() -> pl.DataFrame:
            return pl.DataFrame(
                {
                    "amount": pl.Series([Decimal(amount)], dtype=pl.Decimal(precision, 2)),
                }
            )

        return materialize([invoices], resources={"io_manager": manager}, raise_on_error=False)

    assert refresh("12.31", 12).success
    assert not refresh("1234567890123.45", 20).success

    with duckdb.connect(database, config={"custom_user_agent": "dagster"}) as connection:
        assert connection.execute("SELECT amount FROM public.invoices").fetchall() == [
            (Decimal("12.31"),)
        ]

    assert refresh("22.30", 12).success
    with duckdb.connect(database, config={"custom_user_agent": "dagster"}) as connection:
        assert connection.execute("SELECT amount FROM public.invoices").fetchall() == [
            (Decimal("22.30"),)
        ]


def test_failed_partition_refresh_preserves_previous_rows(tmp_path):
    database = str(tmp_path / "partitioned_invoice.duckdb")
    manager = DuckDBPolarsIOManager(database=database)
    partitions = StaticPartitionsDefinition(["east", "west"])

    def refresh(region: str, amount: str, precision: int):
        @asset(partitions_def=partitions, metadata={"partition_expr": "region"})
        def invoices(context: AssetExecutionContext) -> pl.DataFrame:
            return pl.DataFrame(
                {
                    "region": [context.partition_key],
                    "amount": pl.Series([Decimal(amount)], dtype=pl.Decimal(precision, 2)),
                }
            )

        return materialize(
            [invoices],
            partition_key=region,
            resources={"io_manager": manager},
            raise_on_error=False,
        )

    assert refresh("east", "12.31", 12).success
    assert refresh("west", "32.15", 12).success
    assert not refresh("east", "1234567890123.45", 20).success
    with duckdb.connect(database, config={"custom_user_agent": "dagster"}) as connection:
        assert connection.execute(
            "SELECT region, amount FROM public.invoices ORDER BY region"
        ).fetchall() == [
            ("east", Decimal("12.31")),
            ("west", Decimal("32.15")),
        ]

    assert refresh("east", "22.30", 12).success
    with duckdb.connect(database, config={"custom_user_agent": "dagster"}) as connection:
        assert connection.execute(
            "SELECT region, amount FROM public.invoices ORDER BY region"
        ).fetchall() == [
            ("east", Decimal("22.30")),
            ("west", Decimal("32.15")),
        ]


def test_first_write_with_distinct_unicode_schema(tmp_path):
    database = str(tmp_path / "invoice.duckdb")
    with duckdb.connect(database) as connection:
        connection.execute("CREATE SCHEMA École")
        connection.execute("CREATE TABLE École.invoices AS SELECT 1 AS amount")

    @asset
    def invoices() -> pl.DataFrame:
        return pl.DataFrame({"amount": [2]})

    manager = DuckDBPolarsIOManager(database=database, schema="école")
    assert materialize([invoices], resources={"io_manager": manager}).success

    with duckdb.connect(database) as connection:
        assert connection.execute("SELECT amount FROM École.invoices").fetchall() == [(1,)]
        assert connection.execute("SELECT amount FROM école.invoices").fetchall() == [(2,)]


def test_duckdb_io_manager_with_schema(tmp_path):
    @asset
    def my_df() -> pl.DataFrame:
        return pl.DataFrame({"a": [1, 2, 3], "b": [4, 5, 6]})

    @asset
    def my_df_plus_one(my_df: pl.DataFrame) -> pl.DataFrame:
        return my_df + 1

    schema_io_managers = [
        duckdb_polars_io_manager.configured(
            {"database": os.path.join(tmp_path, "unit_test.duckdb"), "schema": "custom_schema"}
        ),
        DuckDBPolarsIOManager(
            database=os.path.join(tmp_path, "unit_test.duckdb"), schema="custom_schema"
        ),
    ]

    for io_manager in schema_io_managers:
        resource_defs = {"io_manager": io_manager}

        # materialize asset twice to ensure that tables get properly deleted
        for _ in range(2):
            res = materialize([my_df, my_df_plus_one], resources=resource_defs)
            assert res.success

            duckdb_conn = duckdb.connect(database=os.path.join(tmp_path, "unit_test.duckdb"))

            out_df = pl.DataFrame(
                duckdb_conn.sql("SELECT * FROM custom_schema.my_df").to_arrow_table()
            )
            assert out_df["a"].to_list() == [1, 2, 3]

            out_df = pl.DataFrame(
                duckdb_conn.sql("SELECT * FROM custom_schema.my_df_plus_one").to_arrow_table()
            )
            assert out_df["a"].to_list() == [2, 3, 4]

            duckdb_conn.close()


@asset(key_prefix=["my_schema"], ins={"b_df": AssetIn("b_df", metadata={"columns": ["a"]})})
def b_plus_one_columns(b_df: pl.DataFrame):
    return b_df + 1


def test_loading_columns(tmp_path, io_managers):
    for io_manager in io_managers:
        resource_defs = {"io_manager": io_manager}

        # materialize asset twice to ensure that tables get properly deleted
        for _ in range(2):
            res = materialize([b_df, b_plus_one_columns], resources=resource_defs)
            assert res.success

            duckdb_conn = duckdb.connect(database=os.path.join(tmp_path, "unit_test.duckdb"))

            out_df = pl.DataFrame(duckdb_conn.sql("SELECT * FROM my_schema.b_df").to_arrow_table())
            assert out_df["a"].to_list() == [1, 2, 3]

            out_df = pl.DataFrame(
                duckdb_conn.sql("SELECT * FROM my_schema.b_plus_one_columns").to_arrow_table()
            )
            assert out_df["a"].to_list() == [2, 3, 4]

            assert out_df.shape[1] == 1

            duckdb_conn.close()


@op
def non_supported_type() -> int:
    return 1


@graph
def not_supported():
    non_supported_type()


def test_not_supported_type(tmp_path, io_managers):
    for io_manager in io_managers:
        resource_defs = {"io_manager": io_manager}

        job = not_supported.to_job(resource_defs=resource_defs)

        with pytest.raises(
            CheckError,
            match="DuckDBIOManager does not have a handler for type '<class 'int'>'",
        ):
            job.execute_in_process()


@asset(
    partitions_def=DailyPartitionsDefinition(start_date="2022-01-01"),
    key_prefix=["my_schema"],
    metadata={"partition_expr": "time"},
    config_schema={"value": str},
)
def daily_partitioned(context: AssetExecutionContext) -> pl.DataFrame:
    df = pl.DataFrame({"date": context.partition_key})
    partition = df.with_columns(
        pl.col("date").str.strptime(pl.Date, format="%Y-%m-%d", strict=False).cast(pl.Datetime)
    )["date"][0]
    value = context.op_execution_context.op_config["value"]

    return pl.DataFrame(
        {
            "time": [partition, partition, partition],
            "a": [value, value, value],
            "b": [4, 5, 6],
        }
    )


def test_time_window_partitioned_asset(tmp_path, io_managers):
    for io_manager in io_managers:
        resource_defs = {"io_manager": io_manager}

        materialize(
            [daily_partitioned],
            partition_key="2022-01-01",
            resources=resource_defs,
            run_config={"ops": {"my_schema__daily_partitioned": {"config": {"value": "1"}}}},
        )

        duckdb_conn = duckdb.connect(database=os.path.join(tmp_path, "unit_test.duckdb"))
        out_df = pl.DataFrame(
            duckdb_conn.sql("SELECT * FROM my_schema.daily_partitioned").to_arrow_table()
        )
        assert out_df["a"].to_list() == ["1", "1", "1"]
        duckdb_conn.close()

        materialize(
            [daily_partitioned],
            partition_key="2022-01-02",
            resources=resource_defs,
            run_config={"ops": {"my_schema__daily_partitioned": {"config": {"value": "2"}}}},
        )

        duckdb_conn = duckdb.connect(database=os.path.join(tmp_path, "unit_test.duckdb"))
        out_df = pl.DataFrame(
            duckdb_conn.sql("SELECT * FROM my_schema.daily_partitioned").to_arrow_table()
        )
        assert sorted(out_df["a"].to_list()) == ["1", "1", "1", "2", "2", "2"]
        duckdb_conn.close()

        materialize(
            [daily_partitioned],
            partition_key="2022-01-01",
            resources=resource_defs,
            run_config={"ops": {"my_schema__daily_partitioned": {"config": {"value": "3"}}}},
        )

        duckdb_conn = duckdb.connect(database=os.path.join(tmp_path, "unit_test.duckdb"))
        out_df = pl.DataFrame(
            duckdb_conn.sql("SELECT * FROM my_schema.daily_partitioned").to_arrow_table()
        )
        assert sorted(out_df["a"].to_list()) == ["2", "2", "2", "3", "3", "3"]

        # drop table so we start with an empty db for the next io manager
        duckdb_conn.execute("DELETE FROM my_schema.daily_partitioned")
        duckdb_conn.close()


@asset(
    partitions_def=StaticPartitionsDefinition(["red", "yellow", "blue"]),
    key_prefix=["my_schema"],
    metadata={"partition_expr": "color"},
    config_schema={"value": str},
)
def static_partitioned(context: AssetExecutionContext) -> pl.DataFrame:
    partition = context.partition_key
    value = context.op_execution_context.op_config["value"]
    return pl.DataFrame(
        {
            "color": [partition, partition, partition],
            "a": [value, value, value],
            "b": [4, 5, 6],
        }
    )


def test_static_partitioned_asset(tmp_path, io_managers):
    for io_manager in io_managers:
        resource_defs = {"io_manager": io_manager}

        materialize(
            [static_partitioned],
            partition_key="red",
            resources=resource_defs,
            run_config={"ops": {"my_schema__static_partitioned": {"config": {"value": "1"}}}},
        )

        duckdb_conn = duckdb.connect(database=os.path.join(tmp_path, "unit_test.duckdb"))
        out_df = pl.DataFrame(
            duckdb_conn.sql("SELECT * FROM my_schema.static_partitioned").to_arrow_table()
        )
        assert out_df["a"].to_list() == ["1", "1", "1"]
        duckdb_conn.close()

        materialize(
            [static_partitioned],
            partition_key="blue",
            resources=resource_defs,
            run_config={"ops": {"my_schema__static_partitioned": {"config": {"value": "2"}}}},
        )

        duckdb_conn = duckdb.connect(database=os.path.join(tmp_path, "unit_test.duckdb"))
        out_df = pl.DataFrame(
            duckdb_conn.sql("SELECT * FROM my_schema.static_partitioned").to_arrow_table()
        )
        assert sorted(out_df["a"].to_list()) == ["1", "1", "1", "2", "2", "2"]
        duckdb_conn.close()

        materialize(
            [static_partitioned],
            partition_key="red",
            resources=resource_defs,
            run_config={"ops": {"my_schema__static_partitioned": {"config": {"value": "3"}}}},
        )

        duckdb_conn = duckdb.connect(database=os.path.join(tmp_path, "unit_test.duckdb"))
        out_df = pl.DataFrame(
            duckdb_conn.sql("SELECT * FROM my_schema.static_partitioned").to_arrow_table()
        )
        assert sorted(out_df["a"].to_list()) == ["2", "2", "2", "3", "3", "3"]

        # drop table so we start with an empty db for the next io manager
        duckdb_conn.execute("DELETE FROM my_schema.static_partitioned")
        duckdb_conn.close()


@asset(
    partitions_def=MultiPartitionsDefinition(
        {
            "time": DailyPartitionsDefinition(start_date="2022-01-01"),
            "color": StaticPartitionsDefinition(["red", "yellow", "blue"]),
        }
    ),
    key_prefix=["my_schema"],
    metadata={"partition_expr": {"time": "CAST(time as DATE)", "color": "color"}},
    config_schema={"value": str},
)
def multi_partitioned(context) -> pl.DataFrame:
    partition = context.partition_key.keys_by_dimension
    value = context.op_execution_context.op_config["value"]
    return pl.DataFrame(
        {
            "color": [partition["color"], partition["color"], partition["color"]],
            "time": [partition["time"], partition["time"], partition["time"]],
            "a": [value, value, value],
        }
    )


def test_multi_partitioned_asset(tmp_path, io_managers):
    for io_manager in io_managers:
        resource_defs = {"io_manager": io_manager}

        materialize(
            [multi_partitioned],
            partition_key=MultiPartitionKey({"time": "2022-01-01", "color": "red"}),
            resources=resource_defs,
            run_config={"ops": {"my_schema__multi_partitioned": {"config": {"value": "1"}}}},
        )

        duckdb_conn = duckdb.connect(database=os.path.join(tmp_path, "unit_test.duckdb"))
        out_df = pl.DataFrame(
            duckdb_conn.sql("SELECT * FROM my_schema.multi_partitioned").to_arrow_table()
        )
        assert out_df["a"].to_list() == ["1", "1", "1"]
        duckdb_conn.close()

        materialize(
            [multi_partitioned],
            partition_key=MultiPartitionKey({"time": "2022-01-01", "color": "blue"}),
            resources=resource_defs,
            run_config={"ops": {"my_schema__multi_partitioned": {"config": {"value": "2"}}}},
        )

        duckdb_conn = duckdb.connect(database=os.path.join(tmp_path, "unit_test.duckdb"))
        out_df = pl.DataFrame(
            duckdb_conn.sql("SELECT * FROM my_schema.multi_partitioned").to_arrow_table()
        )
        assert sorted(out_df["a"].to_list()) == ["1", "1", "1", "2", "2", "2"]
        duckdb_conn.close()

        materialize(
            [multi_partitioned],
            partition_key=MultiPartitionKey({"time": "2022-01-02", "color": "red"}),
            resources=resource_defs,
            run_config={"ops": {"my_schema__multi_partitioned": {"config": {"value": "3"}}}},
        )

        duckdb_conn = duckdb.connect(database=os.path.join(tmp_path, "unit_test.duckdb"))
        out_df = pl.DataFrame(
            duckdb_conn.sql("SELECT * FROM my_schema.multi_partitioned").to_arrow_table()
        )
        assert sorted(out_df["a"].to_list()) == ["1", "1", "1", "2", "2", "2", "3", "3", "3"]
        duckdb_conn.close()

        materialize(
            [multi_partitioned],
            partition_key=MultiPartitionKey({"time": "2022-01-01", "color": "red"}),
            resources=resource_defs,
            run_config={"ops": {"my_schema__multi_partitioned": {"config": {"value": "4"}}}},
        )

        duckdb_conn = duckdb.connect(database=os.path.join(tmp_path, "unit_test.duckdb"))
        out_df = pl.DataFrame(
            duckdb_conn.sql("SELECT * FROM my_schema.multi_partitioned").to_arrow_table()
        )
        assert sorted(out_df["a"].to_list()) == ["2", "2", "2", "3", "3", "3", "4", "4", "4"]

        # drop table so we start with an empty db for the next io manager
        duckdb_conn.execute("DELETE FROM my_schema.multi_partitioned")
        duckdb_conn.close()


dynamic_fruits = DynamicPartitionsDefinition(name="dynamic_fruits")


@asset(
    partitions_def=dynamic_fruits,
    key_prefix=["my_schema"],
    metadata={"partition_expr": "fruit"},
    config_schema={"value": str},
)
def dynamic_partitioned(context: AssetExecutionContext) -> pl.DataFrame:
    partition = context.partition_key
    value = context.op_execution_context.op_config["value"]
    return pl.DataFrame(
        {
            "fruit": [partition, partition, partition],
            "a": [value, value, value],
        }
    )


def test_dynamic_partition(tmp_path, io_managers):
    for io_manager in io_managers:
        with instance_for_test() as instance:
            resource_defs = {"io_manager": io_manager}

            instance.add_dynamic_partitions(dynamic_fruits.name, ["apple"])  # ty: ignore[invalid-argument-type]

            materialize(
                [dynamic_partitioned],
                partition_key="apple",
                resources=resource_defs,
                instance=instance,
                run_config={"ops": {"my_schema__dynamic_partitioned": {"config": {"value": "1"}}}},
            )

            duckdb_conn = duckdb.connect(database=os.path.join(tmp_path, "unit_test.duckdb"))
            out_df = pl.DataFrame(
                duckdb_conn.sql("SELECT * FROM my_schema.dynamic_partitioned").to_arrow_table()
            )
            assert out_df["a"].to_list() == ["1", "1", "1"]
            duckdb_conn.close()

            instance.add_dynamic_partitions(dynamic_fruits.name, ["orange"])  # ty: ignore[invalid-argument-type]

            materialize(
                [dynamic_partitioned],
                partition_key="orange",
                resources=resource_defs,
                instance=instance,
                run_config={"ops": {"my_schema__dynamic_partitioned": {"config": {"value": "2"}}}},
            )

            duckdb_conn = duckdb.connect(database=os.path.join(tmp_path, "unit_test.duckdb"))
            out_df = pl.DataFrame(
                duckdb_conn.sql("SELECT * FROM my_schema.dynamic_partitioned").to_arrow_table()
            )
            assert sorted(out_df["a"].to_list()) == ["1", "1", "1", "2", "2", "2"]
            duckdb_conn.close()

            materialize(
                [dynamic_partitioned],
                partition_key="apple",
                resources=resource_defs,
                instance=instance,
                run_config={"ops": {"my_schema__dynamic_partitioned": {"config": {"value": "3"}}}},
            )

            duckdb_conn = duckdb.connect(database=os.path.join(tmp_path, "unit_test.duckdb"))
            out_df = pl.DataFrame(
                duckdb_conn.sql("SELECT * FROM my_schema.dynamic_partitioned").to_arrow_table()
            )
            assert sorted(out_df["a"].to_list()) == ["2", "2", "2", "3", "3", "3"]

            # drop table so we start with an empty db for the next io manager
            duckdb_conn.execute("DELETE FROM my_schema.dynamic_partitioned")
            duckdb_conn.close()


def test_self_dependent_asset(tmp_path, io_managers):
    daily_partitions = DailyPartitionsDefinition(start_date="2023-01-01")

    @asset(
        partitions_def=daily_partitions,
        key_prefix=["my_schema"],
        ins={
            "self_dependent_asset": AssetIn(
                key=AssetKey(["my_schema", "self_dependent_asset"]),
                partition_mapping=TimeWindowPartitionMapping(start_offset=-1, end_offset=-1),
            ),
        },
        metadata={
            "partition_expr": "strptime(key, '%Y-%m-%d')",
        },
        config_schema={"value": str, "last_partition_key": str},
    )
    def self_dependent_asset(
        context: AssetExecutionContext, self_dependent_asset: pl.DataFrame
    ) -> pl.DataFrame:
        key = context.partition_key

        if not self_dependent_asset.is_empty():
            assert len(self_dependent_asset["key"]) == 3
            assert (
                self_dependent_asset["key"]
                == context.op_execution_context.op_config["last_partition_key"]
            ).all()
        else:
            assert context.op_execution_context.op_config["last_partition_key"] == "NA"
        value = context.op_execution_context.op_config["value"]
        pd_df = pl.DataFrame(
            {
                "key": [key, key, key],
                "a": [value, value, value],
            }
        )

        return pd_df

    for io_manager in io_managers:
        resource_defs = {"io_manager": io_manager}

        materialize(
            [self_dependent_asset],
            partition_key="2023-01-01",
            resources=resource_defs,
            run_config={
                "ops": {
                    "my_schema__self_dependent_asset": {
                        "config": {"value": "1", "last_partition_key": "NA"}
                    }
                }
            },
        )

        duckdb_conn = duckdb.connect(database=os.path.join(tmp_path, "unit_test.duckdb"))
        out_df = pl.DataFrame(
            duckdb_conn.sql("SELECT * FROM my_schema.self_dependent_asset").to_arrow_table()
        )

        assert out_df["a"].to_list() == ["1", "1", "1"]
        duckdb_conn.close()

        materialize(
            [self_dependent_asset],
            partition_key="2023-01-02",
            resources=resource_defs,
            run_config={
                "ops": {
                    "my_schema__self_dependent_asset": {
                        "config": {"value": "2", "last_partition_key": "2023-01-01"}
                    }
                }
            },
        )

        duckdb_conn = duckdb.connect(database=os.path.join(tmp_path, "unit_test.duckdb"))
        out_df = pl.DataFrame(
            duckdb_conn.sql("SELECT * FROM my_schema.self_dependent_asset").to_arrow_table()
        )

        assert out_df["a"].to_list() == ["1", "1", "1", "2", "2", "2"]

        # drop table so we start with an empty db for the next io manager
        duckdb_conn.execute("DELETE FROM my_schema.self_dependent_asset")
        duckdb_conn.close()
