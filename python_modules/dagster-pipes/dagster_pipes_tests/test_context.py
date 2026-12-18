from collections.abc import Iterator
from contextlib import contextmanager
from typing import cast
from unittest.mock import MagicMock

import pytest
from dagster_pipes import (
    PIPES_PROTOCOL_VERSION,
    PIPES_PROTOCOL_VERSION_FIELD,
    DagsterPipesError,
    DagsterPipesWarning,
    PipesContext,
    PipesContextData,
    PipesContextLoader,
    PipesDataProvenance,
    PipesMessage,
    PipesParams,
    PipesPartitionKeyRange,
    PipesTimeWindow,
    open_dagster_pipes,
    to_asset_key_path,
)

TEST_PIPES_CONTEXT_DEFAULTS = PipesContextData(
    asset_keys=None,
    code_version_by_asset_key=None,
    provenance_by_asset_key=None,
    partition_key=None,
    partition_key_range=None,
    partition_time_window=None,
    job_name="foo_job",
    run_id="123",
    retry_number=1,
    extras={},
)


class _DirectContextLoader(PipesContextLoader):
    def __init__(self, context_data: PipesContextData):
        self._context_data = context_data

    @contextmanager
    def load_context(self, params: PipesParams) -> Iterator[PipesContextData]:
        yield self._context_data


def _make_external_execution_context(**kwargs):
    context_data = cast("PipesContextData", {**TEST_PIPES_CONTEXT_DEFAULTS, **kwargs})
    return PipesContext(
        params_loader=MagicMock(),
        context_loader=_DirectContextLoader(context_data),
        message_writer=MagicMock(),
    )


def _assert_undefined(context, key) -> None:
    with pytest.raises(DagsterPipesError, match=f"`{key}` is undefined"):
        getattr(context, key)


def _assert_unknown_asset_key(context, method, *args, **kwargs) -> None:
    with pytest.raises(DagsterPipesError, match="Invalid asset key"):
        getattr(context, method)(*args, **kwargs)


def _assert_undefined_asset_key(context, method, *args, **kwargs) -> None:
    with pytest.raises(
        DagsterPipesError, match=f"Calling `{method}` without passing an asset key is undefined"
    ):
        getattr(context, method)(*args, **kwargs)


def test_to_asset_key_path():
    assert to_asset_key_path("foo") == ["foo"]
    assert to_asset_key_path("foo/bar") == ["foo", "bar"]
    assert to_asset_key_path(r"foo\/bar") == ["foo/bar"]
    assert to_asset_key_path("foo/bar/baz") == ["foo", "bar", "baz"]
    assert to_asset_key_path(r"foo\/bar\/baz") == ["foo/bar/baz"]
    assert to_asset_key_path(r"foo\/bar/baz") == ["foo/bar", "baz"]
    assert to_asset_key_path(r"foo/bar\/baz") == ["foo", "bar/baz"]
    # Escaped backslash decodes to a single backslash
    assert to_asset_key_path(r"foo\\bar") == [r"foo\bar"]
    # \\ is an escaped backslash; the following / is a separator
    assert to_asset_key_path(r"foo\\/bar") == ["foo\\", "bar"]


def test_no_asset_context():
    context = _make_external_execution_context()

    assert not context.is_asset_step
    _assert_undefined(context, "asset_key")
    _assert_undefined(context, "asset_keys")
    _assert_undefined(context, "code_version")
    _assert_undefined(context, "code_version_by_asset_key")
    _assert_undefined(context, "provenance")
    _assert_undefined(context, "provenance_by_asset_key")


