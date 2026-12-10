import tempfile
import time
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import dagster as dg
import dagster._check as check
import pytest
from dagster._core.definitions.assets.job.asset_job import IMPLICIT_ASSET_JOB_NAME
from dagster._core.definitions.external_run_status import ExternalRunState
from dagster._core.definitions.launch_handle import ExternalRunLaunchHandle
from dagster._core.remote_origin import RegisteredCodeLocationOrigin, RemoteRepositoryOrigin
from dagster._core.test_utils import environ
from dagster._grpc import impl
from dagster._grpc.types import (
    MAX_CONCURRENT_POLLS,
    MAX_POLL_ITEMS,
    ExternalRunPollResult,
    ExternalRunToPoll,
    PollError,
    PollErrorKind,
    PollExternalRunsArgs,
    PollExternalRunsResult,
)

from dagster_tests.api_tests.utils import get_code_location
from dagster_tests.execution_tests.misc_execution_tests.fake_external_run import (
    FakeConnection,
    external_id_for_key,
    register_external_run,
    set_poll_raises,
    set_state,
)
from dagster_tests.general_tests.grpc_tests.external_run_poll_repo import (
    RELEASE_SETUP_FILE,
    SETUP_STARTED_FILE,
    STATE_DIR_ENV_VAR,
)

ASSET_JOB = IMPLICIT_ASSET_JOB_NAME


@pytest.fixture
def state_dir() -> Iterator[str]:
    with tempfile.TemporaryDirectory() as d, environ({STATE_DIR_ENV_VAR: d}):
        yield d


def _handle(state_dir: str, name: str, key: str) -> ExternalRunLaunchHandle:
    external_id = external_id_for_key(key)
    register_external_run(state_dir, external_id)
    return ExternalRunLaunchHandle(
        engine_name=name,
        external_run_id=external_id,
        step_key=key.split(":")[1],
        retry_number=0,
        launched_at=0.0,
    )


def _poll(
    code_location, instance: dg.DagsterInstance, items, timeout: int = 2
) -> PollExternalRunsResult:
    args = PollExternalRunsArgs(
        repository_origin=code_location.get_repository("__repository__").get_remote_origin(),
        instance_ref=instance.get_ref(),
        items=items,
        timeout=timeout,
    )
    return dg.deserialize_value(
        code_location.client.poll_external_runs(args),
        PollExternalRunsResult,
    )


def _states(result: PollExternalRunsResult) -> list[ExternalRunState | None]:
    return [r.status.state if r.status else None for r in result.results]


def _errors(result: PollExternalRunsResult) -> list[tuple[PollErrorKind, str] | None]:
    return [(r.error.kind, r.error.message) if r.error else None for r in result.results]


def _error(result: ExternalRunPollResult) -> PollError:
    # an item that could not be polled has no status
    assert result.status is None
    return check.not_none(result.error)


def test_polls_each_handle_through_its_client(state_dir: str):
    running = _handle(state_dir, "fake", "run1:fast_asset")
    done = _handle(state_dir, "fake", "run2:fast_asset")
    set_state(state_dir, done.external_run_id, "COMPLETED")
    failed = _handle(state_dir, "fake", "run3:fast_asset")
    set_state(state_dir, failed.external_run_id, "FAILED", message="boom")

    with dg.instance_for_test() as instance:
        with get_code_location(
            dg.file_relative_path(__file__, "external_run_poll_repo.py"), "defs", "test", instance
        ) as code_location:
            result = _poll(
                code_location,
                instance,
                [
                    ExternalRunToPoll(handle=running, job_name=ASSET_JOB, resource_key="fake"),
                    ExternalRunToPoll(handle=done, job_name=ASSET_JOB, resource_key="fake"),
                    ExternalRunToPoll(handle=failed, job_name=ASSET_JOB, resource_key="fake"),
                ],
            )

    assert result.error is None
    assert _states(result) == [
        ExternalRunState.RUNNING,
        ExternalRunState.COMPLETED,
        ExternalRunState.FAILED,
    ]
    assert check.not_none(result.results[2].status).message == "boom"
    # Every engine answered, so nothing is reported as an error.
    assert _errors(result) == [None, None, None]


