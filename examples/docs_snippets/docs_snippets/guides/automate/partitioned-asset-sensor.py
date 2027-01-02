import dagster as dg

regions = dg.StaticPartitionsDefinition(["north", "south"])


@dg.asset(partitions_def=regions)
def regional_sales():
    return None


@dg.asset(partitions_def=regions)
def regional_report():
    return None


regional_report_job = dg.define_asset_job("regional_report_job", selection=[regional_report])


@dg.asset_sensor(asset_key=regional_sales.key, job=regional_report_job)
def regional_sales_sensor(
    context: dg.SensorEvaluationContext, asset_event: dg.EventLogEntry
) -> dg.RunRequest | dg.SkipReason:
    materialization = asset_event.asset_materialization
    if materialization is None or materialization.partition is None:
        return dg.SkipReason("The materialization has no partition key.")

    return dg.RunRequest(partition_key=materialization.partition)


defs = dg.Definitions(
    assets=[regional_sales, regional_report],
    jobs=[regional_report_job],
    sensors=[regional_sales_sensor],
)
