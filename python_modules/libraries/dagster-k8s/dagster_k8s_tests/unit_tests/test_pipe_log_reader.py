import logging
import threading
from unittest import mock

import kubernetes
import pytest
from dagster_k8s.pipes import PipesK8sPodLogsMessageReader, _is_kube_timestamp, _process_log_stream


def _noop(*args, **kwargs):
    pass


LOG_LINES = [
    b'2025-04-09T18:30:45.741881210Z 2025-04-09 18:30:45 +0000 - dagster - DEBUG - run_etl_pipeline - fad927cf-0409-401b-9400-ffea6f709620 - 260 - enriched_data.concat_chunk_list - LOADED_INPUT - Loaded input "chunks" using input manager "io_manager", from output "result" of step "enriched_data.process_chunk[5]"',
    b"2025-04-09T18:30:45.741884005Z 2025-04-09 18:30:45 +0000 - dagster - DEBUG - run_etl_pipeline - fad927cf-0409-401b-9400-ffea6f709620 - enriched_data.concat_chunk_list - Loading file from: /opt/dagster/dagster_home/storage/fad927cf-0409-401b-9400-ffea6f709620/enriched_data.process_chunk[6]/result using PickledObjectFilesystemIOManager...",
    b"2025-04-09T18:30:47.741884005Z HELLO",
]


def flaky_log_stream():
    yield LOG_LINES[0]
    yield LOG_LINES[1]
    raise Exception(  # this will prevent the previous line from being fully processed too since it waits to detect a new line
        "transient network error"
    )


def working_log_stream():
    yield from LOG_LINES


def test_process_log_stream_handles_utf8_char_split_across_chunks():
    # The UTF-8 ellipsis character "…" is 3 bytes: e2 80 a6.
    # This simulates a k8s log stream chunk boundary splitting the character mid-sequence.
    def stream():
        yield b"2024-03-22T02:17:29.885548Z hello " + b"\xe2"
        yield b"\x80\xa6 world\n"

    items = list(_process_log_stream(stream()))

    assert len(items) == 1
    assert items[0].timestamp == "2024-03-22T02:17:29.885548Z"
    assert items[0].log == "hello \u2026 world"


def test_stream_retry_and_succeed():
    reader = PipesK8sPodLogsMessageReader()

    with mock.patch("dagster._core.pipes.utils.extract_message_or_forward_to_file") as mock_extract:
        mock_flaky_core_api = mock.MagicMock()
        mock_flaky_core_api.read_namespaced_pod_log.side_effect = [
            flaky_log_stream(),
            working_log_stream(),
        ]

        with reader.read_messages(handler=mock.MagicMock()):
            reader.consume_pod_logs(
                context=mock.MagicMock(),
                core_api=mock_flaky_core_api,
                pod_name="foo",
                namespace="bar",
            )

        assert mock_extract.call_count == 3
        assert mock_extract.call_args_list[0] == mock.call(
            handler=mock.ANY,
            log_line=LOG_LINES[0].decode("utf-8").split(" ", 1)[1],
            file=mock.ANY,
        )
        assert mock_extract.call_args_list[1] == mock.call(
            handler=mock.ANY,
            log_line=LOG_LINES[1].decode("utf-8").split(" ", 1)[1],
            file=mock.ANY,
        )
        assert mock_extract.call_args_list[2] == mock.call(
            handler=mock.ANY,
            log_line=LOG_LINES[2].decode("utf-8").split(" ", 1)[1],
            file=mock.ANY,
        )


def test_stream_retry_and_fail():
    reader = PipesK8sPodLogsMessageReader()

    with mock.patch("dagster._core.pipes.utils.extract_message_or_forward_to_file") as mock_extract:
        mock_flaky_core_api = mock.MagicMock()
        mock_flaky_core_api.read_namespaced_pod_log.side_effect = [
            flaky_log_stream() for i in range(6)
        ]

        with reader.read_messages(handler=mock.MagicMock()):
            with pytest.raises(Exception, match="transient network error"):
                reader.consume_pod_logs(
                    context=mock.MagicMock(),
                    core_api=mock_flaky_core_api,
                    pod_name="foo",
                    namespace="bar",
                )
        # only logged/processed the first line because lines are processed once the processor
        # realizes a new line has come in
        assert mock_extract.call_count == 1
        assert mock_extract.call_args_list[0] == mock.call(
            handler=mock.ANY,
            log_line=LOG_LINES[0].decode("utf-8").split(" ", 1)[1],
            file=mock.ANY,
        )


