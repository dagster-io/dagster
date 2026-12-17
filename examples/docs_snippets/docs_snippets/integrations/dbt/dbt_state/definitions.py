import os
from pathlib import Path

from dagster_dbt import DbtCliResource, DbtProject, dbt_assets

import dagster as dg


@dg.definitions
def defs() -> dg.Definitions:
    project = DbtProject(
        project_dir=Path(__file__).parent,
        profiles_dir=os.getenv("DBT_PROFILES_DIR") or Path.home() / ".dbt",
    )

    project.prepare_if_dev()

    @dbt_assets(manifest=project.manifest_path, project=project)
    def analytics(context: dg.AssetExecutionContext, dbt: DbtCliResource):
        invocation = dbt.cli(["build", "--manage-state"], context=context)
        context.log.info("dbt invocation directory: %s", invocation.target_path)
        yield from invocation.stream()

    return dg.Definitions(
        assets=[analytics],
        resources={"dbt": DbtCliResource(project_dir=project)},
    )
