"""Tests for the dagster pipeline CLI entry point and package change detection."""

from unittest.mock import patch

import pytest
from buildkite_shared.test_utils import assert_valid_pipeline_yaml, get_step_skip
from buildkite_shared.utils import oss_path
from dagster_buildkite.cli import dagster
from dagster_buildkite.pipelines.dagster_oss_main import build_dagster_oss_main_steps
from dagster_buildkite_tests.helpers import get_test_buildkite_context
from pytest import CaptureFixture

# ########################
# ##### HELPERS
# ########################


def _build_steps(changed_files, packages):
    ctx = get_test_buildkite_context(changed_files=changed_files, packages=packages)
    return build_dagster_oss_main_steps(ctx)


# ########################
# ##### TESTS
# ########################


def test_dagster_produces_valid_yaml(capsys: CaptureFixture[str]):
    ctx = get_test_buildkite_context()
    with patch("dagster_buildkite.cli.BuildkiteContext.create", return_value=ctx):
        dagster()
    assert_valid_pipeline_yaml(capsys.readouterr().out)


def test_python_package_change_detection(packages):
    # No changes: packages are skipped
    steps = _build_steps([], packages)
    assert get_step_skip(steps, "dagster") is not None
    assert get_step_skip(steps, "dagster-graphql") is not None

    # Source change runs own package
    steps = _build_steps(
        [oss_path("python_modules/dagster-graphql/dagster_graphql/some_module.py")],
        packages,
    )
    assert get_step_skip(steps, "dagster-graphql") is None

    # Source change runs direct dependent
    steps = _build_steps(
        [oss_path("python_modules/dagster/dagster/some_module.py")],
        packages,
    )
    assert get_step_skip(steps, "dagster-graphql") is None

    # Source change runs transitive dependent (dagster-pipes -> dagster -> dagster-graphql)
    steps = _build_steps(
        [oss_path("python_modules/dagster-pipes/dagster_pipes/some_module.py")],
        packages,
    )
    assert get_step_skip(steps, "dagster") is None
    assert get_step_skip(steps, "dagster-graphql") is None

    # Test-only change runs own package but not dependents
    steps = _build_steps(
        [oss_path("python_modules/dagster/dagster_tests/some_test.py")],
        packages,
    )
    assert get_step_skip(steps, "dagster") is None
    assert get_step_skip(steps, "dagster-graphql") is not None


def test_docs_steps(packages):
    # No changes: skipped
    steps = _build_steps([], packages)
    assert get_step_skip(steps, "docs") is not None

    # Docs file change: runs
    steps = _build_steps([oss_path("docs/content/some_page.mdx")], packages)
    assert get_step_skip(steps, "docs") is None


def test_helm_steps(packages):
    # No changes: skipped
    steps = _build_steps([], packages)
    assert get_step_skip(steps, "helm") is not None

    # Helm file change: runs
    steps = _build_steps([oss_path("helm/dagster/values.yaml")], packages)
    assert get_step_skip(steps, "helm") is None


def test_ty_steps(packages):
    # No changes: skipped
    steps = _build_steps([], packages)
    assert get_step_skip(steps, "ty") is not None

    # Python file change: runs
    steps = _build_steps(
        [oss_path("python_modules/dagster/dagster/some_module.py")],
        packages,
    )
    assert get_step_skip(steps, "ty") is None


def test_prettier_steps(packages):
    # No changes: skipped
    steps = _build_steps([], packages)
    assert get_step_skip(steps, "prettier") is not None

    # YAML change: runs
    steps = _build_steps([oss_path("some_config.yaml")], packages)
    assert get_step_skip(steps, "prettier") is None

    # Python-only change: still skipped
    steps = _build_steps(
        [oss_path("python_modules/dagster/dagster/some_module.py")],
        packages,
    )
    assert get_step_skip(steps, "prettier") is not None


