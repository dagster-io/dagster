import copy
import os
from functools import cache
from pathlib import Path
from typing import TYPE_CHECKING, Any, cast
from unittest import mock

import pytest
from dagster._core.definitions.assets.graph.asset_graph import AssetGraph
from dagster._core.definitions.events import AssetKey
from dagster._core.errors import DagsterInvariantViolationError
from dagster._record import replace
from dagster_dbt import (
    DagsterDbtTranslator,
    DbtProject,
    build_dbt_asset_selection,
    build_schedule_from_dbt_selection,
    get_asset_key_for_model,
)
from dagster_dbt.asset_decorator import dbt_assets
from dagster_dbt.asset_utils import DBT_DEFAULT_EXCLUDE, DBT_DEFAULT_SELECT
from dagster_dbt.compat import DBT_PYTHON_VERSION
from dagster_dbt.dbt_manifest_asset_selection import DbtManifestAssetSelection
from dagster_dbt.errors import DagsterDbtCliRuntimeError
from dagster_dbt.utils import _select_unique_ids_from_manifest
from dagster_shared.check.functions import ParameterCheckError

from dagster_dbt_tests.dbt_projects import test_jaffle_shop_path

pytestmark = pytest.mark.dbt2


@cache
def selection_project() -> DbtProject | None:
    """Without dbt-core, selection is evaluated by shelling out to the dbt CLI, which needs the project."""
    return DbtProject(project_dir=test_jaffle_shop_path) if DBT_PYTHON_VERSION is None else None


if TYPE_CHECKING:
    from dagster._core.definitions.asset_selection import AndAssetSelection


@pytest.mark.parametrize(
    ["select", "exclude", "expected_dbt_resource_names"],
    [
        (
            None,
            None,
            {
                "raw_customers",
                "raw_orders",
                "raw_payments",
                "stg_customers",
                "stg_orders",
                "stg_payments",
                "customers",
                "orders",
            },
        ),
        (
            "raw_customers stg_customers",
            None,
            {
                "raw_customers",
                "stg_customers",
            },
        ),
        (
            "raw_customers+",
            None,
            {
                "raw_customers",
                "stg_customers",
                "customers",
            },
        ),
        (
            "resource_type:model",
            None,
            {
                "stg_customers",
                "stg_orders",
                "stg_payments",
                "customers",
                "orders",
            },
        ),
        (
            "raw_customers+,resource_type:model",
            None,
            {
                "stg_customers",
                "customers",
            },
        ),
        (
            None,
            "orders",
            {
                "raw_customers",
                "raw_orders",
                "raw_payments",
                "stg_customers",
                "stg_orders",
                "stg_payments",
                "customers",
            },
        ),
        (
            None,
            "raw_customers+",
            {
                "raw_orders",
                "raw_payments",
                "stg_orders",
                "stg_payments",
                "orders",
            },
        ),
        (
            None,
            "raw_customers stg_customers",
            {
                "raw_orders",
                "raw_payments",
                "stg_orders",
                "stg_payments",
                "customers",
                "orders",
            },
        ),
        (
            None,
            "resource_type:model",
            {
                "raw_customers",
                "raw_orders",
                "raw_payments",
            },
        ),
        (
            None,
            "tag:does-not-exist",
            {
                "raw_customers",
                "raw_orders",
                "raw_payments",
                "stg_customers",
                "stg_orders",
                "stg_payments",
                "customers",
                "orders",
            },
        ),
    ],
    ids=[
        "--select fqn:*",
        "--select raw_customers stg_customers",
        "--select raw_customers+",
        "--select resource_type:model",
        "--select raw_customers+,resource_type:model",
        "--exclude orders",
        "--exclude raw_customers+",
        "--exclude raw_customers stg_customers",
        "--exclude resource_type:model",
        "--exclude tag:does-not-exist",
    ],
)
def test_dbt_asset_selection(
    test_jaffle_shop_manifest: dict[str, Any],
    select: str | None,
    exclude: str | None,
    expected_dbt_resource_names: set[str],
) -> None:
    expected_asset_keys = {AssetKey(key) for key in expected_dbt_resource_names}

    @dbt_assets(manifest=test_jaffle_shop_manifest, project=selection_project())
    def my_dbt_assets(): ...

    asset_graph = AssetGraph.from_assets([my_dbt_assets])
    asset_selection = build_dbt_asset_selection(
        [my_dbt_assets],
        dbt_select=select or DBT_DEFAULT_SELECT,
        dbt_exclude=exclude or DBT_DEFAULT_EXCLUDE,
    )
    selected_asset_keys = asset_selection.resolve(all_assets=asset_graph)

    assert selected_asset_keys == expected_asset_keys


