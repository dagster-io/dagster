---
title: Schedule a daily report and handle late files
description: Manage scheduled workflows in Python with Dagster. Schedule a partitioned job, skip a run when a file is missing, and process late files with a sensor.
last_update:
  author: Alex Noonan
sidebar_custom_props:
  logo: images/examples/best-practices/Schedule.png
---

Dagster lets you manage scheduled workflows in Python code, with schedules for fixed times and sensors for events such as a file arriving. In this example, we'll explore three ways to run the same daily report when its input file might be late.

## Problem: Yesterday's file arrives after the report runs

Imagine your daily orders report runs at 06:00 Coordinated Universal Time (UTC), but yesterday's file arrives at 06:05. Should the run fail, skip the day, or wait for the file?

| Solution                                                                         | Best for                              | If the file is missing at 06:00                         |
| -------------------------------------------------------------------------------- | ------------------------------------- | ------------------------------------------------------- |
| [Partitioned schedule](#solution-1-require-the-file-with-a-partitioned-schedule) | A file is expected every day          | The run fails                                           |
| [Conditional schedule](#solution-2-skip-the-run-with-a-conditional-schedule)     | Some days have no file                | The day is skipped, with no run                         |
| [Sensor](#solution-3-wait-for-the-file-with-a-sensor)                            | Files can arrive late or out of order | A run starts when the file is detected, even days later |

All three solutions use the same asset and job. Define those first, then add the schedule or sensor that fits your data.

## Prerequisites

To follow this example, you'll need to [create a Dagster project](/guides/build/projects/creating-projects).

## Define the report

Create `src/<project_name>/defs/daily_orders.py`, where `<project_name>` is the package folder under `src/`. If your project name has hyphens, the folder uses underscores. Dagster loads the definitions in `defs/` automatically. The `daily_orders` asset counts one order ID per nonblank line in a text file, and the `report` job materializes it. Each [daily partition](/guides/build/partitions-and-backfills/partitioning-assets) represents one UTC day.

<CodeExample
  path="docs_projects/project_mini/src/project_mini/defs/schedule_daily_reports/daily_orders.py"
  startAfter="start_report"
  endBefore="end_report"
  title="src/<project_name>/defs/daily_orders.py"
/>

Because the asset uses the partition key to select the file, rerunning the February 3 partition a week later still reads the February 3 file.

## Solution 1: Require the file with a partitioned schedule

Use a [partitioned schedule](/guides/automate/schedules/constructing-schedules-for-partitioned-assets-and-jobs) when a missing file is a problem you want to know about. Append this schedule to `daily_orders.py`.

<CodeExample
  path="docs_projects/project_mini/src/project_mini/defs/schedule_daily_reports/daily_orders.py"
  startAfter="start_required"
  endBefore="end_required"
  title="src/<project_name>/defs/daily_orders.py"
/>

Dagster names the schedule `report_schedule`, after the `report` job. At 06:00 UTC on February 4, 2026, the schedule requests the latest complete partition, `2026-02-03`. The asset reads `orders-2026-02-03.txt`. If the file is missing, the read raises `FileNotFoundError` and the run fails.

## Solution 2: Skip the run with a conditional schedule

If a supplier sometimes has no orders to send, use [`@schedule`](/guides/automate/schedules/defining-schedules) to check for the file and skip that day's run. Append this schedule to `daily_orders.py`.

<CodeExample
  path="docs_projects/project_mini/src/project_mini/defs/schedule_daily_reports/daily_orders.py"
  startAfter="start_conditional"
  endBefore="end_conditional"
  title="src/<project_name>/defs/daily_orders.py"
/>

Each scheduled evaluation is called a tick. Using the scheduled time keeps the date correct even if the daemon evaluates the tick late. A skipped tick records the reason and creates no run. If the file arrives at 06:05, the next morning's tick will already be looking for a different file.

## Solution 3: Wait for the file with a sensor

To process files that arrive late or out of order, use a [sensor](/guides/automate/sensors). Append this one to `daily_orders.py`. It checks every completed day since the partition start date.

<CodeExample
  path="docs_projects/project_mini/src/project_mini/defs/schedule_daily_reports/daily_orders.py"
  startAfter="start_delivery"
  endBefore="end_delivery"
  title="src/<project_name>/defs/daily_orders.py"
/>

The partition key selects the day to process. The run key prevents this sensor from launching another run for the same day on every poll. The run key stays the same if a run fails or you replace a file with a corrected copy, so the sensor won't launch another run for that day. Rerun the partition manually, or configure [run retries](/deployment/execution/run-retries) for transient failures.

On every tick, this sensor checks each date and requests every delivered day again, which is fine for a small folder. For a large archive, read new delivery events and track your position with a sensor cursor. Have the producer publish each file under its final name only after it finishes writing. This example keeps order files next to the code so you can run it locally. In a deployment, point `folder` at a shared filesystem or volume that the producer, the sensor, and the job can all access. Object storage such as Amazon S3 needs different code to find and read the files.

## Run the sensor locally

In your project's root directory, create a sample delivery next to `daily_orders.py`, replacing `<project_name>` with your package folder. The code looks for order files in the same folder.

```bash
printf 'A101\nA102\n' > "src/<project_name>/defs/orders-2026-02-03.txt"
```

Start the local webserver and daemon.

```bash
dg dev
```

1. Open the URL printed in your terminal. Under **Automation**, turn on only `on_delivery`. If you added `report_schedule` or `if_ready`, leave them off because each can independently request a run for the same day.
2. After the sensor evaluates, open the run for `2026-02-03`. Check that the `orders` metadata on the `daily_orders` materialization is **2**.
3. Leave the file in place for another evaluation. Confirm that the sensor hasn't launched another run.

## Correct a report or backfill several dates

Add a third order ID on its own line and save the file. Open the asset's partitions, select only `2026-02-03`, and materialize it again. The new count should be **3**. To [backfill several dates](/guides/build/partitions-and-backfills/backfilling-data), select the partitions whose files are ready.

To switch to a fixed time, turn off the sensor and enable one schedule. Check its next tick before leaving the daemon running.

The [companion project](https://github.com/PrefectHQ/examples/tree/0129be05f214a4e0af2871b6f0663213be41aee1/stacks/scheduled-workflows) lets you run the same late delivery, correction, and two-day backfill in Dagster and Prefect.
