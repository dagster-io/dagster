---
title: Backfilling data
description: Backfilling is the process of running partitions for assets that either don't exist or updating existing records. Dagster supports data backfills for each partition or subsets of partitions.
sidebar_position: 300
---

Backfilling is the process of running partitions for assets that either don't exist or updating existing records. Dagster supports backfills for each partition or a subset of partitions.

After defining a [partition](/guides/build/partitions-and-backfills/partitioning-assets), you can launch a backfill that will submit runs to fill in multiple partitions at the same time.

Backfills are common when setting up a pipeline for the first time. The assets you want to materialize might have historical data that needs to be materialized to get the assets up to date. Another common reason to run a backfill is when you've changed the logic for an asset and need to update historical data with the new logic.

## Launching backfills for partitioned assets

To launch backfills for a partitioned asset, click the **Materialize** button on either the **Asset details** or the **Global asset lineage** page. The backfill modal will display.

Backfills can also be launched for a selection of partitioned assets as long as the most upstream assets share the same partitioning. For example: All partitions use a `DailyPartitionsDefinition`.

![Backfills launch modal](/images/guides/build/partitions-and-backfills/asset-backfill-partition-selection-modal.png)

:::note

The "Launch as..." toggle shown in the screenshot above (for choosing between single run and multiple runs) was removed from the UI in Dagster 1.5. Single-run backfills are now configured in code using `backfill_policy`. See [Launching single-run backfills using backfill policies](#launching-single-run-backfills-using-backfill-policies) below.

:::

To observe the progress of an asset backfill, navigate to the **Runs details** page for the run. This page can be accessed by clicking **Runs tab**, then clicking the ID of the run. To see all runs, including runs launched by a backfill, check the **Show runs within backfills** box:

![Asset backfill details page](/images/guides/build/partitions-and-backfills/asset-backfill-details-page.png)

## Launching single-run backfills using backfill policies


By default, if you launch a backfill that covers `N` partitions, Dagster will launch `N` separate runs, one for each partition. This approach can help avoid overwhelming Dagster or resources with large amounts of data. However, if you're using a parallel-processing engine like Spark and Snowflake, you often don't need Dagster to help with parallelism, so splitting up the backfill into multiple runs just adds extra overhead.

Dagster supports backfills that execute as a single run that covers a range of partitions, such as executing a backfill as a single Snowflake query. After the run completes, Dagster will track that all the partitions have been filled.

:::note

Single-run backfills only work if they are launched from the asset graph or
asset page, or if the assets are part of an asset job that shares the same
backfill policy across all included assets.

:::

To get this behavior, you need to:

- **Set the asset's `backfill_policy` (<PyObject section="partitions" module="dagster" object="BackfillPolicy" />)** to `single_run`
- **Write code that operates on a range of partitions** instead of just single partitions. This means that, if your code uses the `partition_key` context property, you'll need to update it to use one of the following properties instead:

  - [`partition_time_window`](/api/dagster/execution#dagster.OpExecutionContext.partition_time_window)
  - [`partition_key_range`](/api/dagster/execution#dagster.OpExecutionContext.partition_key_range)
  - [`partition_keys`](/api/dagster/execution#dagster.OpExecutionContext.partition_keys)

  Which property to use depends on whether it's most convenient for you to operate on start/end datetime objects, start/end partition keys, or a list of partition keys.

<CodeExample path="docs_snippets/docs_snippets/guides/build/partitions_backfills/backfills/single_run_backfill_asset.py" startAfter="start_marker" endBefore="end_marker" title="src/<project_name>/defs/assets.py" />

### Check which events belong to a backfill

For daily UTC partitions, selecting January 1 and January 2 together gives one time window from midnight on January 1 up to, but excluding, midnight on January 3. Use the same bounds for reading and replacing rows so that rerunning the backfill leaves adjacent partitions untouched.

```python
from datetime import datetime, timezone

import dagster as dg


def midnight(day):
    return datetime(2024, 1, day, tzinfo=timezone.utc)


def count_events(events, start, end):
    return sum(start <= event < end for event in events)


@dg.asset(
    partitions_def=dg.DailyPartitionsDefinition(start_date="2024-01-01"),
    backfill_policy=dg.BackfillPolicy.single_run(),
)
def event_count(context: dg.AssetExecutionContext) -> None:
    window = context.partition_time_window
    events = [
        datetime(2023, 12, 31, tzinfo=timezone.utc),
        midnight(1),
        midnight(2),
        midnight(3),
    ]
    context.add_output_metadata(
        {
            "window_start": window.start.isoformat(),
            "window_end": window.end.isoformat(),
            "event_count": count_events(events, window.start, window.end),
        }
    )


def test_backfill_window():
    result = dg.materialize(
        [event_count],
        tags={
            "dagster/asset_partition_range_start": "2024-01-01",
            "dagster/asset_partition_range_end": "2024-01-02",
        },
    )
    metadata = result.asset_materializations_for_node("event_count")[0].metadata
    assert metadata["window_start"].value == midnight(1).isoformat()
    assert metadata["window_end"].value == midnight(3).isoformat()
    assert metadata["event_count"].value == 2
```

The `-> None` annotation tells Dagster to skip output storage. This matters because the default filesystem I/O manager can’t store one output for multiple partitions. The metadata records one count for the selected range. To write separate results for each day, group the matching events by day before writing them.
