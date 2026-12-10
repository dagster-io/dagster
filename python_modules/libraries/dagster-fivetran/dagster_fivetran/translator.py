import json
from collections.abc import Callable, Mapping, Sequence
from datetime import datetime
from enum import Enum
from typing import Any, NamedTuple, TypeAlias

from dagster import Failure
from dagster._core.definitions.asset_key import AssetKey
from dagster._core.definitions.assets.definition.asset_spec import AssetSpec
from dagster._core.definitions.metadata.metadata_set import NamespacedMetadataSet
from dagster._record import as_dict, record
from dagster._utils.cached_method import cached_method
from dagster._utils.names import clean_name_lower
from dagster._vendored.dateutil import parser
from dagster_shared.serdes import whitelist_for_serdes

from dagster_fivetran.utils import get_fivetran_connector_table_name, metadata_for_table

MIN_TIME_STR = "0001-01-01 00:00:00+00"

ConnectorSelectorFn: TypeAlias = Callable[["FivetranConnector"], bool]


class FivetranConnectorTableProps(NamedTuple):
    table: str
    connector_id: str
    connector_name: str
    connector_url: str
    destination_id: str | None
    schema_config: "FivetranSchemaConfig"
    database: str | None
    service: str | None
    # Scheduling metadata
    sync_frequency: int | None = None  # Sync frequency in minutes
    schedule_type: str | None = None  # "auto" or "manual"
    daily_sync_time: str | None = None  # Time of day for daily syncs
    # Connector config for detecting custom reports and other settings
    connector_config: Mapping[str, Any] | None = None

    @property
    def name(self) -> str:
        return self.connector_name


class FivetranConnectorScheduleType(str, Enum):
    """Enum representing each schedule type for a connector in Fivetran's ontology."""

    AUTO = "auto"
    MANUAL = "manual"


class FivetranConnectorSetupStateType(Enum):
    """Enum representing each setup state for a connector in Fivetran's ontology."""

    INCOMPLETE = "incomplete"
    CONNECTED = "connected"
    BROKEN = "broken"


@whitelist_for_serdes
@record
class FivetranConnector:
    """Represents a Fivetran connector, based on data as returned from the API."""

    id: str
    name: str
    service: str
    group_id: str
    setup_state: str
    sync_state: str
    paused: bool
    succeeded_at: str | None
    failed_at: str | None
    # Scheduling fields
    sync_frequency: int | None = None  # Sync frequency in minutes
    schedule_type: str | None = None  # "auto" or "manual"
    daily_sync_time: str | None = None  # Time of day for daily syncs (HH:MM format)
    # Connector config - contains custom report definitions and other settings
    config: Mapping[str, Any] | None = None
    # Quota / reschedule fields from the connector status
    rescheduled_for: str | None = None
    update_state: str | None = None

    @property
    def url(self) -> str:
        return f"https://fivetran.com/dashboard/connections/{self.id}"

    @property
    def destination_id(self) -> str:
        return self.group_id

    @property
    def is_connected(self) -> bool:
        return self.setup_state == FivetranConnectorSetupStateType.CONNECTED.value

    @property
    def is_paused(self) -> bool:
        return self.paused

    @property
    def last_sync_completed_at(self) -> datetime:
        """Gets the datetime of the last completed sync of the Fivetran connector.

        Returns:
            datetime.datetime:
                The datetime of the last completed sync of the Fivetran connector.
        """
        succeeded_at = parser.parse(self.succeeded_at or MIN_TIME_STR)
        failed_at = parser.parse(self.failed_at or MIN_TIME_STR)

        return max(succeeded_at, failed_at)

    @property
    def is_last_sync_successful(self) -> bool:
        """Gets a boolean representing whether the last completed sync of the Fivetran connector was successful or not.

        Returns:
            bool:
                Whether the last completed sync of the Fivetran connector was successful or not.
        """
        succeeded_at = parser.parse(self.succeeded_at or MIN_TIME_STR)
        failed_at = parser.parse(self.failed_at or MIN_TIME_STR)

        return succeeded_at > failed_at

    @property
    def is_rescheduled(self) -> bool:
        """Returns True if the connector has been rescheduled by Fivetran (e.g. due to quota
        limits) and the rescheduled time is after the last sync completion.
        """
        if not self.rescheduled_for:
            return False
        rescheduled_at = parser.parse(self.rescheduled_for)
        return rescheduled_at > self.last_sync_completed_at

    @property
    def is_broken(self) -> bool:
        return self.setup_state == FivetranConnectorSetupStateType.BROKEN.value

    def validate_syncable(self) -> bool:
        """Raises a Failure unless the connector is unpaused and connected or broken.

        Broken connectors are syncable: only a successful sync clears the broken state.
        """
        if self.is_paused or not (self.is_connected or self.is_broken):
            raise Failure(
                f"Connector '{self.id}' cannot be synced: paused={self.paused}, "
                f"setup_state={self.setup_state}, sync_state={self.sync_state}."
            )
        return True

    @classmethod
    def from_connector_details(
        cls,
        connector_details: Mapping[str, Any],
    ) -> "FivetranConnector":
        return cls(
            id=connector_details["id"],
            name=connector_details["schema"],
            service=connector_details["service"],
            group_id=connector_details["group_id"],
            setup_state=connector_details["status"]["setup_state"],
            sync_state=connector_details["status"]["sync_state"],
            paused=connector_details["paused"],
            succeeded_at=connector_details.get("succeeded_at"),
            failed_at=connector_details.get("failed_at"),
            sync_frequency=connector_details.get("sync_frequency"),
            schedule_type=connector_details.get("schedule_type"),
            daily_sync_time=connector_details.get("daily_sync_time"),
            config=connector_details.get("config"),
            rescheduled_for=connector_details.get("status", {}).get("rescheduled_for"),
            update_state=connector_details.get("status", {}).get("update_state"),
        )


