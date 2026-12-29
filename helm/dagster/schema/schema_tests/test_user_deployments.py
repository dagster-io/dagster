import json
import subprocess
from typing import Any

import pytest
from dagster_k8s.models import k8s_model_from_dict, k8s_snake_case_dict
from kubernetes import client as k8s_client
from kubernetes.client import models
from pydantic import ValidationError
from schema.charts.dagster.subschema.global_ import Global
from schema.charts.dagster.subschema.service_account import ServiceAccount
from schema.charts.dagster.values import DagsterHelmValues
from schema.charts.dagster_user_deployments.subschema.user_deployments import (
    ReadinessProbeWithEnabled,
    UserDeployment,
    UserDeploymentIncludeConfigInLaunchedRuns,
    UserDeployments,
    normalize_deployments,
)
from schema.charts.dagster_user_deployments.values import DagsterUserDeploymentsHelmValues
from schema.charts.utils import kubernetes
from schema.utils.helm_template import HelmTemplate

from schema_tests.utils import create_complex_user_deployment, create_simple_user_deployment


@pytest.fixture(name="template")
def helm_template() -> HelmTemplate:
    return HelmTemplate(
        helm_dir_path="helm/dagster",
        subchart_paths=["charts/dagster-user-deployments"],
        output="charts/dagster-user-deployments/templates/deployment-user.yaml",
        model=models.V1Deployment,
    )


@pytest.fixture(name="full_template")
def full_helm_template() -> HelmTemplate:
    return HelmTemplate(
        helm_dir_path="helm/dagster",
        subchart_paths=["charts/dagster-user-deployments"],
    )


@pytest.fixture(name="subchart_template")
def subchart_helm_template() -> HelmTemplate:
    return HelmTemplate(
        helm_dir_path="helm/dagster/charts/dagster-user-deployments",
        subchart_paths=[],
        output="templates/deployment-user.yaml",
        model=models.V1Deployment,
    )


@pytest.fixture()
def user_deployment_configmap_template() -> HelmTemplate:
    return HelmTemplate(
        helm_dir_path="helm/dagster",
        subchart_paths=["charts/dagster-user-deployments"],
        output="charts/dagster-user-deployments/templates/configmap-env-user.yaml",
        model=models.V1ConfigMap,
    )


def assert_user_deployment_template(
    t: HelmTemplate, templates: list[models.V1Deployment], values: DagsterHelmValues
):
    assert len(templates) == len(values.dagsterUserDeployments.deployments)

    for template, deployment_values in zip(templates, values.dagsterUserDeployments.deployments):
        # Assert simple stuff
        assert len(template.spec.template.spec.containers) == 1
        assert template.spec.template.spec.containers[0].image == deployment_values.image.name
        assert (
            template.spec.template.spec.containers[0].image_pull_policy
            == deployment_values.image.pullPolicy
        )
        assert not template.spec.template.spec.containers[0].command
        assert template.spec.template.spec.containers[0].args[:5] == [
            "dagster",
            "api",
            "grpc",
            "-h",
            "0.0.0.0",
        ]

        # Assert labels
        assert template.spec.template.metadata.labels["deployment"] == deployment_values.name
        if deployment_values.labels:
            pod_spec_labels = template.spec.template.metadata.labels
            assert set(deployment_values.labels.items()).issubset(pod_spec_labels.items())

        # Assert annotations
        if deployment_values.annotations:
            template_deployment_annotations = t.api_client.sanitize_for_serialization(
                template.metadata.annotations
            )
            template_deployment_pod_annotations = t.api_client.sanitize_for_serialization(
                template.spec.template.metadata.annotations
            )
            annotations_values = json.loads(deployment_values.annotations.json(exclude_none=True))

            assert template_deployment_annotations == annotations_values
            assert template_deployment_pod_annotations.items() >= annotations_values.items()

        # Assert node selector
        if deployment_values.nodeSelector:
            template_node_selector = t.api_client.sanitize_for_serialization(
                template.spec.template.spec.node_selector
            )
            node_selector_values = json.loads(
                deployment_values.nodeSelector.json(exclude_none=True)
            )

            assert template_node_selector == node_selector_values

        # Assert affinity
        if deployment_values.affinity:
            template_affinity = t.api_client.sanitize_for_serialization(
                template.spec.template.spec.affinity
            )
            affinity_values = json.loads(deployment_values.affinity.json(exclude_none=True))

            assert template_affinity == affinity_values

        # Assert tolerations
        if deployment_values.tolerations:
            template_tolerations = t.api_client.sanitize_for_serialization(
                template.spec.template.spec.tolerations
            )
            tolerations_values = json.loads(deployment_values.tolerations.json(exclude_none=True))

            assert template_tolerations == tolerations_values

        # Assert pod security context
        if deployment_values.podSecurityContext:
            template_pod_security_context = t.api_client.sanitize_for_serialization(
                template.spec.template.spec.security_context
            )
            pod_security_context_values = json.loads(
                deployment_values.podSecurityContext.json(exclude_none=True)
            )

            assert template_pod_security_context == pod_security_context_values

        # Assert security context
        if deployment_values.securityContext:
            template_container_security_context = t.api_client.sanitize_for_serialization(
                template.spec.template.spec.containers[0].security_context
            )
            security_context_values = json.loads(
                deployment_values.securityContext.json(exclude_none=True)
            )

            assert template_container_security_context == security_context_values

        # Assert resources
        if deployment_values.resources:
            template_resources = t.api_client.sanitize_for_serialization(
                template.spec.template.spec.containers[0].resources
            )
            resource_values = json.loads(deployment_values.resources.json(exclude_none=True))

            assert template_resources == resource_values


def test_deployments_enabled_subchart_disabled(template: HelmTemplate, capfd):
    with pytest.raises(subprocess.CalledProcessError):
        template.render(
            DagsterHelmValues.construct(
                dagsterUserDeployments=UserDeployments.construct(
                    enabled=True,
                    enableSubchart=False,
                    deployments=[create_simple_user_deployment("simple-deployment-one")],
                )
            ),
        )

    _, err = capfd.readouterr()
    assert "Error: could not find template" in err


def test_deployments_disabled_subchart_enabled(template: HelmTemplate, capfd):
    with pytest.raises(subprocess.CalledProcessError):
        template.render(
            DagsterHelmValues.construct(
                dagsterUserDeployments=UserDeployments.construct(
                    enabled=False,
                    enableSubchart=True,
                    deployments=[create_simple_user_deployment("simple-deployment-one")],
                )
            ),
        )

    _, err = capfd.readouterr()
    assert (
        "dagster-user-deployments subchart cannot be enabled if workspace.yaml is not created"
        in err
    )


def test_deployments_disabled_subchart_disabled(template: HelmTemplate, capfd):
    with pytest.raises(subprocess.CalledProcessError):
        template.render(
            DagsterHelmValues.construct(
                dagsterUserDeployments=UserDeployments.construct(
                    enabled=False,
                    enableSubchart=False,
                    deployments=[create_simple_user_deployment("simple-deployment-one")],
                )
            )
        )

    _, err = capfd.readouterr()
    assert "Error: could not find template" in err


@pytest.mark.parametrize(
    "helm_values",
    [
        DagsterHelmValues.construct(
            dagsterUserDeployments=UserDeployments.construct(
                enabled=True,
                enableSubchart=True,
                deployments=[create_simple_user_deployment("simple-deployment-one")],
            )
        ),
        DagsterHelmValues.construct(
            dagsterUserDeployments=UserDeployments.construct(
                enabled=True,
                enableSubchart=True,
                deployments=[create_complex_user_deployment("complex-deployment-one")],
            )
        ),
        DagsterHelmValues.construct(
            dagsterUserDeployments=UserDeployments.construct(
                enabled=True,
                enableSubchart=True,
                deployments=[
                    create_simple_user_deployment("simple-deployment-one"),
                    create_simple_user_deployment("simple-deployment-two"),
                ],
            )
        ),
        DagsterHelmValues.construct(
            dagsterUserDeployments=UserDeployments.construct(
                enabled=True,
                enableSubchart=True,
                deployments=[
                    create_complex_user_deployment("complex-deployment-one"),
                    create_complex_user_deployment("complex-deployment-two"),
                    create_simple_user_deployment("simple-deployment-three"),
                ],
            )
        ),
    ],
    ids=[
        "single user deployment",
        "multi user deployment",
        "complex, single user deployment",
        "complex, multi user deployment",
    ],
)
def test_deployments_render(helm_values: DagsterHelmValues, template: HelmTemplate):
    user_deployments = template.render(helm_values)

    assert_user_deployment_template(template, user_deployments, helm_values)


def test_chart_does_not_render(full_template: HelmTemplate, capfd):
    helm_values = DagsterHelmValues.construct(
        dagsterUserDeployments=UserDeployments.construct(
            enabled=False,
            enableSubchart=True,
            deployments=[create_simple_user_deployment("simple-deployment-one")],
        )
    )

    with pytest.raises(subprocess.CalledProcessError):
        full_template.render(helm_values)

    _, err = capfd.readouterr()
    assert (
        "dagster-user-deployments subchart cannot be enabled if workspace.yaml is not created."
        in err
    )


@pytest.mark.parametrize(
    "helm_values",
    [
        DagsterHelmValues.construct(
            dagsterUserDeployments=UserDeployments.construct(
                enabled=True,
                enableSubchart=False,
                deployments=[
                    create_simple_user_deployment("simple-deployment-one"),
                ],
            )
        ),
        DagsterHelmValues.construct(
            dagsterUserDeployments=UserDeployments.construct(
                enabled=True,
                enableSubchart=False,
                deployments=[
                    create_complex_user_deployment("complex-deployment-one"),
                    create_complex_user_deployment("complex-deployment-two"),
                    create_simple_user_deployment("simple-deployment-three"),
                ],
            )
        ),
    ],
    ids=[
        "single user deployment enabled, subchart disabled",
        "multiple user deployments enabled, subchart disabled",
    ],
)
def test_chart_does_render(helm_values: DagsterHelmValues, full_template: HelmTemplate):
    templates = full_template.render(helm_values)

    assert templates


