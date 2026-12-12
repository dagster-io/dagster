import logging
import time
from collections.abc import Callable, Generator, Iterable, Iterator, Mapping, Sequence
from types import TracebackType
from typing import TYPE_CHECKING, Any, cast

from typing_extensions import Self

import dagster._check as check
from dagster._core.errors import (
    DagsterExecutionInterruptedError,
    DagsterInvariantViolationError,
    DagsterUnknownStepStateError,
)
from dagster._core.events import DagsterEvent, DagsterEventType
from dagster._core.execution.context.system import (
    IPlanContext,
    PlanExecutionContext,
    PlanOrchestrationContext,
)
from dagster._core.execution.plan.inputs import FromMultipleSources
from dagster._core.execution.plan.instance_concurrency_context import InstanceConcurrencyContext
from dagster._core.execution.plan.outputs import StepOutputData, StepOutputHandle
from dagster._core.execution.plan.plan import ExecutionPlan
from dagster._core.execution.plan.state import KnownExecutionState
from dagster._core.execution.plan.step import ExecutionStep
from dagster._core.execution.retries import RetryMode, RetryState
from dagster._core.execution.step_dependency_config import StepDependencyConfig
from dagster._core.storage.tags import GLOBAL_CONCURRENCY_TAG, PRIORITY_TAG
from dagster._utils.interrupts import pop_captured_interrupt
from dagster._utils.tags import TagConcurrencyLimitsCounter

if TYPE_CHECKING:
    from dagster._core.execution.plan.state import PastExecutionState


def _default_sort_key(step: ExecutionStep) -> float:
    return int(step.tags.get(PRIORITY_TAG, 0)) * -1


def _pool_key_for_step(step: ExecutionStep) -> str | None:
    # for backwards compatibility, we also check the tags
    return step.pool or step.tags.get(GLOBAL_CONCURRENCY_TAG)


CONCURRENCY_CLAIM_BLOCKED_INTERVAL = 1
CONCURRENCY_CLAIM_MESSAGE_INTERVAL = 300

logger = logging.getLogger(__name__)


# Events a step's attempt writes only after it has started.
_EVENTS_OF_A_STARTED_ATTEMPT = {
    DagsterEventType.STEP_START,
    DagsterEventType.STEP_RESTARTED,
    DagsterEventType.STEP_RESUMED,
    DagsterEventType.STEP_SUCCESS,
    DagsterEventType.STEP_FAILURE,
    DagsterEventType.STEP_SUSPENDED,
    DagsterEventType.STEP_UP_FOR_RETRY,
}


