from dataclasses import dataclass
from typing import TYPE_CHECKING

from typing_extensions import assert_never

from dagster_rest_resources.__generated__.input_types import RepositorySelector, SensorSelector
from dagster_rest_resources.gql_client import IGraphQLClient
from dagster_rest_resources.schemas.exception import (
    DagsterPlusClientError,
    DagsterPlusServerError,
    DagsterPlusUnauthorizedError,
)
from dagster_rest_resources.schemas.sensor import (
    DgApiSensor,
    DgApiSensorList,
    DgApiSensorStateResult,
)

if TYPE_CHECKING:
    from dagster_rest_resources.__generated__.get_sensor import GetSensorSensorOrErrorSensor
    from dagster_rest_resources.__generated__.list_repositories_with_sensors import (
        ListRepositoriesWithSensorsRepositoriesOrErrorRepositoryConnectionNodesSensors,
    )
    from dagster_rest_resources.__generated__.list_sensors import (
        ListSensorsSensorsOrErrorSensorsResults,
    )


@dataclass(frozen=True)
class DgApiSensorApi:
    _client: IGraphQLClient

    def list_sensors(
        self,
        repository_location_name: str | None = None,
        repository_name: str | None = None,
    ) -> DgApiSensorList:
        if repository_location_name and repository_name:
            result = self._client.list_sensors(
                repository_selector=RepositorySelector(
                    repositoryLocationName=repository_location_name,
                    repositoryName=repository_name,
                )
            ).sensors_or_error

            match result.typename__:
                case "Sensors":
                    items = [
                        self._build_sensor(
                            s,
                            repo_location_name=repository_location_name,
                            repo_name=repository_name,
                            next_tick_timestamp=(
                                s.sensor_state.next_tick.timestamp
                                if s.sensor_state.next_tick
                                else None
                            ),
                        )
                        for s in result.results  # ty: ignore[unresolved-attribute]
                    ]
                    return DgApiSensorList(items=items)
                case "RepositoryNotFoundError":
                    raise DagsterPlusClientError(f"Error listing sensors: {result.message}")  # ty: ignore[unresolved-attribute]
                case "PythonError":
                    raise DagsterPlusServerError(f"Error listing sensors: {result.message}")  # ty: ignore[unresolved-attribute]
                case _ as unreachable:
                    assert_never(unreachable)
        else:
            result = self._client.list_repositories_with_sensors().repositories_or_error

            match result.typename__:
                case "RepositoryConnection":
                    items = []
                    for repo in result.nodes:  # ty: ignore[unresolved-attribute]
                        for s in repo.sensors:
                            items.append(
                                self._build_sensor(
                                    s,
                                    repo_location_name=repo.location.name,
                                    repo_name=repo.name,
                                    # The list-all query skips next ticks; each costs a lookup.
                                    next_tick_timestamp=None,
                                )
                            )
                    return DgApiSensorList(items=items)
                case "RepositoryNotFoundError":
                    raise DagsterPlusClientError(f"Error listing sensors: {result.message}")  # ty: ignore[unresolved-attribute]
                case "PythonError":
                    raise DagsterPlusServerError(f"Error listing sensors: {result.message}")  # ty: ignore[unresolved-attribute]
                case _ as unreachable:
                    assert_never(unreachable)

    def get_sensor(
        self,
        sensor_name: str,
        repository_location_name: str,
        repository_name: str,
    ) -> DgApiSensor:
        result = self._client.get_sensor(
            sensor_selector=SensorSelector(
                repositoryLocationName=repository_location_name,
                repositoryName=repository_name,
                sensorName=sensor_name,
            )
        ).sensor_or_error

        match result.typename__:
            case "Sensor":
                return self._build_sensor(
                    result,  # ty: ignore[invalid-argument-type]
                    repo_location_name=repository_location_name,
                    repo_name=repository_name,
                    next_tick_timestamp=(
                        result.sensor_state.next_tick.timestamp  # ty: ignore[unresolved-attribute]
                        if result.sensor_state.next_tick  # ty: ignore[unresolved-attribute]
                        else None
                    ),
                )
            case "SensorNotFoundError":
                raise DagsterPlusClientError(f"Sensor not found: {result.message}")  # ty: ignore[unresolved-attribute]
            case "UnauthorizedError":
                raise DagsterPlusUnauthorizedError(f"Error fetching sensor: {result.message}")  # ty: ignore[unresolved-attribute]
            case "PythonError":
                raise DagsterPlusServerError(f"Error fetching sensor: {result.message}")  # ty: ignore[unresolved-attribute]
            case _ as unreachable:
                assert_never(unreachable)

    def get_sensor_by_name(self, sensor_name: str) -> DgApiSensor:
        location, repository = self._find_sensor_origin(sensor_name)
        return self.get_sensor(sensor_name, location, repository)

    def _find_sensor_origin(self, sensor_name: str) -> tuple[str, str]:
        """The (code location, repository) holding the sensor with this name.

        Uses the list-all query, which skips next ticks, so the lookup stays cheap.
        """
        result = self._client.list_repositories_with_sensors().repositories_or_error

        match result.typename__:
            case "RepositoryConnection":
                origins = [
                    (repo.location.name, repo.name)
                    for repo in result.nodes  # ty: ignore[unresolved-attribute]
                    for s in repo.sensors
                    if s.name == sensor_name
                ]
                if not origins:
                    raise DagsterPlusClientError(f"Sensor not found: {sensor_name}")
                if len(origins) > 1:
                    names = ", ".join(
                        f"{location}@{repository}" for location, repository in origins
                    )
                    raise DagsterPlusClientError(
                        f"Multiple sensors found with name '{sensor_name}' in repositories: {names}"
                    )
                return origins[0]
            case "RepositoryNotFoundError":
                raise DagsterPlusClientError(f"Error listing repositories: {result.message}")  # ty: ignore[unresolved-attribute]
            case "PythonError":
                raise DagsterPlusServerError(f"Error listing repositories: {result.message}")  # ty: ignore[unresolved-attribute]
            case _ as unreachable:
                assert_never(unreachable)

    def action_start_sensor(
        self,
        sensor_name: str,
        repository_location_name: str,
        repository_name: str,
    ) -> DgApiSensorStateResult:
        result = self._client.start_sensor(
            sensor_selector=SensorSelector(
                repositoryLocationName=repository_location_name,
                repositoryName=repository_name,
                sensorName=sensor_name,
            )
        ).start_sensor

        match result.typename__:
            case "Sensor":
                return DgApiSensorStateResult(
                    name=result.name,  # ty: ignore[unresolved-attribute]
                    status=result.sensor_state.status,  # ty: ignore[unresolved-attribute]
                )
            case "SensorNotFoundError":
                raise DagsterPlusClientError(f"Sensor not found: {result.message}")  # ty: ignore[unresolved-attribute]
            case "UnauthorizedError":
                raise DagsterPlusUnauthorizedError(f"Error starting sensor: {result.message}")  # ty: ignore[unresolved-attribute]
            case "PythonError":
                raise DagsterPlusServerError(f"Error starting sensor: {result.message}")  # ty: ignore[unresolved-attribute]
            case _ as unreachable:
                assert_never(unreachable)

    def action_stop_sensor(self, sensor_id: str) -> DgApiSensorStateResult:
        """Stop a sensor by its id, as returned on `DgApiSensor.id`."""
        result = self._client.stop_sensor(id=sensor_id).stop_sensor

        match result.typename__:
            case "StopSensorMutationResult":
                state = result.instigation_state  # ty: ignore[unresolved-attribute]
                if state is None:
                    raise DagsterPlusServerError("Error stopping sensor: no sensor state returned")
                return DgApiSensorStateResult(name=state.name, status=state.status)
            case "UnauthorizedError":
                raise DagsterPlusUnauthorizedError(f"Error stopping sensor: {result.message}")  # ty: ignore[unresolved-attribute]
            case "PythonError":
                raise DagsterPlusServerError(f"Error stopping sensor: {result.message}")  # ty: ignore[unresolved-attribute]
            case _ as unreachable:
                assert_never(unreachable)

    def _build_sensor(
        self,
        sensor: """ListSensorsSensorsOrErrorSensorsResults
        | ListRepositoriesWithSensorsRepositoriesOrErrorRepositoryConnectionNodesSensors 
        | GetSensorSensorOrErrorSensor""",
        *,
        repo_location_name: str,
        repo_name: str,
        next_tick_timestamp: float | None,
    ) -> DgApiSensor:
        return DgApiSensor(
            id=sensor.id,
            name=sensor.name,
            status=sensor.sensor_state.status,
            sensor_type=sensor.sensor_type,
            repository_origin=f"{repo_location_name}@{repo_name}",
            description=sensor.description,
            next_tick_timestamp=next_tick_timestamp,
        )
