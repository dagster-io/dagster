---
title: Oozie, AutoSys, and Control-M to Dagster
sidebar_label: Batch schedulers to Dagster
description: Map Oozie, AutoSys, and Control-M batch jobs to Dagster assets, schedules, and sensors, then pilot one workflow and verify it before cutover.
last_update:
  author: Alex Noonan
sidebar_position: 500
---

This guide covers moving batch jobs from Apache Oozie, AutoSys, or Control-M to Dagster. Start with one workflow: map its triggers and dependencies, run it next to the legacy scheduler, compare the outputs, and then cut over.

The mappings here are a manual migration pattern, not an automated converter. Calendar rules, custom operators, and dependencies on other systems need review by someone who knows the original job.

## Choose what each job becomes

| The legacy job                                       | In Dagster                                                                                                                                              |
| ---------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Produces a table, file, or report                    | An [asset](/guides/build/assets)                                                                                                                        |
| Runs once per business date                          | A [daily partition](/guides/build/partitions-and-backfills/partitioning-assets) on that asset                                                           |
| Waits for another job in the same workflow           | `deps` between assets                                                                                                                                   |
| Starts at a set time                                 | A [schedule](/guides/automate/schedules) that targets a job                                                                                             |
| Starts when a file or an external signal arrives     | A [sensor](/guides/automate/sensors)                                                                                                                    |
| Groups work that starts together                     | An asset job                                                                                                                                            |
| Runs an existing script or a program on another host | An asset that calls it with `subprocess`, as in [Python to Dagster](/migration/python-to-dagster), or [Dagster Pipes](/integrations/external-pipelines) |
| Limits how many jobs use a shared resource           | A [concurrency pool](/guides/operate/managing-concurrency/concurrency-pools)                                                                            |

You don't need to rewrite the job's logic for the pilot. Wrap the existing script first and change the code later.

## Example: a daily batch job

This example loads a daily order file and then totals that day's orders. It was tested with Dagster 1.13.35.

### Partitions and helpers

The setup code defines the daily partitions, the legacy calendar's excluded dates, and helpers for the order files and a local SQLite database.

<CodeExample
  path="docs_projects/project_mini/src/project_mini/defs/migrating_to_dagster/batch_scheduler_migration.py"
  language="python"
  startAfter="start_setup"
  endBefore="end_setup"
  title="src/batch_pilot/defs/batch_scheduler_migration.py"
/>

### Assets and dependencies

Each asset is partitioned by date. Because `batch_order_totals` declares `deps=[batch_orders]`, it runs only after the load for the same run succeeds.

<CodeExample
  path="docs_projects/project_mini/src/project_mini/defs/migrating_to_dagster/batch_scheduler_migration.py"
  language="python"
  startAfter="start_assets"
  endBefore="end_assets"
  title="src/batch_pilot/defs/batch_scheduler_migration.py"
/>

Each asset deletes and reinserts its date in one transaction. Dagster tracks which partitions ran, but your code decides whether running a date twice is safe. If the legacy job appends, change it to replace the date's data before you test reruns.

### Schedule or sensor

The schedule replaces a time trigger, and the sensor replaces a file trigger. Turn on only one of them for this job, or each date can run twice.

<CodeExample
  path="docs_projects/project_mini/src/project_mini/defs/migrating_to_dagster/batch_scheduler_migration.py"
  language="python"
  startAfter="start_automation"
  endBefore="end_automation"
  title="src/batch_pilot/defs/batch_scheduler_migration.py"
/>

The schedule passes the batch date explicitly: the 02:00 run on January 6 processes January 5. Check which date your legacy scheduler passes to the script, because an off-by-one date is easy to miss in a side-by-side run.

The schedule starts at 02:00 whether or not the file has arrived, and a missing file fails the run. If the arrival time varies, use the sensor, or add a <PyObject section="ops" module="dagster" object="RetryPolicy" /> to `batch_orders` that covers the usual delay.

The sensor waits for a `.done` file that the upstream system writes after the order file is complete. Without a flag like this, the sensor can pick up a file that is still being written. It uses the date as its `run_key`, so it requests one run per date and doesn't run again if the file changes. If a file was incomplete or a corrected one arrives later, rerun that date yourself.

Both check the same calendar, so an excluded date is skipped whichever one you use.

### Run it and rerun one date

1. Create a project:

   ```shell
   uvx create-dagster@latest project batch-pilot --uv-sync
   cd batch-pilot
   ```

2. Create `src/batch_pilot/defs/batch_scheduler_migration.py` and paste in the code from these sections, in this order: **Partitions and helpers**, **Assets and dependencies**, and **Schedule or sensor**. Each block uses names from the ones before it.