class ActiveExecution:
    """State machine used to track progress through execution of an ExecutionPlan.

    The executor interacts with the ActiveExecution instance by asking for steps
    (``get_steps_to_execute``), running them, and reporting events (``handle_event``). Each step
    moves through these states:

    1. ``_pending``: waiting to start or waiting for its upstream steps to finish.
    2. A queue: ready to execute, skip, or abandon.
    3. ``_in_flight``: handed to the executor and running.
    4. A terminal set: ``_success``, ``_failed``, ``_skipped``, ``_abandoned``, or ``_suspended``.

    Execution is complete when no step is pending, queued, or in flight, except for steps
    waiting on a suspended step.

    ``_suspended`` is for a step that ended with ``STEP_SUSPENDED`` instead of ``STEP_SUCCESS``.
    Its downstream steps stay in ``_pending``, so the executor finishes with the run suspended.
    When the run is resumed, a new worker runs the step again (it begins with ``STEP_RESUMED``).
    See ``rebuild_from_events`` for how a resumed worker rebuilds this state from the event log.
    """

    def __init__(
        self,
        execution_plan: ExecutionPlan,
        retry_mode: RetryMode,
        sort_key_fn: Callable[[ExecutionStep], float] | None = None,
        max_concurrent: int | None = None,
        tag_concurrency_limits: list[dict[str, Any]] | None = None,
        instance_concurrency_context: InstanceConcurrencyContext | None = None,
        step_dependency_config: StepDependencyConfig = StepDependencyConfig.default(),
    ):
        self._plan: ExecutionPlan = check.inst_param(
            execution_plan, "execution_plan", ExecutionPlan
        )
        self._retry_mode = check.inst_param(retry_mode, "retry_mode", RetryMode)
        self._retry_state = self._plan.known_state.get_retry_state()
        self._instance_concurrency_context = instance_concurrency_context
        self._step_dependency_config = step_dependency_config

        self._sort_key_fn: Callable[[ExecutionStep], float] = (
            check.opt_callable_param(
                sort_key_fn,
                "sort_key_fn",
            )
            or _default_sort_key
        )

        self._max_concurrent = check.opt_int_param(max_concurrent, "max_concurrent")
        self._tag_concurrency_limits = check.opt_list_param(
            tag_concurrency_limits, "tag_concurrency_limits"
        )

        self._context_guard: bool = False  # Prevent accidental direct use

        # We decide what steps to skip based on what outputs are yielded by upstream steps
        self._step_outputs: set[StepOutputHandle] = set(self._plan.known_state.ready_outputs)

        # All steps to be executed start out here in _pending
        self._pending: dict[str, set[str]] = dict(self._plan.get_executable_step_deps())

        # track mapping keys from DynamicOutputs, step_key, output_name -> list of keys
        # to _gathering while in flight
        self._gathering_dynamic_outputs: dict[str, Mapping[str, list[str] | None]] = {}
        # then on resolution move to _completed
        self._completed_dynamic_outputs: dict[str, Mapping[str, Sequence[str] | None]] = dict(
            self._plan.known_state.dynamic_mappings
        )
        self._new_dynamic_mappings: bool = False

        # track which upstream deps caused a step to skip
        self._skipped_deps: dict[str, Sequence[str]] = {}

        # steps move in to these buckets as a result of _update calls
        self._executable: list[str] = []
        self._pending_skip: list[str] = []
        self._pending_retry: list[str] = []
        self._pending_abandon: list[str] = []
        self._waiting_to_retry: dict[str, float] = {}
        self._messaged_concurrency_slots: dict[str, float] = {}

        # then are considered _in_flight when vended via get_steps_to_*
        self._in_flight: set[str] = set()

        # and finally their terminal state is tracked by these sets, via mark_*
        self._success: set[str] = set()
        self._failed: set[str] = set()
        self._skipped: set[str] = set()
        self._abandoned: set[str] = set()

        # see verify_complete
        self._unknown_state: set[str] = set()

        # terminal bucket alongside _success etc: the step's attempt ended with STEP_SUSPENDED.
        # Steps downstream of an entry here stay pending until a later worker resumes it.
        self._suspended: set[str] = set()

        # A suspended run's resume plan leaves out the steps that finished before it suspended.
        self._resuming_suspended_run = bool(self._plan.known_state.retries_before_suspending)

        self._interrupted: bool = False

        # Start the show by loading _executable with the set of _pending steps that have no deps
        self._update()

    def __enter__(self) -> Self:
        self._context_guard = True
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self._context_guard = False

        # Exiting due to exception, return to allow exception to bubble
        if exc_type or exc_value or traceback:
            return

        if not self.is_complete():
            # generate the state string before exiting the concurrency context
            state_str = self._pending_state_str()
        else:
            state_str = ""

        if not self.is_complete():
            if self._interrupted:
                raise DagsterExecutionInterruptedError(
                    f"Execution was interrupted before completing the execution plan. {state_str}"
                )
            else:
                raise DagsterInvariantViolationError(
                    f"Execution finished without completing the execution plan. {state_str}"
                )

        # See verify_complete - steps for which we did not observe a failure/success event are in an unknown
        # state so we raise to ensure pipeline failure.
        if len(self._unknown_state) > 0:
            if self._interrupted:
                raise DagsterExecutionInterruptedError(
                    f"Execution exited with steps {self._unknown_state} in an unknown state after "
                    "being interrupted."
                )
            else:
                raise DagsterUnknownStepStateError(
                    f"Execution exited with steps {self._unknown_state} in an unknown state to this"
                    " process.\nThis was likely caused by losing communication with the process"
                    " performing step execution."
                )

    def _pending_state_str(self) -> str:
        assert not self.is_complete()
        pending_action = (
            self._executable + self._pending_abandon + self._pending_retry + self._pending_skip
        )
        return "{pending_str}{in_flight_str}{action_str}{retry_str}{claim_str}".format(
            in_flight_str=f"\nSteps still in flight: {self._in_flight}" if self._in_flight else "",
            pending_str=(
                f"\nSteps pending processing: {self._pending.keys()}" if self._pending else ""
            ),
            action_str=f"\nSteps pending action: {pending_action}" if pending_action else "",
            retry_str=(
                f"\nSteps waiting to retry: {self._waiting_to_retry.keys()}"
                if self._waiting_to_retry
                else ""
            ),
            claim_str=(
                "\nSteps waiting to claim:"
                f" {self._instance_concurrency_context.pending_claim_steps()}"
                if self._instance_concurrency_context
                and self._instance_concurrency_context.has_pending_claims()
                else ""
            ),
        )

    def _steps_waiting_on_suspended_steps(self) -> set[str]:
        """Pending steps that cannot run in this worker because a step they depend on, directly
        or through other pending steps, is in ``_suspended``.
        """
        waiting: set[str] = set()
        changed = bool(self._suspended)
        # Repeat until no new step is added: a pending step is waiting when any dependency is a
        # suspended step or a step already found to be waiting.
        while changed:
            changed = False
            for step_key, deps in self._pending.items():
                if step_key not in waiting and deps & (self._suspended | waiting):
                    waiting.add(step_key)
                    changed = True
        return waiting

    def _finished_without_output(self, handle: StepOutputHandle) -> bool:
        """Whether the step that produces ``handle`` finished without producing it."""
        if handle.step_key in self._success or handle.step_key in self._skipped:
            return handle not in self._step_outputs
        # A step left out of a resume plan finished before the run suspended. In a re-execution,
        # it may have produced the output in a parent run.
        if self._resuming_suspended_run and handle.step_key not in self._plan.executable_map:
            return not self._has_produced_output(handle)
        return False

    def _should_skip_step(self, step_key: str) -> bool:
        step = self.get_step_by_key(step_key)
        for step_input in step.step_inputs:
            # Blocking asset checks gate downstream on check failure (a yielded
            # result with passed=False and ERROR severity), not on the absence
            # of a result. Asset-check outputs are therefore tracked separately
            # from regular outputs here and never contribute to skip-propagation
            # on absence; their absence is logged instead.
            gating_dep_handles = []
            check_dep_handles = []
            for source_handle in step_input.get_step_output_handle_dependencies():
                step_output = self._plan.get_step_output(source_handle)
                if step_output.properties.asset_check_key is not None:
                    check_dep_handles.append(source_handle)
                else:
                    gating_dep_handles.append(source_handle)

            missing_gating_handles = [
                h for h in gating_dep_handles if self._finished_without_output(h)
            ]
            missing_check_handles = [
                h for h in check_dep_handles if self._finished_without_output(h)
            ]

            for source_handle in missing_check_handles:
                step_output = self._plan.get_step_output(source_handle)
                check_key = check.not_none(step_output.properties.asset_check_key)
                logger.warning(
                    f"Blocking asset check {check_key.to_user_string()!r} emitted no result "
                    f"in step {source_handle.step_key!r}; downstream step {step_key!r} "
                    f"will proceed without gating on it."
                )

            if missing_gating_handles:
                if (
                    # for the FromMultipleSources case (aka fan-in), we only skip if all sources
                    # are missing. for other cases, we skip if any source is missing
                    not isinstance(step_input.source, FromMultipleSources)
                    or (len(missing_gating_handles) == len(gating_dep_handles))
                ):
                    self._skipped_deps[step_key] = [
                        f"{h.step_key}.{h.output_name}" for h in missing_gating_handles
                    ]
                    return True
        return False

    def _all_upstream_outputs_failed_or_abandoned(self, step_key: str) -> bool:
        failed_or_abandoned_steps = self._failed | self._abandoned
        # check that all upstream outputs have failed or been abandoned
        step = self.get_step_by_key(step_key)
        for step_input in step.step_inputs:
            if any(
                source_handle not in self._step_outputs
                and source_handle.step_key in failed_or_abandoned_steps
                for source_handle in step_input.get_step_output_handle_dependencies()
            ):
                return True
        return False

    def _has_produced_output(self, step_output_handle: StepOutputHandle) -> bool:
        # check if the step output has been produced by this run or any parent run
        if step_output_handle in self._step_outputs:
            return True
        elif step_output_handle.step_key in self._plan.step_keys_to_execute:
            # step will be executed in this run, so should wait for this run to
            # produce the output instead of looking at past runs
            return False

        # this case can happen if the original run was executed with AFTER_UPSTREAM_OUTPUTS
        parent_state = self._plan.known_state.parent_state
        while parent_state is not None:
            if step_output_handle in parent_state.produced_outputs:
                return True
            parent_state = cast("PastExecutionState | None", parent_state.parent_state)
        return False

    def _all_upstream_outputs_produced(self, step_key: str) -> bool:
        # check that all upstream outputs have been emitted
        step = self.get_step_by_key(step_key)
        for step_input in step.step_inputs:
            if any(
                not self._has_produced_output(source_handle)
                for source_handle in step_input.get_step_output_handle_dependencies()
            ):
                return False
        return True

    def _update(self) -> None:
        """Moves steps from _pending to _executable / _pending_skip / _pending_retry
        as a function of what has been _completed.
        """
        new_steps_to_execute: list[str] = []
        new_steps_to_skip: list[str] = []
        new_steps_to_abandon: list[str] = []

        if self._new_dynamic_mappings:
            new_step_deps = self._plan.resolve(self._completed_dynamic_outputs)
            for step_key, deps in new_step_deps.items():
                self._pending[step_key] = deps

            self._new_dynamic_mappings = False

        resolved_steps = self._success | self._skipped | self._failed | self._abandoned
        for step_key, depends_on_steps in self._pending.items():
            # traditional behavior, wait for all upstream steps before executing
            if self._step_dependency_config.require_upstream_step_success:
                if depends_on_steps.issubset(resolved_steps):
                    if self._should_skip_step(step_key):
                        new_steps_to_skip.append(step_key)
                    elif depends_on_steps.intersection(self._failed | self._abandoned):
                        new_steps_to_abandon.append(step_key)
                    else:
                        new_steps_to_execute.append(step_key)
            # optional behavior, executes as soon as all upstream outputs are available
            else:
                if self._should_skip_step(step_key):
                    new_steps_to_skip.append(step_key)
                elif self._all_upstream_outputs_failed_or_abandoned(step_key):
                    new_steps_to_abandon.append(step_key)
                elif self._all_upstream_outputs_produced(step_key):
                    new_steps_to_execute.append(step_key)

        for key in new_steps_to_execute:
            self._executable.append(key)
            del self._pending[key]

        for key in new_steps_to_skip:
            self._pending_skip.append(key)
            del self._pending[key]

        for key in new_steps_to_abandon:
            self._pending_abandon.append(key)
            del self._pending[key]

        ready_to_retry = []
        tick_time = time.time()
        for key, at_time in self._waiting_to_retry.items():
            if tick_time >= at_time:
                ready_to_retry.append(key)

        for key in ready_to_retry:
            self._executable.append(key)
            del self._waiting_to_retry[key]

    def sleep_interval(self):
        now = time.time()
        intervals = []
        if self._waiting_to_retry:
            intervals.extend(t - now for t in self._waiting_to_retry.values())
        if (
            self._instance_concurrency_context
            and self._instance_concurrency_context.has_pending_claims()
        ):
            intervals.append(
                self._instance_concurrency_context.interval_to_next_pending_claim_check()
            )
        if intervals:
            return min(intervals)

        return 0

    def sleep_til_ready(self) -> None:
        sleep_amt = self.sleep_interval()
        if sleep_amt > 0:
            time.sleep(sleep_amt)

    def get_next_step(self) -> ExecutionStep | None:
        check.invariant(
            not self.is_complete(), "Can not call get_next_step when is_complete is True"
        )

        steps = self.get_steps_to_execute(limit=1)

        if not steps:
            return None

        return steps[0]

    def get_step_by_key(self, step_key: str) -> ExecutionStep:
        step = self._plan.get_step_by_key(step_key)
        return check.inst(step, ExecutionStep)

    def get_steps_to_execute(
        self,
        limit: int | None = None,
    ) -> Sequence[ExecutionStep]:
        check.invariant(
            self._context_guard,
            "ActiveExecution must be used as a context manager",
        )
        check.opt_int_param(limit, "limit")

        self._update()

        steps = sorted(
            [self.get_step_by_key(key) for key in self._executable],
            key=self._sort_key_fn,
        )

        run_scoped_concurrency_limits_counter = None
        if self._tag_concurrency_limits:
            in_flight_steps = [self.get_step_by_key(key) for key in self._in_flight]
            run_scoped_concurrency_limits_counter = TagConcurrencyLimitsCounter(
                self._tag_concurrency_limits,
                in_flight_steps,
            )

        batch: list[ExecutionStep] = []

        for step in steps:
            if limit is not None and len(batch) >= limit:
                break

            if (
                self._max_concurrent is not None
                and len(batch) + len(self._in_flight) >= self._max_concurrent
            ):
                break

            if run_scoped_concurrency_limits_counter:
                if run_scoped_concurrency_limits_counter.is_blocked(step):
                    continue

            if run_scoped_concurrency_limits_counter:
                run_scoped_concurrency_limits_counter.update_counters_with_launched_item(step)

            # fallback to fetching from tags for backwards compatibility
            concurrency_key = _pool_key_for_step(step)
            if concurrency_key and self._instance_concurrency_context:
                try:
                    step_priority = int(step.tags.get(PRIORITY_TAG, 0))
                except ValueError:
                    step_priority = 0

                if not self._instance_concurrency_context.claim(
                    concurrency_key, step.key, step_priority
                ):
                    continue

            batch.append(step)

        for step in batch:
            self._in_flight.add(step.key)
            self._executable.remove(step.key)
            self._prep_for_dynamic_outputs(step)

        return batch

    def get_steps_to_skip(self) -> Sequence[ExecutionStep]:
        self._update()

        steps = []
        steps_to_skip = list(self._pending_skip)
        for key in steps_to_skip:
            step = self.get_step_by_key(key)
            steps.append(step)
            self._in_flight.add(key)
            self._pending_skip.remove(key)
            self._gathering_dynamic_outputs  # noqa: B018
            self._skip_for_dynamic_outputs(step)

        return sorted(steps, key=self._sort_key_fn)

    def get_steps_to_abandon(self) -> Sequence[ExecutionStep]:
        self._update()

        steps = []
        steps_to_abandon = list(self._pending_abandon)
        for key in steps_to_abandon:
            steps.append(self.get_step_by_key(key))
            self._in_flight.add(key)
            self._pending_abandon.remove(key)

        return sorted(steps, key=self._sort_key_fn)

    def plan_events_iterator(
        self, job_context: PlanExecutionContext | PlanOrchestrationContext
    ) -> Iterator[DagsterEvent]:
        """Process all steps that can be skipped and abandoned, to a fixed point."""
        # The skip and abandon phases each run to a fixed point on their own, but
        # resolving one phase can unblock steps in the other (e.g. abandoning a step
        # can make a downstream step skippable), so both phases repeat until an
        # iteration processes nothing. Every processed step leaves the pending sets
        # permanently, so this loop always terminates.
        while True:
            processed_step = False

            steps_to_skip = self.get_steps_to_skip()
            while steps_to_skip:
                processed_step = True
                for step in steps_to_skip:
                    step_context = job_context.for_step(step)
                    step_context.log.info(
                        f"Skipping step {step.key} due to skipped dependencies:"
                        f" {self._skipped_deps[step.key]}."
                    )
                    yield DagsterEvent.step_skipped_event(step_context)

                    self.mark_skipped(step.key)

                steps_to_skip = self.get_steps_to_skip()

            steps_to_abandon = self.get_steps_to_abandon()
            while steps_to_abandon:
                processed_step = True
                for step in steps_to_abandon:
                    step_context = job_context.for_step(step)
                    failed_inputs: list[str] = []
                    for step_input in step.step_inputs:
                        failed_inputs.extend(self._failed.intersection(step_input.dependency_keys))

                    abandoned_inputs: list[str] = []
                    for step_input in step.step_inputs:
                        abandoned_inputs.extend(
                            self._abandoned.intersection(step_input.dependency_keys)
                        )

                    step_context.log.error(
                        "Dependencies for step {step}{fail_str}{abandon_str}. Not executing.".format(
                            step=step.key,
                            fail_str=f" failed: {failed_inputs}" if failed_inputs else "",
                            abandon_str=(
                                f" were not executed: {abandoned_inputs}"
                                if abandoned_inputs
                                else ""
                            ),
                        )
                    )
                    self.mark_abandoned(step.key)

                steps_to_abandon = self.get_steps_to_abandon()

            if not processed_step:
                break

    def mark_failed(self, step_key: str) -> None:
        self._failed.add(step_key)
        self._mark_complete(step_key)

    def mark_success(self, step_key: str) -> None:
        self._success.add(step_key)
        self._mark_complete(step_key)
        self._resolve_any_dynamic_outputs(step_key)

    def mark_suspended(self, step_key: str) -> None:
        self._suspended.add(step_key)
        self._mark_complete(step_key)

    def mark_skipped(self, step_key: str) -> None:
        self._skipped.add(step_key)
        self._mark_complete(step_key)
        self._resolve_any_dynamic_outputs(step_key)

    def mark_abandoned(self, step_key: str) -> None:
        self._abandoned.add(step_key)
        self._mark_complete(step_key)

    def mark_interrupted(self) -> None:
        self._interrupted = True

    def check_for_interrupts(self) -> bool:
        return pop_captured_interrupt()

    def mark_up_for_retry(self, step_key: str, at_time: float | None = None) -> None:
        check.invariant(
            not self._retry_mode.disabled,
            f"Attempted to mark {step_key} as up for retry but retries are disabled",
        )
        check.opt_float_param(at_time, "at_time")

        # if retries are enabled - queue this back up
        if self._retry_mode.enabled:
            if at_time:
                self._waiting_to_retry[step_key] = at_time
            else:
                self._pending[step_key] = self._plan.get_executable_step_deps()[step_key]

        elif self._retry_mode.deferred:
            # do not attempt to execute again
            self._abandoned.add(step_key)

        self._retry_state.mark_attempt(step_key)

        self._mark_complete(step_key)

    def _mark_complete(self, step_key: str) -> None:
        check.invariant(
            step_key in self._in_flight,
            f"Attempted to mark step {step_key} as complete that was not known to be in flight",
        )
        self._in_flight.remove(step_key)

    def handle_event(self, dagster_event: DagsterEvent) -> None:
        check.inst_param(dagster_event, "dagster_event", DagsterEvent)

        step_key = cast("str", dagster_event.step_key)
        if dagster_event.is_step_failure:
            self.mark_failed(step_key)
            if self._instance_concurrency_context:
                self._instance_concurrency_context.free_step(step_key)
        elif dagster_event.is_resource_init_failure:
            # Resources are only initialized without a step key in the
            # in-process case, and resource initalization happens before the
            # ActiveExecution object is created.
            check.invariant(
                dagster_event.step_key is not None,
                "Resource init failure was reported during execution without a step key.",
            )
            if self._instance_concurrency_context:
                self._instance_concurrency_context.free_step(step_key)
        elif dagster_event.is_step_success:
            self.mark_success(step_key)
            if self._instance_concurrency_context:
                self._instance_concurrency_context.free_step(step_key)
        elif dagster_event.is_step_suspended:
            self.mark_suspended(step_key)
            if self._instance_concurrency_context:
                self._instance_concurrency_context.free_step(step_key)
        elif dagster_event.is_step_skipped:
            # Skip events are generated by this class. They should not be sent via handle_event
            raise DagsterInvariantViolationError(
                f"Step {step_key} was reported as skipped from outside the ActiveExecution."
            )
        elif dagster_event.is_step_up_for_retry:
            self.mark_up_for_retry(
                step_key,
                (
                    time.time() + dagster_event.step_retry_data.seconds_to_wait
                    if dagster_event.step_retry_data.seconds_to_wait
                    else None
                ),
            )
            if self._instance_concurrency_context:
                self._instance_concurrency_context.free_step(step_key)
        elif dagster_event.is_step_resumed:
            # Within one worker a suspended step is never handed out again, so this only fires while
            # replaying a log in which a later worker picked the step up.
            if step_key in self._suspended:
                self._suspended.discard(step_key)
                self._in_flight.add(step_key)
        elif dagster_event.is_successful_output:
            event_specific_data = cast("StepOutputData", dagster_event.event_specific_data)
            self.mark_step_produced_output(event_specific_data.step_output_handle)
            if dagster_event.step_output_data.step_output_handle.mapping_key:
                check.not_none(
                    self._gathering_dynamic_outputs[step_key][
                        dagster_event.step_output_data.step_output_handle.output_name
                    ],
                ).append(dagster_event.step_output_data.step_output_handle.mapping_key)

    def verify_complete(self, job_context: IPlanContext, step_key: str) -> None:
        """Ensure that a step has reached a terminal state, if it has not mark it as an unexpected failure."""
        if step_key in self._in_flight:
            job_context.log.error(
                f"Step {step_key} finished without success or failure event. Downstream steps will not"
                " execute."
            )
            self.mark_unknown_state(step_key)

    # factored out for test
    def mark_unknown_state(self, step_key: str) -> None:
        # note the step so that we throw upon plan completion
        self._unknown_state.add(step_key)
        # mark as abandoned so downstream tasks do not execute
        self.mark_abandoned(step_key)

    # factored out for test
    def mark_step_produced_output(self, step_output_handle: StepOutputHandle) -> None:
        self._step_outputs.add(step_output_handle)

    def is_complete(self) -> bool:
        """True when nothing more can run in this process: every step is resolved, or the only
        steps left are waiting on a suspended step.
        """
        return self._no_steps_in_progress and (
            len(self._pending) == 0
            or self._pending.keys() <= self._steps_waiting_on_suspended_steps()
        )

    @property
    def _no_steps_in_progress(self) -> bool:
        return (
            len(self._in_flight) == 0
            and len(self._executable) == 0
            and len(self._pending_skip) == 0
            and len(self._pending_retry) == 0
            and len(self._pending_abandon) == 0
            and len(self._waiting_to_retry) == 0
            and (
                not self._instance_concurrency_context
                or not self._instance_concurrency_context.has_pending_claims()
            )
        )

    @property
    def retry_state(self) -> RetryState:
        return self._retry_state

    @property
    def has_in_flight_steps(self) -> bool:
        return len(self._in_flight) > 0

    def get_known_state(self) -> KnownExecutionState:
        return KnownExecutionState(
            previous_retry_attempts=self._retry_state.snapshot_attempts(),
            dynamic_mappings=dict(self._completed_dynamic_outputs),
            ready_outputs=self._step_outputs,
            step_output_versions=self._plan.known_state.step_output_versions,
            parent_state=self._plan.known_state.parent_state,
            retries_before_suspending=self._plan.known_state.retries_before_suspending,
            outputs_before_suspending=self._plan.known_state.outputs_before_suspending,
        )

    def _prep_for_dynamic_outputs(self, step: ExecutionStep):
        dyn_outputs = [step_out for step_out in step.step_outputs if step_out.is_dynamic]
        if dyn_outputs:
            self._gathering_dynamic_outputs[step.key] = {out.name: [] for out in dyn_outputs}

    def _skip_for_dynamic_outputs(self, step: ExecutionStep):
        dyn_outputs = [step_out for step_out in step.step_outputs if step_out.is_dynamic]
        if dyn_outputs:
            # place None to indicate the dynamic output was skipped, different than having 0 entries
            self._gathering_dynamic_outputs[step.key] = {out.name: None for out in dyn_outputs}

    def _resolve_any_dynamic_outputs(self, step_key: str) -> None:
        if step_key in self._gathering_dynamic_outputs:
            step = self.get_step_by_key(step_key)
            completed_mappings: dict[str, Sequence[str] | None] = {}
            for output_name, mappings in self._gathering_dynamic_outputs[step_key].items():
                # if no dynamic outputs were returned and the output was marked is_required=False
                # set to None to indicate a skip should occur
                if not mappings and not step.step_output_dict[output_name].is_required:
                    completed_mappings[output_name] = None
                else:
                    completed_mappings[output_name] = mappings

            self._completed_dynamic_outputs[step_key] = completed_mappings
            self._new_dynamic_mappings = True

    def rebuild_from_events(
        self, dagster_events: Iterable[DagsterEvent]
    ) -> Generator[DagsterEvent, None, Sequence[ExecutionStep]]:
        """Replay events to rebuild the execution state and continue after a failure.

        Yields each event as it is replayed, so the caller can stream a run's whole log through
        without holding it in memory.

        Returns a list of steps that are possibly in flight. Current status of the event log implies
        that the previous run worker might have crashed before launching these steps, or it may have
        launched them but they have yet to report a STEP_START event.
        """
        self.get_steps_to_execute()

        for event in dagster_events:
            yield event
            if (
                event.step_key in self._waiting_to_retry
                and event.event_type in _EVENTS_OF_A_STARTED_ATTEMPT
            ):
                # The log shows the retry started, so its wait is over. A wait the log ends in
                # starts again in full.
                self._waiting_to_retry[event.step_key] = 0
                self.get_steps_to_execute()
            if event.is_step_suspended:
                # A replayed suspension keeps the step's concurrency slot: the step runs again in
                # this worker, or is still running in the worker that resumed it.
                self.mark_suspended(check.not_none(event.step_key))
            else:
                self.handle_event(event)
            self.get_steps_to_execute()

        # A suspended step runs again on resume: whoever resumed the run decided the step can
        # continue, so its next attempt starts from the top as a resumed attempt.
        for step_key in list(self._suspended):
            self._pending[step_key] = self._plan.get_executable_step_deps()[step_key]
            self._suspended.discard(step_key)

        return [self.get_step_by_key(step_key) for step_key in self._in_flight]

    def concurrency_event_iterator(
        self, plan_context: PlanExecutionContext | PlanOrchestrationContext
    ) -> Iterator[DagsterEvent]:
        if not self._instance_concurrency_context:
            return

        pending_claims = self._instance_concurrency_context.pending_claim_steps()
        for step_key in pending_claims:
            last_messaged_timestamp = self._messaged_concurrency_slots.get(step_key)
            if (
                not last_messaged_timestamp
                or time.time() - last_messaged_timestamp > CONCURRENCY_CLAIM_MESSAGE_INTERVAL
            ):
                step = self.get_step_by_key(step_key)
                step_context = plan_context.for_step(step)
                pool = check.inst(_pool_key_for_step(step), str)
                self._messaged_concurrency_slots[step_key] = time.time()
                is_initial_message = last_messaged_timestamp is None
                yield DagsterEvent.step_concurrency_blocked(
                    step_context, pool, initial=is_initial_message
                )
