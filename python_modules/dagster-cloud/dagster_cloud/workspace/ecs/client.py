import asyncio
import datetime
import json
import logging
import os
import random
import time
import uuid
from collections.abc import Collection, Mapping, Sequence
from typing import Any

import boto3
import botocore.exceptions
import dagster._check as check
from botocore.config import Config
from botocore.exceptions import ClientError
from dagster._utils.backoff import backoff
from dagster._utils.cached_method import cached_method
from dagster_aws.ecs.tasks import DagsterEcsTaskDefinitionConfig
from dagster_aws.ecs.utils import is_transient_task_stopped_reason, task_definitions_match

from dagster_cloud.workspace.ecs.service import Service

DEFAULT_ECS_TIMEOUT = 600
DEFAULT_ECS_GRACE_PERIOD = 30

STOPPED_TASK_GRACE_PERIOD = 30

# Cross-account service discovery: how long to wait for a single AWS Cloud Map operation
# (RegisterInstance / DeregisterInstance) to finish, and how often to poll it.
DEFAULT_SERVICE_DISCOVERY_OPERATION_TIMEOUT_SECONDS = 120
SERVICE_DISCOVERY_OPERATION_POLL_INTERVAL_SECONDS = 2
# Cross-account only: how often a cache miss may reload the namespace's Cloud Map service listing.
SERVICE_DISCOVERY_ARN_CACHE_MIN_REFRESH_INTERVAL_SECONDS = 30
# How many times delete_service deregisters instances and retries deleting the Cloud Map service
# when Cloud Map rejects the delete because an instance was registered in between.
SERVICE_DISCOVERY_DELETE_MAX_ATTEMPTS = 3

# Values defined by the AWS Cloud Map and ECS APIs.
CLOUD_MAP_OPERATION_STATUS_SUCCESS = "SUCCESS"
CLOUD_MAP_OPERATION_STATUS_FAIL = "FAIL"
CLOUD_MAP_INSTANCE_IPV4_ATTRIBUTE = "AWS_INSTANCE_IPV4"
ECS_ENI_ATTACHMENT_TYPE = "ElasticNetworkInterface"

# ECS list APIs accept maxResults of 1-100; ListServices defaults to 10 per page.
ECS_LIST_PAGE_SIZE = 100
# DescribeServices accepts at most 10 services per call.
ECS_DESCRIBE_SERVICES_MAX_BATCH = 10
# The DescribeServices fields that Service reads.
_SERVICE_DESCRIPTION_KEYS = ("tags", "serviceRegistries", "createdAt")
ECS_PRIVATE_IPV4_ATTACHMENT_DETAIL = "privateIPv4Address"


ECS_EXEC_LINUX_PARAMETERS = {
    "capabilities": {"add": ["SYS_PTRACE"]},
    "initProcessEnabled": True,
}

# The pool is sized to the launcher's wait executor so concurrent polls reuse connections
# instead of opening and discarding one per call.
# Adaptive mode also slows the client's own request rate when ECS throttles it.
config = Config(retries={"max_attempts": 50, "mode": "adaptive"}, max_pool_connections=32)

# botocore stops retrying once a client's shared retry quota runs out, so a burst of throttles
# still surfaces as errors; the ECS calls below retry those themselves.
_THROTTLING_ERROR_CODES = frozenset(
    {"ThrottlingException", "Throttling", "RequestLimitExceeded", "TooManyRequestsException"}
)
THROTTLE_BACKOFF_BASE_SECONDS = 1
THROTTLE_BACKOFF_MAX_SECONDS = 30
DESCRIBE_SERVICES_THROTTLE_MAX_ATTEMPTS = 8

WAIT_FOR_SERVICE_POLL_SECONDS = 10
RUNNING_TASKS_POLL_SECONDS = 20


def is_throttling_error(error: BaseException) -> bool:
    return (
        isinstance(error, ClientError)
        and error.response.get("Error", {}).get("Code") in _THROTTLING_ERROR_CODES
    )


def throttle_backoff_seconds(attempt: int) -> float:
    """Exponential backoff with full jitter, so concurrent pollers don't retry in lockstep."""
    return random.uniform(
        0, min(THROTTLE_BACKOFF_MAX_SECONDS, THROTTLE_BACKOFF_BASE_SECONDS * 2**attempt)
    )


def throttled_poll_interval_seconds(poll_seconds: float) -> float:
    """At least the normal poll interval, plus jitter to spread out concurrent pollers."""
    return poll_seconds + random.uniform(0, poll_seconds)


def get_debug_ecs_prompt(cluster: str, task_arn: str) -> str:
    return (
        "For more information about the failure, check the ECS console for logs for task"
        f" {task_arn} in cluster {cluster}."
    )


class EcsServiceError(Exception):
    def __init__(self, cluster, task_arn, stopped_reason, logs, show_debug_prompt: bool):
        log_str = "Task logs:\n" + "\n".join(logs) if logs else "No task logs."

        message = (
            f"ECS service failed because task {task_arn} failed: {stopped_reason}\n\n{log_str}"
        )

        if show_debug_prompt:
            message = message + f"\n\n{get_debug_ecs_prompt(cluster, task_arn)}"
        super().__init__(message)


class ServiceDiscoveryError(Exception):
    """The agent could not register or deregister a code server in AWS Cloud Map."""


class ServiceDiscoveryOperationError(ServiceDiscoveryError):
    """One or more Cloud Map operations failed or did not finish in time."""

    def __init__(self, action_description: str, failures: Mapping[str, str]):
        self.failures = dict(failures)
        details = "\n".join(
            f"  {instance_id}: {reason}" for instance_id, reason in failures.items()
        )
        super().__init__(
            f"Failed to {action_description} for {len(failures)} instance(s):\n{details}"
        )