@pytest.mark.parametrize(
    "helm_values",
    [
        DagsterHelmValues.construct(
            dagsterUserDeployments=UserDeployments.construct(
                enabled=True,
                enableSubchart=True,
                deployments=[
                    create_simple_user_deployment("simple-deployment-one"),
                ],
            )
        ),
        DagsterHelmValues.construct(
            dagsterUserDeployments=UserDeployments.construct(
                enabled=True,
                enableSubchart=True,
                deployments=[
                    create_complex_user_deployment("complex-deployment-one"),
                    create_complex_user_deployment("complex-deployment-two"),
                    create_simple_user_deployment("simple-deployment-three"),
                ],
            )
        ),
    ],
    ids=[
        "single user deployment enabled",
        "multiple user deployments enabled",
    ],
)
def test_user_deployment_checksum_unchanged(helm_values: DagsterHelmValues, template: HelmTemplate):
    pre_upgrade_templates = template.render(helm_values)
    post_upgrade_templates = template.render(helm_values)

    # User deployment templates with the same Helm values should not redeploy in a Helm upgrade
    for pre_upgrade_user_deployment, post_upgrade_user_deployment in zip(
        pre_upgrade_templates, post_upgrade_templates
    ):
        pre_upgrade_checksum = pre_upgrade_user_deployment.spec.template.metadata.annotations[
            "checksum/dagster-user-deployment"
        ]
        post_upgrade_checksum = post_upgrade_user_deployment.spec.template.metadata.annotations[
            "checksum/dagster-user-deployment"
        ]

        assert pre_upgrade_checksum == post_upgrade_checksum


def test_user_deployment_checksum_changes(template: HelmTemplate):
    pre_upgrade_helm_values = DagsterHelmValues.construct(
        dagsterUserDeployments=UserDeployments.construct(
            enabled=True,
            enableSubchart=True,
            deployments=[
                create_simple_user_deployment("deployment-one"),
                create_simple_user_deployment("deployment-two"),
            ],
        )
    )
    post_upgrade_helm_values = DagsterHelmValues.construct(
        dagsterUserDeployments=UserDeployments.construct(
            enabled=True,
            enableSubchart=True,
            deployments=[
                create_complex_user_deployment("deployment-one"),
                create_complex_user_deployment("deployment-two"),
            ],
        )
    )

    pre_upgrade_templates = template.render(pre_upgrade_helm_values)
    post_upgrade_templates = template.render(post_upgrade_helm_values)

    # User deployment templates with the same Helm values should not redeploy in a Helm upgrade
    for pre_upgrade_user_deployment, post_upgrade_user_deployment in zip(
        pre_upgrade_templates, post_upgrade_templates
    ):
        pre_upgrade_checksum = pre_upgrade_user_deployment.spec.template.metadata.annotations[
            "checksum/dagster-user-deployment"
        ]
        post_upgrade_checksum = post_upgrade_user_deployment.spec.template.metadata.annotations[
            "checksum/dagster-user-deployment"
        ]

        assert pre_upgrade_checksum != post_upgrade_checksum


def _fixed_server_id_arg(deployment: models.V1Deployment) -> str:
    args = deployment.spec.template.spec.containers[0].args
    assert "--fixed-server-id" in args
    return args[args.index("--fixed-server-id") + 1]


def test_grpc_fixed_server_id_matches_checksum(template: HelmTemplate):
    # The gRPC server id is the deployment checksum, so every replica shares one
    # id that changes only when the deployment is redeployed.
    helm_values = DagsterHelmValues.construct(
        dagsterUserDeployments=UserDeployments.construct(
            enabled=True,
            enableSubchart=True,
            deployments=[
                create_simple_user_deployment("deployment-one"),
                create_complex_user_deployment("deployment-two"),
            ],
        )
    )
    for deployment in template.render(helm_values):
        assert (
            _fixed_server_id_arg(deployment)
            == deployment.spec.template.metadata.annotations["checksum/dagster-user-deployment"]
        )


def test_grpc_fixed_server_id_unchanged_across_identical_renders(template: HelmTemplate):
    helm_values = DagsterHelmValues.construct(
        dagsterUserDeployments=UserDeployments.construct(
            enabled=True,
            enableSubchart=True,
            deployments=[create_simple_user_deployment("deployment-one")],
        )
    )
    pre_upgrade_templates = template.render(helm_values)
    post_upgrade_templates = template.render(helm_values)

    for pre_upgrade_deployment, post_upgrade_deployment in zip(
        pre_upgrade_templates, post_upgrade_templates
    ):
        assert _fixed_server_id_arg(pre_upgrade_deployment) == _fixed_server_id_arg(
            post_upgrade_deployment
        )


def test_grpc_fixed_server_id_changes_when_config_changes(template: HelmTemplate):
    pre_upgrade_helm_values = DagsterHelmValues.construct(
        dagsterUserDeployments=UserDeployments.construct(
            enabled=True,
            enableSubchart=True,
            deployments=[create_simple_user_deployment("deployment-one")],
        )
    )
    post_upgrade_helm_values = DagsterHelmValues.construct(
        dagsterUserDeployments=UserDeployments.construct(
            enabled=True,
            enableSubchart=True,
            deployments=[create_complex_user_deployment("deployment-one")],
        )
    )

    [pre_upgrade_deployment] = template.render(pre_upgrade_helm_values)
    [post_upgrade_deployment] = template.render(post_upgrade_helm_values)

    assert _fixed_server_id_arg(pre_upgrade_deployment) != _fixed_server_id_arg(
        post_upgrade_deployment
    )


def test_code_server_has_no_fixed_server_id(template: HelmTemplate):
    # Code servers reload in place by changing their own server id; pinning one
    # would suppress that signal, so the flag is only injected for `api grpc`.
    deployment = UserDeployment.construct(
        name="foo",
        image=kubernetes.Image(repository="repo/foo", tag="tag1", pullPolicy="Always"),
        codeServerArgs=["-m", "foo"],
        port=3030,
    )
    helm_values = DagsterHelmValues.construct(
        dagsterUserDeployments=UserDeployments.construct(deployments=[deployment])
    )

    [dagster_user_deployment] = template.render(helm_values)
    assert "--fixed-server-id" not in dagster_user_deployment.spec.template.spec.containers[0].args


def test_code_server_rejects_multiple_replicas(template: HelmTemplate, capfd):
    deployment = UserDeployment.construct(
        name="foo",
        image=kubernetes.Image(repository="repo/foo", tag="tag1", pullPolicy="Always"),
        codeServerArgs=["-m", "foo"],
        port=3030,
        replicaCount=2,
    )
    with pytest.raises(subprocess.CalledProcessError):
        template.render(
            DagsterHelmValues.construct(
                dagsterUserDeployments=UserDeployments.construct(deployments=[deployment])
            )
        )

    _, err = capfd.readouterr()
    assert "codeServerArgs cannot be used with replicaCount > 1" in err


@pytest.mark.parametrize("enabled", [True, False])
def test_startup_probe_enabled(template: HelmTemplate, enabled: bool):
    deployment = create_simple_user_deployment("foo")
    deployment.startupProbe = kubernetes.StartupProbe.construct(enabled=enabled)
    helm_values = DagsterHelmValues.construct(
        dagsterUserDeployments=UserDeployments.construct(deployments=[deployment])
    )

    dagster_user_deployment = template.render(helm_values)
    assert len(dagster_user_deployment) == 1
    dagster_user_deployment = dagster_user_deployment[0]

    assert len(dagster_user_deployment.spec.template.spec.containers) == 1
    container = dagster_user_deployment.spec.template.spec.containers[0]

    assert (container.startup_probe is not None) == enabled


def test_readiness_probe_enabled_by_default(template: HelmTemplate):
    deployment = create_simple_user_deployment("foo")
    helm_values = DagsterHelmValues.construct(
        dagsterUserDeployments=UserDeployments.construct(deployments=[deployment])
    )

    dagster_user_deployment = template.render(helm_values)
    assert len(dagster_user_deployment) == 1
    dagster_user_deployment = dagster_user_deployment[0]

    assert len(dagster_user_deployment.spec.template.spec.containers) == 1
    container = dagster_user_deployment.spec.template.spec.containers[0]

    assert container.startup_probe is None
    assert container.startup_probe is None
    assert container.readiness_probe is not None
    assert container.readiness_probe._exec.command == [  # noqa: SLF001
        "dagster",
        "api",
        "grpc-health-check",
        "-p",
        "3030",
    ]
    assert container.readiness_probe.timeout_seconds == 10


def test_readiness_probe_can_be_disabled(template: HelmTemplate):
    deployment = create_simple_user_deployment("foo")
    deployment.readinessProbe = ReadinessProbeWithEnabled.construct(enabled=False)
    helm_values = DagsterHelmValues.construct(
        dagsterUserDeployments=UserDeployments.construct(deployments=[deployment])
    )

    dagster_user_deployment = template.render(helm_values)
    assert len(dagster_user_deployment) == 1
    dagster_user_deployment = dagster_user_deployment[0]

    assert len(dagster_user_deployment.spec.template.spec.containers) == 1
    container = dagster_user_deployment.spec.template.spec.containers[0]

    assert container.startup_probe is None
    assert container.startup_probe is None
    assert container.readiness_probe is None


