import base64
import io
import json
import os
import random
import string
import sys
import time
from collections.abc import Iterator, Mapping, Sequence
from contextlib import ExitStack, contextmanager
from typing import Any, Literal, TextIO

import dagster._check as check
from dagster._annotations import preview
from dagster._core.definitions.metadata import RawMetadataMapping
from dagster._core.definitions.metadata.metadata_value import UrlMetadataValue
from dagster._core.definitions.resource_annotation import TreatAsResourceParam
from dagster._core.errors import DagsterExecutionInterruptedError, DagsterPipesExecutionError
from dagster._core.execution.context.asset_execution_context import AssetExecutionContext
from dagster._core.execution.context.op_execution_context import OpExecutionContext
from dagster._core.pipes.client import (
    PipesClient,
    PipesClientCompletedInvocation,
    PipesContextInjector,
    PipesMessageReader,
)
from dagster._core.pipes.context import PipesSession
from dagster._core.pipes.utils import (
    PipesBlobStoreMessageReader,
    PipesChunkedLogReader,
    PipesCompositeMessageReader,
    PipesLogReader,
    open_pipes_session,
)
from dagster_pipes import PipesBlobStoreMessageWriter, PipesContextData, PipesExtras, PipesParams
from databricks.sdk import WorkspaceClient
from databricks.sdk.service import files, jobs
from pydantic import Field

_CONTEXT_FILENAME = "context.json"


# #########################
# ##### Base Class
# #########################


class BasePipesDatabricksClient(PipesClient):
    def __init__(
        self,
        client: WorkspaceClient,
        context_injector: PipesContextInjector | None = None,
        message_reader: PipesMessageReader | None = None,
        poll_interval_seconds: float = 5,
        forward_termination: bool = True,
    ):
        self.client = client
        self.context_injector = check.opt_inst_param(
            context_injector,
            "context_injector",
            PipesContextInjector,
        )
        self.message_reader = check.opt_inst_param(
            message_reader,
            "message_reader",
            PipesMessageReader,
        )
        self.poll_interval_seconds = check.numeric_param(
            poll_interval_seconds, "poll_interval_seconds"
        )
        self.forward_termination = check.bool_param(forward_termination, "forward_termination")

    def run(
        self,
        *,
        context: OpExecutionContext | AssetExecutionContext,
        extras: PipesExtras | None = None,
        **kwargs,
    ):
        raise NotImplementedError()

    def _poll_til_success(
        self, context: OpExecutionContext | AssetExecutionContext, run_id: int
    ) -> None:
        # poll the Databricks run until it reaches RunResultState.SUCCESS, raising otherwise

        last_observed_state = None
        while True:
            run_state = self._get_run_state(run_id)
            if run_state.life_cycle_state != last_observed_state:
                context.log.info(
                    f"[pipes] Databricks run {run_id} observed state transition to {run_state.life_cycle_state}"
                )
            last_observed_state = run_state.life_cycle_state

            if run_state.life_cycle_state in (
                jobs.RunLifeCycleState.TERMINATED,
                jobs.RunLifeCycleState.SKIPPED,
            ):
                if run_state.result_state == jobs.RunResultState.SUCCESS:
                    break
                else:
                    raise DagsterPipesExecutionError(
                        f"Error running Databricks job: {run_state.state_message}"
                    )
            elif run_state.life_cycle_state == jobs.RunLifeCycleState.INTERNAL_ERROR:
                raise DagsterPipesExecutionError(
                    f"Error running Databricks job: {run_state.state_message}"
                )

            time.sleep(self.poll_interval_seconds)

    def _poll_til_terminating(self, run_id: int) -> None:
        # Wait to see the job enters a state that indicates the underlying task is no longer executing
        # TERMINATING: "The task of this run has completed, and the cluster and execution context are being cleaned up."
        while True:
            run_state = self._get_run_state(run_id)
            if run_state.life_cycle_state in (
                jobs.RunLifeCycleState.TERMINATING,
                jobs.RunLifeCycleState.TERMINATED,
                jobs.RunLifeCycleState.SKIPPED,
                jobs.RunLifeCycleState.INTERNAL_ERROR,
            ):
                return

            time.sleep(self.poll_interval_seconds)

    def _get_run_state(self, run_id: int) -> jobs.RunState:
        run = self.client.jobs.get_run(run_id)
        if run.state is None:
            check.failed("Databricks job run state is None")
        return run.state

    def _extract_dagster_metadata(self, run_id: int) -> RawMetadataMapping:
        metadata: RawMetadataMapping = {}

        run = self.client.jobs.get_run(run_id)

        metadata["Databricks Job Run ID"] = str(run_id)

        if run_page_url := run.run_page_url:
            metadata["Databricks Job Run URL"] = UrlMetadataValue(run_page_url)

        return metadata

    def _submit_multi_task_and_poll(
        self,
        *,
        context: OpExecutionContext | AssetExecutionContext,
        extras: PipesExtras | None,
        tasks: Sequence[jobs.SubmitTask],
        submit_args: Mapping[str, Any] | None,
        context_injector: PipesContextInjector,
        message_reader: PipesMessageReader,
    ) -> PipesClientCompletedInvocation:
        """Shared implementation for multi-task job submission and polling.

        Each task is enriched with its own per-writer Pipes bootstrap params so that
        concurrent tasks never collide on a shared message destination. The message reader
        is expected to be a :py:class:`PipesCompositeMessageReader` with one child per task
        (or a single-writer reader, for legacy callers that are OK with tasks sharing a
        destination).
        """
        with open_pipes_session(
            context=context,
            extras=extras,
            context_injector=context_injector,
            message_reader=message_reader,
        ) as pipes_session:
            enriched_tasks = []
            for i, task in enumerate(tasks):
                submit_task_dict = task.as_dict()
                submit_task_dict = self._enrich_submit_task_dict(
                    context=context,
                    session=pipes_session,
                    submit_task_dict=submit_task_dict,
                    writer_index=i,
                )
                enriched_tasks.append(jobs.SubmitTask.from_dict(submit_task_dict))

            run_id = self.client.jobs.submit(
                tasks=enriched_tasks,
                **(submit_args or {}),
            ).bind()["run_id"]

            try:
                self._poll_til_success(context, run_id)
            except DagsterExecutionInterruptedError as e:
                if self.forward_termination:
                    context.log.info("[pipes] execution interrupted, canceling Databricks job.")
                    self.client.jobs.cancel_run(run_id)
                    self._poll_til_terminating(run_id)
                raise e

        return PipesClientCompletedInvocation(
            pipes_session, metadata=self._extract_dagster_metadata(run_id)
        )

    def _run_job_and_poll(
        self,
        *,
        context: OpExecutionContext | AssetExecutionContext,
        extras: PipesExtras | None,
        job_id: int,
        job_parameters: Mapping[str, str] | None,
        run_now_args: Mapping[str, Any] | None,
        context_injector: PipesContextInjector,
        message_reader: PipesMessageReader,
    ) -> PipesClientCompletedInvocation:
        """Shared implementation for triggering an existing job with `run_now` and polling.

        `run_now` can't modify the job's tasks or compute, so Pipes bootstrap params are passed
        as job parameters. Every task in the run receives the same values.
        """
        if run_now_args and "job_parameters" in run_now_args:
            raise ValueError("Pass job parameters with `job_parameters`, not `run_now_args`.")
        with open_pipes_session(
            context=context,
            extras=extras,
            context_injector=context_injector,
            message_reader=message_reader,
        ) as pipes_session:
            bootstrap_params = pipes_session.get_bootstrap_env_vars()
            conflicting_keys = set(job_parameters or {}) & set(bootstrap_params)
            if conflicting_keys:
                raise ValueError(
                    f"Job parameters {sorted(conflicting_keys)} are reserved for Dagster Pipes."
                )

            run_id = check.not_none(
                self.client.jobs.run_now(
                    job_id=job_id,
                    job_parameters={**(job_parameters or {}), **bootstrap_params},
                    **(run_now_args or {}),
                ).run_id
            )

            try:
                self._poll_til_success(context, run_id)
            except DagsterExecutionInterruptedError as e:
                if self.forward_termination:
                    context.log.info("[pipes] execution interrupted, canceling Databricks job.")
                    self.client.jobs.cancel_run(run_id)
                    self._poll_til_terminating(run_id)
                raise e

        return PipesClientCompletedInvocation(
            pipes_session, metadata=self._extract_dagster_metadata(run_id)
        )

    def _enrich_submit_task_dict(
        self,
        context: OpExecutionContext | AssetExecutionContext,
        session: PipesSession,
        submit_task_dict: dict[str, Any],
        writer_index: int = 0,
    ) -> dict[str, Any]:
        raise NotImplementedError()

    def get_task_fields_which_support_cli_parameters(self) -> set[str]:
        return {"spark_python_task", "python_wheel_task"}