@pytest.mark.parametrize(
    ["select", "exclude", "expected_dbt_resource_names"],
    [
        (
            None,
            None,
            {
                "raw_customers",
                "stg_customers",
            },
        ),
        (
            "raw_customers",
            None,
            {
                "raw_customers",
            },
        ),
        (
            "customers",
            None,
            {},
        ),
        (
            None,
            "raw_customers",
            {"stg_customers"},
        ),
    ],
)
def test_dbt_asset_selection_on_asset_definition_with_existing_selection(
    test_jaffle_shop_manifest: dict[str, Any],
    select: str | None,
    exclude: str | None,
    expected_dbt_resource_names: set[str],
):
    expected_asset_keys = {AssetKey(key) for key in expected_dbt_resource_names}

    @dbt_assets(
        manifest=test_jaffle_shop_manifest, select="+stg_customers", project=selection_project()
    )
    def my_dbt_assets(): ...

    asset_graph = AssetGraph.from_assets([my_dbt_assets])
    asset_selection = build_dbt_asset_selection(
        [my_dbt_assets],
        dbt_select=select or DBT_DEFAULT_SELECT,
        dbt_exclude=exclude or DBT_DEFAULT_EXCLUDE,
    )
    selected_asset_keys = asset_selection.resolve(all_assets=asset_graph)

    assert selected_asset_keys == expected_asset_keys


def test_dbt_asset_selection_manifest_argument(
    test_jaffle_shop_manifest_path: Path, test_jaffle_shop_manifest: dict[str, Any]
) -> None:
    expected_asset_keys = {
        AssetKey(key)
        for key in {
            "raw_customers",
            "raw_orders",
            "raw_payments",
            "stg_customers",
            "stg_orders",
            "stg_payments",
            "customers",
            "orders",
        }
    }

    for manifest_param in [
        test_jaffle_shop_manifest,
        test_jaffle_shop_manifest_path,
        os.fspath(test_jaffle_shop_manifest_path),
    ]:

        @dbt_assets(manifest=manifest_param)
        def my_dbt_assets(): ...

        asset_graph = AssetGraph.from_assets([my_dbt_assets])
        asset_selection = build_dbt_asset_selection([my_dbt_assets], dbt_select="fqn:*")
        selected_asset_keys = asset_selection.resolve(all_assets=asset_graph)

        assert selected_asset_keys == expected_asset_keys


def test_dbt_asset_selection_from_empty_dbt_assets_raises(
    test_jaffle_shop_manifest: dict[str, Any],
) -> None:
    @dbt_assets(
        manifest=test_jaffle_shop_manifest,
        # Excluding everything leaves no nodes without raising on older dbt-core, which errors
        # when a select criterion matches nothing.
        select="fqn:*",
        exclude="fqn:*",
        project=selection_project(),
    )
    def my_dbt_assets(): ...

    assert not my_dbt_assets.keys

    match = "'my_dbt_assets' contains no assets"
    with pytest.raises(DagsterInvariantViolationError, match=match):
        build_dbt_asset_selection([my_dbt_assets], dbt_select="customers")

    with pytest.raises(DagsterInvariantViolationError, match=match):
        build_schedule_from_dbt_selection(
            [my_dbt_assets], job_name="dbt_job", cron_schedule="0 0 * * *"
        )

    with pytest.raises(DagsterInvariantViolationError, match=match):
        get_asset_key_for_model([my_dbt_assets], "customers")


