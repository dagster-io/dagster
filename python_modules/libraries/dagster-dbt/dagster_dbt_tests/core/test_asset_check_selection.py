from functools import cache
from typing import Any

import pytest
from dagster import AssetCheckKey, AssetKey, AssetsDefinition
from dagster._core.definitions.assets.graph.asset_graph import AssetGraph
from dagster_dbt import DbtProject, build_dbt_asset_selection
from dagster_dbt.asset_decorator import dbt_assets
from dagster_dbt.compat import DBT_PYTHON_VERSION

from dagster_dbt_tests.dbt_projects import test_asset_checks_path

pytestmark = pytest.mark.dbt2


@cache
def selection_project() -> DbtProject | None:
    """Without dbt-core, selection is evaluated by shelling out to the dbt CLI, which needs the project."""
    return DbtProject(test_asset_checks_path) if DBT_PYTHON_VERSION is None else None


@pytest.fixture(name="my_dbt_assets", scope="module")
def my_dbt_assets_fixture(test_asset_checks_manifest: dict[str, Any]) -> AssetsDefinition:
    @dbt_assets(manifest=test_asset_checks_manifest, project=selection_project())
    def my_dbt_assets(): ...

    return my_dbt_assets


@pytest.fixture(name="asset_graph", scope="module")
def asset_graph_fixture(my_dbt_assets: AssetsDefinition) -> AssetGraph:
    return AssetGraph.from_assets([my_dbt_assets])


ALL_ASSET_KEYS = {
    AssetKey([key])
    for key in [
        "customers",
        "orders",
        "raw_orders",
        "raw_payments",
        "stg_customers",
        "stg_customers_again",
        "stg_orders",
        "stg_payments",
        "raw_fail_tests_model",
        "fail_tests_model",
    ]
}


ALL_CHECK_KEYS = {
    AssetCheckKey(asset_key=AssetKey(asset_name.split("/")), name=check_name)
    for asset_name, check_name in [
        ("customers", "not_null_customers_customer_id"),
        ("customers", "unique_customers_customer_id"),
        ("customers", "singular_test_with_single_dependency"),
        ("customers", "singular_test_with_meta_and_multiple_dependencies"),
        (
            "orders",
            "accepted_values_orders_status__placed__shipped__completed__return_pending__returned",
        ),
        ("orders", "not_null_orders_amount"),
        ("orders", "not_null_orders_bank_transfer_amount"),
        ("orders", "not_null_orders_coupon_amount"),
        ("orders", "not_null_orders_credit_card_amount"),
        ("orders", "not_null_orders_customer_id"),
        ("orders", "not_null_orders_gift_card_amount"),
        ("orders", "not_null_orders_order_id"),
        ("orders", "relationships_orders_customer_id__customer_id__ref_customers_"),
        (
            "orders",
            "relationships_with_duplicate_orders_ref_customers___customer_id__customer_id__ref_customers_",
        ),
        ("orders", "unique_orders_order_id"),
        ("stg_customers", "not_null_stg_customers_customer_id"),
        ("stg_customers", "unique_stg_customers_customer_id"),
        (
            "stg_orders",
            "accepted_values_stg_orders_status__placed__shipped__completed__return_pending__returned",
        ),
        ("stg_orders", "not_null_stg_orders_order_id"),
        ("stg_orders", "unique_stg_orders_order_id"),
        (
            "stg_payments",
            "accepted_values_stg_payments_payment_method__credit_card__coupon__bank_transfer__gift_card",
        ),
        ("stg_payments", "not_null_stg_payments_payment_id"),
        ("stg_payments", "unique_stg_payments_payment_id"),
        ("fail_tests_model", "accepted_values_fail_tests_model_first_name__foo__bar__baz"),
        ("fail_tests_model", "unique_fail_tests_model_id"),
        (
            "orders",
            "relationships_orders_customer_id__id__source_jaffle_shop_raw_customers_",
        ),
        (
            "jaffle_shop/raw_customers",
            "source_not_null_jaffle_shop_raw_customers_id",
        ),
        (
            "jaffle_shop/raw_customers",
            "source_unique_jaffle_shop_raw_customers_id",
        ),
    ]
}


def test_all(my_dbt_assets: AssetsDefinition, asset_graph: AssetGraph) -> None:
    asset_selection = build_dbt_asset_selection([my_dbt_assets], dbt_select="fqn:*")
    assert asset_selection.resolve(asset_graph) == ALL_ASSET_KEYS
    assert asset_selection.resolve_checks(asset_graph) == ALL_CHECK_KEYS


def test_tag(my_dbt_assets: AssetsDefinition, asset_graph: AssetGraph) -> None:
    asset_selection = build_dbt_asset_selection([my_dbt_assets], dbt_select="tag:data_quality")
    assert asset_selection.resolve(asset_graph) == set()
    assert asset_selection.resolve_checks(asset_graph) == {
        AssetCheckKey(asset_key=AssetKey(["customers"]), name="unique_customers_customer_id")
    }

    asset_selection = build_dbt_asset_selection([my_dbt_assets], dbt_exclude="tag:data_quality")
    assert asset_selection.resolve(asset_graph) == ALL_ASSET_KEYS
    assert asset_selection.resolve_checks(asset_graph) == ALL_CHECK_KEYS - {
        AssetCheckKey(asset_key=AssetKey(["customers"]), name="unique_customers_customer_id")
    }


def test_selection_customers(my_dbt_assets: AssetsDefinition, asset_graph: AssetGraph) -> None:
    asset_selection = build_dbt_asset_selection([my_dbt_assets], dbt_select="customers")
    assert asset_selection.resolve(asset_graph) == {AssetKey(["customers"])}
    # all tests that reference model customers- includes a relationship test on orders
    assert asset_selection.resolve_checks(asset_graph) == {
        key for key in ALL_CHECK_KEYS if key.asset_key == AssetKey(["customers"])
    } | {
        AssetCheckKey(
            asset_key=AssetKey(["orders"]),
            name="relationships_orders_customer_id__customer_id__ref_customers_",
        ),
        AssetCheckKey(
            asset_key=AssetKey(["orders"]),
            name="relationships_with_duplicate_orders_ref_customers___customer_id__customer_id__ref_customers_",
        ),
    }


def test_excluding_tests(my_dbt_assets: AssetsDefinition, asset_graph: AssetGraph) -> None:
    asset_selection = build_dbt_asset_selection(
        [my_dbt_assets],
        dbt_select="customers",
        dbt_exclude=" ".join(
            [
                "not_null_customers_customer_id",
                "unique_customers_customer_id",
                "singular_test_with_single_dependency",
                "singular_test_with_meta_and_multiple_dependencies",
                "relationships_orders_customer_id__customer_id__ref_customers_",
                "relationships_with_duplicate_orders_ref_customers___customer_id__customer_id__ref_customers_",
            ]
        ),
    )
    assert asset_selection.resolve(asset_graph) == {AssetKey(["customers"])}
    assert asset_selection.resolve_checks(asset_graph) == set()