# #########################
# ##### Databricks
# #########################


class PipesDatabricksClient(BasePipesDatabricksClient, TreatAsResourceParam):
    """Pipes client for databricks.

    Args:
        client (WorkspaceClient): A databricks `WorkspaceClient` object.
        env (Optional[Mapping[str,str]]: An optional dict of environment
            variables to pass to the databricks job.
        context_injector (Optional[PipesContextInjector]): A context injector to use to inject
            context into the k8s container process. Defaults to :py:class:`PipesDbfsContextInjector`.
        message_reader (Optional[PipesMessageReader]): A message reader to use to read messages
            from the databricks job. Defaults to :py:class:`PipesDbfsMessageReader`.
        poll_interval_seconds (float): How long to sleep between checking the status of the job run.
            Defaults to 5.
        forward_termination (bool): Whether to cancel the Databricks job if the orchestration process
            is interrupted or canceled. Defaults to True.
    """

    env: Mapping[str, str] | None = Field(
        default=None,
        description="An optional dict of environment variables to pass to the subprocess.",
    )

    def __init__(
        self,
        client: WorkspaceClient,
        env: Mapping[str, str] | None = None,
        context_injector: PipesContextInjector | None = None,
        message_reader: PipesMessageReader | None = None,
        poll_interval_seconds: float = 5,
        forward_termination: bool = True,
    ):
        self.env = env
        super().__init__(
            client=client,
            context_injector=context_injector,
            message_reader=message_reader,
            poll_interval_seconds=poll_interval_seconds,
            forward_termination=forward_termination,
        )

    @classmethod
    def _is_dagster_maintained(cls) -> bool:
        return True

    def get_default_message_reader(self, task: jobs.SubmitTask) -> "PipesDbfsMessageReader":
        # include log readers if the user is writing their logs to DBFS

        new_cluster_logging_configured = (
            task.as_dict().get("new_cluster", {}).get("cluster_log_conf", {}).get("dbfs", None)
        )

        existing_cluster_has_logging_configured = False
        if task.existing_cluster_id is not None:
            cluster = self.client.clusters.get(cluster_id=task.existing_cluster_id).as_dict()

            if cluster.get("cluster_log_conf", {}).get("dbfs", None):
                existing_cluster_has_logging_configured = True

        if (
            isinstance(self.message_reader, PipesDbfsMessageReader)
            and self.message_reader.include_stdio_in_messages
        ):  # logs will be coming from Pipes messages, we don't need to create log readers
            create_log_readers = False
        elif new_cluster_logging_configured or existing_cluster_has_logging_configured:
            create_log_readers = True
        else:
            create_log_readers = False

        if create_log_readers:
            log_readers = [
                PipesDbfsLogReader(
                    client=self.client,
                    remote_log_name="stdout",
                    target_stream=sys.stdout,
                    debug_info="reader for stdout",
                ),
                PipesDbfsLogReader(
                    client=self.client,
                    remote_log_name="stderr",
                    target_stream=sys.stderr,
                    debug_info="reader fo stderr",
                ),
            ]
        else:
            log_readers = None
        return PipesDbfsMessageReader(
            client=self.client,
            log_readers=log_readers,
        )

    def run(  # ty: ignore[incompatible-method-override]
        self,
        *,
        context: OpExecutionContext | AssetExecutionContext,
        extras: PipesExtras | None = None,
        task: jobs.SubmitTask,
        submit_args: Mapping[str, Any] | None = None,
    ) -> PipesClientCompletedInvocation:
        """Synchronously execute a Databricks job with the pipes protocol.

        Args:
            task (databricks.sdk.service.jobs.SubmitTask): Specification of the databricks
                task to run. If `existing_cluster_id` key is set, Pipes bootstrap parameters will be
                passed via task parameters, which are exposed as CLI arguments for Python scripts.
                They are going to be merged with any existing parameters in the task.
                See `Databricks documentation <https://docs.databricks.com/en/jobs/create-run-jobs.html#pass-parameters-to-a-databricks-job-task>`_
                for more information. In order to initialize Pipes in the task, the task code must have
                py:class:`dagster_pipes.PipesCliArgsParamsLoader` explicitly passed to
                py:function:`dagster_pipes.open_pipes_session. If `existing_cluster_id` key is not set,
                a new cluster will be created, and Pipes bootstrap parameters will be passed via environment
                variables in `spark_env_vars` (if there is an existing dictionary here, the Pipes environment
                variables will be merged in). This doesn't require any special setup in the task code.
                All other fields will be passed unaltered under the `tasks` arg to `WorkspaceClient.jobs.submit`.
            context (Union[OpExecutionContext, AssetExecutionContext]): The context from the executing op or asset.
            extras (Optional[PipesExtras]): An optional dict of extra parameters to pass to the
                subprocess.
            submit_args (Optional[Mapping[str, Any]]): Additional keyword arguments that will be
                forwarded as-is to `WorkspaceClient.jobs.submit`.

        Returns:
            PipesClientCompletedInvocation: Wrapper containing results reported by the external
                process.
        """
        context_injector = self.context_injector or PipesDbfsContextInjector(client=self.client)
        message_reader = self.message_reader or self.get_default_message_reader(task)
        with open_pipes_session(
            context=context,
            extras=extras,
            context_injector=context_injector,
            message_reader=message_reader,
        ) as pipes_session:
            submit_task_dict = task.as_dict()

            submit_task_dict = self._enrich_submit_task_dict(
                context=context, session=pipes_session, submit_task_dict=submit_task_dict
            )

            task = jobs.SubmitTask.from_dict(submit_task_dict)
            run_id = self.client.jobs.submit(
                tasks=[task],
                **(submit_args or {}),
            ).bind()["run_id"]

            try:
                self._poll_til_success(context, run_id)
            except DagsterExecutionInterruptedError:
                if self.forward_termination:
                    context.log.info("[pipes] execution interrupted, canceling Databricks job.")
                    self.client.jobs.cancel_run(run_id)
                    self._poll_til_terminating(run_id)
                raise

        return PipesClientCompletedInvocation(
            pipes_session, metadata=self._extract_dagster_metadata(run_id)
        )

    @preview
    def run_multi_task(
        self,
        *,
        context: OpExecutionContext | AssetExecutionContext,
        extras: PipesExtras | None = None,
        tasks: Sequence[jobs.SubmitTask],
        submit_args: Mapping[str, Any] | None = None,
    ) -> PipesClientCompletedInvocation:
        """Synchronously execute a multi-task Databricks job with the pipes protocol.

        Args:
            tasks (Sequence[databricks.sdk.service.jobs.SubmitTask]): A sequence of task
                specifications to run as a multi-task Databricks job. Each task is enriched with
                Pipes bootstrap parameters following the same rules as the single-task ``run`` method.
            context (Union[OpExecutionContext, AssetExecutionContext]): The context from the executing op or asset.
            extras (Optional[PipesExtras]): An optional dict of extra parameters to pass to the
                subprocess.
            submit_args (Optional[Mapping[str, Any]]): Additional keyword arguments that will be
                forwarded as-is to ``WorkspaceClient.jobs.submit``.

        Returns:
            PipesClientCompletedInvocation: Wrapper containing results reported by the external
                process.
        """
        if not tasks:
            raise ValueError("tasks sequence cannot be empty")
        context_injector = self.context_injector or PipesDbfsContextInjector(client=self.client)
        # When no reader is user-provided, build one reader per task and compose them in a
        # composite reader. This gives each task its own independent DBFS destination so concurrent
        # writers never collide. If the user provides their own reader, we pass it through
        # unchanged; responsibility for multi-writer safety is theirs (e.g. they may have
        # provided a PipesCompositeMessageReader directly).
        if self.message_reader is None:
            message_reader: PipesMessageReader = PipesCompositeMessageReader(
                [self.get_default_message_reader(task) for task in tasks]
            )
        else:
            message_reader = self.message_reader
        return self._submit_multi_task_and_poll(
            context=context,
            extras=extras,
            tasks=tasks,
            submit_args=submit_args,
            context_injector=context_injector,
            message_reader=message_reader,
        )

    @preview
    def run_job(
        self,
        *,
        context: OpExecutionContext | AssetExecutionContext,
        job_id: int,
        job_parameters: Mapping[str, str] | None = None,
        extras: PipesExtras | None = None,
        run_now_args: Mapping[str, Any] | None = None,
    ) -> PipesClientCompletedInvocation:
        """Synchronously trigger an existing Databricks job with the pipes protocol.

        Pipes bootstrap params are passed as the ``DAGSTER_PIPES_CONTEXT`` and
        ``DAGSTER_PIPES_MESSAGES`` job parameters. Notebook tasks read them with
        :py:class:`dagster_pipes.PipesDatabricksNotebookWidgetsParamsLoader`; Python script tasks
        must forward them as ``--dagster-pipes-context``/``--dagster-pipes-messages`` task
        parameters and use :py:class:`dagster_pipes.PipesCliArgsParamsLoader`. Only one task per
        run should report back with Pipes, since all tasks receive the same params.

        Args:
            context (Union[OpExecutionContext, AssetExecutionContext]): The context from the executing op or asset.
            job_id (int): The ID of the Databricks job to run.
            job_parameters (Optional[Mapping[str, str]]): Job parameters for this run, merged with
                the Pipes bootstrap params.
            extras (Optional[PipesExtras]): An optional dict of extra parameters to pass to the
                subprocess.
            run_now_args (Optional[Mapping[str, Any]]): Additional keyword arguments that will be
                forwarded as-is to ``WorkspaceClient.jobs.run_now``.

        Returns:
            PipesClientCompletedInvocation: Wrapper containing results reported by the external
                process.
        """
        return self._run_job_and_poll(
            context=context,
            extras=extras,
            job_id=job_id,
            job_parameters=job_parameters,
            run_now_args=run_now_args,
            context_injector=self.context_injector or PipesDbfsContextInjector(client=self.client),
            message_reader=self.message_reader or PipesDbfsMessageReader(client=self.client),
        )

    def _enrich_submit_task_dict(
        self,
        context: OpExecutionContext | AssetExecutionContext,
        session: PipesSession,
        submit_task_dict: dict[str, Any],
        writer_index: int = 0,
    ) -> dict[str, Any]:
        # Per-writer helpers return a single-element list for non-composite readers.
        # Clamp the index so that a user-supplied single-writer reader doesn't cause
        # an IndexError when multiple tasks share the same destination.
        env_vars_list = session.get_per_writer_bootstrap_env_vars()
        cli_args_list = session.get_per_writer_bootstrap_cli_arguments()
        clamped_index = min(writer_index, len(env_vars_list) - 1)
        per_writer_env_vars = env_vars_list[clamped_index]
        per_writer_cli_args = cli_args_list[clamped_index]

        if "existing_cluster_id" in submit_task_dict:
            # we can't set env vars on an existing cluster
            # so we must use CLI to pass Pipes params
            cli_args = per_writer_cli_args

            for task_type in self.get_task_fields_which_support_cli_parameters():
                if task_type in submit_task_dict:
                    existing_params = submit_task_dict[task_type].get("parameters", [])

                    # merge the existing parameters with the CLI arguments
                    for key, value in cli_args.items():
                        existing_params.extend([key, value])

                    submit_task_dict[task_type]["parameters"] = existing_params
                    context.log.debug(
                        f'Passing Pipes bootstrap parameters via Databricks parameters as "{key}.parameters". Make sure to use the PipesCliArgsParamsLoader in the task.'
                    )
                    break

            # use env vars to pass pipes context in case of notebook_task
            if submit_task_dict.get("notebook_task"):
                existing_params = submit_task_dict["notebook_task"].get("base_parameters", {})
                # merge the existing parameters with the CLI arguments
                existing_params = {**existing_params, **per_writer_env_vars}
                submit_task_dict["notebook_task"]["base_parameters"] = existing_params

        else:
            submit_task_dict["new_cluster"]["spark_env_vars"] = {
                **submit_task_dict["new_cluster"].get("spark_env_vars", {}),
                **(self.env or {}),
                **per_writer_env_vars,
            }

        submit_task_dict["tags"] = {
            **submit_task_dict.get("tags", {}),
            **session.default_remote_invocation_info,
        }

        return submit_task_dict