def test_readiness_probe_can_be_customized(template: HelmTemplate):
    deployment = create_simple_user_deployment("foo")
    deployment.readinessProbe = ReadinessProbeWithEnabled.construct(enabled=True, timeoutSeconds=42)
    helm_values = DagsterHelmValues.construct(
        dagsterUserDeployments=UserDeployments.construct(deployments=[deployment])
    )

    dagster_user_deployment = template.render(helm_values)
    assert len(dagster_user_deployment) == 1
    dagster_user_deployment = dagster_user_deployment[0]

    assert len(dagster_user_deployment.spec.template.spec.containers) == 1
    container = dagster_user_deployment.spec.template.spec.containers[0]

    assert container.startup_probe is None
    assert container.startup_probe is None
    assert container.readiness_probe is not None
    assert container.readiness_probe._exec.command == [  # noqa: SLF001
        "dagster",
        "api",
        "grpc-health-check",
        "-p",
        "3030",
    ]
    assert container.readiness_probe.timeout_seconds == 42


def test_readiness_probes_subchart(subchart_template: HelmTemplate):
    deployment = create_simple_user_deployment(
        "foo",
    )
    deployment.readinessProbe = kubernetes.ReadinessProbe.construct(timeout_seconds=3)
    helm_values = DagsterHelmValues.construct(
        dagsterUserDeployments=UserDeployments.construct(deployments=[deployment])
    )

    dagster_user_deployment = subchart_template.render(helm_values)
    assert len(dagster_user_deployment) == 1
    dagster_user_deployment = dagster_user_deployment[0]

    assert len(dagster_user_deployment.spec.template.spec.containers) == 1
    container = dagster_user_deployment.spec.template.spec.containers[0]

    assert container.startup_probe is None
    assert container.startup_probe is None
    assert container.readiness_probe is not None


def test_startup_probe_exec(template: HelmTemplate):
    deployment = create_simple_user_deployment("foo")
    deployment.startupProbe = kubernetes.StartupProbe.construct(
        enabled=True, exec=dict(command=["my", "command"])
    )
    helm_values = DagsterHelmValues.construct(
        dagsterUserDeployments=UserDeployments.construct(deployments=[deployment])
    )

    dagster_user_deployment = template.render(helm_values)
    assert len(dagster_user_deployment) == 1
    dagster_user_deployment = dagster_user_deployment[0]

    assert len(dagster_user_deployment.spec.template.spec.containers) == 1
    container = dagster_user_deployment.spec.template.spec.containers[0]

    assert container.startup_probe._exec.command == [  # noqa: SLF001
        "my",
        "command",
    ]


def test_startup_probe_default_exec(template: HelmTemplate):
    deployment = create_simple_user_deployment("foo")
    deployment.startupProbe = kubernetes.StartupProbe.construct(enabled=True)
    helm_values = DagsterHelmValues.construct(
        dagsterUserDeployments=UserDeployments.construct(deployments=[deployment])
    )

    dagster_user_deployment = template.render(helm_values)
    assert len(dagster_user_deployment) == 1
    dagster_user_deployment = dagster_user_deployment[0]

    assert len(dagster_user_deployment.spec.template.spec.containers) == 1
    container = dagster_user_deployment.spec.template.spec.containers[0]

    assert container.startup_probe._exec.command == [  # noqa: SLF001
        "dagster",
        "api",
        "grpc-health-check",
        "-p",
        str(deployment.port),
    ]


def test_readiness_probe_exec(template: HelmTemplate):
    deployment = create_simple_user_deployment("foo")
    deployment.readinessProbe = ReadinessProbeWithEnabled.construct(
        enabled=True, exec=dict(command=["my", "command"])
    )
    helm_values = DagsterHelmValues.construct(
        dagsterUserDeployments=UserDeployments.construct(deployments=[deployment])
    )

    dagster_user_deployment = template.render(helm_values)
    assert len(dagster_user_deployment) == 1
    dagster_user_deployment = dagster_user_deployment[0]

    assert len(dagster_user_deployment.spec.template.spec.containers) == 1
    container = dagster_user_deployment.spec.template.spec.containers[0]

    assert container.readiness_probe._exec.command == [  # noqa: SLF001
        "my",
        "command",
    ]


def test_liveness_probe_exec(template: HelmTemplate):
    deployment = create_simple_user_deployment("foo")
    deployment.livenessProbe = kubernetes.LivenessProbe.construct(
        exec=dict(command=["my", "command"])
    )
    helm_values = DagsterHelmValues.construct(
        dagsterUserDeployments=UserDeployments.construct(deployments=[deployment])
    )

    dagster_user_deployment = template.render(helm_values)
    assert len(dagster_user_deployment) == 1
    dagster_user_deployment = dagster_user_deployment[0]

    assert len(dagster_user_deployment.spec.template.spec.containers) == 1
    container = dagster_user_deployment.spec.template.spec.containers[0]

    assert container.liveness_probe._exec.command == [  # noqa: SLF001
        "my",
        "command",
    ]


@pytest.mark.parametrize(
    "probe_key, probe_model, probe_fields, container_attr",
    [
        ("readinessProbe", ReadinessProbeWithEnabled, {"enabled": True}, "readiness_probe"),
        ("livenessProbe", kubernetes.LivenessProbe, {}, "liveness_probe"),
        ("startupProbe", kubernetes.StartupProbe, {"enabled": True}, "startup_probe"),
    ],
)
@pytest.mark.parametrize(
    "handler_key, handler_attr",
    [
        ("grpc", "grpc"),
        ("httpGet", "http_get"),
        ("tcpSocket", "tcp_socket"),
    ],
)
def test_probe_non_exec_handler(
    template: HelmTemplate,
    probe_key: str,
    probe_model: Any,
    probe_fields: dict[str, Any],
    container_attr: str,
    handler_key: str,
    handler_attr: str,
):
    deployment = create_simple_user_deployment("foo")
    setattr(
        deployment,
        probe_key,
        probe_model.construct(**probe_fields, **{handler_key: dict(port=deployment.port)}),
    )
    helm_values = DagsterHelmValues.construct(
        dagsterUserDeployments=UserDeployments.construct(deployments=[deployment])
    )

    dagster_user_deployment = template.render(helm_values)
    assert len(dagster_user_deployment) == 1
    dagster_user_deployment = dagster_user_deployment[0]

    assert len(dagster_user_deployment.spec.template.spec.containers) == 1
    container = dagster_user_deployment.spec.template.spec.containers[0]

    # The default exec handler must not be appended alongside the supplied one:
    # a probe may only specify a single handler.
    probe = getattr(container, container_attr)
    assert getattr(probe, handler_attr).port == deployment.port
    assert probe._exec is None  # noqa: SLF001


@pytest.mark.parametrize("chart_version", ["0.11.0", "0.11.1"])
def test_user_deployment_default_image_tag_is_chart_version(
    template: HelmTemplate, chart_version: str
):
    helm_values = DagsterHelmValues.construct()

    user_deployments = template.render(helm_values, chart_version=chart_version)

    assert len(user_deployments) == 1

    image = user_deployments[0].spec.template.spec.containers[0].image
    _, image_tag = image.split(":")

    assert image_tag == chart_version


@pytest.mark.parametrize("tag", [5176135, "abc1234", "20220531.1", "1234"])
def test_user_deployment_tag_can_be_numeric(template: HelmTemplate, tag: str | int):
    deployment = create_simple_user_deployment("foo")
    deployment.image.tag = tag

    helm_values = DagsterHelmValues.construct(
        dagsterUserDeployments=UserDeployments.construct(
            enabled=True,
            enableSubchart=True,
            deployments=[deployment],
        )
    )

    user_deployments = template.render(helm_values)

    assert len(user_deployments) == 1

    image = user_deployments[0].spec.template.spec.containers[0].image
    _, image_tag = image.split(":")

    assert image_tag == str(tag)


def test_user_deployment_digest_takes_precedence_over_tag(template: HelmTemplate):
    """Test that when both digest and tag are provided, digest takes precedence."""
    deployment = create_simple_user_deployment("foo")
    deployment.image.tag = "v1.2.3"
    deployment.image.digest = "sha256:abc123def456789"

    helm_values = DagsterHelmValues.construct(
        dagsterUserDeployments=UserDeployments.construct(
            enabled=True,
            enableSubchart=True,
            deployments=[deployment],
        )
    )

    user_deployments = template.render(helm_values)

    assert len(user_deployments) == 1

    image = user_deployments[0].spec.template.spec.containers[0].image
    # Should use digest format: repository@digest
    assert image == "repo/foo@sha256:abc123def456789"


def test_user_deployment_digest_only(template: HelmTemplate):
    """Test that digest works without tag."""
    deployment = create_simple_user_deployment("foo")
    deployment.image.digest = "sha256:abc123def456789"

    helm_values = DagsterHelmValues.construct(
        dagsterUserDeployments=UserDeployments.construct(
            enabled=True,
            enableSubchart=True,
            deployments=[deployment],
        )
    )

    user_deployments = template.render(helm_values)

    assert len(user_deployments) == 1

    image = user_deployments[0].spec.template.spec.containers[0].image
    # Should use digest format: repository@digest
    assert image == "repo/foo@sha256:abc123def456789"


def test_init_container_with_string_image(template: HelmTemplate):
    """Test that init containers with legacy string image format still work."""
    deployment = create_simple_user_deployment("foo")
    deployment.initContainers = [
        kubernetes.Container.construct(
            None,
            name="init-test",
            image="busybox:latest",
            command=["sh", "-c", "echo hello"],
        )
    ]

    helm_values = DagsterHelmValues.construct(
        dagsterUserDeployments=UserDeployments.construct(
            enabled=True,
            enableSubchart=True,
            deployments=[deployment],
        )
    )

    user_deployments = template.render(helm_values)

    assert len(user_deployments) == 1
    init_containers = user_deployments[0].spec.template.spec.init_containers
    assert len(init_containers) == 1
    assert init_containers[0].name == "init-test"
    assert init_containers[0].image == "busybox:latest"
    assert init_containers[0].command == ["sh", "-c", "echo hello"]


