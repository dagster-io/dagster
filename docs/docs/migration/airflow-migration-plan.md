---
title: Plan an Airflow migration in 90 days
description: Inventory your Airflow DAGs, test one workflow, and verify its outputs before you switch schedules. Plan how to roll back if the checks fail.
sidebar_position: 410
---

Use this 90-day checklist to test a migration from Apache Airflow to Dagster with one representative directed acyclic graph (DAG). If you're also considering an Airflow 3 upgrade, use the same inputs and acceptance criteria to compare the two options.

## Days 1–30 · Inventory your DAGs

1. **Map the dependencies.** For each DAG, record the owner, schedule, time zone, inputs and downstream consumers. List Python and provider versions, custom operators, sensors, plugins and connections.
2. **Pick a representative DAG.** Start with the daily orders report if other workflows use the same sensor to detect an incoming file, the same provider to load it into the warehouse and the same custom operator to refresh a dashboard.
3. **Ask the owner what a good run looks like.** For example, finance needs yesterday’s orders by 8 a.m. Eastern, with one row per order ID and the correct amount in cents for each order.

## Days 31–60 · Test one workflow

Save a day’s input file and the output from the current DAG. Use the same file and processing date in an isolated test environment. Write to a separate schema and disable production notifications.

- **To keep your DAGs on Airflow**, test the upgrade to Airflow 3 in a separate deployment. Keep the original deployment available for rollback. Check that the DAG loads, the sensor detects the file and the provider can write to the test table.
- **To try Dagster**, follow the guide to [rewrite an Airflow DAG as Dagster assets](/migration/airflow-to-dagster/basic-migration). Model the orders table as an asset and test how the workflow starts when the file arrives.

What happens if the file arrives late? Delay it in the test environment and check whether the report catches up when the file arrives. Then rerun the same date and check for duplicate orders.

## Days 61–90 · Verify results and rehearse the cutover

1. **Compare individual orders.** Suppose one $40 order goes missing and another $40 order appears twice. The row count and revenue still match. Check for missing, extra and duplicate IDs. Compare amounts by ID and verify when the report was ready.
2. **Plan the handoff.** Name the person who can approve the switch. Pause the old schedule, let active runs finish and record the last verified date. Start the new schedule with the next date so only one workflow writes to production.
3. **Rehearse rollback.** If orders differ or the report misses its deadline, stop the new writer. Reconcile any partial writes before resuming the original workflow from the first unverified date.

By day 90, schedule the switch only if the outputs match, the report arrives on time and the team can roll back. If a check fails, give it an owner and a date to retest. Before switching a shared deployment, test every DAG that will move with it.