def test_slow_and_broken_clients_report_errors_without_failing_the_batch(state_dir: str):
    slow = _handle(state_dir, "slow", "run1:slow_asset")
    broken = _handle(state_dir, "broken", "run1:broken_asset")
    fast = _handle(state_dir, "fake", "run1:fast_asset")
    set_state(state_dir, fast.external_run_id, "COMPLETED")

    with dg.instance_for_test() as instance:
        with get_code_location(
            dg.file_relative_path(__file__, "external_run_poll_repo.py"), "defs", "test", instance
        ) as code_location:
            result = _poll(
                code_location,
                instance,
                [
                    ExternalRunToPoll(handle=slow, job_name=ASSET_JOB, resource_key="slow"),
                    ExternalRunToPoll(handle=broken, job_name=ASSET_JOB, resource_key="broken"),
                    ExternalRunToPoll(handle=fast, job_name=ASSET_JOB, resource_key="fake"),
                ],
                timeout=1,
            )

    assert result.error is None
    # The two that could not be polled have no status, only the reason.
    assert _states(result) == [None, None, ExternalRunState.COMPLETED]
    assert _errors(result) == [
        (PollErrorKind.TIMED_OUT, "poll did not return within 1s"),
        (PollErrorKind.POLL_FAILED, "poll raised RuntimeError: engine unreachable"),
        None,
    ]


def test_an_item_with_no_connection_is_reported_unavailable_and_the_rest_are_polled(
    state_dir: str,
):
    done = _handle(state_dir, "fake", "run1:fast_asset")
    set_state(state_dir, done.external_run_id, "COMPLETED")
    unknown_job = _handle(state_dir, "fake", "run2:fast_asset")
    not_a_connection = _handle(state_dir, "fake", "run3:fast_asset")
    with dg.instance_for_test() as instance:
        with get_code_location(
            dg.file_relative_path(__file__, "external_run_poll_repo.py"), "defs", "test", instance
        ) as code_location:
            result = _poll(
                code_location,
                instance,
                [
                    ExternalRunToPoll(handle=unknown_job, job_name="nope", resource_key="fake"),
                    ExternalRunToPoll(handle=done, job_name=ASSET_JOB, resource_key="fake"),
                    # a resource that provides no external-run connection
                    ExternalRunToPoll(
                        handle=not_a_connection, job_name=ASSET_JOB, resource_key="io_manager"
                    ),
                ],
            )
    assert result.error is None
    unknown, done_result, not_a_connection_result = result.results
    assert _error(unknown).kind == PollErrorKind.RESOURCE_UNAVAILABLE
    assert "nope" in _error(unknown).message
    assert check.not_none(done_result.status).state == ExternalRunState.COMPLETED
    assert done_result.error is None
    assert _error(not_a_connection_result).kind == PollErrorKind.RESOURCE_UNAVAILABLE
    assert _error(not_a_connection_result).message.startswith(
        "could not get a connection to poll with"
    )


def test_a_handle_whose_poll_is_still_running_is_not_polled_again(state_dir: str):
    slow = _handle(state_dir, "slow", "run1:slow_asset")
    items = [ExternalRunToPoll(handle=slow, job_name=ASSET_JOB, resource_key="slow")]
    with dg.instance_for_test() as instance:
        with get_code_location(
            dg.file_relative_path(__file__, "external_run_poll_repo.py"), "defs", "test", instance
        ) as code_location:
            first = _poll(code_location, instance, items, timeout=1)
            second = _poll(code_location, instance, items, timeout=1)

    assert _errors(first) == [(PollErrorKind.TIMED_OUT, "poll did not return within 1s")]
    assert _errors(second) == [
        (PollErrorKind.POLLER_BUSY, "an earlier poll of this handle is still running")
    ]
    assert _states(second) == [None]


def test_the_same_handle_twice_in_one_batch_is_polled_once(state_dir: str):
    # Two runs reattached to the same work send the same handle through the same resource.
    done = _handle(state_dir, "fake", "run1:fast_asset")
    set_state(state_dir, done.external_run_id, "COMPLETED")
    # a second poll would raise
    set_poll_raises(state_dir, True, after=1)
    item = ExternalRunToPoll(handle=done, job_name=ASSET_JOB, resource_key="flaky")
    with dg.instance_for_test() as instance:
        with get_code_location(
            dg.file_relative_path(__file__, "external_run_poll_repo.py"), "defs", "test", instance
        ) as code_location:
            result = _poll(code_location, instance, [item, item])

    assert _states(result) == [ExternalRunState.COMPLETED] * 2
    assert _errors(result) == [None, None]


