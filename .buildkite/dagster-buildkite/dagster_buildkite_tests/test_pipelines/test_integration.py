"""Tests for the integration test-suite steps."""

import pytest
from buildkite_shared.step_builders.step_builder import is_group_step
from dagster_buildkite.steps.integration import build_celery_k8s_suite_steps, build_k8s_suite_steps
from dagster_buildkite_tests.helpers import get_test_buildkite_context


@pytest.fixture
def commands_by_key(packages) -> dict[str, list[str]]:
    ctx = get_test_buildkite_context(packages=packages)
    steps = [*build_k8s_suite_steps(ctx), *build_celery_k8s_suite_steps(ctx)]
    leaves = [leaf for step in steps for leaf in (step["steps"] if is_group_step(step) else [step])]
    return {leaf["key"]: leaf["commands"] for leaf in leaves}


@pytest.mark.parametrize(
    ("key", "tox_command"),
    [
        ("k8s-test-suite-1-2-default-3-12", "tox -vv -e py312-default -- --splits 2 --group 1"),
        ("k8s-test-suite-2-2-default-3-12", "tox -vv -e py312-default -- --splits 2 --group 2"),
        ("k8s-test-suite-1-2-subchart-3-12", "tox -vv -e py312-subchart -- --splits 2 --group 1"),
        ("k8s-test-suite-2-2-subchart-3-12", "tox -vv -e py312-subchart -- --splits 2 --group 2"),
        ("k8s-test-suite-default-monitoring-3-12", "tox -vv -e py312-default_monitoring"),
        ("k8s-test-suite-subchart-monitoring-3-12", "tox -vv -e py312-subchart_monitoring"),
        ("celery-k8s-test-suite-default-3-12", "tox -vv -e py312-default"),
        ("celery-k8s-test-suite-markredis-3-12", "tox -vv -e py312-markredis"),
    ],
)
def test_k8s_suite_step_runs_tox_env(commands_by_key, key, tox_command):
    assert tox_command in commands_by_key[key]
