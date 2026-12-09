from dataclasses import dataclass
from typing import TYPE_CHECKING

from typing_extensions import assert_never

from dagster_rest_resources.__generated__.input_types import RepositorySelector, ScheduleSelector
from dagster_rest_resources.gql_client import IGraphQLClient
from dagster_rest_resources.schemas.exception import (
    DagsterPlusClientError,
    DagsterPlusServerError,
    DagsterPlusUnauthorizedError,
)
from dagster_rest_resources.schemas.schedule import (
    DgApiSchedule,
    DgApiScheduleList,
    DgApiScheduleStateResult,
)

if TYPE_CHECKING:
    from dagster_rest_resources.__generated__.get_schedule import GetScheduleScheduleOrErrorSchedule
    from dagster_rest_resources.__generated__.list_repositories_with_schedules import (
        ListRepositoriesWithSchedulesRepositoriesOrErrorRepositoryConnectionNodesSchedules,
    )
    from dagster_rest_resources.__generated__.list_schedules import (
        ListSchedulesSchedulesOrErrorSchedulesResults,
    )


@dataclass(frozen=True)
class DgApiScheduleApi:
    _client: IGraphQLClient

    def list_schedules(
        self,
        repository_location_name: str | None = None,
        repository_name: str | None = None,
    ) -> DgApiScheduleList:
        if repository_location_name and repository_name:
            result = self._client.list_schedules(
                repository_selector=RepositorySelector(
                    repositoryLocationName=repository_location_name,
                    repositoryName=repository_name,
                )
            ).schedules_or_error

            match result.typename__:
                case "Schedules":
                    items = [
                        self._build_schedule(
                            s,
                            repo_location_name=repository_location_name,
                            repo_name=repository_name,
                            next_tick_timestamp=(
                                s.schedule_state.next_tick.timestamp
                                if s.schedule_state.next_tick
                                else None
                            ),
                        )
                        for s in result.results  # ty: ignore[unresolved-attribute]
                    ]
                    return DgApiScheduleList(items=items)
                case "RepositoryNotFoundError":
                    raise DagsterPlusClientError(f"Error listing schedules: {result.message}")  # ty: ignore[unresolved-attribute]
                case "PythonError":
                    raise DagsterPlusServerError(f"Error listing schedules: {result.message}")  # ty: ignore[unresolved-attribute]
                case _ as unreachable:
                    assert_never(unreachable)
        else:
            result = self._client.list_repositories_with_schedules().repositories_or_error

            match result.typename__:
                case "RepositoryConnection":
                    items = []
                    for repo in result.nodes:  # ty: ignore[unresolved-attribute]
                        for s in repo.schedules:
                            items.append(
                                self._build_schedule(
                                    s,
                                    repo_location_name=repo.location.name,
                                    repo_name=repo.name,
                                    # The list-all query skips next ticks; each costs a lookup.
                                    next_tick_timestamp=None,
                                )
                            )
                    return DgApiScheduleList(items=items)
                case "RepositoryNotFoundError":
                    raise DagsterPlusClientError(f"Error listing schedules: {result.message}")  # ty: ignore[unresolved-attribute]
                case "PythonError":
                    raise DagsterPlusServerError(f"Error listing schedules: {result.message}")  # ty: ignore[unresolved-attribute]
                case _ as unreachable:
                    assert_never(unreachable)

    def get_schedule(
        self,
        schedule_name: str,
        repository_location_name: str,
        repository_name: str,
    ) -> DgApiSchedule:
        result = self._client.get_schedule(
            schedule_selector=ScheduleSelector(
                repositoryLocationName=repository_location_name,
                repositoryName=repository_name,
                scheduleName=schedule_name,
            )
        ).schedule_or_error

        match result.typename__:
            case "Schedule":
                return self._build_schedule(
                    result,  # ty: ignore[invalid-argument-type]
                    repo_location_name=repository_location_name,
                    repo_name=repository_name,
                    next_tick_timestamp=(
                        result.schedule_state.next_tick.timestamp  # ty: ignore[unresolved-attribute]
                        if result.schedule_state.next_tick  # ty: ignore[unresolved-attribute]
                        else None
                    ),
                )
            case "ScheduleNotFoundError":
                raise DagsterPlusClientError(f"Error fetching schedule: {result.message}")  # ty: ignore[unresolved-attribute]
            case "PythonError":
                raise DagsterPlusServerError(f"Error fetching schedule: {result.message}")  # ty: ignore[unresolved-attribute]
            case _ as unreachable:
                assert_never(unreachable)

    def get_schedule_by_name(self, schedule_name: str) -> DgApiSchedule:
        location, repository = self._find_schedule_origin(schedule_name)
        return self.get_schedule(schedule_name, location, repository)

    def _find_schedule_origin(self, schedule_name: str) -> tuple[str, str]:
        """The (code location, repository) holding the schedule with this name.

        Uses the list-all query, which skips next ticks, so the lookup stays cheap.
        """
        result = self._client.list_repositories_with_schedules().repositories_or_error

        match result.typename__:
            case "RepositoryConnection":
                origins = [
                    (repo.location.name, repo.name)
                    for repo in result.nodes  # ty: ignore[unresolved-attribute]
                    for s in repo.schedules
                    if s.name == schedule_name
                ]
                if not origins:
                    raise DagsterPlusClientError(f"Schedule not found: {schedule_name}")
                if len(origins) > 1:
                    names = ", ".join(
                        f"{location}@{repository}" for location, repository in origins
                    )
                    raise DagsterPlusClientError(
                        f"Multiple schedules found with name '{schedule_name}' in code locations: {names}"
                    )
                return origins[0]
            case "RepositoryNotFoundError":
                raise DagsterPlusClientError(f"Error listing repositories: {result.message}")  # ty: ignore[unresolved-attribute]
            case "PythonError":
                raise DagsterPlusServerError(f"Error listing repositories: {result.message}")  # ty: ignore[unresolved-attribute]
            case _ as unreachable:
                assert_never(unreachable)

    def action_start_schedule(
        self,
        schedule_name: str,
        repository_location_name: str,
        repository_name: str,
    ) -> DgApiScheduleStateResult:
        result = self._client.start_schedule(
            schedule_selector=ScheduleSelector(
                repositoryLocationName=repository_location_name,
                repositoryName=repository_name,
                scheduleName=schedule_name,
            )
        ).start_schedule

        match result.typename__:
            case "ScheduleStateResult":
                state = result.schedule_state  # ty: ignore[unresolved-attribute]
                return DgApiScheduleStateResult(name=state.name, status=state.status)
            case "ScheduleNotFoundError":
                raise DagsterPlusClientError(f"Schedule not found: {result.message}")  # ty: ignore[unresolved-attribute]
            case "UnauthorizedError":
                raise DagsterPlusUnauthorizedError(f"Error starting schedule: {result.message}")  # ty: ignore[unresolved-attribute]
            case "PythonError":
                raise DagsterPlusServerError(f"Error starting schedule: {result.message}")  # ty: ignore[unresolved-attribute]
            case _ as unreachable:
                assert_never(unreachable)

    def action_stop_schedule(self, schedule_id: str) -> DgApiScheduleStateResult:
        """Stop a schedule by its id, as returned on `DgApiSchedule.id`."""
        result = self._client.stop_schedule(id=schedule_id).stop_running_schedule

        match result.typename__:
            case "ScheduleStateResult":
                state = result.schedule_state  # ty: ignore[unresolved-attribute]
                return DgApiScheduleStateResult(name=state.name, status=state.status)
            case "ScheduleNotFoundError":
                raise DagsterPlusClientError(f"Schedule not found: {result.message}")  # ty: ignore[unresolved-attribute]
            case "UnauthorizedError":
                raise DagsterPlusUnauthorizedError(f"Error stopping schedule: {result.message}")  # ty: ignore[unresolved-attribute]
            case "PythonError":
                raise DagsterPlusServerError(f"Error stopping schedule: {result.message}")  # ty: ignore[unresolved-attribute]
            case _ as unreachable:
                assert_never(unreachable)

    def _build_schedule(
        self,
        schedule: """GetScheduleScheduleOrErrorSchedule
        | ListRepositoriesWithSchedulesRepositoriesOrErrorRepositoryConnectionNodesSchedules
        | ListSchedulesSchedulesOrErrorSchedulesResults""",
        *,
        repo_location_name: str,
        repo_name: str,
        next_tick_timestamp: float | None,
    ) -> DgApiSchedule:
        return DgApiSchedule(
            id=schedule.id,
            name=schedule.name,
            status=schedule.schedule_state.status,
            cron_schedule=schedule.cron_schedule,
            pipeline_name=schedule.pipeline_name,
            code_location_origin=f"{repo_location_name}@{repo_name}",
            description=schedule.description,
            execution_timezone=schedule.execution_timezone,
            next_tick_timestamp=next_tick_timestamp,
        )
