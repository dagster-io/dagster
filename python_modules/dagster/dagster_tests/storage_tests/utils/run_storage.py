import sys
import tempfile
import threading
import time
import unittest
from contextlib import contextmanager
from datetime import datetime, timedelta, timezone
from typing import TYPE_CHECKING, cast
from uuid import uuid4

import dagster as dg
import pytest
import sqlalchemy as db
import sqlalchemy.exc as db_exc
from dagster._core.errors import DagsterRunAlreadyExists, DagsterSnapshotDoesNotExist
from dagster._core.events import DagsterEvent, DagsterEventType, JobFailureData, RunFailureReason
from dagster._core.execution.backfill import BulkActionsFilter, BulkActionStatus, PartitionBackfill
from dagster._core.instance import InstanceType
from dagster._core.launcher.sync_in_memory_run_launcher import SyncInMemoryRunLauncher
from dagster._core.remote_origin import (
    ManagedGrpcPythonEnvCodeLocationOrigin,
    RemoteRepositoryOrigin,
)
from dagster._core.run_coordinator import DefaultRunCoordinator
from dagster._core.storage.dagster_run import DagsterRunStatus
from dagster._core.storage.event_log import InMemoryEventLogStorage
from dagster._core.storage.noop_compute_log_manager import NoOpComputeLogManager
from dagster._core.storage.root import LocalArtifactStorage
from dagster._core.storage.runs.base import RunStorage
from dagster._core.storage.runs.migration import REQUIRED_DATA_MIGRATIONS
from dagster._core.storage.runs.schema import RunTagsTable
from dagster._core.storage.runs.sql_run_storage import SqlRunStorage
from dagster._core.storage.sqlalchemy_compat import db_select
from dagster._core.storage.tags import (
    BACKFILL_ID_TAG,
    PARENT_RUN_ID_TAG,
    PARTITION_NAME_TAG,
    PARTITION_SET_TAG,
    REPOSITORY_LABEL_TAG,
    ROOT_RUN_ID_TAG,
    RUN_FAILURE_REASON_TAG,
)
from dagster._core.test_utils import freeze_time
from dagster._core.types.loadable_target_origin import LoadableTargetOrigin
from dagster._core.utils import make_new_run_id
from dagster._daemon.daemon import SensorDaemon
from dagster._daemon.types import DaemonHeartbeat
from dagster._serdes import serialize_pp
from dagster._time import create_datetime, datetime_from_timestamp
from dagster_shared import seven
from dagster_test.utils.data_factory import dagster_run as create_dagster_run
from sqlalchemy.sql.dml import (
    Insert as _SAInsert,
    Update as _SAUpdate,
)

win_py36 = seven.IS_WINDOWS and sys.version_info[0] == 3 and sys.version_info[1] == 6

if TYPE_CHECKING:
    from collections.abc import Callable


def _get_run_by_id(storage, run_id) -> dg.DagsterRun | None:
    records = storage.get_run_records(dg.RunsFilter(run_ids=[run_id]))
    if not records:
        return None
    return records[0].dagster_run


@contextmanager
def instance_for_storage(storage):
    with tempfile.TemporaryDirectory() as temp_dir:
        if storage.has_instance:
            yield storage._instance  # noqa: SLF001
        else:
            yield dg.DagsterInstance(
                instance_type=InstanceType.EPHEMERAL,
                local_artifact_storage=LocalArtifactStorage(temp_dir),
                run_storage=storage,
                event_storage=InMemoryEventLogStorage(),
                compute_log_manager=NoOpComputeLogManager(),
                run_coordinator=DefaultRunCoordinator(),
                run_launcher=SyncInMemoryRunLauncher(),
            )


def _ensure_unique_run_tags_index(sql_storage: "SqlRunStorage") -> None:
    # Fresh DBs do not carry the migration-047 unique index on run_tags (it
    # is created by Alembic migration 047), so create it here with raw DDL
    # to mirror a production database that went through the migration.
    # (Do not build a sqlalchemy Index against RunTagsTable: constructing
    # one mutates the shared table metadata, and a second test in the same
    # process would attach a duplicate index of the same name.)
    with sql_storage.connect() as conn:
        # Dialect.has_index does not exist on SQLAlchemy 1.3, so inspect
        # the table's indexes instead (available on 1.3, 1.4, and 2.x).
        index_names = {index["name"] for index in db.inspect(conn).get_indexes("run_tags")}
        if "idx_run_tags_run_id" not in index_names:
            if conn.dialect.name == "mysql":
                conn.execute(
                    db.text(
                        "CREATE UNIQUE INDEX idx_run_tags_run_id ON run_tags"
                        " (`key`(64), `value`(64), `run_id`(255))"
                    )
                )
            else:
                conn.execute(
                    db.text(
                        "CREATE UNIQUE INDEX idx_run_tags_run_id ON run_tags"
                        ' ("key", "value", "run_id")'
                    )
                )


def _run_tag_values(sql_storage: "SqlRunStorage", run_id: str, key: str):
    with sql_storage.connect() as conn:
        rows = conn.execute(
            db_select([RunTagsTable.c.value]).where(
                db.and_(
                    RunTagsTable.c.run_id == run_id,
                    RunTagsTable.c.key == key,
                )
            )
        ).fetchall()
    return sorted(row[0] for row in rows)


class _HookedConnection:
    """Wraps a SQLAlchemy connection to script writer interleavings.

    On Postgres/MySQL the interleaving writer would be a separate
    connection; on SQLite the same connection reproduces the exact
    statement ordering the recovery logic depends on, which is what
    these tests pin down.
    """

    def __init__(
        self,
        conn: "db.Connection",
        after_empty_update: "Callable[[db.Connection], None] | None" = None,
        before_insert: "Callable[[db.Connection, _SAInsert], None] | None" = None,
        on_insert_error: "Callable[[db.Connection], None] | None" = None,
    ):
        self._conn = conn
        self._after_empty_update = after_empty_update
        self._before_insert = before_insert
        self._on_insert_error = on_insert_error

    def execute(self, statement, *args, **kwargs):
        if (
            self._before_insert is not None
            and isinstance(statement, _SAInsert)
            and getattr(statement, "table", None) is RunTagsTable
        ):
            self._before_insert(self._conn, statement)
        try:
            result = self._conn.execute(statement, *args, **kwargs)
        except db_exc.IntegrityError:
            if (
                self._on_insert_error is not None
                and isinstance(statement, _SAInsert)
                and getattr(statement, "table", None) is RunTagsTable
            ):
                self._on_insert_error(self._conn)
            raise
        if (
            self._after_empty_update is not None
            and isinstance(statement, _SAUpdate)
            and getattr(statement, "table", None) is RunTagsTable
            and result.rowcount == 0
        ):
            self._after_empty_update(self._conn)
        return result

    def __getattr__(self, name):
        return getattr(self._conn, name)


