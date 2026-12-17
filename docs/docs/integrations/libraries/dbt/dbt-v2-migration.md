---
title: Upgrade a Dagster project to dbt v2
sidebar_label: Upgrade to dbt v2
sidebar_position: 310
description: Switch an existing Dagster code location from dbt Core to Fusion and verify the asset graph, materializations, and test results.
---

If your Dagster project already runs `dbt build`, you can keep the same asset definitions when you switch engines. The key is to generate the manifest and run the models with the same dbt executable.

This guide uses a Snowflake project with an existing development target, an `orders` table model, and a `unique` test on `order_id`. Substitute a model and test from your project. Use a development schema where you can safely rebuild the table.

## Step 1: Record a baseline

While still on dbt Core, upgrade to `dagster` 1.13.32 and `dagster-dbt` 0.29.32 or a later matching pair. Keep both versions fixed through Step 5 so you can isolate the effect of switching engines.

Keep your existing dbt Core and adapter versions pinned if compatible. Review any required dependency changes in the lockfile and validate them on Core first. Build the Core image from that lockfile, deploy it to your development environment, and materialize the model with its checks in Dagster. Record the asset key, upstream dependencies, row count from the warehouse, and test result. Save the lockfile, Core image, and the `manifest.json` that the code server used to load the baseline definitions. For `DbtProjectComponent`, save the matching cached definitions state too. The worker writes separate artifacts for each invocation.