def test_single_asset_context():
    foo_provenance = PipesDataProvenance(
        code_version="alpha", input_data_versions={"bar": "baz"}, is_user_provided=False
    )

    context = _make_external_execution_context(
        asset_keys=["foo"],
        code_version_by_asset_key={"foo": "beta"},
        provenance_by_asset_key={"foo": foo_provenance},
    )

    assert context.is_asset_step
    assert context.asset_key == "foo"
    assert context.asset_keys == ["foo"]
    assert context.code_version == "beta"
    assert context.code_version_by_asset_key == {"foo": "beta"}
    assert context.provenance == foo_provenance
    assert context.provenance_by_asset_key == {"foo": foo_provenance}
    context.report_asset_materialization(
        metadata={
            "bar": "boo",
            "baz": {"raw_value": 2, "type": "int"},
        },
        data_version="bar",
    )

    _assert_unknown_asset_key(context, "report_asset_materialization", asset_key="fake")
    context.report_asset_check(
        "foo_check",
        True,
        metadata={
            "meta_1": 1,
            "meta_2": {"raw_value": "foo", "type": "text"},
        },
    )

    _assert_unknown_asset_key(context, "report_asset_check", "foo_check", True, asset_key="fake")


def test_multi_asset_context():
    foo_provenance = PipesDataProvenance(
        code_version="alpha", input_data_versions={"bar": "baz"}, is_user_provided=False
    )
    bar_provenance = None

    context = _make_external_execution_context(
        asset_keys=["foo", "bar"],
        code_version_by_asset_key={"foo": "beta", "bar": "gamma"},
        provenance_by_asset_key={
            "foo": foo_provenance,
            "bar": bar_provenance,
        },
    )

    assert context.is_asset_step
    _assert_undefined(context, "asset_key")
    assert context.asset_keys == ["foo", "bar"]
    _assert_undefined(context, "code_version")
    assert context.code_version_by_asset_key == {"foo": "beta", "bar": "gamma"}
    _assert_undefined(context, "provenance")
    assert context.provenance_by_asset_key == {"foo": foo_provenance, "bar": bar_provenance}

    _assert_undefined_asset_key(context, "report_asset_materialization", "bar")
    _assert_unknown_asset_key(context, "report_asset_materialization", "bar", asset_key="fake")
    _assert_undefined_asset_key(context, "report_asset_check", "foo_check", True)
    _assert_unknown_asset_key(context, "report_asset_check", "foo_check", True, asset_key="fake")


def test_no_partition_context():
    context = _make_external_execution_context()

    assert not context.is_partition_step
    _assert_undefined(context, "partition_key")
    _assert_undefined(context, "partition_key_range")
    _assert_undefined(context, "partition_time_window")


def test_single_partition_context():
    partition_key_range = PipesPartitionKeyRange(start="foo", end="foo")

    context = _make_external_execution_context(
        partition_key="foo",
        partition_key_range=partition_key_range,
        partition_time_window=None,
    )

    assert context.is_partition_step
    assert context.partition_key == "foo"
    assert context.partition_key_range == partition_key_range
    assert context.partition_time_window is None


def test_multiple_partition_context():
    partition_key_range = PipesPartitionKeyRange(start="2023-01-01", end="2023-01-02")
    time_window = PipesTimeWindow(start="2023-01-01", end="2023-01-02")

    context = _make_external_execution_context(
        partition_key=None,
        partition_key_range=partition_key_range,
        partition_time_window=time_window,
    )

    assert context.is_partition_step
    _assert_undefined(context, "partition_key")
    assert context.partition_key_range == partition_key_range
    assert context.partition_time_window == time_window


def test_extras_context():
    context = _make_external_execution_context(extras={"foo": "bar"})

    assert context.get_extra("foo") == "bar"
    with pytest.raises(DagsterPipesError, match="Extra `bar` is undefined"):
        context.get_extra("bar")


def test_report_twice_materialized():
    context = _make_external_execution_context(asset_keys=["foo"])
    with pytest.raises(DagsterPipesError, match="already been materialized"):
        context.report_asset_materialization(asset_key="foo")
        context.report_asset_materialization(asset_key="foo")


def _make_pipes_message(method, params):
    return PipesMessage(
        {
            PIPES_PROTOCOL_VERSION_FIELD: PIPES_PROTOCOL_VERSION,
            "method": method,
            "params": params,
        }
    )


