from datetime import datetime, timedelta

import dagster as dg
import pytest
from dagster._core.test_utils import freeze_time
from dagster._time import create_datetime, parse_time_string

DATE_FORMAT = "%Y-%m-%d"


def time_window(start: str, end: str) -> dg.TimeWindow:
    return dg.TimeWindow(parse_time_string(start), parse_time_string(end))


def schedule_for_partitioned_config(
    partitioned_config, minute_of_hour=None, hour_of_day=None, day_of_week=None, day_of_month=None
):
    @dg.op
    def my_op():
        pass

    @dg.graph
    def my_graph():
        my_op()

    return dg.build_schedule_from_partitioned_job(
        my_graph.to_job(config=partitioned_config),
        minute_of_hour=minute_of_hour,
        hour_of_day=hour_of_day,
        day_of_week=day_of_week,
        day_of_month=day_of_month,
        tags={"test_tag_key": "test_tag_value"},
    )


def test_daily_schedule():
    @dg.daily_partitioned_config(start_date="2021-05-05")
    def my_partitioned_config(start, end):
        return {"start": start.isoformat(), "end": end.isoformat()}

    keys = my_partitioned_config.get_partition_keys()

    assert keys[0] == "2021-05-05"
    assert keys[1] == "2021-05-06"

    partitions_def = my_partitioned_config.partitions_def
    partition_keys = partitions_def.get_partition_keys()
    assert partitions_def.time_window_for_partition_key(partition_keys[0]) == time_window(
        "2021-05-05", "2021-05-06"
    )

    assert my_partitioned_config.get_run_config_for_partition_key(keys[0]) == {
        "start": "2021-05-05T00:00:00+00:00",
        "end": "2021-05-06T00:00:00+00:00",
    }

    my_schedule = schedule_for_partitioned_config(
        my_partitioned_config, hour_of_day=9, minute_of_hour=30
    )
    assert my_schedule.cron_schedule == "30 9 * * *"

    run_request = my_schedule.evaluate_tick(
        dg.build_schedule_context(
            scheduled_execution_time=datetime.strptime("2021-05-08", DATE_FORMAT)
        )
    ).run_requests[0]
    assert run_request.run_config == {
        "start": "2021-05-07T00:00:00+00:00",
        "end": "2021-05-08T00:00:00+00:00",
    }
    assert run_request.tags["test_tag_key"] == "test_tag_value"

    @dg.repository
    def _repo():
        return [my_schedule]


def test_daily_schedule_with_offsets():
    @dg.daily_partitioned_config(start_date="2021-05-05", minute_offset=15, hour_offset=2)
    def my_partitioned_config(start, end):
        return {"start": start.isoformat(), "end": end.isoformat()}

    keys = my_partitioned_config.get_partition_keys()
    assert keys[0] == "2021-05-05"
    assert keys[1] == "2021-05-06"

    assert my_partitioned_config.partitions_def.time_window_for_partition_key(
        keys[0]
    ) == time_window("2021-05-05T02:15:00", "2021-05-06T02:15:00")

    assert my_partitioned_config.get_run_config_for_partition_key(keys[0]) == {
        "start": "2021-05-05T02:15:00+00:00",
        "end": "2021-05-06T02:15:00+00:00",
    }

    my_schedule_default = schedule_for_partitioned_config(my_partitioned_config)
    assert my_schedule_default.cron_schedule == "15 2 * * *"

    my_schedule = schedule_for_partitioned_config(
        my_partitioned_config, hour_of_day=9, minute_of_hour=30
    )
    assert my_schedule.cron_schedule == "30 9 * * *"

    assert my_schedule.evaluate_tick(
        dg.build_schedule_context(scheduled_execution_time=datetime(2021, 5, 8, 9, 30))
    ).run_requests[0].run_config == {
        "start": "2021-05-07T02:15:00+00:00",
        "end": "2021-05-08T02:15:00+00:00",
    }

    @dg.repository
    def _repo():
        return [my_schedule]