def test_dbt_asset_selection_equality(
    test_jaffle_shop_manifest_path: Path, test_jaffle_shop_manifest: dict[str, Any]
) -> None:
    for manifest_param in [
        test_jaffle_shop_manifest,
        test_jaffle_shop_manifest_path,
        os.fspath(test_jaffle_shop_manifest_path),
    ]:

        @dbt_assets(manifest=manifest_param)
        def my_dbt_assets(): ...

        asset_selection = build_dbt_asset_selection([my_dbt_assets], dbt_select="fqn:*")

        assert asset_selection == asset_selection

        assert asset_selection != build_dbt_asset_selection(
            [my_dbt_assets], dbt_select="new_select"
        )

        dbt_manifest_asset_selection = cast("AndAssetSelection", asset_selection).operands[0]

        assert isinstance(dbt_manifest_asset_selection, DbtManifestAssetSelection)

        altered_manifest = copy.deepcopy(dbt_manifest_asset_selection.manifest)
        altered_manifest["metadata"]["project_id"] = 12345

        assert dbt_manifest_asset_selection != replace(
            dbt_manifest_asset_selection,
            manifest=altered_manifest,
        )

        assert dbt_manifest_asset_selection != replace(
            dbt_manifest_asset_selection,
            select="other_select",
        )

        assert dbt_manifest_asset_selection != replace(
            dbt_manifest_asset_selection,
            dagster_dbt_translator=mock.MagicMock(spec=DagsterDbtTranslator),
        )

        assert dbt_manifest_asset_selection != replace(
            dbt_manifest_asset_selection,
            exclude="other_exclude",
        )

        # changing non-metadata fields does not affect equality
        altered_nodes_manifest = dict(copy.deepcopy(dbt_manifest_asset_selection.manifest))
        altered_nodes_manifest["nodes"] = []
        assert dbt_manifest_asset_selection == replace(
            dbt_manifest_asset_selection,
            manifest=altered_nodes_manifest,
        )


def test_dbt_asset_selection_selector(
    test_jaffle_shop_manifest: dict[str, Any],
) -> None:
    expected_asset_keys = {AssetKey(key) for key in {"stg_customers", "customers"}}

    # selector defined on the asset selection
    @dbt_assets(manifest=test_jaffle_shop_manifest, project=selection_project())
    def all_dbt_assets(): ...

    asset_selection = build_dbt_asset_selection(
        [all_dbt_assets], dbt_selector="raw_customer_child_models"
    )
    selected_asset_keys = asset_selection.resolve([all_dbt_assets])
    assert selected_asset_keys == expected_asset_keys

    # selector defined on the assets definition
    @dbt_assets(
        manifest=test_jaffle_shop_manifest,
        selector="raw_customer_child_models",
        project=selection_project(),
    )
    def selected_dbt_assets(): ...

    assert selected_dbt_assets.keys == expected_asset_keys

    asset_selection = build_dbt_asset_selection([selected_dbt_assets])
    selected_asset_keys = asset_selection.resolve([selected_dbt_assets])
    assert selected_asset_keys == expected_asset_keys


@pytest.mark.parametrize(
    "selector, expected_names",
    [
        ("nested_selector", {"stg_customers", "customers"}),
        ("nested_selector_union", {"stg_customers", "customers", "orders"}),
        ("chained_nested_selector", {"stg_customers", "customers"}),
    ],
)
def test_dbt_asset_selection_nested_selector(
    test_jaffle_shop_manifest: dict[str, Any], selector: str, expected_names: set[str]
) -> None:
    expected_keys = {AssetKey(name) for name in expected_names}

    @dbt_assets(manifest=test_jaffle_shop_manifest, selector=selector, project=selection_project())
    def selected_dbt_assets(): ...

    assert selected_dbt_assets.keys == expected_keys

    @dbt_assets(manifest=test_jaffle_shop_manifest, project=selection_project())
    def all_dbt_assets(): ...

    selection = build_dbt_asset_selection([all_dbt_assets], dbt_selector=selector)
    assert selection.resolve([all_dbt_assets]) == expected_keys


