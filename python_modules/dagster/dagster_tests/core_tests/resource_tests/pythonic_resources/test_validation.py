from typing import Any, Callable, Optional  # noqa: UP035

import dagster as dg
import pytest
from pydantic import Field, ValidationError, field_validator, validator


def test_validator_default_contract_nested() -> None:
    # ensures Pydantic's validator decorator works as expected
    # in particular that it does not validate default values
    # but does validate any explicit inputs matching the default
    class InnerConfig(dg.Config):
        name: str | None = None

        @validator("name")
        def name_must_not_be_provided(cls, name):
            raise ValueError("Inner always errors with a non-default value!")

    class MyResource(dg.ConfigurableResource):
        inner: InnerConfig
        name: str | None = None

        @validator("name")
        def name_must_not_be_provided(cls, name):
            raise ValueError("Resource always errors with a non-default value!")

    MyResource(inner=InnerConfig())
    with pytest.raises(ValidationError, match="Resource always errors with a non-default value!"):
        MyResource(inner=InnerConfig(), name=None)
    with pytest.raises(ValidationError, match="Inner always errors with a non-default value!"):
        MyResource(inner=InnerConfig(name=None))

    executed = {}

    @dg.op
    def my_op(resource: MyResource) -> None:
        executed["my_op"] = True

    @dg.job
    def my_job() -> None:
        my_op()

    assert my_job.execute_in_process(
        resources={"resource": MyResource(inner=InnerConfig())}
    ).success
    assert executed["my_op"]

    executed.clear()


class Client:
    pass


class ClientResource(dg.ConfigurableResource):
    client: dg.ResourceDependency[Client]


def _materialize_with_resource(resource: Any) -> Any:
    seen = {}

    @dg.asset
    def my_asset(my_resource: dg.ResourceParam[Any]) -> None:
        seen["client"] = my_resource.client

    defs = dg.Definitions(assets=[my_asset], resources={"my_resource": resource})
    assert defs.resolve_implicit_global_asset_job_def().execute_in_process().success
    return seen["client"]


def test_missing_resource_dependency() -> None:
    class ClientIOManager(dg.ConfigurableIOManager):
        client: dg.ResourceDependency[Client]
        aliased: dg.ResourceDependency[Client] = Field(alias="aliased_client")

        def handle_output(self, context, obj) -> None: ...

        def load_input(self, context) -> None: ...

    with pytest.raises(
        dg.DagsterInvalidDefinitionError,
        match="ClientResource is missing required resource dependencies: 'client'",
    ):
        ClientResource()

    with pytest.raises(
        dg.DagsterInvalidDefinitionError,
        match="ClientIOManager is missing required resource dependencies: 'client', 'aliased_client'",
    ):
        ClientIOManager()


def test_missing_callable_resource_dependency() -> None:
    # typing.Callable has NoneType in its arguments, but the dependency itself is not optional
    class CallbackResource(dg.ConfigurableResource):
        callback: dg.ResourceDependency[Callable[[str], None]]

    with pytest.raises(
        dg.DagsterInvalidDefinitionError,
        match="CallbackResource is missing required resource dependencies: 'callback'",
    ):
        CallbackResource()


def test_missing_resource_dependency_configure_at_launch() -> None:
    partial_resource = ClientResource.configure_at_launch()
    with pytest.raises(
        dg.DagsterInvalidDefinitionError,
        match="ClientResource is missing required resource dependencies: 'client'",
    ):
        _materialize_with_resource(partial_resource)

    client = Client()
    assert _materialize_with_resource(ClientResource.configure_at_launch(client=client)) is client


def test_resource_dependency_allowed_none() -> None:
    class DefaultNoneResource(dg.ConfigurableResource):
        client: dg.ResourceDependency[Client] = None  # ty: ignore[invalid-assignment]

    class OptionalResource(dg.ConfigurableResource):
        client: dg.ResourceDependency[Client | None]

    class TypingOptionalResource(dg.ConfigurableResource):
        client: dg.ResourceDependency[Optional[Client]]  # noqa: UP045

    class OuterOptionalResource(dg.ConfigurableResource):
        client: Optional[dg.ResourceDependency[Client]]  # noqa: UP045

    for resource in (
        ClientResource(client=None),
        ClientResource.configure_at_launch(client=None),
        DefaultNoneResource(),
        OptionalResource(),
        TypingOptionalResource(),
        OuterOptionalResource(),
    ):
        assert _materialize_with_resource(resource) is None


def test_resource_dependency_filled_without_input() -> None:
    client = Client()

    class DefaultFactoryResource(dg.ConfigurableResource):
        client: dg.ResourceDependency[Client] = Field(default_factory=lambda: client)  # ty: ignore[invalid-assignment]

    class ValidatorResource(dg.ConfigurableResource):
        client: dg.ResourceDependency[Client]

        @field_validator("client", mode="before")
        @classmethod
        def default_client(cls, value: Any) -> Any:
            return value or client

    assert _materialize_with_resource(DefaultFactoryResource()) is client
    assert _materialize_with_resource(ValidatorResource()) is client
