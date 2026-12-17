"""Tests for Snowflake QUERY_TAG attribution in `DagsterDltResource.run()`."""

import json
import os
from collections.abc import Iterator

import dlt
import pytest
from dagster import (
    AssetExecutionContext,
    AssetMaterialization,
    AssetOut,
    Definitions,
    MaterializeResult,
    OpExecutionContext,
    asset,
    build_op_context,
    define_asset_job,
    job,
    materialize,
    multi_asset,
    op,
)
from dagster._core.errors import DagsterInvalidPropertyError
from dagster_dlt import DagsterDltResource
from dagster_dlt.query_tag import dagster_dlt_query_tag, snowflake_query_tag_env_var_name
from dlt import Pipeline

from dagster_dlt_tests.dlt_test_sources.duckdb_with_transformer import pipeline as duckdb_pipeline

ENV_VAR_SNOWFLAKE_QUERY_TAG = snowflake_query_tag_env_var_name("snowflake")
_FAKE_SNOWFLAKE_CREDENTIALS = "snowflake://user:pass@fakeaccount/fakedb?warehouse=WH&role=ROLE"


def _unescape(tag: str) -> dict:
    return json.loads(tag.replace("{{", "{").replace("}}", "}"))


class _StopAfterCapturing(Exception):
    """Stops a patched `Pipeline.run` before dlt tries to connect to Snowflake."""


@pytest.fixture
def set_dlt_config():
    keys = []

    def _set(key: str, value: str | None) -> None:
        dlt.config[key] = value
        keys.append(key)

    yield _set
    for key in keys:
        dlt.config[key] = None  # dlt's in-memory toml provider treats None as unset


@op
def _query_tag_op(context: OpExecutionContext) -> str:
    return dagster_dlt_query_tag(context)


def test_dagster_dlt_query_tag_run_id_only() -> None:
    with build_op_context() as context:
        parsed = _unescape(_query_tag_op(context))
        assert parsed["dagster_run_id"] == context.run_id
        assert parsed == {
            "vendor": "DagsterLabs_Dagster",
            "app": "dagster",
            "dagster_run_id": context.run_id,
        }


def test_dagster_dlt_query_tag_direct_invocation_does_not_crash_on_job_name() -> None:
    """A directly-invoked context raises on `.job_name`; building the tag must not."""
    with build_op_context() as context:
        with pytest.raises(DagsterInvalidPropertyError):
            context.job_name  # noqa: B018

        parsed = _unescape(_query_tag_op(context))
        assert "dagster_job_name" not in parsed


def test_dagster_dlt_query_tag_includes_real_job_name() -> None:
    captured = {}

    @asset
    def tagged_asset(context: AssetExecutionContext) -> MaterializeResult:
        captured["tag"] = dagster_dlt_query_tag(context)
        return MaterializeResult()

    named_job = define_asset_job(name="member_eligibility_daily", selection=[tagged_asset])
    defs = Definitions(assets=[tagged_asset], jobs=[named_job])
    result = defs.resolve_job_def("member_eligibility_daily").execute_in_process()
    assert result.success

    parsed = _unescape(captured["tag"])
    assert parsed["dagster_job_name"] == "member_eligibility_daily"


