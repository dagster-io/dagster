import math
import multiprocessing
import os
import sys
import threading
from collections.abc import Generator, Iterable, Iterator, Mapping, Sequence
from contextlib import ExitStack
from multiprocessing.context import BaseContext as MultiprocessingBaseContext
from multiprocessing.process import BaseProcess
from typing import TYPE_CHECKING, Any

from dagster_shared.utils.timing import format_duration

from dagster import _check as check
from dagster._core.definitions.metadata import MetadataValue
from dagster._core.definitions.reconstruct import ReconstructableJob
from dagster._core.definitions.repository_definition import RepositoryLoadData
from dagster._core.errors import (
    DagsterExecutionInterruptedError,
    DagsterSubprocessError,
    DagsterUnmetExecutorRequirementsError,
)
from dagster._core.events import DagsterEvent, EngineEventData
from dagster._core.execution.api import create_execution_plan, execute_plan_iterator
from dagster._core.execution.context.system import IStepContext, PlanOrchestrationContext
from dagster._core.execution.context_creation_job import create_context_free_log_manager
from dagster._core.execution.plan.active import ActiveExecution
from dagster._core.execution.plan.instance_concurrency_context import InstanceConcurrencyContext
from dagster._core.execution.plan.plan import ExecutionPlan
from dagster._core.execution.plan.state import KnownExecutionState
from dagster._core.execution.plan.step import ExecutionStep
from dagster._core.execution.retries import RetryMode
from dagster._core.execution.step_dependency_config import StepDependencyConfig
from dagster._core.executor.base import Executor
from dagster._core.executor.child_process_executor import (
    ChildProcessCommand,
    ChildProcessCrashException,
    ChildProcessDeadlineExceeded,
    ChildProcessEvent,
    ChildProcessSystemErrorEvent,
    execute_child_process_command,
    execute_child_process_with_deadline,
)
from dagster._core.instance import DagsterInstance
from dagster._utils import get_run_crash_explanation, start_termination_thread
from dagster._utils.error import SerializableErrorInfo, serializable_error_info_from_exc_info
from dagster._utils.timing import TimerResult, time_execution_scope

if TYPE_CHECKING:
    from dagster._core.instance.ref import InstanceRef
    from dagster._core.storage.dagster_run import DagsterRun

DELEGATE_MARKER = "multiprocess_subprocess_init"


def _close_step_iterators(
    iterators: Iterable[Generator[DagsterEvent | None, None, None]],
) -> list[BaseException]:
    """Attempt every active cleanup without allowing one failure to abandon peers."""
    failures = []
    for iterator in list(iterators):
        try:
            iterator.close()
        except BaseException as error:
            failures.append(error)
    return failures


class MultiprocessExecutorChildProcessCommand(ChildProcessCommand):
    def __init__(
        self,
        run_config: Mapping[str, object],
        dagster_run: "DagsterRun",
        step_key: str,
        instance_ref: "InstanceRef",
        term_event: Any,
        recon_pipeline: ReconstructableJob,
        retry_mode: RetryMode,
        known_state: KnownExecutionState | None,
        repository_load_data: RepositoryLoadData | None,
    ):
        self.run_config = run_config
        self.dagster_run = dagster_run
        self.step_key = step_key
        self.instance_ref = instance_ref
        self.term_event = term_event
        self.recon_pipeline = recon_pipeline
        self.retry_mode = retry_mode
        self.known_state = known_state
        self.repository_load_data = repository_load_data

    def execute(self) -> Iterator[DagsterEvent]:
        recon_job = self.recon_pipeline
        with DagsterInstance.from_ref(self.instance_ref) as instance:
            done_event = threading.Event()
            termination_thread = start_termination_thread(self.term_event, done_event)
            try:
                log_manager = create_context_free_log_manager(instance, self.dagster_run)

                yield DagsterEvent.step_worker_started(
                    log_manager,
                    self.dagster_run.job_name,
                    message=f'Executing step "{self.step_key}" in subprocess.',
                    metadata={
                        "pid": MetadataValue.text(str(os.getpid())),
                    },
                    step_key=self.step_key,
                )
                execution_plan = create_execution_plan(
                    job=recon_job,
                    run_config=self.run_config,
                    step_keys_to_execute=[self.step_key],
                    known_state=self.known_state,
                    repository_load_data=self.repository_load_data,
                )
                yield from execute_plan_iterator(
                    execution_plan,
                    recon_job,
                    self.dagster_run,
                    run_config=self.run_config,
                    retry_mode=self.retry_mode.for_inner_plan(),
                    instance=instance,
                )
            finally:
                # set events to stop the termination thread on exit
                done_event.set()  # waiting on term_event so set done first
                self.term_event.set()
                # Once woken, the thread briefly holds term_event's lock, which the run worker
                # shares; exiting before it lets go would leave the lock held for good.
                termination_thread.join(timeout=5)


