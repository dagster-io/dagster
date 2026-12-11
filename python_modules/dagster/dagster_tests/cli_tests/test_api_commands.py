import base64
import os
import tracemalloc
import zlib
from unittest import mock

import dagster as dg
import pytest
from click.testing import CliRunner
from dagster import DagsterEventType
from dagster._cli import api
from dagster._cli.api import ExecuteRunArgs, ExecuteStepArgs, verify_step
from dagster._core.events import DagsterEvent, EngineEventData
from dagster._core.execution.plan.state import KnownExecutionState
from dagster._core.execution.resume_mode import ResumeMode
from dagster._core.execution.retries import RetryState
from dagster._core.execution.stats import SUSPENDED_MARKER, RunStepKeyStatsSnapshot, RunStepMarker
from dagster._core.remote_representation.handle import JobHandle
from dagster._core.storage.dagster_run import DagsterRunStatus
from dagster._core.test_utils import create_run_for_test, ensure_dagster_tests_import, environ
from dagster._core.utils import make_new_run_id
from dagster._grpc.types import ResumeRunArgs

ensure_dagster_tests_import()
from dagster_tests.api_tests.utils import get_bar_repo_handle, get_foo_job_handle


def runner_execute_run(runner, cli_args):
    result = runner.invoke(api.execute_run_command, cli_args)
    if result.exit_code != 0:
        # CliRunner captures stdout so printing it out here
        raise Exception(
            f"dagster runner_execute_run commands with cli_args {cli_args} "
            f'returned exit_code {result.exit_code} with stdout:\n"{result.output}"'
            f'\n exception: "\n{result.exception}"'
            f'\n and result as string: "{result}"'
        )
    return result


def test_execute_run():
    with dg.instance_for_test(
        overrides={
            "compute_logs": {
                "module": "dagster._core.storage.noop_compute_log_manager",
                "class": "NoOpComputeLogManager",
            }
        }
    ) as instance:
        with get_foo_job_handle(instance) as job_handle:
            runner = CliRunner()

            run = create_run_for_test(
                instance,
                job_name="foo",
                job_code_origin=job_handle.get_python_origin(),
            )

            input_json = dg.serialize_value(
                ExecuteRunArgs(
                    job_origin=job_handle.get_python_origin(),
                    run_id=run.run_id,
                    instance_ref=instance.get_ref(),
                )
            )

            result = runner_execute_run(
                runner,
                [input_json],
            )

            assert "RUN_SUCCESS" in result.output, f"no match, result: {result.output}"

            # Framework errors (e.g. running a run that has already run) still result in a non-zero error code
            result = runner.invoke(api.execute_run_command, [input_json])
            assert result.exit_code == 0


@dg.op
def needs_env_var():
    if os.getenv("FOO") != "BAR":
        raise Exception("Missing env var")


@dg.job
def needs_env_var_job():
    needs_env_var()


def test_execute_run_with_secrets_loader(capfd):
    recon_job = dg.reconstructable(needs_env_var_job)
    runner = CliRunner()

    # Restore original env after test
    with environ({"FOO": None}):  # ty: ignore[invalid-argument-type]
        with dg.instance_for_test(
            overrides={
                "compute_logs": {
                    "module": "dagster._core.storage.noop_compute_log_manager",
                    "class": "NoOpComputeLogManager",
                },
                "secrets": {
                    "custom": {
                        "module": "dagster._core.test_utils",
                        "class": "MockSecretsLoader",
                        "config": {"env_vars": {"FOO": "BAR"}},
                    }
                },
            }
        ) as instance:
            run = create_run_for_test(
                instance,
                job_name="needs_env_var_job",
                job_code_origin=recon_job.get_python_origin(),
            )

            input_json = dg.serialize_value(
                ExecuteRunArgs(
                    job_origin=recon_job.get_python_origin(),
                    run_id=run.run_id,
                    instance_ref=instance.get_ref(),
                )
            )

            result = runner_execute_run(
                runner,
                [input_json],
            )

            assert "RUN_SUCCESS" in result.output, f"no match, result: {result.output}"

            # Step subprocess is logged to capfd since its in a subprocess of the CLi command
            _, err = capfd.readouterr()
            assert "STEP_SUCCESS" in err, f"no match, result: {err}"

    # Without a secrets loader the run fails due to missing env var
    with dg.instance_for_test(
        overrides={
            "compute_logs": {
                "module": "dagster._core.storage.noop_compute_log_manager",
                "class": "NoOpComputeLogManager",
            },
        }
    ) as instance:
        run = create_run_for_test(
            instance,
            job_name="needs_env_var_job",
            job_code_origin=recon_job.get_python_origin(),
        )

        input_json = dg.serialize_value(
            ExecuteRunArgs(
                job_origin=recon_job.get_python_origin(),
                run_id=run.run_id,
                instance_ref=instance.get_ref(),
            )
        )

        result = runner_execute_run(
            runner,
            [input_json],
        )

        assert "RUN_FAILURE" in result.output, f"no match, result: {result.output}"

        # Step subprocess is logged to capfd since its in a subprocess of the CLi command
        _, err = capfd.readouterr()
        assert "STEP_FAILURE" in err and "Exception: Missing env var" in err, (
            f"no match, result: {err}"
        )