def test_hourly_schedule():
    @dg.hourly_partitioned_config(start_date=datetime(2021, 5, 5))
    def my_partitioned_config(start, end):
        return {"start": start.isoformat(), "end": end.isoformat()}

    keys = my_partitioned_config.get_partition_keys()
    assert keys[0] == "2021-05-05-00:00"
    assert keys[1] == "2021-05-05-01:00"

    assert my_partitioned_config.partitions_def.time_window_for_partition_key(
        keys[0]
    ) == time_window("2021-05-05T00:00:00", "2021-05-05T01:00:00")

    assert my_partitioned_config.get_run_config_for_partition_key(keys[0]) == {
        "start": "2021-05-05T00:00:00+00:00",
        "end": "2021-05-05T01:00:00+00:00",
    }

    my_schedule_default = schedule_for_partitioned_config(my_partitioned_config)
    assert my_schedule_default.cron_schedule == "0 * * * *"

    my_schedule = schedule_for_partitioned_config(my_partitioned_config, minute_of_hour=30)
    assert my_schedule.cron_schedule == "30 * * * *"

    assert my_schedule.evaluate_tick(
        dg.build_schedule_context(
            scheduled_execution_time=datetime.strptime("2021-05-08", DATE_FORMAT)
        )
    ).run_requests[0].run_config == {
        "start": "2021-05-07T23:00:00+00:00",
        "end": "2021-05-08T00:00:00+00:00",
    }

    @dg.repository
    def _repo():
        return [my_schedule]


def test_hourly_schedule_with_offsets():
    @dg.hourly_partitioned_config(start_date=datetime(2021, 5, 5), minute_offset=20)
    def my_partitioned_config(start, end):
        return {"start": start.isoformat(), "end": end.isoformat()}

    keys = my_partitioned_config.get_partition_keys()
    assert keys[0] == "2021-05-05-00:20"
    assert keys[1] == "2021-05-05-01:20"
    assert my_partitioned_config.partitions_def.time_window_for_partition_key(
        keys[0]
    ) == time_window("2021-05-05T00:20:00", "2021-05-05T01:20:00")

    assert my_partitioned_config.get_run_config_for_partition_key(keys[0]) == {
        "start": "2021-05-05T00:20:00+00:00",
        "end": "2021-05-05T01:20:00+00:00",
    }

    my_schedule = schedule_for_partitioned_config(my_partitioned_config, minute_of_hour=30)
    assert my_schedule.cron_schedule == "30 * * * *"

    assert my_schedule.evaluate_tick(
        dg.build_schedule_context(
            scheduled_execution_time=datetime.strptime("2021-05-08", DATE_FORMAT)
        )
    ).run_requests[0].run_config == {
        "start": "2021-05-07T22:20:00+00:00",
        "end": "2021-05-07T23:20:00+00:00",
    }

    @dg.repository
    def _repo():
        return [my_schedule]


def test_weekly_schedule():
    @dg.weekly_partitioned_config(start_date="2021-05-05")
    def my_partitioned_config(start, end):
        return {"start": start.isoformat(), "end": end.isoformat()}

    keys = my_partitioned_config.get_partition_keys()
    assert keys[0] == "2021-05-09"
    assert keys[1] == "2021-05-16"
    assert my_partitioned_config.partitions_def.time_window_for_partition_key(
        keys[0]
    ) == time_window("2021-05-09", "2021-05-16")

    assert my_partitioned_config.get_run_config_for_partition_key(keys[0]) == {
        "start": "2021-05-09T00:00:00+00:00",
        "end": "2021-05-16T00:00:00+00:00",
    }

    my_schedule = schedule_for_partitioned_config(
        my_partitioned_config, hour_of_day=9, minute_of_hour=30, day_of_week=2
    )
    assert my_schedule.cron_schedule == "30 9 * * 2"

    assert my_schedule.evaluate_tick(
        dg.build_schedule_context(
            scheduled_execution_time=datetime.strptime("2021-05-21", DATE_FORMAT)
        )
    ).run_requests[0].run_config == {
        "start": "2021-05-09T00:00:00+00:00",
        "end": "2021-05-16T00:00:00+00:00",
    }

    @dg.repository
    def _repo():
        return [my_schedule]


