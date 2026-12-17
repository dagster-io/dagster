import json
import os
from typing import Any

import dlt
from dagster import AssetExecutionContext, OpExecutionContext
from dagster._core.errors import DagsterInvalidPropertyError
from dlt.common.destination import Destination

SNOWFLAKE_DESTINATION_TYPE = "dlt.destinations.snowflake"

# Same string dagster-snowflake sends as its `application` connection param. Duplicated so
# dagster-dlt doesn't depend on dagster-snowflake.
_SNOWFLAKE_PARTNER_CONNECTION_IDENTIFIER = "DagsterLabs_Dagster"
_DAGSTER_TAG_PREFIX = '{{"vendor":"' + _SNOWFLAKE_PARTNER_CONNECTION_IDENTIFIER + '"'


def snowflake_query_tag_env_var_name(destination_name: str) -> str:
    return f"DESTINATION__{destination_name.upper()}__QUERY_TAG"


def snowflake_query_tag_env(
    context: OpExecutionContext | AssetExecutionContext, destination: Any
) -> dict[str, str]:
    """Env vars that make dlt's Snowflake destination tag its sessions with the Dagster run.

    Empty unless the destination is Snowflake and the user hasn't set a `query_tag` in dlt config.
    An explicit `query_tag=` on the destination factory always wins over config.
    """
    resolved = Destination.from_reference(destination) if destination is not None else None
    if resolved is None or resolved.destination_type != SNOWFLAKE_DESTINATION_TYPE:
        return {}
    destination_name = resolved.destination_name
    if _user_query_tag_configured(destination_name):
        return {}
    return {snowflake_query_tag_env_var_name(destination_name): dagster_dlt_query_tag(context)}


def _user_query_tag_configured(destination_name: str) -> bool:
    # The injected env var would shadow these keys in toml (pipeline-scoped keys win anyway).
    # A leftover Dagster tag, e.g. from an overlapping run, isn't user config.
    for key in (f"destination.{destination_name}.query_tag", "destination.query_tag", "query_tag"):
        value = dlt.config.get(key)
        if value is not None and not str(value).startswith(_DAGSTER_TAG_PREFIX):
            return True
    return False


def dagster_dlt_query_tag(context: OpExecutionContext | AssetExecutionContext) -> str:
    """Snowflake QUERY_TAG attributing a dlt pipeline's queries to the Dagster run and asset.

    Returned with `{`/`}` doubled: dlt treats `query_tag` as a `str.format()` template.
    """
    # `.run` and `.job_name` raise for a directly-invoked context (e.g. a unit test calling
    # an asset function by hand); the deprecated `.run_id` still works there.
    try:
        run_id = context.run.run_id
    except DagsterInvalidPropertyError:
        run_id = context.run_id
    tag: dict[str, str] = {
        "vendor": _SNOWFLAKE_PARTNER_CONNECTION_IDENTIFIER,
        "app": "dagster",
        "dagster_run_id": run_id,
    }

    deployment_name = os.getenv("DAGSTER_CLOUD_DEPLOYMENT_NAME")
    if deployment_name:
        tag["dagster_deployment"] = deployment_name

    try:
        job_name = context.job_name
    except DagsterInvalidPropertyError:
        job_name = None
    # `__`-prefixed jobs are Dagster-generated (implicit asset job, materialize()) and mean
    # nothing to someone filtering QUERY_HISTORY.
    if job_name is not None and not job_name.startswith("__"):
        tag["dagster_job_name"] = job_name

    selected_asset_keys = context.selected_asset_keys
    if len(selected_asset_keys) == 1:
        tag["dagster_asset_key"] = next(iter(selected_asset_keys)).to_user_string()

    # ensure_ascii=False: Snowflake would unescape `\uXXXX` inside dlt's quoted SQL literal
    tag_json = json.dumps(tag, separators=(",", ":"), ensure_ascii=False)
    return tag_json.replace("{", "{{").replace("}", "}}")
