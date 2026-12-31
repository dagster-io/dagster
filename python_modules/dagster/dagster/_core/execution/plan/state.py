from collections import defaultdict
from collections.abc import Iterator, Mapping, Sequence
from typing import TYPE_CHECKING, Any, NamedTuple, Optional, TypeAlias, cast

from dagster_shared.serdes.serdes import (
    FieldSerializer,
    UnknownSerdesValue,
    UnpackContext,
    WhitelistMap,
    pack_value,
)

import dagster._check as check
from dagster._core.errors import (
    DagsterExecutionPlanSnapshotNotFoundError,
    DagsterInvariantViolationError,
    DagsterRunNotFoundError,
)
from dagster._core.events import DagsterEventType
from dagster._core.execution.plan.handle import StepHandle, UnresolvedStepHandle
from dagster._core.execution.plan.inputs import (
    FromPendingDynamicStepOutput,
    FromUnresolvedMultipleSources,
    FromUnresolvedStepOutput,
)
from dagster._core.execution.plan.outputs import StepOutputHandle
from dagster._core.execution.plan.step import ResolvedFromDynamicStepHandle
from dagster._core.execution.retries import RetryState
from dagster._core.instance import DagsterInstance
from dagster._core.storage.dagster_run import DagsterRun, DagsterRunStatus
from dagster._serdes import whitelist_for_serdes

if TYPE_CHECKING:
    from dagster._core.events.log import EventLogEntry
    from dagster._core.execution.plan.plan import StepHandleUnion
    from dagster._core.snap.execution_plan_snapshot import ExecutionStepSnap


@whitelist_for_serdes
class PastExecutionState(
    NamedTuple(
        "_PastExecutionState",
        [
            ("run_id", str),
            ("produced_outputs", set[StepOutputHandle]),
            # PastExecutionState, but no cycles allowed in NT
            ("parent_state", object | None),
        ],
    )
):
    """Information relevant to execution about the parent run, notably which outputs
    were produced by which run ids, allowing for the proper ones to be loaded.
    """

    def __new__(
        cls,
        run_id: str,
        produced_outputs: set[StepOutputHandle],
        parent_state: Optional["PastExecutionState"],
    ):
        return super().__new__(
            cls,
            check.str_param(run_id, "run_id"),
            check.set_param(produced_outputs, "produced_outputs", StepOutputHandle),
            check.opt_inst_param(parent_state, "parent_state", PastExecutionState),
        )

    def get_parent_state(self) -> Optional["PastExecutionState"]:
        return cast("PastExecutionState | None", self.parent_state)


# Previously, step_output_versions was stored as a list of StepOutputVersionData objects. It
# would have to be converted to a dict for use. The sole purpose of the `StepOutputVersion` objects
# was to make the dict key-value pairs serializable. Using a custom field serializer allows us to
# avoid this extra complexity.
class StepOutputVersionSerializer(FieldSerializer):
    def pack(
        self, value: Mapping[StepOutputHandle, str], whitelist_map: WhitelistMap, descent_path: str
    ) -> Sequence[dict[str, Any]]:
        return [
            {
                "__class__": "StepOutputVersionData",  # this class no longer exists
                "step_output_handle": pack_value(
                    k, whitelist_map, f"{descent_path}.{k.step_key}/{k.output_name}"
                ),
                "version": v,
            }
            for k, v in value.items()
        ]

    def unpack(  # ty: ignore[incompatible-method-override]
        self,
        value: Sequence[UnknownSerdesValue],
        whitelist_map: WhitelistMap,
        context: UnpackContext,
    ) -> Mapping[StepOutputHandle, str]:
        mapping: dict[StepOutputHandle, str] = {}
        for unknown_serdes_value in value:
            item = unknown_serdes_value.value
            step_output_handle = cast("StepOutputHandle", item["step_output_handle"])
            version = cast("str", item["version"])
            mapping[step_output_handle] = version
            context.clear_ignored_unknown_values(unknown_serdes_value)
        return mapping