class MultiprocessExecutor(Executor):
    def __init__(
        self,
        retries: RetryMode,
        max_concurrent: int | None,
        tag_concurrency_limits: list[dict[str, Any]] | None = None,
        start_method: str | None = None,
        explicit_forkserver_preload: Sequence[str] | None = None,
        step_dependency_config: StepDependencyConfig = StepDependencyConfig.default(),
        step_worker_timeout_seconds: float | None = None,
        step_worker_timeout_max_event_bytes: int | None = None,
    ):
        if step_worker_timeout_seconds is not None:
            try:
                valid_timeout = (
                    type(step_worker_timeout_seconds) in (int, float)
                    and math.isfinite(step_worker_timeout_seconds)
                    and step_worker_timeout_seconds > 0
                )
            except OverflowError:
                valid_timeout = False
            if not valid_timeout:
                raise ValueError("step_worker_timeout_seconds must be finite and positive")
        elif step_worker_timeout_max_event_bytes is not None:
            raise ValueError(
                "step_worker_timeout_max_event_bytes requires step_worker_timeout_seconds"
            )
        if step_worker_timeout_max_event_bytes is not None and (
            type(step_worker_timeout_max_event_bytes) is not int
            or step_worker_timeout_max_event_bytes <= 0
        ):
            raise ValueError("step_worker_timeout_max_event_bytes must be a positive integer")
        from dagster._core.executor._deadline_spool import DEFAULT_MAX_EVENT_BYTES

        self._step_worker_timeout_seconds = step_worker_timeout_seconds
        self._step_worker_timeout_max_event_bytes = (
            step_worker_timeout_max_event_bytes or DEFAULT_MAX_EVENT_BYTES
        )
        self._retries = check.inst_param(retries, "retries", RetryMode)
        self._step_dependency_config = check.inst_param(
            step_dependency_config, "step_dependency_config", StepDependencyConfig
        )

        if not max_concurrent:
            env_var_default = os.getenv("DAGSTER_MULTIPROCESS_EXECUTOR_MAX_CONCURRENT")
            max_concurrent = (
                int(env_var_default) if env_var_default else multiprocessing.cpu_count()
            )

        self._max_concurrent = check.int_param(max_concurrent, "max_concurrent")
        self._tag_concurrency_limits = check.opt_list_param(
            tag_concurrency_limits, "tag_concurrency_limits"
        )
        start_method = check.opt_str_param(start_method, "start_method")
        valid_starts = multiprocessing.get_all_start_methods()

        if start_method is None:
            start_method = "spawn"

        if start_method not in valid_starts:
            raise DagsterUnmetExecutorRequirementsError(
                f"The selected start_method '{start_method}' is not available. "
                f"Only {valid_starts} are valid options on {sys.platform} python {sys.version}.",
            )
        self._start_method = start_method
        self._explicit_forkserver_preload = explicit_forkserver_preload

    @property
    def retries(self) -> RetryMode:
        return self._retries

    @property
    def step_dependency_config(self) -> StepDependencyConfig:
        return self._step_dependency_config

    def execute(
        self, plan_context: PlanOrchestrationContext, execution_plan: ExecutionPlan
    ) -> Iterator[DagsterEvent]:
        check.inst_param(plan_context, "plan_context", PlanOrchestrationContext)
        check.inst_param(execution_plan, "execution_plan", ExecutionPlan)

        job = plan_context.reconstructable_job

        multiproc_ctx = multiprocessing.get_context(self._start_method)
        if self._start_method == "forkserver":
            module = job.get_module()
            # if explicitly listed in config we will use that
            if self._explicit_forkserver_preload is not None:
                preload = self._explicit_forkserver_preload

            # or if the reconstructable job has a module target, we will use that
            elif module is not None:
                preload = [module]

            # base case is to preload the dagster library
            else:
                preload = ["dagster"]

            # we import this module first to avoid user code like
            # pyspark.serializers._hijack_namedtuple from breaking us
            if "dagster._core.executor.multiprocess" not in preload:
                preload = ["dagster._core.executor.multiprocess", *preload]

            multiproc_ctx.set_forkserver_preload(list(preload))

        limit = self._max_concurrent
        tag_concurrency_limits = self._tag_concurrency_limits

        yield DagsterEvent.engine_event(
            plan_context,
            f"Executing steps using multiprocess executor: parent process (pid: {os.getpid()})",
            event_specific_data=EngineEventData.multiprocess(
                os.getpid(), step_keys_to_execute=execution_plan.step_keys_to_execute
            ),
        )

        timer_result: TimerResult | None = None
        with ExitStack() as stack:
            timer_result = stack.enter_context(time_execution_scope())

            instance_concurrency_context = stack.enter_context(
                InstanceConcurrencyContext(plan_context.instance, plan_context.dagster_run)
            )
            active_execution = stack.enter_context(
                ActiveExecution(
                    execution_plan,
                    retry_mode=self.retries,
                    max_concurrent=limit,
                    tag_concurrency_limits=tag_concurrency_limits,
                    instance_concurrency_context=instance_concurrency_context,
                    step_dependency_config=self._step_dependency_config,
                )
            )
            active_iters: dict[str, Generator[DagsterEvent | None, None, None]] = {}

            def close_deadline_iterators():
                if self._step_worker_timeout_seconds is not None:
                    return _close_step_iterators(active_iters.values())
                return []

            errors: dict[int, SerializableErrorInfo] = {}
            processes: dict[str, BaseProcess] = {}
            term_events: dict[str, Any] = {}
            stopping: bool = False

            try:
                while (not stopping and not active_execution.is_complete()) or active_iters:
                    if active_execution.check_for_interrupts():
                        yield DagsterEvent.engine_event(
                            plan_context,
                            "Multiprocess executor: received termination signal - "
                            "forwarding to active child processes",
                            EngineEventData.interrupted(list(active_iters.keys())),
                        )
                        stopping = True
                        active_execution.mark_interrupted()
                        for key, term_event in term_events.items():
                            if key in processes:
                                if processes[key].is_alive():
                                    term_event.set()
                                del processes[key]

                    while not stopping:
                        steps = active_execution.get_steps_to_execute(
                            limit=(limit - len(active_iters)),
                        )

                        yield from active_execution.concurrency_event_iterator(plan_context)

                        if not steps:
                            break

                        for step in steps:
                            step_context = plan_context.for_step(step)
                            term_events[step.key] = multiproc_ctx.Event()
                            active_iters[step.key] = execute_step_out_of_process(
                                multiproc_ctx,
                                job,
                                step_context,
                                step,
                                errors,
                                processes,
                                term_events,
                                self.retries,
                                active_execution.get_known_state(),
                                execution_plan.repository_load_data,
                                deadline_cancelled=lambda: stopping,
                                timeout_seconds=self._step_worker_timeout_seconds,
                                max_event_bytes=self._step_worker_timeout_max_event_bytes,
                            )

                    # process active iterators
                    empty_iters = []
                    for key, step_iter in active_iters.items():
                        try:
                            event_or_none = next(step_iter)
                            if event_or_none is None:
                                continue

                            yield event_or_none
                            active_execution.handle_event(event_or_none)

                            if event_or_none.is_resource_init_failure:
                                step_context = plan_context.for_step(
                                    active_execution.get_step_by_key(key)
                                )
                                assert isinstance(
                                    event_or_none.engine_event_data.error, SerializableErrorInfo
                                )

                                failure_or_retry_event = (
                                    self.log_failure_or_retry_event_after_error(
                                        step_context,
                                        event_or_none.engine_event_data.error,
                                        active_execution.get_known_state(),
                                    )
                                )
                                yield failure_or_retry_event
                                active_execution.handle_event(failure_or_retry_event)

                        except ChildProcessCrashException as crash:
                            serializable_error = serializable_error_info_from_exc_info(
                                sys.exc_info()
                            )
                            step_context = plan_context.for_step(
                                active_execution.get_step_by_key(key)
                            )
                            yield DagsterEvent.engine_event(
                                step_context,
                                (
                                    f"Multiprocess executor: step {key} exceeded its configured worker "
                                    f"lifetime of {crash.timeout_seconds:g} seconds and was terminated."
                                    if isinstance(crash, ChildProcessDeadlineExceeded)
                                    else get_run_crash_explanation(
                                        prefix=f"Multiprocess executor: child process for step {key}",
                                        exit_code=crash.exit_code,  # ty: ignore[invalid-argument-type]
                                    )
                                ),
                                EngineEventData.engine_error(serializable_error),
                            )
                            failure_or_retry_event = self.log_failure_or_retry_event_after_error(
                                step_context, serializable_error, active_execution.get_known_state()
                            )

                            active_execution.handle_event(failure_or_retry_event)
                            yield failure_or_retry_event
                            empty_iters.append(key)
                            if failure_or_retry_event.is_step_failure:
                                errors[crash.pid] = serializable_error
                        except StopIteration:
                            empty_iters.append(key)

                    # clear and mark complete finished iterators
                    for key in empty_iters:
                        del active_iters[key]
                        del term_events[key]
                        processes.pop(key, None)
                        active_execution.verify_complete(plan_context, key)

                    # process skipped and abandoned steps
                    yield from active_execution.plan_events_iterator(plan_context)
            except Exception:
                # Reap before yielding an error event: consumers may stop at that yield.
                # Continue closing peers even when one cleanup fails; retain the original error.
                cleanup_failures = close_deadline_iterators()
                if cleanup_failures:
                    try:
                        plan_context.log.error(
                            "Worker cleanup failures while preserving the original error: "
                            + "; ".join(
                                f"{type(error).__name__}: {error}" for error in cleanup_failures
                            )
                        )
                    except Exception:
                        pass  # A logging failure must not replace the original execution error.
                if not stopping and active_iters:
                    serializable_error = serializable_error_info_from_exc_info(sys.exc_info())
                    yield DagsterEvent.engine_event(
                        plan_context,
                        "Unexpected exception while steps were still in-progress - terminating running steps:",
                        event_specific_data=EngineEventData(
                            metadata={
                                "steps_interrupted": MetadataValue.text(
                                    str(list(active_iters.keys()))
                                )
                            },
                            error=serializable_error,
                        ),
                    )
                    for key, term_event in term_events.items():
                        if key in processes:
                            if processes[key].is_alive():
                                term_event.set()
                            del processes[key]

                raise
            finally:
                # Generator.close must reap enabled workers even without an exception event.
                original_error = sys.exc_info()[0]
                cleanup_failures = close_deadline_iterators()
                if cleanup_failures and original_error in (None, GeneratorExit):
                    raise cleanup_failures[0]

            errs = {pid: err for pid, err in errors.items() if err}

            # After termination starts, raise an interrupted exception once all subprocesses
            # have finished cleaning up (and the only errors were from being interrupted)
            if (
                stopping
                and (not active_iters)
                and all(
                    [
                        err_info.cls_name
                        in {"DagsterExecutionInterruptedError", "KeyboardInterrupt"}
                        for err_info in errs.values()
                    ]
                )
            ):
                yield DagsterEvent.engine_event(
                    plan_context,
                    "Multiprocess executor: interrupted all active child processes",
                    event_specific_data=EngineEventData(),
                )
                raise DagsterExecutionInterruptedError()
            elif errs:
                raise DagsterSubprocessError(
                    "During multiprocess execution errors occurred in child"
                    " processes:\n{error_list}".format(
                        error_list="\n".join(
                            [f"In process {pid}: {err.to_string()}" for pid, err in errs.items()]
                        )
                    ),
                    subprocess_error_infos=list(errs.values()),
                )

        if timer_result:
            yield DagsterEvent.engine_event(
                plan_context,
                f"Multiprocess executor: parent process exiting after {format_duration(timer_result.millis)} (pid: {os.getpid()})",
                event_specific_data=EngineEventData.multiprocess(os.getpid()),
            )