def test_the_same_run_id_from_two_workspaces_is_polled_through_each(state_dir: str):
    # Two workspaces of one engine can each have a run with this id.
    handle = _handle(state_dir, "slow", "run1:slow_asset")
    items = [
        ExternalRunToPoll(handle=handle, job_name=ASSET_JOB, resource_key=resource_key)
        for resource_key in ("slow", "other_slow")
    ]
    with dg.instance_for_test() as instance:
        with get_code_location(
            dg.file_relative_path(__file__, "external_run_poll_repo.py"), "defs", "test", instance
        ) as code_location:
            result = _poll(code_location, instance, items, timeout=1)

    # Both were polled, rather than the second reported as already being polled.
    assert _errors(result) == [(PollErrorKind.TIMED_OUT, "poll did not return within 1s")] * 2


def test_concurrent_first_polls_create_one_pool(state_dir: str, monkeypatch: pytest.MonkeyPatch):
    created: list[ThreadPoolExecutor] = []

    class SlowToCreatePool(ThreadPoolExecutor):
        def __init__(self, *args, **kwargs):
            created.append(self)
            # long enough for a second caller to reach the pool while this one is created
            time.sleep(0.5)
            super().__init__(*args, **kwargs)

    monkeypatch.setattr(impl, "ThreadPoolExecutor", SlowToCreatePool)
    impl._poll_pool.cache_clear()  # noqa: SLF001
    handles = [_handle(state_dir, "fake", f"run{i}:fast_asset") for i in range(2)]
    try:
        with ThreadPoolExecutor(max_workers=2) as callers:
            submitted = [
                callers.submit(
                    impl._submit_poll,  # noqa: SLF001
                    FakeConnection(state_dir),
                    handle,
                    (ASSET_JOB, "fake", "{}", handle.engine_name, handle.external_run_id),
                )
                for handle in handles
            ]
            polls = [check.not_none(s.result()) for s in submitted]
        assert [poll.result().state for poll in polls] == [ExternalRunState.RUNNING] * 2
        assert len(created) == 1
    finally:
        for pool in created:
            pool.shutdown()
        impl._poll_pool.cache_clear()  # noqa: SLF001


def test_a_resource_whose_setup_has_not_returned_is_not_set_up_again(state_dir: str):
    # The first request holds a code-server thread until the setup returns; a second one reports
    # an error instead of starting another setup and holding a second thread.
    handle = _handle(state_dir, "fake", "run1:setup_waits_asset")
    items = [ExternalRunToPoll(handle=handle, job_name=ASSET_JOB, resource_key="setup_waits")]
    with dg.instance_for_test() as instance:
        with get_code_location(
            dg.file_relative_path(__file__, "external_run_poll_repo.py"), "defs", "test", instance
        ) as code_location:
            with ThreadPoolExecutor(max_workers=1) as pool:
                first = pool.submit(_poll, code_location, instance, items)
                started = Path(state_dir) / SETUP_STARTED_FILE
                deadline = time.monotonic() + 30
                while not started.exists() and time.monotonic() < deadline:
                    time.sleep(0.05)
                second = _poll(code_location, instance, items)
                (Path(state_dir) / RELEASE_SETUP_FILE).touch()
                first_result = first.result()

    [second_result] = second.results
    assert _error(second_result).kind == PollErrorKind.POLLER_BUSY
    assert "an earlier poll is still setting up resource 'setup_waits'" in (
        _error(second_result).message
    )
    # Once the setup returns, the first request polls as usual.
    assert _errors(first_result) == [None]
    assert _states(first_result) == [ExternalRunState.RUNNING]


