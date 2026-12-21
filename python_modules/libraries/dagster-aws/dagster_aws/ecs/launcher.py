import json
import logging
import os
import uuid
import warnings
from collections import namedtuple
from collections.abc import Mapping, Sequence
from typing import TYPE_CHECKING, Any, Optional

if TYPE_CHECKING:
    from mypy_boto3_ecs import ECSClient
    from mypy_boto3_ecs.literals import RegionName

import boto3
from botocore.exceptions import ClientError
from dagster import (
    Array,
    DagsterRunStatus,
    Field,
    Noneable,
    Permissive,
    ScalarUnion,
    Shape,
    StringSource,
    _check as check,
)
from dagster._core.errors import DagsterInvariantViolationError
from dagster._core.events import EngineEventData
from dagster._core.instance import T_DagsterInstance
from dagster._core.launcher.base import (
    CheckRunHealthResult,
    LaunchRunContext,
    ResumeRunContext,
    RunLauncher,
    WorkerStatus,
)
from dagster._core.storage.dagster_run import DagsterRun
from dagster._core.storage.tags import HIDDEN_TAG_PREFIX, RUN_WORKER_ID_TAG
from dagster._grpc.types import ExecuteRunArgs, ResumeRunArgs
from dagster._serdes import ConfigurableClass
from dagster._serdes.config_class import ConfigurableClassData
from dagster._utils.backoff import backoff
from dagster._utils.tags import get_boolean_tag_value
from typing_extensions import Self

from dagster_aws.ecs.container_context import (
    SHARED_ECS_SCHEMA,
    SHARED_TASK_DEFINITION_FIELDS,
    EcsContainerContext,
)
from dagster_aws.ecs.tasks import (
    DagsterEcsTaskDefinitionConfig,
    get_current_ecs_task,
    get_current_ecs_task_metadata,
    get_task_definition_dict_from_current_task,
    get_task_kwargs_from_current_task,
)
from dagster_aws.ecs.utils import (
    RetryableEcsException,
    get_task_definition_family,
    get_task_logs,
    is_transient_task_stopped_reason,
    run_ecs_task,
    task_definitions_match,
)
from dagster_aws.secretsmanager import get_secrets_from_arns

Tags = namedtuple(
    "Tags",
    [
        "arn",
        "cluster",
        "task_definition_arn",
        "cpu",
        "memory",
        "region",
        "security_groups",
        "subnets",
        "assign_public_ip",
        "docker_image",
    ],
)

# Launching and resuming a run differ only in which of these the ECS task is handed.
RunContext = LaunchRunContext | ResumeRunContext
RunArgs = ExecuteRunArgs | ResumeRunArgs

RUNNING_STATUSES = [
    "PROVISIONING",
    "PENDING",
    "ACTIVATING",
    "RUNNING",
    "DEACTIVATING",
    "STOPPING",
    "DEPROVISIONING",
]
STOPPED_STATUSES = ["STOPPED"]

DEFAULT_WINDOWS_RESOURCES = {"cpu": "1024", "memory": "2048"}

DEFAULT_LINUX_RESOURCES = {"cpu": "256", "memory": "512"}

TAGS_TO_EXCLUDE_FROM_PROPAGATION = {"dagster/op_selection", "dagster/solid_selection"}

DEFAULT_REGISTER_TASK_DEFINITION_RETRIES = 5
DEFAULT_RUN_TASK_RETRIES = 5

if TYPE_CHECKING:
    from botocore.config import Config


