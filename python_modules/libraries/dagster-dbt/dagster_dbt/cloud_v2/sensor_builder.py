from collections.abc import Iterator, Sequence
from datetime import timedelta

from dagster import (
    AssetCheckEvaluation,
    AssetCheckKey,
    AssetKey,
    AssetMaterialization,
    AssetObservation,
    DefaultSensorStatus,
    SensorDefinition,
    SensorEvaluationContext,
    SensorResult,
    _check as check,
    sensor,
)
from dagster._core.definitions.repository_definition.repository_definition import (
    RepositoryDefinition,
)
from dagster._grpc.client import DEFAULT_SENSOR_GRPC_TIMEOUT
from dagster._record import record
from dagster._serdes import deserialize_value, serialize_value
from dagster._time import datetime_from_timestamp, get_current_datetime
from dagster_shared.serdes import whitelist_for_serdes

from dagster_dbt.cloud_v2.resources import DAGSTER_ADHOC_PREFIX, DbtCloudWorkspace
from dagster_dbt.cloud_v2.run_handler import (
    COMPLETED_AT_TIMESTAMP_METADATA_KEY,
    DbtCloudJobRunResults,
)
from dagster_dbt.cloud_v2.types import DbtCloudRun
from dagster_dbt.compat import NodeStatus
from dagster_dbt.dagster_dbt_translator import DagsterDbtTranslator

MAIN_LOOP_TIMEOUT_SECONDS = DEFAULT_SENSOR_GRPC_TIMEOUT - 20
DEFAULT_DBT_CLOUD_SENSOR_INTERVAL_SECONDS = 30
START_LOOKBACK_SECONDS = 60  # Lookback one minute in time for the initial setting of the cursor.


@record
class BatchResult:
    idx: int
    asset_events: Sequence[AssetMaterialization | AssetCheckEvaluation]


@whitelist_for_serdes
@record
class DbtCloudPollingSensorCursor:
    """A cursor that stores the last effective timestamp and offset."""

    finished_at_lower_bound: float | None = None
    finished_at_upper_bound: float | None = None
    offset: int | None = None


def materializations_from_batch_iter(
    context: SensorEvaluationContext,
    finished_at_lower_bound: float,
    finished_at_upper_bound: float,
    offset: int,
    workspace: DbtCloudWorkspace,
    dagster_dbt_translator: DagsterDbtTranslator,
) -> Iterator[BatchResult]:
    client = workspace.get_client()
    workspace_data = workspace.get_or_fetch_workspace_data()

    # Build a set of all adhoc job IDs to filter out Dagster-triggered runs.
    # This includes the current adhoc job pool and any stale adhoc jobs from a
    # previous naming convention that still exist in dbt Cloud.
    adhoc_job_ids = {
        job["id"]
        for job in workspace_data.jobs
        if (job.get("name") or "").startswith(DAGSTER_ADHOC_PREFIX)
    }
    adhoc_job_ids.update(workspace_data.adhoc_job_ids)

    total_processed_runs = 0
    while True:
        latest_offset = total_processed_runs + offset
        runs, total_runs = client.get_runs_batch(
            project_id=workspace.project_id,
            environment_id=workspace.environment_id,
            finished_at_lower_bound=datetime_from_timestamp(finished_at_lower_bound),
            finished_at_upper_bound=datetime_from_timestamp(finished_at_upper_bound),
            offset=latest_offset,
        )
        if len(runs) == 0:
            context.log.info("Received no runs. Breaking.")
            return
        context.log.info(
            f"Processing {len(runs)}/{total_runs} runs for dbt Cloud "
            f"project {workspace.project_id} and environment {workspace.environment_id}..."
        )
        for i, run_details in enumerate(runs):
            run = DbtCloudRun.from_run_details(run_details=run_details)

            if run.job_definition_id in adhoc_job_ids:
                context.log.info(f"Run {run.id} was triggered by Dagster. Continuing.")
                continue

            run_artifacts = client.list_run_artifacts(run_id=run.id)
            if "run_results.json" not in run_artifacts:
                context.log.info(
                    f"Run {run.id} does not have a run_results.json artifact. Continuing."
                )
                continue

            run_results = DbtCloudJobRunResults.from_run_results_json(
                run_results_json=client.get_run_results_json(run_id=run.id)
            )
            events = run_results.to_default_asset_events(
                client=workspace.get_client(),
                manifest=workspace_data.manifest,
                dagster_dbt_translator=dagster_dbt_translator,
            )
            # Include dbt test results as check evaluations.
            batch_events: list[AssetMaterialization | AssetCheckEvaluation] = [
                event
                for event in events
                if isinstance(event, AssetMaterialization)
                or (isinstance(event, AssetCheckEvaluation) and not _is_skipped(event))
            ]
            mat_count = sum(1 for e in batch_events if isinstance(e, AssetMaterialization))
            context.log.info(
                f"Found {mat_count} materializations and {len(batch_events) - mat_count} "
                f"check evaluations for {run.id}"
            )
            # Yield even when empty so the caller's offset advances past this run.
            yield BatchResult(idx=i + latest_offset, asset_events=batch_events)
        total_processed_runs += len(runs)
        context.log.info(
            f"Processed {total_processed_runs}/{total_runs} runs for dbt Cloud "
            f"project {workspace.project_id} and environment {workspace.environment_id}..."
        )
        if total_processed_runs == total_runs:
            context.log.info("Processed all runs. Breaking.")
            return


