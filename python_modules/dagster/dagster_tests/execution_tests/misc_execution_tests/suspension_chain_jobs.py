"""Jobs with chained suspending steps, built for a chosen executor.

Reached through ``build_reconstructable_job`` so that step subprocesses can rebuild them. The
fake engine's state directory comes from an environment variable so every process shares it.
"""

import os
from pathlib import Path

import dagster as dg
from dagster._core.execution.retries import RetryMode
from dagster._core.executor.step_delegating import StepDelegatingExecutor

from dagster_tests.execution_tests.engine_tests.test_step_delegating_executor import (
    TestStepHandler,
    test_step_delegating_executor,
)
from dagster_tests.execution_tests.misc_execution_tests.fake_engine import (
    STATE_DIR_ENV_VAR,
    suspending_asset,
)

# The implicit asset job has a reserved name that reconstructable jobs may not use.
JOB_NAME = "chain_job"

EXECUTORS = {
    "in_process": dg.in_process_executor,
    "multiprocess": dg.multiprocess_executor,
    "step_delegating": test_step_delegating_executor,
}

# shape -> (suspending assets with their deps, plain assets with their deps)
SHAPES = {
    # a (suspends) -> b (suspends) -> c
    "async_then_async": ({"a": [], "b": ["a"]}, {"c": ["b"]}),
    # p1 -> a (suspends) -> p2 -> b (suspends) -> p3
    "interleaved": ({"a": ["p1"], "b": ["p2"]}, {"p1": [], "p2": ["a"], "p3": ["b"]}),
    # a (suspends) and b (suspends) both feed c
    "two_independent": ({"a": [], "b": []}, {"c": ["a", "b"]}),
    # a (suspends) -> c and b (suspends) -> d, side by side
    "two_branches": ({"a": [], "b": []}, {"c": ["a"], "d": ["b"]}),
}


def _plain(name: str, deps: list[str]) -> dg.AssetsDefinition:
    @dg.asset(name=name, deps=deps)
    def _asset() -> int:
        return 1

    return _asset


def make_chain_job(shape: str, executor: str) -> dg.JobDefinition:
    suspending, plain = SHAPES[shape]
    defs = dg.Definitions(
        assets=[
            *[suspending_asset(dg.AssetSpec(name, deps=deps)) for name, deps in suspending.items()],
            *[_plain(name, deps) for name, deps in plain.items()],
        ],
        executor=EXECUTORS[executor],
        jobs=[dg.define_asset_job(JOB_NAME)],
    )
    return defs.resolve_job_def(JOB_NAME)


# The external work behind the retried step is done once this file exists in the state directory.
RETRIED_STEP_DONE_FILE = "retried_step_done"


@dg.executor(
    name="retrying_step_delegating_executor",
    requirements=dg.multiple_process_executor_requirements(),
)
def retrying_step_delegating_executor(_init):
    # the test step-delegating executor turns retries off by default
    return StepDelegatingExecutor(TestStepHandler(), retries=RetryMode.ENABLED)


RETRY_EXECUTORS = {**EXECUTORS, "step_delegating": retrying_step_delegating_executor}


def make_retry_job(
    fail_before_suspending: bool, executor: str, retry_delay: float | None = None
) -> dg.JobDefinition:
    """A step that fails once and suspends once: in that order, or the other way round."""

    @dg.asset(retry_policy=dg.RetryPolicy(max_retries=1, delay=retry_delay))
    def retried(context: dg.AssetExecutionContext):
        done = (Path(os.environ[STATE_DIR_ENV_VAR]) / RETRIED_STEP_DONE_FILE).exists()
        if fail_before_suspending and context.retry_number == 0:
            raise Exception("fails before suspending")
        if not done:
            context.get_step_execution_context().set_suspend_on_exit()
            return
        if not fail_before_suspending and context.retry_number == 0:
            raise Exception("fails after resuming")
        return 1

    defs = dg.Definitions(
        assets=[retried],
        executor=RETRY_EXECUTORS[executor],
        jobs=[dg.define_asset_job(JOB_NAME)],
    )
    return defs.resolve_job_def(JOB_NAME)


# Two retry cases in which only an attempt that fails yields "early".
RETRY_AFTER_THE_RESUMED_ATTEMPT = "retry_after_the_resumed_attempt"
RESUMED_ATTEMPT_AFTER_A_RETRY = "resumed_attempt_after_a_retry"


def make_failed_output_job(case: str, executor: str) -> dg.JobDefinition:
    """A two-output op whose last attempt yields only "late"."""

    @dg.op(
        out={"early": dg.Out(str), "late": dg.Out(str)},
        retry_policy=dg.RetryPolicy(max_retries=1),
    )
    def early_and_late(context: dg.OpExecutionContext):
        done = (Path(os.environ[STATE_DIR_ENV_VAR]) / RETRIED_STEP_DONE_FILE).exists()
        first_attempt = context.retry_number == 0
        if case == RETRY_AFTER_THE_RESUMED_ATTEMPT:
            if not done:
                context.get_step_execution_context().set_suspend_on_exit()
                return
            if first_attempt:
                yield dg.Output("early value", output_name="early")
                raise Exception("the resumed attempt fails")
        else:
            if first_attempt:
                yield dg.Output("early value", output_name="early")
                raise Exception("the first attempt fails")
            if not done:
                context.get_step_execution_context().set_suspend_on_exit()
                return
        yield dg.Output("late value", output_name="late")

    @dg.job(name=JOB_NAME, executor_def=RETRY_EXECUTORS[executor])
    def failed_output_job():
        early_and_late()

    return failed_output_job


POOL = "suspension_pool"


def make_pooled_job(executor: str) -> dg.JobDefinition:
    """One suspending asset in a concurrency pool."""
    defs = dg.Definitions(
        assets=[suspending_asset(dg.AssetSpec("a"), pool=POOL)],
        executor=EXECUTORS[executor],
        jobs=[dg.define_asset_job(JOB_NAME)],
    )
    return defs.resolve_job_def(JOB_NAME)
