# start_report
from datetime import timedelta
from pathlib import Path

import dagster as dg

folder = Path(__file__).parent
days = dg.DailyPartitionsDefinition(start_date="2026-01-01", timezone="UTC")


@dg.asset(partitions_def=days)
def daily_orders(context: dg.AssetExecutionContext) -> int:
    source = folder / f"orders-{context.partition_key}.txt"
    count = sum(1 for line in source.read_text().splitlines() if line.strip())
    context.add_output_metadata({"orders": count})
    return count


report = dg.define_asset_job("report", selection=[daily_orders])

# end_report

# start_required
report_schedule = dg.build_schedule_from_partitioned_job(report, hour_of_day=6)
# end_required


# start_conditional
@dg.schedule(job=report, cron_schedule="0 6 * * *", execution_timezone="UTC")
def if_ready(context: dg.ScheduleEvaluationContext):
    day = (context.scheduled_execution_time.date() - timedelta(days=1)).isoformat()
    if not (folder / f"orders-{day}.txt").is_file():
        return dg.SkipReason(f"Waiting for orders for {day}")
    return dg.RunRequest(partition_key=day)


# end_conditional


# start_delivery
@dg.sensor(job=report)
def on_delivery():
    for day in days.get_partition_keys():
        if (folder / f"orders-{day}.txt").is_file():
            yield dg.RunRequest(run_key=day, partition_key=day)


# end_delivery