@whitelist_for_serdes(
    field_serializers={"step_output_versions": StepOutputVersionSerializer},
    skip_when_empty_fields={"retries_before_suspending", "outputs_before_suspending"},
)
class KnownExecutionState(
    NamedTuple(
        "_KnownExecutionState",
        [
            # step_key -> count
            ("previous_retry_attempts", Mapping[str, int]),
            # step_key -> output_name -> mapping_keys
            ("dynamic_mappings", Mapping[str, Mapping[str, Sequence[str] | None]]),
            # step_output_handle -> version
            ("step_output_versions", Mapping[StepOutputHandle, str]),
            ("ready_outputs", set[StepOutputHandle]),
            ("parent_state", PastExecutionState | None),
            # step_key -> retry count, for steps whose last attempt ended with STEP_SUSPENDED: the
            # attempt on that retry count resumes the step, and later retries restart it
            ("retries_before_suspending", Mapping[str, int]),
            # step_key -> names of the outputs a suspended step produced since its last retry: the
            # attempt that picks the step up does not produce them again
            ("outputs_before_suspending", Mapping[str, Sequence[str]]),
        ],
    )
):
    """A snapshot for the parts of an on going execution that need to be handed down when delegating
    step execution to another machine/process. This includes things like previous retries and
    resolved dynamic outputs.
    """

    def __new__(
        cls,
        previous_retry_attempts: Mapping[str, int] | None = None,
        dynamic_mappings: Mapping[str, Mapping[str, Sequence[str] | None]] | None = None,
        step_output_versions: Mapping[StepOutputHandle, str] | None = None,
        ready_outputs: set[StepOutputHandle] | None = None,
        parent_state: PastExecutionState | None = None,
        retries_before_suspending: Mapping[str, int] | None = None,
        outputs_before_suspending: Mapping[str, Sequence[str]] | None = None,
    ):
        dynamic_mappings = check.opt_mapping_param(
            dynamic_mappings,
            "dynamic_mappings",
            key_type=str,
            value_type=dict,
        )
        # some old payloads (0.15.0 -> 0.15.6) were persisted with [None] mapping_keys
        # in dynamic_mappings, so can't assert [str] here in __new__.

        return super().__new__(
            cls,
            check.opt_mapping_param(
                previous_retry_attempts,
                "previous_retry_attempts",
                key_type=str,
                value_type=int,
            ),
            dynamic_mappings,
            check.opt_mapping_param(
                step_output_versions,
                "step_output_versions",
                key_type=StepOutputHandle,
            ),
            check.opt_set_param(ready_outputs, "ready_outputs", StepOutputHandle),
            check.opt_inst_param(parent_state, "parent_state", PastExecutionState),
            # A dict, which skip_when_empty_fields omits when empty, so the snapshots of runs that
            # never suspend are unchanged.
            dict(
                check.opt_mapping_param(
                    retries_before_suspending,
                    "retries_before_suspending",
                    key_type=str,
                    value_type=int,
                )
            ),
            {
                step_key: sorted(output_names)
                for step_key, output_names in check.opt_mapping_param(
                    outputs_before_suspending, "outputs_before_suspending", key_type=str
                ).items()
            },
        )

    def get_retry_state(self) -> RetryState:
        return RetryState(self.previous_retry_attempts)

    def update_for_step_selection(self, step_keys_to_execute) -> "KnownExecutionState":
        dynamic_mappings_to_use = {
            step_key: self.dynamic_mappings[step_key]
            for step_key in self.dynamic_mappings.keys()
            if step_key not in step_keys_to_execute
        }
        return self._replace(
            dynamic_mappings=dynamic_mappings_to_use,
        )

    @staticmethod
    def build_resume_retry_reexecution(
        instance: DagsterInstance,
        parent_run: DagsterRun,
    ) -> tuple[Sequence[str], "KnownExecutionState"]:
        if parent_run.status not in (DagsterRunStatus.FAILURE, DagsterRunStatus.CANCELED):
            raise DagsterInvariantViolationError(
                "Cannot reexecute from failure a run that is not failed or canceled",
            )

        steps_to_retry, known_state = _derive_state_from_logs(instance, parent_run)
        return steps_to_retry, known_state.update_for_step_selection(steps_to_retry)

    @staticmethod
    def build_for_suspended_run_resume(
        instance: DagsterInstance,
        run: DagsterRun,
    ) -> tuple[Sequence[str], "KnownExecutionState"]:
        """Build what a worker needs to resume a suspended run.

        Returns:
        - The steps to execute: the suspended steps and the steps downstream of them. Steps that
          already finished are left out.
        - The known state, which records which steps suspended, so their next attempt starts
          with STEP_RESUMED instead of STEP_START, how many times each step was retried, so a
          resumed retry keeps its retry number, and which outputs each suspended step produced
          since its last retry.
        """
        steps, known_state = _derive_state_from_logs(instance, run)
        suspended_step_keys, ready_outputs, retry_attempts = _suspended_steps(instance, run.run_id)
        outputs_before_suspending: dict[str, list[str]] = {}
        for handle in ready_outputs:
            outputs_before_suspending.setdefault(handle.step_key, []).append(handle.output_name)
        return steps, known_state.update_for_step_selection(steps)._replace(
            retries_before_suspending={
                key: retry_attempts.get(key, 0) for key in suspended_step_keys
            },
            previous_retry_attempts=retry_attempts,
            # so the steps that depend on these outputs are not skipped
            ready_outputs=ready_outputs,
            # Kept apart from ready_outputs, to which the step-delegating executor's replay adds
            # the outputs of attempts that failed before a retry.
            outputs_before_suspending=outputs_before_suspending,
        )

    @staticmethod
    def build_for_reexecution(
        instance: DagsterInstance,
        parent_run: DagsterRun,
    ) -> "KnownExecutionState":
        _, known_state = _derive_state_from_logs(instance, parent_run)
        return known_state


