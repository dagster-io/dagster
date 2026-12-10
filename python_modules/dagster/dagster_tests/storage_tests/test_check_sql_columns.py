import re

import dagster as dg
import pytest
from dagster._core.storage.db_io_manager import check_sql_columns, check_sql_identifier

PLAIN_IDENTIFIER = re.compile(r"[^\W\d]\w*")
ACCEPTED = "a plain identifier such as my_column"


@pytest.mark.parametrize("columns", [None, [], ["a"], ["a", "b"], ("a", "b")])
def test_check_sql_columns_accepts_lists_of_valid_names(columns: object) -> None:
    check_sql_columns(columns, pattern=PLAIN_IDENTIFIER, accepted=ACCEPTED)


@pytest.mark.parametrize("columns", ["a, b", "a", 5, {"a": 1}, {"a"}, dg.MetadataValue.json(["a"])])
def test_check_sql_columns_rejects_columns_that_are_not_a_list(columns: object) -> None:
    with pytest.raises(dg.DagsterInvariantViolationError) as error:
        check_sql_columns(columns, pattern=PLAIN_IDENTIFIER, accepted=ACCEPTED)

    assert (
        str(error.value) == f"Invalid columns {columns!r}: columns must be a list of column names"
    )


@pytest.mark.parametrize("column", [1, None, {"name": "a"}, ["a"]])
def test_check_sql_columns_rejects_non_string_entries(column: object) -> None:
    with pytest.raises(dg.DagsterInvariantViolationError) as error:
        check_sql_columns(["a", column], pattern=PLAIN_IDENTIFIER, accepted=ACCEPTED)

    assert str(error.value) == f"Invalid column {column!r}: it must be a string"


def test_check_sql_columns_describes_accepted_forms() -> None:
    with pytest.raises(dg.DagsterInvariantViolationError) as error:
        check_sql_columns(["a b"], pattern=PLAIN_IDENTIFIER, accepted=ACCEPTED)

    assert str(error.value) == f"Invalid column 'a b': a column must be {ACCEPTED}"


@pytest.mark.parametrize("field", ["schema", "table"])
def test_check_sql_identifier_rejects_non_string_names(field: str) -> None:
    with pytest.raises(dg.DagsterInvariantViolationError) as error:
        check_sql_identifier(1, field=field, pattern=PLAIN_IDENTIFIER)

    assert str(error.value) == f"Invalid {field} 1: it must be a string"


def test_check_sql_identifier_names_the_pattern_without_accepted_forms() -> None:
    with pytest.raises(dg.DagsterInvariantViolationError) as error:
        check_sql_identifier("a b", field="table", pattern=PLAIN_IDENTIFIER)

    assert str(error.value) == (
        r"Invalid table 'a b': it is written into SQL unquoted, so it must match [^\W\d]\w*"
    )
