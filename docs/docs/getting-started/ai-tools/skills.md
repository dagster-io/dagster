---
title: AI skills for Dagster
description: Learn how to use Dagster's AI skills to build Dagster projects faster, with best practices built in.
sidebar_label: Dagster skills
sidebar_position: 1
---

Dagster provides AI skills that give coding agents better context and patterns for building Dagster projects. With these skills installed, your agent can help you create robust data pipelines according to Dagster best practices.

## About Dagster skills

A **skill** is a structured document that your AI coding agent loads when you invoke it. Skills tell agents what to do and how -- for example, which CLI commands to use, how to structure assets, and which patterns to follow.

The [dagster-io/skills](https://github.com/dagster-io/skills) repository includes these skills:

- **`dagster-expert`** provides expert guidance for building production-quality Dagster projects, covering [`dg`](/api/clis/cli) CLI usage, asset patterns, automation strategies, and implementation workflows.
- **`dagster-community-components`** helps an agent find and use components from the [Dagster Community Components](https://dagster-component-ui.vercel.app) registry, which is maintained separately from Dagster's official integrations.
- **`migrating-airflow-to-dagster`** guides an agent through [moving Airflow DAGs to Dagster](/migration/airflow-to-dagster).

## Installing Dagster skills

We recommend installing Dagster skills with the `dagster` plugin. See the [Dagster plugin](/getting-started/ai-tools/plugin) page for installation instructions.

Skills can also be installed using the [`npx skills`](https://www.skills.sh/) command line:

```text
npx skills add dagster-io/skills#release-stable
```

This will install every skill in the repository into every agent `npx` detects. To install a single skill, use the `--skill` option:

```text
npx skills add dagster-io/skills#release-stable --skill migrating-airflow-to-dagster
```

If you already have the `dagster` plugin, you don't need to install its skills with `npx skills`.

:::warning

The `dagster-expert` skill was previously published as part of a plugin called `dagster-expert`. As of September 14, 2026, the `dagster-expert` plugin is deprecated and the `dagster-expert` skill is published as part of the `dagster` plugin. The `dagster-expert` skill itself is unchanged and is still invoked with `/dagster-expert`.

The `dagster-expert` plugin remains installable to prevent sudden breakages, but has been replaced with a stub skill that carries no guidance and points to instructions to migrate to the `dagster` plugin. To migrate, uninstall the `dagster-expert` plugin and follow the installation instructions for the `dagster` plugin.

:::

## Invoking Dagster skills

Many agents will automatically load relevant skills based on the session. To directly invoke the `dagster-expert` skill, you can use the namespaced format:

```text
/dagster-expert create a new Dagster project called my-pipeline
```

## Next steps

- Follow the [Quickstart](/getting-started/quickstart) to scaffold your first Dagster project
- Learn more in the [AI-Driven Data Engineering](https://courses.dagster.io/) course on Dagster University