3. Add an order file for January 5:

   ```shell
   export BATCH_DIR=/tmp/batch_migration
   mkdir -p $BATCH_DIR/landing
   printf 'order_id,amount\n1,10.00\n2,20.00\n' > $BATCH_DIR/landing/orders_2026-01-05.csv
   ```

4. Run that date:

   ```shell
   uv run dg launch --job batch_orders_job --partition 2026-01-05
   ```

5. Check the output:

   ```shell
   uv run python -c "import os, sqlite3; print(sqlite3.connect(os.environ['BATCH_DIR'] + '/warehouse.db').execute('SELECT * FROM order_totals').fetchall())"
   ```

   ```
   [('2026-01-05', 2, 30.0)]
   ```

6. Repeat steps 4 and 5. The result is still one row with 2 orders and a total of 30.0.

7. Add a late order, then repeat steps 4 and 5 again:

   ```shell
   printf '3,30.00\n' >> $BATCH_DIR/landing/orders_2026-01-05.csv
   ```

   The row for January 5 is now `('2026-01-05', 3, 60.0)`. Other dates don't change.

These steps launch each run directly, so they don't need a `.done` file. To rerun a range of dates, use a [backfill](/guides/build/partitions-and-backfills/backfilling-data).

### Try the sensor

The sensor requests a run for a date only if all of these are true:

- The date is one of the last 7 completed days in New York time. January 5 is too old, so this section uses a recent date.
- The date has a `.done` file.
- The date isn't in `NON_PROCESSING_DATES`.

Use the same terminal as before, or set `BATCH_DIR` again first. The sensor and the commands below both need it.

1. Pick yesterday's date in New York. If it's in `NON_PROCESSING_DATES`, use the day before. Add an order file and its `.done` file, replacing `YYYY-MM-DD` with that date:

   ```shell
   export BATCH_DATE=YYYY-MM-DD
   mkdir -p $BATCH_DIR/landing
   printf 'order_id,amount\n1,10.00\n' > $BATCH_DIR/landing/orders_$BATCH_DATE.csv
   touch $BATCH_DIR/landing/orders_$BATCH_DATE.done
   ```

2. Start Dagster:

   ```shell
   uv run dg dev
   ```

3. Open `http://localhost:3000`, go to **Automation**, and turn on `batch_orders_file_sensor`. Within about a minute, it requests one run for that date, plus one for any other recent date that has a `.done` file and that it hasn't already requested.

## Oozie