def test_log():
    context = _make_external_execution_context(asset_keys=["foo"])
    context.log.critical("foo")
    context._message_channel.write_message.assert_called_with(  # noqa: SLF001
        _make_pipes_message(method="log", params={"level": "CRITICAL", "message": "foo"})
    )
    context.log.error("foo")
    context._message_channel.write_message.assert_called_with(  # noqa: SLF001
        _make_pipes_message(method="log", params={"level": "ERROR", "message": "foo"})
    )
    context.log.warning("foo")
    context._message_channel.write_message.assert_called_with(  # noqa: SLF001
        _make_pipes_message(method="log", params={"level": "WARNING", "message": "foo"})
    )
    context.log.info("foo")
    context._message_channel.write_message.assert_called_with(  # noqa: SLF001
        _make_pipes_message(method="log", params={"level": "INFO", "message": "foo"})
    )
    context.log.debug("foo")
    context._message_channel.write_message.assert_called_with(  # noqa: SLF001
        _make_pipes_message(method="log", params={"level": "DEBUG", "message": "foo"})
    )


def test_message_after_close():
    context = _make_external_execution_context(asset_keys=["foo"])
    context.close()
    with pytest.raises(
        DagsterPipesError, match="Cannot send message after pipes context is closed"
    ):
        context.log.info("foo")


def test_multiple_close():
    context = _make_external_execution_context(asset_keys=["foo"])
    # `close` is idempotent, multiple calls should not raise an error
    context.close()
    context.close()


def test_open_dagster_pipes_reopens_after_close() -> None:
    def _make_params_loader(is_pipes: bool = True) -> MagicMock:
        loader = MagicMock()
        loader.is_dagster_pipes_process.return_value = is_pipes
        return loader

    try:
        ctx_data_1 = cast("PipesContextData", {**TEST_PIPES_CONTEXT_DEFAULTS, "run_id": "run-1"})
        writer_1 = MagicMock()
        with open_dagster_pipes(
            params_loader=_make_params_loader(),
            context_loader=_DirectContextLoader(ctx_data_1),
            message_writer=writer_1,
        ) as ctx_1:
            assert PipesContext.is_initialized()
            assert PipesContext.get() is ctx_1
            assert open_dagster_pipes() is ctx_1
            assert ctx_1.run_id == "run-1"
            ctx_1.log.info("first invocation")

        assert ctx_1.is_closed
        assert not PipesContext.is_initialized()

        ctx_data_2 = cast("PipesContextData", {**TEST_PIPES_CONTEXT_DEFAULTS, "run_id": "run-2"})
        writer_2 = MagicMock()
        with open_dagster_pipes(
            params_loader=_make_params_loader(),
            context_loader=_DirectContextLoader(ctx_data_2),
            message_writer=writer_2,
        ) as ctx_2:
            assert ctx_2 is not ctx_1
            assert not ctx_2.is_closed
            assert PipesContext.get() is ctx_2
            assert ctx_2.run_id == "run-2"
            ctx_2.log.info("second invocation")

        assert ctx_2.is_closed
        assert not PipesContext.is_initialized()
        writer_2.open.return_value.__enter__.return_value.write_message.assert_any_call(
            _make_pipes_message(
                method="log", params={"level": "INFO", "message": "second invocation"}
            )
        )
    finally:
        PipesContext._instance = None  # noqa: SLF001


def test_open_dagster_pipes_reopens_after_close_error() -> None:
    pipes_loader = MagicMock()
    pipes_loader.is_dagster_pipes_process.return_value = True

    writer_1 = MagicMock()
    channel_1 = writer_1.open.return_value.__enter__.return_value

    def _fail_on_closed(msg: PipesMessage) -> None:
        if msg["method"] == "closed":
            raise OSError("failed to flush closed message")

    channel_1.write_message.side_effect = _fail_on_closed

    try:
        ctx_data_1 = cast("PipesContextData", {**TEST_PIPES_CONTEXT_DEFAULTS, "run_id": "run-1"})
        with pytest.raises(OSError, match="failed to flush closed message"):
            with open_dagster_pipes(
                params_loader=pipes_loader,
                context_loader=_DirectContextLoader(ctx_data_1),
                message_writer=writer_1,
            ) as ctx_1:
                assert PipesContext.get() is ctx_1

        assert ctx_1.is_closed
        assert not PipesContext.is_initialized()

        ctx_data_2 = cast("PipesContextData", {**TEST_PIPES_CONTEXT_DEFAULTS, "run_id": "run-2"})
        with open_dagster_pipes(
            params_loader=pipes_loader,
            context_loader=_DirectContextLoader(ctx_data_2),
            message_writer=MagicMock(),
        ) as ctx_2:
            assert ctx_2 is not ctx_1
            assert ctx_2.run_id == "run-2"
            ctx_2.log.info("recovered invocation")
    finally:
        PipesContext._instance = None  # noqa: SLF001


