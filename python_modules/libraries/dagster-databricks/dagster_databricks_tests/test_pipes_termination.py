from unittest import mock

import pytest
from dagster import AssetExecutionContext, asset, materialize
from dagster._core.errors import DagsterExecutionInterruptedError
from dagster._core.pipes.utils import PipesTempFileContextInjector, PipesTempFileMessageReader
from dagster_databricks.pipes import PipesDatabricksClient, PipesDatabricksServerlessClient
from databricks.sdk import WorkspaceClient
from databricks.sdk.service import jobs

RUN_ID = 456


def _run(life_cycle_state: jobs.RunLifeCycleState) -> jobs.Run:
    return jobs.Run(run_id=RUN_ID, state=jobs.RunState(life_cycle_state=life_cycle_state))


@pytest.mark.parametrize(
    "forward_termination, stopped_state",
    [
        (True, jobs.RunLifeCycleState.TERMINATING),
        (True, jobs.RunLifeCycleState.TERMINATED),
        (True, jobs.RunLifeCycleState.SKIPPED),
        (True, jobs.RunLifeCycleState.INTERNAL_ERROR),
        (False, jobs.RunLifeCycleState.TERMINATED),
    ],
)
@pytest.mark.parametrize(
    "pipes_client_cls, client_kwargs",
    [
        (PipesDatabricksClient, {}),
        (PipesDatabricksServerlessClient, {"volume_path": "/Volumes/test/tmp"}),
    ],
)
def test_run_interrupted(
    pipes_client_cls,
    client_kwargs,
    forward_termination: bool,
    stopped_state: jobs.RunLifeCycleState,
):
    workspace_client = mock.MagicMock(spec=WorkspaceClient)
    workspace_client.jobs.submit.return_value.bind.return_value = {"run_id": RUN_ID}
    workspace_client.jobs.get_run.side_effect = [
        DagsterExecutionInterruptedError(),
        _run(jobs.RunLifeCycleState.RUNNING),
        _run(stopped_state),
        # not reached: only read if the interruption is swallowed and run metadata is fetched
        _run(stopped_state),
    ]
    pipes_client = pipes_client_cls(
        client=workspace_client,
        context_injector=PipesTempFileContextInjector(),
        message_reader=PipesTempFileMessageReader(),
        poll_interval_seconds=0,
        forward_termination=forward_termination,
        **client_kwargs,
    )
    task = jobs.SubmitTask(
        task_key="task",
        existing_cluster_id="cluster",
        notebook_task=jobs.NotebookTask(notebook_path="/notebook"),
    )

    @asset
    def databricks_asset(context: AssetExecutionContext):
        return pipes_client.run(context=context, task=task).get_materialize_result()

    result = materialize([databricks_asset], raise_on_error=False)

    # An interrupted run must not be recorded as a successful materialization.
    assert not result.success
    assert not result.asset_materializations_for_node("databricks_asset")
    failure = result.failure_data_for_node("databricks_asset")
    assert failure and failure.error
    assert failure.error.cls_name == "DagsterExecutionInterruptedError"

    if forward_termination:
        workspace_client.jobs.cancel_run.assert_called_once_with(RUN_ID)
        # one interrupted poll, then polls until the canceled run stops executing
        assert workspace_client.jobs.get_run.call_count == 3
    else:
        workspace_client.jobs.cancel_run.assert_not_called()
        assert workspace_client.jobs.get_run.call_count == 1