def test_a_request_without_an_instance_ref_is_rejected(state_dir: str):
    handle = _handle(state_dir, "fake", "run1:fast_asset")
    with dg.instance_for_test() as instance:
        with get_code_location(
            dg.file_relative_path(__file__, "external_run_poll_repo.py"), "defs", "test", instance
        ) as code_location:
            args = PollExternalRunsArgs(
                repository_origin=code_location.get_repository(
                    "__repository__"
                ).get_remote_origin(),
                instance_ref=None,
                items=[ExternalRunToPoll(handle=handle, job_name=ASSET_JOB, resource_key="fake")],
            )
            result = dg.deserialize_value(
                code_location.client.poll_external_runs(args),
                PollExternalRunsResult,
            )
    assert result.results == []
    assert "requires an instance_ref" in check.not_none(result.error).message


def test_a_batch_over_the_item_cap_is_rejected(state_dir: str):
    handle = _handle(state_dir, "fake", "run1:fast_asset")
    items = [ExternalRunToPoll(handle=handle, job_name=ASSET_JOB, resource_key="fake")] * (
        MAX_POLL_ITEMS + 1
    )
    with dg.instance_for_test() as instance:
        with get_code_location(
            dg.file_relative_path(__file__, "external_run_poll_repo.py"), "defs", "test", instance
        ) as code_location:
            result = _poll(code_location, instance, items)
    assert result.results == []
    assert f"at most {MAX_POLL_ITEMS} items" in check.not_none(result.error).message


def test_more_hung_polls_than_workers_still_return_by_the_batch_deadline(state_dir: str):
    fast = _handle(state_dir, "fake", "run0:fast_asset")
    set_state(state_dir, fast.external_run_id, "COMPLETED")
    slow = [
        _handle(state_dir, "slow", f"run{i}:slow_asset") for i in range(MAX_CONCURRENT_POLLS + 4)
    ]
    items = [ExternalRunToPoll(handle=fast, job_name=ASSET_JOB, resource_key="fake")] + [
        ExternalRunToPoll(handle=h, job_name=ASSET_JOB, resource_key="slow") for h in slow
    ]
    with dg.instance_for_test() as instance:
        with get_code_location(
            dg.file_relative_path(__file__, "external_run_poll_repo.py"), "defs", "test", instance
        ) as code_location:
            start = time.monotonic()
            result = _poll(code_location, instance, items, timeout=1)
            elapsed = time.monotonic() - start
            # a poll that was queued and cancelled must free its handle for the next request; a
            # longer timeout, so the polls still hung from the first request do not count as stuck
            again = _poll(code_location, instance, items[-1:], timeout=3)

    assert result.error is None
    assert elapsed < 3, f"batch took {elapsed:.1f}s; expected about one timeout"
    fast_result, *slow_results = result.results
    assert check.not_none(fast_result.status).state == ExternalRunState.COMPLETED
    # the fast poll frees its worker almost at once, so a full set of slow polls gets to run
    running = [_error(r) for r in slow_results[:MAX_CONCURRENT_POLLS]]
    queued = [_error(r) for r in slow_results[MAX_CONCURRENT_POLLS:]]
    assert all(
        e.kind == PollErrorKind.TIMED_OUT and "did not return within 1s" in e.message
        for e in running
    )
    assert all(e.kind == PollErrorKind.POLLER_BUSY and "still queued" in e.message for e in queued)
    [again_result] = again.results
    assert again_result.error is None or "an earlier poll of this handle" not in (
        again_result.error.message
    )


def test_a_request_fails_as_a_whole_once_every_poll_thread_is_stuck(state_dir: str):
    slow = [_handle(state_dir, "slow", f"run{i}:slow_asset") for i in range(MAX_CONCURRENT_POLLS)]
    fast = _handle(state_dir, "fake", "runx:fast_asset")
    with dg.instance_for_test() as instance:
        with get_code_location(
            dg.file_relative_path(__file__, "external_run_poll_repo.py"), "defs", "test", instance
        ) as code_location:
            first = _poll(
                code_location,
                instance,
                [
                    ExternalRunToPoll(handle=h, job_name=ASSET_JOB, resource_key="slow")
                    for h in slow
                ],
                timeout=1,
            )
            # The slow polls take 5s, so they are now stuck past this request's 1s timeout.
            time.sleep(0.5)
            second = _poll(
                code_location,
                instance,
                [ExternalRunToPoll(handle=fast, job_name=ASSET_JOB, resource_key="fake")],
                timeout=1,
            )

    assert first.error is None
    assert second.results == []
    assert second.error is not None
    assert f"All {MAX_CONCURRENT_POLLS} poll threads on this code server are held" in (
        second.error.message
    )


