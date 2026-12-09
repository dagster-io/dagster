---
title: Dagster & Fivetran (Pythonic)
sidebar_label: Fivetran (Pythonic)
sidebar_position: 2
description: Orchestrate Fivetran connectors syncs with upstream or downstream dependencies.
tags: [dagster-supported, etl]
source: https://github.com/dagster-io/dagster/tree/master/python_modules/libraries/dagster-fivetran
pypi: https://pypi.org/project/dagster-fivetran/
sidebar_custom_props:
  logo: images/integrations/fivetran.svg
partnerlink: https://www.fivetran.com/
---

:::note

If you are just getting started with the Fivetran integration, we recommend using the new [Fivetran component](/integrations/libraries/fivetran).

:::

This guide provides instructions for using Dagster with Fivetran using the `dagster-fivetran` library. Your Fivetran connector tables can be represented as assets in the Dagster asset graph, allowing you to track lineage and dependencies between Fivetran assets and data assets you are already modeling in Dagster.

The Fivetran integration offers two capabilities:

- **Observability** - You can view your Fivetran assets in the Dagster Asset Graph and track sync completions. A polling sensor detects externally-triggered Fivetran syncs and emits materialization events.
- **Orchestration** - You can use Dagster to trigger Fivetran syncs, either on a cron schedule or based on upstream dependencies. When Fivetran reschedules a sync due to quota limits, Dagster automatically handles the retry.

:::note

Your Fivetran connectors must have been synced at least once to be represented in Dagster.

:::

## What you'll learn

- How to represent Fivetran assets in the Dagster asset graph, including lineage to other Dagster assets.
- How to observe externally-triggered Fivetran syncs using a polling sensor.
- How to materialize Fivetran connector tables from Dagster.
- How to handle Fivetran quota-based rescheduling.
- How to customize asset definition metadata for these Fivetran assets.

## Prerequisites