def _is_skipped(event: AssetCheckEvaluation) -> bool:
    status = event.metadata.get("status")
    return status is not None and status.value == NodeStatus.Skipped


def sorted_asset_events(
    asset_events: Sequence[AssetMaterialization | AssetObservation | AssetCheckEvaluation],
    repository_def: RepositoryDefinition,
) -> list[AssetMaterialization | AssetObservation | AssetCheckEvaluation]:
    """Sort asset events by toposort order, then end date.

    Keys outside the asset graph sort last instead of raising. The sensor filters them out
    first, so this is only a safeguard.
    """
    topo_aks = repository_def.asset_graph.toposorted_asset_keys
    topo_index = {key: i for i, key in enumerate(topo_aks)}
    unknown_index = len(topo_aks)
    return sorted(
        asset_events,
        key=lambda event: (
            topo_index.get(event.asset_key, unknown_index),
            event.metadata[COMPLETED_AT_TIMESTAMP_METADATA_KEY].value,
        ),
    )


def build_dbt_cloud_polling_sensor(
    *,
    workspace: DbtCloudWorkspace,
    dagster_dbt_translator: DagsterDbtTranslator | None = None,
    minimum_interval_seconds: int = DEFAULT_DBT_CLOUD_SENSOR_INTERVAL_SECONDS,
    default_sensor_status: DefaultSensorStatus | None = None,
) -> SensorDefinition:
    """The constructed sensor polls the dbt Cloud Workspace for activity, and inserts asset events into Dagster's event log.

    Args:
        workspace (DbtCloudWorkspace): The dbt Cloud workspace to poll for runs.
        dagster_dbt_translator (Optional[DagsterDbtTranslator], optional): The translator to use
            to convert dbt Cloud content into :py:class:`dagster.AssetSpec`.
            Defaults to :py:class:`DagsterDbtTranslator`.
        minimum_interval_seconds (int, optional): The minimum interval in seconds between sensor runs. Defaults to 30.
        default_sensor_status (Optional[DefaultSensorStatus], optional): The default status of the sensor.

    Returns:
        Definitions: A `SensorDefinitions` object.
    """
    dagster_dbt_translator = dagster_dbt_translator or DagsterDbtTranslator()

    @sensor(
        name=f"dbt_cloud_{workspace.credentials.account_id}_{workspace.project_id}_{workspace.environment_id}__run_status_sensor",
        description=(
            f"dbt Cloud polling sensor for account {workspace.credentials.account_id}, "
            f"project {workspace.project_id} and environment {workspace.environment_id}"
        ),
        minimum_interval_seconds=minimum_interval_seconds,
        default_status=default_sensor_status or DefaultSensorStatus.RUNNING,
    )
    def dbt_cloud_run_sensor(context: SensorEvaluationContext) -> SensorResult:
        """Sensor to report materialization events for each asset as new runs come in."""
        context.log.info(
            f"Running sensor for dbt Cloud account {workspace.credentials.account_id}, "
            f"project {workspace.project_id} and environment {workspace.environment_id}"
        )
        try:
            cursor = (
                deserialize_value(context.cursor, DbtCloudPollingSensorCursor)
                if context.cursor
                else DbtCloudPollingSensorCursor()
            )
        except Exception as e:
            context.log.info(f"Failed to interpret cursor. Starting from scratch. Error: {e}")
            cursor = DbtCloudPollingSensorCursor()
        current_date = get_current_datetime()
        current_offset = cursor.offset or 0
        finished_at_lower_bound = (
            cursor.finished_at_lower_bound
            or (current_date - timedelta(seconds=START_LOOKBACK_SECONDS)).timestamp()
        )
        finished_at_upper_bound = cursor.finished_at_upper_bound or current_date.timestamp()
        sensor_iter = materializations_from_batch_iter(
            context=context,
            finished_at_lower_bound=finished_at_lower_bound,
            finished_at_upper_bound=finished_at_upper_bound,
            offset=current_offset,
            workspace=workspace,
            dagster_dbt_translator=dagster_dbt_translator,
        )

        all_asset_events: list[AssetMaterialization | AssetCheckEvaluation] = []
        latest_offset = current_offset
        repository_def = check.not_none(context.repository_def)
        batch_result = None
        while get_current_datetime() - current_date < timedelta(seconds=MAIN_LOOP_TIMEOUT_SECONDS):
            batch_result = next(sensor_iter, None)
            if batch_result is None:
                context.log.info("Received no batch result. Breaking.")
                break
            all_asset_events.extend(batch_result.asset_events)
            latest_offset = batch_result.idx

        if batch_result is not None:
            new_cursor = DbtCloudPollingSensorCursor(
                finished_at_lower_bound=finished_at_lower_bound,
                finished_at_upper_bound=finished_at_upper_bound,
                offset=latest_offset + 1,
            )
        else:
            # We have completed iteration for this range
            new_cursor = DbtCloudPollingSensorCursor(
                finished_at_lower_bound=finished_at_upper_bound,
                finished_at_upper_bound=None,
                offset=0,
            )

        context.update_cursor(serialize_value(new_cursor))

        context.log.info(
            f"Exiting sensor for dbt Cloud account {workspace.credentials.account_id}, "
            f"project {workspace.project_id} and environment {workspace.environment_id}"
        )
        asset_graph = repository_def.asset_graph
        known_asset_events = []
        unknown_keys: set[AssetKey | AssetCheckKey] = set()
        for event in all_asset_events:
            # A check evaluation needs both its check and the check's asset defined here.
            if isinstance(event, AssetCheckEvaluation) and not asset_graph.has(
                event.asset_check_key
            ):
                unknown_keys.add(event.asset_check_key)
            elif not asset_graph.has(event.asset_key):
                unknown_keys.add(event.asset_key)
            else:
                known_asset_events.append(event)
        if unknown_keys:
            context.log.warning(
                "Dropping events for keys not defined in this code location: "
                + ", ".join(sorted(key.to_user_string() for key in unknown_keys))
            )
        return SensorResult(
            asset_events=sorted_asset_events(known_asset_events, repository_def),
        )

    return dbt_cloud_run_sensor
