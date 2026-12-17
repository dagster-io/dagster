import tempfile
import time
from collections.abc import Iterator
from concurrent.futures import FIRST_COMPLETED, Future, ThreadPoolExecutor, wait
from pathlib import Path

import dagster as dg
import dagster._check as check
import pytest
from dagster._core.definitions.assets.job.asset_job import IMPLICIT_ASSET_JOB_NAME
from dagster._core.definitions.external_run_status import ExternalRunState, ExternalRunStatus
from dagster._core.definitions.launch_handle import ExternalRunLaunchHandle
from dagster._core.remote_origin import RegisteredCodeLocationOrigin, RemoteRepositoryOrigin
from dagster._core.test_utils import environ
from dagster._grpc import impl
from dagster._grpc.types import (
    CANCEL_START_WAIT_SECONDS,
    MAX_CONCURRENT_CANCELS,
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
    list_external_runs,
    register_external_run,
    set_poll_raises,
    set_state,
)
from dagster_tests.general_tests.grpc_tests.external_run_poll_repo import (
    RELEASE_SETUP_FILE,
    SETUP_STARTED_FILE,
    SETUPS_FILE,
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
    code_location, instance: dg.DagsterInstance, items, timeout: int = 2, cancel: bool = False
) -> PollExternalRunsResult:
    args = PollExternalRunsArgs(
        repository_origin=code_location.get_repository("__repository__").get_remote_origin(),
        instance_ref=instance.get_ref(),
        items=items,
        timeout=timeout,
        cancel=cancel,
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


def test_a_cancel_request_cancels_each_handle_through_its_client(state_dir: str):
    running = _handle(state_dir, "fake", "run1:fast_asset")
    broken = _handle(state_dir, "broken", "run1:broken_asset")
    answers = _handle(state_dir, "fake", "run2:fast_asset")
    items = [
        ExternalRunToPoll(handle=running, job_name=ASSET_JOB, resource_key="fake"),
        ExternalRunToPoll(handle=broken, job_name=ASSET_JOB, resource_key="broken"),
        # a cancel that returns the engine's response still succeeded
        ExternalRunToPoll(handle=answers, job_name=ASSET_JOB, resource_key="answers"),
    ]

    with dg.instance_for_test() as instance:
        with get_code_location(
            dg.file_relative_path(__file__, "external_run_poll_repo.py"), "defs", "test", instance
        ) as code_location:
            polled = _poll(code_location, instance, items[:1])
            cancelled = _poll(code_location, instance, items, cancel=True)

    # Only a request that asked to cancel says it did, so the agent can tell an older code
    # server, which polls instead, from one that cancelled.
    assert polled.cancelled is False
    assert cancelled.error is None and cancelled.cancelled is True
    assert _errors(cancelled) == [
        None,
        (PollErrorKind.POLL_FAILED, "cancel raised RuntimeError: engine unreachable"),
        None,
    ]
    assert cancelled.results[0].status is None
    assert cancelled.results[2].status is None
    # The fake engine records a cancel as a failure.
    states = list_external_runs(state_dir)
    assert states[running.external_run_id]["state"] == "FAILED"
    assert states[answers.external_run_id]["state"] == "FAILED"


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
                    cancel=False,
                    timeout=5,
                )
                for handle in handles
            ]
            polls = [check.not_none(s.result()) for s in submitted]
        assert [check.not_none(poll.result()).state for poll in polls] == [
            ExternalRunState.RUNNING
        ] * 2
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
    assert "an earlier request is still setting up resource 'setup_waits'" in (
        _error(second_result).message
    )
    # Once the setup returns, the first request polls as usual.
    assert _errors(first_result) == [None]
    assert _states(first_result) == [ExternalRunState.RUNNING]


def test_a_cancel_sets_up_its_own_resource_while_a_poll_is_setting_it_up(state_dir: str):
    # The host sends a cancel once, so a cancel is not refused like a second poll.
    handle = _handle(state_dir, "fake", "run1:setup_waits_asset")
    items = [ExternalRunToPoll(handle=handle, job_name=ASSET_JOB, resource_key="setup_waits")]
    started = Path(state_dir) / SETUP_STARTED_FILE

    def wait_for_setup() -> None:
        deadline = time.monotonic() + 30
        while not started.exists() and time.monotonic() < deadline:
            time.sleep(0.05)
        assert started.exists()

    with dg.instance_for_test() as instance:
        with get_code_location(
            dg.file_relative_path(__file__, "external_run_poll_repo.py"), "defs", "test", instance
        ) as code_location:
            with ThreadPoolExecutor(max_workers=2) as pool:
                poll = pool.submit(_poll, code_location, instance, items)
                wait_for_setup()
                started.unlink()
                cancel = pool.submit(_poll, code_location, instance, items, cancel=True)
                # The cancel's own setup starts while the poll's is still held.
                wait_for_setup()
                (Path(state_dir) / RELEASE_SETUP_FILE).touch()
                poll_result, cancel_result = poll.result(), cancel.result()

    assert _errors(poll_result) == [None]
    assert _errors(cancel_result) == [None]
    assert cancel_result.cancelled