def test_execute_run_fail_job():
    with dg.instance_for_test(
        overrides={
            "compute_logs": {
                "module": "dagster._core.storage.noop_compute_log_manager",
                "class": "NoOpComputeLogManager",
            }
        }
    ) as instance:
        with get_bar_repo_handle(instance) as repo_handle:
            job_handle = JobHandle("fail_job", repo_handle)
            runner = CliRunner()

            run = create_run_for_test(
                instance,
                job_name="foo",
                job_code_origin=job_handle.get_python_origin(),
            )

            input_json = dg.serialize_value(
                ExecuteRunArgs(
                    job_origin=job_handle.get_python_origin(),
                    run_id=run.run_id,
                    instance_ref=instance.get_ref(),
                )
            )

            result = runner_execute_run(
                runner,
                [input_json],
            )
            assert result.exit_code == 0

            assert "RUN_FAILURE" in result.output, f"no match, result: {result}"

            run = create_run_for_test(
                instance,
                job_name="foo",
                job_code_origin=job_handle.get_python_origin(),
            )

            input_json_raise_on_failure = dg.serialize_value(
                ExecuteRunArgs(
                    job_origin=job_handle.get_python_origin(),
                    run_id=run.run_id,
                    instance_ref=instance.get_ref(),
                    set_exit_code_on_failure=True,
                )
            )

            result = runner.invoke(api.execute_run_command, [input_json_raise_on_failure])

            assert result.exit_code != 0, str(result.output)

            assert "RUN_FAILURE" in result.output, f"no match, result: {result}"

            with mock.patch(
                "dagster._core.execution.api.job_execution_iterator"
            ) as _mock_job_execution_iterator:
                _mock_job_execution_iterator.side_effect = Exception("Framework error")

                run = create_run_for_test(instance, job_name="foo")

                input_json_raise_on_failure = dg.serialize_value(
                    ExecuteRunArgs(
                        job_origin=job_handle.get_python_origin(),
                        run_id=run.run_id,
                        instance_ref=instance.get_ref(),
                        set_exit_code_on_failure=True,
                    )
                )

                # Framework errors also result in a non-zero error code
                result = runner.invoke(api.execute_run_command, [input_json_raise_on_failure])
                assert result.exit_code != 0, str(result.output)


def test_execute_run_cannot_load():
    with dg.instance_for_test(
        overrides={
            "compute_logs": {
                "module": "dagster._core.storage.noop_compute_log_manager",
                "class": "NoOpComputeLogManager",
            }
        }
    ) as instance:
        run_id = make_new_run_id()
        with get_foo_job_handle(instance) as job_handle:
            runner = CliRunner()

            input_json = dg.serialize_value(
                ExecuteRunArgs(
                    job_origin=job_handle.get_python_origin(),
                    run_id=run_id,
                    instance_ref=instance.get_ref(),
                )
            )

            result = runner.invoke(
                api.execute_run_command,
                [input_json],
            )

            assert result.exit_code != 0

            assert f"Run with id '{run_id}' not found for run execution" in str(result.exception), (
                f"no match, result: {result.output}"
            )


def runner_execute_step(runner: CliRunner, cli_args, env=None):
    result = runner.invoke(api.execute_step_command, cli_args, env=env)
    if result.exit_code != 0:
        # CliRunner captures stdout so printing it out here
        raise Exception(
            f"dagster runner_execute_step commands with cli_args {cli_args} "
            f'returned exit_code {result.exit_code} with stdout:\n"{result.output}"'
            f'\n exception: "\n{result.exception}"'
            f'\n and result as string: "{result}"'
        )
    return result


