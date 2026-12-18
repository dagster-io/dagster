from collections import defaultdict, deque
from collections.abc import Iterator, Mapping, Sequence
from contextlib import contextmanager
from typing import TYPE_CHECKING, Any, ContextManager, cast  # noqa: UP035

import dagster._check as check
import sqlalchemy as db
import sqlalchemy.pool as db_pool
from dagster._config.config_schema import UserConfigSchema
from dagster._core.errors import DagsterInvariantViolationError
from dagster._core.event_api import EventHandlerFn
from dagster._core.events import (
    ASSET_CHECK_EVENTS,
    ASSET_EVENTS,
    BATCH_WRITABLE_EVENTS,
    DagsterEventType,
)
from dagster._core.events.log import EventLogEntry
from dagster._core.storage.config import pg_config
from dagster._core.storage.event_log import (
    AssetKeyTable,
    DynamicPartitionsTable,
    SqlEventLogStorage,
    SqlEventLogStorageMetadata,
    SqlEventLogStorageTable,
)
from dagster._core.storage.event_log.base import EventLogCursor
from dagster._core.storage.event_log.migration import ASSET_KEY_INDEX_COLS
from dagster._core.storage.event_log.polling_event_watcher import SqlPollingEventWatcher
from dagster._core.storage.event_log.schema import AssetCheckExecutionsTable
from dagster._core.storage.event_log.sql_event_log import ASSET_CHECKS_MIGRATION_REQUIRED
from dagster._core.storage.sql import (
    AlembicVersion,
    check_alembic_revision,
    create_engine,
    run_alembic_upgrade,
    stamp_alembic_rev,
)
from dagster._core.storage.sqlalchemy_compat import db_result, db_select
from dagster._serdes import ConfigurableClass, ConfigurableClassData, deserialize_value
from sqlalchemy import event
from sqlalchemy.dialects import postgresql
from sqlalchemy.engine import Connection

from dagster_postgres.utils import (
    create_pg_connection,
    create_pg_engine,
    get_token_provider_from_config,
    pg_alembic_config,
    pg_url_from_config,
    retry_pg_connection_fn,
    retry_pg_creation_fn,
    set_pg_statement_timeout,
)

if TYPE_CHECKING:
    from dagster_postgres.auth import PgTokenProvider

CHANNEL_NAME = "run_events"

PLANNED_EVENT_TYPES = {
    DagsterEventType.ASSET_MATERIALIZATION_PLANNED,
    DagsterEventType.ASSET_CHECK_EVALUATION_PLANNED,
}