def test_weekly_schedule_with_offsets():
    @dg.weekly_partitioned_config(
        start_date="2021-05-05", minute_offset=10, hour_offset=13, day_offset=3
    )
    def my_partitioned_config(start, end):
        return {"start": start.isoformat(), "end": end.isoformat()}

    keys = my_partitioned_config.get_partition_keys()
    assert keys[0] == "2021-05-05"
    assert keys[1] == "2021-05-12"
    assert my_partitioned_config.partitions_def.time_window_for_partition_key(
        keys[0]
    ) == time_window("2021-05-05T13:10:00", "2021-05-12T13:10:00")

    assert my_partitioned_config.get_run_config_for_partition_key(keys[0]) == {
        "start": "2021-05-05T13:10:00+00:00",
        "end": "2021-05-12T13:10:00+00:00",
    }

    my_schedule = schedule_for_partitioned_config(
        my_partitioned_config, hour_of_day=9, minute_of_hour=30, day_of_week=2
    )
    assert my_schedule.cron_schedule == "30 9 * * 2"

    assert my_schedule.evaluate_tick(
        dg.build_schedule_context(
            scheduled_execution_time=datetime.strptime("2021-05-21", DATE_FORMAT)
        )
    ).run_requests[0].run_config == {
        "start": "2021-05-12T13:10:00+00:00",
        "end": "2021-05-19T13:10:00+00:00",
    }

    @dg.repository
    def _repo():
        return [my_schedule]


def test_monthly_schedule():
    @dg.monthly_partitioned_config(start_date="2021-05-05")
    def my_partitioned_config(start, end):
        return {"start": start.isoformat(), "end": end.isoformat()}

    keys = my_partitioned_config.get_partition_keys()
    assert keys[0] == "2021-06-01"
    assert keys[1] == "2021-07-01"
    assert my_partitioned_config.partitions_def.time_window_for_partition_key(
        keys[0]
    ) == time_window("2021-06-01", "2021-07-01")

    assert my_partitioned_config.get_run_config_for_partition_key(keys[0]) == {
        "start": "2021-06-01T00:00:00+00:00",
        "end": "2021-07-01T00:00:00+00:00",
    }

    my_schedule = schedule_for_partitioned_config(
        my_partitioned_config, hour_of_day=9, minute_of_hour=30, day_of_month=2
    )
    assert my_schedule.cron_schedule == "30 9 2 * *"

    assert my_schedule.evaluate_tick(
        dg.build_schedule_context(
            scheduled_execution_time=datetime.strptime("2021-07-21", DATE_FORMAT)
        )
    ).run_requests[0].run_config == {
        "start": "2021-06-01T00:00:00+00:00",
        "end": "2021-07-01T00:00:00+00:00",
    }

    @dg.repository
    def _repo():
        return [my_schedule]


def test_monthly_schedule_late_in_month():
    @dg.monthly_partitioned_config(
        start_date="2021-05-05", minute_offset=15, hour_offset=16, day_offset=31
    )
    def my_partitioned_config(start, end):
        return {"start": start.isoformat(), "end": end.isoformat()}

    keys = my_partitioned_config.get_partition_keys()
    assert keys[0] == "2021-05-31"
    assert keys[1] == "2021-07-31"


def test_monthly_schedule_with_offsets():
    @dg.monthly_partitioned_config(
        start_date="2021-05-05", minute_offset=15, hour_offset=16, day_offset=12
    )
    def my_partitioned_config(start, end):
        return {"start": start.isoformat(), "end": end.isoformat()}

    keys = my_partitioned_config.get_partition_keys()
    assert keys[0] == "2021-05-12"
    assert keys[1] == "2021-06-12"
    assert my_partitioned_config.partitions_def.time_window_for_partition_key(
        keys[0]
    ) == time_window("2021-05-12T16:15:00", "2021-06-12T16:15:00")

    assert my_partitioned_config.get_run_config_for_partition_key(keys[0]) == {
        "start": "2021-05-12T16:15:00+00:00",
        "end": "2021-06-12T16:15:00+00:00",
    }

    my_schedule = schedule_for_partitioned_config(
        my_partitioned_config, hour_of_day=9, minute_of_hour=30, day_of_month=2
    )
    assert my_schedule.cron_schedule == "30 9 2 * *"

    assert my_schedule.evaluate_tick(
        dg.build_schedule_context(
            scheduled_execution_time=datetime.strptime("2021-06-21", DATE_FORMAT)
        )
    ).run_requests[0].run_config == {
        "start": "2021-05-12T16:15:00+00:00",
        "end": "2021-06-12T16:15:00+00:00",
    }

    @dg.repository
    def _repo():
        return [my_schedule]