def test_execute_step_success():
    with dg.instance_for_test(
        overrides={
            "compute_logs": {
                "module": "dagster._core.storage.noop_compute_log_manager",
                "class": "NoOpComputeLogManager",
            }
        }
    ) as instance:
        with get_foo_job_handle(instance) as job_handle:
            runner = CliRunner()

            run = create_run_for_test(
                instance,
                job_name="foo",
                job_code_origin=job_handle.get_python_origin(),
            )

            args = ExecuteStepArgs(
                job_origin=job_handle.get_python_origin(),
                run_id=run.run_id,
                step_keys_to_execute=None,
                instance_ref=instance.get_ref(),
            )

            result = runner_execute_step(
                runner,
                args.get_command_args()[5:],
            )

        assert "STEP_SUCCESS" in result.output
        assert (
            '{"__class__": "StepSuccessData"' not in result.output
        )  # does not include serialized DagsterEvents


def test_execute_step_print_serialized_events():
    with dg.instance_for_test(
        overrides={
            "compute_logs": {
                "module": "dagster._core.storage.noop_compute_log_manager",
                "class": "NoOpComputeLogManager",
            }
        }
    ) as instance:
        with get_foo_job_handle(instance) as job_handle:
            runner = CliRunner()

            run = create_run_for_test(
                instance,
                job_name="foo",
                job_code_origin=job_handle.get_python_origin(),
            )

            args = ExecuteStepArgs(
                job_origin=job_handle.get_python_origin(),
                run_id=run.run_id,
                step_keys_to_execute=None,
                instance_ref=instance.get_ref(),
                print_serialized_events=True,
            )

            result = runner_execute_step(
                runner,
                args.get_command_args()[5:],
            )

        assert "STEP_SUCCESS" in result.output
        assert (
            '{"__class__": "StepSuccessData"' in result.output
        )  # includes serialized DagsterEvents


def test_execute_step_with_secrets_loader():
    recon_job = dg.reconstructable(needs_env_var_job)
    runner = CliRunner()

    # Restore original env after test
    with environ({"FOO": None}):  # ty: ignore[invalid-argument-type]
        with dg.instance_for_test(
            overrides={
                "compute_logs": {
                    "module": "dagster._core.storage.noop_compute_log_manager",
                    "class": "NoOpComputeLogManager",
                },
                "python_logs": {
                    "dagster_handler_config": {
                        "handlers": {
                            # Importing this handler fails if REQUIRED_LOGGER_ENV_VAR not set
                            "testHandler": {
                                "class": (
                                    "dagster_tests.cli_tests.fake_python_logger_module.FakeHandler"
                                ),
                                "level": "INFO",
                            },
                        }
                    }
                },
                "secrets": {
                    "custom": {
                        "module": "dagster._core.test_utils",
                        "class": "MockSecretsLoader",
                        "config": {
                            "env_vars": {
                                "FOO": "BAR",
                                "REQUIRED_LOGGER_ENV_VAR": "LOGGER_ENV_VAR_VALUE",
                            }
                        },
                    }
                },
            }
        ) as instance:
            run = create_run_for_test(
                instance,
                job_name="needs_env_var_job",
                job_code_origin=recon_job.get_python_origin(),
            )

            args = ExecuteStepArgs(
                job_origin=recon_job.get_python_origin(),
                run_id=run.run_id,
                step_keys_to_execute=None,
                instance_ref=instance.get_ref(),
            )

            result = runner_execute_step(
                runner,
                args.get_command_args()[3:],
            )

            assert "STEP_SUCCESS" in result.output


def test_execute_step_with_env():
    with dg.instance_for_test(
        overrides={
            "compute_logs": {
                "module": "dagster._core.storage.noop_compute_log_manager",
                "class": "NoOpComputeLogManager",
            }
        }
    ) as instance:
        with get_foo_job_handle(instance) as job_handle:
            runner = CliRunner()

            run = create_run_for_test(
                instance,
                job_name="foo",
                job_code_origin=job_handle.get_python_origin(),
            )

            args = ExecuteStepArgs(
                job_origin=job_handle.get_python_origin(),
                run_id=run.run_id,
                step_keys_to_execute=None,
                instance_ref=instance.get_ref(),
            )

            result = runner_execute_step(
                runner,
                args.get_command_args(skip_serialized_namedtuple=True)[5:],
                env={d["name"]: d["value"] for d in args.get_command_env()},
            )

        assert "STEP_SUCCESS" in result.output