@pytest.mark.skipif(
    DBT_PYTHON_VERSION is None, reason="selection without a project needs the dbt Core library"
)
def test_dbt_asset_selection_path_selector_without_project_reproduces_issue(
    test_jaffle_shop_manifest: dict[str, Any],
) -> None:
    expected_asset_keys = {
        AssetKey(key)
        for key in {
            "raw_customers",
            "raw_orders",
            "raw_payments",
            "stg_customers",
            "stg_orders",
            "stg_payments",
            "customers",
            "orders",
        }
    }

    @dbt_assets(manifest=test_jaffle_shop_manifest)
    def my_dbt_assets(): ...

    fqn_asset_selection = build_dbt_asset_selection([my_dbt_assets], dbt_selector="select_with_fqn")
    fqn_selected_asset_keys = fqn_asset_selection.resolve([my_dbt_assets])
    assert fqn_selected_asset_keys == expected_asset_keys

    path_asset_selection = build_dbt_asset_selection(
        [my_dbt_assets], dbt_selector="select_with_path"
    )
    path_selected_asset_keys = path_asset_selection.resolve([my_dbt_assets])
    assert path_selected_asset_keys == set()


def test_dbt_asset_selection_path_selector_with_project(
    test_jaffle_shop_manifest: dict[str, Any],
) -> None:
    if (
        DBT_PYTHON_VERSION is not None
        and DBT_PYTHON_VERSION.major == 1
        and DBT_PYTHON_VERSION.minor == 7
    ):
        pytest.skip("dbt-core 1.7 does not expose dbt_common project-root contextvars")

    expected_asset_keys = {
        AssetKey(key)
        for key in {
            "raw_customers",
            "raw_orders",
            "raw_payments",
            "stg_customers",
            "stg_orders",
            "stg_payments",
            "customers",
            "orders",
        }
    }

    @dbt_assets(
        manifest=test_jaffle_shop_manifest,
        project=DbtProject(project_dir=test_jaffle_shop_path),
    )
    def my_dbt_assets(): ...

    path_asset_selection = build_dbt_asset_selection(
        [my_dbt_assets], dbt_selector="select_with_path"
    )
    path_selected_asset_keys = path_asset_selection.resolve([my_dbt_assets])
    assert path_selected_asset_keys == expected_asset_keys


def test_dbt_asset_selection_selector_invalid(
    test_jaffle_shop_manifest: dict[str, Any],
) -> None:
    with pytest.raises(ParameterCheckError):

        @dbt_assets(
            manifest=test_jaffle_shop_manifest,
            select="stg_customers",
            selector="raw_customer_child_models",
            project=selection_project(),
        )
        def selected_dbt_assets(): ...

    with pytest.raises(ParameterCheckError):

        @dbt_assets(
            manifest=test_jaffle_shop_manifest,
            exclude="stg_customers",
            selector="raw_customer_child_models",
            project=selection_project(),
        )
        def selected_dbt_assets(): ...

    # dbt Fusion reports an unknown selector from `dbt list` rather than raising in-process.
    with (
        pytest.raises(
            DagsterDbtCliRuntimeError, match="Unknown selector `fake_selector_does_not_exist`"
        )
        if DBT_PYTHON_VERSION is None
        else pytest.raises(ValueError)
    ):

        @dbt_assets(
            manifest=test_jaffle_shop_manifest,
            selector="fake_selector_does_not_exist",
            project=selection_project(),
        )
        def selected_dbt_assets(): ...


