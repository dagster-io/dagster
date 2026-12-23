---
title: 'Automate'
description: Learn how to automate your Dagster data pipelines.
sidebar_class_name: hidden
sidebar_position: 10
canonicalUrl: '/guides/automate'
slug: '/guides/automate'
---

Automation is key to building reliable, efficient data pipelines. Dagster offers several ways to automate pipeline execution to fit a variety of needs.

Consider these factors when selecting an automation method:

- **Pipeline structure**: Are you working primarily with [assets](/guides/build/assets), [ops](/guides/build/ops), or a mix?
- **Timing requirements**: Do you need regular updates or event-driven processing?
- **Data characteristics**: Is your data partitioned? Do you need to update historical data?
- **System integration**: Do you need to react to external events or systems?

## Automation methods

| Method                                                            | Description                                                                                                                  | Best for                                                                                                                        | Works with                       |
| ----------------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------- | -------------------------------- |
| [Schedules](/guides/automate/schedules)                           | Run a [selection of assets](/guides/build/assets/asset-selection-syntax) at specified times with a cron expression           | Regular, time-based job runs and basic time-based automation                                                                    | Assets, Ops, Graphs              |
| [Declarative automation](/guides/automate/declarative-automation) | A framework that allows you to set automation conditions on assets, asset checks, and asset jobs                             | Asset-centric, condition-based updates.                                                                                         | Assets, Asset checks, Asset jobs |
| [Sensors](/guides/automate/sensors)                               | Trigger runs based on events or conditions that you define, like the arrival of a new file or a change to an external system | Event-driven automation                                                                                                         | Assets, Ops, Graphs              |
| [Asset sensors](/guides/automate/asset-sensors)                   | Trigger jobs when specific assets are materialized.                                                                          | Triggering a side effect in response to an asset materialization (e.g. sending a notification, or launching a job imperatively) | Assets only                      |
| [GraphQL triggers](/api/graphql)                                  | Trigger materializations and jobs from the GraphQL endpoint                                                                  | Event triggers from external systems                                                                                            | Assets, Ops, Jobs                |

To try schedules and sensors on the same partitioned job, see [Schedule a daily report and handle late files](/examples/best-practices/schedule-daily-reports).