def _suspended_steps(
    instance: DagsterInstance, run_id: str
) -> tuple[Sequence[str], set[StepOutputHandle], Mapping[str, int]]:
    """Steps whose most recent attempt ended with STEP_SUSPENDED, the outputs they produced
    since their last retry, and how many times each step in the run was retried.
    """
    suspended: set[str] = set()
    outputs: dict[str, set[StepOutputHandle]] = {}
    retry_attempts: dict[str, int] = {}
    for record in _all_logs_by_page(
        instance,
        run_id,
        of_type={
            DagsterEventType.STEP_SUSPENDED,
            DagsterEventType.STEP_SUCCESS,
            DagsterEventType.STEP_FAILURE,
            DagsterEventType.STEP_SKIPPED,
            DagsterEventType.STEP_OUTPUT,
            DagsterEventType.STEP_UP_FOR_RETRY,
        },
    ):
        step_key = record.step_key
        if not step_key:
            continue
        if record.dagster_event_type == DagsterEventType.STEP_UP_FOR_RETRY:
            retry_attempts[step_key] = retry_attempts.get(step_key, 0) + 1
            # a retry restarts the step, so it produces every output again
            outputs.pop(step_key, None)
        elif record.dagster_event_type == DagsterEventType.STEP_OUTPUT:
            outputs.setdefault(step_key, set()).add(
                record.get_dagster_event().step_output_data.step_output_handle
            )
        elif record.dagster_event_type == DagsterEventType.STEP_SUSPENDED:
            suspended.add(step_key)
        else:
            suspended.discard(step_key)
    keys = sorted(suspended)
    return keys, set().union(*(outputs.get(key, set()) for key in keys)), retry_attempts


def _all_logs_by_page(
    instance: DagsterInstance, run_id: str, of_type: set[DagsterEventType]
) -> Iterator["EventLogEntry"]:
    """A run's logs of the given types, read until the storage reports no more.

    The Dagster+ storage caps a read that has no limit, so a single read can miss the end of a
    long log.
    """
    cursor = None
    while True:
        connection = instance.get_records_for_run(run_id, cursor=cursor, of_type=of_type)
        for record in connection.records:
            yield record.event_log_entry
        # a cursor that does not advance would otherwise loop forever
        if not connection.has_more or connection.cursor == cursor:
            return
        cursor = connection.cursor


