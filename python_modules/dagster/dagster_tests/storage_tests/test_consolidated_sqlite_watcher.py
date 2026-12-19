import tempfile
from types import SimpleNamespace
from unittest.mock import patch

from dagster._core.storage.event_log.sqlite.consolidated_sqlite_event_log import (
    ConsolidatedSqliteEventLogStorage,
)


def _make_record(entry: str, storage_id: int) -> SimpleNamespace:
    return SimpleNamespace(event_log_entry=entry, storage_id=storage_id)


def _create_storage(tmpdir: str) -> ConsolidatedSqliteEventLogStorage:
    return ConsolidatedSqliteEventLogStorage(tmpdir)


def test_end_watch_of_other_callback_does_not_raise_key_error():
    with (
        tempfile.TemporaryDirectory() as tmpdir,
        patch(
            "dagster._core.storage.event_log.sqlite.consolidated_sqlite_event_log.Observer",
        ),
    ):
        storage = _create_storage(tmpdir)
        try:
            seen = []

            def cb1(entry, cursor):
                seen.append(("cb1", entry))
                storage.end_watch("run-1", cb2)

            def cb2(entry, cursor):
                seen.append(("cb2", entry))

            storage.watch("run-1", None, cb1)
            storage.watch("run-1", None, cb2)
            storage.get_records_for_run = lambda run_id, cursor: SimpleNamespace(
                cursor="c1",
                records=[_make_record("e1", 1)],
            )

            storage.on_modified()
            assert seen == [("cb1", "e1")]

            storage.on_modified()
            assert seen == [("cb1", "e1"), ("cb1", "e1")]
        finally:
            storage.dispose()


def test_end_watch_during_get_records_does_not_resurrect_watcher():
    with (
        tempfile.TemporaryDirectory() as tmpdir,
        patch(
            "dagster._core.storage.event_log.sqlite.consolidated_sqlite_event_log.Observer",
        ),
    ):
        storage = _create_storage(tmpdir)
        try:
            seen = []
            calls = []

            def cb(entry, cursor):
                seen.append(entry)

            storage.watch("run-1", None, cb)

            def get_records_and_unsubscribe(run_id, cursor):
                calls.append(cursor)
                storage.end_watch(run_id, cb)
                return SimpleNamespace(cursor="c1", records=[_make_record("e1", 1)])

            storage.get_records_for_run = get_records_and_unsubscribe

            storage.on_modified()
            storage.on_modified()

            assert seen == []
            assert calls == [None]
        finally:
            storage.dispose()


def test_end_watch_inside_callback_stops_remaining_records():
    with (
        tempfile.TemporaryDirectory() as tmpdir,
        patch(
            "dagster._core.storage.event_log.sqlite.consolidated_sqlite_event_log.Observer",
        ),
    ):
        storage = _create_storage(tmpdir)
        try:
            seen = []

            def cb(entry, cursor):
                seen.append(entry)
                storage.end_watch("run-1", cb)

            storage.watch("run-1", None, cb)
            storage.get_records_for_run = lambda run_id, cursor: SimpleNamespace(
                cursor="c2",
                records=[_make_record("e1", 1), _make_record("e2", 2)],
            )

            storage.on_modified()
            assert seen == ["e1"]
        finally:
            storage.dispose()


def test_rewatch_with_new_cursor_during_get_records_is_not_overwritten():
    with (
        tempfile.TemporaryDirectory() as tmpdir,
        patch(
            "dagster._core.storage.event_log.sqlite.consolidated_sqlite_event_log.Observer",
        ),
    ):
        storage = _create_storage(tmpdir)
        try:
            seen = []
            cursors = []

            def cb(entry, cursor):
                seen.append(entry)

            storage.watch("run-1", "c0", cb)

            def get_records_and_rewatch(run_id, cursor):
                cursors.append(cursor)
                if len(cursors) == 1:
                    storage.watch(run_id, "c_new", cb)
                    return SimpleNamespace(cursor="c_stale", records=[_make_record("e1", 1)])
                return SimpleNamespace(cursor="c_final", records=[_make_record("e2", 2)])

            storage.get_records_for_run = get_records_and_rewatch

            storage.on_modified()
            assert seen == []

            storage.on_modified()
            assert cursors == ["c0", "c_new"]
            assert seen == ["e2"]
        finally:
            storage.dispose()