def test_init_container_with_structured_image_tag(template: HelmTemplate):
    """Test init container with structured image format using tag."""
    deployment = create_simple_user_deployment("foo")
    deployment.initContainers = [
        kubernetes.InitContainerWithStructuredImage.construct(
            name="init-test",
            image=kubernetes.InitContainerImage(
                repository="busybox",
                tag="1.36",
            ),
            command=["sh", "-c", "echo hello"],
        )
    ]

    helm_values = DagsterHelmValues.construct(
        dagsterUserDeployments=UserDeployments.construct(
            enabled=True,
            enableSubchart=True,
            deployments=[deployment],
        )
    )

    user_deployments = template.render(helm_values)

    assert len(user_deployments) == 1
    init_containers = user_deployments[0].spec.template.spec.init_containers
    assert len(init_containers) == 1
    assert init_containers[0].name == "init-test"
    assert init_containers[0].image == "busybox:1.36"


def test_init_container_with_structured_image_digest(template: HelmTemplate):
    """Test init container with structured image format using digest."""
    deployment = create_simple_user_deployment("foo")
    deployment.initContainers = [
        kubernetes.InitContainerWithStructuredImage.construct(
            name="init-test",
            image=kubernetes.InitContainerImage(
                repository="busybox",
                digest="sha256:abc123def456",
            ),
            command=["sh", "-c", "echo hello"],
        )
    ]

    helm_values = DagsterHelmValues.construct(
        dagsterUserDeployments=UserDeployments.construct(
            enabled=True,
            enableSubchart=True,
            deployments=[deployment],
        )
    )

    user_deployments = template.render(helm_values)

    assert len(user_deployments) == 1
    init_containers = user_deployments[0].spec.template.spec.init_containers
    assert len(init_containers) == 1
    assert init_containers[0].name == "init-test"
    assert init_containers[0].image == "busybox@sha256:abc123def456"


def test_init_container_digest_takes_precedence_over_tag(template: HelmTemplate):
    """Test that digest takes precedence over tag for init container images."""
    deployment = create_simple_user_deployment("foo")
    deployment.initContainers = [
        kubernetes.InitContainerWithStructuredImage.construct(
            name="init-test",
            image=kubernetes.InitContainerImage(
                repository="busybox",
                tag="1.36",
                digest="sha256:abc123def456",
            ),
            command=["sh", "-c", "echo hello"],
        )
    ]

    helm_values = DagsterHelmValues.construct(
        dagsterUserDeployments=UserDeployments.construct(
            enabled=True,
            enableSubchart=True,
            deployments=[deployment],
        )
    )

    user_deployments = template.render(helm_values)

    assert len(user_deployments) == 1
    init_containers = user_deployments[0].spec.template.spec.init_containers
    assert len(init_containers) == 1
    assert init_containers[0].name == "init-test"
    # Digest should take precedence over tag
    assert init_containers[0].image == "busybox@sha256:abc123def456"


def test_init_container_with_pull_policy(template: HelmTemplate):
    """Test that pullPolicy is properly set for init containers with structured images."""
    deployment = create_simple_user_deployment("foo")
    deployment.initContainers = [
        kubernetes.InitContainerWithStructuredImage.construct(
            name="init-test",
            image=kubernetes.InitContainerImage(
                repository="busybox",
                tag="1.36",
                pullPolicy="IfNotPresent",
            ),
            command=["sh", "-c", "echo hello"],
        )
    ]

    helm_values = DagsterHelmValues.construct(
        dagsterUserDeployments=UserDeployments.construct(
            enabled=True,
            enableSubchart=True,
            deployments=[deployment],
        )
    )

    user_deployments = template.render(helm_values)

    assert len(user_deployments) == 1
    init_containers = user_deployments[0].spec.template.spec.init_containers
    assert len(init_containers) == 1
    assert init_containers[0].name == "init-test"
    assert init_containers[0].image == "busybox:1.36"
    assert init_containers[0].image_pull_policy == "IfNotPresent"


def _assert_no_container_context(user_deployment):
    # No container context set by default
    env_names = [env.name for env in user_deployment.spec.template.spec.containers[0].env]
    assert "DAGSTER_CLI_API_GRPC_CONTAINER_CONTEXT" not in env_names


def _assert_has_container_context(user_deployment):
    env_names = [env.name for env in user_deployment.spec.template.spec.containers[0].env]
    assert "DAGSTER_CLI_API_GRPC_CONTAINER_CONTEXT" in env_names


def test_user_deployment_replica_count_default_is_one(template: HelmTemplate):
    deployment = create_simple_user_deployment("foo")
    helm_values = DagsterHelmValues.construct(
        dagsterUserDeployments=UserDeployments.construct(deployments=[deployment])
    )

    user_deployments = template.render(helm_values)
    assert len(user_deployments) == 1
    assert user_deployments[0].spec.replicas == 1


@pytest.mark.parametrize("replica_count", [1, 2])
def test_user_deployment_replica_count(template: HelmTemplate, replica_count: int):
    deployment = create_simple_user_deployment("foo")
    deployment.replicaCount = replica_count
    helm_values = DagsterHelmValues.construct(
        dagsterUserDeployments=UserDeployments.construct(deployments=[deployment])
    )

    user_deployments = template.render(helm_values)
    assert len(user_deployments) == 1
    assert user_deployments[0].spec.replicas == replica_count


def test_user_deployment_replica_count_rejects_zero():
    with pytest.raises(Exception):
        UserDeployment(
            name="foo",
            image=kubernetes.Image(repository="repo/foo", tag="tag1", pullPolicy="Always"),
            dagsterApiGrpcArgs=["-m", "foo"],
            port=3030,
            replicaCount=0,
        )


def test_user_deployment_image(template: HelmTemplate):
    deployment = create_simple_user_deployment("foo")
    helm_values = DagsterHelmValues.construct(
        dagsterUserDeployments=UserDeployments.construct(
            enabled=True,
            enableSubchart=True,
            deployments=[deployment],
        )
    )

    user_deployments = template.render(helm_values)

    assert len(user_deployments) == 1

    image = user_deployments[0].spec.template.spec.containers[0].image
    image_name, image_tag = image.split(":")

    assert image_name == deployment.image.repository
    assert image_tag == deployment.image.tag

    _assert_has_container_context(user_deployments[0])


def test_user_deployment_include_config_in_launched_runs(template: HelmTemplate):
    deployments = [
        create_simple_user_deployment("foo", include_config_in_launched_runs=True),
        create_simple_user_deployment("bar", include_config_in_launched_runs=None),
        create_simple_user_deployment("baz", include_config_in_launched_runs=False),
    ]

    helm_values = DagsterHelmValues.construct(
        dagsterUserDeployments=UserDeployments.construct(
            enabled=True, enableSubchart=True, deployments=deployments
        )
    )

    user_deployments = template.render(helm_values)

    assert len(user_deployments) == 3

    # Setting to true results in container context being set
    container_context = user_deployments[0].spec.template.spec.containers[0].env[2]
    assert container_context.name == "DAGSTER_CLI_API_GRPC_CONTAINER_CONTEXT"
    assert json.loads(container_context.value) == {
        "k8s": {
            "image_pull_policy": "Always",
            "env_config_maps": ["release-name-dagster-user-deployments-foo-user-env"],
            "namespace": "default",
            "service_account_name": "release-name-dagster-user-deployments-user-deployments",
            "run_k8s_config": {
                "pod_spec_config": {
                    "automount_service_account_token": True,
                }
            },
        }
    }

    # Setting to None also results in container context being set
    assert (
        user_deployments[1].spec.template.spec.containers[0].env[2].name
        == "DAGSTER_CLI_API_GRPC_CONTAINER_CONTEXT"
    )

    # setting to false means no container context
    _assert_no_container_context(user_deployments[2])


@pytest.mark.parametrize("include_config_in_launched_runs", [False, True])
def test_user_deployment_volumes(template: HelmTemplate, include_config_in_launched_runs: bool):
    name = "foo"

    volumes = [
        {"name": "test-volume", "configMap": {"name": "test-volume-configmap"}},
        {"name": "test-pvc", "persistentVolumeClaim": {"claimName": "my_claim", "readOnly": False}},
    ]

    volume_mounts = [
        {
            "name": "test-volume",
            "mountPath": "/opt/dagster/test_mount_path/volume_mounted_file.yaml",
            "subPath": "volume_mounted_file.yaml",
        },
    ]

    deployment = UserDeployment.construct(
        name=name,
        image=kubernetes.Image(repository=f"repo/{name}", tag="tag1", pullPolicy="Always"),
        dagsterApiGrpcArgs=["-m", name],
        port=3030,
        volumes=[kubernetes.Volume.construct(None, **volume) for volume in volumes],
        volumeMounts=[
            kubernetes.VolumeMount.construct(None, **volume_mount) for volume_mount in volume_mounts
        ],
        includeConfigInLaunchedRuns=UserDeploymentIncludeConfigInLaunchedRuns(
            enabled=include_config_in_launched_runs
        ),
    )

    helm_values = DagsterHelmValues.construct(
        dagsterUserDeployments=UserDeployments.construct(
            enabled=True,
            enableSubchart=True,
            deployments=[deployment],
        )
    )

    user_deployments = template.render(helm_values)

    assert len(user_deployments) == 1

    image = user_deployments[0].spec.template.spec.containers[0].image
    image_name, image_tag = image.split(":")

    deployed_volume_mounts = user_deployments[0].spec.template.spec.containers[0].volume_mounts
    assert deployed_volume_mounts == [
        k8s_model_from_dict(
            k8s_client.models.V1VolumeMount,
            k8s_snake_case_dict(k8s_client.models.V1VolumeMount, volume_mount),
        )
        for volume_mount in volume_mounts
    ]

    deployed_volumes = user_deployments[0].spec.template.spec.volumes
    assert deployed_volumes == [
        k8s_model_from_dict(
            k8s_client.models.V1Volume, k8s_snake_case_dict(k8s_client.models.V1Volume, volume)
        )
        for volume in volumes
    ]

    assert image_name == deployment.image.repository
    assert image_tag == deployment.image.tag

    if include_config_in_launched_runs:
        container_context = user_deployments[0].spec.template.spec.containers[0].env[2]
        assert container_context.name == "DAGSTER_CLI_API_GRPC_CONTAINER_CONTEXT"
        assert json.loads(container_context.value) == {
            "k8s": {
                "env_config_maps": [
                    "release-name-dagster-user-deployments-foo-user-env",
                ],
                "image_pull_policy": "Always",
                "volume_mounts": volume_mounts,
                "volumes": volumes,
                "namespace": "default",
                "service_account_name": "release-name-dagster-user-deployments-user-deployments",
                "run_k8s_config": {
                    "pod_spec_config": {
                        "automount_service_account_token": True,
                    }
                },
            }
        }
    else:
        _assert_no_container_context(user_deployments[0])