@whitelist_for_serdes
@record
class FivetranDestination:
    """Represents a Fivetran destination, based on data as returned from the API."""

    id: str
    database: str | None
    service: str

    @classmethod
    def from_destination_details(
        cls, destination_details: Mapping[str, Any]
    ) -> "FivetranDestination":
        return cls(
            id=destination_details["id"],
            database=destination_details.get("config", {}).get("database"),
            service=destination_details["service"],
        )


@whitelist_for_serdes
@record
class FivetranTable:
    """Represents a Fivetran table, based on data as returned from the API."""

    enabled: bool
    name_in_destination: str
    # We keep the raw data for columns to add it as `column_info` in the metadata.
    columns: Mapping[str, Any] | None

    @classmethod
    def from_table_details(cls, table_details: Mapping[str, Any]) -> "FivetranTable":
        return cls(
            enabled=table_details["enabled"],
            name_in_destination=table_details["name_in_destination"],
            columns=table_details.get("columns"),
        )


@whitelist_for_serdes
@record
class FivetranSchema:
    """Represents a Fivetran schema, based on data as returned from the API."""

    enabled: bool
    name_in_destination: str
    tables: Mapping[str, "FivetranTable"]

    @classmethod
    def from_schema_details(cls, schema_details: Mapping[str, Any]) -> "FivetranSchema":
        return cls(
            enabled=schema_details["enabled"],
            name_in_destination=schema_details["name_in_destination"],
            tables={
                table_key: FivetranTable.from_table_details(table_details=table_details)
                for table_key, table_details in schema_details["tables"].items()
            },
        )


@whitelist_for_serdes
@record
class FivetranSchemaConfig:
    """Represents a Fivetran schema config, based on data as returned from the API."""

    schemas: Mapping[str, FivetranSchema]

    @property
    def has_schemas(self) -> bool:
        return bool(self.schemas)

    @classmethod
    def from_schema_config_details(
        cls, schema_config_details: Mapping[str, Any]
    ) -> "FivetranSchemaConfig":
        return cls(
            schemas={
                schema_key: FivetranSchema.from_schema_details(schema_details=schema_details)
                for schema_key, schema_details in schema_config_details.get("schemas", {}).items()
            }
        )


@whitelist_for_serdes
@record
class FivetranWorkspaceData:
    """A record representing all content in a Fivetran workspace.
    Provided as context for the translator so that it can resolve dependencies between content.
    """

    connectors_by_id: Mapping[str, FivetranConnector]
    destinations_by_id: Mapping[str, FivetranDestination]
    schema_configs_by_connector_id: Mapping[str, FivetranSchemaConfig]

    @cached_method
    def to_fivetran_connector_table_props_data(self) -> Sequence[FivetranConnectorTableProps]:
        """Method that converts a `FivetranWorkspaceData` object
        to a collection of `FivetranConnectorTableProps` objects.
        """
        data: list[FivetranConnectorTableProps] = []

        for connector in self.connectors_by_id.values():
            destination = self.destinations_by_id[connector.destination_id]
            schema_config = self.schema_configs_by_connector_id[connector.id]

            for schema in schema_config.schemas.values():
                if schema.enabled:
                    data.extend(
                        build_fivetran_connector_table_props(
                            connector=connector,
                            destination=destination,
                            schema_config=schema_config,
                            schema=schema,
                            table=table,
                        )
                        for table in schema.tables.values()
                        if table.enabled
                    )
        return data

    # Cache workspace data selection for a specific connector_selector_fn
    @cached_method
    def to_workspace_data_selection(
        self, connector_selector_fn: ConnectorSelectorFn | None
    ) -> "FivetranWorkspaceData":
        if not connector_selector_fn:
            return self
        connectors_by_id_selection = {}
        destination_ids_selection = set()
        for connector_id, connector in self.connectors_by_id.items():
            if connector_selector_fn(connector):
                connectors_by_id_selection[connector_id] = connector
                destination_ids_selection.add(connector.destination_id)

        destinations_by_id_selection = {
            destination_id: destination
            for destination_id, destination in self.destinations_by_id.items()
            if destination_id in destination_ids_selection
        }
        schema_configs_by_connector_id_selection = {
            connector_id: schema_configs
            for connector_id, schema_configs in self.schema_configs_by_connector_id.items()
            if connector_id in connectors_by_id_selection.keys()
        }

        return FivetranWorkspaceData(
            connectors_by_id=connectors_by_id_selection,
            destinations_by_id=destinations_by_id_selection,
            schema_configs_by_connector_id=schema_configs_by_connector_id_selection,
        )