def test_execute_step_non_compressed():
    with dg.instance_for_test(
        overrides={
            "compute_logs": {
                "module": "dagster._core.storage.noop_compute_log_manager",
                "class": "NoOpComputeLogManager",
            }
        }
    ) as instance:
        with get_foo_job_handle(instance) as job_handle:
            runner = CliRunner()

            run = create_run_for_test(
                instance,
                job_name="foo",
                job_code_origin=job_handle.get_python_origin(),
            )

            args = ExecuteStepArgs(
                job_origin=job_handle.get_python_origin(),
                run_id=run.run_id,
                step_keys_to_execute=None,
                instance_ref=instance.get_ref(),
            )

            result = runner_execute_step(runner, [dg.serialize_value(args)])

        assert "STEP_SUCCESS" in result.output


@pytest.mark.parametrize(
    "status",
    [
        DagsterRunStatus.FAILURE,
        DagsterRunStatus.CANCELED,
        DagsterRunStatus.CANCELING,
    ],
)
def test_execute_step_run_already_finished_or_canceling(status):
    with dg.instance_for_test(
        overrides={
            "compute_logs": {
                "module": "dagster._core.storage.noop_compute_log_manager",
                "class": "NoOpComputeLogManager",
            }
        }
    ) as instance:
        with get_foo_job_handle(instance) as job_handle:
            runner = CliRunner()

            run = create_run_for_test(
                instance,
                job_name="foo",
                job_code_origin=job_handle.get_python_origin(),
                status=status,
            )

            args = ExecuteStepArgs(
                job_origin=job_handle.get_python_origin(),
                run_id=run.run_id,
                step_keys_to_execute=["do_something"],
                instance_ref=instance.get_ref(),
            )

            runner_execute_step(runner, [dg.serialize_value(args)])

        all_logs = instance.all_logs(run.run_id)

        assert not any("STEP_SUCCESS" in str(log) for log in all_logs)
        assert any(
            f"Skipping step execution for do_something since the run is in status {status}"
            in str(log)
            for log in all_logs
        )


def test_execute_step_1():
    with dg.instance_for_test(
        overrides={
            "compute_logs": {
                "module": "dagster._core.storage.noop_compute_log_manager",
                "class": "NoOpComputeLogManager",
            }
        }
    ) as instance:
        with get_foo_job_handle(instance) as job_handle:
            runner = CliRunner()

            run = create_run_for_test(
                instance,
                job_name="foo",
                job_code_origin=job_handle.get_python_origin(),
            )

            result = runner_execute_step(
                runner,
                ExecuteStepArgs(
                    job_origin=job_handle.get_python_origin(),
                    run_id=run.run_id,
                    step_keys_to_execute=None,
                    instance_ref=instance.get_ref(),
                ).get_command_args()[
                    5:
                ],  # the runner doesn't take the `dagster api execute_step` section
            )

        assert "STEP_SUCCESS" in result.output


def test_execute_step_verify_step():
    with dg.instance_for_test(
        overrides={
            "compute_logs": {
                "module": "dagster._core.storage.noop_compute_log_manager",
                "class": "NoOpComputeLogManager",
            }
        }
    ) as instance:
        with get_foo_job_handle(instance) as job_handle:
            runner = CliRunner()

            run = create_run_for_test(
                instance,
                job_name="foo",
                job_code_origin=job_handle.get_python_origin(),
            )

            # Check that verify succeeds for step that has hasn't been fun (case 3)
            retries = RetryState()
            assert verify_step(instance, run, retries, step_keys_to_execute=["do_something"])

            # Check that verify fails when trying to retry with no original attempt (case 3)
            retries = RetryState()
            retries.mark_attempt("do_something")
            assert not verify_step(instance, run, retries, step_keys_to_execute=["do_something"])

            # Test trying to re-run a retry fails verify_step (case 2)
            with mock.patch("dagster._cli.api.get_step_stats_by_key") as _step_stats_by_key:
                _step_stats_by_key.return_value = {
                    "do_something": RunStepKeyStatsSnapshot(
                        run_id=run.run_id, step_key="do_something", attempts=2
                    )
                }

                retries = RetryState()
                retries.mark_attempt("do_something")
                assert not verify_step(
                    instance, run, retries, step_keys_to_execute=["do_something"]
                )

            runner_execute_step(
                runner,
                ExecuteStepArgs(
                    job_origin=job_handle.get_python_origin(),
                    run_id=run.run_id,
                    step_keys_to_execute=None,
                    instance_ref=instance.get_ref(),
                ).get_command_args()[5:],
            )

            # # Check that verify fails for step that has already run (case 1)
            retries = RetryState()
            assert not verify_step(instance, run, retries, step_keys_to_execute=["do_something"])


