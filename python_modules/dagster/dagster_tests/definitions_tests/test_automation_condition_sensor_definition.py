import warnings

import dagster as dg
import pytest
from dagster import AssetSelection, DefaultSensorStatus
from dagster._check import ParameterCheckError
from dagster._core.definitions.asset_key import AssetJobKey
from dagster._core.definitions.declarative_automation.automation_condition import (
    AutomationCondition,
)
from dagster._core.instance import DagsterInstance
from dagster._core.remote_representation.external_data import SensorSnap
from dagster._utils.warnings import BetaWarning
from dagster_test.toys.auto_materializing.large_graph import AssetLayerConfig, build_assets


@pytest.mark.parametrize(
    "selection", [AssetSelection.all(), AssetSelection.assets("asset1", "asset2")]
)
@pytest.mark.parametrize("user_code", [True, False])
def test_constructor(selection: AssetSelection, user_code: bool) -> None:
    tags = {"apple": "banana", "orange": "kiwi"}
    automation_sensor = dg.AutomationConditionSensorDefinition(
        "foo",
        target=selection,
        run_tags=tags,
        description="fdsjkl",
        default_status=DefaultSensorStatus.RUNNING,
        minimum_interval_seconds=50,
        use_user_code_server=user_code,
    )
    assert automation_sensor.name == "foo"
    assert automation_sensor.run_tags == tags
    assert automation_sensor.asset_selection == selection
    assert automation_sensor.description == "fdsjkl"
    assert automation_sensor.default_status == DefaultSensorStatus.RUNNING
    assert automation_sensor.minimum_interval_seconds == 50

    if not user_code:
        with pytest.raises(
            NotImplementedError,
            match=r"Automation condition sensors cannot be evaluated like regular user-space sensors.",
        ):
            automation_sensor(dg.build_sensor_context())


@pytest.mark.parametrize("user_code", [True, False])
def test_owners(user_code: bool) -> None:
    owners = ["user@example.com", "team:data"]
    sensor = dg.AutomationConditionSensorDefinition(
        "foo", target="*", use_user_code_server=user_code, owners=owners
    )
    assert sensor.owners == owners

    # owners survive the sensor being rebuilt via with_attributes
    defs = dg.Definitions(sensors=[sensor]).with_definition_metadata_update(
        lambda metadata: {**metadata, "foo": "bar"}
    )
    updated_sensor = defs.get_sensor_def("foo")
    assert updated_sensor.metadata["foo"].value == "bar"
    assert updated_sensor.owners == owners

    # owners reach the sensor snapshot that the UI reads from
    repo = defs.get_repository_def()
    assert SensorSnap.from_def(repo.get_sensor_def("foo"), repo).owners == owners


def test_owners_validation() -> None:
    with pytest.raises(
        dg.DagsterInvalidDefinitionError,
        match="Owner must be an email address or a team name prefixed with 'team:'",
    ):
        dg.AutomationConditionSensorDefinition("foo", target="*", owners=["not-an-owner"])


def _beta_warning_params(caught: list[warnings.WarningMessage]) -> set[str]:
    return {str(w.message).split("`")[1] for w in caught if issubclass(w.category, BetaWarning)}


@pytest.mark.parametrize("owners", [None, ["team:data"]])
def test_with_attributes_does_not_warn(owners: list[str] | None) -> None:
    def build() -> dg.AutomationConditionSensorDefinition:
        return dg.AutomationConditionSensorDefinition(
            "foo", target="*", use_user_code_server=True, owners=owners
        )

    expected_params = {"use_user_code_server", *(["owners"] if owners else [])}

    # constructing the sensor warns about the beta params the user passed
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always", BetaWarning)
        sensor = build()
    assert expected_params <= _beta_warning_params(caught)

    # rebuilding it internally does not warn again
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always", BetaWarning)
        updated_sensor = sensor.with_attributes(metadata={"foo": "bar"})
    assert _beta_warning_params(caught) == set()
    assert updated_sensor.owners == (owners or [])
    assert updated_sensor.metadata["foo"].value == "bar"

    # warnings are back on afterwards
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always", BetaWarning)
        build()
    assert expected_params <= _beta_warning_params(caught)


def test_default_condition() -> None:
    with pytest.raises(ParameterCheckError, match="non-user-code"):
        dg.AutomationConditionSensorDefinition(
            "foo", target="*", default_condition=AutomationCondition.eager()
        )

    sensor = dg.AutomationConditionSensorDefinition(
        "foo",
        target="*",
        default_condition=AutomationCondition.eager(),
        use_user_code_server=True,
    )
    assert sensor.default_condition == AutomationCondition.eager()


def test_asset_job_keys_not_supported_with_user_code_server() -> None:
    with pytest.raises(ParameterCheckError, match="job automation conditions"):
        dg.AutomationConditionSensorDefinition(
            "foo",
            target="*",
            use_user_code_server=True,
            asset_job_keys={AssetJobKey(job_name="some_job")},
        )

    # fine on a daemon-evaluated sensor
    sensor = dg.AutomationConditionSensorDefinition(
        "foo", target="*", asset_job_keys={AssetJobKey(job_name="some_job")}
    )
    assert sensor.asset_job_keys == {AssetJobKey(job_name="some_job")}

    # an empty set does not trip the guard
    sensor = dg.AutomationConditionSensorDefinition(
        "foo", target="*", use_user_code_server=True, asset_job_keys=set()
    )
    assert sensor.asset_job_keys == set()


def test_limits() -> None:
    sensor = dg.AutomationConditionSensorDefinition("foo", target="*", use_user_code_server=True)

    defs = dg.Definitions(
        assets=build_assets(
            "test",
            layer_configs=[AssetLayerConfig(1000)],
            automation_condition=AutomationCondition.eager(),
        )
    )
    with pytest.raises(
        dg.DagsterInvalidInvocationError, match='"foo" targets 1000 assets or checks'
    ):
        sensor(
            dg.build_sensor_context(
                instance=DagsterInstance.ephemeral(),
                repository_def=defs.get_repository_def(),
            ),
        )

    # more than 500 total assets, but only 400 with a condition
    with_condition = build_assets(
        "cond",
        layer_configs=[AssetLayerConfig(400)],
        automation_condition=AutomationCondition.eager(),
    )
    without_condition = build_assets(
        "no_cond",
        layer_configs=[AssetLayerConfig(400)],
        automation_condition=None,
    )
    defs = dg.Definitions(assets=[*with_condition, *without_condition])
    sensor(
        dg.build_sensor_context(
            instance=DagsterInstance.ephemeral(),
            repository_def=defs.get_repository_def(),
        ),
    )
