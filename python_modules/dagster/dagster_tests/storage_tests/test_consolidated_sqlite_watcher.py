import tempfile
import threading
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

from dagster._core.storage.event_log.sqlite.consolidated_sqlite_event_log import (
    ConsolidatedSqliteEventLogStorage,
)


def _make_record(entry: str, storage_id: int) -> SimpleNamespace:
    return SimpleNamespace(event_log_entry=entry, storage_id=storage_id)


def _create_storage(tmpdir: str) -> ConsolidatedSqliteEventLogStorage:
    return ConsolidatedSqliteEventLogStorage(tmpdir)


def test_end_watch_of_other_callback_does_not_raise_key_error() -> None:
    with (
        tempfile.TemporaryDirectory() as tmpdir,
        patch(
            "dagster._core.storage.event_log.sqlite.consolidated_sqlite_event_log.Observer",
        ),
    ):
        storage = _create_storage(tmpdir)
        try:
            seen: list[tuple[str, Any]] = []

            def cb1(entry: Any, cursor: str) -> None:
                seen.append(("cb1", entry))
                storage.end_watch("run-1", cb2)

            def cb2(entry: Any, cursor: str) -> None:
                seen.append(("cb2", entry))

            storage.watch("run-1", None, cb1)
            storage.watch("run-1", None, cb2)

            def fake_get_records(run_id: str, cursor: str | None) -> SimpleNamespace:
                return SimpleNamespace(
                    cursor="c1",
                    records=[_make_record("e1", 1)],
                )

            storage.get_records_for_run = fake_get_records  # type: ignore[method-assign]

            storage.on_modified()
            assert seen == [("cb1", "e1")]

            storage.on_modified()
            assert seen == [("cb1", "e1"), ("cb1", "e1")]
        finally:
            storage.dispose()


def test_end_watch_during_get_records_does_not_resurrect_watcher() -> None:
    with (
        tempfile.TemporaryDirectory() as tmpdir,
        patch(
            "dagster._core.storage.event_log.sqlite.consolidated_sqlite_event_log.Observer",
        ),
    ):
        storage = _create_storage(tmpdir)
        try:
            seen: list[Any] = []
            calls: list[str | None] = []

            def cb(entry: Any, cursor: str) -> None:
                seen.append(entry)

            storage.watch("run-1", None, cb)

            def get_records_and_unsubscribe(run_id: str, cursor: str | None) -> SimpleNamespace:
                calls.append(cursor)
                storage.end_watch(run_id, cb)
                return SimpleNamespace(cursor="c1", records=[_make_record("e1", 1)])

            storage.get_records_for_run = get_records_and_unsubscribe  # type: ignore[method-assign]

            storage.on_modified()
            storage.on_modified()

            assert seen == []
            assert calls == [None]
        finally:
            storage.dispose()


def test_end_watch_inside_callback_stops_remaining_records() -> None:
    with (
        tempfile.TemporaryDirectory() as tmpdir,
        patch(
            "dagster._core.storage.event_log.sqlite.consolidated_sqlite_event_log.Observer",
        ),
    ):
        storage = _create_storage(tmpdir)
        try:
            seen: list[Any] = []

            def cb(entry: Any, cursor: str) -> None:
                seen.append(entry)
                storage.end_watch("run-1", cb)

            storage.watch("run-1", None, cb)

            def fake_get_records(run_id: str, cursor: str | None) -> SimpleNamespace:
                return SimpleNamespace(
                    cursor="c2",
                    records=[_make_record("e1", 1), _make_record("e2", 2)],
                )

            storage.get_records_for_run = fake_get_records  # type: ignore[method-assign]

            storage.on_modified()
            assert seen == ["e1"]
        finally:
            storage.dispose()


def test_rewatch_with_new_cursor_during_get_records_is_not_overwritten() -> None:
    with (
        tempfile.TemporaryDirectory() as tmpdir,
        patch(
            "dagster._core.storage.event_log.sqlite.consolidated_sqlite_event_log.Observer",
        ),
    ):
        storage = _create_storage(tmpdir)
        try:
            seen: list[Any] = []
            cursors: list[str | None] = []

            def cb(entry: Any, cursor: str) -> None:
                seen.append(entry)

            storage.watch("run-1", "c0", cb)

            def get_records_and_rewatch(run_id: str, cursor: str | None) -> SimpleNamespace:
                cursors.append(cursor)
                if len(cursors) == 1:
                    storage.watch(run_id, "c_new", cb)
                    return SimpleNamespace(cursor="c_stale", records=[_make_record("e1", 1)])
                return SimpleNamespace(cursor="c_final", records=[_make_record("e2", 2)])

            storage.get_records_for_run = get_records_and_rewatch  # type: ignore[method-assign]

            storage.on_modified()
            assert cursors == ["c0", "c_new"]
            assert seen == ["e2"]
        finally:
            storage.dispose()


def test_concurrent_watch_end_watch_and_on_modified_across_threads() -> None:
    with (
        tempfile.TemporaryDirectory() as tmpdir,
        patch(
            "dagster._core.storage.event_log.sqlite.consolidated_sqlite_event_log.Observer",
        ),
    ):
        storage = _create_storage(tmpdir)
        try:
            started = threading.Event()
            stop = threading.Event()
            errors: list[BaseException] = []

            def noop_callback(entry: Any, cursor: str) -> None:
                pass

            callbacks = [noop_callback for _ in range(8)]
            for idx in range(len(callbacks)):

                def make_cb(i: int) -> Any:
                    def cb(entry: Any, cursor: str) -> None:
                        _ = (i, entry, cursor)

                    return cb

                callbacks[idx] = make_cb(idx)

            def fake_get_records(run_id: str, cursor: str | None) -> SimpleNamespace:
                return SimpleNamespace(cursor="c1", records=[_make_record("e1", 1)])

            storage.get_records_for_run = fake_get_records  # type: ignore[method-assign]

            def mutator() -> None:
                try:
                    started.set()
                    iteration = 0
                    while not stop.is_set():
                        cb = callbacks[iteration % len(callbacks)]
                        run_id = f"run-{iteration % 4}"
                        storage.watch(run_id, f"c{iteration}", cb)
                        storage.end_watch(run_id, cb)
                        iteration += 1
                except BaseException as exc:
                    errors.append(exc)

            def notifier() -> None:
                try:
                    started.wait(timeout=5)
                    for _ in range(200):
                        storage.on_modified()
                except BaseException as exc:
                    errors.append(exc)
                finally:
                    stop.set()

            mutator_thread = threading.Thread(target=mutator)
            notifier_thread = threading.Thread(target=notifier)
            mutator_thread.start()
            notifier_thread.start()
            mutator_thread.join(timeout=10)
            notifier_thread.join(timeout=10)

            assert not mutator_thread.is_alive()
            assert not notifier_thread.is_alive()
            assert errors == []
        finally:
            storage.dispose()