@contextmanager
def dbfs_tempdir(dbfs_client: files.DbfsAPI) -> Iterator[str]:
    dirname = "".join(random.choices(string.ascii_letters, k=30))
    tempdir = f"/tmp/{dirname}"
    dbfs_client.mkdirs(tempdir)
    try:
        yield tempdir
    finally:
        dbfs_client.delete(tempdir, recursive=True)


class PipesDbfsContextInjector(PipesContextInjector):
    """A context injector that injects context into a Databricks job by writing a JSON file to DBFS.

    Args:
        client (WorkspaceClient): A databricks `WorkspaceClient` object.
    """

    def __init__(self, *, client: WorkspaceClient):
        super().__init__()
        self.dbfs_client = files.DbfsAPI(client.api_client)

    @contextmanager
    def inject_context(self, context: "PipesContextData") -> Iterator[PipesParams]:
        """Inject context to external environment by writing it to an automatically-generated
        DBFS temporary file as JSON and exposing the path to the file.

        Args:
            context (PipesContextData): The context data to inject.

        Yields:
            PipesParams: A dict of parameters that can be used by the external process to locate and
                load the injected context data.
        """
        with dbfs_tempdir(self.dbfs_client) as tempdir:
            path = os.path.join(tempdir, _CONTEXT_FILENAME)
            contents = base64.b64encode(json.dumps(context).encode("utf-8")).decode("utf-8")
            self.dbfs_client.put(path, contents=contents, overwrite=True)
            yield {"path": path}

    def no_messages_debug_text(self) -> str:
        return (
            "Attempted to inject context via a temporary file in dbfs. Expected"
            " PipesDbfsContextLoader to be explicitly passed to open_dagster_pipes in the external"
            " process."
        )