def test_empty_partitions():
    @dg.daily_partitioned_config(start_date="2021-05-05")
    def my_partitioned_config(start, end):
        del start
        del end
        assert False

    my_schedule = schedule_for_partitioned_config(
        my_partitioned_config, hour_of_day=9, minute_of_hour=30
    )

    result = my_schedule.evaluate_tick(
        dg.build_schedule_context(
            scheduled_execution_time=datetime.strptime("2021-05-05", DATE_FORMAT)
        )
    )

    assert len(result.run_requests) == 0
    assert result.skip_message is not None


def test_future_tick():
    with freeze_time(create_datetime(2022, 2, 28)):

        @dg.daily_partitioned_config(start_date="2021-05-05")
        def my_partitioned_config(start, end):
            return {"start": start.isoformat(), "end": end.isoformat()}

        my_schedule = schedule_for_partitioned_config(my_partitioned_config)

        run_request = my_schedule.evaluate_tick(
            dg.build_schedule_context(
                scheduled_execution_time=datetime.strptime("2022-03-05", DATE_FORMAT)
            )
        ).run_requests[0]
        assert run_request.run_config == {
            "start": "2022-03-04T00:00:00+00:00",
            "end": "2022-03-05T00:00:00+00:00",
        }
        assert run_request.tags["test_tag_key"] == "test_tag_value"


def test_multipartitioned_job_schedule():
    time_window_partitions = dg.DailyPartitionsDefinition(start_date="2020-01-01")
    static_partitions = dg.StaticPartitionsDefinition(["a", "b", "c", "d"])
    multipartitions_def = dg.MultiPartitionsDefinition(
        {
            "static": static_partitions,
            "date": time_window_partitions,
        }
    )

    @dg.asset(partitions_def=multipartitions_def)
    def my_asset():
        return 1

    my_job = dg.define_asset_job(
        "multipartitions_job", [my_asset], partitions_def=multipartitions_def
    )
    my_schedule = dg.build_schedule_from_partitioned_job(my_job)

    @dg.repository
    def my_repo():
        return [my_asset, my_schedule, my_job]

    run_requests = my_schedule.evaluate_tick(  # ty: ignore[missing-attribute, missing-union-attribute]
        dg.build_schedule_context(
            scheduled_execution_time=datetime.strptime("2020-01-02", DATE_FORMAT),
            repository_def=my_repo,
        )
    ).run_requests
    assert len(run_requests) == 4  # ty: ignore[invalid-argument-type]
    assert set([req.partition_key for req in run_requests]) == set(  # ty: ignore[not-iterable]
        [
            "2020-01-01|a",
            "2020-01-01|b",
            "2020-01-01|c",
            "2020-01-01|d",
        ]
    )


def test_invalid_multipartitioned_job_schedule():
    static_partitions = dg.StaticPartitionsDefinition(["a", "b", "c", "d"])
    multipartitions_def = dg.MultiPartitionsDefinition(
        {
            "1": static_partitions,
            "2": static_partitions,
        }
    )

    @dg.asset(partitions_def=multipartitions_def)
    def my_asset():
        return 1

    with pytest.raises(dg.DagsterInvalidDefinitionError):
        dg.build_schedule_from_partitioned_job(
            dg.define_asset_job(
                "multipartitions_job", [my_asset], partitions_def=multipartitions_def
            )
        )