def test_ui_components_steps(packages):
    # No changes: skipped
    steps = _build_steps([], packages)
    assert get_step_skip(steps, "dagster-ui-components") is not None

    # ui-components JS change: runs
    steps = _build_steps(
        [oss_path("js_modules/ui-components/src/some_file.ts")],
        packages,
    )
    assert get_step_skip(steps, "dagster-ui-components") is None

    # Python-only change: still skipped
    steps = _build_steps(
        [oss_path("python_modules/dagster/dagster/some_module.py")],
        packages,
    )
    assert get_step_skip(steps, "dagster-ui-components") is not None


def test_ui_core_steps(packages):
    # No changes: skipped
    steps = _build_steps([], packages)
    assert get_step_skip(steps, "dagster-ui-core") is not None

    # JS change: runs
    steps = _build_steps(
        [oss_path("js_modules/dagit/src/some_file.ts")],
        packages,
    )
    assert get_step_skip(steps, "dagster-ui-core") is None

    # dagster-graphql source change: runs (graphql schema may change)
    steps = _build_steps(
        [oss_path("python_modules/dagster-graphql/dagster_graphql/some_module.py")],
        packages,
    )
    assert get_step_skip(steps, "dagster-ui-core") is None

    # Unrelated change (no JS, no graphql): still skipped
    steps = _build_steps(
        [oss_path("python_modules/libraries/dagster-aws/dagster_aws/some_module.py")],
        packages,
    )
    assert get_step_skip(steps, "dagster-ui-core") is not None


@pytest.mark.parametrize("step", ["dagster-ui-components", "dagster-ui-core"])
@pytest.mark.parametrize(
    ("message", "skipped"),
    [
        ("no directives", True),
        ("[NO_SKIP]", False),
        ("[NO_SKIP_TESTS]", False),
    ],
)
def test_ui_steps_run_when_all_tests_run(packages, step, message, skipped):
    ctx = get_test_buildkite_context(
        env={"BUILDKITE_MESSAGE": message}, changed_files=[], packages=packages
    )
    steps = build_dagster_oss_main_steps(ctx)
    assert (get_step_skip(steps, step) is not None) == skipped


def test_sql_schema_check_steps(packages):
    # No changes: skipped
    steps = _build_steps([], packages)
    assert get_step_skip(steps, "mysql-schema") is not None

    # dagster source change: runs
    steps = _build_steps(
        [oss_path("python_modules/dagster/dagster/some_module.py")],
        packages,
    )
    assert get_step_skip(steps, "mysql-schema") is None


def test_docstring_validation_steps(packages):
    # No changes: skipped
    steps = _build_steps([], packages)
    assert get_step_skip(steps, "docstring-validation-3-12") is not None

    # Python change: runs
    steps = _build_steps(
        [oss_path("python_modules/dagster/dagster/some_module.py")],
        packages,
    )
    assert get_step_skip(steps, "docstring-validation-3-12") is None

    # Docs-only change: skipped
    steps = _build_steps(
        [oss_path("docs/content/some_page.mdx")],
        packages,
    )
    assert get_step_skip(steps, "docstring-validation-3-12") is not None


def test_automation_runs_on_published_package_changes(packages):
    # No changes: skipped
    steps = _build_steps([], packages)
    assert get_step_skip(steps, "automation-3-12") is not None

    # dagster core source change: runs (published package)
    steps = _build_steps(
        [oss_path("python_modules/dagster/dagster/_core/pipes/utils.py")],
        packages,
    )
    assert get_step_skip(steps, "automation-3-12") is None

    # dagster-pipes source change: runs (published package)
    steps = _build_steps(
        [oss_path("python_modules/dagster-pipes/dagster_pipes/some_module.py")],
        packages,
    )
    assert get_step_skip(steps, "automation-3-12") is None

    # dagster library source change: runs (published package)
    steps = _build_steps(
        [oss_path("python_modules/libraries/dagster-aws/dagster_aws/some_module.py")],
        packages,
    )
    assert get_step_skip(steps, "automation-3-12") is None

    # Non-published package change (e.g. docs-only): skipped
    steps = _build_steps(
        [oss_path("docs/content/some_page.mdx")],
        packages,
    )
    assert get_step_skip(steps, "automation-3-12") is not None
