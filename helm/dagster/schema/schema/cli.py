import json
import os
from pathlib import Path

import click
from pydantic import BaseModel

from schema.charts.dagster.values import DagsterHelmValues
from schema.charts.dagster_user_deployments.values import DagsterUserDeploymentsHelmValues
from schema.charts.utils.utils import inline_kubernetes_definitions

_DAGSTER_OSS_SUBDIRECTORY = "dagster-oss"


def _schema_json(model: type[BaseModel]) -> str:
    """Render a Helm values model as JSON schema with Kubernetes definitions inlined."""
    schema = model.model_json_schema()
    inline_kubernetes_definitions(schema)
    return json.dumps(schema, indent=4)


def _discover_oss_root(path: Path) -> Path:
    while path != path.parent:
        if (path / ".git").exists() or path.name == _DAGSTER_OSS_SUBDIRECTORY:
            return path
        path = path.parent
    raise ValueError("Could not find OSS root")


CLI_HELP = """Tools to help generate the schema file for the Dagster Helm chart.
"""


@click.group(help=CLI_HELP)
def cli():
    pass


@cli.group()
def schema():
    """Generates the `values.schema.json` file according to user specified pydantic models."""


@schema.command()
def show():
    """Displays the json schema on the console."""
    click.echo("--- Dagster Helm Values ---")
    click.echo(_schema_json(DagsterHelmValues))

    click.echo("\n\n")
    click.echo("--- Dagster User Deployment Helm Values ---")
    click.echo(_schema_json(DagsterUserDeploymentsHelmValues))


@schema.command()
def apply():
    """Saves the json schema in the Helm `values.schema.json`."""
    oss_root = _discover_oss_root(Path(__file__))
    helm_values_path_tuples = {
        (DagsterHelmValues, os.path.join(oss_root, "helm", "dagster", "values.schema.json")),
        (
            DagsterUserDeploymentsHelmValues,
            os.path.join(
                oss_root,
                "helm",
                "dagster",
                "charts",
                "dagster-user-deployments",
                "values.schema.json",
            ),
        ),
    }

    for helm_values, path in helm_values_path_tuples:
        with open(path, "w", encoding="utf8") as f:
            f.write(_schema_json(helm_values))
            f.write("\n")


def main():
    click_cli = click.CommandCollection(sources=[cli], help=CLI_HELP)
    click_cli()


if __name__ == "__main__":
    main()