class PipesDbfsMessageReader(PipesBlobStoreMessageReader):
    """Message reader that reads messages by periodically reading message chunks from an
    automatically-generated temporary directory on DBFS.

    If `log_readers` is passed, this reader will also start the passed readers
    when the first message is received from the external process.

    Args:
        interval (float): interval in seconds between attempts to download a chunk
        client (WorkspaceClient): A databricks `WorkspaceClient` object.
        cluster_log_root (Optional[str]): The root path on DBFS where the cluster logs are written.
            If set, this will be used to read stderr/stdout logs.
        include_stdio_in_messages (bool): Whether to send stdout/stderr to Dagster via Pipes messages. Defaults to False.
        log_readers (Optional[Sequence[PipesLogReader]]): A set of log readers for logs on DBFS.
    """

    def __init__(
        self,
        *,
        interval: float = 10,
        client: WorkspaceClient,
        include_stdio_in_messages: bool = False,
        log_readers: Sequence[PipesLogReader] | None = None,
    ):
        self.include_stdio_in_messages = check.bool_param(
            include_stdio_in_messages, "include_stdio_in_messages"
        )
        super().__init__(
            interval=interval,
            log_readers=log_readers,
        )
        self.dbfs_client = files.DbfsAPI(client.api_client)

    @contextmanager
    def get_params(self) -> Iterator[PipesParams]:
        with ExitStack() as stack:
            params: PipesParams = {}
            params["path"] = stack.enter_context(dbfs_tempdir(self.dbfs_client))
            params[PipesBlobStoreMessageWriter.INCLUDE_STDIO_IN_MESSAGES_KEY] = (
                self.include_stdio_in_messages
            )
            yield params

    def messages_are_readable(self, params: PipesParams) -> bool:
        try:
            return self.dbfs_client.get_status(params["path"]) is not None
        except Exception:
            return False

    def download_messages_chunk(self, index: int, params: PipesParams) -> str | None:
        message_path = os.path.join(params["path"], f"{index}.json")
        try:
            raw_message = self.dbfs_client.read(message_path)
            message_data = check.not_none(raw_message.data, "Read message with null data.")
            # Files written to dbfs using the Python IO interface used in PipesDbfsMessageWriter are
            # base64-encoded.
            return base64.b64decode(message_data).decode("utf-8")
        # An error here is an expected result, since an IOError will be thrown if the next message
        # chunk doesn't yet exist. Swallowing the error here is equivalent to doing a no-op on a
        # status check showing a non-existent file.
        except OSError:
            return None

    def no_messages_debug_text(self) -> str:
        return (
            "Attempted to read messages from a temporary file in dbfs. Expected"
            " PipesDbfsMessageWriter to be explicitly passed to open_dagster_pipes in the external"
            " process."
        )


