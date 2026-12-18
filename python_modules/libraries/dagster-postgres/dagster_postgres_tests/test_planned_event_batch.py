"""PostgresEventLogStorage.store_event_batch for planned events writes what store_event writes."""

import select
import uuid
from collections.abc import Callable, Sequence
from contextlib import contextmanager

import psycopg2
import pytest
import sqlalchemy as db
from dagster import AssetKey, AssetMaterialization, EventLogEntry, StaticPartitionsDefinition
from dagster._check import CheckError
from dagster._core.definitions.asset_checks.asset_check_evaluation import (
    AssetCheckEvaluationPlanned,
)
from dagster._core.events import (
    AssetMaterializationPlannedData,
    DagsterEvent,
    DagsterEventType,
    StepMaterializationData,
)
from dagster._core.storage.asset_check_execution_record import AssetCheckExecutionRecordStatus
from dagster._core.storage.event_log import AssetKeyTable
from dagster._core.storage.event_log.migration import ASSET_KEY_INDEX_COLS
from dagster._core.storage.event_log.schema import (
    AssetCheckExecutionsTable,
    SecondaryIndexMigrationTable,
    SqlEventLogStorageTable,
)
from dagster._core.storage.sqlalchemy_compat import db_select
from dagster._core.utils import make_new_run_id
from dagster._serdes import serialize_value
from dagster._time import utc_datetime_from_naive
from dagster_postgres.event_log import PostgresEventLogStorage

PARTITIONS = StaticPartitionsDefinition([f"p{i}" for i in range(100)])
ASSET_A = AssetKey(["a"])
ASSET_B = AssetKey(["b"])
T0 = 1_700_000_000.0
SETUP_RUN_ID = make_new_run_id()
# the channel older webservers listen on; not taken from the code under test
CHANNEL = "run_events"


def _entry(
    run_id: str, timestamp: float, event_type: DagsterEventType, data, step_key: str
) -> EventLogEntry:
    return EventLogEntry(
        error_info=None,
        level="debug",
        user_message="",
        run_id=run_id,
        timestamp=timestamp,
        dagster_event=DagsterEvent(
            event_type.value, "nonce", event_specific_data=data, step_key=step_key
        ),
    )


def _planned_materialization(
    asset_key: AssetKey, run_id: str, timestamp: float, partition: str | None = None
) -> EventLogEntry:
    return _entry(
        run_id,
        timestamp,
        DagsterEventType.ASSET_MATERIALIZATION_PLANNED,
        AssetMaterializationPlannedData(asset_key, partition),
        step_key=f"step_{asset_key.to_python_identifier()}",
    )


def _planned_check(
    asset_key: AssetKey,
    check_name: str,
    run_id: str,
    timestamp: float,
    partitions: Sequence[str] | None = None,
) -> EventLogEntry:
    subset = PARTITIONS.subset_with_partition_keys(partitions) if partitions else None
    return _entry(
        run_id,
        timestamp,
        DagsterEventType.ASSET_CHECK_EVALUATION_PLANNED,
        AssetCheckEvaluationPlanned(
            asset_key=asset_key, check_name=check_name, partitions_subset=subset
        ),
        step_key=f"step_{check_name}",
    )


def _planned_check_partitions(event: EventLogEntry) -> list[str | None]:
    subset = event.get_dagster_event().asset_check_planned_data.partitions_subset
    return list(subset.get_partition_keys()) if subset else [None]


def _mixed_batch() -> list[EventLogEntry]:
    """Distinct runs, steps and timestamps; asset A's last event is its oldest, so last wins."""
    run_1, run_2, run_3 = make_new_run_id(), make_new_run_id(), make_new_run_id()
    return [
        _planned_materialization(ASSET_A, run_1, T0 + 300, "p1"),
        _planned_materialization(ASSET_B, run_2, T0 + 200),
        _planned_check(ASSET_A, "unpartitioned", run_1, T0 + 250),
        _planned_check(ASSET_A, "partitioned", run_2, T0 + 260, ["p1", "p2", "p3"]),
        _planned_materialization(ASSET_A, run_3, T0 + 100, "p2"),
    ]