TrackingDict: TypeAlias = dict[str, set["StepHandleUnion"]]


def _copy_from_tracking_dict(
    dst: TrackingDict,
    src: TrackingDict,
    handle: "StepHandleUnion",
) -> None:
    if isinstance(handle, ResolvedFromDynamicStepHandle):
        key = handle.unresolved_form.to_key()
    else:
        key = handle.to_key()
    check.invariant(key in src)
    dst[key].update(src[key])


def _update_tracking_dict(tracking: TrackingDict, handle: "StepHandleUnion") -> None:
    if isinstance(handle, ResolvedFromDynamicStepHandle):
        tracking[handle.unresolved_form.to_key()].add(handle)
    else:
        tracking[handle.to_key()].add(handle)


def _in_tracking_dict(handle: "StepHandleUnion", tracking: TrackingDict) -> bool:
    if isinstance(handle, ResolvedFromDynamicStepHandle):
        unresolved_key = handle.unresolved_form.to_key()
        if unresolved_key in tracking:
            return handle in tracking[unresolved_key]
        else:
            return False
    else:
        return handle.to_key() in tracking


def _mapping_keys_for_unresolved_step(
    step_snap: "ExecutionStepSnap",
    dynamic_outputs: Mapping[str, Mapping[str, Sequence[str] | None]],
    initial_dynamic_mappings: Mapping[str, Mapping[str, Sequence[str] | None]],
) -> Sequence[str]:
    """The mapping keys an unresolved step resolves to, taken from the dynamic output its inputs
    depend on. Mappings observed in the run's logs take precedence over the mappings the run
    inherited from its parent in its initial known state.
    """
    mapping_keys: list[str] = []
    for step_input in step_snap.inputs:
        source = step_input.source
        if isinstance(
            source,
            (
                FromPendingDynamicStepOutput,
                FromUnresolvedStepOutput,
                FromUnresolvedMultipleSources,
            ),
        ):
            step_mappings = dynamic_outputs.get(
                source.resolved_by_step_key,
                initial_dynamic_mappings.get(source.resolved_by_step_key, {}),
            )
            for mapping_key in step_mappings.get(source.resolved_by_output_name) or []:
                if mapping_key not in mapping_keys:
                    mapping_keys.append(mapping_key)
    return mapping_keys