class PipesDbfsLogReader(PipesChunkedLogReader):
    """Reader that reads a log file from DBFS.

    Args:
        interval (float): interval in seconds between attempts to download a log chunk
        remote_log_name (Literal["stdout", "stderr"]): The name of the log file to read.
        target_stream (TextIO): The stream to which to forward log chunks that have been read.
        client (WorkspaceClient): A databricks `WorkspaceClient` object.
        debug_info (Optional[str]): An optional message containing debug information about the log reader.
    """

    def __init__(
        self,
        *,
        interval: float = 10,
        remote_log_name: Literal["stdout", "stderr"],
        target_stream: TextIO,
        client: WorkspaceClient,
        debug_info: str | None = None,
    ):
        super().__init__(interval=interval, target_stream=target_stream)
        self.dbfs_client = files.DbfsAPI(client.api_client)
        self.remote_log_name = remote_log_name
        self.log_position = 0
        self.log_modification_time = None
        self.log_path = None
        self._debug_info = debug_info

    @property
    def debug_info(self) -> str | None:
        return self._debug_info

    def target_is_readable(self, params: PipesParams) -> bool:
        return self._get_log_path(params) is not None

    def download_log_chunk(self, params: PipesParams) -> str | None:
        log_path = self._get_log_path(params)
        if log_path is None:
            return None
        else:
            try:
                status = self.dbfs_client.get_status(log_path)
                # No need to download again if it hasn't changed
                if status.modification_time == self.log_modification_time:
                    return None
                read_response = self.dbfs_client.read(log_path)
                assert read_response.data
                content = base64.b64decode(read_response.data).decode("utf-8")
                chunk = content[self.log_position :]
                self.log_position = len(content)
                return chunk
            except OSError:
                return None

    @property
    def name(self) -> str:
        return f"PipesDbfsLogReader({self.remote_log_name})"

    # The directory containing logs will not exist until either 5 minutes have elapsed or the
    # job has finished.
    def _get_log_path(self, params: PipesParams) -> str | None:
        if self.log_path is None:
            cluster_driver_log_root = (
                params["extras"].get("cluster_driver_log_root") if "extras" in params else None
            )
            if cluster_driver_log_root is None:
                return None
            try:
                child_dirs = list(self.dbfs_client.list(cluster_driver_log_root))
            except OSError:
                child_dirs = []  # log root doesn't exist yet
            match = next(
                (
                    child_dir
                    for child_dir in child_dirs
                    if child_dir.path and child_dir.path.endswith(self.remote_log_name)
                ),
                None,
            )
            if match:
                self.log_path = f"dbfs:{match.path}"

        return self.log_path