class TestRunStorage:
    """You can extend this class to easily run these set of tests on any run storage. When extending,
    you simply need to override the `run_storage` fixture and return your implementation of
    `RunStorage`.

    For example:

    ```
    class TestMyStorageImplementation(TestRunStorage):
        __test__ = True

        @pytest.fixture(scope='function', name='storage')
        def run_storage(self):
            return MyStorageImplementation()
    ```
    """

    __test__ = False

    @pytest.fixture(name="storage", params=[])
    def run_storage(self, request):
        with request.param() as s:
            yield s

    @pytest.fixture(name="instance")
    def instance(self, request) -> dg.DagsterInstance | None:
        return None

    # Override for storages that are not allowed to delete runs
    def can_delete_runs(self):
        return True

    # Override for storages that support filtering backfills by tag
    def supports_backfill_tags_filtering_queries(self) -> bool:
        return False

    # Override for storages that support filtering backfills by job name
    def supports_backfill_job_name_filtering_queries(self) -> bool:
        return False

    # Override for storages that support filtering backfills by backfill id
    def supports_backfill_id_filtering_queries(self) -> bool:
        return False

    # Override for storages that support getting backfill counts
    def supports_backfills_count(self) -> bool:
        return False

    # Override for storages that support adding a historical run
    def supports_add_historical_run(self) -> bool:
        return False

    def get_backfills_and_assert_expected_count(self, storage, filters, expected_count):
        backfills = storage.get_backfills(filters)
        assert len(backfills) == expected_count
        if self.supports_backfills_count():
            count = storage.get_backfills_count(filters)
            assert len(backfills) == count
        return backfills

    @staticmethod
    def fake_repo_target(repo_name=None):
        name = repo_name or "fake_repo_name"
        return RemoteRepositoryOrigin(
            ManagedGrpcPythonEnvCodeLocationOrigin(
                LoadableTargetOrigin(
                    executable_path=sys.executable, module_name="fake", attribute="fake"
                ),
            ),
            name,
        )

    @classmethod
    def fake_job_origin(cls, job_name, repo_name=None):
        return cls.fake_repo_target(repo_name).get_job_origin(job_name)

    @classmethod
    def fake_partition_set_origin(cls, partition_set_name):
        return cls.fake_repo_target().get_partition_set_origin(partition_set_name)

    def test_basic_storage(self, storage):
        assert storage
        run_id = make_new_run_id()
        added = storage.add_run(
            create_dagster_run(run_id=run_id, job_name="some_pipeline", tags={"foo": "bar"})
        )
        assert added
        runs = storage.get_runs()
        assert len(runs) == 1
        run = runs[0]
        assert run.run_id == run_id
        assert run.job_name == "some_pipeline"
        assert run.tags
        assert run.tags.get("foo") == "bar"
        assert storage.has_run(run_id)
        fetched_run = _get_run_by_id(storage, run_id)
        assert fetched_run.run_id == run_id  # ty: ignore[missing-attribute, missing-union-attribute]
        assert fetched_run.job_name == "some_pipeline"  # ty: ignore[missing-attribute, missing-union-attribute]

    def test_clear(self, storage):
        if not self.can_delete_runs():
            pytest.skip("storage cannot delete")

        assert storage
        run_id = make_new_run_id()
        storage.add_run(create_dagster_run(run_id=run_id, job_name="some_pipeline"))
        assert len(storage.get_runs()) == 1
        storage.wipe()
        assert list(storage.get_runs()) == []

    def test_storage_telemetry(self, storage):
        assert storage
        storage_id = storage.get_run_storage_id()
        assert isinstance(storage_id, str)
        storage_id_again = storage.get_run_storage_id()
        assert storage_id == storage_id_again

    def test_fetch_by_job(self, storage):
        assert storage
        one = make_new_run_id()
        two = make_new_run_id()
        storage.add_run(create_dagster_run(run_id=one, job_name="some_pipeline"))
        storage.add_run(create_dagster_run(run_id=two, job_name="some_other_pipeline"))
        assert len(storage.get_runs()) == 2
        some_runs = storage.get_runs(dg.RunsFilter(job_name="some_pipeline"))
        assert len(some_runs) == 1
        assert some_runs[0].run_id == one

    def test_fetch_by_repo(self, storage):
        assert storage
        self._skip_in_memory(storage)

        one = make_new_run_id()
        two = make_new_run_id()
        job_name = "some_job"

        origin_one = self.fake_job_origin(job_name, "fake_repo_one")
        origin_two = self.fake_job_origin(job_name, "fake_repo_two")
        storage.add_run(
            create_dagster_run(run_id=one, job_name=job_name, remote_job_origin=origin_one)
        )
        storage.add_run(
            create_dagster_run(run_id=two, job_name=job_name, remote_job_origin=origin_two)
        )
        one_runs = storage.get_runs(
            dg.RunsFilter(tags={REPOSITORY_LABEL_TAG: "fake_repo_one@fake:fake"})
        )
        assert len(one_runs) == 1
        two_runs = storage.get_runs(
            dg.RunsFilter(tags={REPOSITORY_LABEL_TAG: "fake_repo_two@fake:fake"})
        )
        assert len(two_runs) == 1

    def test_fetch_by_snapshot_id(self, storage):
        assert storage
        job_def_a = dg.GraphDefinition(name="some_pipeline", node_defs=[]).to_job()
        job_def_b = dg.GraphDefinition(name="some_other_pipeline", node_defs=[]).to_job()
        job_snapshot_a = job_def_a.get_job_snapshot()
        job_snapshot_b = job_def_b.get_job_snapshot()
        job_snapshot_a_id = job_snapshot_a.snapshot_id
        job_snapshot_b_id = job_snapshot_b.snapshot_id

        assert storage.add_job_snapshot(job_snapshot_a) == job_snapshot_a_id
        assert storage.add_job_snapshot(job_snapshot_b) == job_snapshot_b_id

        one = make_new_run_id()
        two = make_new_run_id()
        storage.add_run(
            create_dagster_run(
                run_id=one,
                job_name="some_pipeline",
                job_snapshot_id=job_snapshot_a_id,
            )
        )
        storage.add_run(
            create_dagster_run(
                run_id=two,
                job_name="some_other_pipeline",
                job_snapshot_id=job_snapshot_b_id,
            )
        )
        assert len(storage.get_runs()) == 2
        runs_a = storage.get_runs(dg.RunsFilter(snapshot_id=job_snapshot_a_id))
        assert len(runs_a) == 1
        assert runs_a[0].run_id == one

        runs_b = storage.get_runs(dg.RunsFilter(snapshot_id=job_snapshot_b_id))
        assert len(runs_b) == 1
        assert runs_b[0].run_id == two

    def test_add_run_tags(self, storage: RunStorage):
        assert storage
        one = make_new_run_id()
        two = make_new_run_id()

        storage.add_run(create_dagster_run(run_id=one, job_name="foo"))
        storage.add_run(create_dagster_run(run_id=two, job_name="bar"))

        assert storage.get_run_tags(tag_keys=["tag1", "tag2"]) == []

        storage.add_run_tags(one, {"tag1": "val1", "tag2": "val2"})
        storage.add_run_tags(two, {"tag1": "val1"})

        assert storage.get_run_tags(tag_keys=["tag1", "tag2"]) == [
            ("tag1", {"val1"}),
            ("tag2", {"val2"}),
        ]

        # Adding both existing tags and a new tag
        storage.add_run_tags(one, {"tag1": "val2", "tag3": "val3"})

        test_run = _get_run_by_id(storage, one)
        assert test_run

        assert len(test_run.tags) == 3
        assert test_run.tags["tag1"] == "val2"
        assert test_run.tags["tag2"] == "val2"
        assert test_run.tags["tag3"] == "val3"

        assert storage.get_run_tags(tag_keys=["tag1", "tag2", "tag3"]) == [
            ("tag1", {"val1", "val2"}),
            ("tag2", {"val2"}),
            ("tag3", {"val3"}),
        ]

        # Adding only existing tags
        storage.add_run_tags(one, {"tag1": "val3"})

        test_run = _get_run_by_id(storage, one)
        assert test_run
        assert len(test_run.tags) == 3
        assert test_run.tags["tag1"] == "val3"
        assert test_run.tags["tag2"] == "val2"
        assert test_run.tags["tag3"] == "val3"

        assert storage.get_run_tags(tag_keys=["tag1", "tag2", "tag3"]) == [
            ("tag1", {"val1", "val3"}),
            ("tag2", {"val2"}),
            ("tag3", {"val3"}),
        ]

        # Adding only a new tag that wasn't there before
        storage.add_run_tags(one, {"tag4": "val4"})

        test_run = _get_run_by_id(storage, one)
        assert test_run

        assert len(test_run.tags) == 4
        assert test_run.tags["tag1"] == "val3"
        assert test_run.tags["tag2"] == "val2"
        assert test_run.tags["tag3"] == "val3"
        assert test_run.tags["tag4"] == "val4"

        assert storage.get_run_tags(tag_keys=["tag1", "tag2", "tag3", "tag4"]) == [
            ("tag1", {"val1", "val3"}),
            ("tag2", {"val2"}),
            ("tag3", {"val3"}),
            ("tag4", {"val4"}),
        ]

        test_run = _get_run_by_id(storage, one)
        assert test_run
        assert len(test_run.tags) == 4
        assert test_run.tags["tag1"] == "val3"
        assert test_run.tags["tag2"] == "val2"
        assert test_run.tags["tag3"] == "val3"
        assert test_run.tags["tag4"] == "val4"

        some_runs = storage.get_runs(dg.RunsFilter(tags={"tag3": "val3"}))

        assert len(some_runs) == 1
        assert some_runs[0].run_id == one

        runs_with_old_tag = storage.get_runs(dg.RunsFilter(tags={"tag1": "val1"}))
        assert len(runs_with_old_tag) == 1
        assert runs_with_old_tag[0].tags == {"tag1": "val1"}

        runs_with_new_tag = storage.get_runs(dg.RunsFilter(tags={"tag1": "val3"}))
        assert len(runs_with_new_tag) == 1
        assert runs_with_new_tag[0].tags == {
            "tag1": "val3",
            "tag2": "val2",
            "tag3": "val3",
            "tag4": "val4",
        }

    def test_add_run_tags_concurrent_same_tag(self, storage: RunStorage):
        # Regression test for https://github.com/dagster-io/dagster/issues/34436:
        # concurrent add_run_tags calls for the same tag raised UniqueViolation
        # on idx_run_tags_run_id.
        sql_storage = cast(
            "SqlRunStorage",
            storage if hasattr(storage, "connect") else getattr(storage, "_storage").run_storage,
        )
        _ensure_unique_run_tags_index(sql_storage)

        def _tag_values(run_id: str, key: str):
            return _run_tag_values(sql_storage, run_id, key)

        def _insert_tag_row(run_id: str, key: str, value: str):
            # A concurrent writer's committed tag row. The run_body still has
            # no such tag, so a later add_run_tags call reads a stale view of
            # the run's tags and classifies the key as new.
            with sql_storage.connect() as conn:
                conn.execute(RunTagsTable.insert().values(run_id=run_id, key=key, value=value))

        # Same value, stale read: the second write must be a no-op, not an
        # IntegrityError.
        one = make_new_run_id()
        storage.add_run(create_dagster_run(run_id=one, job_name="foo"))
        _insert_tag_row(one, "tag1", "val1")
        storage.add_run_tags(one, {"tag1": "val1"})
        assert _tag_values(one, "tag1") == ["val1"]

        # Differing value, stale read: exactly one row with the last value.
        two = make_new_run_id()
        storage.add_run(create_dagster_run(run_id=two, job_name="foo"))
        _insert_tag_row(two, "tag1", "val1")
        storage.add_run_tags(two, {"tag1": "val2"})
        assert _tag_values(two, "tag1") == ["val2"]

        # Two threads adding the same new tag at the same time.
        three = make_new_run_id()
        storage.add_run(create_dagster_run(run_id=three, job_name="foo"))
        barrier = threading.Barrier(2)
        errors = []

        def _add_tags():
            barrier.wait(timeout=60)
            for attempt in range(5):
                try:
                    storage.add_run_tags(three, {"tag1": "val1"})
                    return
                except Exception as exc:
                    # Shared-cache SQLite reports SQLITE_LOCKED ("database
                    # table is locked") instead of waiting when two
                    # connections write the same table; retry briefly. The
                    # IntegrityError this test guards against is not retried.
                    if "locked" in str(exc) and attempt < 4:
                        time.sleep(0.05)
                        continue
                    errors.append(exc)
                    return

        threads = [threading.Thread(target=_add_tags) for _ in range(2)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(timeout=60)
        assert not errors
        assert _tag_values(three, "tag1") == ["val1"]

    def test_add_run_tags_concurrent_value_change_recovery(self, storage: RunStorage):
        # Regression test for the independent-review finding on
        # https://github.com/dagster-io/dagster/issues/34436: after writer A's
        # INSERT fails, a third writer can change the row's value before A's
        # recovery runs. Recovery must leave exactly one row with the value A
        # asked for, never zero rows.
        sql_storage = cast(
            "SqlRunStorage",
            storage if hasattr(storage, "connect") else getattr(storage, "_storage").run_storage,
        )
        _ensure_unique_run_tags_index(sql_storage)

        run_id = make_new_run_id()
        storage.add_run(create_dagster_run(run_id=run_id, job_name="foo"))

        fired = {"b": False, "c": False}

        def _writer_b(conn):
            # Writer B inserts the tag just before A's batch INSERT runs,
            # so A's INSERT raises IntegrityError.
            conn.execute(RunTagsTable.insert().values(run_id=run_id, key="tag1", value="val1"))
            fired["b"] = True

        def _writer_c(conn):
            # Writer C changes the row's value after A's INSERT failed and
            # before A's recovery runs.
            conn.execute(
                RunTagsTable.update()
                .where(
                    db.and_(
                        RunTagsTable.c.run_id == run_id,
                        RunTagsTable.c.key == "tag1",
                    )
                )
                .values(value="val2")
            )
            fired["c"] = True

        def _maybe_writer_b(conn, statement=None):
            if not fired["b"]:
                _writer_b(conn)

        def _maybe_writer_c(conn):
            if not fired["c"]:
                _writer_c(conn)

        orig_connect = sql_storage.connect

        @contextmanager
        def _hooked_connect():
            with orig_connect() as real_conn:
                yield _HookedConnection(
                    real_conn,
                    before_insert=_maybe_writer_b,
                    on_insert_error=_maybe_writer_c,
                )

        try:
            sql_storage.connect = _hooked_connect
            storage.add_run_tags(run_id, {"tag1": "val1"})
        finally:
            sql_storage.connect = orig_connect

        assert fired["b"] and fired["c"]
        assert _run_tag_values(sql_storage, run_id, "tag1") == ["val1"]

    def test_add_run_tags_upsert_insert_error_recovery(self, storage: RunStorage):
        # Regression test for Greptile P2 on
        # https://github.com/dagster-io/dagster/pull/34439: the batch case
        # above no longer reaches the INSERT-error recovery inside
        # _upsert_run_tag, so this case drives the helper directly. Writer
        # B inserts after the helper's zero-row UPDATE and writer C changes
        # the value after the helper's failed INSERT; the batch INSERT is
        # failed once so the tag falls through to the per-tag cycle.
        sql_storage = cast(
            "SqlRunStorage",
            storage if hasattr(storage, "connect") else getattr(storage, "_storage").run_storage,
        )
        _ensure_unique_run_tags_index(sql_storage)

        run_id = make_new_run_id()
        storage.add_run(create_dagster_run(run_id=run_id, job_name="foo"))

        fired = {"batch": False, "b": False, "c": False}

        def _fail_batch_insert(conn, statement):
            if not fired["batch"]:
                fired["batch"] = True
                raise db_exc.IntegrityError(
                    "INSERT INTO run_tags (run_id, key, value) VALUES (?, ?, ?)",
                    None,
                    Exception(
                        "UNIQUE constraint failed: run_tags.key, run_tags.value, run_tags.run_id"
                    ),
                )

        def _writer_b(conn):
            # Writer B inserts the tag between A's UPDATE (0 rows) and A's
            # INSERT, so A's INSERT raises IntegrityError.
            conn.execute(RunTagsTable.insert().values(run_id=run_id, key="tag1", value="val1"))
            fired["b"] = True

        def _writer_c(conn):
            # Writer C changes the row's value after A's INSERT failed and
            # before A's recovery runs.
            conn.execute(
                RunTagsTable.update()
                .where(
                    db.and_(
                        RunTagsTable.c.run_id == run_id,
                        RunTagsTable.c.key == "tag1",
                    )
                )
                .values(value="val2")
            )
            fired["c"] = True

        def _maybe_writer_b(conn):
            if not fired["b"]:
                _writer_b(conn)

        def _maybe_writer_c(conn):
            if not fired["c"]:
                _writer_c(conn)

        orig_connect = sql_storage.connect

        @contextmanager
        def _hooked_connect():
            with orig_connect() as real_conn:
                yield _HookedConnection(
                    real_conn,
                    before_insert=_fail_batch_insert,
                    after_empty_update=_maybe_writer_b,
                    on_insert_error=_maybe_writer_c,
                )

        try:
            sql_storage.connect = _hooked_connect
            storage.add_run_tags(run_id, {"tag1": "val1"})
        finally:
            sql_storage.connect = orig_connect

        assert fired["batch"] and fired["b"] and fired["c"]
        assert _run_tag_values(sql_storage, run_id, "tag1") == ["val1"]

    def test_add_run_tags_prefix_collision_not_swallowed(self, storage: RunStorage):
        # Regression test for the independent-review finding on
        # https://github.com/dagster-io/dagster/issues/34436: on MySQL,
        # migration 047's index is a prefix index (key(64), value(64)), so
        # two distinct keys sharing the first 64 characters collide and the
        # INSERT raises IntegrityError even though the exact requested row
        # does not exist. add_run_tags must re-raise that error instead of
        # swallowing it. There is no MySQL server in this environment, so
        # the collision is simulated by failing the run_tags INSERT with a
        # fabricated IntegrityError; the production code's decision depends
        # only on the exact-row check that follows it.
        sql_storage = cast(
            "SqlRunStorage",
            storage if hasattr(storage, "connect") else getattr(storage, "_storage").run_storage,
        )
        _ensure_unique_run_tags_index(sql_storage)

        run_id = make_new_run_id()
        storage.add_run(create_dagster_run(run_id=run_id, job_name="foo"))

        def _fail_insert(conn, statement):
            raise db_exc.IntegrityError(
                "INSERT INTO run_tags (run_id, key, value) VALUES (?, ?, ?)",
                None,
                Exception(
                    "UNIQUE constraint failed: run_tags.key, run_tags.value, run_tags.run_id"
                ),
            )

        orig_connect = sql_storage.connect

        @contextmanager
        def _hooked_connect():
            with orig_connect() as real_conn:
                yield _HookedConnection(real_conn, before_insert=_fail_insert)

        try:
            sql_storage.connect = _hooked_connect
            with pytest.raises(db_exc.IntegrityError):
                storage.add_run_tags(run_id, {"tag1": "val1"})
        finally:
            sql_storage.connect = orig_connect

        assert _run_tag_values(sql_storage, run_id, "tag1") == []

    def test_add_run_tags_batch_insert_single_statement(self, storage: RunStorage):
        # Regression test for Greptile P2 on
        # https://github.com/dagster-io/dagster/pull/34439: adding many new
        # tags must batch them into a single INSERT statement instead of
        # one statement per tag.
        sql_storage = cast(
            "SqlRunStorage",
            storage if hasattr(storage, "connect") else getattr(storage, "_storage").run_storage,
        )
        _ensure_unique_run_tags_index(sql_storage)

        run_id = make_new_run_id()
        storage.add_run(create_dagster_run(run_id=run_id, job_name="foo"))

        insert_statements = []

        orig_connect = sql_storage.connect

        @contextmanager
        def _hooked_connect():
            with orig_connect() as real_conn:
                yield _HookedConnection(
                    real_conn,
                    before_insert=lambda conn, statement: insert_statements.append(statement),
                )

        try:
            sql_storage.connect = _hooked_connect
            storage.add_run_tags(run_id, {f"tag{i}": f"val{i}" for i in range(10)})
        finally:
            sql_storage.connect = orig_connect

        assert len(insert_statements) == 1
        for i in range(10):
            assert _run_tag_values(sql_storage, run_id, f"tag{i}") == [f"val{i}"]

    def test_add_run_tags_batch_insert_chunks_large_tag_map(self, storage: RunStorage):
        # Regression test for Greptile P1 on
        # https://github.com/dagster-io/dagster/pull/34439: SQLite caps a
        # statement at 999 bound variables, so a large tag map must be
        # split across several INSERT statements instead of one.
        sql_storage = cast(
            "SqlRunStorage",
            storage if hasattr(storage, "connect") else getattr(storage, "_storage").run_storage,
        )
        _ensure_unique_run_tags_index(sql_storage)

        run_id = make_new_run_id()
        storage.add_run(create_dagster_run(run_id=run_id, job_name="foo"))

        insert_statements = []

        orig_connect = sql_storage.connect

        @contextmanager
        def _hooked_connect():
            with orig_connect() as real_conn:
                yield _HookedConnection(
                    real_conn,
                    before_insert=lambda conn, statement: insert_statements.append(statement),
                )

        tags = {f"tag{i}": f"val{i}" for i in range(350)}
        try:
            sql_storage.connect = _hooked_connect
            storage.add_run_tags(run_id, tags)
        finally:
            sql_storage.connect = orig_connect

        assert len(insert_statements) == 2
        for key, value in tags.items():
            assert _run_tag_values(sql_storage, run_id, key) == [value]

    def test_get_run_tags(self, storage: RunStorage):
        one = make_new_run_id()
        two = make_new_run_id()
        storage.add_run(create_dagster_run(run_id=one, job_name="foo"))
        storage.add_run(create_dagster_run(run_id=two, job_name="foo"))
        storage.add_run_tags(
            one,
            {
                "tag1": "val1",
                "tag2": "val2",
                "tag3": "val3",
                "tag4": "val4",
                "x_1": "x_1",
                "x_2": "x_2",
            },
        )
        storage.add_run_tags(two, {"tag1": "val3"})

        # test getting run tag keys
        assert storage.get_run_tag_keys() == ["tag1", "tag2", "tag3", "tag4", "x_1", "x_2"]

        # test getting run tags with key filter
        assert storage.get_run_tags(tag_keys=["tag1"]) == [
            ("tag1", {"val1", "val3"}),
        ]
        assert storage.get_run_tags(tag_keys=["tag1", "tag2"]) == [
            ("tag1", {"val1", "val3"}),
            ("tag2", {"val2"}),
        ]

        # test getting run tags with prefix
        assert storage.get_run_tags(tag_keys=["x_1", "x_2"], value_prefix="x_") == [
            ("x_1", {"x_1"}),
            ("x_2", {"x_2"}),
        ]

        # test getting run tags with limit
        assert storage.get_run_tags(tag_keys=["tag1", "tag2"], limit=3) == [
            ("tag1", {"val1", "val3"}),
            ("tag2", {"val2"}),
        ]

        # empty tag_keys implies nothing instead of everything
        assert storage.get_run_tags(tag_keys=[]) == []

    def test_add_historical_run(self, storage):
        if not self.supports_add_historical_run():
            pytest.skip("Storage does not support adding a historical run")
        run = dg.DagsterRun(run_id=make_new_run_id(), job_name="some_job", tags={"foo": "bar"})
        storage.add_historical_run(run, datetime(2025, 1, 1, tzinfo=timezone.utc))
        record = storage.get_run_records()[0]
        assert record is not None
        assert record.dagster_run.tags == run.tags
        assert record.create_timestamp == datetime(2025, 1, 1, tzinfo=timezone.utc)
        run_tags = storage.get_run_tags(tag_keys=["foo"])
        assert len(run_tags) == 1
        assert run_tags[0][0] == "foo"
        assert run_tags[0][1] == {"bar"}

    def test_fetch_by_filter(self, storage):
        assert storage
        one = make_new_run_id()
        two = make_new_run_id()
        three = make_new_run_id()
        four = make_new_run_id()

        storage.add_run(
            create_dagster_run(
                run_id=one,
                job_name="some_pipeline",
                tags={"tag": "hello", "tag2": "world"},
                status=DagsterRunStatus.SUCCESS,
            )
        )
        storage.add_run(
            create_dagster_run(
                run_id=two,
                job_name="some_pipeline",
                tags={"tag": "hello"},
                status=DagsterRunStatus.FAILURE,
            ),
        )

        storage.add_run(
            create_dagster_run(
                run_id=three, job_name="other_pipeline", status=DagsterRunStatus.SUCCESS
            )
        )

        storage.add_run(
            create_dagster_run(
                run_id=four,
                job_name="some_other_pipeline",
                tags={"tag": "goodbye"},
                status=DagsterRunStatus.FAILURE,
            ),
        )

        assert len(storage.get_runs()) == 4

        run_ids_filter = dg.RunsFilter(run_ids=[one])
        some_runs = storage.get_runs(run_ids_filter)
        count = storage.get_runs_count(run_ids_filter)
        ids = storage.get_run_ids(run_ids_filter)
        assert len(some_runs) == 1
        assert count == 1
        assert some_runs[0].run_id == one
        assert ids == [one]

        job_name_filter = dg.RunsFilter(job_name="some_pipeline")
        some_runs = storage.get_runs(job_name_filter)
        count = storage.get_runs_count(job_name_filter)
        ids = storage.get_run_ids(job_name_filter)
        assert len(some_runs) == 2
        assert count == 2
        assert some_runs[0].run_id == two
        assert some_runs[1].run_id == one
        assert ids == [two, one]

        run_status_filter = dg.RunsFilter(statuses=[DagsterRunStatus.SUCCESS])
        some_runs = storage.get_runs(run_status_filter)
        count = storage.get_runs_count(run_status_filter)
        run_ids = storage.get_run_ids(run_status_filter)
        assert len(some_runs) == 2
        assert count == 2
        assert some_runs[0].run_id == three
        assert some_runs[1].run_id == one
        assert run_ids == [three, one]

        run_tags_filter = dg.RunsFilter(tags={"tag": "hello"})
        some_runs = storage.get_runs(run_tags_filter)
        count = storage.get_runs_count(run_tags_filter)
        run_ids = storage.get_run_ids(run_tags_filter)
        assert len(some_runs) == 2
        assert count == 2
        assert some_runs[0].run_id == two
        assert some_runs[1].run_id == one
        assert run_ids == [two, one]

        two_run_tags_filter = dg.RunsFilter(tags={"tag": "hello", "tag2": "world"})
        some_runs = storage.get_runs(two_run_tags_filter)
        count = storage.get_runs_count(two_run_tags_filter)
        run_ids = storage.get_run_ids(two_run_tags_filter)
        assert len(some_runs) == 1
        assert count == 1
        assert some_runs[0].run_id == one
        assert run_ids == [one]

        job_and_tags_filter = dg.RunsFilter(job_name="some_pipeline", tags={"tag": "hello"})
        some_runs = storage.get_runs(job_and_tags_filter)
        count = storage.get_runs_count(job_and_tags_filter)
        run_ids = storage.get_run_ids(job_and_tags_filter)
        assert len(some_runs) == 2
        assert count == 2
        assert some_runs[0].run_id == two
        assert some_runs[1].run_id == one
        assert run_ids == [two, one]

        multiple_tag_values_filter = dg.RunsFilter(tags={"tag": ["hello", "goodbye", "farewell"]})
        runs_with_multiple_tag_values = storage.get_runs(multiple_tag_values_filter)
        assert len(runs_with_multiple_tag_values) == 3
        assert runs_with_multiple_tag_values[0].run_id == four
        assert runs_with_multiple_tag_values[1].run_id == two
        assert runs_with_multiple_tag_values[2].run_id == one

        multiple_tags_values_filter = dg.RunsFilter(
            tags={"tag": ["hello", "goodbye", "farewell"], "tag2": "world"},
        )
        runs_with_multiple_tags_values = storage.get_runs(multiple_tags_values_filter)
        assert len(runs_with_multiple_tags_values) == 1
        assert runs_with_multiple_tags_values[0].run_id == one

        count_with_multiple_tag_values = storage.get_runs_count(multiple_tag_values_filter)
        assert count_with_multiple_tag_values == 3

        assert storage.get_run_ids(multiple_tag_values_filter) == [four, two, one]

        multiple_filters = dg.RunsFilter(
            job_name="some_pipeline",
            tags={"tag": "hello"},
            statuses=[DagsterRunStatus.SUCCESS],
        )
        some_runs = storage.get_runs(multiple_filters)
        count = storage.get_runs_count(multiple_filters)
        run_ids = storage.get_run_ids(multiple_filters)
        assert len(some_runs) == 1
        assert count == 1
        assert some_runs[0].run_id == one
        assert run_ids == [one]

        # All filters
        all_filters = dg.RunsFilter(
            run_ids=[one],
            job_name="some_pipeline",
            tags={"tag": "hello"},
            statuses=[DagsterRunStatus.SUCCESS],
        )
        some_runs = storage.get_runs(all_filters)
        count = storage.get_runs_count(all_filters)
        run_ids = storage.get_run_ids(all_filters)
        assert len(some_runs) == 1
        assert count == 1
        assert some_runs[0].run_id == one
        assert run_ids == [one]

        empty_filter = dg.RunsFilter()
        some_runs = storage.get_runs(empty_filter)
        count = storage.get_runs_count(empty_filter)
        run_ids = storage.get_run_ids(empty_filter)
        assert len(some_runs) == 4
        assert count == 4
        assert run_ids == [four, three, two, one]

    def test_fetch_count_by_tag(self, storage: RunStorage):
        assert storage
        one = make_new_run_id()
        two = make_new_run_id()
        three = make_new_run_id()
        storage.add_run(
            create_dagster_run(
                run_id=one,
                job_name="some_pipeline",
                tags={"mytag": "hello", "mytag2": "world"},
            )
        )
        storage.add_run(
            create_dagster_run(
                run_id=two,
                job_name="some_pipeline",
                tags={"mytag": "goodbye", "mytag2": "world"},
            )
        )
        storage.add_run(create_dagster_run(run_id=three, job_name="some_pipeline"))
        assert len(storage.get_runs()) == 3

        run_count = storage.get_runs_count(
            filters=dg.RunsFilter(tags={"mytag": "hello", "mytag2": "world"})
        )
        assert run_count == 1

        run_count = storage.get_runs_count(filters=dg.RunsFilter(tags={"mytag2": "world"}))
        assert run_count == 2

        run_count = storage.get_runs_count()
        assert run_count == 3

        assert storage.get_run_tags(tag_keys=["mytag", "mytag2"]) == [
            ("mytag", {"hello", "goodbye"}),
            ("mytag2", {"world"}),
        ]

    def test_fetch_by_tags(self, storage):
        assert storage
        one = make_new_run_id()
        two = make_new_run_id()
        three = make_new_run_id()
        storage.add_run(
            create_dagster_run(
                run_id=one,
                job_name="some_pipeline",
                tags={"mytag": "hello", "mytag2": "world"},
            )
        )
        storage.add_run(
            create_dagster_run(
                run_id=two,
                job_name="some_pipeline",
                tags={"mytag": "goodbye", "mytag2": "world"},
            )
        )
        storage.add_run(create_dagster_run(run_id=three, job_name="some_pipeline"))
        assert len(storage.get_runs()) == 3

        some_runs = storage.get_runs(dg.RunsFilter(tags={"mytag": "hello", "mytag2": "world"}))

        assert len(some_runs) == 1
        assert some_runs[0].run_id == one

        some_runs = storage.get_runs(dg.RunsFilter(tags={"mytag2": "world"}))
        assert len(some_runs) == 2
        assert some_runs[0].run_id == two
        assert some_runs[1].run_id == one

        some_runs = storage.get_runs(dg.RunsFilter(tags={}))
        assert len(some_runs) == 3

    def test_paginated_fetch(self, storage):
        assert storage
        one, two, three = [make_new_run_id(), make_new_run_id(), make_new_run_id()]
        storage.add_run(
            create_dagster_run(run_id=one, job_name="some_pipeline", tags={"mytag": "hello"})
        )
        storage.add_run(
            create_dagster_run(run_id=two, job_name="some_pipeline", tags={"mytag": "hello"})
        )
        storage.add_run(
            create_dagster_run(run_id=three, job_name="some_pipeline", tags={"mytag": "hello"})
        )

        all_runs = storage.get_runs()
        assert len(all_runs) == 3
        assert storage.get_run_ids() == [three, two, one]
        sliced_runs = storage.get_runs(cursor=three, limit=1)
        assert len(sliced_runs) == 1
        assert sliced_runs[0].run_id == two
        assert storage.get_run_ids(cursor=three, limit=1) == [two]

        all_runs = storage.get_runs(dg.RunsFilter(job_name="some_pipeline"))
        assert len(all_runs) == 3
        assert storage.get_run_ids(dg.RunsFilter(job_name="some_pipeline")) == [three, two, one]
        sliced_runs = storage.get_runs(
            dg.RunsFilter(job_name="some_pipeline"), cursor=three, limit=1
        )
        assert len(sliced_runs) == 1
        assert sliced_runs[0].run_id == two
        assert storage.get_run_ids(
            dg.RunsFilter(job_name="some_pipeline"), cursor=three, limit=1
        ) == [two]

        all_runs = storage.get_runs(dg.RunsFilter(tags={"mytag": "hello"}))
        assert len(all_runs) == 3
        assert storage.get_run_ids(dg.RunsFilter(tags={"mytag": "hello"})) == [three, two, one]
        sliced_runs = storage.get_runs(
            dg.RunsFilter(tags={"mytag": "hello"}), cursor=three, limit=1
        )
        assert len(sliced_runs) == 1
        assert sliced_runs[0].run_id == two
        assert storage.get_run_ids(
            dg.RunsFilter(tags={"mytag": "hello"}), cursor=three, limit=1
        ) == [two]

    def test_get_run_ids(self, storage):
        assert storage

        one, two, three = [make_new_run_id(), make_new_run_id(), make_new_run_id()]
        storage.add_run(
            create_dagster_run(run_id=one, job_name="some_pipeline", tags={"mytag": "hello"})
        )
        storage.add_run(
            create_dagster_run(run_id=two, job_name="some_pipeline", tags={"mytag": "hello"})
        )
        storage.add_run(
            create_dagster_run(run_id=three, job_name="some_pipeline", tags={"mytag": "hello"})
        )

        assert storage.get_run_ids(dg.RunsFilter(job_name="some_pipeline")) == [three, two, one]
        assert storage.get_run_ids(dg.RunsFilter(job_name="some_pipeline"), limit=1) == [three]

    def test_fetch_by_status(self, storage):
        assert storage
        one = make_new_run_id()
        two = make_new_run_id()
        three = make_new_run_id()
        four = make_new_run_id()
        storage.add_run(
            create_dagster_run(
                run_id=one, job_name="some_pipeline", status=DagsterRunStatus.NOT_STARTED
            )
        )
        storage.add_run(
            create_dagster_run(
                run_id=two, job_name="some_pipeline", status=DagsterRunStatus.STARTED
            )
        )
        storage.add_run(
            create_dagster_run(
                run_id=three, job_name="some_pipeline", status=DagsterRunStatus.STARTED
            )
        )
        storage.add_run(
            create_dagster_run(
                run_id=four, job_name="some_pipeline", status=DagsterRunStatus.FAILURE
            )
        )

        assert {
            run.run_id
            for run in storage.get_runs(dg.RunsFilter(statuses=[DagsterRunStatus.NOT_STARTED]))
        } == {one}

        assert {
            run.run_id
            for run in storage.get_runs(dg.RunsFilter(statuses=[DagsterRunStatus.STARTED]))
        } == {
            two,
            three,
        }

        assert {
            run.run_id
            for run in storage.get_runs(dg.RunsFilter(statuses=[DagsterRunStatus.FAILURE]))
        } == {four}

        assert {
            run.run_id
            for run in storage.get_runs(dg.RunsFilter(statuses=[DagsterRunStatus.SUCCESS]))
        } == set()

    def test_failure_event_updates_tags(self, storage, instance):
        assert storage
        one = make_new_run_id()
        storage.add_run(
            create_dagster_run(
                run_id=one, job_name="some_pipeline", status=DagsterRunStatus.STARTED
            )
        )
        instance.handle_new_event(
            self._get_run_event_entry(
                dg.DagsterEvent(
                    message="a message",
                    event_type_value=DagsterEventType.PIPELINE_FAILURE.value,
                    job_name="some_pipeline",
                    event_specific_data=JobFailureData(
                        error=None, failure_reason=RunFailureReason.RUN_EXCEPTION
                    ),
                ),
                one,  # fail one after two has fails and three has succeeded
            )
        )

        run = _get_run_by_id(storage, one)
        assert run.tags[RUN_FAILURE_REASON_TAG] == RunFailureReason.RUN_EXCEPTION.value  # ty: ignore[missing-attribute, missing-union-attribute]

    def _get_run_event_entry(self, dagster_event: DagsterEvent, run_id: str):
        return dg.EventLogEntry(
            error_info=None,
            level="debug",
            user_message="",
            run_id=run_id,
            timestamp=time.time(),
            dagster_event=dagster_event,
        )

    def test_get_run_records(self, storage, instance):
        assert storage
        [one, two, three] = [make_new_run_id() for _ in range(3)]
        storage.add_run(
            create_dagster_run(
                run_id=one, job_name="some_pipeline", status=DagsterRunStatus.STARTED
            )
        )
        storage.add_run(
            create_dagster_run(
                run_id=two, job_name="some_pipeline", status=DagsterRunStatus.STARTED
            )
        )
        storage.add_run(
            create_dagster_run(
                run_id=three, job_name="some_pipeline", status=DagsterRunStatus.STARTED
            )
        )
        instance.handle_new_event(
            self._get_run_event_entry(
                dg.DagsterEvent(
                    message="a message",
                    event_type_value=DagsterEventType.PIPELINE_SUCCESS.value,
                    job_name="some_pipeline",
                ),
                three,
            )
        )
        instance.handle_new_event(
            self._get_run_event_entry(
                dg.DagsterEvent(
                    message="a message",
                    event_type_value=DagsterEventType.PIPELINE_SUCCESS.value,
                    job_name="some_pipeline",
                ),
                two,
            )
        )
        instance.handle_new_event(
            self._get_run_event_entry(
                dg.DagsterEvent(
                    message="a message",
                    event_type_value=DagsterEventType.PIPELINE_SUCCESS.value,
                    job_name="some_pipeline",
                ),
                one,
            )
        )

        def _run_ids(records):
            return [record.dagster_run.run_id for record in records]

        assert _run_ids(storage.get_run_records()) == [three, two, one]
        assert _run_ids(storage.get_run_records(ascending=True)) == [one, two, three]
        assert _run_ids(storage.get_run_records(cursor=two)) == [one]
        assert _run_ids(storage.get_run_records(cursor=two, ascending=True)) == [three]
        assert _run_ids(storage.get_run_records(limit=1)) == [three]
        assert _run_ids(storage.get_run_records(cursor=three, limit=1)) == [two]
        assert _run_ids(storage.get_run_records(cursor=one, limit=1, ascending=True)) == [two]

    def test_fetch_records_by_update_timestamp(self, storage, instance):
        assert storage
        self._skip_in_memory(storage)

        one = make_new_run_id()
        two = make_new_run_id()
        three = make_new_run_id()
        storage.add_run(
            create_dagster_run(
                run_id=one, job_name="some_pipeline", status=DagsterRunStatus.STARTED
            )
        )
        storage.add_run(
            create_dagster_run(
                run_id=two, job_name="some_pipeline", status=DagsterRunStatus.FAILURE
            )
        )
        storage.add_run(
            create_dagster_run(
                run_id=three, job_name="some_pipeline", status=DagsterRunStatus.STARTED
            )
        )
        instance.handle_new_event(
            self._get_run_event_entry(
                dg.DagsterEvent(
                    message="a message",
                    event_type_value=DagsterEventType.PIPELINE_SUCCESS.value,
                    job_name="some_pipeline",
                ),
                three,  # three succeeds
            ),
        )
        instance.handle_new_event(
            self._get_run_event_entry(
                dg.DagsterEvent(
                    message="a message",
                    event_type_value=DagsterEventType.PIPELINE_FAILURE.value,
                    job_name="some_pipeline",
                ),
                one,  # fail one after two has fails and three has succeeded
            )
        )

        record_two = storage.get_run_records(
            filters=dg.RunsFilter(run_ids=[two], updated_after=datetime(2020, 1, 1))
        )[0]
        run_two_update_timestamp = record_two.update_timestamp
        record_three = storage.get_run_records(filters=dg.RunsFilter(run_ids=[three]))[0]
        record_one = storage.get_run_records(
            filters=dg.RunsFilter(run_ids=[one], updated_after=datetime(2020, 1, 1))
        )[0]
        run_one_update_timestamp = record_one.update_timestamp

        assert [
            record.dagster_run.run_id
            for record in storage.get_run_records(
                filters=dg.RunsFilter(updated_after=run_two_update_timestamp),
                order_by="update_timestamp",
                ascending=True,
            )
        ] == [three, one]

        assert [
            record.dagster_run.run_id
            for record in storage.get_run_records(
                filters=dg.RunsFilter(
                    updated_after=run_two_update_timestamp,
                    updated_before=run_one_update_timestamp,
                ),
                order_by="update_timestamp",
                ascending=True,
            )
        ] == [three]

        assert [
            record.dagster_run.run_id
            for record in storage.get_run_records(
                filters=dg.RunsFilter(
                    statuses=[DagsterRunStatus.FAILURE], updated_after=run_two_update_timestamp
                ),
            )
        ] == [one]

        assert [
            record.dagster_run.run_id
            for record in storage.get_run_records(
                filters=dg.RunsFilter(updated_before=record_three.update_timestamp)
            )
        ] == [two]

    def test_fetch_records_by_create_timestamp(self, storage):
        assert storage
        self._skip_in_memory(storage)

        one = make_new_run_id()
        two = make_new_run_id()
        three = make_new_run_id()
        storage.add_run(
            create_dagster_run(
                run_id=one, job_name="some_pipeline", status=DagsterRunStatus.STARTED
            )
        )
        time.sleep(2)
        storage.add_run(
            create_dagster_run(
                run_id=two, job_name="some_pipeline", status=DagsterRunStatus.STARTED
            )
        )
        time.sleep(2)
        storage.add_run(
            create_dagster_run(
                run_id=three, job_name="some_pipeline", status=DagsterRunStatus.STARTED
            )
        )
        records = storage.get_run_records()
        assert len(records) == 3
        run_two_create_timestamp = records[1].create_timestamp

        assert [
            record.dagster_run.run_id
            for record in storage.get_run_records(
                filters=dg.RunsFilter(
                    created_after=run_two_create_timestamp + timedelta(seconds=1)
                ),
            )
        ] == [three]
        assert [
            record.dagster_run.run_id
            for record in storage.get_run_records(
                filters=dg.RunsFilter(
                    created_before=run_two_create_timestamp - timedelta(seconds=1)
                ),
            )
        ] == [one]

    def test_fetch_by_status_cursored(self, storage):
        assert storage
        one = make_new_run_id()
        two = make_new_run_id()
        three = make_new_run_id()
        four = make_new_run_id()
        storage.add_run(
            create_dagster_run(
                run_id=one, job_name="some_pipeline", status=DagsterRunStatus.STARTED
            )
        )
        storage.add_run(
            create_dagster_run(
                run_id=two, job_name="some_pipeline", status=DagsterRunStatus.STARTED
            )
        )
        storage.add_run(
            create_dagster_run(
                run_id=three, job_name="some_pipeline", status=DagsterRunStatus.NOT_STARTED
            )
        )
        storage.add_run(
            create_dagster_run(
                run_id=four, job_name="some_pipeline", status=DagsterRunStatus.STARTED
            )
        )

        cursor_four_runs = storage.get_runs(
            dg.RunsFilter(statuses=[DagsterRunStatus.STARTED]), cursor=four
        )
        assert len(cursor_four_runs) == 2
        assert {run.run_id for run in cursor_four_runs} == {one, two}

        cursor_two_runs = storage.get_runs(
            dg.RunsFilter(statuses=[DagsterRunStatus.STARTED]), cursor=two
        )
        assert len(cursor_two_runs) == 1
        assert {run.run_id for run in cursor_two_runs} == {one}

        cursor_one_runs = storage.get_runs(
            dg.RunsFilter(statuses=[DagsterRunStatus.STARTED]), cursor=one
        )
        assert not cursor_one_runs

        cursor_four_limit_one = storage.get_runs(
            dg.RunsFilter(statuses=[DagsterRunStatus.STARTED]), cursor=four, limit=1
        )
        assert len(cursor_four_limit_one) == 1
        assert cursor_four_limit_one[0].run_id == two

    def test_delete(self, storage):
        if not self.can_delete_runs():
            pytest.skip("storage cannot delete runs")

        assert storage
        run_id = make_new_run_id()
        storage.add_run(create_dagster_run(run_id=run_id, job_name="some_pipeline"))
        assert len(storage.get_runs()) == 1
        storage.delete_run(run_id)
        assert list(storage.get_runs()) == []

    def test_delete_with_tags(self, storage: RunStorage):
        if not self.can_delete_runs():
            pytest.skip("storage cannot delete runs")

        assert storage
        run_id = make_new_run_id()
        storage.add_run(
            create_dagster_run(
                run_id=run_id,
                job_name="some_pipeline",
                tags={run_id: run_id},
            )
        )
        assert len(storage.get_runs()) == 1
        assert run_id in [key for key, value in storage.get_run_tags(tag_keys=[run_id])]
        storage.delete_run(run_id)
        assert list(storage.get_runs()) == []
        assert run_id not in [key for key, value in storage.get_run_tags(tag_keys=[run_id])]

    def test_wipe_tags(self, storage: RunStorage):
        if not self.can_delete_runs():
            pytest.skip("storage cannot delete")

        run_id = make_new_run_id()
        run = dg.DagsterRun(run_id=run_id, job_name="a_pipeline", tags={"foo": "bar"})

        storage.add_run(run)

        assert _get_run_by_id(storage, run_id) == run
        assert dict(storage.get_run_tags(tag_keys=["foo"])) == {"foo": {"bar"}}

        storage.wipe()
        assert list(storage.get_runs()) == []
        assert dict(storage.get_run_tags(tag_keys=["foo"])) == {}

    def test_write_conflicting_run_id(self, storage: RunStorage):
        double_run_id = make_new_run_id()
        job_def = dg.GraphDefinition(name="some_pipeline", node_defs=[]).to_job()

        run = dg.DagsterRun(run_id=double_run_id, job_name=job_def.name)

        assert storage.add_run(run)
        with pytest.raises(DagsterRunAlreadyExists):
            storage.add_run(run)

    def test_add_get_snapshot(self, storage):
        job_def = dg.GraphDefinition(name="some_pipeline", node_defs=[]).to_job()
        job_snapshot = job_def.get_job_snapshot()
        job_snapshot_id = job_snapshot.snapshot_id

        assert storage.add_job_snapshot(job_snapshot) == job_snapshot_id
        fetch_job_snapshot = storage.get_job_snapshot(job_snapshot_id)
        assert fetch_job_snapshot
        assert serialize_pp(fetch_job_snapshot) == serialize_pp(job_snapshot)
        assert storage.has_job_snapshot(job_snapshot_id)
        assert not storage.has_job_snapshot("nope")

    def test_single_write_read_with_snapshot(self, storage: RunStorage):
        run_with_snapshot_id = str(uuid4())
        job_def = dg.GraphDefinition(name="some_pipeline", node_defs=[]).to_job()

        job_snapshot = job_def.get_job_snapshot()

        job_snapshot_id = job_snapshot.snapshot_id

        run_with_snapshot = dg.DagsterRun(
            run_id=run_with_snapshot_id,
            job_name=job_def.name,
            job_snapshot_id=job_snapshot_id,
        )

        assert not storage.has_job_snapshot(job_snapshot_id)

        assert storage.add_job_snapshot(job_snapshot) == job_snapshot_id

        assert serialize_pp(storage.get_job_snapshot(job_snapshot_id)) == serialize_pp(job_snapshot)

        storage.add_run(run_with_snapshot)

        assert _get_run_by_id(storage, run_with_snapshot_id) == run_with_snapshot

        if self.can_delete_runs():
            storage.wipe()

            assert not storage.has_run(run_with_snapshot_id)

    def test_single_write_with_missing_snapshot(self, storage: RunStorage):
        run_with_snapshot_id = "lkasjdflkjasdf"
        job_def = dg.GraphDefinition(name="some_pipeline", node_defs=[]).to_job()

        run_with_missing_snapshot = dg.DagsterRun(
            run_id=run_with_snapshot_id,
            job_name=job_def.name,
            job_snapshot_id="nope",
        )

        with pytest.raises(DagsterSnapshotDoesNotExist):
            storage.add_run(run_with_missing_snapshot)

    def test_add_get_execution_snapshot(self, storage: RunStorage):
        from dagster._core.execution.api import create_execution_plan
        from dagster._core.snap import snapshot_from_execution_plan

        job_def = dg.GraphDefinition(name="some_pipeline", node_defs=[]).to_job()
        execution_plan = create_execution_plan(job_def)
        ep_snapshot = snapshot_from_execution_plan(execution_plan, job_def.get_job_snapshot_id())

        snapshot_id = storage.add_execution_plan_snapshot(ep_snapshot)
        fetched_ep_snapshot = storage.get_execution_plan_snapshot(snapshot_id)

        # idempotent
        assert storage.add_execution_plan_snapshot(ep_snapshot) == snapshot_id

        assert serialize_pp(fetched_ep_snapshot) == serialize_pp(ep_snapshot)
        assert storage.has_execution_plan_snapshot(snapshot_id)
        assert not storage.has_execution_plan_snapshot("nope")

    def test_fetch_run_filter(self, storage):
        assert storage
        one = make_new_run_id()
        two = make_new_run_id()

        storage.add_run(
            create_dagster_run(
                run_id=one,
                job_name="some_pipeline",
                status=DagsterRunStatus.SUCCESS,
            )
        )
        storage.add_run(
            create_dagster_run(
                run_id=two,
                job_name="some_pipeline",
                status=DagsterRunStatus.SUCCESS,
            ),
        )

        assert len(storage.get_runs()) == 2

        some_runs = storage.get_runs(dg.RunsFilter(run_ids=[one, two]))
        count = storage.get_runs_count(dg.RunsFilter(run_ids=[one, two]))
        assert len(some_runs) == 2
        assert count == 2

    def test_fetch_run_group(self, storage: RunStorage):
        assert storage
        root_run = create_dagster_run(run_id=make_new_run_id(), job_name="foo_job")
        runs = [root_run]

        # Create 3 children and 3 descendants of the rightmost child:
        #    root
        #   /  |  \
        # [0] [1] [2]
        #          |
        #         [a]
        #          |
        #         [b]
        #          |
        #         [c]

        runs.extend(
            create_dagster_run(
                run_id=make_new_run_id(),
                job_name="foo_job",
                root_run_id=root_run.run_id,
                parent_run_id=root_run.run_id,
                tags={PARENT_RUN_ID_TAG: root_run.run_id, ROOT_RUN_ID_TAG: root_run.run_id},
            )
            for _ in range(3)
        )
        for _ in range(3):
            # get root run id from the previous run if exists, otherwise use previous run's id
            root_run_id = runs[-1].root_run_id if runs[-1].root_run_id else runs[-1].run_id
            parent_run_id = runs[-1].run_id
            runs.append(
                create_dagster_run(
                    run_id=make_new_run_id(),
                    job_name="foo_job",
                    root_run_id=root_run_id,
                    parent_run_id=parent_run_id,
                    tags={PARENT_RUN_ID_TAG: parent_run_id, ROOT_RUN_ID_TAG: root_run_id},
                )
            )
        for run in runs:
            storage.add_run(run)

        run_group_one = storage.get_run_group(root_run.run_id)
        assert run_group_one

        assert len(run_group_one[1]) == 7

        run_group_two = storage.get_run_group(runs[-1].run_id)
        assert run_group_two

        assert len(run_group_two[1]) == 7

        # The order of runs in each run run group is not deterministic
        unittest.TestCase().assertCountEqual(run_group_one[0], run_group_two[0])
        unittest.TestCase().assertCountEqual(run_group_one[1], run_group_two[1])

    def test_fetch_run_group_not_found(self, storage: RunStorage):
        assert storage
        run = create_dagster_run(run_id=make_new_run_id(), job_name="foo_job")
        storage.add_run(run)

        with pytest.raises(dg.DagsterRunNotFoundError):
            storage.get_run_group(make_new_run_id())

    def test_partition_status(self, storage: RunStorage):
        one = create_dagster_run(
            run_id=make_new_run_id(),
            job_name="foo_job",
            status=DagsterRunStatus.FAILURE,
            tags={
                PARTITION_NAME_TAG: "one",
                PARTITION_SET_TAG: "foo_set",
            },
        )
        storage.add_run(one)
        two = create_dagster_run(
            run_id=make_new_run_id(),
            job_name="foo_job",
            status=DagsterRunStatus.FAILURE,
            tags={
                PARTITION_NAME_TAG: "two",
                PARTITION_SET_TAG: "foo_set",
            },
        )
        storage.add_run(two)
        two_retried = create_dagster_run(
            run_id=make_new_run_id(),
            job_name="foo_job",
            status=DagsterRunStatus.SUCCESS,
            tags={
                PARTITION_NAME_TAG: "two",
                PARTITION_SET_TAG: "foo_set",
            },
        )
        storage.add_run(two_retried)
        three = create_dagster_run(
            run_id=make_new_run_id(),
            job_name="foo_job",
            status=DagsterRunStatus.SUCCESS,
            tags={
                PARTITION_NAME_TAG: "three",
                PARTITION_SET_TAG: "foo_set",
            },
        )
        storage.add_run(three)
        wrong_job = create_dagster_run(
            run_id=make_new_run_id(),
            job_name="bar_job",
            status=DagsterRunStatus.SUCCESS,
            tags={
                PARTITION_NAME_TAG: "ignorable",
                PARTITION_SET_TAG: "foo_set",
            },
        )
        storage.add_run(wrong_job)
        partition_data = storage.get_run_partition_data(
            runs_filter=dg.RunsFilter(
                job_name="foo_job",
                tags={PARTITION_SET_TAG: "foo_set"},
            )
        )
        assert len(partition_data) == 3
        assert {_.partition for _ in partition_data} == {"one", "two", "three"}
        assert {_.run_id for _ in partition_data} == {one.run_id, two_retried.run_id, three.run_id}

    def _skip_in_memory(self, storage):
        from dagster._core.storage.runs import InMemoryRunStorage

        if isinstance(storage, InMemoryRunStorage):
            pytest.skip()

    def test_empty_heartbeat(self, storage):
        self._skip_in_memory(storage)

        assert storage.get_daemon_heartbeats() == {}

    def test_add_heartbeat(self, storage):
        self._skip_in_memory(storage)

        # test insert
        added_heartbeat = DaemonHeartbeat(
            timestamp=1000.0,
            daemon_type=SensorDaemon.daemon_type(),
            daemon_id=None,
            errors=[],
        )
        storage.add_daemon_heartbeat(added_heartbeat)
        assert len(storage.get_daemon_heartbeats()) == 1
        stored_heartbeat = storage.get_daemon_heartbeats()[SensorDaemon.daemon_type()]
        assert stored_heartbeat == added_heartbeat

        # test update
        second_added_heartbeat = DaemonHeartbeat(
            timestamp=2000.0,
            daemon_type=SensorDaemon.daemon_type(),
            daemon_id=None,
            errors=[],
        )
        storage.add_daemon_heartbeat(second_added_heartbeat)
        assert len(storage.get_daemon_heartbeats()) == 1
        stored_heartbeat = storage.get_daemon_heartbeats()[SensorDaemon.daemon_type()]
        assert stored_heartbeat == second_added_heartbeat

    def test_wipe_heartbeats(self, storage: RunStorage):
        self._skip_in_memory(storage)

        if not self.can_delete_runs():
            pytest.skip("storage cannot delete")

        added_heartbeat = DaemonHeartbeat(
            timestamp=1000.0,
            daemon_type=SensorDaemon.daemon_type(),
            daemon_id=None,
            errors=[],
        )
        storage.add_daemon_heartbeat(added_heartbeat)
        storage.wipe_daemon_heartbeats()

    def test_get_runs_not_in_backfills(self, storage: RunStorage):
        origin = self.fake_partition_set_origin("fake_partition_set")
        backfills = storage.get_backfills()
        assert len(backfills) == 0

        backfill = PartitionBackfill(
            "one",
            partition_set_origin=origin,
            status=BulkActionStatus.REQUESTED,
            partition_names=["a", "b", "c"],
            from_failure=False,
            tags={},
            backfill_timestamp=time.time(),
        )
        storage.add_backfill(backfill)
        run_in_backfill_id = make_new_run_id()
        storage.add_run(
            create_dagster_run(
                run_id=run_in_backfill_id,
                job_name="some_pipeline",
                status=DagsterRunStatus.SUCCESS,
                tags={BACKFILL_ID_TAG: backfill.backfill_id},
            )
        )
        run_not_in_backfill_id = make_new_run_id()
        storage.add_run(
            create_dagster_run(
                run_id=run_not_in_backfill_id,
                job_name="some_pipeline",
                status=DagsterRunStatus.SUCCESS,
            )
        )

        assert len(storage.get_runs()) == 2
        runs_not_in_backfill = storage.get_run_records(filters=dg.RunsFilter(exclude_subruns=True))
        assert len(runs_not_in_backfill) == 1
        assert runs_not_in_backfill[0].dagster_run.run_id == run_not_in_backfill_id

    def test_backfill(self, storage: RunStorage):
        origin = self.fake_partition_set_origin("fake_partition_set")
        backfills = storage.get_backfills()
        assert len(backfills) == 0

        one = PartitionBackfill(
            "one",
            partition_set_origin=origin,
            status=BulkActionStatus.REQUESTED,
            partition_names=["a", "b", "c"],
            from_failure=False,
            tags={},
            backfill_timestamp=time.time(),
        )
        storage.add_backfill(one)
        assert len(storage.get_backfills()) == 1
        # maintain a test that uses the old status parameter
        assert len(storage.get_backfills(status=BulkActionStatus.REQUESTED)) == 1
        backfill = storage.get_backfill(one.backfill_id)
        assert backfill == one

        storage.update_backfill(one.with_status(status=BulkActionStatus.COMPLETED_SUCCESS))
        assert len(storage.get_backfills()) == 1
        assert len(storage.get_backfills(status=BulkActionStatus.REQUESTED)) == 0

    def test_get_backfill_status(self, storage: RunStorage):
        origin = self.fake_partition_set_origin("fake_partition_set")
        assert storage.get_backfill_status("missing") is None

        one = PartitionBackfill(
            "one",
            partition_set_origin=origin,
            status=BulkActionStatus.REQUESTED,
            partition_names=["a", "b", "c"],
            from_failure=False,
            tags={},
            backfill_timestamp=time.time(),
        )

        def assert_status(status: BulkActionStatus) -> None:
            assert storage.get_backfill_status(one.backfill_id) == status
            backfill = storage.get_backfill(one.backfill_id)
            assert backfill and backfill.status == status

        storage.add_backfill(one)
        assert_status(BulkActionStatus.REQUESTED)

        for status in [BulkActionStatus.CANCELING, BulkActionStatus.COMPLETED_SUCCESS]:
            storage.update_backfill(one.with_status(status=status))
            assert_status(status)

    def test_backfill_status_filtering(self, storage: RunStorage):
        origin = self.fake_partition_set_origin("fake_partition_set")
        backfills = storage.get_backfills()
        assert len(backfills) == 0

        one = PartitionBackfill(
            "one",
            partition_set_origin=origin,
            status=BulkActionStatus.REQUESTED,
            partition_names=["a", "b", "c"],
            from_failure=False,
            tags={},
            backfill_timestamp=time.time(),
        )
        storage.add_backfill(one)
        requested_filters = BulkActionsFilter(statuses=[BulkActionStatus.REQUESTED])
        requested_backfills = self.get_backfills_and_assert_expected_count(
            storage, requested_filters, 1
        )

        assert requested_backfills[0] == one

        success_filters = BulkActionsFilter(statuses=[BulkActionStatus.COMPLETED_SUCCESS])
        self.get_backfills_and_assert_expected_count(storage, success_filters, 0)

        multi_filters = BulkActionsFilter(
            statuses=[BulkActionStatus.COMPLETED_SUCCESS, BulkActionStatus.REQUESTED]
        )
        self.get_backfills_and_assert_expected_count(storage, multi_filters, 1)

        storage.update_backfill(one.with_status(status=BulkActionStatus.COMPLETED_SUCCESS))
        one = storage.get_backfill(one.backfill_id)

        self.get_backfills_and_assert_expected_count(storage, requested_filters, 0)

        success_backfills = self.get_backfills_and_assert_expected_count(
            storage, success_filters, 1
        )
        assert success_backfills[0] == one

        self.get_backfills_and_assert_expected_count(storage, multi_filters, 1)

        two = PartitionBackfill(
            "two",
            partition_set_origin=origin,
            status=BulkActionStatus.REQUESTED,
            partition_names=["a", "b", "c"],
            from_failure=False,
            tags={},
            backfill_timestamp=time.time(),
        )
        storage.add_backfill(two)
        self.get_backfills_and_assert_expected_count(storage, multi_filters, 2)

    def test_backfill_selector_id_filtering(self, storage: RunStorage):
        origin = self.fake_partition_set_origin("fake_partition_set")
        other_origin = self.fake_partition_set_origin("other_partition_set")
        assert origin.get_selector_id() != other_origin.get_selector_id()

        one = PartitionBackfill(
            "one",
            partition_set_origin=origin,
            status=BulkActionStatus.REQUESTED,
            partition_names=["a", "b", "c"],
            from_failure=False,
            tags={},
            backfill_timestamp=time.time(),
        )
        two = PartitionBackfill(
            "two",
            partition_set_origin=other_origin,
            status=BulkActionStatus.REQUESTED,
            partition_names=["a", "b", "c"],
            from_failure=False,
            tags={},
            backfill_timestamp=time.time(),
        )
        storage.add_backfill(one)
        storage.add_backfill(two)

        one_filter = BulkActionsFilter(selector_id=origin.get_selector_id())
        matching = self.get_backfills_and_assert_expected_count(storage, one_filter, 1)
        assert matching[0].backfill_id == "one"

        other_filter = BulkActionsFilter(selector_id=other_origin.get_selector_id())
        matching = self.get_backfills_and_assert_expected_count(storage, other_filter, 1)
        assert matching[0].backfill_id == "two"

    def test_backfill_created_time_filtering(self, storage: RunStorage):
        origin = self.fake_partition_set_origin("fake_partition_set")
        backfills = storage.get_backfills()
        assert len(backfills) == 0

        all_backfills = []
        for i in range(5):
            backfill = PartitionBackfill(
                f"backfill_{i}",
                partition_set_origin=origin,
                status=BulkActionStatus.REQUESTED,
                partition_names=["a", "b", "c"],
                from_failure=False,
                tags={},
                backfill_timestamp=time.time(),
            )
            storage.add_backfill(backfill)
            all_backfills.append(backfill)

        created_before_filter = BulkActionsFilter(
            created_before=datetime_from_timestamp(all_backfills[2].backfill_timestamp)
        )
        created_before = self.get_backfills_and_assert_expected_count(
            storage, created_before_filter, 2
        )
        for backfill in created_before:
            assert backfill.backfill_timestamp < all_backfills[2].backfill_timestamp

        created_after_filter = BulkActionsFilter(
            created_after=datetime_from_timestamp(all_backfills[2].backfill_timestamp)
        )
        created_after = self.get_backfills_and_assert_expected_count(
            storage, created_after_filter, 2
        )
        for backfill in created_after:
            assert backfill.backfill_timestamp > all_backfills[2].backfill_timestamp

    def test_backfill_simple_tags_filtering(self, storage: RunStorage):
        if not self.supports_backfill_tags_filtering_queries():
            pytest.skip("storage does not support filtering backfills by tag")
        origin = self.fake_partition_set_origin("fake_partition_set")
        backfills = storage.get_backfills()
        assert len(backfills) == 0

        backfill = PartitionBackfill(
            "backfill_1",
            partition_set_origin=origin,
            status=BulkActionStatus.REQUESTED,
            partition_names=["a", "b", "c"],
            from_failure=False,
            tags={"foo": "bar", "letter": "z"},
            backfill_timestamp=time.time(),
        )
        storage.add_backfill(backfill)

        run_id = make_new_run_id()
        storage.add_run(
            create_dagster_run(
                run_id=run_id,
                job_name="some_pipeline",
                status=DagsterRunStatus.SUCCESS,
                tags={"foo": "bar", "letter": "z", BACKFILL_ID_TAG: backfill.backfill_id},
            )
        )

        foo_bar_filter = BulkActionsFilter(tags={"foo": "bar"})
        backfill_with_tags = self.get_backfills_and_assert_expected_count(
            storage, foo_bar_filter, 1
        )
        assert backfill_with_tags[0].backfill_id == backfill.backfill_id
        assert backfill_with_tags[0].tags == backfill.tags

        letter_filter = BulkActionsFilter(tags={"letter": ["x", "y", "z"]})
        backfill_with_tags = self.get_backfills_and_assert_expected_count(storage, letter_filter, 1)
        assert backfill_with_tags[0].backfill_id == backfill.backfill_id
        assert backfill_with_tags[0].tags == backfill.tags

        # test for a tag that doesn't exist
        not_present_filter = BulkActionsFilter(tags={"not": "present"})
        self.get_backfills_and_assert_expected_count(storage, not_present_filter, 0)

        wrong_value_filter = BulkActionsFilter(tags={"foo": "no"})
        self.get_backfills_and_assert_expected_count(storage, wrong_value_filter, 0)

    def test_backfill_tags_on_runs_not_backfills_filtering(self, storage: RunStorage):
        if not self.supports_backfill_tags_filtering_queries():
            pytest.skip("storage does not support filtering backfills by tag")
        origin = self.fake_partition_set_origin("fake_partition_set")
        backfills = storage.get_backfills()
        assert len(backfills) == 0

        backfill = PartitionBackfill(
            "backfill_1",
            partition_set_origin=origin,
            status=BulkActionStatus.REQUESTED,
            partition_names=["a", "b", "c"],
            from_failure=False,
            tags={"foo": "bar"},
            backfill_timestamp=time.time(),
        )
        storage.add_backfill(backfill)

        run_id = make_new_run_id()
        storage.add_run(
            create_dagster_run(
                run_id=run_id,
                job_name="some_pipeline",
                status=DagsterRunStatus.SUCCESS,
                tags={
                    "foo": "bar",
                    "baz": "qux",
                    "letter": "z",
                    BACKFILL_ID_TAG: backfill.backfill_id,
                },
            )
        )

        baz_filter = BulkActionsFilter(tags={"baz": "qux"})
        self.get_backfills_and_assert_expected_count(storage, baz_filter, 0)

        letter_filter = BulkActionsFilter(tags={"letter": ["x", "y", "z"]})
        self.get_backfills_and_assert_expected_count(storage, letter_filter, 0)

    def test_backfill_tags_filtering_multiple_results(self, storage: RunStorage):
        if not self.supports_backfill_tags_filtering_queries():
            pytest.skip("storage does not support filtering backfills by tag")
        origin = self.fake_partition_set_origin("fake_partition_set")
        backfills = storage.get_backfills()
        assert len(backfills) == 0

        all_backfills = []
        for i in range(3):
            shared_tags = {"foo": "bar", "iter": str(i), "even": str(i % 2 == 0)}
            backfill = PartitionBackfill(
                f"backfill_{i}",
                partition_set_origin=origin,
                status=BulkActionStatus.REQUESTED,
                partition_names=["a", "b", "c"],
                from_failure=False,
                tags=shared_tags,
                backfill_timestamp=time.time(),
            )
            storage.add_backfill(backfill)
            all_backfills.append(backfill)

            storage.add_run(
                create_dagster_run(
                    run_id=make_new_run_id(),
                    job_name="some_pipeline",
                    status=DagsterRunStatus.SUCCESS,
                    tags={**shared_tags, "letter": "z", BACKFILL_ID_TAG: backfill.backfill_id},
                )
            )

        foo_filter = BulkActionsFilter(tags={"foo": "bar"})
        self.get_backfills_and_assert_expected_count(storage, foo_filter, 3)

        letter_filter = BulkActionsFilter(tags={"letter": ["x", "y", "z"]})
        self.get_backfills_and_assert_expected_count(storage, letter_filter, 0)

        even_filter = BulkActionsFilter(tags={"even": "True"})
        self.get_backfills_and_assert_expected_count(storage, even_filter, 2)

        iter_filter = BulkActionsFilter(tags={"iter": ["1", "2"]})
        self.get_backfills_and_assert_expected_count(storage, iter_filter, 2)

        iter_even_filter = BulkActionsFilter(tags={"iter": ["1", "2"], "even": "True"})
        self.get_backfills_and_assert_expected_count(storage, iter_even_filter, 1)

        not_present_filter = BulkActionsFilter(tags={"not": "present"})
        self.get_backfills_and_assert_expected_count(storage, not_present_filter, 0)

    def test_backfill_simple_job_name_filtering(self, storage: RunStorage):
        if not self.supports_backfill_job_name_filtering_queries():
            pytest.skip("storage does not support filtering backfills by job_name")
        origin = self.fake_partition_set_origin("fake_partition_set")
        backfills = storage.get_backfills()
        assert len(backfills) == 0

        backfill = PartitionBackfill(
            "backfill_1",
            partition_set_origin=origin,
            status=BulkActionStatus.REQUESTED,
            partition_names=["a", "b", "c"],
            from_failure=False,
            tags={},
            backfill_timestamp=time.time(),
        )
        storage.add_backfill(backfill)

        run_id = make_new_run_id()
        storage.add_run(
            create_dagster_run(
                run_id=run_id,
                job_name="fake",
                status=DagsterRunStatus.SUCCESS,
                tags={BACKFILL_ID_TAG: backfill.backfill_id},
            )
        )

        # a run for a different job that is not part of a backfill
        storage.add_run(
            create_dagster_run(
                run_id=make_new_run_id(),
                job_name="a_different_pipeline",
                status=DagsterRunStatus.SUCCESS,
            )
        )

        backfills_for_job = self.get_backfills_and_assert_expected_count(
            storage, BulkActionsFilter(job_name="fake"), 1
        )
        assert backfills_for_job[0].backfill_id == backfill.backfill_id

        # test for a job_name that doesn't match
        self.get_backfills_and_assert_expected_count(
            storage, BulkActionsFilter(job_name="a_different_pipeline"), 0
        )

    def test_backfill_id_filtering(self, storage: RunStorage):
        if not self.supports_backfill_id_filtering_queries():
            pytest.skip("storage does not support filtering backfills by backfill id")
        origin = self.fake_partition_set_origin("fake_partition_set")
        backfills = storage.get_backfills()
        assert len(backfills) == 0

        backfill = PartitionBackfill(
            "backfill_1",
            partition_set_origin=origin,
            status=BulkActionStatus.REQUESTED,
            partition_names=["a", "b", "c"],
            from_failure=False,
            tags={},
            backfill_timestamp=time.time(),
        )
        storage.add_backfill(backfill)

        run_id = make_new_run_id()
        storage.add_run(
            create_dagster_run(
                run_id=run_id,
                job_name="fake",
                status=DagsterRunStatus.SUCCESS,
                tags={BACKFILL_ID_TAG: backfill.backfill_id},
            )
        )

        backfills_for_id = self.get_backfills_and_assert_expected_count(
            storage, BulkActionsFilter(backfill_ids=[backfill.backfill_id]), 1
        )
        assert backfills_for_id[0].backfill_id == backfill.backfill_id

    def test_secondary_index(self, storage):
        self._skip_in_memory(storage)

        if not isinstance(storage, SqlRunStorage):
            return

        for name in REQUIRED_DATA_MIGRATIONS.keys():
            assert storage.has_built_index(name)

    def test_handle_run_event_job_success_test(self, storage, instance):
        run_id = make_new_run_id()
        run_to_add = create_dagster_run(job_name="pipeline_name", run_id=run_id)
        storage.add_run(run_to_add)

        dagster_job_start_event = dg.DagsterEvent(
            message="a message",
            event_type_value=DagsterEventType.PIPELINE_START.value,
            job_name="pipeline_name",
            step_key=None,
            node_handle=None,
            step_kind_value=None,
            logging_tags=None,
        )

        instance.handle_new_event(self._get_run_event_entry(dagster_job_start_event, run_id))

        assert _get_run_by_id(storage, run_id).status == DagsterRunStatus.STARTED  # ty: ignore[missing-attribute, missing-union-attribute]

        instance.handle_new_event(
            self._get_run_event_entry(
                dg.DagsterEvent(
                    message="a message",
                    event_type_value=DagsterEventType.PIPELINE_SUCCESS.value,
                    job_name="pipeline_name",
                    step_key=None,
                    node_handle=None,
                    step_kind_value=None,
                    logging_tags=None,
                ),
                make_new_run_id(),  # diff run
            )
        )

        assert _get_run_by_id(storage, run_id).status == DagsterRunStatus.STARTED  # ty: ignore[missing-attribute, missing-union-attribute]

        instance.handle_new_event(
            self._get_run_event_entry(
                dg.DagsterEvent(
                    message="a message",
                    event_type_value=DagsterEventType.PIPELINE_SUCCESS.value,
                    job_name="pipeline_name",
                    step_key=None,
                    node_handle=None,
                    step_kind_value=None,
                    logging_tags=None,
                ),
                run_id,  # correct run
            )
        )

        assert _get_run_by_id(storage, run_id).status == DagsterRunStatus.SUCCESS  # ty: ignore[missing-attribute, missing-union-attribute]

    def test_handle_run_event_suspend_and_resume(self, storage, instance):
        run_id = make_new_run_id()
        storage.add_run(create_dagster_run(job_name="pipeline_name", run_id=run_id))

        def _report(event_type: DagsterEventType) -> None:
            instance.handle_new_event(
                self._get_run_event_entry(
                    dg.DagsterEvent(
                        message="a message",
                        event_type_value=event_type.value,
                        job_name="pipeline_name",
                        step_key=None,
                        node_handle=None,
                        step_kind_value=None,
                        logging_tags=None,
                    ),
                    run_id,
                )
            )

        def _record():
            return storage.get_run_records(dg.RunsFilter(run_ids=[run_id]))[0]

        _report(DagsterEventType.RUN_START)
        assert _record().dagster_run.status == DagsterRunStatus.STARTED
        start_time = _record().start_time

        _report(DagsterEventType.RUN_SUSPENDED)
        record = _record()
        assert record.dagster_run.status == DagsterRunStatus.SUSPENDED
        assert not record.dagster_run.is_finished
        assert record.end_time is None

        # Resuming does not restart the clock: start_time is set by RUN_START only.
        _report(DagsterEventType.RUN_RESUMED)
        record = _record()
        assert record.dagster_run.status == DagsterRunStatus.STARTED
        assert record.start_time == start_time

        _report(DagsterEventType.RUN_SUCCESS)
        assert _record().dagster_run.status == DagsterRunStatus.SUCCESS

    def test_report_dagster_event_if_status(self, storage, instance):
        run_id = make_new_run_id()
        storage.add_run(
            create_dagster_run(
                job_name="pipeline_name",
                run_id=run_id,
                status=DagsterRunStatus.STARTING,
                tags={"attempt": "2"},
            )
        )

        def _resume_if(status: DagsterRunStatus, tags: dict[str, str]) -> bool:
            return instance.report_dagster_event_if_status(
                DagsterEvent(
                    event_type_value=DagsterEventType.RUN_RESUMED.value,
                    job_name="pipeline_name",
                ),
                run_id,
                expected_status=status,
                expected_tags=tags,
            )

        def _resumed_count() -> int:
            return len(
                instance.get_records_for_run(run_id, of_type=DagsterEventType.RUN_RESUMED).records
            )

        assert not _resume_if(DagsterRunStatus.SUSPENDED, {"attempt": "2"})
        assert not _resume_if(DagsterRunStatus.STARTING, {"attempt": "1"})
        assert not _resume_if(DagsterRunStatus.STARTING, {"other": "2"})
        assert _get_run_by_id(storage, run_id).status == DagsterRunStatus.STARTING  # ty: ignore[missing-attribute, missing-union-attribute]
        assert _resumed_count() == 0

        assert _resume_if(DagsterRunStatus.STARTING, {"attempt": "2"})
        assert _get_run_by_id(storage, run_id).status == DagsterRunStatus.STARTED  # ty: ignore[missing-attribute, missing-union-attribute]
        assert _resumed_count() == 1

        # The first write moved the run to STARTED, so a second one with the same conditions
        # writes nothing.
        assert not _resume_if(DagsterRunStatus.STARTING, {"attempt": "2"})
        assert _resumed_count() == 1

    def test_run_record_stats(self, storage, instance):
        assert storage

        self._skip_in_memory(storage)

        run_id = make_new_run_id()
        run_to_add = create_dagster_run(job_name="pipeline_name", run_id=run_id)

        storage.add_run(run_to_add)

        run_record = storage.get_run_records(dg.RunsFilter(run_ids=[run_id]))[0]

        assert run_record.start_time is None
        assert run_record.end_time is None

        instance.handle_new_event(
            self._get_run_event_entry(
                dg.DagsterEvent(
                    message="a message",
                    event_type_value=DagsterEventType.PIPELINE_START.value,
                    job_name="pipeline_name",
                ),
                run_id,
            )
        )

        run_record = storage.get_run_records(dg.RunsFilter(run_ids=[run_id]))[0]

        assert run_record.start_time is not None
        assert run_record.end_time is None

        instance.handle_new_event(
            self._get_run_event_entry(
                dg.DagsterEvent(
                    message="a message",
                    event_type_value=DagsterEventType.PIPELINE_SUCCESS.value,
                    job_name="pipeline_name",
                ),
                run_id,
            )
        )

        run_record = storage.get_run_records(dg.RunsFilter(run_ids=[run_id]))[0]

        assert run_record.start_time is not None
        assert run_record.end_time is not None
        assert run_record.end_time >= run_record.start_time

    def test_run_record_timestamps(self, storage):
        assert storage

        self._skip_in_memory(storage)

        @dg.op
        def a():
            pass

        @dg.job
        def my_job():
            a()

        with instance_for_storage(storage) as instance:
            freeze_datetime = create_datetime(2019, 11, 2, 0, 0, 0)
            with freeze_time(freeze_datetime):
                result = my_job.execute_in_process(instance=instance)
                records = instance.get_run_records(filters=dg.RunsFilter(run_ids=[result.run_id]))
                assert len(records) == 1
                record = records[0]
                assert record.start_time == freeze_datetime.timestamp()
                assert record.end_time == freeze_datetime.timestamp()

    def test_migrate_repo(self, storage):
        assert storage
        self._skip_in_memory(storage)

        one = make_new_run_id()
        two = make_new_run_id()
        job_name = "some_job"

        origin_one = self.fake_job_origin(job_name, "fake_repo_one")
        origin_two = self.fake_job_origin(job_name, "fake_repo_two")
        storage.add_run(
            create_dagster_run(run_id=one, job_name=job_name, remote_job_origin=origin_one)
        )
        storage.add_run(
            create_dagster_run(run_id=two, job_name=job_name, remote_job_origin=origin_one)
        )

        one_runs = storage.get_runs(
            dg.RunsFilter(tags={REPOSITORY_LABEL_TAG: "fake_repo_one@fake:fake"})
        )
        assert len(one_runs) == 2
        two_runs = storage.get_runs(
            dg.RunsFilter(tags={REPOSITORY_LABEL_TAG: "fake_repo_two@fake:fake"})
        )
        assert len(two_runs) == 0

        # replace job origin for run one
        storage.replace_job_origin(one_runs[1], origin_two)

        one_runs = storage.get_runs(
            dg.RunsFilter(tags={REPOSITORY_LABEL_TAG: "fake_repo_one@fake:fake"})
        )
        assert len(one_runs) == 1
        two_runs = storage.get_runs(
            dg.RunsFilter(tags={REPOSITORY_LABEL_TAG: "fake_repo_two@fake:fake"})
        )
        assert len(two_runs) == 1
        assert two_runs[0].run_id == one
        assert two_runs[0].tags[REPOSITORY_LABEL_TAG] == "fake_repo_two@fake:fake"

    def test_alembic_stamp(self, storage):
        assert storage
        self._skip_in_memory(storage)
        alembic_version = storage.alembic_version()
        assert alembic_version is not None
        db_revision, head_revision = alembic_version
        assert db_revision == head_revision

    def test_pool_fetch(self, storage):
        assert storage

        @dg.op(pool="some_pool")
        def a():
            pass

        @dg.job
        def my_job():
            a()

        with instance_for_storage(storage) as instance:
            dagster_run = my_job.execute_in_process(instance=instance).dagster_run
            assert dagster_run.run_op_concurrency
            assert dagster_run.run_op_concurrency.all_pools == {"some_pool"}
            assert storage.get_run_ids(dg.RunsFilter(tags={".dagster/pool/some_pool": "true"})) == [
                dagster_run.run_id
            ]
