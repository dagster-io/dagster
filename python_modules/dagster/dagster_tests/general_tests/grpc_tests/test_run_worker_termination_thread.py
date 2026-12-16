import multiprocessing
import threading
import time
from collections.abc import Callable
from unittest import mock

import dagster as dg
import pytest
from dagster._core.execution.retries import RetryMode
from dagster._core.executor import multiprocess
from dagster._core.executor.multiprocess import MultiprocessExecutorChildProcessCommand
from dagster._grpc import impl


@dg.op
def noop():
    pass


@dg.job
def noop_job():
    noop()


def _slow_termination_thread(threads: list[threading.Thread]) -> Callable[..., threading.Thread]:
    # Once woken, the thread takes a while to end, as on a busy machine, so only a join ensures it
    # has ended when the process exits.
    def start(should_stop_event, is_done_event) -> threading.Thread:
        def wait_then_linger() -> None:
            should_stop_event.wait()
            time.sleep(0.5)

        thread = threading.Thread(target=wait_then_linger, daemon=True)
        thread.start()
        threads.append(thread)
        return thread

    return start


@pytest.mark.parametrize("setup_fails", [False, True], ids=["run-ends", "setup-fails"])
def test_the_run_worker_returns_only_after_its_termination_thread_ends(setup_fails: bool):
    threads: list[threading.Thread] = []
    with dg.instance_for_test() as instance:
        run = instance.create_run_for_job(job_def=noop_job)
        args = mock.Mock(
            instance_ref=None if setup_fails else instance.get_ref(),
            run_id=run.run_id,
            resume_mode=None,
            resume_attempt_number=None,
        )
        with (
            mock.patch.object(
                impl, "start_termination_thread", side_effect=_slow_termination_thread(threads)
            ),
            mock.patch.object(impl, "deserialize_value", return_value=args),
            mock.patch.object(impl, "core_execute_run", return_value=iter([])),
        ):
            impl._run_in_subprocess(  # noqa: SLF001
                "",
                mock.Mock(),
                multiprocessing.Event(),
                subprocess_status_handler=lambda _: None,
                run_event_handler=lambda _: None,
            )
        [thread] = threads
        assert not thread.is_alive()


def test_a_step_process_returns_only_after_its_termination_thread_ends():
    threads: list[threading.Thread] = []
    with dg.instance_for_test() as instance:
        command = MultiprocessExecutorChildProcessCommand(
            run_config={},
            dagster_run=instance.create_run_for_job(job_def=noop_job),
            step_key="noop",
            instance_ref=instance.get_ref(),
            term_event=multiprocessing.Event(),
            recon_pipeline=mock.Mock(),
            retry_mode=RetryMode.DISABLED,
            known_state=None,
            repository_load_data=None,
        )
        with (
            mock.patch.object(
                multiprocess,
                "start_termination_thread",
                side_effect=_slow_termination_thread(threads),
            ),
            mock.patch.object(multiprocess, "create_execution_plan"),
            mock.patch.object(multiprocess, "execute_plan_iterator", return_value=iter([])),
        ):
            list(command.execute())
        [thread] = threads
        assert not thread.is_alive()