@pytest.mark.parametrize("include_config_in_launched_runs", [False, True])
def test_user_deployment_secrets_and_configmaps(
    template: HelmTemplate, include_config_in_launched_runs: bool
):
    name = "foo"

    secrets = [{"name": "my-secret"}, {"name": "my-other-secret"}]

    configmaps = [{"name": "my-configmap"}, {"name": "my-other-configmap"}]

    deployment = UserDeployment.construct(
        name=name,
        image=kubernetes.Image(repository=f"repo/{name}", tag="tag1", pullPolicy="Always"),
        dagsterApiGrpcArgs=["-m", name],
        port=3030,
        envConfigMaps=[
            kubernetes.ConfigMapEnvSource.construct(None, **configmap) for configmap in configmaps
        ],
        envSecrets=[kubernetes.SecretEnvSource.construct(None, **secret) for secret in secrets],
        includeConfigInLaunchedRuns=UserDeploymentIncludeConfigInLaunchedRuns(
            enabled=include_config_in_launched_runs
        ),
    )

    helm_values = DagsterHelmValues.construct(
        dagsterUserDeployments=UserDeployments.construct(
            enabled=True,
            enableSubchart=True,
            deployments=[deployment],
        )
    )

    user_deployments = template.render(helm_values)

    assert len(user_deployments) == 1

    if include_config_in_launched_runs:
        container_context = user_deployments[0].spec.template.spec.containers[0].env[2]
        assert container_context.name == "DAGSTER_CLI_API_GRPC_CONTAINER_CONTEXT"
        assert json.loads(container_context.value) == {
            "k8s": {
                "image_pull_policy": "Always",
                "env_secrets": ["my-secret", "my-other-secret"],
                "env_config_maps": [
                    "release-name-dagster-user-deployments-foo-user-env",
                    "my-configmap",
                    "my-other-configmap",
                ],
                "namespace": "default",
                "service_account_name": "release-name-dagster-user-deployments-user-deployments",
                "run_k8s_config": {
                    "pod_spec_config": {
                        "automount_service_account_token": True,
                    }
                },
            }
        }
    else:
        _assert_no_container_context(user_deployments[0])


@pytest.mark.parametrize("include_config_in_launched_runs", [False, True])
def test_user_deployment_labels(template: HelmTemplate, include_config_in_launched_runs: bool):
    name = "foo"

    labels = {"my-label-key": "my-label-val", "my-other-label-key": "my-other-label-val"}

    deployment = UserDeployment.construct(
        name=name,
        image=kubernetes.Image(repository=f"repo/{name}", tag="tag1", pullPolicy="Always"),
        dagsterApiGrpcArgs=["-m", name],
        port=3030,
        labels=labels,
        includeConfigInLaunchedRuns=UserDeploymentIncludeConfigInLaunchedRuns(
            enabled=include_config_in_launched_runs
        ),
    )

    helm_values = DagsterHelmValues.construct(
        dagsterUserDeployments=UserDeployments.construct(
            enabled=True,
            enableSubchart=True,
            deployments=[deployment],
        )
    )

    user_deployments = template.render(helm_values)

    assert len(user_deployments) == 1

    if include_config_in_launched_runs:
        container_context = user_deployments[0].spec.template.spec.containers[0].env[2]
        assert container_context.name == "DAGSTER_CLI_API_GRPC_CONTAINER_CONTEXT"
        assert json.loads(container_context.value) == {
            "k8s": {
                "image_pull_policy": "Always",
                "env_config_maps": [
                    "release-name-dagster-user-deployments-foo-user-env",
                ],
                "labels": labels,
                "namespace": "default",
                "service_account_name": "release-name-dagster-user-deployments-user-deployments",
                "run_k8s_config": {
                    "pod_spec_config": {
                        "automount_service_account_token": True,
                    }
                },
            }
        }
    else:
        _assert_no_container_context(user_deployments[0])


@pytest.mark.parametrize("include_config_in_launched_runs", [False, True])
def test_annotations(template: HelmTemplate, include_config_in_launched_runs: bool):
    name = "foo"

    annotations = kubernetes.Annotations.parse_obj({"my-annotation-key": "my-annotation-val"})

    deployment = UserDeployment.construct(
        name=name,
        image=kubernetes.Image(repository=f"repo/{name}", tag="tag1", pullPolicy="Always"),
        dagsterApiGrpcArgs=["-m", name],
        port=3030,
        annotations=annotations,
        includeConfigInLaunchedRuns=UserDeploymentIncludeConfigInLaunchedRuns(
            enabled=include_config_in_launched_runs
        ),
    )

    helm_values = DagsterHelmValues.construct(
        dagsterUserDeployments=UserDeployments.construct(
            enabled=True,
            enableSubchart=True,
            deployments=[deployment],
        )
    )

    user_deployments = template.render(helm_values)

    assert len(user_deployments) == 1

    if include_config_in_launched_runs:
        container_context = user_deployments[0].spec.template.spec.containers[0].env[2]
        assert container_context.name == "DAGSTER_CLI_API_GRPC_CONTAINER_CONTEXT"
        assert json.loads(container_context.value) == {
            "k8s": {
                "image_pull_policy": "Always",
                "env_config_maps": [
                    "release-name-dagster-user-deployments-foo-user-env",
                ],
                "namespace": "default",
                "service_account_name": "release-name-dagster-user-deployments-user-deployments",
                "run_k8s_config": {
                    "pod_spec_config": {
                        "automount_service_account_token": True,
                    },
                    "pod_template_spec_metadata": {
                        "annotations": annotations.model_dump(),
                    },
                },
            }
        }
    else:
        _assert_no_container_context(user_deployments[0])


@pytest.mark.parametrize("include_config_in_launched_runs", [False, True])
def test_user_deployment_resources(template: HelmTemplate, include_config_in_launched_runs: bool):
    name = "foo"

    resources = kubernetes.Resources.parse_obj(
        {
            "requests": {"memory": "64Mi", "cpu": "250m"},
            "limits": {"memory": "128Mi", "cpu": "500m"},
        }
    )

    deployment = UserDeployment.construct(
        name=name,
        image={"repository": f"repo/{name}", "tag": "tag1", "pullPolicy": "Always"},
        dagsterApiGrpcArgs=["-m", name],
        port=3030,
        resources=resources,
        includeConfigInLaunchedRuns={"enabled": include_config_in_launched_runs},
    )

    helm_values = DagsterHelmValues.construct(
        dagsterUserDeployments=UserDeployments.construct(
            enabled=True,
            enableSubchart=True,
            deployments=[deployment],
        )
    )

    user_deployments = template.render(helm_values)

    assert len(user_deployments) == 1

    if include_config_in_launched_runs:
        container_context = user_deployments[0].spec.template.spec.containers[0].env[2]
        assert container_context.name == "DAGSTER_CLI_API_GRPC_CONTAINER_CONTEXT"
        assert json.loads(container_context.value) == {
            "k8s": {
                "image_pull_policy": "Always",
                "env_config_maps": [
                    "release-name-dagster-user-deployments-foo-user-env",
                ],
                "resources": resources.model_dump(),
                "namespace": "default",
                "service_account_name": "release-name-dagster-user-deployments-user-deployments",
                "run_k8s_config": {
                    "pod_spec_config": {
                        "automount_service_account_token": True,
                    }
                },
            }
        }
    else:
        _assert_no_container_context(user_deployments[0])


