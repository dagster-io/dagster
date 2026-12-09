import json
from dataclasses import dataclass
from typing import Any

from typing_extensions import assert_never

from dagster_rest_resources.__generated__.enums import RepositoryLocationLoadStatus
from dagster_rest_resources.__generated__.get_location_statuses import (
    GetLocationStatusesWorkspaceOrErrorWorkspaceLocationEntriesLocationOrLoadErrorPythonError as LocationLoadError,
)
from dagster_rest_resources.gql_client import IGraphQLClient
from dagster_rest_resources.schemas.code_location import (
    DgApiAddCodeLocationResult,
    DgApiCodeLocation,
    DgApiCodeLocationDocument,
    DgApiCodeLocationList,
    DgApiCodeSource,
    DgApiDeleteCodeLocationResult,
    DgApiReloadCodeLocationResult,
)
from dagster_rest_resources.schemas.exception import (
    DagsterPlusClientError,
    DagsterPlusServerError,
    DagsterPlusUnauthorizedError,
)


@dataclass(frozen=True)
class DgApiCodeLocationApi:
    _client: IGraphQLClient

    def list_code_locations(self) -> DgApiCodeLocationList:
        workspace_result = self._client.list_code_locations()

        statuses_result = self._client.get_location_statuses()

        statuses: dict[str, RepositoryLocationLoadStatus] = {}
        status_or_error = statuses_result.location_statuses_or_error
        match status_or_error.typename__:
            case "WorkspaceLocationStatusEntries":
                statuses = {e.name: e.load_status for e in status_or_error.entries}  # ty: ignore[unresolved-attribute]
            case "PythonError":
                pass
            case _ as unreachable:
                assert_never(unreachable)

        load_errors: dict[str, str] = {}
        error_unavailable: str | None = None
        workspace_or_error = statuses_result.workspace_or_error
        match workspace_or_error.typename__:
            case "Workspace":
                load_errors = {
                    e.name: _format_load_error(e.location_or_load_error)
                    for e in workspace_or_error.location_entries  # ty: ignore[unresolved-attribute]
                    if isinstance(e.location_or_load_error, LocationLoadError)
                }
            case "PythonError":
                error_unavailable = (
                    f"Could not fetch load errors: {workspace_or_error.message.rstrip()}"  # ty: ignore[unresolved-attribute]
                )
            case _ as unreachable:
                assert_never(unreachable)

        items: list[DgApiCodeLocation] = []
        if workspace_result.workspace:
            for entry in workspace_result.workspace.workspace_entries:
                image: str | None = None
                code_source: DgApiCodeSource | None = None

                raw_metadata = entry.serialized_deployment_metadata
                if raw_metadata:
                    metadata: dict[str, Any] = json.loads(raw_metadata)
                    image = metadata.get("image")
                    python_file = metadata.get("python_file")
                    module_name = metadata.get("module_name")
                    package_name = metadata.get("package_name")
                    autoload_defs_module_name = metadata.get("autoload_defs_module_name")
                    if any([python_file, module_name, package_name, autoload_defs_module_name]):
                        code_source = DgApiCodeSource(
                            python_file=python_file,
                            module_name=module_name,
                            package_name=package_name,
                            autoload_defs_module_name=autoload_defs_module_name,
                        )

                status = statuses.get(entry.location_name)
                # Until a reload finishes, the stored error is the previous load's, so hide it
                # as the UI does.
                is_loading = status == RepositoryLocationLoadStatus.LOADING
                items.append(
                    DgApiCodeLocation(
                        location_name=entry.location_name,
                        image=image,
                        code_source=code_source,
                        status=status,
                        error=None if is_loading else load_errors.get(entry.location_name),
                        error_unavailable=None if is_loading else error_unavailable,
                    )
                )

        return DgApiCodeLocationList(items=items)

    def get_code_location(self, code_location_name: str) -> DgApiCodeLocation:
        location_list = self.list_code_locations()
        for location in location_list.items:
            if location.location_name == code_location_name:
                return location

        raise DagsterPlusClientError(f"Code location not found: {code_location_name}")

    def create_code_location(
        self, document: DgApiCodeLocationDocument
    ) -> DgApiAddCodeLocationResult:
        result = self._client.add_or_update_code_location(
            document=document.to_document_dict()
        ).add_or_update_location_from_document

        match result.typename__:
            case "WorkspaceEntry":
                return DgApiAddCodeLocationResult(location_name=result.location_name)  # ty: ignore[unresolved-attribute]
            case "InvalidLocationError":
                errors = [e for e in result.errors if e is not None]  # ty: ignore[unresolved-attribute]
                raise DagsterPlusClientError("Invalid code location config:\n" + "\n".join(errors))
            case "UnauthorizedError":
                raise DagsterPlusUnauthorizedError(f"Error adding code location: {result.message}")  # ty: ignore[unresolved-attribute]
            case "PythonError":
                raise DagsterPlusServerError(f"Error adding code location: {result.message}")  # ty: ignore[unresolved-attribute]
            case _ as unreachable:
                assert_never(unreachable)

    def delete_code_location(self, location_name: str) -> DgApiDeleteCodeLocationResult:
        result = self._client.delete_code_location(location_name=location_name).delete_location

        match result.typename__:
            case "DeleteLocationSuccess":
                return DgApiDeleteCodeLocationResult(location_name=result.location_name)  # ty: ignore[unresolved-attribute]
            case "UnauthorizedError":
                raise DagsterPlusUnauthorizedError(
                    f"Error deleting code location: {result.message}"  # ty: ignore[unresolved-attribute]
                )
            case "PythonError":
                raise DagsterPlusServerError(f"Error deleting code location: {result.message}")  # ty: ignore[unresolved-attribute]
            case _ as unreachable:
                assert_never(unreachable)

    def action_reload_code_location(self, location_name: str) -> DgApiReloadCodeLocationResult:
        """Restart a code location's server on its current image, as the UI's Redeploy does.

        Returns once the reload is requested; `status` is the load status at that point.
        """
        result = self._client.reload_code_location(
            location_name=location_name
        ).reload_repository_location

        match result.typename__:
            case "WorkspaceLocationEntry":
                return DgApiReloadCodeLocationResult(
                    location_name=result.name,  # ty: ignore[unresolved-attribute]
                    status=result.load_status,  # ty: ignore[unresolved-attribute]
                )
            case "RepositoryLocationNotFound":
                raise DagsterPlusClientError(f"Code location not found: {location_name}")
            case "ReloadNotSupported":
                raise DagsterPlusClientError(f"Error reloading code location: {result.message}")  # ty: ignore[unresolved-attribute]
            case "UnauthorizedError":
                raise DagsterPlusUnauthorizedError(
                    f"Error reloading code location: {result.message}"  # ty: ignore[unresolved-attribute]
                )
            case "PythonError":
                raise DagsterPlusServerError(f"Error reloading code location: {result.message}")  # ty: ignore[unresolved-attribute]
            case _ as unreachable:
                assert_never(unreachable)


def _format_load_error(error: LocationLoadError) -> str:
    """The error and its cause chain, worded as the UI's error dialog words it."""
    # Messages built by format_exception_only end in a newline.
    lines = [error.message.rstrip("\n")]
    for link in error.error_chain:
        lines.append(
            "The above exception was caused by the following exception:"
            if link.is_explicit_link
            else "The above exception occurred during handling of the following exception:"
        )
        lines.append(link.error.message.rstrip("\n"))
    return "\n".join(lines)