@contextmanager
def _storage(conn_string: str, index_migrated: bool = True):
    storage = PostgresEventLogStorage.create_clean_storage(conn_string)
    try:
        if not index_migrated:
            with storage.index_connection() as conn:
                conn.execute(SecondaryIndexMigrationTable.delete())
        storage._secondary_index_cache.clear()  # noqa: SLF001
        # an existing asset row, so the batch upsert takes its conflict path
        storage.store_event(
            _entry(
                SETUP_RUN_ID,
                T0,
                DagsterEventType.ASSET_MATERIALIZATION,
                StepMaterializationData(AssetMaterialization(asset_key=ASSET_A)),
                step_key="setup",
            )
        )
        yield storage
    finally:
        storage.dispose()


@contextmanager
def _listener(conn_string: str):
    """Yields a function returning the payloads notified since its last call.

    It waits for a sentinel sent from another connection, which arrives after every
    notification committed before it.
    """
    listen = psycopg2.connect(conn_string)
    send = psycopg2.connect(conn_string)
    listen.autocommit = send.autocommit = True
    try:
        listen.cursor().execute(f"LISTEN {CHANNEL}")

        def received() -> list[str]:
            sentinel = f"sentinel-{uuid.uuid4()}"
            send.cursor().execute("SELECT pg_notify(%s, %s)", (CHANNEL, sentinel))
            payloads: list[str] = []
            while sentinel not in payloads:
                assert select.select([listen], [], [], 10) != ([], [], []), "no notification"
                listen.poll()
                payloads.extend(notify.payload for notify in listen.notifies)
                listen.notifies.clear()
            return payloads[: payloads.index(sentinel)]

        received()
        yield received
    finally:
        listen.close()
        send.close()


def _rows(storage: PostgresEventLogStorage, table: db.Table) -> list[dict]:
    with storage.index_connection() as conn:
        result = conn.execute(db_select([table]).order_by(table.c.id))
        # SQLAlchemy 2 rows expose a mapping; 1.3 rows are mappings
        return [dict(getattr(row, "_mapping", row)) for row in result]


def _snapshot(storage: PostgresEventLogStorage, payloads: list[str]) -> dict:
    """Stored rows, with database ids replaced by log position and creation times dropped."""
    events = _rows(storage, SqlEventLogStorageTable)
    position = {row["id"]: i for i, row in enumerate(events)}
    checks = [
        {
            **{k: v for k, v in row.items() if k not in ("id", "create_timestamp")},
            "evaluation_event_storage_id": position[row["evaluation_event_storage_id"]],
        }
        for row in _rows(storage, AssetCheckExecutionsTable)
    ]
    return {
        "event_logs": [{k: v for k, v in row.items() if k != "id"} for row in events],
        "asset_keys": [
            {k: v for k, v in row.items() if k not in ("id", "create_timestamp")}
            for row in _rows(storage, AssetKeyTable)
        ],
        "asset_check_executions": sorted(
            checks, key=lambda row: (row["check_name"], row["partition"] or "")
        ),
        "notifications": [
            (run_id, position[int(event_id)])
            for run_id, event_id in (payload.rsplit("_", 1) for payload in payloads)
        ],
    }


def _store(
    conn_string: str,
    events: Sequence[EventLogEntry],
    write: Callable[[PostgresEventLogStorage, Sequence[EventLogEntry]], None],
    index_migrated: bool,
) -> dict:
    with _storage(conn_string, index_migrated) as storage, _listener(conn_string) as received:
        write(storage, events)
        return _snapshot(storage, received())


def _one_at_a_time(storage: PostgresEventLogStorage, events: Sequence[EventLogEntry]) -> None:
    for event in events:
        storage.store_event(event)


def _as_batch(storage: PostgresEventLogStorage, events: Sequence[EventLogEntry]) -> None:
    storage.store_event_batch(events)