class Client:
    def __init__(
        self,
        cluster_name: str,
        service_discovery_namespace_id: str,
        log_group: str,
        subnet_ids: list[str] | None = None,
        security_group_ids: list[str] | None = None,
        ecs_client=None,
        timeout: int = DEFAULT_ECS_TIMEOUT,
        grace_period: int = DEFAULT_ECS_GRACE_PERIOD,
        launch_type: str = "FARGATE",
        show_debug_cluster_info: bool = True,
        assign_public_ip: bool | None = None,
        service_discovery_role_arn: str | None = None,
        service_discovery_operation_timeout_seconds: int = DEFAULT_SERVICE_DISCOVERY_OPERATION_TIMEOUT_SECONDS,
    ):
        self.ecs = ecs_client if ecs_client else boto3.client("ecs", config=config)
        self.logs = boto3.client("logs", config=config)
        self.tags_client = boto3.client("resourcegroupstaggingapi", config=config)

        self._service_discovery_role_arn = service_discovery_role_arn
        if service_discovery_role_arn:
            self._sts = boto3.client("sts", config=config)
            self._sd_session_expires: datetime.datetime | None = None
            self._create_service_discovery_session()
        else:
            self._service_discovery = boto3.client("servicediscovery", config=config)
        self._use_legacy_tag_filtering = False

        self.cluster_name = cluster_name.split("/")[-1]
        self.subnet_ids = check.opt_list_param(subnet_ids, "subnet_ids")
        self.security_group_ids = check.opt_list_param(security_group_ids, "security_group_ids")
        self.service_discovery_namespace_id = check.str_param(
            service_discovery_namespace_id, "service_discovery_namespace_id"
        )
        self.log_group = check.str_param(log_group, "log_group")

        self.show_debug_cluster_info = show_debug_cluster_info

        self.timeout = check.int_param(timeout, "timeout")
        self.grace_period = check.int_param(grace_period, "grace_period")
        self.launch_type = check.str_param(launch_type, "launch_type")
        self._namespace: str | None = None
        self._assign_public_ip_override = assign_public_ip
        self._service_discovery_operation_timeout = check.int_param(
            service_discovery_operation_timeout_seconds,
            "service_discovery_operation_timeout_seconds",
        )
        # Cloud Map service name -> ARN, for the agent's namespace. See get_service_discovery_arn.
        self._service_discovery_arns_by_name: dict[str, str] = {}
        self._service_discovery_arns_refreshed_at: float | None = None

        self._uses_cross_account_service_discovery = False
        if service_discovery_role_arn:
            namespace_account_id = self._service_discovery_namespace_account_id()
            agent_account_id = self._agent_account_id()
            self._uses_cross_account_service_discovery = namespace_account_id != agent_account_id
            if self._uses_cross_account_service_discovery:
                logging.getLogger("dagster_cloud.EcsClient").info(
                    f"Cloud Map namespace {self.service_discovery_namespace_id} is owned by account"
                    f" {namespace_account_id} and this agent runs in account {agent_account_id};"
                    " the agent will register code server tasks in Cloud Map itself."
                )

    def _create_service_discovery_session(self) -> None:
        """Assume cross-account role and create a servicediscovery client with temporary credentials."""
        response = self._sts.assume_role(
            RoleArn=check.not_none(self._service_discovery_role_arn),
            RoleSessionName=f"dagster-ecs-sd-{uuid.uuid4()}",
            DurationSeconds=3600,
        )
        self._sd_session_expires = response["Credentials"]["Expiration"]
        session = boto3.Session(
            aws_access_key_id=response["Credentials"]["AccessKeyId"],
            aws_secret_access_key=response["Credentials"]["SecretAccessKey"],
            aws_session_token=response["Credentials"]["SessionToken"],
        )
        self._service_discovery = session.client("servicediscovery", config=config)

    def _refresh_service_discovery_session(self) -> None:
        """Refresh the cross-account session if it's within 5 minutes of expiration."""
        if self._sd_session_expires is None:
            return
        now = datetime.datetime.now(self._sd_session_expires.tzinfo)
        if self._sd_session_expires <= now + datetime.timedelta(minutes=5):
            self._create_service_discovery_session()

    @property
    def service_discovery(self):
        if self._service_discovery_role_arn:
            self._refresh_service_discovery_session()
        return self._service_discovery

    @property
    def uses_cross_account_service_discovery(self) -> bool:
        """True when the Cloud Map namespace belongs to a different AWS account than the agent.

        ECS cannot register services into such a namespace, so the agent registers code server
        tasks in it directly. In this mode  the agent registers and deregisters code server
        tasks in Cloud Map itself: once at startup (_register_service_discovery_instances) and
        periodically after that (reconcile_service_discovery_instances, driven by a thread in
        EcsUserCodeLauncher).

        Decided in the constructor by comparing the account in the namespace's ARN with the
        agent's own identity. A namespace in the agent's account always keeps ECS-native
        registration, whether or not service_discovery_role_arn is set.
        """
        return self._uses_cross_account_service_discovery

    def _service_discovery_namespace_account_id(self) -> str:
        namespace_arn = self.service_discovery.get_namespace(
            Id=self.service_discovery_namespace_id
        )["Namespace"]["Arn"]
        return namespace_arn.split(":")[4]

    def _agent_account_id(self) -> str:
        # GetCallerIdentity needs no IAM permission, unlike ecs:DescribeClusters.
        return self._sts.get_caller_identity()["Account"]

    @property
    def ec2(self):
        # Reconstruct the resource on each call because it's not threadsafe
        # https://boto3.amazonaws.com/v1/documentation/api/latest/guide/resources.html#multithreading-or-multiprocessing-with-resources
        return boto3.resource("ec2", config=config)

    @property
    def namespace(self):
        if not self._namespace:
            self._namespace = (
                self.service_discovery.get_namespace(
                    Id=self.service_discovery_namespace_id,
                )
                .get("Namespace")
                .get("Name")
            )
        return self._namespace

    @property
    def taggable(self):
        settings = self.ecs.list_account_settings(
            name="serviceLongArnFormat",
            effectiveSettings=True,
        )
        return settings["settings"][0]["value"] == "enabled"

    @property
    @cached_method
    def network_configuration(self):
        if self.launch_type != "FARGATE":
            assign_public_ip = None
        elif self._assign_public_ip_override is not None:
            assign_public_ip = "ENABLED" if self._assign_public_ip_override else "DISABLED"
        else:
            assign_public_ip = self._infer_assign_public_ip()

        network_configuration = {
            "awsvpcConfiguration": {
                "subnets": self.subnet_ids,
                **({"assignPublicIp": assign_public_ip} if assign_public_ip else {}),
            },
        }

        if self.security_group_ids:
            network_configuration["awsvpcConfiguration"]["securityGroups"] = self.security_group_ids

        return network_configuration

    def _reuse_or_register_task_definition(
        self,
        desired_task_definition_config: DagsterEcsTaskDefinitionConfig,
        container_name: str,
        logger: logging.Logger,
    ):
        family = desired_task_definition_config.family

        try:
            existing_task_definition = self.ecs.describe_task_definition(taskDefinition=family)[
                "taskDefinition"
            ]
        except ClientError:
            logger.info("No existing task definition")
            # task definition does not exist, do not reuse
            existing_task_definition = None

        if not existing_task_definition or not task_definitions_match(
            desired_task_definition_config,
            existing_task_definition,
            container_name=container_name,
        ):
            task_definition_arn = (
                self.ecs.register_task_definition(
                    **desired_task_definition_config.task_definition_dict()
                )
                .get("taskDefinition")
                .get("taskDefinitionArn")
            )
            logger.info(f"Created new task definition {task_definition_arn}")
        else:
            task_definition_arn = check.not_none(existing_task_definition.get("taskDefinitionArn"))
            logger.info(f"Re-using existing task definition {task_definition_arn}")

        return task_definition_arn

    def register_task_definition(
        self,
        family,
        image,
        command,
        execution_role_arn,
        container_name=None,
        task_role_arn=None,
        env=None,
        secrets=None,
        sidecars=None,
        logger=None,
        cpu=None,
        memory=None,
        ephemeral_storage=None,
        repository_credentials=None,
        runtime_platform=None,
        mount_points=None,
        volumes=None,
        linux_parameters=None,
        health_check=None,
    ):
        container_name = container_name or family

        logger = logger or logging.getLogger("dagster_cloud.EcsClient")

        env = env or {}
        environment = [{"name": key, "value": value} for key, value in env.items()]

        secrets = (
            [{"name": key, "valueFrom": value} for key, value in secrets.items()] if secrets else []
        )

        task_definition_config = DagsterEcsTaskDefinitionConfig(
            family=family,
            image=image,
            container_name=container_name,
            command=command,
            log_configuration={
                "logDriver": "awslogs",
                "options": {
                    "awslogs-group": self.log_group,
                    "awslogs-region": self.ecs.meta.region_name,
                    "awslogs-stream-prefix": family,
                },
            },
            secrets=secrets,
            environment=environment,
            execution_role_arn=execution_role_arn,
            task_role_arn=task_role_arn,
            sidecars=sidecars,
            requires_compatibilities=[self.launch_type],
            cpu=cpu,
            memory=memory,
            ephemeral_storage=ephemeral_storage,
            repository_credentials=repository_credentials,
            runtime_platform=runtime_platform,
            mount_points=mount_points,
            volumes=volumes,
            linux_parameters=linux_parameters,
            health_check=health_check,
        )

        task_definition_arn = backoff(
            self._reuse_or_register_task_definition,
            retry_on=(Exception,),
            kwargs={
                "desired_task_definition_config": task_definition_config,
                "container_name": container_name,
                "logger": logger,
            },
            max_retries=int(os.getenv("DAGSTER_CLOUD_REGISTER_TASK_DEFINITION_RETRIES", "5")),
        )

        return task_definition_arn

    def create_service(
        self,
        name,
        image,
        command,
        execution_role_arn,
        family=None,
        container_name=None,
        task_role_arn=None,
        env=None,
        tags=None,
        register_service_discovery=True,
        secrets=None,
        sidecars=None,
        logger=None,
        cpu=None,
        memory=None,
        ephemeral_storage=None,
        replica_count=None,
        repository_credentials=None,
        allow_ecs_exec=False,
        runtime_platform=None,
        mount_points=None,
        volumes=None,
        health_check=None,
    ):
        logger = logger or logging.getLogger("dagster_cloud.EcsClient")

        service_name = name
        family = family or name

        logger.info(f"Checking if task definition {family} for {name} can be re-used...")

        task_definition_arn = self.register_task_definition(
            family=family,
            image=image,
            container_name=container_name,
            execution_role_arn=execution_role_arn,
            task_role_arn=task_role_arn,
            command=command,
            env=env or {},
            secrets=secrets,
            sidecars=sidecars,
            logger=logger,
            cpu=cpu,
            memory=memory,
            ephemeral_storage=ephemeral_storage,
            repository_credentials=repository_credentials,
            runtime_platform=runtime_platform,
            mount_points=mount_points,
            volumes=volumes,
            linux_parameters=ECS_EXEC_LINUX_PARAMETERS if allow_ecs_exec else None,
            health_check=health_check,
        )

        service_registry_arn = None
        # Configure service discovery
        if register_service_discovery:
            logger.info(f"Creating service registry for {service_name}...")
            service_registry_arn = self._create_service_registry(
                service_name=service_name,
                tags=tags,
            )

        logger.info(f"Creating ECS service {service_name}...")

        # Create the service
        return self._create_service(
            service_name=service_name,
            service_registry_arn=service_registry_arn,
            task_definition_arn=task_definition_arn,
            replica_count=replica_count,
            tags=tags,
            allow_ecs_exec=allow_ecs_exec,
        )

    def delete_service(
        self,
        service,
        logger=None,
    ):
        logger = logger or logging.getLogger("dagster_cloud.EcsClient")

        # Reduce running tasks to 0
        try:
            self.ecs.update_service(
                cluster=self.cluster_name,
                service=service.name,
                desiredCount=0,
            )
        except botocore.exceptions.ClientError as error:
            if error.response["Error"]["Code"] in [
                "ServiceNotFoundException",
                "ServiceNotActiveException",
            ]:
                logger.warning(
                    f"Service {self.cluster_name}/{service.name} is not found or inactive: {error}"
                )
                return
            raise

        # Delete the ECS service
        self.ecs.delete_service(
            cluster=self.cluster_name,
            service=service.name,
            force=True,
        )
        # get service discovery id
        service_discovery_id = self._get_service_discovery_id(
            service.hostname,
        )
        if service_discovery_id:
            self._delete_service_discovery_service(service_discovery_id, logger=logger)
            # The refresh only adds names (see get_service_discovery_arn), so drop this one here.
            self._service_discovery_arns_by_name.pop(service.name, None)

    def _delete_service_discovery_service(self, service_discovery_id: str, logger) -> None:
        """Deregisters every instance of a Cloud Map service, then deletes the service.

        Cloud Map refuses to delete a service that still has instances (ResourceInUse). In
        cross-account mode the reconcile thread, of this agent or of another replica, can register
        a task between our list_instances and delete_service calls, so on ResourceInUse we
        deregister again and retry, up to SERVICE_DISCOVERY_DELETE_MAX_ATTEMPTS times.
        """
        for attempt in range(1, SERVICE_DISCOVERY_DELETE_MAX_ATTEMPTS + 1):
            self._deregister_service_discovery_instances(
                service_id=service_discovery_id,
                instance_ids=self._list_service_discovery_instance_ids(service_discovery_id),
                logger=logger,
            )
            try:
                self.service_discovery.delete_service(Id=service_discovery_id)
                return
            except botocore.exceptions.ClientError as error:
                if (
                    error.response["Error"]["Code"] != "ResourceInUse"
                    or attempt == SERVICE_DISCOVERY_DELETE_MAX_ATTEMPTS
                ):
                    raise
                logger.warning(
                    f"Cloud Map service {service_discovery_id} still has instances registered"
                    f" (attempt {attempt} of {SERVICE_DISCOVERY_DELETE_MAX_ATTEMPTS});"
                    " deregistering them and retrying the delete"
                )

    def list_services(self, tags=None, logger=None):
        logger = logger or logging.getLogger("dagster_cloud.EcsClient")

        services = []

        if tags:
            if not self._use_legacy_tag_filtering:
                try:
                    tag_paginator = self.tags_client.get_paginator("get_resources")
                    tagged_arns = []
                    for page in tag_paginator.paginate(
                        TagFilters=[
                            {
                                "Key": key,
                                "Values": [value],
                            }
                            for key, value in tags.items()
                        ],
                        ResourceTypeFilters=["ecs:service"],
                    ):
                        tagged_arns.extend(
                            resource["ResourceARN"] for resource in page["ResourceTagMappingList"]
                        )

                except botocore.exceptions.ClientError as error:
                    if error.response["Error"]["Code"] == "AccessDeniedException":
                        self._use_legacy_tag_filtering = True
                        logger.warning(
                            "dagster-cloud 1.4.0 includes performance enhancements that rely on the"
                            " Resource"
                            " Group Tagging API. To take advantage, add 'tags:GetResources'"
                            " permissions to"
                            " your"
                            " task role."
                            " https://docs.aws.amazon.com/resourcegroupstagging/latest/APIReference/overview.html"
                        )
                        services = self.list_services(tags)
                    else:
                        raise
                else:
                    # The tagging API may still return services that have since been deleted or
                    # that live in another cluster, so confirm each one is active here. Checking
                    # the handful of tagged ARNs directly is far cheaper than listing the whole
                    # cluster, which this method is called for once per location per reconcile.
                    services = self._describe_active_services_in_cluster(tagged_arns, logger)
            else:
                filtered_services = [
                    service
                    for service in self.list_services()
                    if tags.items() <= service.tags.items()
                ]
                return filtered_services

        else:
            service_paginator = self.ecs.get_paginator("list_services")
            for page in service_paginator.paginate(
                cluster=self.cluster_name, PaginationConfig={"PageSize": ECS_LIST_PAGE_SIZE}
            ):
                services.extend(self._describe_active_services(page.get("serviceArns"), logger))

        return services

    def describe_services(self, logger=None, **kwargs) -> Mapping[str, Any]:
        """``ecs.describe_services``, retrying throttling errors with jittered backoff."""
        logger = logger or logging.getLogger("dagster_cloud.EcsClient")
        attempt = 0
        while True:
            try:
                return self.ecs.describe_services(**kwargs)
            except ClientError as error:
                attempt += 1
                if (
                    not is_throttling_error(error)
                    or attempt >= DESCRIBE_SERVICES_THROTTLE_MAX_ATTEMPTS
                ):
                    raise
                logger.warning(
                    f"ECS throttled DescribeServices for {kwargs.get('services')}"
                    f" (attempt {attempt}), retrying"
                )
                time.sleep(throttle_backoff_seconds(attempt))

    def _describe_active_services(
        self, service_arns: Sequence[str], logger: logging.Logger | None = None
    ) -> list[Service]:
        """Describe services (with tags) in batches of ten, keeping ACTIVE ones in input order.

        Handles built from the descriptions answer tags, registry ARN and create time without
        further AWS calls. DRAINING and INACTIVE services are deleted or on the way out.
        """
        descriptions: dict[str, Mapping[str, Any]] = {}
        for start in range(0, len(service_arns), ECS_DESCRIBE_SERVICES_MAX_BATCH):
            response = self.describe_services(
                logger=logger,
                cluster=self.cluster_name,
                services=service_arns[start : start + ECS_DESCRIBE_SERVICES_MAX_BATCH],
                include=["TAGS"],
            )
            # Keep only what handles read; a full entry carries up to 100 service events.
            descriptions.update(
                (
                    service["serviceName"],
                    {key: service[key] for key in _SERVICE_DESCRIPTION_KEYS if key in service},
                )
                for service in response.get("services", [])
                if service.get("status") == "ACTIVE"
            )
        return [
            Service(client=self, arn=arn, description=descriptions[name])
            for arn in service_arns
            if (name := arn.split("/")[-1]) in descriptions
        ]

    def _describe_active_services_in_cluster(
        self, service_arns: Sequence[str], logger: logging.Logger | None = None
    ) -> list[Service]:
        return self._describe_active_services(
            [
                arn
                for arn in service_arns
                if self._service_arn_cluster(arn) in (None, self.cluster_name)
            ],
            logger,
        )

    @staticmethod
    def _service_arn_cluster(arn: str) -> str | None:
        """Cluster name embedded in a long service ARN, or None for a short ARN."""
        parts = arn.split("/")
        return parts[1] if len(parts) == 3 else None

    def _run_task(self, name, image, command, execution_role_arn):
        """This is no longer used except as an integration test util
        for testing various network configurations.
        """
        task_definition_arn = self.register_task_definition(
            family=name,
            image=image,
            command=command,
            execution_role_arn=execution_role_arn,
        )

        task_arn = (
            self.ecs.run_task(
                taskDefinition=task_definition_arn,
                cluster=self.cluster_name,
                launchType=self.launch_type,
                networkConfiguration=self.network_configuration,
                clientToken=str(uuid.uuid4()),
            )
            .get("tasks", [{}])[0]
            .get("taskArn")
        )

        self.ecs.get_waiter("tasks_stopped").wait(
            cluster=self.cluster_name,
            tasks=[task_arn],
            WaiterConfig={"Delay": 1, "MaxAttempts": self.timeout},
        )

        exit_code = (
            self.ecs.describe_tasks(
                cluster=self.cluster_name,
                tasks=[task_arn],
            )
            .get("tasks", [{}])[0]
            .get("containers", [{}])[0]
            .get("exitCode")
        )

        if exit_code:
            raise Exception(self.get_task_logs(task_arn))  # ty: ignore[missing-argument]

        return True

    def _create_service_registry(self, service_name, tags=None):
        if not tags:
            tags = {}

        # https://docs.aws.amazon.com/AmazonECS/latest/developerguide/create-service-discovery.html
        service_registry_arn = (
            self.service_discovery.create_service(
                Name=service_name,
                NamespaceId=self.service_discovery_namespace_id,
                DnsConfig={
                    "DnsRecords": [
                        {"Type": "A", "TTL": 60},
                    ]
                },
                Tags=[{"Key": key, "Value": value} for key, value in tags.items()],
            )
            .get("Service", {})
            .get("Arn")
        )
        return service_registry_arn

    def _create_service(
        self,
        service_name,
        task_definition_arn,
        service_registry_arn,
        replica_count=None,
        tags=None,
        allow_ecs_exec=False,
    ):
        params = dict(
            cluster=self.cluster_name,
            serviceName=service_name,
            taskDefinition=task_definition_arn,
            launchType=self.launch_type,
            desiredCount=replica_count or 1,
            enableExecuteCommand=allow_ecs_exec,
            propagateTags="SERVICE",
            clientToken=str(uuid.uuid4()),
        )
        params["networkConfiguration"] = self.network_configuration

        # ECS-native registration is only possible for a same-account namespace; see
        # uses_cross_account_service_discovery.
        if service_registry_arn and not self.uses_cross_account_service_discovery:
            params["serviceRegistries"] = [{"registryArn": service_registry_arn}]
        elif service_registry_arn:
            # Seed the name -> ARN cache so a reconcile pass that lists this service before the
            # next cache reload does not miss it and warn. See get_service_discovery_arn.
            self._service_discovery_arns_by_name[service_name] = service_registry_arn

        if tags and self.taggable:
            params["tags"] = [
                {"key": key, **({"value": value} if value is not None else {})}
                for key, value in tags.items()
            ]

        arn = self.ecs.create_service(**params).get("service").get("serviceArn")

        return Service(
            client=self,
            arn=arn,
            # A cross-account handle carries its Cloud Map ARN because ECS did not attach one.
            # Same-account handles read it from the ECS service.
            service_registry_arn=(
                service_registry_arn if self.uses_cross_account_service_discovery else None
            ),
        )

    async def wait_for_new_service(self, service, container_name, logger=None) -> str:
        logger = logger or logging.getLogger("dagster_cloud.EcsClient")
        service_name = service.name
        start_time = time.time()
        while True:
            # Boto calls block, and many services are awaited concurrently on one event loop,
            # so every synchronous call in the wait path runs on a thread.
            try:
                response = await asyncio.to_thread(
                    self.ecs.describe_services,
                    cluster=self.cluster_name,
                    services=[service_name],
                )
            except ClientError as error:
                if not is_throttling_error(error):
                    raise
                if time.time() - start_time >= self.timeout:
                    raise Exception(
                        f"Timed out waiting for service {service_name}: ECS kept throttling"
                        " DescribeServices."
                    ) from error
                logger.warning(f"ECS throttled DescribeServices for {service_name}, retrying")
                await asyncio.sleep(throttled_poll_interval_seconds(WAIT_FOR_SERVICE_POLL_SECONDS))
                continue
            if response.get("services"):
                running_tasks = await self.check_service_has_running_tasks(
                    service_name,
                    container_name,
                    service_registry_arn=(
                        service.service_discovery_arn
                        if self.uses_cross_account_service_discovery
                        else None
                    ),
                    logger=logger,
                )
                return running_tasks[0]

            failures = response.get("failures")

            if not failures:
                # This might not be a possible state; it's unclear if the ECS API can return empty lists for both
                # "failures" and "services":
                # https://docs.aws.amazon.com/AmazonECS/latest/APIReference/API_DescribeServices.html
                raise Exception(
                    "ECS DescribeServices API returned an empty response for service"
                    f" {service.arn}."
                )

            # Even if we fail, check a few more times in case it's just the ECS API
            # being eventually consistent
            if time.time() - start_time >= self.grace_period:
                raise Exception(
                    f"ECS DescribeServices API returned failures: {json.dumps(failures)}"
                )

            await asyncio.sleep(WAIT_FOR_SERVICE_POLL_SECONDS)

    def _raise_failed_task(self, task, container_name, logger):
        task_arn = task["taskArn"]
        stopped_reason = task["stoppedReason"]

        logs = None

        try:
            logs = self.get_task_logs(task_arn, container_name=container_name)
        except:
            logger.exception(f"Error trying to get logs for failed task {task_arn}")

        raise EcsServiceError(
            cluster=self.cluster_name,
            task_arn=task_arn,
            stopped_reason=stopped_reason,
            logs=logs,
            show_debug_prompt=self.show_debug_cluster_info,
        )

    def assert_task_not_stopped(self, task_arn, container_name, logger=None):
        logger = logger or logging.getLogger("dagster_cloud.EcsClient")

        task = self.ecs.describe_tasks(cluster=self.cluster_name, tasks=[task_arn]).get("tasks")[0]
        if task.get("lastStatus") == "STOPPED":
            self._raise_failed_task(task, container_name, logger)

    async def check_service_has_running_tasks(
        self, service_name, container_name, service_registry_arn=None, logger=None
    ) -> list[str]:
        # return the ARN of the task if it starts
        logger = logger or logging.getLogger("dagster_cloud.EcsClient")
        start_time = time.time()

        tasks_to_track = None

        while start_time + self.timeout > time.time():
            running_tasks = None
            # Assign tasks_to_track before the next call, so a throttle there doesn't lose it.
            try:
                if not tasks_to_track:
                    tasks_to_track = await self._find_tasks_to_track(
                        service_name, container_name, start_time, logger
                    )
                if tasks_to_track:
                    tasks_to_track, running_tasks = await self._check_tracked_tasks(
                        tasks_to_track, container_name, logger
                    )
            except ClientError as error:
                if not is_throttling_error(error):
                    raise
                # A throttled poll means "not ready yet"; keep polling until the timeout.
                logger.warning(f"ECS throttled a poll for service {service_name}, retrying")
                await asyncio.sleep(throttled_poll_interval_seconds(RUNNING_TASKS_POLL_SECONDS))
                continue

            if running_tasks:
                if service_registry_arn and self.uses_cross_account_service_discovery:
                    await asyncio.to_thread(
                        self._register_service_discovery_instances,
                        tasks=running_tasks,
                        service_registry_arn=service_registry_arn,
                        logger=logger,
                    )
                return check.not_none(tasks_to_track)

            await asyncio.sleep(RUNNING_TASKS_POLL_SECONDS)

        # Fetch the service event logs to try to get some clue about why the service never spun
        # up any tasks
        service_events_str = ""
        try:
            response = await asyncio.to_thread(
                self.describe_services,
                logger=logger,
                cluster=self.cluster_name,
                services=[service_name],
            )
            if response.get("services"):
                service = response["services"][0]
                service_events = [str(event.get("message")) for event in service.get("events", [])]
                service_events_str = "Service events:\n" + "\n".join(service_events)
        except:
            logger.exception(f"Error trying to get service event logs from service {service_name}")

        raise Exception(
            f"Timed out waiting for a running task for service: {service_name}."
            f" {service_events_str}"
        )

    async def _find_tasks_to_track(
        self, service_name, container_name, start_time, logger
    ) -> list[str] | None:
        """The service's running task ARNs once it reaches its desired count, else None."""
        services = await asyncio.to_thread(
            self.ecs.describe_services,
            cluster=self.cluster_name,
            services=[service_name],
        )
        if not services or not services.get("services"):
            raise Exception(f"Service description not found for {self.cluster_name}/{service_name}")

        service = services["services"][0]
        desired_count = service.get("desiredCount")
        running_count = service.get("runningCount")

        tasks_to_track = None
        # If the service has reached the desired count, we can start tracking the tasks
        if desired_count and (desired_count > 0) and (desired_count == running_count):
            running_tasks = (
                await asyncio.to_thread(
                    self.ecs.list_tasks,
                    cluster=self.cluster_name,
                    serviceName=service_name,
                    desiredStatus="RUNNING",
                )
            ).get("taskArns")

            if running_tasks:
                tasks_to_track = running_tasks

        if not tasks_to_track and time.time() > start_time + STOPPED_TASK_GRACE_PERIOD:
            # If there are still no running_tasks tasks after a certain grace period, check for stopped tasks
            stopped_tasks = await asyncio.to_thread(self._check_for_stopped_tasks, service_name)
            if stopped_tasks:
                latest_stopped_task = stopped_tasks[0]
                stopped_reason = latest_stopped_task.get("stoppedReason", "")

                if is_transient_task_stopped_reason(stopped_reason):
                    logger.warning(
                        f"Task stopped with a transient stoppedReason: {stopped_reason} - waiting for the service to launch a new task"
                    )
                else:
                    self._raise_failed_task(stopped_tasks[0], container_name, logger)

        return tasks_to_track

    async def _check_tracked_tasks(
        self, tasks_to_track, container_name, logger
    ) -> tuple[list[str], list[Mapping[str, Any]] | None]:
        """Returns the task ARNs to keep tracking, plus their descriptions once all are running."""
        tasks = (
            await asyncio.to_thread(
                self.ecs.describe_tasks, cluster=self.cluster_name, tasks=tasks_to_track
            )
        ).get("tasks")

        # Wait for all tasks essential containers to be running
        all_tasks_running = len(tasks) > 0
        for task in tasks:
            if task.get("lastStatus") == "RUNNING":
                if not await asyncio.to_thread(
                    self._check_all_essential_containers_are_running, task
                ):
                    all_tasks_running = False
            elif task.get("lastStatus") == "STOPPED":
                stopped_reason = task.get("stoppedReason", "")
                if is_transient_task_stopped_reason(stopped_reason):
                    logger.warning(
                        f"Running task stopped with a transient stoppedReason: {stopped_reason} - waiting for the service to launch a new task"
                    )
                    tasks_to_track = []
                    all_tasks_running = False
                else:
                    self._raise_failed_task(task, container_name, logger)
            else:
                # PENDING, PROVISIONING, etc. - the task is not running yet
                all_tasks_running = False

        return tasks_to_track, (tasks if all_tasks_running else None)

    # ---- Cross-account service discovery -------------------------------------------------------

    @staticmethod
    def _instance_id_for_task_arn(task_arn: str) -> str:
        return task_arn.split("/")[-1]

    @staticmethod
    def _service_discovery_id_from_arn(service_registry_arn: str) -> str:
        return service_registry_arn.split("/")[-1]

    @staticmethod
    def _get_task_private_ip(task: Mapping[str, Any]) -> str:
        """The private IPv4 address of an awsvpc task, read from its network interface attachment."""
        task_arn = task.get("taskArn")
        eni_attachments = [
            attachment
            for attachment in task.get("attachments") or []
            if attachment.get("type") == ECS_ENI_ATTACHMENT_TYPE
        ]
        if len(eni_attachments) != 1:
            raise ServiceDiscoveryError(
                f"Expected task {task_arn} to have exactly one network interface attachment, found"
                f" {len(eni_attachments)}. Cannot register it with service discovery."
            )
        private_ip = next(
            (
                detail.get("value")
                for detail in eni_attachments[0].get("details") or []
                if detail.get("name") == ECS_PRIVATE_IPV4_ATTACHMENT_DETAIL
            ),
            None,
        )
        if not private_ip:
            raise ServiceDiscoveryError(
                f"Task {task_arn} has no private IPv4 address. Cannot register it with service"
                " discovery."
            )
        return private_ip

    def _wait_for_service_discovery_operations(
        self, operation_ids_by_instance_id: Mapping[str, str], action_description: str
    ) -> None:
        """Polls Cloud Map until every given operation has finished.

        Raises ServiceDiscoveryOperationError naming each instance whose operation failed or did
        not finish within service_discovery_operation_timeout_seconds seconds.
        """
        pending = dict(operation_ids_by_instance_id)
        failures: dict[str, str] = {}
        deadline = time.time() + self._service_discovery_operation_timeout

        while pending:
            for instance_id, operation_id in list(pending.items()):
                operation = self.service_discovery.get_operation(OperationId=operation_id)[
                    "Operation"
                ]
                status = operation["Status"]
                if status == CLOUD_MAP_OPERATION_STATUS_SUCCESS:
                    del pending[instance_id]
                elif status == CLOUD_MAP_OPERATION_STATUS_FAIL:
                    failures[instance_id] = (
                        operation.get("ErrorMessage") or f"operation {operation_id} failed"
                    )
                    del pending[instance_id]

            if not pending:
                break
            if time.time() >= deadline:
                for instance_id, operation_id in pending.items():
                    failures[instance_id] = (
                        f"operation {operation_id} did not finish within"
                        f" {self._service_discovery_operation_timeout} seconds"
                    )
                break
            time.sleep(SERVICE_DISCOVERY_OPERATION_POLL_INTERVAL_SECONDS)

        if failures:
            raise ServiceDiscoveryOperationError(action_description, failures)

    def _list_service_discovery_instance_ids(self, service_id: str) -> set[str]:
        instances = (
            self.service_discovery.get_paginator("list_instances")
            .paginate(ServiceId=service_id)
            .build_full_result()["Instances"]
        )
        return {instance["Id"] for instance in instances}

    def _register_service_discovery_instances(
        self,
        *,
        tasks: Sequence[Mapping[str, Any]],
        service_registry_arn: str,
        logger=None,
    ) -> None:
        """Registers each task's private IP as an instance of the Cloud Map service."""
        logger = logger or logging.getLogger("dagster_cloud.EcsClient")
        service_id = self._service_discovery_id_from_arn(service_registry_arn)

        # Resolve every address first, so a task without one fails the batch before any
        # RegisterInstance has been issued rather than leaving some issued but never awaited.
        private_ips_by_instance_id = {
            self._instance_id_for_task_arn(task["taskArn"]): self._get_task_private_ip(task)
            for task in tasks
        }

        operation_ids_by_instance_id: dict[str, str] = {}
        for instance_id, private_ip in private_ips_by_instance_id.items():
            logger.info(
                f"Registering task {instance_id} ({private_ip}) with Cloud Map service {service_id}"
            )
            response = self.service_discovery.register_instance(
                ServiceId=service_id,
                InstanceId=instance_id,
                Attributes={CLOUD_MAP_INSTANCE_IPV4_ATTRIBUTE: private_ip},
            )
            operation_ids_by_instance_id[instance_id] = response["OperationId"]

        self._wait_for_service_discovery_operations(
            operation_ids_by_instance_id, f"register instances with Cloud Map service {service_id}"
        )
        logger.info(
            f"Registered {len(operation_ids_by_instance_id)} instance(s) with Cloud Map service"
            f" {service_id}"
        )

    def _deregister_service_discovery_instances(
        self, *, service_id: str, instance_ids: Collection[str], logger=None
    ) -> None:
        """Deregisters instances from a Cloud Map service, issuing every call before awaiting them."""
        logger = logger or logging.getLogger("dagster_cloud.EcsClient")
        if not instance_ids:
            return

        operation_ids_by_instance_id: dict[str, str] = {}
        for instance_id in instance_ids:
            logger.info(f"Deregistering instance {instance_id} from Cloud Map service {service_id}")
            try:
                response = self.service_discovery.deregister_instance(
                    ServiceId=service_id, InstanceId=instance_id
                )
            except botocore.exceptions.ClientError as error:
                # Already gone, e.g. delete_service removed it between our list and this call.
                if error.response["Error"]["Code"] == "InstanceNotFound":
                    continue
                raise
            operation_ids_by_instance_id[instance_id] = response["OperationId"]

        self._wait_for_service_discovery_operations(
            operation_ids_by_instance_id,
            f"deregister instances from Cloud Map service {service_id}",
        )

    def reconcile_service_discovery_instances(self, service: Service, logger=None) -> None:
        """Makes a Cloud Map service's instances match its ECS service's running tasks.

        Registers tasks that are running but not registered (for example a replacement task that
        ECS started after a health check failure) and deregisters instances whose task is gone.
        ECS does this itself for same-account services, so this is a no-op for them.

        Registration and deregistration are attempted independently and failures are logged
        rather than raised, because the next pass retries them.
        """
        logger = logger or logging.getLogger("dagster_cloud.EcsClient")

        if not self.uses_cross_account_service_discovery:
            return

        service_registry_arn = service.service_discovery_arn
        if not service_registry_arn:
            logger.warning(
                f"No Cloud Map service named {service.name} found in namespace"
                f" {self.service_discovery_namespace_id}; skipping service discovery"
                " reconciliation for it."
            )
            return
        service_id = self._service_discovery_id_from_arn(service_registry_arn)

        live_tasks: list[Mapping[str, Any]] = []
        # DescribeTasks is eventually consistent: a task ListTasks just reported RUNNING can come
        # back under "failures" (for example MISSING). Treat those as still alive rather than
        # deregistering a healthy code server.
        unresolved_instance_ids: set[str] = set()
        for page in self.ecs.get_paginator("list_tasks").paginate(
            cluster=self.cluster_name,
            serviceName=service.name,
            desiredStatus="RUNNING",
            PaginationConfig={"PageSize": ECS_LIST_PAGE_SIZE},
        ):
            if not page["taskArns"]:
                continue
            response = self.ecs.describe_tasks(cluster=self.cluster_name, tasks=page["taskArns"])
            live_tasks.extend(response.get("tasks", []))
            unresolved_instance_ids.update(
                self._instance_id_for_task_arn(failure["arn"])
                for failure in response.get("failures", [])
            )

        live_instance_ids = {
            self._instance_id_for_task_arn(task["taskArn"]) for task in live_tasks
        } | unresolved_instance_ids
        registered_instance_ids = self._list_service_discovery_instance_ids(service_id)

        # desiredStatus=RUNNING above also returns tasks still PROVISIONING or PENDING. Those stay in
        # live_instance_ids so nothing gets deregistered, but only tasks that are actually RUNNING
        # are registered: a pending one may have no address yet and is not listening anyway.
        tasks_to_register = [
            task
            for task in live_tasks
            if task.get("lastStatus") == "RUNNING"
            and self._instance_id_for_task_arn(task["taskArn"]) not in registered_instance_ids
        ]
        stale_instance_ids = registered_instance_ids - live_instance_ids

        if not tasks_to_register and not stale_instance_ids:
            logger.debug(
                f"Cloud Map service {service_id} already matches the {len(live_instance_ids)}"
                f" running task(s) of {service.name}"
            )
            return

        if tasks_to_register:
            try:
                self._register_service_discovery_instances(
                    tasks=tasks_to_register,
                    service_registry_arn=service_registry_arn,
                    logger=logger,
                )
            except botocore.exceptions.ClientError as error:
                if error.response["Error"]["Code"] == "ServiceNotFound":
                    # delete_service removed the Cloud Map service after we looked it up: the code
                    # server is being torn down, so there is nothing to register into.
                    logger.debug(
                        f"Cloud Map service {service_id} for {service.name} was deleted during"
                        " reconciliation; skipping registration"
                    )
                else:
                    logger.exception(
                        f"Failed to register {len(tasks_to_register)} task(s) of {service.name}"
                        f" with Cloud Map service {service_id}; will retry on the next pass"
                    )
            except Exception:
                logger.exception(
                    f"Failed to register {len(tasks_to_register)} task(s) of {service.name} with"
                    f" Cloud Map service {service_id}; will retry on the next pass"
                )

        if stale_instance_ids:
            try:
                self._deregister_service_discovery_instances(
                    service_id=service_id, instance_ids=stale_instance_ids, logger=logger
                )
            except Exception:
                logger.exception(
                    f"Failed to deregister {len(stale_instance_ids)} stale instance(s) of"
                    f" {service.name} from Cloud Map service {service_id}; will retry on the next"
                    " pass"
                )

    def _check_for_stopped_tasks(self, service_name):
        stopped = self.ecs.list_tasks(
            cluster=self.cluster_name,
            serviceName=service_name,
            desiredStatus="STOPPED",
        ).get("taskArns")
        if stopped:
            stopped_tasks = self.ecs.describe_tasks(cluster=self.cluster_name, tasks=stopped).get(
                "tasks"
            )

            stopped_tasks = sorted(
                stopped_tasks,
                key=lambda task: task["createdAt"].timestamp(),
                reverse=True,
            )
            return stopped_tasks
        return []

    def _check_all_essential_containers_are_running(self, task) -> bool:
        task_definition = self.ecs.describe_task_definition(
            taskDefinition=task.get("taskDefinitionArn"),
        ).get("taskDefinition")

        essential_containers = {
            check.not_none(container.get("name"))
            for container in task_definition.get("containerDefinitions", [])
            if container.get("essential") and container.get("name")
        }

        # Just because the task is RUNNING doesn't mean everything has started up correctly -
        # sometimes it briefly thinks it is RUNNING even though individual containers have STOPPED.
        # Wait for all essential containers to be running_tasks too before declaring victory.
        return all(
            container["name"] not in essential_containers or container["lastStatus"] == "RUNNING"
            for container in task["containers"]
        )

    def _get_service_discovery_id(self, hostname):
        service_name = hostname.split("." + self.namespace)[0]

        paginator = self.service_discovery.get_paginator("list_services")
        for page in paginator.paginate(
            Filters=[
                {
                    "Name": "NAMESPACE_ID",
                    "Values": [
                        self.service_discovery_namespace_id,
                    ],
                    "Condition": "EQ",
                },
            ],
        ):
            for service in page["Services"]:
                if service["Name"] == service_name:
                    return service["Id"]

    def get_service_discovery_arn(self, service_name: str) -> str | None:
        """ARN of the Cloud Map service with this name in the agent's namespace, or None."""
        arn = self._service_discovery_arns_by_name.get(service_name)
        if arn is None and self._service_discovery_arn_cache_may_refresh():
            self._refresh_service_discovery_arn_cache()
            arn = self._service_discovery_arns_by_name.get(service_name)
        return arn

    def _service_discovery_arn_cache_may_refresh(self) -> bool:
        refreshed_at = self._service_discovery_arns_refreshed_at
        return (
            refreshed_at is None
            or time.time() - refreshed_at
            >= SERVICE_DISCOVERY_ARN_CACHE_MIN_REFRESH_INTERVAL_SECONDS
        )

    def _refresh_service_discovery_arn_cache(self) -> None:
        arns_by_name: dict[str, str] = {}
        paginator = self.service_discovery.get_paginator("list_services")
        for page in paginator.paginate(
            Filters=[
                {
                    "Name": "NAMESPACE_ID",
                    "Values": [
                        self.service_discovery_namespace_id,
                    ],
                    "Condition": "EQ",
                },
            ],
        ):
            for service in page["Services"]:
                if service.get("Arn"):
                    arns_by_name[service["Name"]] = service["Arn"]
        # Merge rather than replace: _create_service may have seeded a name while the listing
        # above was in flight, and that name would be missing from this (older) snapshot. Names
        # are removed by delete_service, not here.
        self._service_discovery_arns_by_name.update(arns_by_name)
        self._service_discovery_arns_refreshed_at = time.time()

    def _infer_assign_public_ip(self):
        # https://docs.aws.amazon.com/AmazonECS/latest/userguide/fargate-task-networking.html
        # Assign a public IP if any of the subnets are public
        route_tables = self.ec2.route_tables.filter(
            Filters=[
                {"Name": "association.subnet-id", "Values": self.subnet_ids},
            ]
        )

        # Consider a subnet to be public if it has a route that targets
        # an internet gateway; private subnets have routes that target NAT gateways
        for route_table in route_tables:
            if any(route.nat_gateway_id for route in route_table.routes):
                return "DISABLED"
        return "ENABLED"

    def get_task_logs(self, task_arn, container_name, limit=10):
        task = self.ecs.describe_tasks(cluster=self.cluster_name, tasks=[task_arn]).get("tasks")[0]

        task_definition_arn = task.get("taskDefinitionArn")
        task_definition = self.ecs.describe_task_definition(taskDefinition=task_definition_arn).get(
            "taskDefinition"
        )

        matching_container_definitions = [
            container_definition
            for container_definition in task_definition.get("containerDefinitions", [])
            if container_definition["name"] == container_name
        ]
        if not matching_container_definitions:
            raise Exception(f"Could not find container with name {container_name}")

        container_definition = matching_container_definitions[0]

        log_stream_prefix = (
            container_definition.get("logConfiguration").get("options").get("awslogs-stream-prefix")
        )
        container_name = container_definition.get("name")
        task_id = task_arn.split("/")[-1]

        log_stream = f"{log_stream_prefix}/{container_name}/{task_id}"

        events = self.logs.get_log_events(
            logGroupName=self.log_group, logStreamName=log_stream, limit=limit
        ).get("events")

        return [event.get("message") for event in events]
