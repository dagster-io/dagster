import os
import signal
import subprocess
import sys
import threading
import time
from pathlib import Path

import dagster as dg
import pytest
from dagster._core.errors import DagsterExecutionInterruptedError
from dagster._core.pipes import subprocess as pipes_subprocess


@pytest.mark.skipif(os.name == "nt", reason="Uses POSIX signals")
@pytest.mark.parametrize(
    "mode", ["ignore", "slow", "graceful", "optout", "already_exited", "exits_after_grace"]
)
def test_interrupted_pipes_subprocess(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, mode: str
) -> None:
    ready = tmp_path / "ready"
    processes: list[subprocess.Popen] = []
    outcomes: list[tuple[str, int | None]] = []
    stop = threading.Event()
    popen = subprocess.Popen

    def wait_for_ready() -> bool:
        deadline = time.monotonic() + 15
        while not ready.exists() and time.monotonic() < deadline and not stop.is_set():
            stop.wait(0.01)
        return ready.exists() and not stop.is_set()

    def launch(*args, **kwargs) -> subprocess.Popen:
        proc = popen(*args, **kwargs)
        processes.append(proc)
        if mode == "already_exited":
            # Inject an interruption just as wait() reports an already-exited child.
            real_wait = proc.wait

            def exit_before_interrupt(*args, **kwargs):
                assert wait_for_ready()
                real_wait(timeout=5)
                monkeypatch.setattr(proc, "wait", real_wait)
                raise DagsterExecutionInterruptedError

            monkeypatch.setattr(proc, "wait", exit_before_interrupt)
        if mode == "exits_after_grace":
            # Exercise the race between wait timing out and kill: the child
            # completes naturally, and Popen.kill() must tolerate it.
            real_kill = proc.kill

            def kill_after_natural_exit():
                proc.wait(timeout=5)
                real_kill()

            monkeypatch.setattr(proc, "kill", kill_after_natural_exit)
        return proc

    monkeypatch.setattr(pipes_subprocess, "Popen", launch)

    code = """
import pathlib, signal, sys, time
from dagster_pipes import open_dagster_pipes
with open_dagster_pipes():
    if sys.argv[2] in ("ignore", "optout"):
        signal.signal(signal.SIGINT, signal.SIG_IGN)
    elif sys.argv[2] == "slow":
        signal.signal(signal.SIGINT, lambda *_: time.sleep(10))
    elif sys.argv[2] == "exits_after_grace":
        signal.signal(signal.SIGINT, lambda *_: (time.sleep(0.5), sys.exit(0)))
    elif sys.argv[2] == "graceful":
        signal.signal(signal.SIGINT, lambda *_: sys.exit(0))
    pathlib.Path(sys.argv[1]).touch()
    if sys.argv[2] != "already_exited":
        while True:
            time.sleep(.05)
"""
    client = dg.PipesSubprocessClient(
        termination_timeout_seconds=0.25 if mode in ("ignore", "slow", "exits_after_grace") else 5,
        forward_termination=mode != "optout",
    )

    def interrupt_when_ready() -> None:
        wait_for_ready()
        # Interrupt even on startup timeout so the test cannot hang in wait().
        if not stop.is_set():
            os.kill(os.getpid(), signal.SIGINT)

    def capture_interruption(context: dg.OpExecutionContext) -> None:
        sender = None
        try:
            if mode != "already_exited":
                # The real execution engine translates the signal to
                # DagsterExecutionInterruptedError while the op is running.
                sender = threading.Thread(target=interrupt_when_ready, daemon=True)
                sender.start()
            client.run(context=context, command=[sys.executable, "-c", code, str(ready), mode])
        except (DagsterExecutionInterruptedError, subprocess.TimeoutExpired) as exc:
            outcomes.append((type(exc).__name__, processes[0].poll()))
        finally:
            stop.set()
            if sender is not None:
                sender.join(timeout=5)

    @dg.op
    def run_pipes(context: dg.OpExecutionContext) -> None:
        capture_interruption(context)

    @dg.job
    def job():
        run_pipes()

    try:
        assert job.execute_in_process().success
        assert len(processes) == 1
        assert ready.exists()
        status = None if mode == "optout" else -signal.SIGKILL if mode in ("ignore", "slow") else 0
        assert outcomes == [("DagsterExecutionInterruptedError", status)]
    finally:
        # Clean up any surviving child even on the buggy baseline or on assertion failure.
        for proc in processes:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=5)
