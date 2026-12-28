---
title: Airflow to Dagster
description: Migrate Airflow DAGs to Dagster with the AI migration skill, by hand, or side by side with Airlift on Airflow 2.
canonicalUrl: '/migration/airflow-to-dagster'
slug: '/migration/airflow-to-dagster'
sidebar_position: 400
---

import DocCardList from '@theme/DocCardList';

Choose an approach based on your Airflow version and how many DAGs you have:

| Approach                                                                     | Airflow versions | Use it when                                                                                                                          |
| ---------------------------------------------------------------------------- | ---------------- | ------------------------------------------------------------------------------------------------------------------------------------ |
| [`migrating-airflow-to-dagster` skill](https://github.com/dagster-io/skills) | 2 and 3          | You want a coding agent to rewrite your DAGs as Dagster code. To install it, see [Dagster skills](/getting-started/ai-tools/skills). |
| [Manual rewrite](/migration/airflow-to-dagster/basic-migration)              | 2 and 3          | You have a small number of DAGs.                                                                                                     |
| [Airlift](/migration/airflow-to-dagster/airflow-component-tutorial)          | 2 only           | You want to run Airflow and Dagster side by side during the migration.                                                               |

:::warning `dagster-airflow` is superseded

Do not use the `dagster-airflow` library for new migrations. Use one of the approaches above.

:::

<DocCardList />
