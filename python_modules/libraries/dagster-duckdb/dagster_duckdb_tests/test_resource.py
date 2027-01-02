import os
import subprocess
import sys

import pandas as pd
import pytest
from dagster import asset, job, materialize, op
from dagster_duckdb import DuckDBResource
from duckdb import Error as DuckDBError


def test_resource(tmp_path):
    sample_df = pd.DataFrame({"a": [1, 2, 3], "b": [5, 6, 7]})

    @asset
    def create_table(duckdb: DuckDBResource):
        my_df = sample_df  # noqa: F841
        with duckdb.get_connection() as conn:
            conn.execute("CREATE TABLE my_table AS SELECT * FROM my_df")

    @asset
    def read_table(duckdb: DuckDBResource):
        with duckdb.get_connection() as conn:
            res = conn.execute("SELECT * FROM my_table").fetchdf()

            assert res.equals(sample_df)

    materialize(
        [create_table, read_table],
        resources={"duckdb": DuckDBResource(database=os.path.join(tmp_path, "unit_test.duckdb"))},
    )


@pytest.mark.parametrize(
    "connection_config",
    [{"arrow_large_buffer_size": False}, {"arrow_large_buffer_size": True}],
)
def test_config(tmp_path, connection_config):
    @op(required_resource_keys={"duckdb"})
    def check_config_op(context):
        with context.resources.duckdb.get_connection() as conn:
            for name, value in connection_config.items():
                res = conn.execute(f"SELECT current_setting('{name}')").fetchone()

                assert res[0] == value

    @job(
        resource_defs={
            "duckdb": DuckDBResource(
                database=os.path.join(tmp_path, "unit_test.duckdb"),
                connection_config=connection_config,
            )
        }
    )
    def check_config_job():
        check_config_op()

    assert check_config_job.execute_in_process().success


def test_read_only(tmp_path):
    database = os.path.join(tmp_path, "unit_test.duckdb")

    @asset
    def create_table(duckdb: DuckDBResource):
        with duckdb.get_connection() as conn:
            conn.execute("CREATE TABLE my_table AS SELECT 1 AS a")

    @asset
    def read_table(duckdb: DuckDBResource):
        with duckdb.get_connection() as conn:
            assert conn.execute("SELECT a FROM my_table").fetchall() == [(1,)]
            with pytest.raises(DuckDBError, match="read-only"):
                conn.execute("CREATE TABLE other_table AS SELECT 1 AS a")

    materialize([create_table], resources={"duckdb": DuckDBResource(database=database)})
    materialize(
        [read_table], resources={"duckdb": DuckDBResource(database=database, read_only=True)}
    )


def test_read_only_while_another_process_reads(tmp_path):
    database = os.path.join(tmp_path, "unit_test.duckdb")
    with DuckDBResource(database=database).get_connection() as conn:
        conn.execute("CREATE TABLE my_table AS SELECT 1 AS a")

    # A read-write connection would wait for this reader to close the file.
    reader = subprocess.Popen(
        [
            sys.executable,
            "-c",
            "import sys, duckdb; conn = duckdb.connect(sys.argv[1], read_only=True);"
            " print('ready', flush=True); sys.stdin.read()",
            database,
        ],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        text=True,
    )
    try:
        assert reader.stdout is not None
        assert reader.stdout.readline().strip() == "ready"
        with DuckDBResource(database=database, read_only=True).get_connection() as conn:
            assert conn.execute("SELECT a FROM my_table").fetchall() == [(1,)]
    finally:
        reader.communicate(timeout=30)
