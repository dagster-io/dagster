---
description: Use run config to vary run behavior based on its scheduled launch time.
sidebar_position: 200
title: Configuring behavior based on scheduled run time
---

This example demonstrates how to use run config to vary the behavior of a run based on its scheduled launch time.

<CodeExample
  path="docs_snippets/docs_snippets/guides/automate/schedules/schedules.py"
  startAfter="start_run_config_schedule"
  endBefore="end_run_config_schedule"
  title="src/<project_name>/defs/assets.py"
/>

## Skip a tick during source maintenance

Suppose a source database is unavailable every Sunday from 02:00 to 04:00 UTC. Return a `SkipReason` for ticks in that interval so that the schedule history explains why no run launched.

```python
import dagster as dg


@dg.asset
def source_rows():
    return [1, 2]

refresh = dg.define_asset_job("refresh", selection=[source_rows])


@dg.schedule(job=refresh, cron_schedule="0 * * * *", execution_timezone="UTC")
def hourly_refresh(context: dg.ScheduleEvaluationContext):
    tick = context.scheduled_execution_time
    if tick.weekday() == 6 and 2 <= tick.hour < 4:
        return dg.SkipReason("Source database maintenance")
    return dg.RunRequest()

defs = dg.Definitions(assets=[source_rows], jobs=[refresh], schedules=[hourly_refresh])
```

The 02:00 and 03:00 ticks skip. The 04:00 tick requests a run. This checks the scheduled time even if evaluation happens later. It doesn't stop an existing run or prevent a manual launch during maintenance.

## APIs in this example

- <PyObject section="assets" module="dagster" object="asset" decorator />
- <PyObject section="execution" module="dagster" object="AssetExecutionContext" />
- <PyObject section="schedules-sensors" object="ScheduleEvaluationContext" />
- <PyObject section="schedules-sensors" module="dagster" object="RunRequest" />