@pytest.mark.parametrize("retries_so_far", [0, 1])
@pytest.mark.parametrize(
    "suspended_marker, expected",
    [
        (RunStepMarker(key=SUSPENDED_MARKER, start_time=1.0), True),
        # STEP_RESUMED was already written, so the step worker started once before
        (RunStepMarker(key=SUSPENDED_MARKER, start_time=1.0, end_time=2.0), False),
        (None, False),
    ],
)
def test_verify_step_for_a_resumed_step(retries_so_far, suspended_marker, expected):
    with dg.instance_for_test() as instance:
        run = create_run_for_test(instance, job_name="foo")
        retries = RetryState({"do_something": retries_so_far})
        with mock.patch("dagster._cli.api.get_step_stats_by_key") as step_stats_by_key:
            step_stats_by_key.return_value = {
                "do_something": RunStepKeyStatsSnapshot(
                    run_id=run.run_id,
                    step_key="do_something",
                    attempts=retries_so_far + 1,
                    markers=[suspended_marker] if suspended_marker else [],
                )
            }
            assert (
                verify_step(
                    instance,
                    run,
                    retries,
                    step_keys_to_execute=["do_something"],
                    retries_before_suspending={"do_something": retries_so_far},
                )
                is expected
            )


@mock.patch("dagster._cli.api.verify_step")
def test_execute_step_verify_step_framework_error(mock_verify_step):
    with dg.instance_for_test(
        overrides={
            "compute_logs": {
                "module": "dagster._core.storage.noop_compute_log_manager",
                "class": "NoOpComputeLogManager",
            }
        }
    ) as instance:
        with get_foo_job_handle(instance) as job_handle:
            runner = CliRunner()

            mock_verify_step.side_effect = Exception("Unexpected framework error text")

            run = create_run_for_test(
                instance,
                job_name="foo",
                job_code_origin=job_handle.get_python_origin(),
            )

            result = runner.invoke(
                api.execute_step_command,
                ExecuteStepArgs(
                    job_origin=job_handle.get_python_origin(),
                    run_id=run.run_id,
                    step_keys_to_execute=["fake_step"],
                    instance_ref=instance.get_ref(),
                    should_verify_step=True,
                    known_state=KnownExecutionState(
                        {},
                        {
                            "blah": {"result": ["0", "1", "2"]},
                        },
                    ),
                ).get_command_args()[5:],
            )

            assert result.exit_code != 0

            # Framework error logged to event log
            logs = instance.all_logs(run.run_id, of_type=DagsterEventType.ENGINE_EVENT)

            log_entry = logs[0]
            assert (
                log_entry.message
                == "An exception was thrown during step execution that is likely a framework error,"
                " rather than an error in user code."
            )
            assert log_entry.step_key == "fake_step"

            assert "Unexpected framework error text" in str(
                log_entry.dagster_event.event_specific_data.error  # ty: ignore[unresolved-attribute]
            )


def test_execute_run_with_env_var():
    """Test that execute_run can receive input via DAGSTER_EXECUTE_RUN_ARGS environment variable."""
    with dg.instance_for_test(
        overrides={
            "compute_logs": {
                "module": "dagster._core.storage.noop_compute_log_manager",
                "class": "NoOpComputeLogManager",
            }
        }
    ) as instance:
        with get_foo_job_handle(instance) as job_handle:
            runner = CliRunner()

            run = create_run_for_test(
                instance,
                job_name="foo",
                job_code_origin=job_handle.get_python_origin(),
            )

            input_json = dg.serialize_value(
                ExecuteRunArgs(
                    job_origin=job_handle.get_python_origin(),
                    run_id=run.run_id,
                    instance_ref=instance.get_ref(),
                )
            )

            # Test with env var set - no command line argument
            result = runner.invoke(
                api.execute_run_command, [], env={"DAGSTER_EXECUTE_RUN_ARGS": input_json}
            )

            assert result.exit_code == 0
            assert "RUN_SUCCESS" in result.output, f"no match, result: {result.output}"


