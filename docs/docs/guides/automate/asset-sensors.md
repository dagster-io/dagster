---
description: Asset sensors in Dagster provide a powerful mechanism for monitoring asset materializations and triggering downstream computations or notifications based on those events.
sidebar_position: 40
title: Asset sensors
---

Asset sensors in Dagster allow you to monitor asset materializations and trigger downstream computations or notifications (e.g. launch a job imperatively or send a Slack message) based on those events.

This guide covers the most common use cases for asset sensors, such as defining cross-job and cross-code location dependencies.

:::info Asset sensors vs declarative automation

For situations where you are automating execution of assets only, we recommend using [declarative automation](/guides/automate/declarative-automation) instead. Declarative automation also allows you to define cross-code location dependencies.

:::

## Triggering code after an asset materializes

Two mechanisms let you run code after an asset materializes:

| Mechanism                                                                     | When to use                                                                                                                                                                                       |
| ----------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| <PyObject section="hooks" module="dagster" object="success_hook" decorator /> | Lightweight side effects (notifications, metrics emission) tied directly to the producing op or asset. The hook fires automatically once the materialization succeeds.                            |
| Asset sensor                                                                  | Any case requiring conditional logic, multi-asset coordination, cross-job triggering, or behavior that depends on the run/materialization metadata. Sensors give you the full evaluation context. |

For success hook usage, see [Op hooks](/guides/build/ops/op-hooks). The remainder of this guide covers asset sensors.

## Getting started

To get started, you can use the <PyObject module="dagster" section="schedules-sensors" object="asset_sensor" decorator /> decorator to create an asset sensor where the decorated function is used as the asset sensor's evaluation function.

Asset sensors monitor an asset for new materialization events and target a job when a new materialization occurs. See [Jobs](/guides/build/jobs).

Typically, asset sensors return a <PyObject module="dagster" section="schedules-sensors" object="RunRequest" /> when a new job is to be triggered. However, they may provide a <PyObject module="dagster" section="schedules-sensors" object="SkipReason" /> if the asset materialization doesn't trigger a job.

For example, you may wish to monitor an asset that's materialized daily, but don't want to trigger jobs on holidays.

## Cross-job and cross-code location dependencies

Asset sensors enable dependencies across different jobs and different code locations. This flexibility allows for modular and decoupled workflows.

```mermaid
%%{
  init: {
    'theme': 'base',
    'themeVariables': {
      'primaryColor': '#4F43DD',
      'primaryTextColor': '#FFFFFF',
      'primaryBorderColor': '#231F1B',
      'lineColor': '#DEDDFF',
      'secondaryColor': '#BDBAB7',
      'tertiaryColor': '#FFFFFF'
    }
  }
}%%

graph LR;

AssetToWatch(AssetToWatch) --> AssetSensor(AssetSensor);
AssetSensor--> Job(Job);
Job --> Asset1(Asset1);
Job --> Asset2(Asset1);

subgraph CodeLocationA
    AssetToWatch
end

subgraph CodeLocationB
    AssetSensor
    Job
    Asset1
    Asset2
end
```

This is an example of an asset sensor that triggers a job when an asset is materialized. The `daily_sales_data` asset is in the same code location as the job and other asset for this example, but the same pattern can be applied to assets in different code locations.

<CodeExample
  path="docs_snippets/docs_snippets/guides/automate/simple-asset-sensor-example.py"
  language="python"
  title="src/<project_name>/defs/assets.py"
/>

## Customizing the evaluation function of an asset sensor

You can customize the evaluation function of an asset sensor to include specific logic for deciding when to trigger a run. This allows for fine-grained control over the conditions under which downstream jobs are executed.

```mermaid
stateDiagram-v2
    direction LR

    classDef userDefined fill: lightblue

    [*] --> AssetMaterialization
    AssetMaterialization --> [*]

    AssetMaterialization --> UserEvaluationFunction:::userDefined
    UserEvaluationFunction: User Evaluation Function

    UserEvaluationFunction --> RunRequest
    UserEvaluationFunction --> SkipReason
    SkipReason --> [*]
    RunRequest --> [*]

    class UserEvaluationFunction userDefined
    classDef userDefined fill: var(--theme-color-accent-lavendar)
```

In the following example, the `@asset_sensor` decorator defines a custom evaluation function that returns a `RunRequest` object when the asset is materialized and certain metadata is present, otherwise it skips the run.

<CodeExample
  path="docs_snippets/docs_snippets/guides/automate/asset-sensor-custom-eval.py"
  language="python"
  title="src/<project_name>/defs/assets.py"
/>

## Triggering a job for the materialized partition

When an asset sensor watches a partitioned asset, its second argument is the event log entry for the materialization. Read the key from `asset_event.asset_materialization.partition` and pass it as `partition_key` to `RunRequest` if the target job uses the same partition keys. Check for a missing key before making the request. The example skips events without a key, such as materializations from before the asset was partitioned.

<CodeExample
  path="docs_snippets/docs_snippets/guides/automate/partitioned-asset-sensor.py"
  language="python"
  title="src/<project_name>/defs/assets.py"
/>

## Triggering a job with custom configuration

By providing a configuration to the `RunRequest` object, you can trigger a job with a specific configuration. This is useful when you want to trigger a job with custom parameters based on custom logic you define.

For example, you might use a sensor to trigger a job when an asset is materialized, but also pass metadata about that materialization to the job:

<CodeExample
  path="docs_snippets/docs_snippets/guides/automate/asset-sensor-with-config.py"
  language="python"
  title="src/<project_name>/defs/assets.py"
/>

## Monitoring multiple assets

:::note

The `@multi_asset_sensor` has been marked as deprecated, but will not be removed from the codebase until Dagster 2.0 is released, meaning it will continue to function as it currently does for the foreseeable future. Its functionality has been largely superseded by the `AutomationCondition` system. For more information, see the [Declarative Automation documentation](/guides/automate/declarative-automation).

:::

When building a pipeline, you may want to monitor multiple assets with a single sensor. This can be accomplished with a multi-asset sensor.

The following example uses a `@multi_asset_sensor` to monitor two assets that triggers an asset job once both have been materialized. You can also trigger op jobs this way.

<CodeExample
  path="docs_snippets/docs_snippets/guides/automate/multi-asset-sensor.py"
  language="python"
  title="src/<project_name>/defs/assets.py"
/>
