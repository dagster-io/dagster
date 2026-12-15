import pytest
from dagster._core.scheduler.instigation import TickStatus
from dagster._utils.test.schedule_storage import TestScheduleStorage
from dagster_postgres.schedule_storage import PostgresScheduleStorage


class TestPostgresScheduleStorage(TestScheduleStorage):
    __test__ = True

    @pytest.fixture(scope="function", name="storage")
    def schedule_storage(self, conn_string):
        storage = PostgresScheduleStorage.create_clean_storage(conn_string)
        assert storage
        return storage

    def test_latest_tick_batch_preserves_ties(self, storage: PostgresScheduleStorage) -> None:
        storage.create_tick(self.build_sensor_tick(1_000.0))
        latest_sensor_ticks = [
            storage.create_tick(self.build_sensor_tick(2_000.0, status=status))
            for status in (TickStatus.STARTED, TickStatus.SKIPPED)
        ]
        latest_schedule_tick = storage.create_tick(self.build_schedule_tick(3_000.0))

        ticks = storage.get_batch_ticks(
            ["my_sensor", "my_sensor", "my_schedule", "missing"], limit=1
        )

        assert set(ticks) == {"my_sensor", "my_schedule"}
        assert len(ticks["my_sensor"]) == 2
        assert {tick.tick_id: tick for tick in ticks["my_sensor"]} == {
            tick.tick_id: tick for tick in latest_sensor_ticks
        }
        assert ticks["my_schedule"] == [latest_schedule_tick]
        assert storage.get_batch_ticks([], limit=1) == {}