def _model_node(unique_id: str, name: str, depends_on: list[str] | None = None) -> dict[str, Any]:
    return {
        "unique_id": unique_id,
        "resource_type": "model",
        "name": name,
        "package_name": "test",
        "fqn": ["test", name],
        "path": f"{name}.sql",
        "original_file_path": f"models/{name}.sql",
        "tags": [],
        "config": {"enabled": True, "tags": [], "materialized": "table"},
        "depends_on": {"nodes": depends_on or [], "macros": []},
    }


def _source_node(unique_id: str, source_name: str, name: str) -> dict[str, Any]:
    return {
        "unique_id": unique_id,
        "resource_type": "source",
        "source_name": source_name,
        "name": name,
        "package_name": "test",
        "fqn": ["test", source_name, name],
        "path": "sources.yml",
        "original_file_path": "models/sources.yml",
        "tags": [],
        "config": {"enabled": True, "tags": []},
    }


# A dbt-fusion-shaped manifest: `isolated` has no parents and no children, so it appears in
# `nodes` but nowhere in `child_map`. `uses_source` is connected, to keep a real edge in play.
_FUSION_MANIFEST: dict[str, Any] = {
    "nodes": {
        "model.test.parent": _model_node("model.test.parent", "parent"),
        "model.test.child": _model_node(
            "model.test.child", "child", depends_on=["model.test.parent"]
        ),
        "model.test.uses_source": _model_node(
            "model.test.uses_source", "uses_source", depends_on=["source.test.raw.customers"]
        ),
        "model.test.isolated": _model_node("model.test.isolated", "isolated"),
    },
    "sources": {
        "source.test.raw.customers": _source_node("source.test.raw.customers", "raw", "customers"),
    },
    "metrics": {},
    "exposures": {},
    "child_map": {
        "model.test.parent": ["model.test.child"],
        "model.test.child": [],
        "source.test.raw.customers": ["model.test.uses_source"],
        "model.test.uses_source": [],
    },
    "parent_map": {
        "model.test.parent": [],
        "model.test.child": ["model.test.parent"],
        "source.test.raw.customers": [],
        "model.test.uses_source": ["source.test.raw.customers"],
    },
}


@pytest.mark.skipif(
    DBT_PYTHON_VERSION is None,
    reason="selects from a synthetic manifest through the dbt Core graph library",
)
@pytest.mark.parametrize(
    "select, expected_unique_ids",
    [
        pytest.param("isolated", {"model.test.isolated"}, id="isolated-model-by-name"),
        pytest.param(
            "fqn:*",
            {
                "model.test.parent",
                "model.test.child",
                "model.test.uses_source",
                "model.test.isolated",
            },
            id="select-all",
        ),
    ],
)
def test_select_unique_ids_includes_isolated_fusion_models(
    select: str, expected_unique_ids: set[str]
) -> None:
    """A model with no ``source()``/``ref()`` calls and nothing referencing it is omitted from
    ``child_map`` by dbt-fusion, unlike dbt-core which keys ``child_map`` by every node. Selection
    must still surface such isolated nodes rather than silently dropping them.

    Regression test for https://github.com/dagster-io/dagster/issues/33801.
    """
    selected = _select_unique_ids_from_manifest(
        select=select, exclude="", selector="", manifest_json=_FUSION_MANIFEST
    )

    assert selected == expected_unique_ids


def _operation_node(unique_id: str, name: str) -> dict[str, Any]:
    """An on-run-start/on-run-end hook node. Unlike model/source nodes, dbt-core
    legitimately omits `config` from these entries in manifest.json -- its own
    parsed `HookNode.config` field defaults to `NodeConfig(enabled=True)` when
    absent, but a raw manifest.json dict has no such default baked in.
    """
    return {
        "unique_id": unique_id,
        "resource_type": "operation",
        "name": name,
        "package_name": "test",
        "fqn": ["test", name],
        "path": "hooks.sql",
        "original_file_path": "hooks.sql",
        "tags": [],
        "depends_on": {"nodes": [], "macros": []},
        # Deliberately no "config" key -- matches a real manifest.json.
    }