def test_execute_run_with_compressed_input_json():
    """Test that execute_run can receive compressed input via --compressed-input-json argument."""
    with dg.instance_for_test(
        overrides={
            "compute_logs": {
                "module": "dagster._core.storage.noop_compute_log_manager",
                "class": "NoOpComputeLogManager",
            }
        }
    ) as instance:
        with get_foo_job_handle(instance) as job_handle:
            runner = CliRunner()

            run = create_run_for_test(
                instance,
                job_name="foo",
                job_code_origin=job_handle.get_python_origin(),
            )

            input_json = dg.serialize_value(
                ExecuteRunArgs(
                    job_origin=job_handle.get_python_origin(),
                    run_id=run.run_id,
                    instance_ref=instance.get_ref(),
                )
            )

            # Compress the input JSON
            compressed_input = base64.b64encode(zlib.compress(input_json.encode())).decode()

            result = runner_execute_run(
                runner,
                ["--compressed-input-json", compressed_input],
            )

            assert "RUN_SUCCESS" in result.output, f"no match, result: {result.output}"


def test_execute_run_with_compressed_env_var():
    """Test that execute_run can receive compressed input via DAGSTER_COMPRESSED_EXECUTE_RUN_ARGS env var."""
    with dg.instance_for_test(
        overrides={
            "compute_logs": {
                "module": "dagster._core.storage.noop_compute_log_manager",
                "class": "NoOpComputeLogManager",
            }
        }
    ) as instance:
        with get_foo_job_handle(instance) as job_handle:
            runner = CliRunner()

            run = create_run_for_test(
                instance,
                job_name="foo",
                job_code_origin=job_handle.get_python_origin(),
            )

            input_json = dg.serialize_value(
                ExecuteRunArgs(
                    job_origin=job_handle.get_python_origin(),
                    run_id=run.run_id,
                    instance_ref=instance.get_ref(),
                )
            )

            # Compress the input JSON
            compressed_input = base64.b64encode(zlib.compress(input_json.encode())).decode()

            # Test with compressed env var set - no command line argument
            result = runner.invoke(
                api.execute_run_command,
                [],
                env={"DAGSTER_COMPRESSED_EXECUTE_RUN_ARGS": compressed_input},
            )

            assert result.exit_code == 0
            assert "RUN_SUCCESS" in result.output, f"no match, result: {result.output}"


def test_execute_run_with_both_inputs_fails():
    """Test that providing both regular and compressed input fails."""
    with dg.instance_for_test(
        overrides={
            "compute_logs": {
                "module": "dagster._core.storage.noop_compute_log_manager",
                "class": "NoOpComputeLogManager",
            }
        }
    ) as instance:
        with get_foo_job_handle(instance) as job_handle:
            runner = CliRunner()

            run = create_run_for_test(
                instance,
                job_name="foo",
                job_code_origin=job_handle.get_python_origin(),
            )

            input_json = dg.serialize_value(
                ExecuteRunArgs(
                    job_origin=job_handle.get_python_origin(),
                    run_id=run.run_id,
                    instance_ref=instance.get_ref(),
                )
            )

            # Compress the input JSON
            compressed_input = base64.b64encode(zlib.compress(input_json.encode())).decode()

            # Try to provide both inputs - should fail
            result = runner.invoke(
                api.execute_run_command,
                [input_json, "--compressed-input-json", compressed_input],
            )

            assert result.exit_code != 0
            assert "Must provide one of input_json or compressed_input_json" in str(
                result.exception
            )


def test_execute_step_with_env_var():
    """Test that execute_step can receive input via DAGSTER_EXECUTE_STEP_ARGS environment variable."""
    with dg.instance_for_test(
        overrides={
            "compute_logs": {
                "module": "dagster._core.storage.noop_compute_log_manager",
                "class": "NoOpComputeLogManager",
            }
        }
    ) as instance:
        with get_foo_job_handle(instance) as job_handle:
            runner = CliRunner()

            run = create_run_for_test(
                instance,
                job_name="foo",
                job_code_origin=job_handle.get_python_origin(),
            )

            args = ExecuteStepArgs(
                job_origin=job_handle.get_python_origin(),
                run_id=run.run_id,
                step_keys_to_execute=None,
                instance_ref=instance.get_ref(),
            )

            input_json = dg.serialize_value(args)

            # Test with env var set - no command line argument
            result = runner.invoke(
                api.execute_step_command, [], env={"DAGSTER_EXECUTE_STEP_ARGS": input_json}
            )

            assert result.exit_code == 0
            assert "STEP_SUCCESS" in result.output