class EcsRunLauncher(RunLauncher[T_DagsterInstance], ConfigurableClass):
    """RunLauncher that starts a task in ECS for each Dagster job run.

    Args:
        inst_data (Optional[ConfigurableClassData]): If not provided, defaults to None.
        task_definition: If not provided, defaults to None.
        container_name (str): If not provided, defaults to "run".
        secrets (Optional[list[str]]): If not provided, defaults to None.
        secrets_tag (str): If not provided, defaults to "dagster".
        env_vars (Optional[Sequence[str]]): If not provided, defaults to None.
        include_sidecars (bool): If not provided, defaults to False.
        use_current_ecs_task_config (bool): If not provided, defaults to True.
        run_task_kwargs (Optional[Mapping[str, Any]]): If not provided, defaults to None.
        run_resources (Optional[dict[str, Any]]): If not provided, defaults to None.
        run_ecs_tags (Optional[list[dict[str, Optional[str]]]]): If not provided, defaults to None.
        propagate_tags (Optional[dict[str, Any]]): If not provided, defaults to None.
        task_definition_prefix (str): If not provided, defaults to "run".

    """

    def __init__(
        self,
        inst_data: ConfigurableClassData | None = None,
        task_definition=None,
        container_name: str = "run",
        secrets: list[str] | None = None,
        secrets_tag: str = "dagster",
        env_vars: Sequence[str] | None = None,
        include_sidecars: bool = False,
        use_current_ecs_task_config: bool = True,
        run_task_kwargs: Mapping[str, Any] | None = None,
        run_resources: dict[str, Any] | None = None,
        run_ecs_tags: list[dict[str, str | None]] | None = None,
        propagate_tags: dict[str, Any] | None = None,
        task_definition_prefix: str = "run",
    ):
        self._inst_data = inst_data

        boto_client_config = self.get_boto_client_config()

        self.ecs = boto3.client("ecs", config=boto_client_config)
        self.ec2 = boto3.resource("ec2")
        self.secrets_manager = boto3.client("secretsmanager", config=boto_client_config)
        self.logs = boto3.client("logs", config=boto_client_config)

        self._task_definition_prefix = task_definition_prefix

        check.invariant(
            len(self._task_definition_prefix) <= 16,
            "Task definition prefix must be no more than 16 characters",
        )

        self.task_definition = None
        self.task_definition_dict = {}
        if isinstance(task_definition, str):
            self.task_definition = task_definition
        elif task_definition and "env" in task_definition:
            check.invariant(
                len(task_definition) == 1,
                "If `task_definition` is set to a dictionary with `env`, `env` must be the only"
                " key.",
            )
            env_var = task_definition["env"]
            self.task_definition = os.getenv(env_var)
            if not self.task_definition:
                raise Exception(
                    f"You have attempted to fetch the environment variable {env_var} which is not"
                    " set."
                )
        else:
            self.task_definition_dict = task_definition or {}

        self.container_name = container_name

        self.secrets: list[Any] = check.opt_list_param(secrets, "secrets")

        self.env_vars = check.opt_list_param(env_vars, "env_vars")

        if self.secrets and all(isinstance(secret, str) for secret in self.secrets):
            warnings.warn(
                "Setting secrets as a list of ARNs is deprecated. "
                "Secrets should instead follow the same structure as the ECS API: "
                "https://docs.aws.amazon.com/AmazonECS/latest/APIReference/API_Secret.html",
                DeprecationWarning,
            )
            self.secrets = [
                {"name": name, "valueFrom": value_from}
                for name, value_from in get_secrets_from_arns(
                    self.secrets_manager, self.secrets
                ).items()
            ]

        self.secrets_tags = [secrets_tag] if secrets_tag else []
        self.include_sidecars = include_sidecars

        if self.task_definition:
            task_definition = self.ecs.describe_task_definition(taskDefinition=self.task_definition)
            container_names = [
                container.get("name")
                for container in task_definition["taskDefinition"]["containerDefinitions"]
            ]
            check.invariant(
                container_name in container_names,
                f"Cannot override container '{container_name}' in task definition "
                f"'{self.task_definition}' because the container is not defined.",
            )
            self.task_definition = task_definition["taskDefinition"]["taskDefinitionArn"]

        self.use_current_ecs_task_config = check.opt_bool_param(
            use_current_ecs_task_config, "use_current_ecs_task_config"
        )

        self.run_task_kwargs = check.opt_mapping_param(run_task_kwargs, "run_task_kwargs")
        if run_task_kwargs:
            check.invariant(
                "taskDefinition" not in run_task_kwargs,
                "Use the `taskDefinition` config field to pass in a task definition to run.",
            )
            check.invariant(
                "overrides" not in run_task_kwargs,
                "Task overrides are set by the run launcher and cannot be set in run_task_kwargs.",
            )

            expected_keys = [
                key for key in self.ecs.meta.service_model.shape_for("RunTaskRequest").members
            ]

            for key in run_task_kwargs:
                check.invariant(
                    key in expected_keys, f"Found an unexpected key {key} in run_task_kwargs"
                )

        self.run_resources = check.opt_mapping_param(run_resources, "run_resources")

        self.run_ecs_tags = check.opt_sequence_param(run_ecs_tags, "run_ecs_tags")
        self.propagate_tags = check.opt_dict_param(
            propagate_tags,
            "propagate_tags",
            key_type=str,
            value_type=list,
        )
        if self.propagate_tags:
            check.invariant(
                list(self.propagate_tags.keys()) == ["allow_list"],
                "Only allow_list can be set for the propagate_tags config property",
            )
        if self.propagate_tags.get("allow_list"):
            # These tags are potentially very large and can cause ECS to fail to start a task. They also don't seem particularly useful in a task-tagging context
            check.invariant(
                TAGS_TO_EXCLUDE_FROM_PROPAGATION - set(self.propagate_tags.get("allow_list", []))
                == TAGS_TO_EXCLUDE_FROM_PROPAGATION,
                f"Cannot include {TAGS_TO_EXCLUDE_FROM_PROPAGATION} in allow_list",
            )

        self._current_task_metadata = None
        self._current_task = None
        self._ecs_clients: dict[RegionName, ECSClient] = {}

    def get_boto_client_config(self) -> Optional["Config"]:
        return None

    def _get_ecs_client(self, region: Optional["RegionName"] = None) -> "ECSClient":
        """Gets or creates an ECS client for the specified region.

        Args:
            region: Optional AWS region name. If None, uses the default region from AWS config.

        Returns:
            ECSClient: Cached or new ECS client
        """
        if region is None:
            return self.ecs
        elif region not in self._ecs_clients:
            self._ecs_clients[region] = boto3.client(
                "ecs", region_name=region, config=self.get_boto_client_config()
            )
        return self._ecs_clients[region]

    @property
    def inst_data(self):
        return self._inst_data

    @property
    def task_role_arn(self) -> str | None:
        if not self.task_definition_dict:
            return None
        return self.task_definition_dict.get("task_role_arn")

    @property
    def execution_role_arn(self) -> str | None:
        if not self.task_definition_dict:
            return None
        return self.task_definition_dict.get("execution_role_arn")

    @property
    def runtime_platform(self) -> Mapping[str, Any] | None:
        if not self.task_definition_dict:
            return None
        return self.task_definition_dict.get("runtime_platform")

    @property
    def mount_points(self) -> Sequence[Mapping[str, Any]] | None:
        if not self.task_definition_dict:
            return None
        return self.task_definition_dict.get("mount_points")

    @property
    def volumes(self) -> Sequence[Mapping[str, Any]] | None:
        if not self.task_definition_dict:
            return None
        return self.task_definition_dict.get("volumes")

    @property
    def repository_credentials(self) -> str | None:
        if not self.task_definition_dict:
            return None
        return self.task_definition_dict.get("repository_credentials")

    @property
    def run_sidecar_containers(self) -> Sequence[Mapping[str, Any]] | None:
        if not self.task_definition_dict:
            return None
        return self.task_definition_dict.get("sidecar_containers")

    @property
    def linux_parameters(self) -> Mapping[str, Any] | None:
        if not self.task_definition_dict:
            return None
        return self.task_definition_dict.get("linux_parameters")

    @classmethod
    def config_type(cls):
        return {
            "task_definition": Field(
                ScalarUnion(
                    scalar_type=str,
                    non_scalar_schema={
                        "log_group": Field(StringSource, is_required=False),
                        "sidecar_containers": Field(Array(Permissive({})), is_required=False),
                        "requires_compatibilities": Field(Array(str), is_required=False),
                        "env": Field(
                            str,
                            is_required=False,
                            description=(
                                "Backwards-compatibility for when task_definition was a"
                                " StringSource.Can be used to source the task_definition scalar"
                                " from an environment variable."
                            ),
                        ),
                        "linux_parameters": Field(Permissive(), is_required=False),
                        **SHARED_TASK_DEFINITION_FIELDS,
                    },
                ),
                is_required=False,
                description=(
                    "Either the short name of an existing task definition to use when launching new"
                    " tasks, or a dictionary configuration to use when creating a task definition"
                    " for the run.If neither is provided, the task definition will be created based"
                    " on the current task's task definition."
                ),
            ),
            "container_name": Field(
                StringSource,
                is_required=False,
                default_value="run",
                description=(
                    "The container name to use when launching new tasks. Defaults to 'run'."
                ),
            ),
            "secrets": Field(
                Array(
                    ScalarUnion(
                        scalar_type=str,
                        non_scalar_schema={"name": StringSource, "valueFrom": StringSource},
                    )
                ),
                is_required=False,
                description=(
                    "An array of AWS Secrets Manager secrets. These secrets will "
                    "be mounted as environment variables in the container. See "
                    "https://docs.aws.amazon.com/AmazonECS/latest/APIReference/API_Secret.html."
                ),
            ),
            "secrets_tag": Field(
                Noneable(StringSource),
                is_required=False,
                default_value="dagster",
                description=(
                    "AWS Secrets Manager secrets with this tag will be mounted as "
                    "environment variables in the container. Defaults to 'dagster'."
                ),
            ),
            "include_sidecars": Field(
                bool,
                is_required=False,
                default_value=False,
                description=(
                    "Whether each run should use the same sidecars as the task that launches it. "
                    "Defaults to False."
                ),
            ),
            "use_current_ecs_task_config": Field(
                bool,
                is_required=False,
                default_value=True,
                description=(
                    "Whether to use the run launcher's current ECS task in order to determine "
                    "the cluster and networking configuration for the launched task. Defaults to "
                    "True. Should only be called if the run launcher is running within an ECS "
                    "task."
                ),
            ),
            "run_task_kwargs": Field(
                Permissive(
                    {
                        "cluster": Field(
                            StringSource,
                            is_required=False,
                            description="Name of the ECS cluster to launch ECS tasks in.",
                        ),
                    }
                ),
                is_required=False,
                description=(
                    "Additional arguments to include while running the task. See"
                    " https://boto3.amazonaws.com/v1/documentation/api/latest/reference/services/ecs.html#ECS.Client.run_task"
                    " for the available parameters. The overrides and taskDefinition arguments will"
                    " always be set by the run launcher."
                ),
            ),
            "propagate_tags": Field(
                Shape(
                    {
                        "allow_list": Field(
                            Array(str),
                            is_required=True,
                            description="List of specific tag keys from the Dagster run which should be propagated to the ECS task.",
                        ),
                    }
                ),
                is_required=False,
                description="Configuration for propagating tags from Dagster runs to ECS tasks. Currently only exposes an allow list.",
            ),
            "task_definition_prefix": Field(
                StringSource,
                is_required=False,
                default_value="run",
                description=(
                    "A prefix that is applied to all task definitions created by the EcsRunLauncher. Defaults to 'run'."
                ),
            ),
            **SHARED_ECS_SCHEMA,
        }

    @classmethod
    def from_config_value(
        cls, inst_data: ConfigurableClassData, config_value: Mapping[str, Any]
    ) -> Self:
        return cls(inst_data=inst_data, **config_value)

    def _set_run_tags(self, run_id: str, cluster: str, task_arn: str):
        tags = {
            "ecs/task_arn": task_arn,
            "ecs/cluster": cluster,
            RUN_WORKER_ID_TAG: str(uuid.uuid4().hex)[0:6],
        }
        self._instance.add_run_tags(run_id, tags)

    def build_ecs_tags_for_run_task(self, run: DagsterRun, container_context: EcsContainerContext):
        run_id_tag = "dagster/run_id"
        if any(tag["key"] == run_id_tag for tag in container_context.run_ecs_tags):
            raise Exception(f"Cannot override system ECS tag: {run_id_tag}")

        tags_to_propagate = self._get_tags_to_propagate_to_ecs_task(run)

        return [
            {"key": run_id_tag, "value": run.run_id},
            {"key": "dagster/job_name", "value": run.job_name},
            *container_context.run_ecs_tags,
            *tags_to_propagate,
        ]

    def _get_tags_to_propagate_to_ecs_task(self, run: DagsterRun) -> list[dict[str, str]]:
        # These tags often contain * or + characters which are not allowed in ECS tags.
        # They don't seem super useful from an observability perspective, so are excluded from the ECS tags

        tags_to_propagate = []
        if allow_list := (self.propagate_tags or {}).get("allow_list", []):
            # Add contextual Dagster run tags to ECS tags
            tags_to_propagate = [
                {"key": k, "value": v}
                for k, v in run.tags.items()
                if k in allow_list and k not in TAGS_TO_EXCLUDE_FROM_PROPAGATION
            ]
        return tags_to_propagate

    def _get_run_tags_by_id(self, run_id: str) -> Tags:
        run = self._instance.get_run_by_id(run_id)
        return self._get_run_tags(run)

    def _get_run_tags(self, run: DagsterRun | None) -> Tags:
        tags = run.tags if run else {}
        arn = tags.get("ecs/task_arn")
        cluster = tags.get("ecs/cluster")
        task_definition_arn = tags.get("ecs/task_definition_arn")
        cpu = tags.get("ecs/cpu")
        memory = tags.get("ecs/memory")
        region = tags.get("ecs/region")
        security_groups = tags.get("ecs/security_groups")
        subnets = tags.get("ecs/subnets")
        assign_public_ip = tags.get("ecs/assign_public_ip")
        docker_image = tags.get("ecs/image")

        if region is not None:
            check.invariant(
                cluster is not None,
                "Cross-region requires @job to specify 'ecs/cluster' tag",
            )
            check.invariant(
                security_groups is not None,
                "Cross-region requires @job to specify 'ecs/security_groups' tag",
            )
            check.invariant(
                subnets is not None,
                "Cross-region requires @job to specify 'ecs/subnets' tag",
            )

        return Tags(
            arn,
            cluster,
            task_definition_arn,
            cpu,
            memory,
            region,
            security_groups.split(",") if security_groups else None,
            subnets.split(",") if subnets else None,
            assign_public_ip,
            docker_image,
        )

    def _get_command_args(self, run_args: RunArgs, context: RunContext):
        return run_args.get_command_args()

    def get_image_for_run(self, context: RunContext) -> str | None:
        """Child classes can override this method to determine the image to use for a run. This is considered a public API."""
        run = context.dagster_run
        return (
            run.job_code_origin.repository_origin.container_image
            if run.job_code_origin is not None
            else None
        )

    def _run_task(self, region: str | None, **run_task_kwargs):
        return run_ecs_task(self._get_ecs_client(region), run_task_kwargs)

    def launch_run(self, context: LaunchRunContext) -> None:
        """Launch a run in an ECS task."""
        self._start_task_for_run(context)

    @property
    def supports_resume_run(self) -> bool:
        return True

    def resume_run(self, context: ResumeRunContext) -> None:
        """Launch a replacement ECS task for a run that is already in progress.

        The new task's ARN and run worker id overwrite the ones on the run, so health checks
        and termination target it instead of the worker it replaces.
        """
        self._start_task_for_run(context)

    def _start_task_for_run(self, context: RunContext) -> None:
        run = context.dagster_run
        container_context = EcsContainerContext.create_for_run(run, self)

        job_origin = check.not_none(context.job_code_origin)

        # ECS limits overrides to 8192 characters including json formatting
        # https://docs.aws.amazon.com/AmazonECS/latest/APIReference/API_RunTask.html
        # When container_context is serialized as part of the ExecuteRunArgs, we risk
        # going over this limit (for example, if many secrets have been set). This strips
        # the container context off of our job origin because we don't actually need
        # it to launch the run; we only needed it to create the task definition.
        repository_origin = job_origin.repository_origin

        stripped_repository_origin = repository_origin._replace(container_context={})
        stripped_job_origin = job_origin._replace(repository_origin=stripped_repository_origin)

        args: RunArgs
        if isinstance(context, ResumeRunContext):
            args = ResumeRunArgs(
                job_origin=stripped_job_origin,
                run_id=run.run_id,
                instance_ref=self._instance.get_ref(),
                resume_mode=context.resume_mode,
                resume_attempt_number=context.resume_attempt_number,
            )
        else:
            args = ExecuteRunArgs(
                job_origin=stripped_job_origin,
                run_id=run.run_id,
                instance_ref=self._instance.get_ref(),
            )
        command = self._get_command_args(args, context)
        image = self.get_image_for_run(context)

        run_task_kwargs = self._run_task_kwargs(run, image, container_context)

        # Set cpu or memory overrides
        # https://docs.aws.amazon.com/AmazonECS/latest/developerguide/task-cpu-memory-error.html
        cpu_and_memory_overrides = self.get_cpu_and_memory_overrides(container_context, run)

        task_overrides = self._get_task_overrides(container_context, run)
        run_container_overrides = self._get_container_overrides(run)

        tags = self._get_run_tags(run)

        container_overrides: list[dict[str, Any]] = [
            {
                "name": self.get_container_name(container_context),
                "command": command,
                # containerOverrides expects cpu/memory as integers
                **{k: int(v) for k, v in cpu_and_memory_overrides.items()},
                **run_container_overrides,
            }
        ]

        run_task_kwargs["overrides"] = {
            "containerOverrides": container_overrides,
            # taskOverrides expects cpu/memory as strings
            **cpu_and_memory_overrides,
            **task_overrides,
        }
        run_task_kwargs_from_run = self._get_run_task_kwargs_from_run(run)

        run_task_kwargs["tags"] = [
            *run_task_kwargs.get("tags", []),
            *self.build_ecs_tags_for_run_task(run, container_context),
            *run_task_kwargs_from_run.get("tags", []),
        ]

        run_task_kwargs.update(run_task_kwargs_from_run)

        # launchType and capacityProviderStrategy are incompatible - prefer the latter if it is set
        if "launchType" in run_task_kwargs and run_task_kwargs.get("capacityProviderStrategy"):
            del run_task_kwargs["launchType"]

        # Remove networkConfiguration if it is set to None
        if (
            "networkConfiguration" in run_task_kwargs
            and run_task_kwargs.get("networkConfiguration") is None
        ):
            del run_task_kwargs["networkConfiguration"]

        # Multi-region support: when ecs/region is set on the run, override
        # the network configuration, cluster, and ECS client to target a
        # different AWS region. All four tags are required together:
        #   ecs/region, ecs/cluster, ecs/security_groups, ecs/subnets
        #
        # Example 1 -- basic cross-region launch (job tags):
        #   @job(tags={
        #       "ecs/region": "eu-north-1",
        #       "ecs/cluster": "my-eu-cluster",
        #       "ecs/security_groups": "sg-abc123",
        #       "ecs/subnets": "subnet-111,subnet-222",
        #   })
        #
        # Example 2 -- with public IP and resource overrides:
        #   @job(tags={
        #       "ecs/region": "ap-southeast-1",
        #       "ecs/cluster": "apac-cluster",
        #       "ecs/security_groups": "sg-xyz789",
        #       "ecs/subnets": "subnet-333",
        #       "ecs/assign_public_ip": "ENABLED",
        #       "ecs/cpu": "1024",
        #       "ecs/memory": "2048",
        #   })
        #
        # Example 3 -- with image override (e.g. region-specific ECR):
        #   @job(tags={
        #       "ecs/region": "eu-west-1",
        #       "ecs/cluster": "eu-cluster",
        #       "ecs/security_groups": "sg-eu1",
        #       "ecs/subnets": "subnet-eu1",
        #       "ecs/image": "123456789.dkr.ecr.eu-west-1.amazonaws.com/app:latest",
        #       "ecs/task_definition_arn": "arn:aws:ecs:us-east-1:123456789:task-definition/base:1",
        #   })
        if tags.region:
            run_task_kwargs["networkConfiguration"] = {
                "awsvpcConfiguration": {
                    "subnets": tags.subnets,
                    "securityGroups": tags.security_groups,
                    "assignPublicIp": "ENABLED"
                    if tags.assign_public_ip == "ENABLED"
                    else "DISABLED",
                }
            }
            run_task_kwargs["cluster"] = tags.cluster
            run_task_kwargs["tags"].append({"key": "region", "value": tags.region})

        # Run a task using the same network configuration as this processes' task.
        task = backoff(
            self._run_task,
            retry_on=(RetryableEcsException,),
            args=[tags.region],
            kwargs=run_task_kwargs,
            max_retries=int(
                os.getenv("RUN_TASK_RETRIES", DEFAULT_RUN_TASK_RETRIES),
            ),
        )

        arn = task["taskArn"]
        cluster_arn = task["clusterArn"]

        if tags.cluster is not None:
            cluster_name_from_arn = (
                cluster_arn.split("/")[-1] if "/" in cluster_arn else cluster_arn
            )
            tags_cluster_name = tags.cluster.split("/")[-1] if "/" in tags.cluster else tags.cluster
            if cluster_name_from_arn != tags_cluster_name:
                warnings.warn(
                    f"Run cluster ARN {cluster_arn} does not match run tag cluster {tags.cluster}. "
                )

        self._set_run_tags(run.run_id, cluster=cluster_arn, task_arn=arn)
        self.report_launch_events(run, arn, cluster_arn)

    def report_launch_events(
        self, run: DagsterRun, arn: str | None = None, cluster: str | None = None
    ):
        # Extracted method to allow for subclasses to customize the launch reporting behavior

        metadata = {}
        if arn:
            metadata["ECS Task ARN"] = arn
        if cluster:
            metadata["ECS Cluster"] = cluster

        metadata["Run ID"] = run.run_id
        self._instance.report_engine_event(
            message="Launching run in ECS task",
            dagster_run=run,
            engine_event_data=EngineEventData(metadata),
            cls=self.__class__,
        )

    def get_cpu_and_memory_overrides(
        self, container_context: EcsContainerContext, run: DagsterRun
    ) -> Mapping[str, str]:
        overrides = {}

        cpu = run.tags.get("ecs/cpu", container_context.run_resources.get("cpu"))
        memory = run.tags.get("ecs/memory", container_context.run_resources.get("memory"))

        if cpu:
            overrides["cpu"] = cpu
        if memory:
            overrides["memory"] = memory

        return overrides

    def _get_task_overrides(
        self, container_context: EcsContainerContext, run: DagsterRun
    ) -> Mapping[str, Any]:
        tag_overrides = run.tags.get("ecs/task_overrides")

        overrides = {}

        if tag_overrides:
            overrides = json.loads(tag_overrides)

        ephemeral_storage = run.tags.get(
            "ecs/ephemeral_storage", container_context.run_resources.get("ephemeral_storage")
        )
        if ephemeral_storage:
            overrides["ephemeralStorage"] = {"sizeInGiB": int(ephemeral_storage)}

        return overrides

    def _get_container_overrides(self, run: DagsterRun) -> Mapping[str, Any]:
        tag_overrides = run.tags.get("ecs/container_overrides")

        if tag_overrides:
            return json.loads(tag_overrides)

        return {}

    def _get_run_task_kwargs_from_run(self, run: DagsterRun) -> Mapping[str, Any]:
        run_task_kwargs = run.tags.get("ecs/run_task_kwargs")
        if run_task_kwargs:
            result = json.loads(run_task_kwargs)
            check.invariant(
                not isinstance(result, list),
                f"Unexpected type for `ecs/run_task_kwargs` tag: {type(result)}",
            )
            return result
        return {}

    def terminate(self, run_id: str):
        tags = self._get_run_tags_by_id(run_id)

        run = self._instance.get_run_by_id(run_id)
        if not run or run.is_finished:
            return False

        self._instance.report_run_canceling(run)

        if not (tags.arn and tags.cluster):
            return False

        ecs_client = self._get_ecs_client(tags.region)
        tasks = ecs_client.describe_tasks(tasks=[tags.arn], cluster=tags.cluster).get("tasks")
        if not tasks:
            return False

        status = tasks[0].get("lastStatus")
        if status == "STOPPED":
            return False

        ecs_client.stop_task(task=tags.arn, cluster=tags.cluster)
        return True

    def _get_current_task_metadata(self):
        if self._current_task_metadata is None:
            self._current_task_metadata = get_current_ecs_task_metadata()
        return self._current_task_metadata

    def _get_current_task(self):
        if self._current_task is None:
            current_task_metadata = self._get_current_task_metadata()
            self._current_task = get_current_ecs_task(
                self.ecs, current_task_metadata.task_arn, current_task_metadata.cluster
            )

        return self._current_task

    def _get_run_task_definition_family(self, run: DagsterRun) -> str:
        return get_task_definition_family(
            self._task_definition_prefix, check.not_none(run.remote_job_origin)
        )

    def get_container_name(self, container_context: EcsContainerContext) -> str:
        return container_context.container_name or self.container_name

    def _run_task_kwargs(
        self, run: DagsterRun, image: str | None, container_context: EcsContainerContext
    ) -> dict[str, Any]:
        """Return a dictionary of args to launch the ECS task, registering a new task
        definition if needed.
        """
        environment = self._environment(container_context)
        environment.append({"name": "DAGSTER_RUN_JOB_NAME", "value": run.job_name})

        secrets = self._secrets(container_context)
        tags = self._get_run_tags(run)

        override_task_def, image = self._handle_image_override(run, image, container_context)

        if override_task_def:
            task_definition = override_task_def
        elif tags.task_definition_arn:
            task_definition = tags.task_definition_arn
        elif container_context.task_definition_arn:
            task_definition = container_context.task_definition_arn
        elif image is not None:
            family = self._get_run_task_definition_family(run)

            if self.task_definition_dict or not self.use_current_ecs_task_config:
                runtime_platform = container_context.runtime_platform
                is_windows = container_context.runtime_platform.get(
                    "operatingSystemFamily"
                ) not in {None, "LINUX"}

                default_resources = (
                    DEFAULT_WINDOWS_RESOURCES if is_windows else DEFAULT_LINUX_RESOURCES
                )
                task_definition_config = DagsterEcsTaskDefinitionConfig(
                    family,
                    image,
                    self.get_container_name(container_context),
                    command=None,
                    log_configuration=(
                        {
                            "logDriver": "awslogs",
                            "options": {
                                "awslogs-group": self.task_definition_dict["log_group"],
                                "awslogs-region": self.ecs.meta.region_name,
                                "awslogs-stream-prefix": family,
                            },
                        }
                        if self.task_definition_dict.get("log_group")
                        else None
                    ),
                    secrets=secrets if secrets else [],
                    environment=environment,
                    execution_role_arn=container_context.execution_role_arn,
                    task_role_arn=container_context.task_role_arn,
                    sidecars=container_context.run_sidecar_containers,
                    requires_compatibilities=self.task_definition_dict.get(
                        "requires_compatibilities", []
                    ),
                    cpu=container_context.run_resources.get("cpu", default_resources["cpu"]),
                    memory=container_context.run_resources.get(
                        "memory", default_resources["memory"]
                    ),
                    ephemeral_storage=container_context.run_resources.get("ephemeral_storage"),
                    runtime_platform=runtime_platform,
                    volumes=container_context.volumes,
                    mount_points=container_context.mount_points,
                    repository_credentials=container_context.repository_credentials,
                    linux_parameters=self.linux_parameters,
                )
                if (
                    task_definition_config.log_configuration
                    and "options" in task_definition_config.log_configuration
                    and "awslogs-region" in task_definition_config.log_configuration["options"]
                    and tags.region is not None
                ):
                    task_definition_config.log_configuration["options"]["awslogs-region"] = (
                        tags.region
                    )
                    task_definition_config.log_configuration["options"]["awslogs-create-group"] = (
                        "true"
                    )
                task_definition_dict = task_definition_config.task_definition_dict()
            else:
                task_definition_dict = get_task_definition_dict_from_current_task(
                    self.ecs,
                    family,
                    self._get_current_task(),
                    image,
                    self.get_container_name(container_context),
                    environment=environment,
                    secrets=secrets if secrets else {},
                    include_sidecars=self.include_sidecars,
                    task_role_arn=container_context.task_role_arn,
                    execution_role_arn=container_context.execution_role_arn,
                    cpu=container_context.run_resources.get("cpu"),
                    memory=container_context.run_resources.get("memory"),
                    runtime_platform=container_context.runtime_platform,
                    ephemeral_storage=container_context.run_resources.get("ephemeral_storage"),
                    volumes=container_context.volumes,
                    mount_points=container_context.mount_points,
                    additional_sidecars=container_context.run_sidecar_containers,
                    repository_credentials=container_context.repository_credentials,
                )

                task_definition_config = DagsterEcsTaskDefinitionConfig.from_task_definition_dict(
                    task_definition_dict,
                    self.get_container_name(container_context),
                )
                if (
                    task_definition_config.log_configuration
                    and "options" in task_definition_config.log_configuration
                    and "awslogs-region" in task_definition_config.log_configuration["options"]
                    and tags.region is not None
                ):
                    task_definition_config.log_configuration["options"]["awslogs-region"] = (
                        tags.region
                    )
                    task_definition_config.log_configuration["options"]["awslogs-create-group"] = (
                        "true"
                    )

            container_name = self.get_container_name(container_context)

            backoff(
                self._reuse_or_register_task_definition,
                retry_on=(Exception,),
                kwargs={
                    "region": tags.region,
                    "desired_task_definition_config": task_definition_config,
                    "container_name": container_name,
                    "task_definition_dict": task_definition_dict,
                },
                max_retries=int(
                    os.getenv(
                        "REGISTER_TASK_DEFINITION_RETRIES", DEFAULT_REGISTER_TASK_DEFINITION_RETRIES
                    ),
                ),
            )

            task_definition = family
        else:
            # since image was not set, we cannot construct a task definition automatically
            raise DagsterInvariantViolationError(
                "Could not determine image to use for the run. It has to be provided in the code location: https://docs.dagster.io/concepts/code-locations/workspace-files#specifying-a-docker-image"
            )

        if self.use_current_ecs_task_config:
            current_task_metadata = get_current_ecs_task_metadata()
            current_task = get_current_ecs_task(
                self.ecs, current_task_metadata.task_arn, current_task_metadata.cluster
            )
            task_kwargs = get_task_kwargs_from_current_task(
                self.ec2,
                current_task_metadata.cluster,
                current_task,
            )
        else:
            task_kwargs = {}

        return {**task_kwargs, **self.run_task_kwargs, "taskDefinition": task_definition}

    def _handle_image_override(
        self,
        run: DagsterRun,
        image: Optional[str],
        container_context: EcsContainerContext,
    ) -> tuple[Optional[str], Optional[str]]:
        """Handle docker image override by cloning existing task definition.

        Returns:
            (task_definition, image): Task definition ARN to use, and image.
            Returns (None, image) if no override or no base task definition.
        """
        tags = self._get_run_tags(run)

        if not tags.docker_image:
            return None, image

        image = tags.docker_image

        base_task_def_arn = tags.task_definition_arn or container_context.task_definition_arn
        if not base_task_def_arn:
            return None, image

        ecs_client = self._get_ecs_client(tags.region)
        response = ecs_client.describe_task_definition(taskDefinition=base_task_def_arn)
        base_task_def = response["taskDefinition"]

        original_family = base_task_def["family"]
        image_hash = str(uuid.uuid5(uuid.NAMESPACE_URL, tags.docker_image)).replace("-", "")[:8]
        new_family = f"{original_family}-img-{image_hash}"

        task_definition_dict = self._clone_task_def_dict(
            base_task_def,
            new_family,
            tags.docker_image,
            self.get_container_name(container_context),
        )

        task_definition_config = DagsterEcsTaskDefinitionConfig.from_task_definition_dict(
            task_definition_dict,
            self.get_container_name(container_context),
        )

        backoff(
            self._reuse_or_register_task_definition,
            retry_on=(Exception,),
            kwargs={
                "region": tags.region,
                "desired_task_definition_config": task_definition_config,
                "container_name": self.get_container_name(container_context),
                "task_definition_dict": task_definition_dict,
            },
            max_retries=int(
                os.getenv(
                    "REGISTER_TASK_DEFINITION_RETRIES", DEFAULT_REGISTER_TASK_DEFINITION_RETRIES
                )
            ),
        )

        return new_family, image

    def _clone_task_def_dict(
        self,
        base_task_def: dict,
        new_family: str,
        new_image: str,
        container_name: str,
    ) -> dict:
        """Clone task definition dict with new family and image.

        Preserves all settings from base task definition except family and image.
        """
        task_def_dict = {
            k: v
            for k, v in base_task_def.items()
            if k
            not in [
                "taskDefinitionArn",
                "revision",
                "status",
                "requiresAttributes",
                "compatibilities",
                "registeredAt",
                "registeredBy",
            ]
        }

        task_def_dict["family"] = new_family

        for container in task_def_dict["containerDefinitions"]:
            if container["name"] == container_name:
                container["image"] = new_image

        return task_def_dict

    def _reuse_task_definition(
        self,
        desired_task_definition_config: DagsterEcsTaskDefinitionConfig,
        container_name: str,
        region: str | None = None,
    ):
        family = desired_task_definition_config.family
        ecs_client = self._get_ecs_client(region)
        try:
            existing_task_definition = ecs_client.describe_task_definition(taskDefinition=family)[
                "taskDefinition"
            ]
        except ClientError:
            # task definition does not exist, do not reuse
            return False

        return task_definitions_match(
            desired_task_definition_config,
            existing_task_definition,
            container_name=container_name,
        )

    def _reuse_or_register_task_definition(
        self,
        desired_task_definition_config: DagsterEcsTaskDefinitionConfig,
        container_name: str,
        task_definition_dict: dict,
        region: str | None = None,
    ):
        if not self._reuse_task_definition(desired_task_definition_config, container_name, region):
            ecs_client = self._get_ecs_client(region)
            ecs_client.register_task_definition(**task_definition_dict)

    def _environment(self, container_context):
        return [
            {"name": key, "value": value}
            for key, value in container_context.get_environment_dict().items()
        ]

    def _secrets(self, container_context):
        secrets = container_context.get_secrets_dict(self.secrets_manager)
        return (
            [{"name": key, "valueFrom": value} for key, value in secrets.items()] if secrets else []
        )

    @property
    def supports_check_run_worker_health(self):
        return True

    @property
    def include_cluster_info_in_failure_messages(self):
        return True

    def _is_transient_startup_failure(self, run: DagsterRun, task: dict[str, Any]):
        if task.get("stoppedReason") is None:
            return False
        return run.status == DagsterRunStatus.STARTING and is_transient_task_stopped_reason(
            task.get("stoppedReason", "")
        )

    def _add_eni_id_tags(self, run: DagsterRun, task: dict[str, Any]):
        attachments = task.get("attachments", [])
        eni_ids = {}
        eni_count = 0
        for attachment in attachments:
            if attachment.get("type") == "ElasticNetworkInterface":
                details = {d["name"]: d["value"] for d in attachment.get("details", [])}

                if "networkInterfaceId" in details:
                    if eni_count == 0:
                        eni_ids[f"{HIDDEN_TAG_PREFIX}eni_id"] = details["networkInterfaceId"]
                    else:
                        eni_ids[f"{HIDDEN_TAG_PREFIX}eni_id_{eni_count}"] = details[
                            "networkInterfaceId"
                        ]
                    eni_count += 1
        self._instance.add_run_tags(run.run_id, eni_ids)
        if eni_count > 0:
            logging.info(f"Added {eni_count} ENI ID tags for run {run.run_id}: {eni_ids}")
        else:
            logging.warning(f"No ENI IDs found for run {run.run_id}")

    def check_run_worker_health(self, run: DagsterRun):
        run_worker_id = run.tags.get(RUN_WORKER_ID_TAG)

        tags = self._get_run_tags_by_id(run.run_id)
        container_context = EcsContainerContext.create_for_run(run, self)

        if not (tags.arn and tags.cluster):
            return CheckRunHealthResult(WorkerStatus.UNKNOWN, "", run_worker_id=run_worker_id)

        ecs_client = self._get_ecs_client(tags.region)
        if tags.region is not None:
            logs_client = boto3.client("logs", region_name=tags.region)
        else:
            logs_client = self.logs

        tasks = ecs_client.describe_tasks(tasks=[tags.arn], cluster=tags.cluster).get("tasks")
        if not tasks:
            return CheckRunHealthResult(WorkerStatus.UNKNOWN, "", run_worker_id=run_worker_id)

        t = tasks[0]

        if get_boolean_tag_value(os.getenv("DAGSTER_AWS_ENI_TAGGING_ENABLED")) and not run.tags.get(
            f"{HIDDEN_TAG_PREFIX}eni_id"
        ):
            try:
                self._add_eni_id_tags(run, t)
            except Exception:
                logging.exception(f"Error adding ENI ID tags for run {run.run_id}")

        if t.get("lastStatus") in RUNNING_STATUSES:
            return CheckRunHealthResult(WorkerStatus.RUNNING, run_worker_id=run_worker_id)
        elif t.get("lastStatus") in STOPPED_STATUSES:
            failed_containers = [c for c in t.get("containers") if c.get("exitCode") != 0]
            if len(failed_containers) > 0:
                failure_text = ""

                cluster_failure_info = (
                    f"Task {t.get('taskArn')} failed.\n"
                    f"Stop code: {t.get('stopCode')}.\n"
                    f"Stop reason: {t.get('stoppedReason')}.\n"
                )
                for c in failed_containers:
                    exit_code = c.get("exitCode")
                    exit_code_msg = f" - exit code {exit_code}" if exit_code is not None else ""
                    cluster_failure_info += f"Container '{c.get('name')}' failed{exit_code_msg}.\n"

                logging.warning(
                    "Run monitoring detected run worker failure: " + cluster_failure_info
                )

                if self.include_cluster_info_in_failure_messages:
                    failure_text += cluster_failure_info

                logs = []

                try:
                    logs = get_task_logs(
                        ecs=ecs_client,
                        logs_client=logs_client,
                        cluster=tags.cluster,
                        task_arn=tags.arn,
                        container_name=self.get_container_name(container_context),
                    )
                except:
                    logging.exception(f"Error trying to get logs for failed task {tags.arn}")

                if logs:
                    failure_text += "Run worker logs:\n" + "\n".join(logs)

                return CheckRunHealthResult(
                    WorkerStatus.FAILED,
                    failure_text,
                    transient=self._is_transient_startup_failure(run, t),
                    run_worker_id=run_worker_id,
                )

            return CheckRunHealthResult(WorkerStatus.SUCCESS, run_worker_id=run_worker_id)

        return CheckRunHealthResult(
            WorkerStatus.UNKNOWN, "ECS task health status is unknown.", run_worker_id=run_worker_id
        )