def test_cancels_set_up_a_resource_that_hangs_only_a_few_at_once(state_dir: str):
    # Each cancel waits for a setup slot rather than fail on another request's setup, but setups
    # that do not return hold only a few code server threads; the rest say why they gave up. Each
    # cancel is for its own run's external run, as when a backfill's runs are canceled together.
    count = impl._MAX_CANCEL_SETUPS + 1  # noqa: SLF001
    requests = [
        [
            ExternalRunToPoll(
                handle=_handle(state_dir, "fake", f"run{i}:setup_waits_asset"),
                job_name=ASSET_JOB,
                resource_key="setup_waits",
            )
        ]
        for i in range(count)
    ]
    setups = Path(state_dir) / SETUPS_FILE

    def started() -> int:
        return len(setups.read_text().splitlines()) if setups.exists() else 0

    with dg.instance_for_test() as instance:
        with get_code_location(
            dg.file_relative_path(__file__, "external_run_poll_repo.py"), "defs", "test", instance
        ) as code_location:
            with ThreadPoolExecutor(max_workers=count) as pool:
                cancels = [
                    pool.submit(_poll, code_location, instance, items, 1, True)
                    for items in requests
                ]
                deadline = time.monotonic() + 30
                while started() < impl._MAX_CANCEL_SETUPS and time.monotonic() < deadline:  # noqa: SLF001
                    time.sleep(0.05)
                # The cancel with no slot gives up after its one-second wait; the others hang.
                wait(cancels, timeout=30, return_when=FIRST_COMPLETED)
                started_while_held = started()
                (Path(state_dir) / RELEASE_SETUP_FILE).touch()
                results = [cancel.result() for cancel in cancels]

    assert started_while_held == impl._MAX_CANCEL_SETUPS  # noqa: SLF001
    refused = [_errors(result) for result in results if _errors(result) != [None]]
    assert len(refused) == 1
    [[error]] = refused
    assert error is not None
    kind, message = error
    assert kind == PollErrorKind.POLLER_BUSY
    assert "earlier requests are still setting up resource 'setup_waits'" in message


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
            # A poll that was queued and cancelled must free its handle for the next request. The
            # request is refused while the polls hung past the first request's limit hold every
            # thread, so it is sent again until they have returned.
            deadline = time.monotonic() + 30
            again = _poll(code_location, instance, items[-1:], timeout=3)
            while again.error is not None and time.monotonic() < deadline:
                time.sleep(0.5)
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
    assert again.error is None
    [again_result] = again.results
    assert again_result.error is None or "an earlier poll of this handle" not in (
        again_result.error.message
    )


@pytest.mark.parametrize("cancel", [False, True], ids=["polls", "cancels"])
def test_a_request_fails_as_a_whole_once_every_thread_of_its_kind_is_stuck(
    state_dir: str, cancel: bool
):
    threads = MAX_CONCURRENT_CANCELS if cancel else MAX_CONCURRENT_POLLS
    slow = [_handle(state_dir, "slow", f"run{i}:slow_asset") for i in range(threads)]
    same_kind = _handle(state_dir, "fake", "runx:fast_asset")
    other_kind = _handle(state_dir, "fake", "runy:fast_asset")
    with dg.instance_for_test() as instance:
        with get_code_location(
            dg.file_relative_path(__file__, "external_run_poll_repo.py"), "defs", "test", instance
        ) as code_location:
            # in the background, since a cancel request waits longer for its cancels than its limit
            pool = ThreadPoolExecutor(max_workers=1)
            first = pool.submit(
                _poll,
                code_location,
                instance,
                [
                    ExternalRunToPoll(handle=h, job_name=ASSET_JOB, resource_key="slow")
                    for h in slow
                ],
                timeout=1,
                cancel=cancel,
            )
            # The slow calls take 5s, so they are now stuck past this request's 1s timeout.
            time.sleep(1.5)
            refused = _poll(
                code_location,
                instance,
                [ExternalRunToPoll(handle=same_kind, job_name=ASSET_JOB, resource_key="fake")],
                timeout=1,
                cancel=cancel,
            )
            # Polls and cancels run on separate threads, so the other kind still runs.
            other = _poll(
                code_location,
                instance,
                [ExternalRunToPoll(handle=other_kind, job_name=ASSET_JOB, resource_key="fake")],
                timeout=1,
                cancel=not cancel,
            )
            first = first.result()
            pool.shutdown()

    action = "cancel" if cancel else "poll"
    assert first.error is None
    assert refused.results == []
    assert refused.error is not None
    assert f"All {threads} {action} threads on this code server are held" in (refused.error.message)
    assert other.error is None
    assert _errors(other) == [None]
    if not cancel:
        # The cancel ran, and cancelled the work, while every poll thread was held.
        assert list_external_runs(state_dir)[other_kind.external_run_id]["state"] == "FAILED"