def _derive_state_of_past_run(
    instance: DagsterInstance,
    parent_run: DagsterRun,
) -> tuple[Sequence[str], Mapping[str, Mapping[str, Sequence[str] | None]], set[StepOutputHandle]]:
    from dagster._core.remote_representation.external import RemoteExecutionPlan

    check.inst_param(instance, "instance", DagsterInstance)
    check.opt_inst_param(parent_run, "parent_run", DagsterRun)

    parent_run_id = parent_run.run_id
    parent_run_logs = _all_logs_by_page(
        instance,
        parent_run_id,
        of_type={
            DagsterEventType.STEP_START,
            DagsterEventType.STEP_FAILURE,
            DagsterEventType.STEP_SUCCESS,
            DagsterEventType.STEP_OUTPUT,
            DagsterEventType.STEP_SKIPPED,
            DagsterEventType.RESOURCE_INIT_FAILURE,
        },
    )

    execution_plan_snapshot = instance.get_execution_plan_snapshot(
        check.not_none(parent_run.execution_plan_snapshot_id)
    )

    # storage returns None for a missing snapshot despite the annotation
    if not execution_plan_snapshot:  # ty: ignore[redundant-condition]
        raise DagsterExecutionPlanSnapshotNotFoundError(
            f"Could not load execution plan snapshot for run {parent_run_id}"
        )

    execution_plan = RemoteExecutionPlan(execution_plan_snapshot=execution_plan_snapshot)

    output_set: set[StepOutputHandle] = set()
    observed_dynamic_outputs: dict[str, dict[str, list[str]]] = defaultdict(
        lambda: defaultdict(list)
    )

    # keep track of steps with dicts that point:
    # * step_key -> set(step_handle) in the normal case
    # * unresolved_step_key -> set(resolved_step_handle, ...) for dynamic outputs
    all_steps_in_parent_run_logs: TrackingDict = defaultdict(set)
    failed_steps_in_parent_run_logs: TrackingDict = defaultdict(set)
    successful_steps_in_parent_run_logs: TrackingDict = defaultdict(set)
    interrupted_steps_in_parent_run_logs: TrackingDict = defaultdict(set)
    skipped_steps_in_parent_run_logs: TrackingDict = defaultdict(set)

    for record in parent_run_logs:
        if record.dagster_event and record.dagster_event.step_handle:
            step_handle = record.dagster_event.step_handle
            _update_tracking_dict(all_steps_in_parent_run_logs, step_handle)

            if record.dagster_event_type == DagsterEventType.STEP_FAILURE:
                _update_tracking_dict(failed_steps_in_parent_run_logs, step_handle)

            if record.dagster_event_type == DagsterEventType.RESOURCE_INIT_FAILURE:
                _update_tracking_dict(failed_steps_in_parent_run_logs, step_handle)

            if record.dagster_event_type == DagsterEventType.STEP_SUCCESS:
                _update_tracking_dict(successful_steps_in_parent_run_logs, step_handle)

            if record.dagster_event_type == DagsterEventType.STEP_SKIPPED:
                _update_tracking_dict(skipped_steps_in_parent_run_logs, step_handle)

            if record.dagster_event_type == DagsterEventType.STEP_OUTPUT:
                output_data = record.get_dagster_event().step_output_data
                if output_data.mapping_key:
                    observed_dynamic_outputs[record.step_key][output_data.output_name].append(  # type: ignore
                        output_data.mapping_key
                    )
                output_set.add(output_data.step_output_handle)

    for step_set in all_steps_in_parent_run_logs.values():
        for step_handle in step_set:
            if (
                not _in_tracking_dict(step_handle, failed_steps_in_parent_run_logs)
                and not _in_tracking_dict(step_handle, successful_steps_in_parent_run_logs)
                and not _in_tracking_dict(step_handle, skipped_steps_in_parent_run_logs)
            ):
                _update_tracking_dict(interrupted_steps_in_parent_run_logs, step_handle)

    # expand type to allow filling in None mappings for skips
    dynamic_outputs = cast("dict[str, dict[str, list[str] | None]]", observed_dynamic_outputs)
    initial_dynamic_mappings = (
        execution_plan_snapshot.initial_known_state.dynamic_mappings
        if execution_plan_snapshot.initial_known_state
        else {}
    )
    to_retry: TrackingDict = defaultdict(set)
    execution_deps = execution_plan.execution_deps()
    for step_snap in execution_plan.topological_steps():
        step_key = step_snap.key
        step_handle = StepHandle.parse_from_key(step_snap.key)

        if parent_run.step_keys_to_execute and step_snap.key not in parent_run.step_keys_to_execute:
            continue

        # A skipped mapped instance does not mean all of its siblings were skipped.
        if _in_tracking_dict(step_handle, skipped_steps_in_parent_run_logs) and (
            not isinstance(step_handle, UnresolvedStepHandle)
            or step_handle in skipped_steps_in_parent_run_logs[step_key]
        ):
            continue

        for output in step_snap.outputs:
            if output.properties.is_dynamic:
                if step_key in dynamic_outputs and output.name in dynamic_outputs[step_key]:
                    continue
                elif step_key in successful_steps_in_parent_run_logs:
                    if output.properties.is_required:
                        dynamic_outputs[step_key][output.name] = []
                    else:
                        dynamic_outputs[step_key][output.name] = None
                elif step_key in skipped_steps_in_parent_run_logs:
                    dynamic_outputs[step_key][output.name] = None

        if _in_tracking_dict(step_handle, failed_steps_in_parent_run_logs):
            _copy_from_tracking_dict(to_retry, failed_steps_in_parent_run_logs, step_handle)

        # Interrupted steps can occur when graceful cleanup from a step failure fails to run,
        # and a step failure event is not generated
        if _in_tracking_dict(step_handle, interrupted_steps_in_parent_run_logs):
            _copy_from_tracking_dict(to_retry, interrupted_steps_in_parent_run_logs, step_handle)

        step_dep_keys = execution_deps[step_key]

        # Missing steps did not execute, e.g. when a run was terminated
        if (not _in_tracking_dict(step_handle, all_steps_in_parent_run_logs)) and not (
            isinstance(step_handle, UnresolvedStepHandle)
            and any(
                (
                    key in skipped_steps_in_parent_run_logs
                    or key in successful_steps_in_parent_run_logs
                )
                for key in step_dep_keys
            )
        ):
            _update_tracking_dict(to_retry, step_handle)

        retrying_dep_keys = step_dep_keys.intersection(to_retry.keys())

        # this step is downstream of a step we are about to retry
        if retrying_dep_keys:
            for retrying_key in retrying_dep_keys:
                # If this step and its ancestor are both downstream of a dynamic output,
                # add resolved instances of this step for the retrying mapping keys
                if isinstance(step_handle, UnresolvedStepHandle) and all(
                    isinstance(handle, ResolvedFromDynamicStepHandle)
                    for handle in to_retry[retrying_key]
                ):
                    for resolved_handle in to_retry[retrying_key]:
                        _update_tracking_dict(
                            to_retry,
                            step_handle.resolve(resolved_handle.mapping_key),  # type: ignore  # (must be ResolvedFromDynamicStepHandle)
                        )

                else:
                    _update_tracking_dict(to_retry, step_handle)

        # A mapped step may have started only some of the instances produced by its
        # dynamic output. Include the remaining instances, unless a retrying dependency
        # already requires the entire unresolved step to run again.
        if isinstance(step_handle, UnresolvedStepHandle) and step_handle not in to_retry.get(
            step_key, set()
        ):
            for mapping_key in _mapping_keys_for_unresolved_step(
                step_snap, dynamic_outputs, initial_dynamic_mappings
            ):
                resolved_handle = step_handle.resolve(mapping_key)
                if not _in_tracking_dict(resolved_handle, all_steps_in_parent_run_logs):
                    _update_tracking_dict(to_retry, resolved_handle)

    steps_to_retry = [
        step_handle.to_key() for step_set in to_retry.values() for step_handle in step_set
    ]

    return steps_to_retry, dynamic_outputs, output_set