@pytest.mark.parametrize("include_config_in_launched_runs", [False, True])
def test_user_deployment_sidecar(template: HelmTemplate, include_config_in_launched_runs: bool):
    name = "foo"

    init_containers = [
        {"name": "my-init-container", "image": "my-init-image"},
    ]

    sidecars = [
        {"name": "my-sidecar", "image": "my-sidecar-image"},
    ]

    deployment = UserDeployment.construct(
        name=name,
        image=kubernetes.Image(repository=f"repo/{name}", tag="tag1", pullPolicy="Always"),
        dagsterApiGrpcArgs=["-m", name],
        port=3030,
        initContainers=[
            kubernetes.Container.construct(None, **container) for container in init_containers
        ],
        sidecarContainers=[kubernetes.Container.construct(None, **sidecar) for sidecar in sidecars],
        includeConfigInLaunchedRuns=UserDeploymentIncludeConfigInLaunchedRuns(
            enabled=include_config_in_launched_runs
        ),
    )

    helm_values = DagsterHelmValues.construct(
        dagsterUserDeployments=UserDeployments.construct(
            enabled=True,
            enableSubchart=True,
            deployments=[deployment],
        )
    )

    user_deployments = template.render(helm_values)

    assert len(user_deployments) == 1

    image = user_deployments[0].spec.template.spec.containers[0].image
    _image_name, _image_tag = image.split(":")

    deployed_sidecars = user_deployments[0].spec.template.spec.containers[1:]
    assert deployed_sidecars == [
        k8s_model_from_dict(
            k8s_client.models.V1Container,
            k8s_snake_case_dict(k8s_client.models.V1Container, sidecar),
        )
        for sidecar in sidecars
    ]

    deployed_init_containers = user_deployments[0].spec.template.spec.init_containers
    assert deployed_init_containers == [
        k8s_model_from_dict(
            k8s_client.models.V1Container,
            k8s_snake_case_dict(k8s_client.models.V1Container, container),
        )
        for container in init_containers
    ]

    if include_config_in_launched_runs:
        container_context = user_deployments[0].spec.template.spec.containers[0].env[2]
        assert container_context.name == "DAGSTER_CLI_API_GRPC_CONTAINER_CONTEXT"
        assert json.loads(container_context.value) == {
            "k8s": {
                "env_config_maps": [
                    "release-name-dagster-user-deployments-foo-user-env",
                ],
                "image_pull_policy": "Always",
                "namespace": "default",
                "service_account_name": "release-name-dagster-user-deployments-user-deployments",
                "run_k8s_config": {
                    "pod_spec_config": {
                        "init_containers": init_containers,
                        "containers": sidecars,
                        "automount_service_account_token": True,
                    },
                },
            }
        }
    else:
        _assert_no_container_context(user_deployments[0])


@pytest.mark.parametrize("include_config_in_launched_runs", [False, True])
def test_subchart_image_pull_secrets(
    subchart_template: HelmTemplate, include_config_in_launched_runs: bool
):
    image_pull_secrets = [{"name": "super-duper-secret"}]
    deployment_values = DagsterUserDeploymentsHelmValues.construct(
        imagePullSecrets=image_pull_secrets,
        deployments=[
            create_simple_user_deployment(
                "foo", include_config_in_launched_runs=include_config_in_launched_runs
            )
        ],
    )

    deployment_templates = subchart_template.render(deployment_values)

    assert len(deployment_templates) == 1

    deployment_template = deployment_templates[0]
    pod_spec = deployment_template.spec.template.spec

    assert pod_spec.image_pull_secrets[0].name == image_pull_secrets[0]["name"]

    if include_config_in_launched_runs:
        container_context = deployment_template.spec.template.spec.containers[0].env[2]
        assert container_context.name == "DAGSTER_CLI_API_GRPC_CONTAINER_CONTEXT"
        assert json.loads(container_context.value) == {
            "k8s": {
                "env_config_maps": [
                    "release-name-dagster-user-deployments-foo-user-env",
                ],
                "image_pull_policy": "Always",
                "image_pull_secrets": image_pull_secrets,
                "namespace": "default",
                "service_account_name": "release-name-dagster-user-deployments-user-deployments",
                "run_k8s_config": {
                    "pod_spec_config": {
                        "automount_service_account_token": True,
                    }
                },
            }
        }
    else:
        _assert_no_container_context(deployment_template)


def test_subchart_postgres_password_global_override(subchart_template: HelmTemplate):
    deployment_values = DagsterUserDeploymentsHelmValues.construct(
        postgresqlSecretName="postgresql-secret",
        global_=Global.construct(
            postgresqlSecretName="global-postgresql-secret",
        ),
    )

    deployment_templates = subchart_template.render(deployment_values)

    assert len(deployment_templates) == 1

    deployment_template = deployment_templates[0]
    pod_spec = deployment_template.spec.template.spec
    container = pod_spec.containers[0]

    assert container.env[1].name == "DAGSTER_PG_PASSWORD"
    assert container.env[1].value_from.secret_key_ref.name == "global-postgresql-secret"


def test_subchart_postgres_password(subchart_template: HelmTemplate):
    deployment_values = DagsterUserDeploymentsHelmValues.construct(
        postgresqlSecretName="postgresql-secret",
    )

    deployment_templates = subchart_template.render(deployment_values)

    assert len(deployment_templates) == 1

    deployment_template = deployment_templates[0]
    pod_spec = deployment_template.spec.template.spec
    container = pod_spec.containers[0]

    assert container.env[1].name == "DAGSTER_PG_PASSWORD"
    assert container.env[1].value_from.secret_key_ref.name == "postgresql-secret"


def test_subchart_default_postgres_password(subchart_template: HelmTemplate):
    deployment_values = DagsterUserDeploymentsHelmValues.construct()

    deployment_templates = subchart_template.render(deployment_values)

    assert len(deployment_templates) == 1

    deployment_template = deployment_templates[0]
    pod_spec = deployment_template.spec.template.spec
    container = pod_spec.containers[0]

    assert container.env[1].name == "DAGSTER_PG_PASSWORD"
    assert container.env[1].value_from.secret_key_ref.name == "dagster-postgresql-secret"


@pytest.mark.parametrize("tag", [5176135, "abc1234"])
def test_subchart_tag_can_be_numeric(subchart_template: HelmTemplate, tag: str | int):
    deployment_values = DagsterUserDeploymentsHelmValues.construct(
        deployments=[
            UserDeployment.construct(
                name="foo",
                image=kubernetes.Image.construct(
                    repository="foo",
                    tag=tag,
                    pullPolicy="Always",
                ),
                dagsterApiGrpcArgs=[],
                port=0,
            )
        ]
    )

    deployment_templates = subchart_template.render(deployment_values)

    assert len(deployment_templates) == 1

    image = deployment_templates[0].spec.template.spec.containers[0].image
    _, image_tag = image.split(":")

    assert image_tag == str(tag)


def test_scheduler_name(template: HelmTemplate):
    deployment = UserDeployment.construct(
        name="foo",
        image=kubernetes.Image(repository="repo/foo", tag="tag1", pullPolicy="Always"),
        dagsterApiGrpcArgs=["-m", "foo"],
        port=3030,
        includeConfigInLaunchedRuns=None,
        schedulerName="myscheduler",
    )
    helm_values = DagsterHelmValues.construct(
        dagsterUserDeployments=UserDeployments.construct(deployments=[deployment])
    )

    dagster_user_deployment = template.render(helm_values)
    assert len(dagster_user_deployment) == 1
    dagster_user_deployment = dagster_user_deployment[0]

    assert dagster_user_deployment.spec.template.spec.scheduler_name == "myscheduler"


def test_priority_class_name(template: HelmTemplate):
    deployment = UserDeployment.construct(
        name="foo",
        image=kubernetes.Image(repository="repo/foo", tag="tag1", pullPolicy="Always"),
        dagsterApiGrpcArgs=["-m", "foo"],
        port=3030,
        includeConfigInLaunchedRuns=None,
        priorityClassName="high-priority",
    )
    helm_values = DagsterHelmValues.construct(
        dagsterUserDeployments=UserDeployments.construct(deployments=[deployment])
    )

    [dagster_user_deployment] = template.render(helm_values)

    assert dagster_user_deployment.spec.template.spec.priority_class_name == "high-priority"


def test_priority_class_name_default(template: HelmTemplate):
    deployment = create_simple_user_deployment("foo")
    helm_values = DagsterHelmValues.construct(
        dagsterUserDeployments=UserDeployments.construct(deployments=[deployment])
    )

    [dagster_user_deployment] = template.render(helm_values)

    assert dagster_user_deployment.spec.template.spec.priority_class_name is None


def test_automount_svc_acct_token(template: HelmTemplate):
    helm_values = UserDeployment.construct()

    [daemon_deployment] = template.render(helm_values)

    assert daemon_deployment.spec.template.spec.automount_service_account_token


def test_env(template: HelmTemplate, user_deployment_configmap_template):
    # new env: list. Gets written to container
    deployment = UserDeployment.construct(
        name="foo",
        image=kubernetes.Image(repository="repo/foo", tag="tag1", pullPolicy="Always"),
        dagsterApiGrpcArgs=["-m", "foo"],
        port=3030,
        includeConfigInLaunchedRuns=None,
        env=[{"name": "test_env", "value": "test_value"}],
    )
    helm_values = DagsterHelmValues.construct(
        dagsterUserDeployments=UserDeployments.construct(deployments=[deployment])
    )

    [cm] = user_deployment_configmap_template.render(helm_values)
    assert not cm.data

    [dagster_user_deployment] = template.render(helm_values)
    assert len(dagster_user_deployment.spec.template.spec.containers[0].env) == 4
    assert dagster_user_deployment.spec.template.spec.containers[0].env[3].name == "test_env"
    assert dagster_user_deployment.spec.template.spec.containers[0].env[3].value == "test_value"


def test_namespace(template: HelmTemplate, user_deployment_configmap_template):
    # add a deployment namespace
    deployment = UserDeployment.construct(
        name="foo",
        image=kubernetes.Image(repository="repo/foo", tag="tag1", pullPolicy="Always"),
        dagsterApiGrpcArgs=["-m", "foo"],
        deploymentNamespace="applesauce",
        port=3030,
        includeConfigInLaunchedRuns=UserDeploymentIncludeConfigInLaunchedRuns(enabled=True),
        env=[{"name": "test_env", "value": "test_value"}],
    )
    helm_values = DagsterHelmValues.construct(
        dagsterUserDeployments=UserDeployments.construct(deployments=[deployment])
    )

    [cm] = user_deployment_configmap_template.render(helm_values)
    assert not cm.data

    [dagster_user_deployment] = template.render(helm_values)
    assert len(dagster_user_deployment.spec.template.spec.containers[0].env) == 4
    assert dagster_user_deployment.spec.template.spec.containers[0].env[3].name == "test_env"
    assert dagster_user_deployment.spec.template.spec.containers[0].env[3].value == "test_value"

    container_context = dagster_user_deployment.spec.template.spec.containers[0].env[2]
    assert container_context.name == "DAGSTER_CLI_API_GRPC_CONTAINER_CONTEXT"
    assert json.loads(container_context.value) == {
        "k8s": {
            "image_pull_policy": "Always",
            "env_config_maps": ["release-name-dagster-user-deployments-foo-user-env"],
            "namespace": "applesauce",
            "service_account_name": "release-name-dagster-user-deployments-user-deployments",
            "env": [{"name": "test_env", "value": "test_value"}],
            "run_k8s_config": {
                "pod_spec_config": {
                    "automount_service_account_token": True,
                }
            },
        }
    }


