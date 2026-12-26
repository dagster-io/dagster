from types import SimpleNamespace
from typing import TYPE_CHECKING, Any

import boto3
import botocore.waiter
import pytest
from botocore.exceptions import WaiterError
from dagster import DagsterInstance, asset, materialize, open_pipes_session
from dagster._core.execution.context.compute import AssetExecutionContext
from dagster._core.instance_for_test import instance_for_test
from dagster._core.pipes.utils import PipesEnvContextInjector, PipesTempFileMessageReader

from dagster_aws.pipes import PipesCloudWatchMessageReader, PipesEMRClient, PipesS3MessageReader
from dagster_aws.pipes.clients.utils import WaiterConfig
from dagster_aws_tests.pipes_tests.utils import _MOTO_SERVER_URL, _S3_TEST_BUCKET

if TYPE_CHECKING:
    from mypy_boto3_emr import EMRClient


@pytest.fixture
def emr_client(moto_server) -> "EMRClient":
    return boto3.client("emr", region_name="us-east-1", endpoint_url=_MOTO_SERVER_URL)


@pytest.fixture
def pipes_emr_client(emr_client, s3_client) -> PipesEMRClient:
    return PipesEMRClient(
        client=emr_client,
        message_reader=PipesS3MessageReader(bucket=_S3_TEST_BUCKET, client=s3_client),
    )


def test_emr_enrich_params(pipes_emr_client: "PipesEMRClient"):
    @asset
    def my_asset(context: AssetExecutionContext, pipes_emr_client: PipesEMRClient):
        message_reader = PipesCloudWatchMessageReader()
        context_injector = PipesEnvContextInjector()

        with open_pipes_session(
            context=context,
            message_reader=message_reader,
            context_injector=context_injector,
        ) as session:
            params = pipes_emr_client._enrich_params(  # noqa: SLF001
                session=session,
                params={
                    "Name": "test",
                    "ReleaseLabel": "emr-7.2.0-latest",
                    "LogUri": "s3://my-bucket/logs",
                    "Instances": {
                        "MasterInstanceType": "m5.xlarge",
                        "SlaveInstanceType": "m5.xlarge",
                        "InstanceCount": 2,
                    },
                    "Steps": [
                        {
                            "Name": "test",
                            "ActionOnFailure": "CONTINUE",
                            "HadoopJarStep": {
                                "Jar": "command-runner.jar",
                                "Args": ["spark-submit", "--version"],
                            },
                        }
                    ],
                    "Configurations": [],
                },
            )

            run_id_tag_injected = False

            for tag in params.get("Tags", []):
                if tag.get("Key") == "dagster/run-id":
                    run_id_tag_injected = True
                    assert tag.get("Value") == context.run_id

            assert run_id_tag_injected

            return session.get_results()

    with instance_for_test() as instance:
        materialize(
            [my_asset],
            resources={"pipes_emr_client": pipes_emr_client},
            instance=instance,
        )


MINUTE = 60
HOUR = 60 * MINUTE


class FakeEMRCluster:
    """Answers the calls of a real boto3 EMR client, so that the real botocore waiters run.

    `timeline` maps a time in seconds to the state the cluster enters. The clock only advances when
    a waiter sleeps.
    """

    def __init__(self, timeline: dict[int, str]):
        self.timeline = timeline
        self.now = 0
        self.calls: list[str] = []
        self.client = boto3.client("emr", region_name="us-east-1")
        self.client.meta.events.register("before-call.emr", self._respond)

    def sleep(self, seconds: int) -> None:
        self.now += seconds

    def _respond(self, model: Any, **_kwargs: Any) -> tuple[SimpleNamespace, dict[str, Any]]:
        self.calls.append(model.name)
        response = {}
        if model.name == "RunJobFlow":
            response = {"JobFlowId": "j-123"}
        elif model.name == "DescribeCluster":
            state = [state for start, state in self.timeline.items() if start <= self.now][-1]
            response = {"Cluster": {"Id": "j-123", "Status": {"State": state}}}
        return SimpleNamespace(status_code=200), response


def _materialize_on_fake_cluster(
    monkeypatch: pytest.MonkeyPatch,
    instance: DagsterInstance,
    cluster: FakeEMRCluster,
    run_job_flow_params: Any = None,
    **run_kwargs: Any,
):
    monkeypatch.setattr(botocore.waiter, "time", SimpleNamespace(sleep=cluster.sleep))

    @asset
    def emr_asset(context: AssetExecutionContext, pipes_emr_client: PipesEMRClient):
        return pipes_emr_client.run(
            context=context,
            run_job_flow_params=run_job_flow_params or {"Name": "test", "Instances": {}},
            **run_kwargs,
        ).get_materialize_result()

    client = PipesEMRClient(client=cluster.client, message_reader=PipesTempFileMessageReader())
    return materialize([emr_asset], resources={"pipes_emr_client": client}, instance=instance)


@pytest.mark.parametrize(
    "timeline",
    [
        pytest.param({0: "STARTING", 5 * MINUTE: "RUNNING", 3 * HOUR: "TERMINATED"}, id="long_job"),
        pytest.param(
            {0: "STARTING", 45 * MINUTE: "RUNNING", 50 * MINUTE: "TERMINATED"}, id="slow_start"
        ),
    ],
)
def test_emr_waits_longer_than_boto_default(monkeypatch, timeline):
    cluster = FakeEMRCluster(timeline)

    with instance_for_test() as instance:
        assert _materialize_on_fake_cluster(monkeypatch, instance, cluster).success

    assert cluster.now == max(timeline)


def test_emr_waiter_config_limits_wait(monkeypatch):
    cluster = FakeEMRCluster({0: "RUNNING"})

    with instance_for_test() as instance:
        with pytest.raises(WaiterError, match="ClusterTerminated failed: Max attempts exceeded"):
            _materialize_on_fake_cluster(
                monkeypatch,
                instance,
                cluster,
                waiter_config=WaiterConfig(Delay=60, MaxAttempts=5),
            )

    assert cluster.now == 4 * MINUTE
    # the job may still be healthy
    assert "TerminateJobFlows" not in cluster.calls


def test_emr_partial_waiter_config_keeps_default_max_attempts(monkeypatch):
    cluster = FakeEMRCluster({0: "RUNNING", 3 * HOUR: "TERMINATED"})

    with instance_for_test() as instance:
        assert _materialize_on_fake_cluster(
            monkeypatch, instance, cluster, waiter_config=WaiterConfig(Delay=60)
        ).success

    assert cluster.now == 3 * HOUR


@pytest.mark.parametrize(
    "params, warns",
    [
        ({"Instances": {"KeepJobFlowAliveWhenNoSteps": True}}, True),
        (
            {
                "Instances": {"KeepJobFlowAliveWhenNoSteps": True},
                "AutoTerminationPolicy": {"IdleTimeout": 3600},
            },
            False,
        ),
        ({"Instances": {"KeepJobFlowAliveWhenNoSteps": False}}, False),
    ],
)
def test_emr_warns_when_cluster_stays_alive(monkeypatch, params, warns):
    cluster = FakeEMRCluster({0: "RUNNING", MINUTE: "WAITING", 10 * MINUTE: "TERMINATED"})

    with instance_for_test() as instance:
        result = _materialize_on_fake_cluster(
            monkeypatch, instance, cluster, {"Name": "test", **params}
        )
        messages = [entry.user_message for entry in instance.all_logs(result.run_id)]

    assert any("KeepJobFlowAliveWhenNoSteps" in message for message in messages) == warns
