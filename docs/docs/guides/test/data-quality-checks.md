---
description: Implement data quality checks in Dagster for nulls, uniqueness, schema, row counts, and business rules, with thresholds, severity, and failing-row samples.
sidebar_label: Data quality checks
sidebar_position: 110
title: Implementing data quality checks
---

To run data quality checks in Dagster, write a Python function that inspects an [asset](/guides/build/assets) and decorate it with <PyObject section="asset-checks" module="dagster" object="asset_check" decorator />. You define checks in the same project as the assets they test. Dagster runs them after the asset materializes, or on their own, and records each result with the asset: pass or fail, severity, and any metadata you attach.

Checks are ordinary Python, so they can use pandas, SQL, or a library you already have. Dagster doesn't scan your tables or infer rules for you. If you're comparing data quality platforms, it fits best when you want checks to run in the pipeline that produces the data, with results and history next to the asset. The core features in this guide are part of open source Dagster, and [Dagster+ adds alerting and health status](#oss-and-dagster-availability).

This guide adds five checks to an `orders` table:

| Check                  | Question it answers                                     | Threshold            | Severity |
| ---------------------- | ------------------------------------------------------- | -------------------- | -------- |
| `customer_id_not_null` | Does every order have a customer?                       | `max_null_fraction`  | `ERROR`  |
| `order_id_unique`      | Does each order ID appear once?                         | `max_duplicate_rows` | `ERROR`  |
| `expected_schema`      | Are the columns and types what downstream code expects? | None, exact match    | `ERROR`  |
| `minimum_row_count`    | Did a normal amount of data arrive?                     | `min_rows`           | `WARN`   |
| `order_total_matches`  | Does the total equal quantity times unit price?         | `tolerance`          | `ERROR`  |

## Prerequisites

To follow the steps in this guide, you'll need to:

- [Create a Dagster project](/guides/build/projects/creating-projects)
- Add `pandas` to the project's dependencies
- Create the file `src/<project_name>/defs/orders.py` for the code in this guide. Dagster loads the definitions in that folder automatically.

## Step 1: Create an asset to check

The `orders` asset returns a small DataFrame. It has a passing version and a failing version, and the `use_bad_data` config field switches between them so you can see both outcomes.

<CodeExample
  path="docs_snippets/docs_snippets/guides/test/data-quality-checks/orders.py"
  language="python"
  title="src/<project_name>/defs/orders.py"
  startAfter="start_asset"
  endBefore="end_asset"
/>

## Step 2: Add a helper for failing rows

A failed check is easier to fix when the result shows which rows failed. This helper turns the first few failing rows into table metadata, which the Dagster UI renders as a table.

<CodeExample
  path="docs_snippets/docs_snippets/guides/test/data-quality-checks/orders.py"
  language="python"
  title="src/<project_name>/defs/orders.py"
  startAfter="start_helper"
  endBefore="end_helper"
/>

:::warning

Metadata is stored in Dagster's event log and is visible to anyone who can view the asset. Remove or mask sensitive columns before you attach sample rows.

:::

## Step 3: Define the checks

Each check takes `orders` as a parameter, so Dagster loads the stored asset value and passes it in. If your data lives in a warehouse, you can omit that parameter and query the table inside the check instead.

Thresholds are fields on a <PyObject section="config" module="dagster" object="Config" /> class. The defaults apply to every run, and you can [override them for a single run](#change-a-threshold-for-one-run).

### Check for nulls

<CodeExample
  path="docs_snippets/docs_snippets/guides/test/data-quality-checks/orders.py"
  language="python"
  title="src/<project_name>/defs/orders.py"
  startAfter="start_null_check"
  endBefore="end_null_check"
/>

### Check for uniqueness

`keep=False` marks every row that shares an ID, so the sample shows all of the conflicting rows.

<CodeExample
  path="docs_snippets/docs_snippets/guides/test/data-quality-checks/orders.py"
  language="python"
  title="src/<project_name>/defs/orders.py"
  startAfter="start_unique_check"
  endBefore="end_unique_check"
/>

### Check the schema

This check compares the columns and value types with a fixed definition, and reports missing columns, unexpected columns, and wrong types separately.

<CodeExample
  path="docs_snippets/docs_snippets/guides/test/data-quality-checks/orders.py"
  language="python"
  title="src/<project_name>/defs/orders.py"
  startAfter="start_schema_check"
  endBefore="end_schema_check"
/>

Missing values can also show up here as a wrong type. A column with only nulls is reported as `empty`, and pandas stores an integer column with missing values as floats unless you use a nullable type such as `Int64`. If the null check and the schema check fail together, look at the nulls first.

To detect changes between materializations instead, see [Ensuring table schema consistency](/guides/build/assets/metadata-and-tags/table-metadata#ensuring-table-schema-consistency). To keep the expected schema in a YAML file, see [Data contracts with asset checks](/guides/test/data-contracts).

### Check the row count

A low row count can be legitimate, so this check reports a warning.

<CodeExample
  path="docs_snippets/docs_snippets/guides/test/data-quality-checks/orders.py"
  language="python"
  title="src/<project_name>/defs/orders.py"
  startAfter="start_row_count_check"
  endBefore="end_row_count_check"
/>

### Check a business rule

Custom rules use the same decorator. This one recalculates each order total and adds the expected value to the sample rows.

<CodeExample
  path="docs_snippets/docs_snippets/guides/test/data-quality-checks/orders.py"
  language="python"
  title="src/<project_name>/defs/orders.py"
  startAfter="start_business_rule_check"
  endBefore="end_business_rule_check"
/>

## Step 4: Add a job that runs only the checks

This job selects the checks that target `orders` and leaves out the asset itself. You need it to run checks on their own from the command line, and you can also [attach a schedule to it](/guides/test/asset-checks#scheduling-and-monitoring-asset-checks).

<CodeExample
  path="docs_snippets/docs_snippets/guides/test/data-quality-checks/orders.py"
  language="python"
  title="src/<project_name>/defs/orders.py"
  startAfter="start_job"
  endBefore="end_job"
/>

To confirm that Dagster can load the asset, checks, and job, run:

```shell
dg check defs
dg list defs
```

## Step 5: Run the checks

### In the UI

Start the UI with `dg dev`, then open the `orders` asset in the catalog.

- **With materialization:** Click **Materialize**. Dagster materializes the asset, then runs its checks.
- **With the failing data:** Click the arrow next to **Materialize**, select **Open launchpad**, set `use_bad_data` to `true`, and click **Materialize**.
- **On their own:** Open the **Checks** tab and click **Execute all**, or select one check and click **Execute**. The checks read the data from the latest materialization.

### With the CLI

Set `DAGSTER_HOME` to an existing directory first. Without it, each `dg launch` command uses temporary storage, so a checks-only run can't find the data from an earlier materialization.

```shell
mkdir -p ~/.dagster_home
export DAGSTER_HOME=~/.dagster_home
```

Materialize the asset and run its checks:

```shell
dg launch --assets orders
```

Do the same with the failing data:

```shell
dg launch --assets orders --config-json '{"ops": {"orders": {"config": {"use_bad_data": true}}}}'
```

Run only the checks against the latest materialization:

```shell
dg launch --job orders_quality_checks
```

To see these results in the UI, start `dg dev` with the same `DAGSTER_HOME`.

### Change a threshold for one run

In run config, a check's name is the asset name and check name joined by an underscore. This command accepts up to 30 percent missing customer IDs:

```shell
dg launch --job orders_quality_checks --config-json '{"ops": {"orders_customer_id_not_null": {"config": {"max_null_fraction": 0.3}}}}'
```

## Step 6: Read the results

With the default thresholds, you should see these results:

| Check                  | Passing data           | Failing data                                                                       |
| ---------------------- | ---------------------- | ---------------------------------------------------------------------------------- |
| `customer_id_not_null` | Passed, 0 failing rows | Failed (`ERROR`), 1 failing row, `null_fraction` of 0.25                           |
| `order_id_unique`      | Passed, 0 failing rows | Failed (`ERROR`), 2 failing rows, both with order ID 1002                          |
| `expected_schema`      | Passed, no differences | Failed (`ERROR`), `quantity` is `floating` and should be `integer`                 |
| `minimum_row_count`    | Passed, 5 rows         | Failed (`WARN`), 4 rows with a minimum of 5                                        |
| `order_total_matches`  | Passed, 0 failing rows | Failed (`ERROR`), 1 failing row, order 1004 has a total of 25.0 and should be 30.0 |

The asset's **Checks** tab lists the latest result for each check. With the passing data, every check has a green icon:

![Checks tab for the orders asset with five passing checks](/images/guides/test/data-quality-checks/checks-passing.png)

With the failing data, `ERROR` failures have a red icon and the `WARN` failure has a yellow one. Select a check to see its metadata. Here, the sample row shows the recorded total next to the expected total:

![Checks tab for the orders asset with failed checks and a sample of the failing row](/images/guides/test/data-quality-checks/checks-failing.png)

When you investigate a failure:

1. Compare the failing count or measured value with the threshold in **Metadata**.
2. Use the sample rows to find the bad records in the source.
3. Follow the **Target materialization** link to see which materialization was checked.
4. Open **Execution history** to see whether the check has failed before. Numeric metadata is also plotted over time.

:::note A failed check doesn't fail the run by default

In this example, the run on failing data finishes with a status of **Success**, and `dg launch` exits with code 0, even though all five checks fail. Look at the check results, not only the run status. A run does fail if a check raises an exception or if a [blocking check](#choose-severity-and-blocking) fails with `ERROR` severity.

:::

## Choose severity and blocking

Severity describes how serious a failure is. Set it on <PyObject section="asset-checks" module="dagster" object="AssetCheckResult" />, where the default is `ERROR`. Blocking is a separate setting on the decorator, and it controls whether downstream assets in the same run can continue.

| Severity | `blocking=False` (default)                | `blocking=True`                                           |
| -------- | ----------------------------------------- | --------------------------------------------------------- |
| `WARN`   | Records a warning. Downstream assets run. | Records a warning. Downstream assets run.                 |
| `ERROR`  | Records an error. Downstream assets run.  | Records an error, skips downstream assets, fails the run. |

- Use `WARN` when someone should look at the data but it's still usable, such as a lower row count than usual.
- Use `ERROR` when the data is wrong, such as duplicate order IDs.
- Add `blocking=True` when using the bad data downstream is worse than leaving downstream assets out of date.

For a complete example that stops bad data from reaching a dashboard, see [Validating data before it reaches dashboards](/examples/best-practices/validate-data-before-dashboards).

## OSS and Dagster+ availability \{#oss-and-dagster-availability}

| Capability                                                                                                           | Dagster OSS | Dagster+ |
| -------------------------------------------------------------------------------------------------------------------- | ----------- | -------- |
| Define and run checks, attach metadata, set severity, block downstream assets                                        | Yes         | Yes      |
| View check results and history in the UI                                                                             | Yes         | Yes      |
| [Alert policies](/guides/observe/alerts/alert-policy-types) for check results, including `WARN` and `ERROR` failures | No          | Yes      |
| [Asset health status](/guides/observe/asset-health-status) that combines checks, freshness, and materializations     | No          | Yes      |

In Dagster OSS, you can send a notification from a [run status sensor](/guides/automate/sensors/run-status-sensors). A run failure sensor doesn't fire for a failed non-blocking check, because the run succeeds. It does fire when a blocking check fails with `ERROR` severity.

## Next steps

- Learn about multi-asset checks, check factories, and partitioned checks in [Testing assets with asset checks](/guides/test/asset-checks)
- Stop bad data before it reaches a report with [Validating data before it reaches dashboards](/examples/best-practices/validate-data-before-dashboards)
- If several assets need the same checks, package them for reuse by [creating a component](/guides/build/components/creating-new-components/creating-and-registering-a-component)