_MANIFEST_WITH_HOOK_NODE: dict[str, Any] = {
    "nodes": {
        "model.test.my_model": _model_node("model.test.my_model", "my_model"),
        "operation.test.test-on-run-end-0": _operation_node(
            "operation.test.test-on-run-end-0", "test-on-run-end-0"
        ),
    },
    "sources": {},
    "metrics": {},
    "exposures": {},
    "child_map": {
        "model.test.my_model": [],
        "operation.test.test-on-run-end-0": [],
    },
    "parent_map": {
        "model.test.my_model": [],
        "operation.test.test-on-run-end-0": [],
    },
}


@pytest.mark.skipif(
    DBT_PYTHON_VERSION is None,
    reason="selects from a synthetic manifest through the dbt Core graph library",
)
def test_select_unique_ids_tolerates_hook_nodes_without_config() -> None:
    """A manifest.json with an on-run-start/on-run-end hook ("operation") node --
    which dbt-core never gives a `config` block, relying on its own dataclass
    default of `NodeConfig(enabled=True)` -- used to crash `select`/`exclude`
    resolution with ``AttributeError: 'NoneType' object has no attribute
    'enabled'`` the moment ANY selector was applied, because `_DictShim` returned
    bare `None` instead of a default-enabled config for a node missing that key.

    Regression test reported against a real customer project with on-run-end
    hooks and an `exclude: package:...` selector.
    """
    selected = _select_unique_ids_from_manifest(
        select="fqn:*",
        exclude="package:some_other_package",
        selector="",
        manifest_json=_MANIFEST_WITH_HOOK_NODE,
    )

    assert selected == {"model.test.my_model", "operation.test.test-on-run-end-0"}


def _test_node(unique_id: str, name: str, attached_node: str) -> dict[str, Any]:
    return {
        **_model_node(unique_id, name, depends_on=[attached_node]),
        "resource_type": "test",
        "attached_node": attached_node,
        "config": {"enabled": True, "tags": [], "severity": "ERROR"},
    }


def _manifest_with_tested_model(indirect_selection: str) -> dict[str, Any]:
    return {
        "nodes": {
            "model.test.parent": _model_node("model.test.parent", "parent"),
            "test.test.not_null_parent_id": _test_node(
                "test.test.not_null_parent_id", "not_null_parent_id", "model.test.parent"
            ),
        },
        "sources": {},
        "metrics": {},
        "exposures": {},
        "selectors": {
            "selector.test.tested": {
                "name": "tested",
                "definition": {
                    "method": "fqn",
                    "value": "parent",
                    "indirect_selection": indirect_selection,
                },
            }
        },
        "child_map": {
            "model.test.parent": ["test.test.not_null_parent_id"],
            "test.test.not_null_parent_id": [],
        },
        "parent_map": {
            "model.test.parent": [],
            "test.test.not_null_parent_id": ["model.test.parent"],
        },
    }


@pytest.mark.skipif(
    DBT_PYTHON_VERSION is None,
    reason="selects from a synthetic manifest through the dbt Core graph library",
)
@pytest.mark.parametrize(
    "indirect_selection, expected_unique_ids",
    [
        pytest.param("eager", {"model.test.parent", "test.test.not_null_parent_id"}, id="eager"),
        pytest.param(
            "cautious", {"model.test.parent", "test.test.not_null_parent_id"}, id="cautious"
        ),
        pytest.param(
            "buildable", {"model.test.parent", "test.test.not_null_parent_id"}, id="buildable"
        ),
        pytest.param("empty", {"model.test.parent"}, id="empty"),
    ],
)
def test_select_unique_ids_selector_with_indirect_selection(
    indirect_selection: str, expected_unique_ids: set[str]
) -> None:
    """A YAML selector whose criteria set ``indirect_selection`` overrides the global eager flag,
    so dbt reads ``depends_on_nodes`` from the selected node's tests. Nodes are dict shims built
    from ``manifest.json``, which has no ``depends_on_nodes`` key, so this used to raise
    ``TypeError: 'NoneType' object is not iterable``.
    """
    selected = _select_unique_ids_from_manifest(
        select="fqn:*",
        exclude="",
        selector="tested",
        manifest_json=_manifest_with_tested_model(indirect_selection),
    )

    assert selected == expected_unique_ids