def test_execute_step_with_compressed_input_json():
    """Test that execute_step can receive compressed input via --compressed-input-json argument."""
    with dg.instance_for_test(
        overrides={
            "compute_logs": {
                "module": "dagster._core.storage.noop_compute_log_manager",
                "class": "NoOpComputeLogManager",
            }
        }
    ) as instance:
        with get_foo_job_handle(instance) as job_handle:
            runner = CliRunner()

            run = create_run_for_test(
                instance,
                job_name="foo",
                job_code_origin=job_handle.get_python_origin(),
            )

            args = ExecuteStepArgs(
                job_origin=job_handle.get_python_origin(),
                run_id=run.run_id,
                step_keys_to_execute=None,
                instance_ref=instance.get_ref(),
            )

            input_json = dg.serialize_value(args)

            # Compress the input JSON
            compressed_input = base64.b64encode(zlib.compress(input_json.encode())).decode()

            result = runner_execute_step(
                runner,
                ["--compressed-input-json", compressed_input],
            )

            assert "STEP_SUCCESS" in result.output


def test_execute_step_with_compressed_env_var():
    """Test that execute_step can receive compressed input via DAGSTER_COMPRESSED_EXECUTE_STEP_ARGS env var."""
    with dg.instance_for_test(
        overrides={
            "compute_logs": {
                "module": "dagster._core.storage.noop_compute_log_manager",
                "class": "NoOpComputeLogManager",
            }
        }
    ) as instance:
        with get_foo_job_handle(instance) as job_handle:
            runner = CliRunner()

            run = create_run_for_test(
                instance,
                job_name="foo",
                job_code_origin=job_handle.get_python_origin(),
            )

            args = ExecuteStepArgs(
                job_origin=job_handle.get_python_origin(),
                run_id=run.run_id,
                step_keys_to_execute=None,
                instance_ref=instance.get_ref(),
            )

            input_json = dg.serialize_value(args)

            # Compress the input JSON
            compressed_input = base64.b64encode(zlib.compress(input_json.encode())).decode()

            # Test with compressed env var set - no command line argument
            result = runner.invoke(
                api.execute_step_command,
                [],
                env={"DAGSTER_COMPRESSED_EXECUTE_STEP_ARGS": compressed_input},
            )

            assert result.exit_code == 0
            assert "STEP_SUCCESS" in result.output


def test_execute_step_with_both_inputs_fails():
    """Test that providing both regular and compressed input fails for execute_step."""
    with dg.instance_for_test(
        overrides={
            "compute_logs": {
                "module": "dagster._core.storage.noop_compute_log_manager",
                "class": "NoOpComputeLogManager",
            }
        }
    ) as instance:
        with get_foo_job_handle(instance) as job_handle:
            runner = CliRunner()

            run = create_run_for_test(
                instance,
                job_name="foo",
                job_code_origin=job_handle.get_python_origin(),
            )

            args = ExecuteStepArgs(
                job_origin=job_handle.get_python_origin(),
                run_id=run.run_id,
                step_keys_to_execute=None,
                instance_ref=instance.get_ref(),
            )

            input_json = dg.serialize_value(args)

            # Compress the input JSON
            compressed_input = base64.b64encode(zlib.compress(input_json.encode())).decode()

            # Try to provide both inputs - should fail
            result = runner.invoke(
                api.execute_step_command,
                [input_json, "--compressed-input-json", compressed_input],
            )

            assert result.exit_code != 0
            assert "Must provide one of input_json or compressed_input_json" in str(
                result.exception
            )