def test_dagster_dlt_query_tag_includes_deployment(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DAGSTER_CLOUD_DEPLOYMENT_NAME", "prod")
    with build_op_context() as context:
        parsed = _unescape(_query_tag_op(context))
        assert parsed["dagster_deployment"] == "prod"


def test_dagster_dlt_query_tag_omits_deployment_when_unset(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DAGSTER_CLOUD_DEPLOYMENT_NAME", raising=False)
    with build_op_context() as context:
        parsed = _unescape(_query_tag_op(context))
        assert "dagster_deployment" not in parsed


def test_dagster_dlt_query_tag_escapes_braces_and_survives_dlt_format() -> None:
    """Dlt calls `query_tag.format(**tags)` before each `ALTER SESSION SET QUERY_TAG`."""
    with build_op_context() as context:
        tag = _query_tag_op(context)
        assert "{{" in tag and "}}" in tag

        formatted = tag.format(
            source="s", resource="r", table="t", load_id="1", pipeline_name="p", operation="load"
        )
        assert formatted == tag.replace("{{", "{").replace("}}", "}")


def test_dagster_dlt_query_tag_single_asset_key_included() -> None:
    captured = {}

    @asset
    def tagged_asset(context: AssetExecutionContext) -> MaterializeResult:
        captured["tag"] = dagster_dlt_query_tag(context)
        return MaterializeResult()

    result = materialize([tagged_asset])
    assert result.success
    parsed = _unescape(captured["tag"])
    assert parsed["dagster_asset_key"] == "tagged_asset"
    assert parsed["dagster_run_id"] == result.run_id


def test_dagster_dlt_query_tag_omits_asset_key_when_multiple_selected() -> None:
    captured = {}

    @multi_asset(outs={"a": AssetOut(), "b": AssetOut()})
    def tagged_multi_asset(context: AssetExecutionContext):
        captured["tag"] = dagster_dlt_query_tag(context)
        yield MaterializeResult(asset_key="a")
        yield MaterializeResult(asset_key="b")

    result = materialize([tagged_multi_asset])
    assert result.success
    parsed = _unescape(captured["tag"])
    assert "dagster_asset_key" not in parsed


def test_query_tag_env_var_not_set_for_duckdb(
    dlt_pipeline: Pipeline, monkeypatch: pytest.MonkeyPatch
) -> None:
    observed = []
    original_run = Pipeline.run

    def spying_run(self, *args, **kwargs):
        observed.append(_query_tag_env_vars())
        return original_run(self, *args, **kwargs)

    monkeypatch.setattr(Pipeline, "run", spying_run)

    @op(out={})
    def my_op(
        context: OpExecutionContext, dlt_resource: DagsterDltResource
    ) -> Iterator[AssetMaterialization | MaterializeResult]:
        yield from dlt_resource.run(
            context=context, dlt_source=duckdb_pipeline(), dlt_pipeline=dlt_pipeline
        )

    @job
    def my_job() -> None:
        my_op()

    result = my_job.execute_in_process(resources={"dlt_resource": DagsterDltResource()})
    assert result.success
    assert observed == [{}]


def test_query_tag_reaches_real_snowflake_destination_client(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The tag reaches dlt's real (unmocked) Snowflake config resolution and is cleaned up after."""
    default_pipeline = dlt.pipeline(
        pipeline_name="test_query_tag_default_name",
        destination=dlt.destinations.snowflake(credentials=_FAKE_SNOWFLAKE_CREDENTIALS),
        dataset_name="ds",
    )
    captured = _capture_snowflake_query_tag(monkeypatch, default_pipeline)
    parsed = _unescape(captured["query_tag"])
    assert parsed["app"] == "dagster"
    assert parsed["dagster_run_id"] == captured["run_id"]
    assert ENV_VAR_SNOWFLAKE_QUERY_TAG not in os.environ

    # a custom destination_name moves dlt's config section to `destination.<name>`
    named_pipeline = dlt.pipeline(
        pipeline_name="test_query_tag_custom_name",
        destination=dlt.destinations.snowflake(
            credentials=_FAKE_SNOWFLAKE_CREDENTIALS, destination_name="sf_prod"
        ),
        dataset_name="ds",
    )
    captured = _capture_snowflake_query_tag(monkeypatch, named_pipeline)
    assert _unescape(captured["query_tag"])["dagster_run_id"] == captured["run_id"]
    assert snowflake_query_tag_env_var_name("sf_prod") not in os.environ

    # destination passed to `run()` instead of the pipeline
    unbound_pipeline = dlt.pipeline(pipeline_name="test_query_tag_run_kwarg", dataset_name="ds")
    captured = _capture_snowflake_query_tag(
        monkeypatch,
        unbound_pipeline,
        destination=dlt.destinations.snowflake(credentials=_FAKE_SNOWFLAKE_CREDENTIALS),
    )
    parsed = _unescape(captured["env"][ENV_VAR_SNOWFLAKE_QUERY_TAG])
    assert parsed["dagster_run_id"] == captured["run_id"]

    # a Dagster tag left in the environment (e.g. by an overlapping run) is replaced, not kept
    monkeypatch.setenv(ENV_VAR_SNOWFLAKE_QUERY_TAG, _dagster_tag_for_run("stale_run"))
    captured = _capture_snowflake_query_tag(monkeypatch, default_pipeline)
    assert _unescape(captured["query_tag"])["dagster_run_id"] == captured["run_id"]


def test_user_configured_query_tag_is_not_clobbered(
    monkeypatch: pytest.MonkeyPatch, set_dlt_config
) -> None:
    explicit_pipeline = dlt.pipeline(
        pipeline_name="test_query_tag_explicit",
        destination=dlt.destinations.snowflake(
            credentials=_FAKE_SNOWFLAKE_CREDENTIALS, query_tag="explicit_tag"
        ),
        dataset_name="ds",
    )
    assert _capture_snowflake_query_tag(monkeypatch, explicit_pipeline)["query_tag"] == (
        "explicit_tag"
    )

    config_pipeline = dlt.pipeline(
        pipeline_name="test_query_tag_from_config",
        destination=dlt.destinations.snowflake(credentials=_FAKE_SNOWFLAKE_CREDENTIALS),
        dataset_name="ds",
    )

    # pipeline-scoped keys are looked up before any unscoped key, including the injected env var
    set_dlt_config("test_query_tag_from_config.destination.snowflake.query_tag", "pipeline_tag")
    assert _capture_snowflake_query_tag(monkeypatch, config_pipeline)["query_tag"] == (
        "pipeline_tag"
    )
    set_dlt_config("test_query_tag_from_config.destination.snowflake.query_tag", None)

    # dlt reads env vars before toml, so unscoped toml values must not get an env var on top
    for key in ("destination.snowflake.query_tag", "destination.query_tag"):
        set_dlt_config(key, f"toml_tag:{key}")
        assert _capture_snowflake_query_tag(monkeypatch, config_pipeline)["query_tag"] == (
            f"toml_tag:{key}"
        )
        set_dlt_config(key, None)

    monkeypatch.setenv(ENV_VAR_SNOWFLAKE_QUERY_TAG, "env_tag")
    assert _capture_snowflake_query_tag(monkeypatch, config_pipeline)["query_tag"] == "env_tag"
    assert os.environ[ENV_VAR_SNOWFLAKE_QUERY_TAG] == "env_tag"


def _query_tag_env_vars() -> dict[str, str]:
    return {k: v for k, v in os.environ.items() if k.endswith("__QUERY_TAG")}


def _dagster_tag_for_run(run_id: str) -> str:
    with build_op_context() as context:
        return _query_tag_op(context).replace(context.run_id, run_id)


def _capture_snowflake_query_tag(
    monkeypatch: pytest.MonkeyPatch, snowflake_pipeline: Pipeline, **run_kwargs
) -> dict:
    """Run through the resource, building the (unconnected) Snowflake client and stopping there."""
    captured = {}

    def patched_run(self, *args, **kwargs):
        captured["env"] = _query_tag_env_vars()
        if "destination" not in kwargs:
            captured["query_tag"] = self.destination_client().sql_client.query_tag
        raise _StopAfterCapturing

    @op(out={})
    def my_op(
        context: OpExecutionContext, dlt_resource: DagsterDltResource
    ) -> Iterator[AssetMaterialization | MaterializeResult]:
        captured["run_id"] = context.run_id
        try:
            yield from dlt_resource.run(
                context=context,
                dlt_source=duckdb_pipeline(),
                dlt_pipeline=snowflake_pipeline,
                **run_kwargs,
            )
        except _StopAfterCapturing:
            pass

    @job
    def my_job() -> None:
        my_op()

    with monkeypatch.context() as m:
        m.setattr(Pipeline, "run", patched_run)
        result = my_job.execute_in_process(resources={"dlt_resource": DagsterDltResource()})
    assert result.success
    return captured
