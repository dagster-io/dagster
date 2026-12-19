import json
import math
import subprocess
import sys
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest
from dagster_dbt import DagsterDbtTranslator, DbtCliResource, DbtProject
from dagster_dbt.core.dbt_cli_invocation import DbtCliInvocation
from dagster_dbt.dbt_manifest import loads_json, read_manifest_path
from dagster_dbt.utils import _select_unique_ids_from_cli
from packaging import version

from dagster_dbt_tests.dbt_projects import test_jaffle_shop_path


def _invocation_printing(lines: list[str], target_path: Path) -> DbtCliInvocation:
    """An invocation whose process writes ``lines`` to stdout, standing in for the dbt CLI."""
    process = subprocess.Popen(
        [sys.executable, "-c", "import sys; sys.stdout.write(sys.argv[1])", "\n".join(lines)],
        stdout=subprocess.PIPE,
    )
    return DbtCliInvocation(
        process=process,
        manifest={},
        dagster_dbt_translator=DagsterDbtTranslator(),
        project_dir=target_path,
        target_path=target_path,
        raise_on_error=False,
        cli_version=version.Version("1.10.0"),
    )


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ('{"info": {"level": "info", "msg": "hi"}}', {"info": {"level": "info", "msg": "hi"}}),
        ("Running with dbt=1.10.0", "Running with dbt=1.10.0"),
        (
            '{"info": {"level": "info", "msg": "hi"}, "x": NaN}',
            '{"info": {"level": "info", "msg": "hi"}, "x": NaN}',
        ),
        (
            '{"info": {"level": "info", "msg": "hi"}, "x": -Infinity}',
            '{"info": {"level": "info", "msg": "hi"}, "x": -Infinity}',
        ),
    ],
)
def test_stream_stdout_yields_strict_json_as_events(tmp_path: Path, line: str, expected: Any):
    invocation = _invocation_printing([line], tmp_path)

    assert list(invocation._stream_stdout()) == [expected]  # noqa: SLF001


def _test_result_line(level: str, status: str) -> str:
    return json.dumps(
        {
            "info": {"name": "LogTestResult", "level": level, "msg": f"{status} my_test"},
            "data": {"status": status},
        }
    )


@pytest.mark.parametrize(
    ("line", "error_messages"),
    [
        # dbt Core logs a failed test at error level, the dbt Fusion engine at info.
        (_test_result_line("error", "fail"), ["fail my_test"]),
        (_test_result_line("info", "fail"), ["fail my_test"]),
        (_test_result_line("info", "pass"), []),
        (_test_result_line("warn", "warn"), []),
    ],
)
def test_stream_stdout_collects_failed_test_results_as_errors(
    tmp_path: Path, line: str, error_messages: list[str]
):
    invocation = _invocation_printing([line], tmp_path)

    assert list(invocation._stream_stdout()) == [json.loads(line)]  # noqa: SLF001
    assert invocation._error_messages == error_messages  # noqa: SLF001


def _jinja_log_line(msg: str) -> str:
    return json.dumps(
        {
            "info": {"name": "JinjaLogInfo", "level": "info", "msg": msg},
            "data": {"node_info": {"unique_id": "model.test.a"}},
        }
    )


@pytest.mark.parametrize(
    ("msg", "yielded_messages"),
    [
        ('{"columns": {}}', []),
        ("a plain log line", ["a plain log line"]),
        ('{"columns": NaN}', ['{"columns": NaN}']),
    ],
)
def test_stream_raw_events_keeps_only_json_jinja_logs_as_metadata(
    tmp_path: Path, msg: str, yielded_messages: list[str]
):
    invocation = _invocation_printing([_jinja_log_line(msg)], tmp_path)

    assert [str(event) for event in invocation.stream_raw_events()] == yielded_messages


def _read_artifact(tmp_path: Path, content: str) -> Any:
    (tmp_path / "run_results.json").write_text(content)
    return _invocation_printing([], tmp_path).get_artifact("run_results.json")


def _read_manifest(tmp_path: Path, content: str) -> Any:
    manifest_path = tmp_path / "manifest.json"
    manifest_path.write_text(content)
    return read_manifest_path(manifest_path)


@pytest.mark.parametrize("read", [_read_artifact, _read_manifest])
@pytest.mark.parametrize(
    "content",
    ['{"x": NaN}', '{"x": Infinity}', '{"x": -Infinity}', '{"x": 1,', "", "\n\n{oops}"],
)
def test_json_reads_raise_json_decode_error(
    tmp_path: Path, read: Callable[[Path, str], Any], content: str
):
    with pytest.raises(json.JSONDecodeError):
        read(tmp_path, content)


def _stdlib_error(content: str) -> json.JSONDecodeError:
    with pytest.raises(json.JSONDecodeError) as exc_info:
        json.loads(content)
    return exc_info.value


@pytest.mark.parametrize("encode", [False, True])
@pytest.mark.parametrize(
    "content",
    [
        '{"ab": 1,]',
        '{"éé": 1,]',
        '["é", "😀" x]',
        '{"a": 1,\n "éé": 2,]',
        '[\n"ü",\n"日本", @]',
    ],
)
def test_loads_json_reports_error_location_in_characters(content: str, encode: bool):
    expected = _stdlib_error(content)

    with pytest.raises(json.JSONDecodeError) as exc_info:
        loads_json(content.encode() if encode else content)

    error = exc_info.value
    assert (error.lineno, error.colno, error.pos) == (expected.lineno, expected.colno, expected.pos)


@pytest.mark.parametrize("read", [_read_artifact, _read_manifest])
def test_json_reads_parse_overflowing_numbers_as_infinity(
    tmp_path: Path, read: Callable[[Path, str], Any]
):
    assert read(tmp_path, '{"x": 1e400}') == {"x": math.inf}


def test_select_unique_ids_from_cli_skips_null_and_unparseable_messages(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
):
    lines = [
        '{"info": {"level": "info", "msg": "Running with dbt=1.10.0"}}',
        '{"info": {"level": "info", "msg": null}}',
        '{"info": {"level": "info", "msg": "{\\"unique_id\\": NaN}"}}',
        '{"info": {"level": "info", "msg": "{\\"unique_id\\": \\"model.test.a\\"}"}}',
    ]
    monkeypatch.setattr(
        DbtCliResource, "cli", lambda self, args, **kwargs: _invocation_printing(lines, tmp_path)
    )

    assert _select_unique_ids_from_cli(
        select="model.test.a", exclude="", selector="", project=DbtProject(test_jaffle_shop_path)
    ) == {"model.test.a"}
