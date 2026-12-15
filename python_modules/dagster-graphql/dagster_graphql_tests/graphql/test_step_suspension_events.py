import dagster as dg
from dagster._core.definitions.job_base import InMemoryJob
from dagster._core.execution.api import execute_run_iterator
from dagster._core.execution.resume_mode import ResumeMode
from dagster_graphql.test.utils import define_out_of_process_context, execute_dagster_graphql

# Stands in for work outside the run; the step suspends until it is "COMPLETED".
EXTERNAL_STATE = {"state": "RUNNING"}


@dg.asset
def waits_on_external(context: dg.AssetExecutionContext):
    if EXTERNAL_STATE["state"] == "COMPLETED":
        return dg.MaterializeResult()
    context.get_step_execution_context().set_suspend_on_exit()


defs = dg.Definitions(assets=[waits_on_external], executor=dg.in_process_executor)


RUN_EVENTS_QUERY = """
query RunEventsQuery($runId: ID!) {
  runOrError(runId: $runId) {
    __typename
    ... on Run {
      stepStats {
        attempts {
          key
        }
        markers {
          key
        }
      }
      eventConnection {
        events {
          __typename
          ... on MessageEvent {
            eventType
          }
          ... on StepEvent {
            stepKey
          }
          ... on MarkerEvent {
            markerStart
            markerEnd
          }
        }
      }
    }
  }
}
"""


def test_suspended_and_resumed_steps_render_in_run_logs():
    EXTERNAL_STATE["state"] = "RUNNING"
    job_def = defs.resolve_implicit_global_asset_job_def()
    with dg.instance_for_test() as instance:
        result = job_def.execute_in_process(instance=instance)
        run = instance.get_run_by_id(result.run_id)
        assert run is not None and run.status == dg.DagsterRunStatus.SUSPENDED

        EXTERNAL_STATE["state"] = "COMPLETED"
        list(
            execute_run_iterator(
                InMemoryJob(job_def), run, instance, resume_mode=ResumeMode.SUSPENSION
            )
        )

        with define_out_of_process_context(__file__, "defs", instance) as context:
            gql_result = execute_dagster_graphql(
                context, RUN_EVENTS_QUERY, variables={"runId": result.run_id}
            )

    assert not gql_result.errors, gql_result.errors
    events = gql_result.data["runOrError"]["eventConnection"]["events"]
    # The suspended attempt opens the "suspended" marker and the resumed one closes it.
    marker_events = [
        e
        for e in events
        if e["__typename"] in ("ExecutionStepSuspendedEvent", "ExecutionStepResumedEvent")
    ]
    assert marker_events == [
        {
            "__typename": "ExecutionStepSuspendedEvent",
            "eventType": "STEP_SUSPENDED",
            "stepKey": "waits_on_external",
            "markerStart": "suspended",
            "markerEnd": None,
        },
        {
            "__typename": "ExecutionStepResumedEvent",
            "eventType": "STEP_RESUMED",
            "stepKey": "waits_on_external",
            "markerStart": None,
            "markerEnd": "suspended",
        },
    ]
    # The step's box before the suspension is keyed, so the UI draws it as suspended.
    [step_stats] = gql_result.data["runOrError"]["stepStats"]
    assert step_stats["attempts"] == [{"key": "suspended"}, {"key": None}]
    assert {"key": "suspended"} in step_stats["markers"]
