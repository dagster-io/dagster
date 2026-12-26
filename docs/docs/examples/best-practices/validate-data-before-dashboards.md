---
description: Use blocking Dagster asset checks to stop invalid data from reaching the tables your dashboards read, and coordinate BI refreshes with validation.
last_update:
  author: Alex Noonan
sidebar_custom_props:
  logo: images/examples/best-practices/Success.png
title: Validating data before it reaches dashboards
---

Dagster can validate data before it reaches a dashboard by gating the dashboard-ready asset with [blocking asset checks](/guides/test/asset-checks#blocking-downstream-materialization) on its upstream asset. If a blocking check fails with `ERROR` severity, Dagster doesn't materialize the downstream asset in that run, so the table behind the dashboard keeps its last published contents.

The gate applies to assets that Dagster materializes, within the run that includes the check. It doesn't stop a BI tool from querying a table, and it doesn't automatically carry over to other runs. To make the gate effective:

1. Validate data in an intermediate table that dashboards don't read.
2. Publish the dashboard table as a downstream asset in the same run as the checks.
3. Trigger the BI refresh, if there is one, as another downstream asset.

This example builds that pipeline, runs it with bad data, fixes the data, and runs it again. For help choosing and writing individual checks, such as null, uniqueness, schema, and row count checks, see [data quality checks](/guides/test/data-quality-checks).

## Problem: Bad data reaches the dashboard

Imagine a batch of orders arrives with a negative amount. If the pipeline publishes it, the dashboard reports the wrong revenue. For a problem this serious, recording the failure isn't enough, because the published table has already been updated by the time someone sees the result. The check also has to stop publication.

## Build the pipeline

The example uses SQLite, so it needs no external services. It defines three assets, where each [depends on](/guides/build/assets/defining-assets-with-asset-dependencies) the one before it:

| Asset            | Role                                                               |
| ---------------- | ------------------------------------------------------------------ |
| `raw_orders`     | Loads a batch of orders, unmodified                                |
| `curated_orders` | Cleans types and formatting. The asset checks validate this table. |
| `daily_revenue`  | The published table, and the only one the dashboard reads          |

In a [Dagster project](/guides/build/projects/creating-projects), add the following file:

<CodeExample
  path="docs_snippets/docs_snippets/guides/test/validate-data-before-dashboards/orders_pipeline.py"
  language="python"
  title="src/<project_name>/defs/orders_pipeline.py"
/>

The `original` batch contains two problems. Order 1004 has a negative amount, which would make the revenue total wrong. Order 1003 has no region, which `daily_revenue` doesn't use. The two checks treat these problems differently:

- `amounts_are_valid` is a **blocking check**. It fails if any amount is negative, missing, or not a number. It sets `blocking=True` and uses the default severity, `ERROR`.
- `region_is_populated` is a **non-blocking warning**. It records the problem with `WARN` severity, and the run continues.

## Run the pipeline with bad data

Materialize all of the assets. The default configuration loads the `original` batch:

```shell
dg launch --assets "*"
```

The run fails, and the logs include these messages:

```text
Asset check 'amounts_are_valid' on 'curated_orders' did not pass.
Asset check 'region_is_populated' on 'curated_orders' did not pass.
Dependencies for step daily_revenue failed: ['curated_orders_amounts_are_valid']. Not executing.
```

`raw_orders` and `curated_orders` were materialized. `daily_revenue` wasn't, and its table doesn't exist yet. The Dagster UI labels `daily_revenue` as **Failed** because the run planned to materialize it and didn't:

![Asset lineage after the blocked run, with zero of two checks passed on curated_orders and daily_revenue marked as failed](/images/examples/best-practices/validate-data-before-dashboards/blocked-run.png)

Without the blocking check, the dashboard would have reported revenue of -64.50 for the day.

:::warning

An asset check runs after the asset it checks has been written. In this run, `curated_orders` contains the negative amount, and anything that reads `curated_orders` directly can see it. Point dashboards at `daily_revenue` only.

:::

## Fix the data and run the pipeline again

The check's `failing_order_ids` metadata identifies order 1004. In practice, you would correct the record at its source or change the transformation. In this example, load the `corrected` batch:

```shell
dg launch --assets "*" --config-json '{"ops": {"raw_orders": {"config": {"batch": "corrected"}}}}'
```

This run succeeds. `amounts_are_valid` passes, `region_is_populated` still reports a warning, and `daily_revenue` is published:

| order_date | orders | revenue |
| ---------- | ------ | ------- |
| 2026-01-05 | 4      | 555.5   |

![Asset lineage after the successful run, with a warning on curated_orders and all three assets materialized](/images/examples/best-practices/validate-data-before-dashboards/remediated-run.png)

If you run the `original` batch again, the run fails and `daily_revenue` keeps the row above. The dashboard shows older data instead of wrong data, so consider also tracking how old the published table is with a [freshness policy](/guides/observe/asset-freshness-policies).

:::note

Re-executing the failed run **from failure** retries the failed check and the steps after it. It doesn't rebuild `curated_orders`, so the check fails again if the bad rows are still there. When the fix is upstream of the check, re-execute the whole run or materialize the affected assets again.

:::

## When downstream materialization is blocked

### Check configuration

Within a single run that includes the check and the downstream asset:

| Check outcome                        | `blocking=True`                  | `blocking=False` (default)       |
| ------------------------------------ | -------------------------------- | -------------------------------- |
| Fails with `ERROR` severity          | Downstream is skipped, run fails | Downstream runs, run can succeed |
| Fails with `WARN` severity           | Downstream runs, run can succeed | Downstream runs, run can succeed |
| Raises an exception during the check | Downstream is skipped, run fails | Downstream runs, run fails       |

`blocking=True` has no effect within a run if the check returns `WARN` severity.

### Execution boundaries

| How `daily_revenue` is materialized                                         | Does a failed blocking check on `curated_orders` stop it? |
| --------------------------------------------------------------------------- | --------------------------------------------------------- |
| In the same run as the check                                                | Yes                                                       |
| In the same run as `curated_orders`, with the check excluded from the run   | No                                                        |
| On its own in a later run, for example from the UI                          | No                                                        |
| By a separate job or schedule that doesn't include the check                | No                                                        |
| By declarative automation with `eager()` or `on_cron()` alone               | Only if the check is in the same run                      |
| By declarative automation that includes `all_deps_blocking_checks_passed()` | Yes, including across runs                                |

A separate run doesn't look up earlier check results. In this example, materializing only `daily_revenue` after the failed run succeeds and publishes the -64.50 total.

### Keep the checks and publication in one job

If you use [schedules](/guides/automate/schedules), select the raw asset and everything downstream of it in one job. Jobs that select assets include the checks on those assets by default:

<CodeExample
  path="docs_snippets/docs_snippets/guides/test/validate-data-before-dashboards/publish_schedule.py"
  language="python"
  title="src/<project_name>/defs/publish_schedule.py"
/>

### Require passing checks with declarative automation

With [declarative automation](/guides/automate/declarative-automation), `curated_orders` and `daily_revenue` can be materialized in different runs. [`AutomationCondition.eager()`](/guides/automate/declarative-automation/customizing-automation-conditions/customizing-eager-condition) and [`AutomationCondition.on_cron()`](/guides/automate/declarative-automation/customizing-automation-conditions/customizing-on-cron-condition) don't consider check status by themselves. To add the gate, define a condition that includes `all_deps_blocking_checks_passed()` and pass it to the existing `daily_revenue` asset. Edit the asset in place instead of adding a second definition, because asset keys must be unique:

<CodeExample
  path="docs_snippets/docs_snippets/guides/test/validate-data-before-dashboards/automated_daily_revenue.py"
  language="python"
  title="src/<project_name>/defs/orders_pipeline.py"
/>

The gate is true when every blocking check on the direct upstream assets has passed against the latest materialization, or will be requested in the same evaluation. It's stricter than the behavior within a run: a blocking check that fails with `WARN` severity hasn't passed, so it prevents the automated materialization. Non-blocking checks are ignored.

If the asset already has an automation condition, such as `dg.AutomationCondition.on_cron(...)`, keep it and combine it with the gate: `(existing_condition) & dg.AutomationCondition.all_deps_blocking_checks_passed()`. The parentheses matter if the existing condition uses `|`. Python evaluates `&` first, so without them the gate applies to only part of the condition.

The condition only controls automated requests. Someone can still materialize `daily_revenue` manually. For information about running checks on their own cadence, see [automating asset checks](/guides/automate/declarative-automation/automating-asset-checks).

## Coordinate publication with your BI tool

Dagster doesn't control access to your warehouse or sit between a BI tool and its tables. A dashboard connected to `curated_orders` would show the bad rows even though the check failed. A BI extract that refreshes on its own schedule isn't affected by asset checks either.

### Write, audit, publish

The example follows the write-audit-publish pattern:

1. **Write** new data to `curated_orders`, which dashboards don't read.
2. **Audit** it with blocking checks.
3. **Publish** it to `daily_revenue` only if the checks pass.

Two practices keep the published table reliable:

- **Restrict access.** Give the BI tool's database role read access to published tables only.
- **Publish atomically.** The example replaces `daily_revenue` in one transaction, so a query never sees a partially written table. Many warehouses offer an equivalent, such as a transaction, a table swap, or a view that you repoint.

### Refresh the dashboard as a downstream asset

If your BI tool caches data or uses extracts, model the refresh as an asset that depends on the published table. In a run that includes the whole pipeline, a failed blocking check then stops the refresh too:

<CodeExample
  path="docs_snippets/docs_snippets/guides/test/validate-data-before-dashboards/refresh_dashboard.py"
  language="python"
  title="src/<project_name>/defs/refresh_dashboard.py"
/>

The [scheduled job](#keep-the-checks-and-publication-in-one-job) selects everything downstream of `raw_orders`, so it includes this asset too.

The `DashboardClient` here is a placeholder. Replace the request with your BI tool's API, provide the resource in your [definitions](/guides/build/external-resources), and turn off the refresh schedule in the BI tool. The [Tableau](/integrations/libraries/tableau) and [Power BI](/integrations/libraries/powerbi) integrations can represent dashboards as assets, and can refresh Tableau data sources that use extracts and Power BI semantic models.

## Get notified about failed checks

Asset checks, blocking behavior, schedules, and declarative automation are available in both Dagster OSS and Dagster+. Notifications differ:

- **Dagster OSS:** Use a [run status sensor](/guides/automate/sensors/run-status-sensors) to send a message when a run fails. This covers failed blocking checks. A check that only warns doesn't fail the run, so it doesn't trigger a run failure sensor.
- **Dagster+:** [Alert policies](/guides/observe/alerts) can also target asset check results directly, including warnings.