def test_code_server_cli(template: HelmTemplate, user_deployment_configmap_template):
    deployment = UserDeployment.construct(
        name="foo",
        image=kubernetes.Image(repository="repo/foo", tag="tag1", pullPolicy="Always"),
        codeServerArgs=["-m", "foo"],
        port=3030,
        includeConfigInLaunchedRuns=UserDeploymentIncludeConfigInLaunchedRuns(enabled=True),
    )
    helm_values = DagsterHelmValues.construct(
        dagsterUserDeployments=UserDeployments.construct(deployments=[deployment])
    )

    [dagster_user_deployment] = template.render(helm_values)
    assert len(dagster_user_deployment.spec.template.spec.containers[0].env) == 3

    assert dagster_user_deployment.spec.template.spec.containers[0].args == [
        "dagster",
        "code-server",
        "start",
        "-h",
        "0.0.0.0",
        "-p",
        "3030",
        "-m",
        "foo",
    ]

    container_context = dagster_user_deployment.spec.template.spec.containers[0].env[2]
    assert container_context.name == "DAGSTER_CONTAINER_CONTEXT"
    assert json.loads(container_context.value) == {
        "k8s": {
            "image_pull_policy": "Always",
            "env_config_maps": ["release-name-dagster-user-deployments-foo-user-env"],
            "namespace": "default",
            "service_account_name": "release-name-dagster-user-deployments-user-deployments",
            "run_k8s_config": {
                "pod_spec_config": {
                    "automount_service_account_token": True,
                },
            },
        }
    }


def test_env_container_context(template: HelmTemplate, user_deployment_configmap_template):
    # new env: list. Gets written to container
    deployment = UserDeployment.construct(
        name="foo",
        image=kubernetes.Image(repository="repo/foo", tag="tag1", pullPolicy="Always"),
        dagsterApiGrpcArgs=["-m", "foo"],
        port=3030,
        includeConfigInLaunchedRuns=UserDeploymentIncludeConfigInLaunchedRuns(enabled=True),
        env=[{"name": "test_env", "value": "test_value"}],
    )
    helm_values = DagsterHelmValues.construct(
        dagsterUserDeployments=UserDeployments.construct(deployments=[deployment])
    )

    [cm] = user_deployment_configmap_template.render(helm_values)
    assert not cm.data

    [dagster_user_deployment] = template.render(helm_values)
    assert len(dagster_user_deployment.spec.template.spec.containers[0].env) == 4
    assert dagster_user_deployment.spec.template.spec.containers[0].env[3].name == "test_env"
    assert dagster_user_deployment.spec.template.spec.containers[0].env[3].value == "test_value"

    container_context = dagster_user_deployment.spec.template.spec.containers[0].env[2]
    assert container_context.name == "DAGSTER_CLI_API_GRPC_CONTAINER_CONTEXT"
    assert json.loads(container_context.value) == {
        "k8s": {
            "image_pull_policy": "Always",
            "env_config_maps": ["release-name-dagster-user-deployments-foo-user-env"],
            "namespace": "default",
            "service_account_name": "release-name-dagster-user-deployments-user-deployments",
            "env": [{"name": "test_env", "value": "test_value"}],
            "run_k8s_config": {
                "pod_spec_config": {
                    "automount_service_account_token": True,
                }
            },
        }
    }


def test_code_server_cli_with_scheduling_fields(
    template: HelmTemplate, user_deployment_configmap_template
):
    deployment = UserDeployment.construct(
        name="foo",
        image=kubernetes.Image(repository="repo/foo", tag="tag1", pullPolicy="Always"),
        codeServerArgs=["-m", "foo"],
        port=3030,
        includeConfigInLaunchedRuns=UserDeploymentIncludeConfigInLaunchedRuns(enabled=True),
        nodeSelector=kubernetes.NodeSelector.parse_obj({"disktype": "ssd"}),
        tolerations=kubernetes.Tolerations.parse_obj(
            [{"key": "key1", "operator": "Exists", "effect": "NoSchedule"}]
        ),
        podSecurityContext=kubernetes.PodSecurityContext.parse_obj(
            {"runAsUser": 1000, "runAsGroup": 3000}
        ),
    )
    helm_values = DagsterHelmValues.construct(
        dagsterUserDeployments=UserDeployments.construct(deployments=[deployment])
    )

    [dagster_user_deployment] = template.render(helm_values)
    assert len(dagster_user_deployment.spec.template.spec.containers[0].env) == 3

    container_context = dagster_user_deployment.spec.template.spec.containers[0].env[2]
    assert container_context.name == "DAGSTER_CONTAINER_CONTEXT"
    parsed = json.loads(container_context.value)
    assert parsed == {
        "k8s": {
            "image_pull_policy": "Always",
            "env_config_maps": ["release-name-dagster-user-deployments-foo-user-env"],
            "namespace": "default",
            "service_account_name": "release-name-dagster-user-deployments-user-deployments",
            "run_k8s_config": {
                "pod_spec_config": {
                    "automount_service_account_token": True,
                    "node_selector": {"disktype": "ssd"},
                    "tolerations": [{"key": "key1", "operator": "Exists", "effect": "NoSchedule"}],
                    "security_context": {"runAsUser": 1000, "runAsGroup": 3000},
                },
            },
        }
    }


def test_container_context_with_pod_scheduling_fields(
    template: HelmTemplate, user_deployment_configmap_template
):
    deployment = UserDeployment.construct(
        name="foo",
        image=kubernetes.Image(repository="repo/foo", tag="tag1", pullPolicy="Always"),
        dagsterApiGrpcArgs=["-m", "foo"],
        port=3030,
        includeConfigInLaunchedRuns=UserDeploymentIncludeConfigInLaunchedRuns(enabled=True),
        nodeSelector=kubernetes.NodeSelector.parse_obj({"disktype": "ssd", "region": "us-east-1"}),
        tolerations=kubernetes.Tolerations.parse_obj(
            [
                {
                    "key": "dedicated",
                    "operator": "Equal",
                    "value": "dagster",
                    "effect": "NoSchedule",
                },
            ]
        ),
        podSecurityContext=kubernetes.PodSecurityContext.parse_obj(
            {"runAsUser": 1000, "runAsGroup": 3000, "fsGroup": 2000}
        ),
    )
    helm_values = DagsterHelmValues.construct(
        dagsterUserDeployments=UserDeployments.construct(deployments=[deployment])
    )

    [dagster_user_deployment] = template.render(helm_values)
    container_context = dagster_user_deployment.spec.template.spec.containers[0].env[2]
    assert container_context.name == "DAGSTER_CLI_API_GRPC_CONTAINER_CONTEXT"
    parsed = json.loads(container_context.value)

    pod_spec_config = parsed["k8s"]["run_k8s_config"]["pod_spec_config"]
    assert pod_spec_config["node_selector"] == {"disktype": "ssd", "region": "us-east-1"}
    assert pod_spec_config["tolerations"] == [
        {
            "key": "dedicated",
            "operator": "Equal",
            "value": "dagster",
            "effect": "NoSchedule",
        },
    ]
    assert pod_spec_config["security_context"] == {
        "runAsUser": 1000,
        "runAsGroup": 3000,
        "fsGroup": 2000,
    }


def test_old_env(template: HelmTemplate, user_deployment_configmap_template):
    # old style env: dict. Gets written to configmap
    deployment = UserDeployment.construct(
        name="foo",
        image=kubernetes.Image(repository="repo/foo", tag="tag1", pullPolicy="Always"),
        dagsterApiGrpcArgs=["-m", "foo"],
        port=3030,
        includeConfigInLaunchedRuns=None,
        env={"test_env": "test_value"},
    )
    helm_values = DagsterHelmValues.construct(
        dagsterUserDeployments=UserDeployments.construct(deployments=[deployment])
    )

    [dagster_user_deployment] = template.render(helm_values)
    assert len(dagster_user_deployment.spec.template.spec.containers[0].env) == 3

    [cm] = user_deployment_configmap_template.render(helm_values)
    assert cm.data["test_env"] == "test_value"


@pytest.mark.parametrize(
    "strategy,expected",
    [
        (None, None),
        ({}, None),
        (
            {
                "type": "RollingUpdate",
                "rollingUpdate": {"maxSurge": 10, "maxUnavailable": 1},
            },
            {
                "type": "RollingUpdate",
                "rolling_update": {"max_surge": 10, "max_unavailable": 1},
            },
        ),
        (
            {"type": "Recreate"},
            {"type": "Recreate", "rolling_update": None},
        ),
    ],
)
def test_deployment_strategy(
    template: HelmTemplate,
    strategy: dict[str, Any] | None,
    expected: dict[str, Any] | None,
):
    deployment = create_simple_user_deployment("foo")
    if strategy:
        deployment.deploymentStrategy = kubernetes.DeploymentStrategy.model_construct(**strategy)
    helm_values = DagsterHelmValues.construct(
        dagsterUserDeployments=UserDeployments.model_construct(deployments=[deployment])
    )

    dagster_user_deployment = template.render(helm_values)
    assert len(dagster_user_deployment) == 1
    assert dagster_user_deployment[0].to_dict()["spec"]["strategy"] == expected


