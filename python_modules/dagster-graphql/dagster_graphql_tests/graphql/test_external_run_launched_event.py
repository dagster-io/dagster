import dagster as dg
from dagster._core.definitions.external_run_connection import ExternalRunConnection
from dagster._core.definitions.launch_handle import ExternalRunLaunchHandle
from dagster._core.execution.external_run import materialize_externally
from dagster_graphql.test.utils import define_out_of_process_context, execute_dagster_graphql


class FakeConnection(ExternalRunConnection):
    """Launches nothing; the handle it returns is what the event records."""

    engine_name = "fake"

    def launch(self, context, *, idempotency_key: str) -> ExternalRunLaunchHandle:
        return self.launch_handle(
            context,
            external_run_id="abc-123",
            external_run_url="http://fake.example/runs/abc-123",
            extras={"deployment": "refresh-orders/demo"},
        )

    def poll(self, handle):
        raise NotImplementedError

    def fetch_result(self, context, handle):
        raise NotImplementedError

    def cancel(self, handle):
        raise NotImplementedError


class FakeEngine(dg.ConfigurableResource):
    def get_external_run_connection(self) -> FakeConnection:
        return FakeConnection()


@dg.multi_asset(specs=[dg.AssetSpec("external_table")], required_resource_keys={"fake"})
def external_asset(context: dg.AssetExecutionContext):
    yield from materialize_externally(context, context.resources.fake)


defs = dg.Definitions(
    assets=[external_asset], resources={"fake": FakeEngine()}, executor=dg.in_process_executor
)


RUN_EVENTS_QUERY = """
query RunEventsQuery($runId: ID!) {
  runOrError(runId: $runId) {
    __typename
    ... on Run {
      eventConnection {
        events {
          __typename
          ... on ExecutionStepSuspendedEvent {
            stepKey
            markerStart
            markerEnd
          }
          ... on ExternalRunResultFetchedEvent {
            message
            stepKey
            eventType
            handle {
              engine
              externalId
            }
          }
          ... on ExternalRunLaunchedEvent {
            message
            stepKey
            eventType
            label
            description
            assetKeys {
              path
            }
            handle {
              engine
              externalId
              url
            }
            metadataEntries {
              label
              ... on TextMetadataEntry {
                text
              }
              ... on UrlMetadataEntry {
                url
              }
            }
          }
        }
      }
    }
  }
}
"""


def test_external_run_events_and_suspension_render_in_run_logs():
    with dg.instance_for_test(overrides={"suspended_runs": {"enabled": True}}) as instance:
        result = defs.resolve_implicit_global_asset_job_def().execute_in_process(instance=instance)
        # What a resumed attempt writes once it has read the result.
        [launch] = instance.all_logs(
            result.run_id, of_type=dg.DagsterEventType.EXTERNAL_RUN_LAUNCHED
        )
        instance.report_dagster_event(
            dg.DagsterEvent.external_run_result_fetched(
                result.job_def.name,
                "external_asset",
                launch.get_dagster_event().external_run_launched_data.handle,
            ),
            result.run_id,
        )

        with define_out_of_process_context(__file__, "defs", instance) as context:
            gql_result = execute_dagster_graphql(
                context, RUN_EVENTS_QUERY, variables={"runId": result.run_id}
            )

    assert not gql_result.errors, gql_result.errors
    events = gql_result.data["runOrError"]["eventConnection"]["events"]

    # The attempt ends with the step suspended, which opens the "suspended" marker.
    [suspended] = [e for e in events if e["__typename"] == "ExecutionStepSuspendedEvent"]
    assert suspended == {
        "__typename": "ExecutionStepSuspendedEvent",
        "stepKey": "external_asset",
        "markerStart": "suspended",
        "markerEnd": None,
    }
    assert not any(e["__typename"] == "ExecutionStepSuccessEvent" for e in events)

    [event] = [e for e in events if e["__typename"] == "ExternalRunLaunchedEvent"]
    assert event["message"] == "Launched external run abc-123 via fake."
    assert event["stepKey"] == "external_asset"
    assert event["eventType"] == "EXTERNAL_RUN_LAUNCHED"
    assert event["label"] == "external_table"
    assert event["description"] == event["message"]
    assert event["assetKeys"] == [{"path": ["external_table"]}]
    assert event["handle"] == {
        "engine": "fake",
        "externalId": "abc-123",
        "url": "http://fake.example/runs/abc-123",
    }
    assert {entry["label"]: entry for entry in event["metadataEntries"]} == {
        "engine": {"label": "engine", "text": "fake"},
        "external_id": {"label": "external_id", "text": "abc-123"},
        "url": {"label": "url", "url": "http://fake.example/runs/abc-123"},
        "deployment": {"label": "deployment", "text": "refresh-orders/demo"},
    }

    [fetched] = [e for e in events if e["__typename"] == "ExternalRunResultFetchedEvent"]
    assert fetched == {
        "__typename": "ExternalRunResultFetchedEvent",
        "message": "Fetched the result of external run abc-123 from fake.",
        "stepKey": "external_asset",
        "eventType": "EXTERNAL_RUN_RESULT_FETCHED",
        "handle": {"engine": "fake", "externalId": "abc-123"},
    }