Check [dbt's upgrade guide](https://docs.getdbt.com/docs/dbt-versions/core-upgrade/upgrading-to-fusion) for support for your warehouse, packages, and adapter-specific profile settings. Dagster's [Fusion integration](/integrations/libraries/dbt/dbt-fusion) is in beta. Use Fusion 2.x starting at 2.0.0. Preview builds of Fusion are unsupported.

## Step 2: Replace the engine in a clean environment

For example, a Snowflake project on dbt Core might have these requirements. The snippets show only the dependencies that change. Keep the `dagster` version from Step 1.

```text
dagster-dbt[dbt-core]==0.29.32
dbt-snowflake
```

Switch the `dagster-dbt` extra from `dbt-core` to `dbt` and remove the Python adapter. Use your baseline version of `dagster-dbt` in place of 0.29.32 if it differs.

```text
dagster-dbt[dbt]==0.29.32
```

Remove any separate `dbt-core` pin. Fusion provides its own warehouse support. Python adapter packages can reinstall dbt Core, which shares the `dbt` Python namespace with Fusion. Installing both can corrupt both engines without a pip error. `dagster-dbt` raises `ImportError` if it detects both distributions. Regenerate your lockfile and build a fresh environment for both the code server and run workers.

The PyPI installer downloads the Fusion wheel from `public.cdn.getdbt.com`. The first warehouse connection also downloads drivers. If your build or runtime has restricted network access, prepare the wheel and driver cache ahead of time. See [Fusion installation and driver setup](/integrations/libraries/dbt/dbt-fusion#set-up-a-project-on-fusion).

## Step 3: Regenerate the manifest

Choose how the build, code server, and worker will find Fusion. Use the same approach in all three environments.

- **Default lookup:** Dagster searches `PATH` for `dbtf` first, then `dbt`. The installation directories can differ across images. Each environment must resolve a supported Fusion version.
- **Explicit path:** If you install the binary at a fixed location available in every environment, use that absolute path for the commands below and the configuration in Step 4. If the install locations differ, use default lookup or configure a path separately for each environment.

Save this entire block as `prepare-dbt.sh` in the directory containing `dbt_project.yml`. Run it with Bash, even if your entrypoint uses `/bin/sh`. For an explicit path, replace the entire `dbt_bin=` line with an assignment such as `dbt_bin="/opt/fusion/bin/dbt"`.

```bash
#!/usr/bin/env bash
set -e
if [[ $# -gt 1 || ( $# -eq 1 && "$1" != "--prepare" && "$1" != "--debug" ) ]]; then
  echo "Usage: bash prepare-dbt.sh [--prepare|--debug]" >&2
  exit 2
fi

dbt_bin="$(type -P dbtf || type -P dbt || true)"
if [[ ! -f "$dbt_bin" || ! -x "$dbt_bin" ]]; then
  echo "No executable found for ${dbt_bin:-dbtf or dbt on PATH}" >&2
  exit 1
fi

if [[ "$dbt_bin" != /* ]]; then
  dbt_bin="$PWD/$dbt_bin"
fi
echo "$dbt_bin"
"$dbt_bin" --version
if [[ $# -eq 1 ]]; then
  cd -- "$(dirname -- "$0")"
  if [[ "$1" == "--prepare" ]]; then
    "$dbt_bin" deps
    "$dbt_bin" parse
  else
    "$dbt_bin" debug
  fi
fi
```

1. **Check each environment.** After activation, run `bash prepare-dbt.sh` from the project directory in the build environment, code server, and worker. If an entrypoint starts elsewhere, use the absolute path to the script in that image, for example `bash /app/analytics/prepare-dbt.sh`. With no arguments, the script only prints the executable path and version. Stop if the command fails or the versions differ. Use the same stable Fusion 2.x release (2.0.0 or later) everywhere. Preview builds are unsupported.
2. **Prepare the project in the build environment.** From the project directory, run `bash prepare-dbt.sh --prepare` with the profile and environment variables required for parsing. The script runs `dbt deps` and `dbt parse` without running `dbt debug`. Parsing can still require network access to download drivers unless you prepared the cache in Step 2. Confirm that dbt writes a new `target/manifest.json` and include it in your deployment if you ship a prebuilt manifest.
3. **Test the connection separately.** For ephemeral workers, start a one-off job with the same worker image, network settings, and runtime configuration. In that job or on a persistent development worker, run `bash prepare-dbt.sh --debug` from the project directory with your development profile active. Confirm that `dbt debug` connects to the expected warehouse before you materialize the model.

For `DbtProjectComponent`, the local manifest alone is insufficient. Refresh its cached state after configuring the executable in the next step.

## Step 4: Use the same executable in Dagster

For default lookup, remove any previous `dbt_executable` override from the component in `defs.yaml`, as shown below. For an explicit path, set `attributes.dbt_executable` to the executable used for parsing.

```yaml
type: dagster_dbt.DbtProjectComponent
attributes:
  project: '{{ project_root }}/analytics'
```

`DbtProjectComponent` builds its definitions from cached state. Run `dg utils refresh-defs-state` from the Dagster project directory in your deployment build with Fusion selected. Deploy the updated state with your code. For storage and deployment options, see [Managing state in CI/CD](/guides/build/components/state-backed-components/managing-state-in-ci-cd).

If you use Python definitions, pass the project to both the decorator and resource. For an explicit path, set `dbt_executable` on `DbtProject` so preparation and execution use the same binary. The resource inherits this setting unless you override it. See [Set the executable explicitly](/integrations/libraries/dbt/dbt-fusion#set-the-executable-explicitly).

```python
from pathlib import Path

import dagster as dg
from dagster_dbt import DbtCliResource, DbtProject, dbt_assets

project = DbtProject(
    project_dir=Path(__file__).parent / "analytics",
)


@dbt_assets(manifest=project.manifest_path, project=project)
def analytics(context: dg.AssetExecutionContext, dbt: DbtCliResource):
    yield from dbt.cli(["build"], context=context).stream()


defs = dg.Definitions(
    assets=[analytics],
    resources={"dbt": DbtCliResource(project_dir=project)},
)
```

This example expects `analytics/` beside the Python file and `profiles.yml` inside `analytics/`. If the profile lives elsewhere, set `profiles_dir` on `DbtProject` to match the directory used for parsing. For custom selections, include the project files, installed packages, profile, and profile environment variables wherever Dagster loads definitions.

## Step 5: Compare the two runs

Reload the code location and repeat the baseline materialization. Find `Running dbt command:` in the run logs. With default lookup, the command shows only the executable name. A matching name cannot confirm which binary ran if the worker changed `PATH` after startup. To verify the exact path, configure an explicit executable as described in Step 4, refresh component state if applicable, and repeat the run. The command should then show the absolute path you checked with `--version`.

Compare the asset key, dependencies, and warehouse row count with the baseline for unchanged inputs. Open the asset's **Checks** tab and verify that the unique test ran and passed.

Fusion lacks the Core adapter used by `fetch_column_metadata()` and `fetch_row_counts()`. To retain column schemas and lineage, add the `dagster` dbt package to your existing `packages.yml` or `dependencies.yml`, run `dbt deps`, and configure the `dagster.log_column_level_metadata()` post-hook. For total row counts, use a separate warehouse query. See [Fusion limitations](/integrations/libraries/dbt/dbt-fusion#limitations).

To roll back, restore the dbt Core image and matching manifest saved in Step 1. For `DbtProjectComponent`, restore the corresponding definitions state or regenerate it with the previous Core environment and configuration before reloading the code location.
