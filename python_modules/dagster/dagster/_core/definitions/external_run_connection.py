"""The interface an integration implements so steps can launch work in its engine and suspend.

Not public: integrations implement a connection, and their resources and Pipes clients consume
one and expose it through ``get_external_run_connection()``. A Pipes client that does not support
external runs returns None there.
"""

import weakref
from abc import ABC, abstractmethod
from collections.abc import Mapping
from typing import TYPE_CHECKING, Any, ClassVar

from dagster._core.definitions.events import Failure
from dagster._core.definitions.external_run_status import ExternalRunStatus
from dagster._core.definitions.launch_handle import ExternalRunLaunchHandle, new_launch_handle

if TYPE_CHECKING:
    from dagster._core.definitions.result import MaterializeResult
    from dagster._core.execution.context.asset_execution_context import AssetExecutionContext
    from dagster._core.execution.context.op_execution_context import OpExecutionContext

# Connection classes whose engine_name was defaulted to the class name, so a subclass of one gets
# its own name rather than inheriting the default.
_DEFAULTED_ENGINE_NAMES: "weakref.WeakSet[type]" = weakref.WeakSet()


class ExternalRunConnection(ABC):
    """Starts, checks, and collects work in one external engine.

    A step calls ``launch`` and suspends; the host calls ``poll`` until the status is terminal,
    from a different process; the resumed step calls ``fetch_result``. The methods use the
    engine's own API and return results directly.
    """

    # The engine's display name, recorded on every handle and shown in run log messages. A class
    # that does not set it inherits the name an ancestor chose, or defaults to its own class name.
    engine_name: ClassVar[str] = "external engine"

    def __init_subclass__(cls, **kwargs) -> None:
        super().__init_subclass__(**kwargs)
        if "engine_name" in cls.__dict__:
            return
        for base in cls.__mro__[1:]:
            if base is ExternalRunConnection:
                break
            if "engine_name" in base.__dict__:
                if base in _DEFAULTED_ENGINE_NAMES:
                    break
                return
        cls.engine_name = cls.__name__
        _DEFAULTED_ENGINE_NAMES.add(cls)

    @abstractmethod
    def launch(
        self, context: "OpExecutionContext | AssetExecutionContext", *, idempotency_key: str
    ) -> ExternalRunLaunchHandle:
        """Start the work without waiting for it and return a handle built with
        ``launch_handle``.

        ``idempotency_key`` is stable within one attempt of a step, so an attempt that starts over
        after its worker crashed can return the work already started. A retry gets a new key and
        starts new work.
        """

    @abstractmethod
    def poll(self, handle: ExternalRunLaunchHandle) -> ExternalRunStatus:
        """Read the current state of the work once, without blocking on it.

        It may be called from several threads at once on the same connection. Put a time limit on
        any network call: a poll that never returns holds one of the code server's shared poll
        threads until the code server restarts, and once all of them are held, nothing in the
        code location is polled.
        """

    @abstractmethod
    def fetch_result(
        self, context: "OpExecutionContext | AssetExecutionContext", handle: ExternalRunLaunchHandle
    ) -> "MaterializeResult":
        """Report finished work as a materialization, or raise ``Failure`` if it failed.

        Only called after ``poll`` reported a terminal state; raise if the work is still running.
        """

    @abstractmethod
    def cancel(self, handle: ExternalRunLaunchHandle) -> None:
        """Ask the engine to stop the work.

        It may be called on work that has already finished, which it should leave as it is. Put a
        time limit on any network call: cancels share a few threads on the code server, so one
        that never returns holds a thread that other cancels need.
        """

    def launch_handle(
        self,
        context: "OpExecutionContext | AssetExecutionContext",
        *,
        external_run_id: str,
        external_run_url: str | None = None,
        extras: Mapping[str, Any] | None = None,
    ) -> ExternalRunLaunchHandle:
        """The handle for work this connection just started, for ``launch`` to return."""
        return new_launch_handle(
            context,
            engine_name=self.engine_name,
            external_run_id=external_run_id,
            external_run_url=external_run_url,
            extras=extras,
        )


def external_run_connection_from(source: object) -> ExternalRunConnection:
    """The connection itself, or the one a resource or Pipes client provides through
    ``get_external_run_connection()``.
    """
    connection = _connection_or_none(source)
    if connection is None:
        raise Failure(
            "Expected an external-run connection, or a resource or Pipes client that provides one"
            f" through get_external_run_connection(); got {type(source).__name__}."
        )
    return connection


def provides_external_run_connection(source: object) -> bool:
    return _connection_or_none(source) is not None


def _connection_or_none(source: object) -> ExternalRunConnection | None:
    if isinstance(source, ExternalRunConnection):
        return source
    get_connection = getattr(source, "get_external_run_connection", None)
    if callable(get_connection):
        connection = get_connection()
        if isinstance(connection, ExternalRunConnection):
            return connection
    return None
