"""Code location with externally materialized assets on fake engine resources, an asset and an op
job with their own engine resources, loaded by a gRPC server in tests.
"""

import time
from pathlib import Path

import dagster as dg

from dagster_tests.execution_tests.misc_execution_tests.fake_external_run import (
    FakeEngineResource,
    external_asset,
)

STATE_DIR_ENV_VAR = "EXTERNAL_RUN_POLL_STATE_DIR"
SETUP_STARTED_FILE = "setup_started"
# one line per setup started, for counting them
SETUPS_FILE = "setups"
RELEASE_SETUP_FILE = "release_setup"


class SetupWaitsEngineResource(FakeEngineResource):
    """An engine resource whose setup does not return until the test writes RELEASE_SETUP_FILE."""

    def setup_for_execution(self, context: dg.InitResourceContext) -> None:
        state_dir = Path(self.state_dir)
        (state_dir / SETUP_STARTED_FILE).touch()
        with open(state_dir / SETUPS_FILE, "a", encoding="utf-8") as setups:
            setups.write("started\n")
        deadline = time.monotonic() + 30
        while not (state_dir / RELEASE_SETUP_FILE).exists() and time.monotonic() < deadline:
            time.sleep(0.05)


@dg.asset
def plain_asset() -> int:
    return 1


@dg.asset(
    resource_defs={"asset_engine": FakeEngineResource(state_dir=dg.EnvVar(STATE_DIR_ENV_VAR))},
    required_resource_keys={"asset_engine"},
)
def asset_bound_engine() -> int:
    return 1


@dg.op(required_resource_keys={"job_engine"})
def engine_op() -> None: ...


@dg.job(resource_defs={"job_engine": FakeEngineResource(state_dir=dg.EnvVar(STATE_DIR_ENV_VAR))})
def engine_job():
    engine_op()


defs = dg.Definitions(
    assets=[
        external_asset("fake", dg.AssetSpec("fast_asset")),
        external_asset("slow", dg.AssetSpec("slow_asset")),
        external_asset("broken", dg.AssetSpec("broken_asset")),
        external_asset("setup_waits", dg.AssetSpec("setup_waits_asset")),
        plain_asset,
        asset_bound_engine,
    ],
    jobs=[engine_job],
    resources={
        "fake": FakeEngineResource(state_dir=dg.EnvVar(STATE_DIR_ENV_VAR)),
        "slow": FakeEngineResource(state_dir=dg.EnvVar(STATE_DIR_ENV_VAR), behavior="slow"),
        # a second workspace of the slow engine
        "other_slow": FakeEngineResource(state_dir=dg.EnvVar(STATE_DIR_ENV_VAR), behavior="slow"),
        "flaky": FakeEngineResource(state_dir=dg.EnvVar(STATE_DIR_ENV_VAR), behavior="flaky"),
        "broken": FakeEngineResource(state_dir=dg.EnvVar(STATE_DIR_ENV_VAR), behavior="broken"),
        "answers": FakeEngineResource(state_dir=dg.EnvVar(STATE_DIR_ENV_VAR), behavior="answers"),
        "setup_waits": SetupWaitsEngineResource(state_dir=dg.EnvVar(STATE_DIR_ENV_VAR)),
        # its state_dir comes from each run's config
        "launch_configured": FakeEngineResource.configure_at_launch(),
    },
)