@pytest.mark.filterwarnings("ignore::dagster.PreviewWarning")
@pytest.mark.filterwarnings("ignore::dagster.BetaWarning")
def test_happy_path():
    # Given
    stop_it = threading.Event()
    reader = PipesK8sPodLogsMessageReader()
    mock_read = mock.MagicMock()
    mock_list = mock.MagicMock()

    generator = reader._extract_logs(  # noqa: SLF001
        pod_exit_event=stop_it,
        read_namespaced_pod_log=mock_read,
        list_namespaced_pod=mock_list,
        pod_name="foo",
        namespace="default",
        container="bar",
        sleeper=_noop,
        logger=logging.getLogger("test"),
    )
    # Get the first stream
    next(generator)
    stop_it.set()

    with pytest.raises(StopIteration):
        # No more streams created
        next(generator)

    mock_read.assert_called_once_with(
        since_seconds=3600,
        name="foo",
        namespace="default",
        container="bar",
        _preload_content=False,
        timestamps=True,
        follow=True,
    )


@pytest.mark.filterwarnings("ignore::dagster.PreviewWarning")
@pytest.mark.filterwarnings("ignore::dagster.BetaWarning")
def test_unhappy_path():
    # Given
    stop_it = threading.Event()
    reader = PipesK8sPodLogsMessageReader()
    mock_read = mock.MagicMock()
    mock_list = mock.MagicMock()

    generator = reader._extract_logs(  # noqa: SLF001
        pod_exit_event=stop_it,
        read_namespaced_pod_log=mock_read,
        list_namespaced_pod=mock_list,
        pod_name="foo",
        namespace="default",
        container="bar",
        sleeper=_noop,
        logger=logging.getLogger("test"),
    )
    # Get the first stream
    next(generator)
    next(generator)

    stop_it.set()

    with pytest.raises(StopIteration):
        # No more streams created
        next(generator)

    calls = [
        mock.call(
            since_seconds=3600,
            name="foo",
            namespace="default",
            container="bar",
            _preload_content=False,
            timestamps=True,
            follow=True,
        ),
        mock.call().stream(),
        mock.call(
            since_seconds=5,
            name="foo",
            namespace="default",
            container="bar",
            _preload_content=False,
            timestamps=True,
            follow=True,
        ),
        mock.call().stream(),
    ]

    mock_read.assert_has_calls(calls)


@pytest.mark.filterwarnings("ignore::dagster.PreviewWarning")
@pytest.mark.filterwarnings("ignore::dagster.BetaWarning")
def test_happy_path_startup_exception():
    # Given
    stop_it = threading.Event()
    reader = PipesK8sPodLogsMessageReader()
    mock_read = mock.MagicMock(
        side_effect=[kubernetes.client.ApiException("Foo"), mock.MagicMock(), mock.MagicMock()]
    )
    mock_list = mock.MagicMock()

    generator = reader._extract_logs(  # noqa: SLF001
        pod_exit_event=stop_it,
        read_namespaced_pod_log=mock_read,
        list_namespaced_pod=mock_list,
        pod_name="foo",
        namespace="default",
        container="bar",
        sleeper=_noop,
        logger=logging.getLogger("test"),
    )
    # Get the first stream
    next(generator)
    next(generator)

    stop_it.set()

    with pytest.raises(StopIteration):
        # No more streams created
        next(generator)

    calls = [
        mock.call(
            since_seconds=3600,
            name="foo",
            namespace="default",
            container="bar",
            _preload_content=False,
            timestamps=True,
            follow=True,
        ),
        mock.call(
            since_seconds=3600,
            name="foo",
            namespace="default",
            container="bar",
            _preload_content=False,
            timestamps=True,
            follow=True,
        ),
        mock.call(
            since_seconds=5,
            name="foo",
            namespace="default",
            container="bar",
            _preload_content=False,
            timestamps=True,
            follow=True,
        ),
    ]

    mock_read.assert_has_calls(calls)


def _log_response(*streams):
    """A read_namespaced_pod_log response whose .stream() returns the given streams in order."""
    response = mock.MagicMock()
    response.stream.side_effect = list(streams)
    return response


def _running_pod_list(container: str):
    """A pod list response whose container is still running, so _extract_logs keeps
    refreshing the stream."""
    from types import SimpleNamespace

    status = SimpleNamespace(name=container, state=SimpleNamespace(terminated=None))
    return SimpleNamespace(
        items=[
            SimpleNamespace(
                status=SimpleNamespace(
                    init_container_statuses=[],
                    container_statuses=[status],
                )
            )
        ]
    )