def execute_step_out_of_process(
    multiproc_ctx: MultiprocessingBaseContext,
    recon_job: ReconstructableJob,
    step_context: IStepContext,
    step: ExecutionStep,
    errors: dict[int, SerializableErrorInfo],
    processes: dict[str, BaseProcess],
    term_events: dict[str, Any],
    retries: RetryMode,
    known_state: KnownExecutionState,
    repository_load_data: RepositoryLoadData | None,
    deadline_cancelled=lambda: False,
    timeout_seconds=None,
    max_event_bytes=None,
) -> Generator[DagsterEvent | None, None, None]:
    command = MultiprocessExecutorChildProcessCommand(
        run_config=step_context.run_config,
        dagster_run=step_context.dagster_run,
        step_key=step.key,
        instance_ref=step_context.instance.get_ref(),
        term_event=term_events[step.key],
        recon_pipeline=recon_job,
        retry_mode=retries,
        known_state=known_state,
        repository_load_data=repository_load_data,
    )

    yield DagsterEvent.step_worker_starting(
        step_context,
        f'Launching subprocess for "{step.key}".',
        metadata={},
    )

    if timeout_seconds is not None:
        yield from _execute_deadline_step(
            multiproc_ctx,
            command,
            step_context,
            step,
            errors,
            processes,
            timeout_seconds,
            deadline_cancelled,
            max_event_bytes,
        )
        return

    for ret in execute_child_process_command(multiproc_ctx, command):
        if ret is None or isinstance(ret, DagsterEvent):
            yield ret
        elif isinstance(ret, ChildProcessEvent):
            if isinstance(ret, ChildProcessSystemErrorEvent):
                errors[ret.pid] = ret.error_info
        elif isinstance(ret, BaseProcess):
            processes[step.key] = ret
        else:
            check.failed(f"Unexpected return value from child process {type(ret)}")


