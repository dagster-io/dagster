---
title: Use dbt State with Dagster
sidebar_label: dbt State
sidebar_position: 320
description: Run dbt State from a Dagster asset and distinguish a reused model from a table that dbt rebuilt.
---

A Dagster run can record a materialization for a table that dbt left untouched. To see whether dbt rebuilt the table, inspect the materialization's `status` metadata and the dbt run logs.

Dagster selects the assets to run. Within that selection, dbt State compares model logic and upstream data with previous builds to decide which results it can reuse.

The older `--state` option supplies artifacts for comparisons such as `state:modified`, and `--defer` can resolve references to unselected models in another environment. The command `dagster-cloud ci dagster-dbt project manage-state` and `DbtProject(state_path=...)` help manage those artifacts. None of these options or tools enables dbt State. This example enables it with `dbt build --manage-state`.

## Step 1: Configure the run environment

This example uses dbt v2 with Dagster 1.13.32 and dagster-dbt 0.29.32. If your project still uses dbt Core, first follow [Upgrade a Dagster project to dbt v2](/integrations/libraries/dbt/dbt-v2-migration).

Use a Snowflake development target with a new, empty schema in a standard database. Your role needs `CREATE TABLE` on that schema. Snowflake personal databases can pass `dbt debug` but reject table creation. Check usage and billing before enabling State on your dbt account. For setup instructions, see [Dagster & dbt Fusion](/integrations/libraries/dbt/dbt-fusion) and [Setting up dbt State](https://docs.getdbt.com/docs/deploy/dbt-state-setup).

Keep your existing warehouse credentials. For unattended runs, provide the following variables to the worker that launches dbt. To create the token, see [dbt service authentication](https://docs.getdbt.com/docs/deploy/dbt-state-cicd).

| Variable                 | Value                                  |
| ------------------------ | -------------------------------------- |
| `DBT_CLOUD_TOKEN`        | Service token from your secret manager |
| `DBT_CLOUD_ACCOUNT_HOST` | Account host from dbt                  |
| `DBT_CLOUD_ACCOUNT_ID`   | Numeric account ID                     |

## Step 2: Enable State for one build

The `orders` model reads from `raw_orders`. A `unique` test checks `orders.order_id` for duplicates. Create the two source rows in an empty development schema and start Dagster as described in the [Snowflake example project](https://github.com/dagster-io/dagster/tree/master/examples/docs_snippets/docs_snippets/integrations/dbt/dbt_state).

The example prepares the manifest in development and passes `--manage-state` to dbt when you materialize `orders`.

<CodeExample
  path="docs_snippets/docs_snippets/integrations/dbt/dbt_state/definitions.py"
  title="definitions.py"
  language="python"
/>

For a component that already runs `dbt build`, you can instead set `DBT_ENGINE_MANAGE_STATE=1` in the worker environment. This affects other dbt invocations that inherit the variable.

Open the Dagster run logs and confirm that dbt reports State as enabled. If authentication fails, dbt can log a warning and complete the build with State disabled.

## Step 3: Compare three runs

Keep the same target, asset selection, and checks for all three runs. The following results are from Snowflake with Fusion 2.0.20, Dagster 1.13.32, and `dagster-dbt` 0.29.32.

| Run            | Action                                                                                    | Snowflake rows | dbt model / test status | Dagster result                                                             |
| -------------- | ----------------------------------------------------------------------------------------- | -------------- | ----------------------- | -------------------------------------------------------------------------- |
| Initial        | Materialize `orders` with its `unique` check.                                             | 2              | `success` / `pass`      | Check and run passed.                                                      |
| Unchanged      | Repeat without changing the SQL or source.                                                | 2              | `reused` / `reused`     | Dagster recorded a materialization, but the blocking check failed the run. |
| Changed source | Insert order 3 into `raw_orders` once. Wait more than one minute, then materialize again. | 3              | `success` / `pass`      | Check and run passed.                                                      |

:::warning

**Reused tests can fail a Dagster run**

The `unique` test defaults to `severity: error`, so Dagster makes it a blocking check. On the unchanged run, dbt reused the previous test result and reported zero failures in `run_results.json`. For dbt v2, `dagster-dbt` 0.29.32 only marks a test as passing for `success` or `pass`. A test status of `reused` therefore produced a failed check even though the order IDs were still unique.

If the check fails, find the invocation directory in Step 4 and inspect the test status in `run_results.json`. If it shows `reused` with zero failures, rerun with `dbt.cli(["build"], context=context)` and unset `DBT_ENGINE_MANAGE_STATE` to get a fresh result. Keep State off for scheduled builds that depend on blocking checks until you verify reuse with your installed version. If the test ran and found duplicates, investigate the data first.

:::

dbt State defaults to a 45-minute lag tolerance. This example overrides it with `1m` in `dbt_project.yml`. Waiting more than one minute after the insert puts the third run outside the tolerance window of either earlier build. For details, see [Configuring lag tolerance](https://docs.getdbt.com/docs/deploy/dbt-state-setup#configuring-lag-tolerance).

If order 3 is missing, confirm that the worksheet and Dagster use the same database and schema. Check that `raw_orders` contains order 3 exactly once. Repeating the insert would fail the `unique` test. If you ran too early, retry the materialization after the one-minute wait and query `orders` again.

## Step 4: Inspect a State decision

To investigate a failed check or an unexpected row count, check why dbt ran or reused the model and its test. Use the same Fusion executable as the run. Substitute `dbtf` or the configured executable path for `dbt` below if applicable.

Search the Dagster step logs for `dbt invocation directory:`. On the worker, open that directory for the relevant step attempt. In this example, Fusion 2.0.20 wrote `run_results.json` directly in the invocation directory and `responses_*.jsonl` in its `run_cache/` subdirectory. Dagster sets `DBT_LOG_PATH` to the invocation directory. If you use temporary workers or dbt runs in a temporary project copy, preserve the response files before that directory disappears.

Match the file timestamp to the step attempt. If several runs overlap, check the decision for `orders` in each candidate before attributing it to a run. For temporary workers, save the matching files to access-controlled storage before the worker exits. Keep credentials out of the saved files.

Run the command from the project directory on the worker. If the worker has exited, restore the file on a worker with the same project, Fusion version, profile, and dbt State authentication. Replace the example path with the file you identified. Without `--log-file`, Fusion explains the most recent execution, which may be a different run.

```bash
dbt state explain --log-file '/path/to/invocation/run_cache/responses_example.jsonl'
```

Look for both `orders` and `unique_orders_order_id`. On the unchanged run, `dbt state explain` reported `SKIP_EXECUTION` for both because the query and upstream data were up to date. In `run_results.json`, both statuses were `reused`. For more detail, see [dbt state explain](https://docs.getdbt.com/reference/commands/state-explain?version=2).

## Step 5: Interpret checks and downstream runs

The exact reuse status can vary. Dagster records successful model results such as `reused` or `no-op` as materializations. A model skipped because an upstream dependency failed has a different outcome. Look at the failing node before treating a skip as reuse.

For a dbt test mapped to an asset check, open the check history and match the evaluation to the current run ID. A skipped test produces no new check result. A previous pass only describes the run that produced it.

If downstream automation reacts to materializations, verify how it handles the unchanged run before enabling State on a schedule. A new materialization timestamp alone cannot tell you whether the underlying rows changed.