@pytest.mark.parametrize("index_migrated", [True, False])
def test_batch_writes_the_rows_store_event_writes(conn_string, index_migrated):
    events = _mixed_batch()
    expected = _store(conn_string, events, _one_at_a_time, index_migrated)
    actual = _store(conn_string, events, _as_batch, index_migrated)

    assert actual == expected
    assert actual["notifications"] == [(event.run_id, i + 1) for i, event in enumerate(events)]
    asset_a = next(row for row in actual["asset_keys"] if row["asset_key"] == ASSET_A.to_string())
    assert asset_a["last_run_id"] == events[-1].run_id
    assert asset_a["last_materialization"] is not None  # kept from the earlier materialization
    stamp = asset_a["last_materialization_timestamp"]
    if index_migrated:
        # stored as naive UTC (the fixture database's session time zone)
        assert utc_datetime_from_naive(stamp).timestamp() == events[-1].timestamp
    else:
        assert stamp is None


def test_batch_upserts_in_asset_key_order_without_reordering_events(conn_string):
    asset_c = AssetKey(["c"])
    run_id = make_new_run_id()
    events = [
        _planned_materialization(asset_c, run_id, T0 + 1),
        _planned_materialization(ASSET_B, run_id, T0 + 2),
    ]
    with _storage(conn_string) as storage:
        storage.store_event_batch(events)
        # A already exists. The ids of the two new keys reflect the upsert order.
        assert [row["asset_key"] for row in _rows(storage, AssetKeyTable)] == [
            key.to_string() for key in (ASSET_A, ASSET_B, asset_c)
        ]
        assert [row["event"] for row in _rows(storage, SqlEventLogStorageTable)[1:]] == [
            serialize_value(event) for event in events
        ]


def test_batch_check_rows_follow_their_events(conn_string):
    events = _mixed_batch()
    with _storage(conn_string) as storage:
        storage.store_event_batch(events)
        log_ids = {row["event"]: row["id"] for row in _rows(storage, SqlEventLogStorageTable)}
        checks = _rows(storage, AssetCheckExecutionsTable)

    expected = {
        (event.get_dagster_event().asset_check_planned_data.check_name, partition): event
        for event in events
        if event.dagster_event_type == DagsterEventType.ASSET_CHECK_EVALUATION_PLANNED
        for partition in _planned_check_partitions(event)
    }
    assert len(checks) == len(expected)
    assert {(row["check_name"], row["partition"]) for row in checks} == set(expected)
    for row in checks:
        event = expected[(row["check_name"], row["partition"])]
        assert row["asset_key"] == ASSET_A.to_string()
        assert row["run_id"] == event.run_id
        assert row["execution_status"] == AssetCheckExecutionRecordStatus.PLANNED.value
        assert row["evaluation_event"] == serialize_value(event)
        stamp = utc_datetime_from_naive(row["evaluation_event_timestamp"])
        assert stamp.timestamp() == event.timestamp
        assert row["evaluation_event_storage_id"] == log_ids[serialize_value(event)]


def test_identical_events_get_their_own_rows(conn_string):
    event = _planned_check(ASSET_A, "check", make_new_run_id(), T0)
    with _storage(conn_string) as storage:
        storage.store_event_batch([event, event])
        log_ids = [row["id"] for row in _rows(storage, SqlEventLogStorageTable)][-2:]
        checks = _rows(storage, AssetCheckExecutionsTable)
    assert sorted(row["evaluation_event_storage_id"] for row in checks) == log_ids


def test_ids_are_matched_whatever_order_returning_uses():
    events = _mixed_batch()
    storage = PostgresEventLogStorage.__new__(PostgresEventLogStorage)
    rows = [storage._event_to_row(event) for event in events]  # noqa: SLF001

    class ReversedReturning:
        def execute(self, _statement):
            return self

        def fetchall(self):
            return [(100 + i, row["event"], None) for i, row in reversed(list(enumerate(rows)))]

    ids = storage._insert_events_with_notify(ReversedReturning(), events)  # noqa: SLF001
    assert ids == [100 + i for i in range(len(events))]


def test_planned_check_rows_are_stamped_by_their_own_statement(conn_string):
    """Not the transaction start, which is the column default and comes before the event insert."""
    with _storage(conn_string) as storage:
        storage.store_event_batch(_mixed_batch())
        # asset B is new, so its row carries the column default: the transaction start
        [asset_b] = [
            row for row in _rows(storage, AssetKeyTable) if row["asset_key"] == ASSET_B.to_string()
        ]
        with storage.index_connection() as conn:
            now = conn.execute(db.text("SELECT LOCALTIMESTAMP")).scalar()
        stamps = {row["create_timestamp"] for row in _rows(storage, AssetCheckExecutionsTable)}
        assert len(stamps) == 1
        assert asset_b["create_timestamp"] < stamps.pop() <= now