def test_open_dagster_pipes_reopens_after_non_pipes_mock_exit() -> None:
    non_pipes_loader = MagicMock()
    non_pipes_loader.is_dagster_pipes_process.return_value = False

    pipes_loader = MagicMock()
    pipes_loader.is_dagster_pipes_process.return_value = True

    try:
        with pytest.warns(
            DagsterPipesWarning,
            match="not launched by a Dagster orchestration process",
        ):
            with open_dagster_pipes(params_loader=non_pipes_loader) as mock_ctx:
                assert PipesContext.is_initialized()
                assert PipesContext.get() is mock_ctx
                mock_ctx.log.info("ignored")

        assert not PipesContext.is_initialized()

        # Exceptions inside a non-pipes `with` block must propagate and still clear the singleton
        with pytest.warns(
            DagsterPipesWarning,
            match="not launched by a Dagster orchestration process",
        ):
            with pytest.raises(RuntimeError, match="boom"):
                with open_dagster_pipes(params_loader=non_pipes_loader):
                    raise RuntimeError("boom")

        assert not PipesContext.is_initialized()

        ctx_data = cast("PipesContextData", {**TEST_PIPES_CONTEXT_DEFAULTS, "run_id": "run-real"})
        writer = MagicMock()
        with open_dagster_pipes(
            params_loader=pipes_loader,
            context_loader=_DirectContextLoader(ctx_data),
            message_writer=writer,
        ) as real_ctx:
            assert isinstance(real_ctx, PipesContext)
            assert real_ctx.run_id == "run-real"
            real_ctx.log.info("real invocation")

        assert real_ctx.is_closed
        assert not PipesContext.is_initialized()
    finally:
        PipesContext._instance = None  # noqa: SLF001


def test_close_non_singleton_does_not_clear_active_singleton() -> None:
    pipes_loader = MagicMock()
    pipes_loader.is_dagster_pipes_process.return_value = True
    standalone = _make_external_execution_context(run_id="standalone")

    try:
        with open_dagster_pipes(
            params_loader=pipes_loader,
            context_loader=_DirectContextLoader(TEST_PIPES_CONTEXT_DEFAULTS),
            message_writer=MagicMock(),
        ) as active_ctx:
            standalone.close()
            assert PipesContext.is_initialized()
            assert PipesContext.get() is active_ctx
    finally:
        PipesContext._instance = None  # noqa: SLF001


def test_open_dagster_pipes_replaces_manually_set_closed_singleton() -> None:
    pipes_loader = MagicMock()
    pipes_loader.is_dagster_pipes_process.return_value = True
    closed_ctx = _make_external_execution_context(run_id="old")
    closed_ctx.close()

    try:
        PipesContext.set(closed_ctx)
        ctx_data = cast("PipesContextData", {**TEST_PIPES_CONTEXT_DEFAULTS, "run_id": "fresh"})
        with open_dagster_pipes(
            params_loader=pipes_loader,
            context_loader=_DirectContextLoader(ctx_data),
            message_writer=MagicMock(),
        ) as fresh_ctx:
            assert fresh_ctx is not closed_ctx
            assert not fresh_ctx.is_closed
            assert fresh_ctx.run_id == "fresh"
    finally:
        PipesContext._instance = None  # noqa: SLF001