def test_a_cancel_waiting_for_a_thread_past_its_limit_still_runs(state_dir: str):
    # The host sends a cancel once, so one queued behind slow cancels must not be dropped at its
    # request's limit.
    slow = [_handle(state_dir, "slow", f"run{i}:slow_asset") for i in range(MAX_CONCURRENT_CANCELS)]
    queued = _handle(state_dir, "fake", "runx:fast_asset")
    with dg.instance_for_test() as instance:
        with get_code_location(
            dg.file_relative_path(__file__, "external_run_poll_repo.py"), "defs", "test", instance
        ) as code_location:
            with ThreadPoolExecutor(max_workers=1) as pool:
                first = pool.submit(
                    _poll,
                    code_location,
                    instance,
                    [
                        ExternalRunToPoll(handle=h, job_name=ASSET_JOB, resource_key="slow")
                        for h in slow
                    ],
                    timeout=10,
                    cancel=True,
                )
                # The slow cancels, 5s each, now hold every cancel thread.
                time.sleep(0.5)
                second = _poll(
                    code_location,
                    instance,
                    [ExternalRunToPoll(handle=queued, job_name=ASSET_JOB, resource_key="fake")],
                    timeout=1,
                    cancel=True,
                )
                first.result()

    assert _errors(second) == [None]
    assert list_external_runs(state_dir)[queued.external_run_id]["state"] == "FAILED"


def test_a_cancel_that_starts_late_still_gets_its_full_time_limit(state_dir: str, monkeypatch):
    # Four cancels hold every cancel thread for 4s. The fifth starts then, past its request's 2s
    # limit but within the extra 3s to start, and takes 1.5s: past that extra wait, within its
    # own 2s limit, so it is waited for.
    monkeypatch.setattr(impl, "CANCEL_START_WAIT_SECONDS", 3)
    seconds = {f"held{i}": 4.0 for i in range(MAX_CONCURRENT_CANCELS)} | {"late": 1.5}
    # a pool of its own, so no other test's cancel holds a thread
    impl._cancel_pool.cache_clear()  # noqa: SLF001

    class SleepingConnection(FakeConnection):
        def cancel(self, handle: ExternalRunLaunchHandle) -> None:
            time.sleep(seconds[handle.external_run_id])

    calls: dict[tuple[str, ...], Future[ExternalRunStatus | None]] = {}
    for external_id in seconds:
        handle = ExternalRunLaunchHandle(
            engine_name="fake",
            external_run_id=external_id,
            step_key="s",
            retry_number=0,
            launched_at=0.0,
        )
        key = ("late-cancel-test", external_id)
        calls[key] = check.not_none(
            impl._submit_poll(SleepingConnection(state_dir), handle, key, cancel=True, timeout=2)  # noqa: SLF001
        )
    impl._wait_for_cancels(calls, timeout=2)  # noqa: SLF001
    impl._cancel_pool().shutdown(wait=True)  # noqa: SLF001
    impl._cancel_pool.cache_clear()  # noqa: SLF001

    late = calls[("late-cancel-test", "late")]
    assert late.done()
    assert late.exception() is None


@pytest.mark.parametrize("cancel", [False, True], ids=["poll", "cancel"])
@pytest.mark.parametrize("items", [0, 1, MAX_CONCURRENT_POLLS + 1, MAX_POLL_ITEMS])
def test_the_request_deadline_is_one_timeout_regardless_of_batch_size(items: int, cancel: bool):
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
            cancel=cancel,
        )
    # A cancel also waits for a setup slot, and one that starts at the last moment still gets its
    # full time limit.
    assert args.grpc_timeout == 30 + (2 * 30 + CANCEL_START_WAIT_SECONDS if cancel else 0) + 30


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