def _derive_state_from_logs(
    instance: DagsterInstance,
    parent_run: DagsterRun,
) -> tuple[Sequence[str], "KnownExecutionState"]:
    # recursively build parent state chain

    def _create_parent_state(target_run):
        steps_to_retry, dynamic_outputs, output_set = _derive_state_of_past_run(
            instance, target_run
        )
        parent_parent_run = None
        if target_run.parent_run_id:
            run = instance.get_run_by_id(target_run.parent_run_id)
            if not run:
                raise DagsterRunNotFoundError(
                    f"Could not load ancestor run {target_run.parent_run_id} for re-execution",
                    invalid_run_id=target_run.parent_run_id,
                )
            parent_parent_run, parent_dynamic_outputs, _ = _create_parent_state(run)
            dynamic_outputs = {**parent_dynamic_outputs, **dynamic_outputs}

        return (
            PastExecutionState(
                target_run.run_id,
                output_set,
                parent_parent_run,
            ),
            dynamic_outputs,
            steps_to_retry,
        )

    parent_state, dynamic_mappings, steps_to_retry = _create_parent_state(parent_run)

    return steps_to_retry, KnownExecutionState(
        previous_retry_attempts={},  # no need to calculate these for re-execution
        dynamic_mappings=dynamic_mappings,
        step_output_versions=None,
        ready_outputs=None,
        parent_state=parent_state,
    )