Apache Oozie [retired in February 2025](https://attic.apache.org/projects/oozie.html). This section uses the 5.2.1 documentation.

| Oozie                                                                                                                                                       | Dagster                                                                                        |
| ----------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------------- |
| [Workflow](https://oozie.apache.org/docs/5.2.1/WorkflowFunctionalSpec.html): a graph of action nodes with `ok` and `error` transitions                      | Assets connected with `deps`, selected by a job. Rebuild custom `error` paths separately       |
| `fork` and `join`                                                                                                                                           | Two assets with the same upstream, and one asset that depends on both                          |
| [Coordinator](https://oozie.apache.org/docs/5.2.1/CoordinatorFunctionalSpec.html) `frequency`, `start`, and `timezone`                                      | A schedule's `cron_schedule` and `execution_timezone`, plus the partition `start_date`         |
| Nominal time                                                                                                                                                | The partition key                                                                              |
| `input-events` on a dataset. Without a `done-flag`, Oozie [waits for a `_SUCCESS` file](https://oozie.apache.org/docs/5.2.1/CoordinatorFunctionalSpec.html) | `deps` if Dagster produces the dataset. Otherwise, a sensor that checks for the same flag file |
| `concurrency`, which defaults to 1                                                                                                                          | A concurrency pool                                                                             |
| [Coordinator rerun](https://oozie.apache.org/docs/5.2.1/DG_CoordinatorRerun.html) with `-date` or `-action`                                                 | Launch the partition again, or backfill a range                                                |

**Rerun behavior.** A coordinator rerun [deletes the output-event directories](https://oozie.apache.org/docs/5.2.1/DG_CoordinatorRerun.html) first unless `nocleanup` is set. Dagster doesn't delete outputs for you, so put that cleanup in the asset.

**Backlogs.** A coordinator works through its backlog oldest first by default, and `LAST_ONLY` skips older actions. Turning on a Dagster schedule doesn't run past dates. Launch a backfill for the ones you need.

### Oozie pilot checklist

- [ ] Choose one coordinator with a daily frequency and few input datasets.
- [ ] Save the workflow XML, coordinator XML, and job properties, including resolved values.
- [ ] List every dataset's `uri-template`, `done-flag`, and offset, such as `coord:current(-1)`.
- [ ] Convert the start time and frequency to a cron expression in the correct time zone, and check a daylight saving change.
- [ ] Note the `timeout`, `concurrency`, and `execution` settings that the job relies on.
- [ ] Find outputs that depend on rerun cleanup, and make the asset replace them.
- [ ] Review decision nodes, sub-workflows, and custom actions by hand.

## AutoSys

| AutoSys                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      | Dagster                                                                                  |
| -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ---------------------------------------------------------------------------------------- |
| [`insert_job`](https://techdocs.broadcom.com/us/en/ca-enterprise-software/intelligent-automation/autosys-workload-automation/12-0-01/reference/ae-job-information-language/jil-job-definitions/insert-job-subcommand-add-a-job-to-the-database.html) with a command job                                                                                                                                                                                                                                                                      | An asset that runs the command                                                           |
| Box job                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      | An asset job, with an asset group for display                                            |
| [`date_conditions`](https://techdocs.broadcom.com/us/en/ca-enterprise-software/intelligent-automation/autosys-workload-automation/12-0-01/reference/ae-job-information-language/jil-job-definitions/date-conditions-attribute-base-job-start-on-date-and-time-attribute-values.html), `days_of_week`, and `start_times`                                                                                                                                                                                                                      | A schedule's `cron_schedule`                                                             |
| `timezone`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                   | `execution_timezone`                                                                     |
| [`run_calendar`](https://techdocs.broadcom.com/us/en/ca-enterprise-software/intelligent-automation/autosys-workload-automation/12-0-01/reference/ae-job-information-language/jil-job-definitions/run-calendar-attribute-identify-a-custom-calendar.html) and [`exclude_calendar`](https://techdocs.broadcom.com/us/en/ca-enterprise-software/intelligent-automation/autosys-workload-automation/12-0-01/reference/ae-job-information-language/jil-job-definitions/exclude-calendar-attribute-define-days-to-exclude-a-job-from-running.html) | A date check in the schedule that returns `SkipReason`                                   |
| [`condition: success(job)`](https://techdocs.broadcom.com/us/en/ca-enterprise-software/intelligent-automation/autosys-workload-automation/12-0-01/reference/ae-job-information-language/jil-job-definitions/condition-attribute-define-starting-conditions-for-a-job.html)                                                                                                                                                                                                                                                                   | `deps` in the same job, or an [asset sensor](/guides/automate/asset-sensors) across jobs |
| File watcher job                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                             | A sensor                                                                                 |
| [`n_retrys`](https://techdocs.broadcom.com/us/en/ca-enterprise-software/intelligent-automation/autosys-workload-automation/12-0-01/reference/ae-job-information-language/jil-job-definitions/n-retrys-attribute-define-the-number-of-times-to-restart-a-job-after-a-failure.html)                                                                                                                                                                                                                                                            | A <PyObject section="ops" module="dagster" object="RetryPolicy" /> on the asset          |
| [`FORCE_STARTJOB`](https://techdocs.broadcom.com/us/en/ca-enterprise-software/intelligent-automation/autosys-workload-automation/12-1/reference/ae-commands/control-workload/sendevent-command-start-jobs.html)                                                                                                                                                                                                                                                                                                                              | Launch the partition manually                                                            |

**Dependencies aren't tied to a date by default.** Without a look-back value, `success(job)` [accepts a successful run from any time](https://techdocs.broadcom.com/us/en/ca-enterprise-software/intelligent-automation/autosys-workload-automation/12-0-01/reference/ae-job-information-language/jil-job-definitions/condition-attribute-define-starting-conditions-for-a-job.html), so yesterday's success can satisfy today's condition. Asset `deps` inside one partitioned run always refer to the same run. Before you map a condition, find out whether the job relies on the older behavior.

**Hold and ice differ.** Jobs downstream of an `ON_HOLD` job don't run, but jobs downstream of an `ON_ICE` job [do](https://techdocs.broadcom.com/us/en/ca-enterprise-software/intelligent-automation/autosys-workload-automation/12-1-01/reference/ae-commands/control-workload/sendevent-command-change-the-executable-status-of-a-job.html). Dagster has no direct equivalent to either status. List the jobs that are on ice today and decide whether they belong in the migration at all.

### AutoSys pilot checklist

- [ ] Choose one box with a daily start time and few conditions on jobs outside the box.
- [ ] Export the JIL for the box and its jobs, along with the calendars it uses.
- [ ] List every `condition`, including look-back values, exit codes, global variables, and cross-instance jobs.
- [ ] Replace conditions on jobs that aren't moving yet with a sensor on a file or table those jobs write.
- [ ] Test the calendar logic against known run days, skipped days, and holidays.
- [ ] Record how the command gets its batch date, and pass the partition key instead.
- [ ] Review `box_success`, `box_failure`, and custom exit codes by hand.

## Control-M

This section uses the Control-M 9.0.21 documentation. Newer releases may differ.

| Control-M                                                                                                                                                                                                 | Dagster                                                              |
| --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | -------------------------------------------------------------------- |
| [OS job](https://documents.bmc.com/supportu/9.0.21/en-US/Documentation/OS_Job_parameters.htm) that runs a script or command                                                                               | An asset that runs the script or command                             |
| Folder or SMART folder                                                                                                                                                                                    | An asset job, with an asset group for display                        |
| [Scheduling](https://documents.bmc.com/supportu/9.0.21/en-US/Documentation/Job_scheduling.htm) times and time zone                                                                                        | A schedule's `cron_schedule` and `execution_timezone`                |
| [Regular, periodic, and rule-based calendars](https://documents.bmc.com/supportu/9.0.21/en-US/Documentation/Calendars.htm)                                                                                | A date check in the schedule that returns `SkipReason`               |
| [Events](https://documents.bmc.com/supportu/9.0.21/en-US/Documentation/Events.htm), previously called conditions                                                                                          | `deps` in the same job, or a sensor for work outside Dagster         |
| [`%%ODATE` and `%%$ODATE`](https://documents.bmc.com/supportu/9.0.21/en-US/Documentation/Variables.htm)                                                                                                   | The partition key, formatted to match what the script expects        |
| [Resource pools](https://documents.bmc.com/supportu/9.0.21/en-US/Documentation/Resource_Pools.htm) and [lock resources](https://documents.bmc.com/supportu/9.0.21/en-US/Documentation/Lock_Resources.htm) | A concurrency pool. Use a limit of 1 for an exclusive lock           |
| [File Watcher job](https://documents.bmc.com/supportu/9.0.21/en-US/Documentation/Job_types.htm)                                                                                                           | A sensor                                                             |
| [Rerun Job action](https://documents.bmc.com/supportu/9.0.21/en-US/Documentation/Job_actions.htm)                                                                                                         | A `RetryPolicy` for automatic retries, or launch the partition again |

**The run date may not be the calendar date.** The Control-M/Server date [changes when the New Day procedure runs](https://documents.bmc.com/supportu/9.0.21/en-US/Documentation/Variables.htm). If New Day is at 07:00, a job at 06:00 still belongs to the previous date. Compute the partition key in the schedule to match. `%%ODATE` is formatted as `YYMMDD` and `%%$ODATE` as `YYYYMMDD`, while a daily partition key defaults to `YYYY-MM-DD`.

**Events carry a date.** An event can refer to the current run date, the previous run date, any date, or no date. `deps` covers the current date. For the previous date, use a [partition mapping](/guides/build/partitions-and-backfills/defining-dependencies-between-partitioned-assets).

### Control-M pilot checklist

- [ ] Choose one folder with a daily run and few events from other folders.
- [ ] Export the folder definition and the calendars it uses.
- [ ] Record the New Day time and compare it with each job's start time.
- [ ] List every event the folder waits for, adds, or deletes, with its run date setting.
- [ ] Check confirmation calendars and exception policies against known run days and holidays.
- [ ] Find jobs that wait for user confirmation, and agree on a replacement for that step.
- [ ] Review On-Do actions, cyclic jobs, and Keep Active settings by hand.

## Migrate in phases

### Step 1: Inventory

- [ ] Record each job's owner, command, trigger, calendar, upstream jobs, downstream consumers, and outputs.
- [ ] Mark jobs that no longer run or whose output nobody uses. Don't migrate them.
- [ ] Mark custom operators, calendar exceptions, and cross-system dependencies for manual review.

### Step 2: Pilot one workflow

- [ ] Pick a workflow with a clear owner, a daily run, and an output you can compare.
- [ ] Build the assets with the existing scripts, and leave the schedule and sensor off.
- [ ] Run one past date, then run it again and confirm that the output doesn't change.

### Step 3: Run side by side

- [ ] Send Dagster's output to a separate location so the two systems can't overwrite each other.
- [ ] Turn off emails, file transfers, and other external side effects in the Dagster copy.
- [ ] Run both through a full business cycle, including a month end or holiday if the calendar has special rules.

### Step 4: Compare outputs

- [ ] Compare row counts, key totals, and a sample of records for each date.
- [ ] Compare which dates ran and which were skipped, not only the data.
- [ ] Turn the comparisons you want to keep into [asset checks](/guides/test/asset-checks).

### Step 5: Cut over

- [ ] Agree on the last date that the legacy scheduler owns and the first date that Dagster owns.
- [ ] Disable the legacy trigger, point Dagster at the production output, and turn on the schedule or sensor.
- [ ] Keep the legacy definition disabled but available until the rollback period ends.
- [ ] Remove the temporary sensors as the jobs they watch move to Dagster.
