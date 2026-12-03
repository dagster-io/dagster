"""Surfacing dbt's ``config.materialized`` value as a Dagster kind
(opt in via ``enable_materialization_kinds``).

Off by default: a kind is also a ``dagster/kind/`` tag and therefore selectable, so
enabling it changes which assets an existing ``kind:`` selection matches.
"""

from typing import Any

from dagster_dbt.asset_specs import build_dbt_asset_specs
from dagster_dbt.dagster_dbt_translator import DagsterDbtTranslator, DagsterDbtTranslatorSettings

# ##### TESTS


def test_materialization_kind_is_off_by_default() -> None:
    specs = build_dbt_asset_specs(manifest=_manifest(_model_node("customers")))
    assert _kinds(specs, "customers") == {"dbt", "duckdb"}


def test_materialization_strategies_become_kinds_when_enabled() -> None:
    # Each strategy is forwarded verbatim from config.materialized, and models in
    # the same manifest don't cross-contaminate.
    manifest = _manifest(
        _model_node("customers", "table"),
        _model_node("stg_orders", "view"),
        _model_node("orders_daily", "incremental"),
        _model_node("orders_mv", "materialized_view"),
        _model_node("orders_dt", "dynamic_table"),
    )
    specs = build_dbt_asset_specs(manifest=manifest, dagster_dbt_translator=_enabled_translator())

    # The base `dbt` and adapter kinds stay — the addon is purely additive.
    assert _kinds(specs, "customers") == {"dbt", "duckdb", "table"}
    assert _kinds(specs, "stg_orders") == {"dbt", "duckdb", "view"}
    assert _kinds(specs, "orders_daily") == {"dbt", "duckdb", "incremental"}
    assert _kinds(specs, "orders_mv") == {"dbt", "duckdb", "materialized_view"}
    assert _kinds(specs, "orders_dt") == {"dbt", "duckdb", "dynamic_table"}


def test_seed_and_snapshot_kinds_match_across_core_and_fusion() -> None:
    # dbt Fusion omits config.materialized for seeds; the kind must match dbt Core's.
    manifest = _manifest(
        _node("raw_customers", "seed", resource_type="seed"),
        _node("raw_orders", None, resource_type="seed"),
        _node("orders_snapshot", "snapshot", resource_type="snapshot"),
    )
    specs = build_dbt_asset_specs(manifest=manifest, dagster_dbt_translator=_enabled_translator())

    assert _kinds(specs, "raw_customers") == {"dbt", "duckdb", "seed"}
    assert _kinds(specs, "raw_orders") == {"dbt", "duckdb", "seed"}
    assert _kinds(specs, "orders_snapshot") == {"dbt", "duckdb", "snapshot"}
    # Metadata uses the same lookup, so it agrees with the kind.
    raw_orders = next(s for s in specs if s.key.path[-1] == "raw_orders")
    assert raw_orders.metadata["dagster-dbt/materialization_type"] == "seed"


def test_materialization_kind_edge_cases() -> None:
    # A model with no materialization value must not add a spurious empty kind.
    no_value = build_dbt_asset_specs(
        manifest=_manifest(_model_node("no_config", materialized=None)),
        dagster_dbt_translator=_enabled_translator(),
    )
    assert _kinds(no_value, "no_config") == {"dbt", "duckdb"}

    # Ephemeral models compile inline into downstream SQL and get no spec at all,
    # so there is nothing to attach a kind to.
    ephemeral = build_dbt_asset_specs(
        manifest=_manifest(_model_node("stg_helpers", "ephemeral")),
        dagster_dbt_translator=_enabled_translator(),
    )
    assert list(ephemeral) == []


# ##### HELPERS


def _enabled_translator() -> DagsterDbtTranslator:
    return DagsterDbtTranslator(
        settings=DagsterDbtTranslatorSettings(enable_materialization_kinds=True)
    )


def _model_node(name: str, materialized: str | None = "table") -> dict[str, Any]:
    return _node(name, materialized, resource_type="model")


def _node(name: str, materialized: str | None, *, resource_type: str) -> dict[str, Any]:
    config: dict[str, Any] = {"enabled": True}
    if materialized is not None:
        config["materialized"] = materialized
    return {
        "resource_type": resource_type,
        "unique_id": f"{resource_type}.jaffle_shop.{name}",
        "name": name,
        "package_name": "jaffle_shop",
        "access": "public",
        "config": config,
        "depends_on": {"nodes": []},
        "fqn": ["jaffle_shop", name],
    }


def _manifest(*nodes: dict[str, Any]) -> dict[str, Any]:
    return {
        "metadata": {"adapter_type": "duckdb", "project_name": "jaffle_shop"},
        "nodes": {n["unique_id"]: n for n in nodes},
        "sources": {},
        "exposures": {},
        "metrics": {},
        "semantic_models": {},
        "child_map": {n["unique_id"]: [] for n in nodes},
        "parent_map": {n["unique_id"]: [] for n in nodes},
    }


def _kinds(specs, name: str) -> set[str]:
    return set(next(s for s in specs if s.key.path[-1] == name).kinds)
