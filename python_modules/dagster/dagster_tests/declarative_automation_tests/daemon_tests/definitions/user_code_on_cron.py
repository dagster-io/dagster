import dagster as dg

# A user code server sensor targeting a daily on_cron asset and an eager asset. The eager asset
# gives a tick a run to submit while the on_cron asset waits for its upstream.
#
#     ingest --> feed              eager()
#     upstream --> daily_report    on_cron("0 4 * * *")


@dg.asset
def ingest() -> None: ...


@dg.asset(deps=[ingest], automation_condition=dg.AutomationCondition.eager())
def feed() -> None: ...


@dg.asset
def upstream() -> None: ...


@dg.asset(deps=[upstream], automation_condition=dg.AutomationCondition.on_cron("0 4 * * *"))
def daily_report() -> None: ...


defs = dg.Definitions(
    assets=[ingest, feed, upstream, daily_report],
    sensors=[
        dg.AutomationConditionSensorDefinition("the_sensor", target="*", use_user_code_server=True)
    ],
)