@pytest.mark.filterwarnings("ignore::dagster.PreviewWarning")
@pytest.mark.filterwarnings("ignore::dagster.BetaWarning")
def test_extract_logs_reconnects_after_stream_error():
    # Given a first stream that fails mid-consumption
    stop_it = threading.Event()
    reader = PipesK8sPodLogsMessageReader()
    mock_read = mock.MagicMock(
        side_effect=[_log_response(flaky_log_stream()), _log_response(working_log_stream())]
    )
    mock_list = mock.MagicMock(return_value=_running_pod_list("bar"))

    generator = reader._extract_logs(  # noqa: SLF001
        pod_exit_event=stop_it,
        read_namespaced_pod_log=mock_read,
        list_namespaced_pod=mock_list,
        pod_name="foo",
        namespace="default",
        container="bar",
        sleeper=_noop,
        logger=logging.getLogger("test"),
    )

    # The first stream raises mid-consumption; the error is recorded, not raised
    first_stream = next(generator)
    assert list(first_stream) == LOG_LINES[:2]

    # The generator reconnects with a buffer window instead of stopping
    second_stream = next(generator)
    assert list(second_stream) == LOG_LINES

    stop_it.set()
    with pytest.raises(StopIteration):
        next(generator)

    calls = [
        mock.call(
            since_seconds=3600,
            name="foo",
            namespace="default",
            container="bar",
            _preload_content=False,
            timestamps=True,
            follow=True,
        ),
        mock.call(
            since_seconds=5,
            name="foo",
            namespace="default",
            container="bar",
            _preload_content=False,
            timestamps=True,
            follow=True,
        ),
    ]

    mock_read.assert_has_calls(calls)


@pytest.mark.filterwarnings("ignore::dagster.PreviewWarning")
@pytest.mark.filterwarnings("ignore::dagster.BetaWarning")
def test_extract_logs_gives_up_after_retries_exhausted():
    # Given streams that always fail mid-consumption
    stop_it = threading.Event()
    reader = PipesK8sPodLogsMessageReader()
    mock_read = mock.MagicMock(side_effect=lambda **kwargs: _log_response(flaky_log_stream()))
    mock_list = mock.MagicMock(return_value=_running_pod_list("bar"))

    with mock.patch.dict("os.environ", {"DAGSTER_PIPES_K8S_CONSUME_POD_LOGS_RETRIES": "2"}):
        generator = reader._extract_logs(  # noqa: SLF001
            pod_exit_event=stop_it,
            read_namespaced_pod_log=mock_read,
            list_namespaced_pod=mock_list,
            pod_name="foo",
            namespace="default",
            container="bar",
            sleeper=_noop,
            logger=logging.getLogger("test"),
        )

        # Two reconnects after the initial failure, then the generator stops
        for _ in range(3):
            list(next(generator))
        with pytest.raises(StopIteration):
            next(generator)


@pytest.mark.filterwarnings("ignore::dagster.PreviewWarning")
@pytest.mark.filterwarnings("ignore::dagster.BetaWarning")
def test_merge_streams_recovers_from_stream_error():
    # A stream error during async log consumption must not kill the merge_streams
    # worker; it should reconnect and keep forwarding logs.
    from dagster._core.pipes.merge_streams import merge_streams

    stop_it = threading.Event()
    reader = PipesK8sPodLogsMessageReader()
    mock_read = mock.MagicMock(
        side_effect=[_log_response(flaky_log_stream()), _log_response(working_log_stream())]
    )
    mock_list = mock.MagicMock()  # empty container statuses -> stop after the second stream

    generator = reader._extract_logs(  # noqa: SLF001
        pod_exit_event=stop_it,
        read_namespaced_pod_log=mock_read,
        list_namespaced_pod=mock_list,
        pod_name="foo",
        namespace="default",
        container="bar",
        sleeper=_noop,
        logger=logging.getLogger("test"),
    )

    log_lines = []
    with merge_streams(
        streams={"foo:bar": generator},
        log_handler=log_lines.append,
        stream_processor=_process_log_stream,
        logger=logging.getLogger("test"),
    ):
        pass

    decoded = [line.decode("utf-8").split(" ", 1)[1] for line in LOG_LINES]
    for expected in decoded:
        assert any(expected in line for line in log_lines)


# Tests for Kube timestamp parsing necessary for proper log ordering
# Docker only logs RFC3339Nano timestamp: https://docs.docker.com/reference/cli/docker/container/logs/
# This is not necessarily true for other runtimes such as containerd, etc
# These tests only target RFC3339Nano timestamp as valid, though others may pass as well


def test_valid_timestamp_with_nanoseconds():
    timestamp = "2024-03-22T02:17:29.185548486Z"
    assert _is_kube_timestamp(timestamp) is True


def test_invalid_timestamp_without_fractional_seconds():
    # Invalid because no nanoseconds
    timestamp = "2024-03-22T02:17:29Z"
    assert _is_kube_timestamp(timestamp) is False


def test_invalid_timestamp_with_bad_date():
    # Invalid date (Feb 30 doesn't exist)
    timestamp = "2024-02-30T02:17:29Z"
    assert _is_kube_timestamp(timestamp) is False


def test_invalid_timestamp_without_z():
    timestamp = "2024-03-22T02:17:29"
    assert _is_kube_timestamp(timestamp) is False