# ####################################
# ##### Databricks Serverless
# ####################################


class PipesDatabricksServerlessClient(BasePipesDatabricksClient, TreatAsResourceParam):
    """Pipes client for Databricks Serverless.

    Args:
        client (WorkspaceClient): A databricks `WorkspaceClient` object.
        volume_path (str): Path to the volume that will be used by this client to read and write temporary files.
        context_injector (Optional[PipesContextInjector]): A context injector to use to inject
            context into the k8s container process. Defaults to :py:class:`PipesUnityCatalogVolumesContextInjector`.
        message_reader (Optional[PipesMessageReader]): A message reader to use to read messages
            from the Databricks Serverless job. Defaults to :py:class:`PipesUnityCatalogVolumesMessageReader`.
        poll_interval_seconds (float): How long to sleep between checking the status of the job run.
            Defaults to 5.
        forward_termination (bool): Whether to cancel the Databricks Serverless job if the orchestration process
            is interrupted or canceled. Defaults to True.
    """

    def __init__(
        self,
        client: WorkspaceClient,
        volume_path: str,
        context_injector: PipesContextInjector | None = None,
        message_reader: PipesMessageReader | None = None,
        poll_interval_seconds: float = 5,
        forward_termination: bool = True,
    ):
        self.volume_path = volume_path
        super().__init__(
            client=client,
            context_injector=context_injector,
            message_reader=message_reader,
            poll_interval_seconds=poll_interval_seconds,
            forward_termination=forward_termination,
        )

    @classmethod
    def _is_dagster_maintained(cls) -> bool:
        return True

    def run(  # ty: ignore[incompatible-method-override]
        self,
        *,
        context: OpExecutionContext | AssetExecutionContext,
        extras: PipesExtras | None = None,
        task: jobs.SubmitTask,
        submit_args: Mapping[str, Any] | None = None,
    ) -> PipesClientCompletedInvocation:
        """Synchronously execute a Databricks job with the pipes protocol.

        Args:
            task (databricks.sdk.service.jobs.SubmitTask): Specification of the Databricks Serverless
                task to run.

                Field `task_key` must be provided. One of the following task fields must be provided: `notebook_task`,
                `spark_python_task` or `python_wheel_task`. For Python tasks, field `environment_key` must be provided.

                Note that when `environment_key` is provided, `environments` must be passed
                in the `submit_args` of this method.
            context (Union[OpExecutionContext, AssetExecutionContext]): The context from the executing op or asset.
            extras (Optional[PipesExtras]): An optional dict of extra parameters to pass to the
                subprocess.
            submit_args (Optional[Mapping[str, Any]]): Additional keyword arguments that will be
                forwarded as-is to `WorkspaceClient.jobs.submit`.

        Returns:
            PipesClientCompletedInvocation: Wrapper containing results reported by the external
                process.
        """
        context_injector = self.context_injector or PipesUnityCatalogVolumesContextInjector(
            client=self.client, volume_path=self.volume_path
        )
        message_reader = self.message_reader or PipesUnityCatalogVolumesMessageReader(
            client=self.client,
            volume_path=self.volume_path,
        )
        with open_pipes_session(
            context=context,
            extras=extras,
            context_injector=context_injector,
            message_reader=message_reader,
        ) as pipes_session:
            submit_task_dict = task.as_dict()

            submit_task_dict = self._enrich_submit_task_dict(
                context=context, session=pipes_session, submit_task_dict=submit_task_dict
            )

            submit_task = jobs.SubmitTask.from_dict(submit_task_dict)
            run_id = self.client.jobs.submit(
                tasks=[submit_task],
                **(submit_args or {}),
            ).bind()["run_id"]

            try:
                self._poll_til_success(context, run_id)
            except DagsterExecutionInterruptedError:
                if self.forward_termination:
                    context.log.info("[pipes] execution interrupted, canceling Databricks job.")
                    self.client.jobs.cancel_run(run_id)
                    self._poll_til_terminating(run_id)
                raise

        return PipesClientCompletedInvocation(
            pipes_session, metadata=self._extract_dagster_metadata(run_id)
        )

    @preview
    def run_multi_task(
        self,
        *,
        context: OpExecutionContext | AssetExecutionContext,
        extras: PipesExtras | None = None,
        tasks: Sequence[jobs.SubmitTask],
        submit_args: Mapping[str, Any] | None = None,
    ) -> PipesClientCompletedInvocation:
        """Synchronously execute a multi-task Databricks Serverless job with the pipes protocol.

        Args:
            tasks (Sequence[databricks.sdk.service.jobs.SubmitTask]): A sequence of task
                specifications to run as a multi-task Databricks Serverless job. Each task is
                enriched with Pipes bootstrap parameters following the same rules as the
                single-task ``run`` method.
            context (Union[OpExecutionContext, AssetExecutionContext]): The context from the executing op or asset.
            extras (Optional[PipesExtras]): An optional dict of extra parameters to pass to the
                subprocess.
            submit_args (Optional[Mapping[str, Any]]): Additional keyword arguments that will be
                forwarded as-is to ``WorkspaceClient.jobs.submit``.

        Returns:
            PipesClientCompletedInvocation: Wrapper containing results reported by the external
                process.
        """
        if not tasks:
            raise ValueError("tasks sequence cannot be empty")
        context_injector = self.context_injector or PipesUnityCatalogVolumesContextInjector(
            client=self.client, volume_path=self.volume_path
        )
        # See `PipesDatabricksClient.run_multi_task` for rationale; serverless tasks get
        # independent UC Volumes tempdirs to avoid chunk-filename collisions.
        if self.message_reader is None:
            message_reader: PipesMessageReader = PipesCompositeMessageReader(
                [
                    PipesUnityCatalogVolumesMessageReader(
                        client=self.client,
                        volume_path=self.volume_path,
                    )
                    for _ in tasks
                ]
            )
        else:
            message_reader = self.message_reader
        return self._submit_multi_task_and_poll(
            context=context,
            extras=extras,
            tasks=tasks,
            submit_args=submit_args,
            context_injector=context_injector,
            message_reader=message_reader,
        )

    @preview
    def run_job(
        self,
        *,
        context: OpExecutionContext | AssetExecutionContext,
        job_id: int,
        job_parameters: Mapping[str, str] | None = None,
        extras: PipesExtras | None = None,
        run_now_args: Mapping[str, Any] | None = None,
    ) -> PipesClientCompletedInvocation:
        """Synchronously trigger an existing Databricks job with the pipes protocol.

        Pipes bootstrap params are passed as the ``DAGSTER_PIPES_CONTEXT`` and
        ``DAGSTER_PIPES_MESSAGES`` job parameters. Notebook tasks read them with
        :py:class:`dagster_pipes.PipesDatabricksNotebookWidgetsParamsLoader`; Python script tasks
        must forward them as ``--dagster-pipes-context``/``--dagster-pipes-messages`` task
        parameters and use :py:class:`dagster_pipes.PipesCliArgsParamsLoader`. Only one task per
        run should report back with Pipes, since all tasks receive the same params.

        Args:
            context (Union[OpExecutionContext, AssetExecutionContext]): The context from the executing op or asset.
            job_id (int): The ID of the Databricks job to run.
            job_parameters (Optional[Mapping[str, str]]): Job parameters for this run, merged with
                the Pipes bootstrap params.
            extras (Optional[PipesExtras]): An optional dict of extra parameters to pass to the
                subprocess.
            run_now_args (Optional[Mapping[str, Any]]): Additional keyword arguments that will be
                forwarded as-is to ``WorkspaceClient.jobs.run_now``.

        Returns:
            PipesClientCompletedInvocation: Wrapper containing results reported by the external
                process.
        """
        return self._run_job_and_poll(
            context=context,
            extras=extras,
            job_id=job_id,
            job_parameters=job_parameters,
            run_now_args=run_now_args,
            context_injector=self.context_injector
            or PipesUnityCatalogVolumesContextInjector(
                client=self.client, volume_path=self.volume_path
            ),
            message_reader=self.message_reader
            or PipesUnityCatalogVolumesMessageReader(
                client=self.client, volume_path=self.volume_path
            ),
        )

    def _enrich_submit_task_dict(
        self,
        context: OpExecutionContext | AssetExecutionContext,
        session: PipesSession,
        submit_task_dict: dict[str, Any],
        writer_index: int = 0,
    ) -> dict[str, Any]:
        # Per-writer helpers return a single-element list for non-composite readers.
        # Clamp the index so that a user-supplied single-writer reader doesn't cause
        # an IndexError when multiple tasks share the same destination.
        env_vars_list = session.get_per_writer_bootstrap_env_vars()
        cli_args_list = session.get_per_writer_bootstrap_cli_arguments()
        clamped_index = min(writer_index, len(env_vars_list) - 1)
        per_writer_env_vars = env_vars_list[clamped_index]
        per_writer_cli_args = cli_args_list[clamped_index]

        if "notebook_task" in submit_task_dict:
            existing_params = submit_task_dict["notebook_task"].get("base_parameters", {})

            # merge the existing parameters with the CLI arguments
            existing_params = {**existing_params, **per_writer_env_vars}

            submit_task_dict["notebook_task"]["base_parameters"] = existing_params
        else:
            cli_args = per_writer_cli_args

            for task_type in self.get_task_fields_which_support_cli_parameters():
                if task_type in submit_task_dict:
                    existing_params = submit_task_dict[task_type].get("parameters", [])

                    # merge the existing parameters with the CLI arguments
                    for key, value in cli_args.items():
                        existing_params.extend([key, value])

                    submit_task_dict[task_type]["parameters"] = existing_params
                    context.log.debug(
                        f"Passing Pipes bootstrap parameters "
                        f'via Databricks parameters as "{key}.parameters". '
                        f"Make sure to use the PipesCliArgsParamsLoader in the task."
                    )
                    break

        submit_task_dict["tags"] = {
            **submit_task_dict.get("tags", {}),
            **session.default_remote_invocation_info,
        }

        return submit_task_dict