def _manifest_with_multi_parent_test(indirect_selection: str) -> dict[str, Any]:
    """``parent`` depends on ``upstream``. A relationships test attached to ``parent`` also
    depends on ``other``, which is neither selected nor upstream of the selection.
    """
    return {
        "nodes": {
            "model.test.upstream": _model_node("model.test.upstream", "upstream"),
            "model.test.parent": _model_node(
                "model.test.parent", "parent", depends_on=["model.test.upstream"]
            ),
            "model.test.other": _model_node("model.test.other", "other"),
            "test.test.relationships_parent_other": {
                **_test_node(
                    "test.test.relationships_parent_other",
                    "relationships_parent_other",
                    "model.test.parent",
                ),
                "depends_on": {
                    "nodes": ["model.test.parent", "model.test.other"],
                    "macros": [],
                },
            },
            "test.test.relationships_parent_upstream": {
                **_test_node(
                    "test.test.relationships_parent_upstream",
                    "relationships_parent_upstream",
                    "model.test.parent",
                ),
                "depends_on": {
                    "nodes": ["model.test.parent", "model.test.upstream"],
                    "macros": [],
                },
            },
        },
        "sources": {},
        "metrics": {},
        "exposures": {},
        "selectors": {
            "selector.test.tested": {
                "name": "tested",
                "definition": {
                    "method": "fqn",
                    "value": "parent",
                    "indirect_selection": indirect_selection,
                },
            }
        },
        "child_map": {
            "model.test.upstream": [
                "model.test.parent",
                "test.test.relationships_parent_upstream",
            ],
            "model.test.parent": [
                "test.test.relationships_parent_other",
                "test.test.relationships_parent_upstream",
            ],
            "model.test.other": ["test.test.relationships_parent_other"],
            "test.test.relationships_parent_other": [],
            "test.test.relationships_parent_upstream": [],
        },
        "parent_map": {
            "model.test.upstream": [],
            "model.test.parent": ["model.test.upstream"],
            "model.test.other": [],
            "test.test.relationships_parent_other": ["model.test.parent", "model.test.other"],
            "test.test.relationships_parent_upstream": [
                "model.test.parent",
                "model.test.upstream",
            ],
        },
    }


@pytest.mark.skipif(
    DBT_PYTHON_VERSION is None,
    reason="selects from a synthetic manifest through the dbt Core graph library",
)
@pytest.mark.parametrize(
    "indirect_selection, expected_unique_ids",
    [
        # eager selects every test attached to the selected model
        pytest.param(
            "eager",
            {
                "model.test.parent",
                "test.test.relationships_parent_other",
                "test.test.relationships_parent_upstream",
            },
            id="eager",
        ),
        # cautious only selects tests whose parents are all selected
        pytest.param("cautious", {"model.test.parent"}, id="cautious"),
        # buildable selects tests whose other parents are selected or upstream of the selection
        pytest.param(
            "buildable",
            {"model.test.parent", "test.test.relationships_parent_upstream"},
            id="buildable",
        ),
        pytest.param("empty", {"model.test.parent"}, id="empty"),
    ],
)
def test_select_unique_ids_selector_indirect_selection_modes_differ(
    indirect_selection: str, expected_unique_ids: set[str]
) -> None:
    """A test depending on a model outside the selection must be handled differently by each
    ``indirect_selection`` mode, following dbt's documented semantics.
    """
    selected = _select_unique_ids_from_manifest(
        select="fqn:*",
        exclude="",
        selector="tested",
        manifest_json=_manifest_with_multi_parent_test(indirect_selection),
    )

    assert selected == expected_unique_ids
