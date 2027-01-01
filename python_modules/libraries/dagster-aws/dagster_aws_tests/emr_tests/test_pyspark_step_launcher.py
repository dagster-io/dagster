import os
from unittest import mock

import pytest
from dagster import DagsterEvent, EventLogEntry, build_init_resource_context
from dagster._core.execution.plan.objects import StepSuccessData

from dagster_aws.emr import EmrError
from dagster_aws.emr.pyspark_step_launcher import EmrPySparkStepLauncher, emr_pyspark_step_launcher

EVENTS = [
    EventLogEntry(
        run_id="1",
        error_info=None,
        level=20,
        user_message="foo",
        timestamp=1.0,
        dagster_event=DagsterEvent(event_type_value="STEP_START", job_name="foo"),
    ),
    EventLogEntry(
        run_id="1",
        error_info=None,
        level=20,
        user_message="bar",
        timestamp=2.0,
        dagster_event=None,
    ),
    EventLogEntry(
        run_id="1",
        error_info=None,
        level=20,
        user_message="baz",
        timestamp=3.0,
        dagster_event=DagsterEvent(
            event_type_value="STEP_SUCCESS",
            job_name="foo",
            event_specific_data=StepSuccessData(duration_ms=2.0),
        ),
    ),
]


@mock.patch(
    "dagster_aws.emr.emr.EmrJobRunner.is_emr_step_complete", side_effect=[False, False, True]
)
@mock.patch(
    "dagster_aws.emr.pyspark_step_launcher.EmrPySparkStepLauncher.read_events",
    side_effect=[EVENTS[0:1], [], EVENTS[0:3]],
)
def test_wait_for_completion(_mock_is_emr_step_complete, _mock_read_events):
    launcher = EmrPySparkStepLauncher(
        region_name="",
        staging_bucket="",
        staging_prefix="",
        wait_for_logs=False,
        action_on_failure="",
        cluster_id="",
        spark_config={},
        local_job_package_path="",
        deploy_local_job_package=False,
    )
    yielded_events = list(
        launcher.wait_for_completion(mock.MagicMock(), None, None, None, None, check_interval=0)
    )
    assert yielded_events == [event.dagster_event for event in EVENTS if event.is_dagster_event]


@pytest.mark.parametrize("step_failed", [False, True])
def test_log_retrieval_failure_preserves_step_outcome(step_failed):
    launcher = EmrPySparkStepLauncher(
        region_name="us-west-1",
        staging_bucket="bucket",
        staging_prefix="prefix",
        wait_for_logs=True,
        action_on_failure="CANCEL_AND_WAIT",
        cluster_id="j-123",
        spark_config={},
        local_job_package_path="",
        deploy_local_job_package=False,
    )
    context = mock.MagicMock()
    step_error = EmrError("EMR step failed")
    with (
        mock.patch("dagster_aws.emr.pyspark_step_launcher.boto3.resource"),
        mock.patch.object(
            launcher,
            "wait_for_completion",
            side_effect=step_error if step_failed else None,
            return_value=iter([EVENTS[-1].dagster_event]),
        ),
        mock.patch.object(
            launcher.emr_job_runner,
            "retrieve_logs_for_step_id",
            side_effect=EmrError("EMR log file did not appear on S3 after waiting"),
        ) as retrieve_logs,
    ):
        events = launcher.wait_for_completion_and_log("run1", "step1", "s-123", context)
        if step_failed:
            with pytest.raises(EmrError) as exc:
                list(events)
            assert exc.value is step_error
        else:
            assert list(events) == [EVENTS[-1].dagster_event]

    retrieve_logs.assert_called_once_with(context.log, "j-123", "s-123")
    context.log.warning.assert_called_once()
    assert "s-123" in context.log.warning.call_args.args[0]


def test_emr_pyspark_step_launcher_legacy_arguments():
    mock_config = {
        "local_job_package_path": os.path.abspath(os.path.dirname(__file__)),
        "cluster_id": "123",
        "staging_bucket": "bucket",
        "region_name": "us-west-1",
    }

    with pytest.raises(Exception):
        emr_pyspark_step_launcher(
            build_init_resource_context(
                config={
                    **mock_config,
                    "local_pipeline_package_path": "path",
                }
            )
        )

    with pytest.raises(Exception):
        emr_pyspark_step_launcher(
            build_init_resource_context(
                config={
                    **mock_config,
                    "deploy_local_job_package": True,
                    "deploy_local_pipeline_package": True,
                }
            )
        )

    with pytest.raises(Exception):
        emr_pyspark_step_launcher(
            build_init_resource_context(
                config={
                    **mock_config,
                    "s3_job_package_path": "path",
                    "s3_pipeline_package_path": "path",
                }
            )
        )

    assert emr_pyspark_step_launcher(
        build_init_resource_context(
            config={
                **mock_config,
                "deploy_local_job_package": True,
            }
        )
    )


def test_emr_step_def_uses_configured_s3_job_package_path():
    launcher = EmrPySparkStepLauncher(
        region_name="us-west-1",
        staging_bucket="bucket",
        staging_prefix="prefix",
        wait_for_logs=False,
        action_on_failure="CANCEL_AND_WAIT",
        cluster_id="j-123",
        spark_config={},
        local_job_package_path=os.path.abspath(os.path.dirname(__file__)),
        deploy_local_job_package=False,
        s3_job_package_path="s3://configured/code.zip",
    )

    args = launcher._get_emr_step_def("run1", "step1", "op1")["HadoopJarStep"]["Args"]  # noqa: SLF001

    assert "--py-files" in args
    assert args[args.index("--py-files") + 1] == "s3://configured/code.zip"


def test_emr_step_def_omits_py_files_when_code_is_preinstalled():
    launcher = EmrPySparkStepLauncher(
        region_name="us-west-1",
        staging_bucket="bucket",
        staging_prefix="prefix",
        wait_for_logs=False,
        action_on_failure="CANCEL_AND_WAIT",
        cluster_id="j-123",
        spark_config={},
        local_job_package_path=os.path.abspath(os.path.dirname(__file__)),
        deploy_local_job_package=False,
    )

    args = launcher._get_emr_step_def("run1", "step1", "op1")["HadoopJarStep"]["Args"]  # noqa: SLF001

    assert "--py-files" not in args
