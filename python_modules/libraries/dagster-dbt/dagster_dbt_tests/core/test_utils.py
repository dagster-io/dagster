import json
from collections.abc import Set as AbstractSet
from pathlib import Path
from typing import Any
from unittest import mock

import pytest
from dagster_dbt.compat import DBT_PYTHON_VERSION
from dagster_dbt.errors import DagsterDbtCoreNotInstalledError
from dagster_dbt.utils import select_unique_ids
from packaging import version

CLOUD_MANIFEST_PATH = Path(__file__).parents[1] / "cloud_v2" / "manifest.json"


def test_select_unique_ids_without_dbt_core() -> None:
    """Selection with no dbt-core and no project.

    The default selection is every node in the manifest, which needs no selection engine —
    this is what keeps the dbt Cloud integration working without dbt-core. Anything else
    must fail with an error that says how to install dbt-core.
    """
    manifest = json.loads(CLOUD_MANIFEST_PATH.read_text())

    with mock.patch("dagster_dbt.utils.DBT_PYTHON_VERSION", None):
        for select in ("fqn:*", ""):
            assert (
                select_unique_ids(
                    select=select, exclude="", selector="", project=None, manifest_json=manifest
                )
                == manifest["nodes"].keys()
            )

        for select, exclude, selector in (
            ("tag:foo", "", ""),
            ("fqn:*", "tag:foo", ""),
            ("fqn:*", "", "my_selector"),
        ):
            with pytest.raises(DagsterDbtCoreNotInstalledError, match=r"dagster-dbt\[dbt-core\]"):
                select_unique_ids(
                    select=select,
                    exclude=exclude,
                    selector=selector,
                    project=None,
                    manifest_json=manifest,
                )


def test_select_unique_ids_default_matches_dbt_core() -> None:
    """The no-dbt-core fast path must agree with what dbt-core's selector returns."""
    pytest.importorskip("dbt.version")

    manifest = json.loads(CLOUD_MANIFEST_PATH.read_text())
    from_dbt_core = select_unique_ids(
        select="fqn:*", exclude="", selector="", project=None, manifest_json=manifest
    )
    with mock.patch("dagster_dbt.utils.DBT_PYTHON_VERSION", None):
        without_dbt_core = select_unique_ids(
            select="fqn:*", exclude="", selector="", project=None, manifest_json=manifest
        )

    assert from_dbt_core == without_dbt_core


def test_select_all_on_fusion_keeps_isolated_nodes() -> None:
    """A Fusion project's default selection comes from the manifest, not from `dbt list`.

    Fusion leaves a node with neither parents nor children out of the graph `dbt list` walks,
    so shelling out would silently drop it from the asset graph.
    """
    manifest = json.loads(CLOUD_MANIFEST_PATH.read_text())
    manifest["metadata"]["dbt_version"] = "2.0.6"
    isolated = "model.jaffle_shop.isolated"
    manifest["nodes"][isolated] = {
        "unique_id": isolated,
        "name": "isolated",
        "resource_type": "model",
        "config": {"materialized": "table"},
        "depends_on": {"nodes": []},
    }

    project = mock.MagicMock()
    with (
        mock.patch("dagster_dbt.utils.DBT_PYTHON_VERSION", None),
        mock.patch("dagster_dbt.utils._select_unique_ids_from_cli") as from_cli,
    ):
        selected = select_unique_ids(
            select="fqn:*", exclude="", selector="", project=project, manifest_json=manifest
        )

    assert isolated in selected
    assert selected == manifest["nodes"].keys()
    from_cli.assert_not_called()


@pytest.mark.skipif(DBT_PYTHON_VERSION is None, reason="requires dbt-core")
def test_select_unique_ids_by_node_class(test_dbt_model_versions_manifest: dict[str, Any]) -> None:
    """`access:`, `version:` and `test_type:` match on the class of the dbt node."""
    manifest = test_dbt_model_versions_manifest
    models = {
        unique_id: node
        for unique_id, node in manifest["nodes"].items()
        if node["resource_type"] == "model"
    }
    generic_tests = {
        unique_id
        for unique_id, node in manifest["nodes"].items()
        if node["resource_type"] == "test" and node.get("test_metadata")
    }
    assert generic_tests

    def _select(select: str) -> AbstractSet[str]:
        return select_unique_ids(
            select=select, exclude="", selector="", project=None, manifest_json=manifest
        )

    def _models(selected: AbstractSet[str]) -> AbstractSet[str]:
        return {unique_id for unique_id in selected if unique_id in models}

    def _assert_selects_nothing(select: str) -> None:
        # dbt-core 1.7 raises when a selection criterion matches no nodes.
        if DBT_PYTHON_VERSION is not None and DBT_PYTHON_VERSION < version.parse("1.8.0"):
            with pytest.raises(Exception, match="does not match any nodes"):
                _select(select)
        else:
            assert _select(select) == set()

    assert _models(_select("access:protected")) == models.keys()
    _assert_selects_nothing("access:public")
    assert _models(_select("version:latest")) == {
        unique_id
        for unique_id, node in models.items()
        if node["version"] is not None and node["version"] == node["latest_version"]
    }
    assert _models(_select("version:old")) == {
        unique_id
        for unique_id, node in models.items()
        if node["version"] is not None and node["version"] != node["latest_version"]
    }
    assert _models(_select("version:none")) == {
        unique_id for unique_id, node in models.items() if node["version"] is None
    }
    assert _select("version:latest") and _select("version:old")

    assert _select("test_type:generic") == generic_tests
    _assert_selects_nothing("test_type:singular")


@pytest.mark.skipif(
    DBT_PYTHON_VERSION is None or DBT_PYTHON_VERSION < version.parse("1.11.0"),
    reason="requires dbt-core>=1.11.0, the first version with dbt udf support",
)
def test_select_unique_ids_by_test_type(test_dbt_functions_manifest: dict[str, Any]) -> None:
    """`test_type:` tells generic tests from singular ones in a project that has both."""
    manifest = test_dbt_functions_manifest
    tests = {
        unique_id: node
        for unique_id, node in manifest["nodes"].items()
        if node["resource_type"] == "test"
    }
    generic_tests = {unique_id for unique_id, node in tests.items() if node.get("test_metadata")}
    singular_tests = tests.keys() - generic_tests
    assert generic_tests and singular_tests

    def _select(select: str, exclude: str = "") -> AbstractSet[str]:
        return select_unique_ids(
            select=select, exclude=exclude, selector="", project=None, manifest_json=manifest
        )

    assert _select("test_type:generic") == generic_tests
    assert _select("test_type:singular") == singular_tests
    assert _select("test_type:data") == tests.keys()
    assert _select("resource_type:test", exclude="test_type:singular") == generic_tests