@pytest.mark.parametrize("items", [0, 1, MAX_CONCURRENT_POLLS + 1, MAX_POLL_ITEMS])
def test_the_request_deadline_is_one_timeout_regardless_of_batch_size(items: int):
    handle = ExternalRunLaunchHandle(
        engine_name="fake", external_run_id="x", step_key="s", retry_number=0, launched_at=0.0
    )
    with dg.instance_for_test() as instance:
        args = PollExternalRunsArgs(
            repository_origin=RemoteRepositoryOrigin(
                RegisteredCodeLocationOrigin("loc"), "__repository__"
            ),
            instance_ref=instance.get_ref(),
            items=[ExternalRunToPoll(handle=handle, job_name=ASSET_JOB, resource_key="fake")]
            * items,
            timeout=30,
        )
    assert args.grpc_timeout == 30 + 30


def test_a_resource_bound_on_the_job_is_found_through_the_job(state_dir: str):
    # The op job binds its engine resource on the job, not at the top level.
    done = _handle(state_dir, "fake", "run1:engine_op")
    set_state(state_dir, done.external_run_id, "COMPLETED")
    unknown = _handle(state_dir, "fake", "run2:engine_op")
    with dg.instance_for_test() as instance:
        with get_code_location(
            dg.file_relative_path(__file__, "external_run_poll_repo.py"), "defs", "test", instance
        ) as code_location:
            result = _poll(
                code_location,
                instance,
                [ExternalRunToPoll(handle=done, job_name="engine_job", resource_key="job_engine")],
            )
            missing = _poll(
                code_location,
                instance,
                [ExternalRunToPoll(handle=unknown, job_name="engine_job", resource_key="nobody")],
            )
    assert result.error is None
    assert _states(result) == [ExternalRunState.COMPLETED]
    [missing_result] = missing.results
    assert _error(missing_result).kind == PollErrorKind.RESOURCE_UNAVAILABLE
    assert "Job engine_job has no resource 'nobody'" in _error(missing_result).message


def test_a_resource_bound_on_the_asset_is_found_through_the_job(state_dir: str):
    done = _handle(state_dir, "fake", "run1:asset_bound_engine")
    set_state(state_dir, done.external_run_id, "COMPLETED")
    with dg.instance_for_test() as instance:
        with get_code_location(
            dg.file_relative_path(__file__, "external_run_poll_repo.py"), "defs", "test", instance
        ) as code_location:
            result = _poll(
                code_location,
                instance,
                [ExternalRunToPoll(handle=done, job_name=ASSET_JOB, resource_key="asset_engine")],
            )
    assert result.error is None
    assert _states(result) == [ExternalRunState.COMPLETED]
    assert _errors(result) == [None]


def test_a_resource_configured_at_launch_is_built_with_the_runs_config(state_dir: str):
    done = _handle(state_dir, "fake", "run1:fast_asset")
    set_state(state_dir, done.external_run_id, "COMPLETED")
    no_config = _handle(state_dir, "fake", "run2:fast_asset")
    with dg.instance_for_test() as instance:
        with get_code_location(
            dg.file_relative_path(__file__, "external_run_poll_repo.py"), "defs", "test", instance
        ) as code_location:
            result = _poll(
                code_location,
                instance,
                [
                    ExternalRunToPoll(
                        handle=done,
                        job_name=ASSET_JOB,
                        resource_key="launch_configured",
                        resources_config={
                            "launch_configured": {"config": {"state_dir": state_dir}}
                        },
                    ),
                    ExternalRunToPoll(
                        handle=no_config, job_name=ASSET_JOB, resource_key="launch_configured"
                    ),
                ],
            )
    assert result.error is None
    done_result, no_config_result = result.results
    assert check.not_none(done_result.status).state == ExternalRunState.COMPLETED
    assert done_result.error is None
    assert _error(no_config_result).kind == PollErrorKind.RESOURCE_UNAVAILABLE
    assert _error(no_config_result).message.startswith("could not get a connection to poll with")