def test_unresolved_partitioned_schedule():
    partitions_def = dg.DailyPartitionsDefinition(start_date="2020-01-01")

    @dg.asset(partitions_def=partitions_def)
    def asset1():
        return 1

    job1 = dg.define_asset_job("job1")
    schedule1 = dg.build_schedule_from_partitioned_job(job1)

    @dg.repository
    def my_repo():
        return [asset1, job1, schedule1]

    run_requests = (
        my_repo.get_schedule_def("job1_schedule")
        .evaluate_tick(
            dg.build_schedule_context(
                scheduled_execution_time=datetime.strptime("2020-01-02", DATE_FORMAT)
            )
        )
        .run_requests
    )
    assert len(run_requests) == 1  # ty: ignore[invalid-argument-type]
    assert run_requests[0].partition_key == "2020-01-01"  # ty: ignore[not-subscriptable]


def test_unresolved_multi_partitioned_schedule():
    time_window_partitions = dg.DailyPartitionsDefinition(start_date="2020-01-01")
    static_partitions = dg.StaticPartitionsDefinition(["a", "b", "c", "d"])
    partitions_def = dg.MultiPartitionsDefinition(
        {"static": static_partitions, "date": time_window_partitions}
    )

    @dg.asset(partitions_def=partitions_def)
    def asset1():
        return 1

    job1 = dg.define_asset_job("job1")
    schedule1 = dg.build_schedule_from_partitioned_job(job1)

    @dg.repository
    def my_repo():
        return [asset1, job1, schedule1]

    run_requests = (
        my_repo.get_schedule_def("job1_schedule")
        .evaluate_tick(
            dg.build_schedule_context(
                scheduled_execution_time=datetime.strptime("2020-01-02", DATE_FORMAT)
            )
        )
        .run_requests
    )
    assert len(run_requests) == 4  # ty: ignore[invalid-argument-type]
    assert set([req.partition_key for req in run_requests]) == set(  # ty: ignore[not-iterable]
        [
            "2020-01-01|a",
            "2020-01-01|b",
            "2020-01-01|c",
            "2020-01-01|d",
        ]
    )


def test_dynamic_multipartitioned_job_schedule():
    time_window_partitions = dg.DailyPartitionsDefinition(start_date="2020-01-01")
    dynamic_partitions = dg.DynamicPartitionsDefinition(name="dummy")
    multipartitions_def = dg.MultiPartitionsDefinition(
        {
            "dynamic": dynamic_partitions,
            "date": time_window_partitions,
        }
    )

    @dg.asset(partitions_def=multipartitions_def)
    def my_asset():
        return 1

    my_job = dg.define_asset_job(
        "multipartitions_job", [my_asset], partitions_def=multipartitions_def
    )
    my_schedule = dg.build_schedule_from_partitioned_job(my_job)

    @dg.repository
    def my_repo():
        return [my_asset, my_schedule, my_job]

    with dg.instance_for_test() as instance:
        instance.add_dynamic_partitions(dynamic_partitions.name, ["a", "b", "c", "d"])  # ty: ignore[invalid-argument-type]

        run_requests = my_schedule.evaluate_tick(  # ty: ignore[missing-attribute, missing-union-attribute]
            dg.build_schedule_context(
                scheduled_execution_time=datetime.strptime("2020-01-02", DATE_FORMAT),
                repository_def=my_repo,
                instance=instance,
            )
        ).run_requests

        assert len(run_requests) == 4  # ty: ignore[invalid-argument-type]
        assert set([req.partition_key for req in run_requests]) == {  # ty: ignore[not-iterable]
            "2020-01-01|a",
            "2020-01-01|b",
            "2020-01-01|c",
            "2020-01-01|d",
        }


def test_daily_exclusion_schedule():
    @dg.daily_partitioned_config(start_date="2021-05-05", exclusions=[datetime(2021, 5, 6)])
    def my_partitioned_config(start, end):
        return {"start": start.isoformat(), "end": end.isoformat()}

    keys = my_partitioned_config.get_partition_keys()
    assert keys[0] == "2021-05-05"
    assert keys[1] == "2021-05-07"

    my_schedule = schedule_for_partitioned_config(my_partitioned_config)
    assert my_schedule.cron_schedule == "0 0 * * *"

    # tick on excluded date will skip
    tick = my_schedule.evaluate_tick(
        dg.build_schedule_context(scheduled_execution_time=datetime(2021, 5, 7))
    )
    assert tick.run_requests == []

    run_request = my_schedule.evaluate_tick(
        dg.build_schedule_context(scheduled_execution_time=datetime(2021, 5, 8))
    ).run_requests[0]
    assert run_request.run_config == {
        "start": "2021-05-07T00:00:00+00:00",
        "end": "2021-05-08T00:00:00+00:00",
    }


