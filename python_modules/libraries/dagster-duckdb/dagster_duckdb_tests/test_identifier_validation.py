import re
from collections.abc import Callable, Iterator

import duckdb
import pytest
from dagster import DagsterInvariantViolationError
from dagster._core.storage.db_io_manager import TableSlice
from dagster_duckdb.io_manager import DuckDbClient, _get_cleanup_statement

UNSAFE_NAMES = ["t; drop table x", "t --", "t'", 't"', "my table", "t()", "1t", "t$"]


def table_slice_with(field: str, name: str) -> TableSlice:
    names = {"schema": "schema1", "table": "table1", field: name}
    return TableSlice(schema=names["schema"], table=names["table"])


render_statement = pytest.mark.parametrize(
    ("render", "verb"),
    [(DuckDbClient.get_select_statement, "SELECT *"), (_get_cleanup_statement, "DELETE")],
    ids=["select", "cleanup"],
)


@render_statement
@pytest.mark.parametrize("field", ["schema", "table"])
@pytest.mark.parametrize("name", UNSAFE_NAMES)
def test_statements_reject_unsafe_names(
    render: Callable[[TableSlice], str], verb: str, field: str, name: str
) -> None:
    table_slice = table_slice_with(field, name)

    with pytest.raises(DagsterInvariantViolationError, match=re.escape(f"{field} {name!r}")):
        render(table_slice)


@render_statement
@pytest.mark.parametrize(
    ("schema", "table"),
    [
        ("schema1", "table1"),
        ("my_schema", "b_df"),
        ("_private", "Table_2"),
        ("public", "café"),
        ("attached_db.analytics", "table1"),
    ],
)
def test_statements_keep_plain_names_unquoted(
    render: Callable[[TableSlice], str], verb: str, schema: str, table: str
) -> None:
    assert render(TableSlice(schema=schema, table=table)) == f"{verb} FROM {schema}.{table}"


@render_statement
@pytest.mark.parametrize(
    ("field", "name"),
    [("schema", "a.b.c"), ("schema", "a."), ("schema", ".a"), ("table", "a.b")],
)
def test_statements_reject_extra_dotted_parts(
    render: Callable[[TableSlice], str], verb: str, field: str, name: str
) -> None:
    with pytest.raises(DagsterInvariantViolationError, match=re.escape(f"{field} {name!r}")):
        render(table_slice_with(field, name))


UNSAFE_COLUMNS = [
    "a; drop table x",
    "a --",
    "a, b",
    "*",
    "count(*)",
    "a b",
    "1a",
    '"a',
    'a"',
    '"a"b"',
    '"a" --"',
    "a..b",
    "a.",
    ".a",
    "a . b",
    "a.*",
    "a AS b",
    '"a".',
    '""',
]


@pytest.mark.parametrize("column", UNSAFE_COLUMNS)
def test_select_rejects_unsafe_columns(column: str) -> None:
    table_slice = TableSlice(schema="schema1", table="table1", columns=["a", column])

    with pytest.raises(DagsterInvariantViolationError, match=re.escape(f"column {column!r}")):
        DuckDbClient.get_select_statement(table_slice)


@pytest.mark.parametrize(
    "columns",
    [
        ["a"],
        ["a", "b_2", "café"],
        ['"Mixed Case"', '"with ""quote"""', '"a; drop table x"'],
        ["address.city", '"My Struct".field', 's."a.b"', "a.b.c"],
    ],
)
def test_select_keeps_columns_as_given(columns: list[str]) -> None:
    table_slice = TableSlice(schema="schema1", table="table1", columns=columns)

    assert (
        DuckDbClient.get_select_statement(table_slice)
        == f"SELECT {', '.join(columns)} FROM schema1.table1"
    )


def test_select_checks_columns() -> None:
    columns = "a, b"
    table_slice = TableSlice(schema="schema1", table="table1", columns=columns)

    with pytest.raises(
        DagsterInvariantViolationError,
        match=re.escape(f"Invalid columns {columns!r}: columns must be a list of column names"),
    ):
        DuckDbClient.get_select_statement(table_slice)


def test_column_error_says_what_is_accepted() -> None:
    table_slice = TableSlice(schema="schema1", table="table1", columns=["a b"])

    with pytest.raises(DagsterInvariantViolationError) as error:
        DuckDbClient.get_select_statement(table_slice)

    assert str(error.value) == (
        "Invalid column 'a b': a column must be a plain identifier such as my_column, a double-quoted"
        ' identifier such as "My Column", or a dotted path of those such as my_struct.field'
    )


@pytest.fixture
def connection_with_quoted_column(tmp_path) -> Iterator[duckdb.DuckDBPyConnection]:
    with duckdb.connect(str(tmp_path / "test.duckdb")) as connection:
        connection.execute("CREATE SCHEMA schema1")
        connection.execute('CREATE TABLE schema1.table1 (a INTEGER, "with ""quote""" INTEGER)')
        connection.execute("INSERT INTO schema1.table1 VALUES (1, 2)")
        yield connection


def test_quoted_column_selects_that_column(
    connection_with_quoted_column: duckdb.DuckDBPyConnection,
) -> None:
    table_slice = TableSlice(schema="schema1", table="table1", columns=['"with ""quote"""'])

    rows = connection_with_quoted_column.execute(
        DuckDbClient.get_select_statement(table_slice)
    ).fetchall()

    assert rows == [(2,)]


@pytest.fixture
def connection_with_struct_column(tmp_path) -> Iterator[duckdb.DuckDBPyConnection]:
    with duckdb.connect(str(tmp_path / "test.duckdb")) as connection:
        connection.execute("CREATE SCHEMA schema1")
        connection.execute('CREATE TABLE schema1.table1 ("My Struct" STRUCT(city VARCHAR))')
        connection.execute("INSERT INTO schema1.table1 VALUES ({'city': 'Lisbon'})")
        yield connection


def test_struct_field_column_selects_that_field(
    connection_with_struct_column: duckdb.DuckDBPyConnection,
) -> None:
    table_slice = TableSlice(schema="schema1", table="table1", columns=['"My Struct".city'])

    rows = connection_with_struct_column.execute(
        DuckDbClient.get_select_statement(table_slice)
    ).fetchall()

    assert rows == [("Lisbon",)]