class PostgresEventLogStorage(SqlEventLogStorage, ConfigurableClass):
    """Postgres-backed event log storage.

    Users should not directly instantiate this class; it is instantiated by internal machinery when
    ``dagster-webserver`` and ``dagster-graphql`` load, based on the values in the ``dagster.yaml`` file in
    ``$DAGSTER_HOME``. Configuration of this class should be done by setting values in that file.

    To use Postgres for all of the components of your instance storage, you can add the following
    block to your ``dagster.yaml``:

    .. literalinclude:: ../../../../../../examples/docs_snippets/docs_snippets/deployment/oss/dagster-pg.yaml
       :caption: dagster.yaml
       :lines: 1-8
       :language: YAML

    If you are configuring the different storage components separately and are specifically
    configuring your event log storage to use Postgres, you can add a block such as the following
    to your ``dagster.yaml``:

    .. literalinclude:: ../../../../../../examples/docs_snippets/docs_snippets/deployment/oss/dagster-pg-legacy.yaml
       :caption: dagster.yaml
       :lines: 12-21
       :language: YAML

    Note that the fields in this config are :py:class:`~dagster.StringSource` and
    :py:class:`~dagster.IntSource` and can be configured from environment variables.

    """

    def __init__(
        self,
        postgres_url: str,
        should_autocreate_tables: bool = True,
        inst_data: ConfigurableClassData | None = None,
        token_provider: "PgTokenProvider | None" = None,
    ):
        self._inst_data = check.opt_inst_param(inst_data, "inst_data", ConfigurableClassData)
        self.postgres_url = check.str_param(postgres_url, "postgres_url")
        self.should_autocreate_tables = check.bool_param(
            should_autocreate_tables, "should_autocreate_tables"
        )
        self._token_provider = token_provider

        # Default to not holding any connections open to prevent accumulating connections per DagsterInstance
        self._engine = create_pg_engine(
            self.postgres_url,
            self._token_provider,
            isolation_level="AUTOCOMMIT",
            poolclass=db_pool.NullPool,
        )
        self._event_watcher: SqlPollingEventWatcher | None = None

        self._secondary_index_cache = {}

        # Stamp and create tables if the main table does not exist (we can't check alembic
        # revision because alembic config may be shared with other storage classes)
        if self.should_autocreate_tables:
            table_names = retry_pg_connection_fn(lambda: db.inspect(self._engine).get_table_names())
            if "event_logs" not in table_names:
                retry_pg_creation_fn(self._init_db)
                self.reindex_events()
                self.reindex_assets()

        super().__init__()

    def _init_db(self) -> None:
        with self._connect() as conn:
            with conn.begin():
                SqlEventLogStorageMetadata.create_all(conn)
                stamp_alembic_rev(pg_alembic_config(__file__), conn)

    def optimize_for_webserver(
        self, statement_timeout: int, pool_recycle: int, max_overflow: int
    ) -> None:
        # When running in dagster-webserver, hold an open connection and set statement_timeout
        kwargs: dict[str, Any] = {
            "isolation_level": "AUTOCOMMIT",
            "pool_size": 1,
            "pool_recycle": pool_recycle,
            "max_overflow": max_overflow,
        }
        existing_options = self._engine.url.query.get("options")
        if existing_options:
            kwargs["connect_args"] = {"options": existing_options}
        self._engine = create_pg_engine(self.postgres_url, self._token_provider, **kwargs)
        event.listen(
            self._engine,
            "connect",
            lambda connection, _: set_pg_statement_timeout(connection, statement_timeout),
        )

    def upgrade(self) -> None:
        alembic_config = pg_alembic_config(__file__)
        with self._connect() as conn:
            run_alembic_upgrade(alembic_config, conn)

    @property
    def inst_data(self) -> ConfigurableClassData | None:
        return self._inst_data

    @classmethod
    def config_type(cls) -> UserConfigSchema:
        return pg_config()

    @classmethod
    def from_config_value(
        cls, inst_data: ConfigurableClassData | None, config_value: Mapping[str, Any]
    ) -> "PostgresEventLogStorage":
        return PostgresEventLogStorage(
            inst_data=inst_data,
            postgres_url=pg_url_from_config(config_value),
            should_autocreate_tables=config_value.get("should_autocreate_tables", True),
            token_provider=get_token_provider_from_config(config_value),
        )

    @staticmethod
    def create_clean_storage(
        conn_string: str, should_autocreate_tables: bool = True
    ) -> "PostgresEventLogStorage":
        engine = create_engine(
            conn_string, isolation_level="AUTOCOMMIT", poolclass=db_pool.NullPool
        )
        try:
            SqlEventLogStorageMetadata.drop_all(engine)
        finally:
            engine.dispose()

        return PostgresEventLogStorage(conn_string, should_autocreate_tables)

    def store_event(self, event: EventLogEntry) -> None:
        """Store an event corresponding to a run.

        Args:
            event (EventLogEntry): The event to store.
        """
        check.inst_param(event, "event", EventLogEntry)
        insert_event_statement = self.prepare_insert_event(event)  # from SqlEventLogStorage.py
        with self._connect() as conn:
            result = conn.execute(
                insert_event_statement.returning(
                    SqlEventLogStorageTable.c.run_id, SqlEventLogStorageTable.c.id
                )
            )
            res = result.fetchone()
            result.close()

            # LISTEN/NOTIFY no longer used for pg event watch - preserved here to support version skew
            conn.execute(
                db.text(f"""NOTIFY {CHANNEL_NAME}, :notify_id; """),
                {"notify_id": res[0] + "_" + str(res[1])},  # type: ignore
            )
            event_id = int(res[1])  # type: ignore

        if (
            event.is_dagster_event
            and event.dagster_event_type in ASSET_EVENTS
            and event.dagster_event.asset_key  # type: ignore
        ):
            if event_id is None:
                raise DagsterInvariantViolationError(
                    "Cannot store asset event tags for null event id."
                )

            with self.index_transaction() as conn:
                self._store_asset_event_tags(conn, [event], [event_id])
                self._store_asset_event(conn, event, event_id)

        if event.is_dagster_event and event.dagster_event_type in ASSET_CHECK_EVENTS:
            self.store_asset_check_event(event, event_id)

    def store_event_batch(self, events: Sequence[EventLogEntry]) -> None:
        check.sequence_param(events, "event", of_type=EventLogEntry)

        event_types = {event.get_dagster_event().event_type for event in events}

        check.invariant(
            all(event_type in BATCH_WRITABLE_EVENTS for event_type in event_types),
            f"{BATCH_WRITABLE_EVENTS} are the only currently supported events for batch writes.",
        )
        events = [
            event
            for event in events
            if not event.get_dagster_event().is_asset_failed_to_materialize
        ]
        if len(events) == 0:
            return

        if event_types == {DagsterEventType.ASSET_MATERIALIZATION} or event_types == {
            DagsterEventType.ASSET_OBSERVATION
        }:
            insert_event_statement = self.prepare_insert_event_batch(events)
            with self._connect() as conn:
                result = conn.execute(
                    insert_event_statement.returning(SqlEventLogStorageTable.c.id)
                )
                event_ids = [cast("int", row[0]) for row in result.fetchall()]

            if any(event_id is None for event_id in event_ids):
                raise DagsterInvariantViolationError(
                    "Cannot store asset event tags for null event id."
                )

            with self.index_transaction() as conn:
                self._store_asset_event_tags(conn, events, event_ids)
                # We only update the asset table with the last event.
                self._store_asset_event(conn, events[-1], event_ids[-1])
        elif event_types <= PLANNED_EVENT_TYPES:
            self._store_planned_event_batch(events)
        else:
            return super().store_event_batch(events)

    def _store_planned_event_batch(self, events: Sequence[EventLogEntry]) -> None:
        """Store planned events in one transaction with a fixed number of statements.

        Writes the rows `store_event` would write for each event, except database-generated ids
        and creation times. NOTIFY is delivered on commit; an error before commit rolls back the
        whole batch.
        """
        # resolve partitions before taking a connection: a dynamic range reads the storage itself
        planned_check_rows = {
            i: self._asset_check_planned_rows(event, None)
            for i, event in enumerate(events)
            if event.dagster_event_type == DagsterEventType.ASSET_CHECK_EVALUATION_PLANNED
        }
        with self.index_transaction() as conn:
            event_ids = self._insert_events_with_notify(conn, events)
            planned_assets: dict[str, tuple[EventLogEntry, int]] = {}
            for i, (event, event_id) in enumerate(zip(events, event_ids, strict=True)):
                asset_key = event.get_dagster_event().asset_key
                if i not in planned_check_rows and asset_key:
                    # one upsert per key; the last event wins, as when stored one at a time
                    planned_assets[asset_key.to_string()] = (event, event_id)
            if planned_assets:
                self._upsert_planned_asset_keys(conn, planned_assets)
            if planned_check_rows:
                self._insert_planned_asset_check_executions(
                    conn,
                    [
                        dict(row, evaluation_event_storage_id=event_ids[i])
                        for i, rows in planned_check_rows.items()
                        for row in rows
                    ],
                )

    def _insert_events_with_notify(
        self, conn: Connection, events: Sequence[EventLogEntry]
    ) -> list[int]:
        """Insert the events in one statement and return their ids in the order of `events`.

        RETURNING order is not guaranteed, so ids are matched on the serialized event; identical
        entries are interchangeable.
        """
        rows = [self._event_to_row(event) for event in events]
        notify = db.func.pg_notify(
            CHANNEL_NAME,
            SqlEventLogStorageTable.c.run_id + "_" + db.cast(SqlEventLogStorageTable.c.id, db.Text),
        )
        result = conn.execute(
            SqlEventLogStorageTable.insert()
            .values(rows)
            .returning(SqlEventLogStorageTable.c.id, SqlEventLogStorageTable.c.event, notify)
        )
        ids_by_event: dict[str, deque[int]] = defaultdict(deque)
        for event_id, serialized_event, _ in result.fetchall():
            ids_by_event[serialized_event].append(int(event_id))
        return [ids_by_event[row["event"]].popleft() for row in rows]

    def _upsert_planned_asset_keys(
        self, conn: Connection, planned_assets: Mapping[str, tuple[EventLogEntry, int]]
    ) -> None:
        has_asset_key_index_cols = self._has_secondary_index_on_connection(
            conn, ASSET_KEY_INDEX_COLS
        )
        rows = [
            dict(
                asset_key=asset_key,
                **self._get_asset_entry_values(event, event_id, has_asset_key_index_cols),
            )
            # Concurrent batches must lock overlapping asset keys in the same order.
            for asset_key, (event, event_id) in sorted(planned_assets.items())
        ]
        insert = postgresql.insert(AssetKeyTable).values(rows)
        conn.execute(
            insert.on_conflict_do_update(
                index_elements=[AssetKeyTable.c.asset_key],
                set_={
                    column: insert.excluded[column] for column in rows[0] if column != "asset_key"
                },
            )
        )

    def _insert_planned_asset_check_executions(
        self, conn: Connection, rows: Sequence[Mapping[str, Any]]
    ) -> None:
        check.invariant(
            self._has_table_on_connection(conn, AssetCheckExecutionsTable.name),
            ASSET_CHECKS_MIGRATION_REQUIRED,
        )
        if not rows:
            return
        # the column default would be the transaction start; store_event's insert gets its own time
        conn.execute(
            AssetCheckExecutionsTable.insert().values(
                [dict(row, create_timestamp=db.func.statement_timestamp()) for row in rows]
            )
        )

    def store_asset_event(self, event: EventLogEntry, event_id: int) -> None:
        check.inst_param(event, "event", EventLogEntry)
        check.int_param(event_id, "event_id")

        with self.index_transaction() as conn:
            self._store_asset_event(conn, event, event_id)

    def _store_asset_event(self, conn: Connection, event: EventLogEntry, event_id: int) -> None:
        if not (event.dagster_event and event.dagster_event.asset_key):
            return

        # We switched to storing the entire event record of the last materialization instead of just
        # the AssetMaterialization object, so that we have access to metadata like timestamp,
        # job, run_id, etc.
        #
        # This should make certain asset queries way more performant, without having to do extra
        # queries against the event log.
        #
        # This should be accompanied by a schema change in 0.12.0, renaming `last_materialization`
        # to `last_materialization_event`, for clarity.  For now, we should do some back-compat.
        #
        # https://github.com/dagster-io/dagster/issues/3945

        # The AssetKeyTable contains a `last_materialization_timestamp` column that is exclusively
        # used to determine if an asset exists (last materialization timestamp > wipe timestamp).
        # This column is used nowhere else, and as of AssetObservation/AssetMaterializationPlanned
        # event creation, we want to extend this functionality to ensure that assets with any event
        # (observation, materialization, or materialization planned) yielded with timestamp
        # > wipe timestamp display in the Dagster UI.

        # As of the following PRs, we update last_materialization_timestamp to store the timestamp
        # of the latest asset observation, materialization, or materialization_planned that has occurred.
        # https://github.com/dagster-io/dagster/pull/6885
        # https://github.com/dagster-io/dagster/pull/7319

        # The AssetKeyTable also contains a `last_run_id` column that is updated upon asset
        # materialization. This column was not being used until the below PR. This new change
        # writes to the column upon `ASSET_MATERIALIZATION_PLANNED` events to fetch the last
        # run id for a set of assets in one roundtrip call to event log storage.
        # https://github.com/dagster-io/dagster/pull/7319

        values = self._get_asset_entry_values(
            event, event_id, self._has_secondary_index_on_connection(conn, ASSET_KEY_INDEX_COLS)
        )
        query = postgresql.insert(AssetKeyTable).values(
            asset_key=event.dagster_event.asset_key.to_string(),
            **values,
        )
        if values:
            query = query.on_conflict_do_update(
                index_elements=[AssetKeyTable.c.asset_key],
                set_=dict(**values),
            )
        else:
            query = query.on_conflict_do_nothing()
        conn.execute(query)

    def add_dynamic_partitions(
        self, partitions_def_name: str, partition_keys: Sequence[str]
    ) -> None:
        if not partition_keys:
            return

        # Overload base implementation to push upsert logic down into the db layer
        self._check_partitions_table()
        with self.index_connection() as conn:
            conn.execute(
                postgresql.insert(DynamicPartitionsTable)
                .values(
                    [
                        dict(partitions_def_name=partitions_def_name, partition=partition_key)
                        for partition_key in partition_keys
                    ]
                )
                .on_conflict_do_nothing(),
            )

    def _connect(self) -> ContextManager[Connection]:
        return create_pg_connection(self._engine)

    def run_connection(self, run_id: str | None = None) -> ContextManager[Connection]:
        return self._connect()

    def index_connection(self) -> ContextManager[Connection]:
        return self._connect()

    @contextmanager
    def index_transaction(self) -> Iterator[Connection]:
        """Context manager yielding a connection to the index shard that has begun a transaction."""
        with self.index_connection() as conn:
            if conn.in_transaction():
                yield conn
            else:
                conn = conn.execution_options(isolation_level="READ COMMITTED")  # noqa: PLW2901
                with conn.begin():
                    yield conn

    def has_table(self, table_name: str) -> bool:
        with self._connect() as conn:
            return self._has_table_on_connection(conn, table_name)

    def _has_table_on_connection(self, conn: Connection, table_name: str) -> bool:
        return bool(self._engine.dialect.has_table(conn, table_name))

    def has_secondary_index(self, name: str) -> bool:
        if name in self._secondary_index_cache:
            return self._secondary_index_cache[name]
        return super().has_secondary_index(name)  # fills the cache on its connection

    def _has_secondary_index_on_connection(self, conn: Connection, name: str) -> bool:
        if name not in self._secondary_index_cache:
            self._secondary_index_cache[name] = super()._has_secondary_index_on_connection(
                conn, name
            )
        return self._secondary_index_cache[name]

    def enable_secondary_index(self, name: str) -> None:
        super().enable_secondary_index(name)
        if name in self._secondary_index_cache:
            del self._secondary_index_cache[name]

    def watch(
        self,
        run_id: str,
        cursor: str | None,
        callback: EventHandlerFn,
    ) -> None:
        if cursor and EventLogCursor.parse(cursor).is_offset_cursor():
            check.failed("Cannot call `watch` with an offset cursor")
        if self._event_watcher is None:
            self._event_watcher = SqlPollingEventWatcher(self)

        self._event_watcher.watch_run(run_id, cursor, callback)

    def _gen_event_log_entry_from_cursor(self, cursor) -> EventLogEntry:
        with (
            self._engine.connect() as conn,
            db_result(
                conn,
                db_select([SqlEventLogStorageTable.c.event]).where(
                    SqlEventLogStorageTable.c.id == cursor
                ),
            ) as cursor_res,
        ):
            return deserialize_value(cursor_res.scalar(), EventLogEntry)

    def end_watch(self, run_id: str, handler: EventHandlerFn) -> None:
        if self._event_watcher:
            self._event_watcher.unwatch_run(run_id, handler)

    def dispose(self) -> None:
        if self._event_watcher:
            self._event_watcher.close()
            self._event_watcher = None

    def alembic_version(self) -> AlembicVersion:
        alembic_config = pg_alembic_config(__file__)
        with self._connect() as conn:
            return check_alembic_revision(alembic_config, conn)