def test_daily_exclusion_schedule_with_end_offsets():
    @dg.daily_partitioned_config(
        start_date="2021-05-05", exclusions=[datetime(2021, 5, 6)], end_offset=1
    )
    def my_partitioned_config(start, end):
        return {"start": start.isoformat(), "end": end.isoformat()}

    keys = my_partitioned_config.get_partition_keys()
    assert keys[0] == "2021-05-05"
    assert keys[1] == "2021-05-07"

    my_schedule = schedule_for_partitioned_config(my_partitioned_config)
    assert my_schedule.cron_schedule == "0 0 * * *"

    # tick on excluded date will skip
    tick = my_schedule.evaluate_tick(
        dg.build_schedule_context(scheduled_execution_time=datetime(2021, 5, 6))
    )
    assert tick.run_requests == []

    run_request = my_schedule.evaluate_tick(
        dg.build_schedule_context(scheduled_execution_time=datetime(2021, 5, 7))
    ).run_requests[0]
    assert run_request.run_config == {
        "start": "2021-05-07T00:00:00+00:00",
        "end": "2021-05-08T00:00:00+00:00",
    }


def _launched_partitions(
    partitions_def: dg.PartitionsDefinition,
    set_job_partitions_def: bool,
    start: datetime,
    num_ticks: int,
) -> dict[str, list[str | None]]:
    @dg.asset(partitions_def=partitions_def)
    def my_asset() -> None: ...

    asset_job = dg.define_asset_job(
        "asset_job",
        selection=[my_asset],
        # the schedule is only resolved with the repository when the job has no partitions_def
        partitions_def=partitions_def if set_job_partitions_def else None,
    )
    repo = dg.Definitions(
        assets=[my_asset],
        jobs=[asset_job],
        schedules=[dg.build_schedule_from_partitioned_job(asset_job)],
    ).get_repository_def()
    my_schedule = repo.get_schedule_def("asset_job_schedule")

    launched: dict[str, list[str | None]] = {}
    for i in range(num_ticks):
        tick_time = start + timedelta(days=i)
        tick = my_schedule.evaluate_tick(
            dg.build_schedule_context(scheduled_execution_time=tick_time, repository_def=repo)
        )
        launched[tick_time.strftime("%Y-%m-%d")] = [
            run_request.partition_key for run_request in tick.run_requests or []
        ]
    return launched


@pytest.mark.parametrize("set_job_partitions_def", [False, True])
def test_asset_job_schedule_skips_excluded_partitions(set_job_partitions_def: bool) -> None:
    # weekends are excluded, and 2024-01-05 is a Friday
    weekdays = dg.DailyPartitionsDefinition("2024-01-01", exclusions=["0 0 * * 6", "0 0 * * 0"])
    start = datetime(2024, 1, 5)

    assert _launched_partitions(weekdays, set_job_partitions_def, start, 5) == {
        "2024-01-05": ["2024-01-04"],
        "2024-01-06": ["2024-01-05"],
        "2024-01-07": [],
        "2024-01-08": [],
        "2024-01-09": ["2024-01-08"],
    }

    multi = dg.MultiPartitionsDefinition(
        {"date": weekdays, "region": dg.StaticPartitionsDefinition(["eu", "us"])}
    )
    assert _launched_partitions(multi, set_job_partitions_def, start, 5) == {
        "2024-01-05": ["2024-01-04|eu", "2024-01-04|us"],
        "2024-01-06": ["2024-01-05|eu", "2024-01-05|us"],
        "2024-01-07": [],
        "2024-01-08": [],
        "2024-01-09": ["2024-01-08|eu", "2024-01-08|us"],
    }