@pytest.mark.parametrize("include_instance", [False, True])
def test_include_instance(subchart_template: HelmTemplate, include_instance: bool):
    deployment_values = DagsterUserDeploymentsHelmValues.construct(
        includeInstance=include_instance,
        deployments=[create_simple_user_deployment("foo")],
        global_=Global.construct(
            dagsterInstanceConfigMap="release-name-dagster-instance",
        ),
    )

    deployment_templates = subchart_template.render(deployment_values)

    assert len(deployment_templates) == 1

    deployment_template = deployment_templates[0]
    pod_spec = deployment_template.spec.template.spec
    container = pod_spec.containers[0]

    # Check volume mounts in pod spec
    volume_mount_names = [vm.name for vm in container.volume_mounts or []]
    if include_instance:
        assert "dagster-instance" in volume_mount_names
        # Find the dagster-instance volume mount
        instance_volume_mount = next(
            vm for vm in container.volume_mounts if vm.name == "dagster-instance"
        )
        assert instance_volume_mount.mount_path == "/opt/dagster/dagster_home/dagster.yaml"
        assert instance_volume_mount.sub_path == "dagster.yaml"
    else:
        assert "dagster-instance" not in volume_mount_names

    # Check volumes in pod spec
    volume_names = [v.name for v in pod_spec.volumes or []]
    if include_instance:
        assert "dagster-instance" in volume_names
        # Find the dagster-instance volume
        instance_volume = next(v for v in pod_spec.volumes if v.name == "dagster-instance")
        assert instance_volume.config_map.name == "release-name-dagster-instance"
        # When using subchart_template, optional should not be set (no cross-namespace scenario)
        assert (
            not hasattr(instance_volume.config_map, "optional")
            or instance_volume.config_map.optional is None
        )
    else:
        assert "dagster-instance" not in volume_names


# ---------------------------------------------------------------------------------------
# `deployments` dict format
#
# `deployments` can be provided either as the original list of objects (each requiring its
# own `name`) or as a dict keyed by deployment name, where the key becomes each deployment's
# `name`. The tests below cover the Python-side normalization (`normalize_deployments`), the
# JSON schema (`name` required for the list form, not required for the dict form, enforced by
# Helm itself via `values.schema.json`), and the Helm template logic (rendering the dict form
# through the real `dagster-user-deployments.deployments` helper, including that manifest
# ordering is stable across renders even though Go map iteration order is randomized).
# ---------------------------------------------------------------------------------------


def test_normalize_deployments_passes_through_list_unchanged():
    deployments = [create_simple_user_deployment("foo")]

    assert normalize_deployments(deployments) is deployments


def test_normalize_deployments_dict_injects_name_from_key():
    result = normalize_deployments(
        {
            "foo": {
                "image": {"repository": "repo/foo", "tag": "tag1", "pullPolicy": "Always"},
                "port": 3030,
            }
        }
    )

    assert len(result) == 1
    assert isinstance(result[0], UserDeployment)
    assert result[0].name == "foo"


def test_normalize_deployments_dict_key_overrides_explicit_name():
    # The dict key always wins over a `name` given inside the value, matching the Helm
    # template's `merge (dict "name" $name)` behavior (dst wins on conflict).
    result = normalize_deployments(
        {
            "foo": {
                "name": "some-other-name",
                "image": {"repository": "repo/foo", "tag": "tag1", "pullPolicy": "Always"},
                "port": 3030,
            }
        }
    )

    assert len(result) == 1
    assert result[0].name == "foo"


def test_normalize_deployments_dict_preserves_key_order():
    result = normalize_deployments(
        {
            "zebra": {
                "image": {"repository": "repo/zebra", "tag": "tag1", "pullPolicy": "Always"},
                "port": 3030,
            },
            "apple": {
                "image": {"repository": "repo/apple", "tag": "tag1", "pullPolicy": "Always"},
                "port": 3031,
            },
        }
    )

    assert [deployment.name for deployment in result] == ["zebra", "apple"]


def test_user_deployments_accepts_dict_format():
    """`UserDeployments` (the `dagster-user-deployments` section of the umbrella `dagster`
    chart) validates and normalizes dict-format `deployments`."""
    values = UserDeployments(
        enabled=True,
        enableSubchart=True,
        imagePullSecrets=[],
        deployments={
            "foo": {
                "image": {"repository": "repo/foo", "tag": "tag1", "pullPolicy": "Always"},
                "port": 3030,
            }
        },
    )

    assert isinstance(values.deployments, list)
    assert len(values.deployments) == 1
    assert values.deployments[0].name == "foo"


def test_user_deployments_array_format_still_requires_name():
    # The array form has no key to source `name` from, so the Python model (like the JSON
    # schema) must keep requiring it explicitly, even now that the dict form exists.
    with pytest.raises(ValidationError):
        UserDeployments(
            enabled=True,
            enableSubchart=True,
            imagePullSecrets=[],
            deployments=[
                {
                    "image": {"repository": "repo/foo", "tag": "tag1", "pullPolicy": "Always"},
                    "port": 3030,
                }
            ],
        )


def test_dagster_user_deployments_helm_values_accepts_dict_format():
    """`DagsterUserDeploymentsHelmValues` (the standalone `dagster-user-deployments` subchart's
    own values, used when it's deployed outside the umbrella `dagster` chart) also has to
    accept dict-format `deployments` -- it's a separate Pydantic model from `UserDeployments`
    above, so dict support isn't inherited automatically. Uses the real constructor (not
    `.construct()`) so the `deployments` field_validator actually runs."""
    values = DagsterUserDeploymentsHelmValues(
        dagsterHome="/opt/dagster/dagster_home",
        postgresqlSecretName="dagster-postgresql-secret",
        celeryConfigSecretName="dagster-celery-config-secret",
        includeInstance=False,
        deployments={
            "foo": {
                "image": {"repository": "repo/foo", "tag": "tag1", "pullPolicy": "Always"},
                "port": 3030,
            }
        },
        imagePullSecrets=[],
        serviceAccount=ServiceAccount(create=True, name="", annotations={}),
        **{
            "global": Global(
                postgresqlSecretName="",
                dagsterHome="",
                serviceAccountName="",
                celeryConfigSecretName="",
                dagsterInstanceConfigMap="",
            )
        },
    )

    assert isinstance(values.deployments, list)
    assert len(values.deployments) == 1
    assert values.deployments[0].name == "foo"


def test_deployments_dict_format_renders_identically_to_array_format(
    subchart_template: HelmTemplate,
):
    """Rendering the same logical deployment as a dict entry (name from the key) or as an
    array entry (name given explicitly) should produce byte-identical Deployment specs, aside
    from where `name` came from."""
    image = {"repository": "repo/foo", "tag": "tag1", "pullPolicy": "Always"}

    array_deployments = subchart_template.render(
        values_dict={
            "deployments": [
                {"name": "foo", "image": image, "dagsterApiGrpcArgs": ["-m", "foo"], "port": 3030}
            ]
        }
    )
    dict_deployments = subchart_template.render(
        values_dict={
            "deployments": {
                "foo": {"image": image, "dagsterApiGrpcArgs": ["-m", "foo"], "port": 3030}
            }
        }
    )

    # Array format wholesale-replaces the chart's own default `deployments`, but dict format
    # deep-merges with it (both are maps), so the dict-format render also includes the
    # chart's default deployment -- select the one we actually care about from each.
    [array_deployment] = [
        d for d in array_deployments if d.metadata.name.endswith("-foo")
    ]
    [dict_deployment] = [d for d in dict_deployments if d.metadata.name.endswith("-foo")]

    assert array_deployment.metadata.name == dict_deployment.metadata.name
    assert array_deployment.spec == dict_deployment.spec

    array_checksum = array_deployment.spec.template.metadata.annotations[
        "checksum/dagster-user-deployment"
    ]
    dict_checksum = dict_deployment.spec.template.metadata.annotations[
        "checksum/dagster-user-deployment"
    ]
    assert array_checksum == dict_checksum


def test_deployments_dict_format_renders_in_stable_sorted_order(subchart_template: HelmTemplate):
    """Go map iteration order is randomized, so the Helm template helper must sort dict keys
    before ranging over them -- otherwise manifest order (and thus rendered output) would
    change from run to run, causing spurious diffs for GitOps tooling."""
    image = {"repository": "repo/x", "tag": "tag1", "pullPolicy": "Always"}
    values_dict = {
        "deployments": {
            "zebra": {"image": image, "port": 3030},
            "apple": {"image": image, "port": 3031},
            "mango": {"image": image, "port": 3032},
        }
    }

    for _ in range(5):
        deployments = subchart_template.render(values_dict=values_dict)
        names = [d.metadata.name for d in deployments]
        assert names == sorted(names)


def test_deployments_array_format_missing_name_rejected(subchart_template: HelmTemplate, capfd):
    # Regression test: array-format `deployments` must still require `name` in
    # `values.schema.json`. A prior revision of the dict-format support accidentally dropped
    # `name` from `required` for both the array and dict forms, since they shared one JSON
    # schema definition.
    with pytest.raises(subprocess.CalledProcessError):
        subchart_template.render(
            values_dict={
                "deployments": [
                    {
                        "image": {
                            "repository": "repo/foo",
                            "tag": "tag1",
                            "pullPolicy": "Always",
                        },
                        "port": 3030,
                    }
                ]
            }
        )

    _, err = capfd.readouterr()
    assert "missing property 'name'" in err


def test_deployments_dict_format_missing_name_accepted(subchart_template: HelmTemplate):
    # The dict form must NOT require `name` in `values.schema.json`, since it comes from the
    # dict key rather than the value.
    deployments = subchart_template.render(
        values_dict={
            "deployments": {
                "foo": {
                    "image": {"repository": "repo/foo", "tag": "tag1", "pullPolicy": "Always"},
                    "port": 3030,
                }
            }
        }
    )

    assert any(d.metadata.name.endswith("-foo") for d in deployments)