@contextmanager
def volumes_tempdir(files_client: files.FilesAPI, volume_path: str) -> Iterator[str]:
    dirname = "".join(random.choices(string.ascii_letters, k=30))
    tempdir = f"{volume_path}/tmp/{dirname}"
    files_client.create_directory(tempdir)
    try:
        yield tempdir
    finally:
        delete_volume_directory_recursive(files_client, tempdir)
        pass


def delete_volume_directory_recursive(volumes_client: files.FilesAPI, directory_path: str) -> None:
    """Recursively delete a directory and all its contents in Unity Catalog Volumes.

    Args:
        volumes_client: The Files API client
        directory_path: Path to directory
    """
    # List all contents in the directory
    contents = list(volumes_client.list_directory_contents(directory_path))

    # Delete each item recursively
    for item in contents:
        item_path = f"{directory_path.rstrip('/')}/{item.name}"

        if item.is_directory:
            # Recursively delete subdirectory
            delete_volume_directory_recursive(volumes_client, item_path)
        else:
            volumes_client.delete(item_path)

    # Finally delete the empty directory
    volumes_client.delete_directory(directory_path)


class PipesUnityCatalogVolumesContextInjector(PipesContextInjector):
    """A context injector that injects context into a Databricks Serverless job
     by writing a JSON file to Unity Catalog Volumes.

    Args:
        client (WorkspaceClient): A databricks `WorkspaceClient` object.
    """

    def __init__(self, *, client: WorkspaceClient, volume_path: str):
        super().__init__()
        self.files_client = files.FilesAPI(client.api_client)
        self.volume_path = volume_path

    @contextmanager
    def inject_context(self, context: "PipesContextData") -> Iterator[PipesParams]:
        """Inject context to external environment by writing it to an automatically-generated
        Unity Catalog Volumes temporary file as JSON and exposing the path to the file.

        Args:
            context (PipesContextData): The context data to inject.

        Yields:
            PipesParams: A dict of parameters that can be used by the external process to locate and
                load the injected context data.
        """
        with volumes_tempdir(self.files_client, self.volume_path) as tempdir:
            path = os.path.join(tempdir, _CONTEXT_FILENAME)

            contents = io.BytesIO(json.dumps(context).encode("utf-8"))
            self.files_client.upload(path, contents=contents, overwrite=True)
            yield {"path": path}

    def no_messages_debug_text(self) -> str:
        return (
            "Attempted to inject context via a temporary file in Unity Catalog Volumes. Expected"
            " PipesUnityCatalogVolumesContextLoader to be explicitly passed to open_dagster_pipes in the external"
            " process."
        )


