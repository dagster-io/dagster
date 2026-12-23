import dagster as dg

# Asset checks on the selected assets are included in the job by default
publish_daily_revenue = dg.define_asset_job(
    "publish_daily_revenue",
    selection=dg.AssetSelection.assets("raw_orders").downstream(),
)

publish_schedule = dg.ScheduleDefinition(
    job=publish_daily_revenue, cron_schedule="0 6 * * *"
)