def build_fivetran_connector_table_props(
    connector: FivetranConnector,
    destination: FivetranDestination | None,
    schema_config: FivetranSchemaConfig,
    schema: FivetranSchema,
    table: FivetranTable,
) -> FivetranConnectorTableProps:
    """Build translator props for a table, shared by load time, run time, and the polling
    sensor so the translator sees the same props in each.
    """
    return FivetranConnectorTableProps(
        table=get_fivetran_connector_table_name(
            schema_name=schema.name_in_destination,
            table_name=table.name_in_destination,
        ),
        connector_id=connector.id,
        connector_name=connector.name,
        connector_url=connector.url,
        destination_id=connector.destination_id,
        schema_config=schema_config,
        database=destination.database if destination else None,
        service=destination.service if destination else None,
        sync_frequency=connector.sync_frequency,
        schedule_type=connector.schedule_type,
        daily_sync_time=connector.daily_sync_time,
        connector_config=connector.config,
    )


class FivetranMetadataSet(NamespacedMetadataSet):
    connector_id: str | None = None
    connector_name: str | None = None
    destination_id: str | None = None
    destination_schema_name: str | None = None
    destination_table_name: str | None = None
    # Keys of the schema config mappings; differ from destination names for renamed tables.
    source_schema_name: str | None = None
    source_table_name: str | None = None
    # Sync schedule metadata
    sync_frequency_minutes: int | None = None
    schedule_type: str | None = None  # "auto" or "manual"
    daily_sync_time: str | None = None
    # Sync completion timestamp (epoch seconds) - used for deduplication between
    # the polling sensor and Dagster-triggered (orchestration) syncs.
    sync_completed_at: float | None = None
    # Custom report indicator - True if this table is from a custom report
    is_custom_report: bool | None = None
    # Custom report config (if applicable) - JSON-serialized report definition
    custom_report_config: str | None = None

    @classmethod
    def namespace(cls) -> str:
        return "dagster-fivetran"


class DagsterFivetranTranslator:
    """Translator class which converts a `FivetranConnectorTableProps` object into AssetSpecs.
    Subclass this class to implement custom logic on how to translate Fivetran content into asset spec.
    """

    def get_asset_spec(self, props: FivetranConnectorTableProps) -> AssetSpec:
        """Get the AssetSpec for a table synced by a Fivetran connector."""
        schema_name, table_name = props.table.split(".")
        schema_entry = next(
            schema
            for schema in props.schema_config.schemas.values()
            if schema.name_in_destination == schema_name
        )
        table_entry = next(
            table_entry
            for table_entry in schema_entry.tables.values()
            if table_entry.name_in_destination == table_name
        )

        metadata = metadata_for_table(
            as_dict(table_entry),
            props.connector_url,
            database=props.database,
            schema=schema_name,
            table=table_name,
            service=props.service,
        )

        # Detect if this table is from a custom report
        is_custom_report, custom_report_config = self._detect_custom_report(
            table_name, props.connector_config
        )

        augmented_metadata = {
            **metadata,
            **FivetranMetadataSet(
                connector_id=props.connector_id,
                connector_name=props.connector_name,
                destination_id=props.destination_id,
                destination_schema_name=schema_name,
                destination_table_name=table_name,
                sync_frequency_minutes=props.sync_frequency,
                schedule_type=props.schedule_type,
                daily_sync_time=props.daily_sync_time,
                is_custom_report=is_custom_report if is_custom_report else None,
                custom_report_config=json.dumps(custom_report_config)
                if custom_report_config
                else None,
            ),
        }

        return AssetSpec(
            key=AssetKey(props.table.split(".")),
            metadata=augmented_metadata,
            kinds={"fivetran", *({props.service} if props.service else set())},
            group_name=clean_name_lower(props.name),
        )

    def _detect_custom_report(
        self, table_name: str, connector_config: Mapping[str, Any] | None
    ) -> tuple[bool, Mapping[str, Any] | None]:
        """Detect if a table is from a custom report definition in the connector config.

        Custom reports in Fivetran (e.g., for Google Ads, Facebook Ads) are defined in
        the connector's config under keys like 'custom_reports', 'reports', or
        service-specific keys. Each report typically has a 'table_name' or 'table'
        field that matches the destination table name.

        Returns:
            A tuple of (is_custom_report, custom_report_config) where custom_report_config
            contains the report definition if found.
        """
        if not connector_config:
            return False, None

        # Common keys where custom reports are defined in Fivetran connector configs
        report_keys = ["custom_reports", "reports", "custom_tables", "report_configurations"]

        for key in report_keys:
            reports = connector_config.get(key)
            if not reports:
                continue

            # Reports can be a list of report definitions
            if isinstance(reports, list):
                for report in reports:
                    if isinstance(report, dict):
                        # Check common table name fields
                        report_table = report.get("table_name") or report.get("table")
                        if report_table and report_table.lower() == table_name.lower():
                            return True, report

        return False, None
