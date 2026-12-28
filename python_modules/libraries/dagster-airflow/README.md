# dagster-airflow

> **`dagster-airflow` is superseded. Do not use it for new migrations.**
>
> To move Airflow DAGs to Dagster, use:
>
> - The [`migrating-airflow-to-dagster` skill](https://github.com/dagster-io/skills), which guides a coding agent through rewriting Airflow 2 or Airflow 3 DAGs as Dagster code.
> - The [Airflow to Dagster migration guide](https://dagster.io/docs/migration/airflow-to-dagster).
>
> To run Airflow 2 and Dagster side by side, see [Airlift](https://dagster.io/docs/integrations/libraries/airlift). Airlift does not support Airflow 3.

This package loads Airflow DAGs as Dagster jobs and assets. Its public APIs are marked as superseded and emit a warning when used. The warnings point to Airlift, which applies only if you run Airflow 2. For Airflow 3, use the migration skill or guide above.