@pytest.mark.parametrize("set_job_partitions_def", [False, True])
@pytest.mark.parametrize("end_offset", [-2, -1, 0, 1, 2, 3])
def test_asset_job_schedule_with_exclusions_launches_each_partition_once(
    set_job_partitions_def: bool, end_offset: int
) -> None:
    partitions_def = dg.DailyPartitionsDefinition(
        "2024-01-01",
        exclusions=["0 0 * * 6", "0 0 * * 0", datetime(2024, 1, 10)],
        end_offset=end_offset,
    )
    launched = _launched_partitions(
        partitions_def, set_job_partitions_def, datetime(2024, 1, 5), num_ticks=21
    )
    launched_keys = [key for keys in launched.values() for key in keys]

    all_keys = partitions_def.get_partition_keys(current_time=datetime(2024, 3, 1))
    first = all_keys.index(launched_keys[0])
    assert len(launched_keys) == 14
    assert launched_keys == all_keys[first : first + len(launched_keys)]


@pytest.mark.parametrize("set_job_partitions_def", [False, True])
@pytest.mark.parametrize("end_offset", [-2, -1, 0, 1, 2])
def test_asset_job_schedule_with_exclusions_stops_at_end_date(
    set_job_partitions_def: bool, end_offset: int
) -> None:
    # the last window before the end date is excluded, and a negative offset reaches 2024-01-05
    # only after the end date
    partitions_def = dg.DailyPartitionsDefinition(
        "2024-01-01",
        end_date="2024-01-08",
        exclusions=["0 0 * * 6", "0 0 * * 0"],
        end_offset=end_offset,
    )
    launched = _launched_partitions(
        partitions_def, set_job_partitions_def, datetime(2024, 1, 1), num_ticks=21
    )
    launched_keys = [key for keys in launched.values() for key in keys]
    # a positive offset starts out with later partitions already available
    all_keys = ["2024-01-01", "2024-01-02", "2024-01-03", "2024-01-04", "2024-01-05"]
    assert launched_keys == all_keys[max(end_offset - 1, 0) :]


def test_owners():
    # Unresolved partitioned schedule
    @dg.asset(partitions_def=dg.DailyPartitionsDefinition(start_date="2020-01-01"))
    def asset(): ...

    asset_job = dg.define_asset_job("asset1_job", selection=[asset])

    asset_job_schedule = dg.build_schedule_from_partitioned_job(
        asset_job, owners=["user@example.com", "team:Data Engineering"]
    )

    assert asset_job_schedule.owners == ["user@example.com", "team:Data Engineering"]

    # Resolved partitioned schedule
    @dg.job(partitions_def=dg.DailyPartitionsDefinition(start_date="2020-01-01"))
    def non_asset_job(): ...

    non_asset_job_schedule = dg.build_schedule_from_partitioned_job(
        non_asset_job, owners=["user@example.com", "team:Data Engineering"]
    )

    assert non_asset_job_schedule.owners == ["user@example.com", "team:Data Engineering"]


def test_owners_validation():
    # Unresolved partitioned schedule

    @dg.asset(partitions_def=dg.DailyPartitionsDefinition(start_date="2020-01-01"))
    def asset(): ...

    asset_job = dg.define_asset_job("asset_job", selection=[asset])

    # Empty team name
    with pytest.raises(
        dg.DagsterInvalidDefinitionError,
        match="Team name cannot be empty after 'team:' prefix",
    ):
        dg.build_schedule_from_partitioned_job(asset_job, owners=["team:"])

    # Invalid owner format
    with pytest.raises(
        dg.DagsterInvalidDefinitionError,
        match="Owner must be an email address or a team name prefixed with 'team:'",
    ):
        dg.build_schedule_from_partitioned_job(asset_job, owners=["not-an-email-or-team"])

    # Resolved partitioned schedule

    @dg.job(partitions_def=dg.DailyPartitionsDefinition(start_date="2020-01-01"))
    def non_asset_job(): ...

    # Empty team name
    with pytest.raises(
        dg.DagsterInvalidDefinitionError,
        match="Team name cannot be empty after 'team:' prefix",
    ):
        dg.build_schedule_from_partitioned_job(non_asset_job, owners=["team:"])

    # Invalid owner format
    with pytest.raises(
        dg.DagsterInvalidDefinitionError,
        match="Owner must be an email address or a team name prefixed with 'team:'",
    ):
        dg.build_schedule_from_partitioned_job(non_asset_job, owners=["not-an-email-or-team"])