- A [components-ready Dagster project](/guides/build/projects/moving-to-components/migrating-project)
- The `dagster` and `dagster-fivetran` libraries installed in your environment
- A Fivetran workspace
- A Fivetran API key and API secret. For more information, see [Getting Started](https://fivetran.com/docs/rest-api/getting-started) in the Fivetran REST API documentation.

## Set up your environment

To get started, you'll need to install the `dagster` and `dagster-fivetran` Python packages:

<PackageInstallInstructions packageName="dagster-fivetran" />

## Represent Fivetran assets in the asset graph

To load Fivetran assets into the Dagster asset graph, you must first construct a <PyObject section="libraries" integration="fivetran" module="dagster_fivetran" object="FivetranWorkspace" /> resource, which allows Dagster to communicate with your Fivetran workspace. You'll need to supply your account ID, API key and API secret. See [Getting Started](https://fivetran.com/docs/rest-api/getting-started) in the Fivetran REST API documentation for more information on how to create your API key and API secret.

Dagster can automatically load all connector tables from your Fivetran workspace as asset specs. Call the <PyObject section="libraries" integration="fivetran" module="dagster_fivetran" object="load_fivetran_asset_specs" /> function, which returns a list of <PyObject section="assets" module="dagster" object="AssetSpec" />s representing your Fivetran assets. Add these to a <PyObject section="definitions" module="dagster" object="Definitions" /> object in your project's defs file:

<CodeExample
  path="docs_snippets/docs_snippets/integrations/fivetran/pythonic/representing_fivetran_assets.py"
  title="my_project/defs/fivetran.py"
  language="python"
/>

## Observability

If your Fivetran connectors run on Fivetran's own scheduler, you can use a polling sensor to detect completed syncs and emit `AssetMaterialization` events into Dagster's event log. This allows you to view sync history and track freshness in the Dagster UI without Dagster triggering the syncs.

To set this up:

1. Load your Fivetran assets as asset specs.
2. Build a polling sensor using <PyObject section="libraries" integration="fivetran" module="dagster_fivetran" object="build_fivetran_polling_sensor" />.
3. Include both in your `Definitions`.

<CodeExample
  path="docs_snippets/docs_snippets/integrations/fivetran/pythonic/fivetran_observability.py"
  title="my_project/defs/fivetran.py"
  language="python"
/>

The sensor polls Fivetran for connector status updates on each tick. When it detects a completed sync, it emits `AssetMaterialization` events for the synced tables. If a connector is rescheduled due to quota limits, the sensor logs a warning and retries on the next tick.

If you use the polling sensor alongside Dagster-triggered syncs, the sensor will not emit duplicate events for syncs that Dagster already materialized. You can safely enable both the polling sensor and Dagster orchestration together.

By default, Dagster disables Fivetran's auto-schedule when it triggers a sync, which also turns off Fivetran's automatic retry of failed syncs. To keep Fivetran's schedule and retries active, set `disable_schedule_on_trigger=False`:

```python
fivetran_workspace = FivetranWorkspace(
    account_id=EnvVar("FIVETRAN_ACCOUNT_ID"),
    api_key=EnvVar("FIVETRAN_API_KEY"),
    api_secret=EnvVar("FIVETRAN_API_SECRET"),
    disable_schedule_on_trigger=False,
)
```

## Orchestration

If you want Dagster to trigger Fivetran syncs — either on a schedule or based on upstream dependencies — you can build materializable asset definitions and use Declarative Automation to manage them.

To set this up:

1. Build materializable asset definitions using <PyObject section="libraries" integration="fivetran" module="dagster_fivetran" object="build_fivetran_assets_definitions" />.
2. Apply automation conditions to trigger syncs based on upstream changes.
3. Build a polling sensor to track sync completions.

<CodeExample
  path="docs_snippets/docs_snippets/integrations/fivetran/pythonic/fivetran_orchestration.py"
  title="my_project/defs/fivetran.py"
  language="python"
/>

### Sync and materialize Fivetran assets

You can use Dagster to sync Fivetran connectors and materialize Fivetran connector tables. You can use the <PyObject section="libraries" integration="fivetran" module="dagster_fivetran" object="build_fivetran_assets_definitions" /> factory to create all assets definitions for your Fivetran workspace.

:::note

When syncing a Fivetran connector via Dagster, all Fivetran assets for this connector are materialized in Dagster.

:::

<CodeExample
  path="docs_snippets/docs_snippets/integrations/fivetran/pythonic/sync_and_materialize_fivetran_assets.py"
  title="my_project/defs/fivetran.py"
  language="python"
/>

### Customize the materialization of Fivetran assets

If you want to customize the sync of your connectors, you can use the <PyObject section="libraries" integration="fivetran" module="dagster_fivetran" object="fivetran_assets" /> decorator to do so. This allows you to execute custom code before and after the call to the Fivetran sync.

<CodeExample
  path="docs_snippets/docs_snippets/integrations/fivetran/pythonic/customize_fivetran_asset_defs.py"
  title="my_project/defs/fivetran.py"
  language="python"
/>

### Perform historical resyncs of Fivetran assets

In addition to incremental syncs, you can perform full historical resyncs of your Fivetran connector tables using the <PyObject section="libraries" integration="fivetran" module="dagster_fivetran" object="FivetranWorkspace" displayText="resync_and_poll()" /> method. This is useful when you need to backfill historical data or reload data after schema changes.

You can resync specific tables by providing `resync_parameters`, or resync all tables in a connector by omitting this parameter:

<CodeExample
  path="docs_snippets/docs_snippets/integrations/fivetran/pythonic/resync_fivetran_assets.py"
  title="my_project/defs/fivetran.py"
  language="python"
/>

To resync all tables in a connector, simply call `resync_and_poll()` without the `resync_parameters` argument:

<CodeExample
  startAfter="start_resync_all"
  endBefore="end_resync_all"
  path="docs_snippets/docs_snippets/integrations/fivetran/pythonic/resync_fivetran_assets.py"
  language="python"
/>

:::note

Historical resyncs can be time-consuming and resource-intensive operations. Be mindful of the cost implications when resyncing large datasets.

:::

### Handling Fivetran quota-based rescheduling

Fivetran may reschedule a connector sync when your account hits API quota limits. By default, when Dagster detects a rescheduled sync during polling, it raises a `RetryRequested` exception that retries the Dagster step after the rescheduled time passes. This ensures the run eventually completes.

If you prefer Dagster to continue polling in the same step rather than raising a retry, set `retry_on_reschedule=False` on the <PyObject section="libraries" integration="fivetran" module="dagster_fivetran" object="FivetranWorkspace" /> resource:

<CodeExample
  startAfter="start_retry_on_reschedule"
  endBefore="end_retry_on_reschedule"
  path="docs_snippets/docs_snippets/integrations/fivetran/pythonic/fivetran_retry_on_reschedule.py"
  language="python"
/>

### Keeping Fivetran's schedule active alongside Dagster

By default (`disable_schedule_on_trigger=True`), each time Dagster triggers a Fivetran sync, it sets the connector's schedule to "manual", so Dagster is the sole orchestrator. This has two costs:

- It removes the schedule you configured in Fivetran.
- Fivetran no longer automatically retries failed syncs, because it only retries scheduled connectors.

If you want to keep Fivetran's own schedule and retries active while also triggering extra syncs from Dagster, set `disable_schedule_on_trigger=False` on the <PyObject section="libraries" integration="fivetran" module="dagster_fivetran" object="FivetranWorkspace" /> resource:

```python
fivetran_workspace = FivetranWorkspace(
    account_id=EnvVar("FIVETRAN_ACCOUNT_ID"),
    api_key=EnvVar("FIVETRAN_API_KEY"),
    api_secret=EnvVar("FIVETRAN_API_SECRET"),
    disable_schedule_on_trigger=False,
)
```

When using this mode with the polling sensor enabled, the sensor automatically deduplicates materialization events to avoid double-counting syncs that were triggered by Dagster.

:::note

The default will change to `False` in a future release. Set `disable_schedule_on_trigger` explicitly to keep the current behavior and silence the deprecation warning.

:::

### Customize asset definition metadata for Fivetran assets

By default, Dagster will generate asset specs for each Fivetran asset and populate default metadata. You can further customize asset properties by passing an instance of the custom <PyObject section="libraries" integration="fivetran" module="dagster_fivetran" object="DagsterFivetranTranslator" /> to the <PyObject section="libraries" integration="fivetran" module="dagster_fivetran" object="load_fivetran_asset_specs" /> function.

<CodeExample
  path="docs_snippets/docs_snippets/integrations/fivetran/pythonic/customize_fivetran_translator_asset_spec.py"
  title="my_project/defs/fivetran.py"
  language="python"
/>

Note that `super()` is called in each of the overridden methods to generate the default asset spec. It is best practice to generate the default asset spec before customizing it.

You can pass an instance of the custom <PyObject section="libraries" integration="fivetran" module="dagster_fivetran" object="DagsterFivetranTranslator" /> to the <PyObject section="libraries" integration="fivetran" module="dagster_fivetran" object="fivetran_assets" /> decorator or the <PyObject section="libraries" integration="fivetran" module="dagster_fivetran" object="build_fivetran_assets_definitions" /> factory.

### Fetching column-level metadata for Fivetran assets

Dagster allows you to emit column-level metadata, like [column schema](/guides/build/assets/metadata-and-tags#standard-metadata-types) and [column lineage](/guides/build/assets/metadata-and-tags#column-lineage), as [materialization metadata](/guides/build/assets/metadata-and-tags#runtime-metadata).

With this metadata, you can view documentation in Dagster for all columns in your Fivetran connector tables.

To enable this feature, call <PyObject section="libraries" integration="fivetran" object="fivetran_event_iterator.FivetranEventIterator.fetch_column_metadata" module="dagster_fivetran" displayText="fetch_column_metadata()" /> on the <PyObject section="libraries" integration="fivetran" object="fivetran_event_iterator.FivetranEventIterator" module="dagster_fivetran" /> returned by the `sync_and_poll()` call on the <PyObject section="libraries" integration="fivetran" module="dagster_fivetran" object="FivetranWorkspace" /> resource.

<CodeExample
  path="docs_snippets/docs_snippets/integrations/fivetran/pythonic/fetch_column_metadata_fivetran_assets.py"
  title="my_project/defs/fivetran.py"
  language="python"
/>

### Load Fivetran assets for selected connectors

To select a subset of Fivetran connectors for which your Fivetran assets will be loaded, you can use the <PyObject section="libraries" integration="fivetran" module="dagster_fivetran" object="ConnectorSelectorFn" /> callback and define your selection conditions.

<CodeExample
  path="docs_snippets/docs_snippets/integrations/fivetran/pythonic/select_fivetran_connectors.py"
  title="my_project/defs/fivetran.py"
  language="python"
/>

### Load Fivetran assets using a snapshot

Fivetran assets can be loaded using the snapshot of a Fivetran workspace, which allows organizations with large amounts of Fivetran data to speed up their deployment process.

<CodeExample
  path="docs_snippets/docs_snippets/integrations/fivetran/pythonic/fivetran_workspace_snapshot.py"
  title="my_project/defs/fivetran.py"
  language="python"
/>

To capture the snapshot, the `dagster-fivetran snapshot` CLI can be used.

```bash
dagster-fivetran snapshot --python-module my_dagster_package --output-path snapshot.snap
```

### Creating Fivetran jobs and schedules

Once you have your Fivetran assets, you can define a job to materialize all of them.

<CodeExample
  path="docs_snippets/docs_snippets/integrations/fivetran/pythonic/create_fivetran_all_assets_job.py"
  title="my_project/defs/fivetran.py"
  language="python"
/>

You can also define a job for a selection of these assets, or for the assets of a single connector.

<CodeExample
  path="docs_snippets/docs_snippets/integrations/fivetran/pythonic/create_fivetran_selection_job.py"
  title="my_project/defs/fivetran.py"
  language="python"
/>

Finally, jobs created for your Fivetran assets can be scheduled.

<CodeExample
  startAfter="start_fivetran_schedule"
  endBefore="end_fivetran_schedule"
  path="docs_snippets/docs_snippets/integrations/fivetran/pythonic/schedule_fivetran_jobs.py"
  language="python"
/>

### Load Fivetran assets from multiple workspaces

Definitions from multiple Fivetran workspaces can be combined by instantiating multiple <PyObject section="libraries" integration="fivetran" module="dagster_fivetran" object="FivetranWorkspace" /> resources and merging their specs. This lets you view all your Fivetran assets in a single asset graph:

<CodeExample
  path="docs_snippets/docs_snippets/integrations/fivetran/pythonic/multiple_fivetran_workspaces.py"
  title="my_project/defs/fivetran.py"
  language="python"
/>

### Define upstream dependencies

By default, Dagster does not set upstream dependencies when generating asset specs for your Fivetran assets. You can set upstream dependencies on your Fivetran assets by passing an instance of the custom <PyObject section="libraries" integration="fivetran" module="dagster_fivetran" object="DagsterFivetranTranslator" /> to the <PyObject section="libraries" integration="fivetran" module="dagster_fivetran" object="load_fivetran_asset_specs" /> function.

<CodeExample
  startAfter="start_upstream_asset"
  endBefore="end_upstream_asset"
  path="docs_snippets/docs_snippets/integrations/fivetran/pythonic/define_upstream_dependencies.py"
/>

Note that `super()` is called in each of the overridden methods to generate the default asset spec. It is best practice to generate the default asset spec before customizing it.

You can pass an instance of the custom <PyObject section="libraries" integration="fivetran" module="dagster_fivetran" object="DagsterFivetranTranslator" /> to the <PyObject section="libraries" integration="fivetran" module="dagster_fivetran" object="fivetran_assets" /> decorator or the <PyObject section="libraries" integration="fivetran" module="dagster_fivetran" object="build_fivetran_assets_definitions" /> factory.

### Define downstream dependencies

Dagster allows you to define assets that are downstream of specific Fivetran tables using their asset keys. The asset key for a Fivetran table can be retrieved using the asset definitions created using the <PyObject section="libraries" integration="fivetran" module="dagster_fivetran" object="fivetran_assets" /> decorator. The below example defines `my_downstream_asset` as a downstream dependency of `my_fivetran_table`:

<CodeExample
  startAfter="start_downstream_asset"
  endBefore="end_downstream_asset"
  path="docs_snippets/docs_snippets/integrations/fivetran/pythonic/define_downstream_dependencies.py"
/>

In the downstream asset, you may want direct access to the contents of the Fivetran table. To do so, you can customize the code within your `@asset`-decorated function to load upstream data.

### About Fivetran

**Fivetran** ingests data from SaaS applications, databases, and servers. The data is stored and typically used for analytics.