def _execute_deadline_step(
    ctx, command, step_context, step, errors, processes, seconds, cancelled, max_event_bytes
):
    instance = step_context.instance
    os.makedirs(instance.storage_directory(), exist_ok=True)
    run_id = step_context.dagster_run.run_id
    before = instance.get_records_for_run(run_id, limit=1, ascending=False)
    cursor = before.cursor
    buffered = []
    failure = None
    child_pid = None
    child_iterator = execute_child_process_with_deadline(
        ctx, command, seconds, instance.storage_directory(), cancelled, max_event_bytes
    )
    try:
        for ret in child_iterator:
            if isinstance(ret, BaseProcess):
                processes[step.key] = ret
                child_pid = ret.pid
            elif isinstance(ret, DagsterEvent):
                if (
                    ret.is_step_success
                    or ret.is_step_failure
                    or ret.is_step_up_for_retry
                    or ret.is_resource_init_failure
                ):
                    buffered.append(ret)
                else:
                    yield ret
            elif isinstance(ret, ChildProcessSystemErrorEvent):
                errors[ret.pid] = ret.error_info
            else:
                yield None
    except (ChildProcessDeadlineExceeded, ChildProcessCrashException) as exc:
        failure = exc
    finally:
        original_error = sys.exc_info()[0]
        try:
            child_iterator.close()
        except BaseException as cleanup_error:
            if original_error in (None, GeneratorExit):
                raise
            try:
                step_context.log.error(f"Worker cleanup also failed: {cleanup_error}")
            except Exception:
                pass  # Preserve the real preexisting exception.

    # Child is joined before any terminal event reaches ActiveExecution.
    head = instance.get_records_for_run(run_id, limit=1, ascending=False)
    upper_id = head.records[0].storage_id if head.records else -1
    starts = []
    terminals = []
    while True:
        batch = instance.get_records_for_run(run_id, cursor=cursor, limit=1000)
        for record in batch.records:
            if record.storage_id > upper_id:
                break
            event = record.event_log_entry.dagster_event
            if event is None or event.step_key != step.key or event.pid != child_pid:
                continue
            if event.is_step_start or event.is_step_restarted:
                starts.append(event)
            elif starts and (
                event.is_step_success or event.is_step_failure or event.is_step_up_for_retry
            ):
                terminals.append(event)
        if not batch.has_more or not batch.records or batch.records[-1].storage_id >= upper_id:
            break
        cursor = batch.cursor
        yield None  # Reconcile a finite snapshot without starving unrelated workers.
    if len(starts) > 1 or len(terminals) > 1:
        raise RuntimeError("Ambiguous worker attempt terminal records")
    if terminals:
        errors.pop(child_pid, None)
        yield terminals[0]
    elif buffered and all(e.is_resource_init_failure for e in buffered):
        yield from buffered
    elif buffered:
        raise RuntimeError("Terminal event missing persisted worker attempt evidence")
    elif failure:
        if cancelled():
            raise DagsterExecutionInterruptedError()
        raise failure
