# Compare dbt State runs in Dagster

Use a Snowflake development target with a new, empty schema in a standard database. Your role needs `CREATE TABLE` on that schema. Snowflake personal databases can pass `dbt debug` but reject table creation. The example creates `raw_orders` and materializes `orders` in that schema. Warehouse and dbt State usage can incur charges.

## Run locally

1. In a clean virtual environment, run `pip install 'dagster-webserver==1.13.32' 'dagster-dbt[dbt]==0.29.32' 'dbt==2.0.20'`. Keep `dbt-core` and Python adapters such as `dbt-snowflake` out of this environment. They conflict with Fusion. Dagster prefers `dbtf` over `dbt` on `PATH`. Run `dbtf --version` if `dbtf` is present, otherwise run `dbt --version`. Confirm the selected executable reports 2.0.20 and use it for the commands below.
2. Copy a working Snowflake profile into a new entry named `dagster_state_demo` in `~/.dbt/profiles.yml`. If you set `DBT_PROFILES_DIR`, use `profiles.yml` in that directory instead. Set its default target to the empty development schema. Keep credentials outside the repository.
3. Enable [dbt State](https://docs.getdbt.com/docs/deploy/dbt-state-setup) and provide `DBT_CLOUD_TOKEN`, `DBT_CLOUD_ACCOUNT_HOST`, and `DBT_CLOUD_ACCOUNT_ID` to the shell running Dagster. Follow [dbt's service token instructions](https://docs.getdbt.com/docs/deploy/dbt-state-cicd).
4. Run `dbt debug` from this folder. Confirm that the database is not a personal database and the schema matches your development target. In a Snowflake worksheet with the same database and schema selected, run the following SQL once.

```sql
create table raw_orders (order_id integer, amount integer);
insert into raw_orders values (1, 25), (2, 50);
```

Start Dagster from this folder. `project.prepare_if_dev()` generates the manifest when Dagster loads the definitions in development.

```bash
dagster dev -f definitions.py
```

Materialize `orders` with its check. Verify that the logs show State enabled, the `unique` test passes, and the query below returns two rows.

```sql
select * from orders order by order_id;
```

Repeat the materialization without changing anything. Look for reuse in the logs and compare the materialization's `status` with the `unique` test result for that run. With Fusion 2.0.20 and `dagster-dbt` 0.29.32, dbt reported `reused` for both the model and the test. Dagster recorded the materialization but failed the run because the blocking check treated the reused test as a failure.

For scheduled builds that require a passing check, remove `--manage-state` and unset `DBT_ENGINE_MANAGE_STATE` until you verify reuse with your installed version.

If the unchanged run fails, check whether the test in the invocation's `run_results.json` shows `reused` with zero failures. If the test found duplicates, investigate them first. Then insert one new row into the source.

```sql
insert into raw_orders values (3, 75);
```

Wait more than one minute after the insert. The example sets `lag_tolerance` to `1m` in `dbt_project.yml`, so this wait covers the last build even if the second run rebuilt the table. Materialize again and repeat the query. Look for order 3 and check the new run's test result.

If order 3 is missing, confirm that the worksheet and Dagster use the same database and schema. Check that `raw_orders` contains order 3 exactly once. Repeating the insert would fail the `unique` test. If you ran too early, retry the materialization after the one-minute wait and query `orders` again.

To find out why dbt rebuilt or reused `orders`, see [Step 4: Inspect a State decision](https://docs.dagster.io/integrations/libraries/dbt/dbt-state#step-4-inspect-a-state-decision).

## Run in a deployment

Use a separate, empty schema for each deployment with the same database and table creation requirements as the local setup. Keep the profile name `dagster_state_demo`, but set its default target to the deployment schema so local and deployed runs cannot overwrite each other's tables. Before loading definitions, create the profile directory and mount `profiles.yml` there. Set `DBT_PROFILES_DIR` to its absolute path or use the runtime user's `~/.dbt` directory. A missing directory prevents `DbtProject` from loading.

1. **Prepare the manifest in CI.** From the project directory, run `dbt parse` with the deployment target and the profile variables required for parsing. Skip the warehouse connection check during the image build. Include `target/manifest.json` with the project on the code server and run workers. Regenerate and redeploy the manifest whenever the project or the deployment profile's target changes.
2. **Configure the runtime.** Make the deployment profile and its required variables available to the code server and the process that launches dbt. Inject Snowflake credentials at runtime. Keep secrets out of the image and repository.
3. **Check the connection separately.** On a run worker with Snowflake access, run `dbt debug` from the project directory with the deployment profile. Confirm the connection succeeds and the database and schema match the deployment. In a Snowflake worksheet with that database and schema selected, run the source table setup SQL from [Run locally](#run-locally) once before the first materialization.
4. Supply `DBT_CLOUD_TOKEN`, `DBT_CLOUD_ACCOUNT_HOST`, and `DBT_CLOUD_ACCOUNT_ID` to the process that launches dbt. Load the token from your secret manager. If each step runs in a separate Kubernetes pod, configure the pod that executes the dbt step.