class PipesUnityCatalogVolumesMessageReader(PipesBlobStoreMessageReader):
    """Message reader that reads messages by periodically reading message chunks from an
    automatically-generated temporary directory in Unity Catalog Volumes.

    Args:
        interval (float): interval in seconds between attempts to download a chunk
        client (WorkspaceClient): A databricks `WorkspaceClient` object.
        include_stdio_in_messages (bool): Whether to send stdout/stderr to Dagster via Pipes messages. Defaults to True.
    """

    def __init__(
        self,
        *,
        interval: float = 10,
        client: WorkspaceClient,
        volume_path: str,
        include_stdio_in_messages: bool = True,
    ):
        self.include_stdio_in_messages = check.bool_param(
            include_stdio_in_messages, "include_stdio_in_messages"
        )

        super().__init__(
            interval=interval,
        )
        self.files_client = files.FilesAPI(client.api_client)
        self.volume_path = volume_path

    @contextmanager
    def get_params(self) -> Iterator[PipesParams]:
        with ExitStack() as stack:
            params: PipesParams = {}
            params["path"] = stack.enter_context(
                volumes_tempdir(self.files_client, self.volume_path)
            )
            params[PipesBlobStoreMessageWriter.INCLUDE_STDIO_IN_MESSAGES_KEY] = (
                self.include_stdio_in_messages
            )
            yield params

    def messages_are_readable(self, params: PipesParams) -> bool:
        """Check if the messages directory exists and is readable."""
        try:
            # The API returns an error if there is no directory at the specified path
            self.files_client.list_directory_contents(params["path"])
            return True
        except Exception:
            return False

    def download_messages_chunk(self, index: int, params: PipesParams) -> str | None:
        """Download a specific message chunk from Unity Catalog Volume."""
        message_path = f"{params['path']}/{index}.json"

        try:
            download_response = self.files_client.download(message_path)
            response_contents = check.not_none(
                download_response.contents, "Read message with null data."
            )
            # Databricks sdk returns a BinaryIO object
            return response_contents.read().decode("utf-8")
        # An error here is an expected result, since an IOError will be thrown if the next message
        # chunk doesn't yet exist. Swallowing the error here is equivalent to doing a no-op on a
        # status check showing a non-existent file.
        except OSError:
            return None

    def no_messages_debug_text(self) -> str:
        return (
            "Attempted to read messages from a temporary directory in Unity Catalog Volumes. Expected"
            " PipesUnityCatalogVolumesMessageWriter to be explicitly passed to open_dagster_pipes in the external"
            " process."
        )