def test_failed_batch_rolls_back_and_notifies_nothing(conn_string):
    run_id = make_new_run_id()
    events = [
        _planned_materialization(ASSET_B, run_id, T0),
        _planned_check(ASSET_A, "dup", run_id, T0, ["p1", "p2"]),
        _planned_check(ASSET_A, "dup", run_id, T0 + 1, ["p2", "p3"]),
    ]
    with _storage(conn_string) as storage, _listener(conn_string) as received:
        stored_before = _rows(storage, SqlEventLogStorageTable)
        assets_before = _rows(storage, AssetKeyTable)

        with pytest.raises(db.exc.IntegrityError):
            storage.store_event_batch(events)

        assert received() == []
        assert _rows(storage, SqlEventLogStorageTable) == stored_before
        assert _rows(storage, AssetKeyTable) == assets_before
        assert _rows(storage, AssetCheckExecutionsTable) == []


def test_batch_without_check_table_fails_like_store_event(conn_string):
    event = _planned_check(ASSET_A, "check", make_new_run_id(), T0)
    with _storage(conn_string) as storage:
        with storage.index_connection() as conn:
            conn.execute(db.text(f"DROP TABLE {AssetCheckExecutionsTable.name}"))
        stored_before = _rows(storage, SqlEventLogStorageTable)

        with pytest.raises(CheckError, match="Asset checks require a database schema migration"):
            storage.store_event_batch([event, event])
        assert _rows(storage, SqlEventLogStorageTable) == stored_before

        # one at a time, the event row is written before the check fails
        with pytest.raises(CheckError, match="Asset checks require a database schema migration"):
            storage.store_event(event)
        assert len(_rows(storage, SqlEventLogStorageTable)) == len(stored_before) + 1


def _count_executions(storage: PostgresEventLogStorage, events: Sequence[EventLogEntry]):
    """Connections opened and statements executed through SQLAlchemy while storing the batch."""
    counts = {"connections": 0, "statements": 0}

    def on_connect(*_):
        counts["connections"] += 1

    def on_execute(_conn, _cursor, _statement, _parameters, _context, executemany):
        assert not executemany
        counts["statements"] += 1

    db.event.listen(storage._engine, "connect", on_connect)  # noqa: SLF001
    db.event.listen(storage._engine, "before_cursor_execute", on_execute)  # noqa: SLF001
    try:
        storage.store_event_batch(events)
    finally:
        db.event.remove(storage._engine, "connect", on_connect)  # noqa: SLF001
        db.event.remove(storage._engine, "before_cursor_execute", on_execute)  # noqa: SLF001
    return counts


def _batch(kind: str, assets: int, checks: int, partitions: int) -> list[EventLogEntry]:
    run_id = make_new_run_id()
    keys = PARTITIONS.get_partition_keys()[:partitions]
    materializations = [
        _planned_materialization(AssetKey([f"asset_{a}"]), run_id, T0 + i, partition)
        for a in range(assets)
        for i, partition in enumerate(keys)
    ]
    planned_checks = [
        _planned_check(AssetKey([f"asset_{c}"]), f"check_{c}", run_id, T0, keys)
        for c in range(checks)
    ]
    return {
        "materializations": materializations,
        "checks": planned_checks,
        "mixed": materializations + planned_checks,
    }[kind]


@pytest.mark.parametrize("cache", ["cold", "warm"])
@pytest.mark.parametrize("kind", ["materializations", "checks", "mixed"])
def test_batch_cost_does_not_grow_with_the_batch(conn_string, cache, kind):
    with _storage(conn_string) as storage:
        costs = []
        for shape in [(1, 2, 2), (5, 4, 10), (9, 12, 100)]:
            if cache == "cold":
                storage._secondary_index_cache.clear()  # noqa: SLF001
            else:
                storage.has_secondary_index(ASSET_KEY_INDEX_COLS)
            costs.append(_count_executions(storage, _batch(kind, *shape)))

        assert costs[0] == costs[1] == costs[2]
        assert costs[0]["connections"] == 1