@pytest.mark.parametrize(
    "resume_mode, resume_attempt_number, expected",
    [
        pytest.param(ResumeMode.SUSPENSION, 2, ResumeMode.SUSPENSION, id="suspended"),
        pytest.param(ResumeMode.FAILURE, None, ResumeMode.FAILURE, id="crashed"),
        pytest.param(None, None, ResumeMode.FAILURE, id="caller_sends_no_mode"),
    ],
)
def test_resume_run_forwards_the_resume_mode(resume_mode, resume_attempt_number, expected):
    """The resume command hands the worker whichever kind of resume the launcher asked for."""
    with dg.instance_for_test() as instance:
        with get_foo_job_handle(instance) as job_handle:
            run = create_run_for_test(
                instance,
                job_name="foo",
                job_code_origin=job_handle.get_python_origin(),
                status=DagsterRunStatus.STARTED,
            )
            args = ResumeRunArgs(
                job_origin=job_handle.get_python_origin(),
                run_id=run.run_id,
                instance_ref=instance.get_ref(),
                resume_mode=resume_mode,
                resume_attempt_number=resume_attempt_number,
            )
            input_json = dg.serialize_value(args)
            # A crash-recovery payload is unchanged from before runs could suspend.
            assert ("resume_mode" in input_json) == (resume_mode is not None)
            assert ("resume_attempt_number" in input_json) == (resume_attempt_number is not None)

            with mock.patch("dagster._cli.api.core_execute_run", return_value=iter([])) as fake:
                result = CliRunner().invoke(api.resume_run_command, [input_json])

            assert result.exit_code == 0, result.output
            kwargs = fake.call_args.kwargs
            assert kwargs["resume_mode"] == expected
            assert kwargs["resume_attempt_number"] == resume_attempt_number


_LARGE_EVENT_COUNT = 20
_LARGE_EVENT_MESSAGE_SIZE = 1_000_000


def _emit_large_events(emit) -> int:
    """Emits 20 events of 1 MB each and returns the bytes still allocated afterwards."""
    message = "x" * _LARGE_EVENT_MESSAGE_SIZE
    tracemalloc.start()
    try:
        for _ in range(_LARGE_EVENT_COUNT):
            emit(
                DagsterEvent(
                    DagsterEventType.ENGINE_EVENT.value,
                    "foo",
                    event_specific_data=EngineEventData(),
                    message=message,
                )
            )
        return tracemalloc.get_traced_memory()[0]
    finally:
        tracemalloc.stop()


@pytest.mark.parametrize(
    "command, body, args_cls",
    [
        pytest.param(
            api.execute_run_command, "_execute_run_command_body", ExecuteRunArgs, id="execute"
        ),
        pytest.param(
            api.resume_run_command, "_resume_run_command_body", ResumeRunArgs, id="resume"
        ),
    ],
)
def test_run_worker_does_not_keep_yielded_events(command, body, args_cls):
    """Every event is already in the event log. A run worker that also kept each one in memory
    would grow with the run's events until a long run is OOM-killed.
    """
    retained = {}

    def fake_body(run_id, instance, write_stream_fn, **kwargs):
        retained["bytes"] = _emit_large_events(write_stream_fn)
        return 0

    with dg.instance_for_test() as instance:
        with get_foo_job_handle(instance) as job_handle:
            input_json = dg.serialize_value(
                args_cls(
                    job_origin=job_handle.get_python_origin(),
                    run_id=make_new_run_id(),
                    instance_ref=instance.get_ref(),
                )
            )
            with mock.patch.object(api, body, side_effect=fake_body):
                result = CliRunner().invoke(command, [input_json])

    assert result.exit_code == 0, result.output
    assert retained["bytes"] < _LARGE_EVENT_MESSAGE_SIZE * 2


def test_execute_step_does_not_keep_events_unless_printing():
    """Without --print-serialized-events, the step worker has no use for serialized events, so it
    must not build them up for the whole step.
    """

    def fake_body(args, instance, dagster_run):
        for _ in range(_LARGE_EVENT_COUNT):
            yield DagsterEvent(
                DagsterEventType.ENGINE_EVENT.value,
                "foo",
                event_specific_data=EngineEventData(),
                message="x" * _LARGE_EVENT_MESSAGE_SIZE,
            )

    with dg.instance_for_test() as instance:
        with get_foo_job_handle(instance) as job_handle:
            run = create_run_for_test(
                instance,
                job_name="foo",
                job_code_origin=job_handle.get_python_origin(),
            )
            args = ExecuteStepArgs(
                job_origin=job_handle.get_python_origin(),
                run_id=run.run_id,
                step_keys_to_execute=None,
                instance_ref=instance.get_ref(),
            )
            with (
                mock.patch.object(api, "_execute_step_command_body", side_effect=fake_body),
                mock.patch.object(api, "serialize_value", wraps=dg.serialize_value) as serialize,
            ):
                result = CliRunner().invoke(api.execute_step_command, [dg.serialize_value(args)])

    assert result.exit_code == 0, result.output
    assert serialize.call_count == 0
