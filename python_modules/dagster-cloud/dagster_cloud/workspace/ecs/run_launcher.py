import dagster._check as check
from dagster_aws.ecs import EcsRunLauncher
from dagster_aws.ecs.launcher import RunArgs, RunContext
from dagster_shared.record import copy

from dagster_cloud.instance import DagsterCloudAgentInstance
from dagster_cloud.workspace.ecs.utils import get_run_task_definition_family
from dagster_cloud.workspace.user_code_launcher.utils import get_instance_ref_for_user_code


def get_run_args_for_user_code(run_args: RunArgs) -> RunArgs:
    if run_args.instance_ref is None:
        return run_args
    return copy(run_args, instance_ref=get_instance_ref_for_user_code(run_args.instance_ref))


class CloudEcsRunLauncher(EcsRunLauncher[DagsterCloudAgentInstance]):
    def _get_run_task_definition_family(self, run) -> str:
        return get_run_task_definition_family(
            self._task_definition_prefix,
            self._instance.organization_name,
            check.not_none(self._instance.deployment_name),
            check.not_none(run.remote_job_origin),
        )

    def _get_command_args(self, run_args: RunArgs, context: RunContext):
        return super()._get_command_args(get_run_args_for_user_code(run_args), context)
