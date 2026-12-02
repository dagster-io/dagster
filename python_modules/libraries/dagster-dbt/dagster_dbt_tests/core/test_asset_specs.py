from collections.abc import Mapping
from copy import deepcopy
from typing import Any

import pytest
from dagster import AutomationCondition, Definitions
from dagster_dbt.asset_specs import build_dbt_asset_specs
from dagster_dbt.dagster_dbt_translator import DagsterDbtTranslator, DagsterDbtTranslatorSettings


def test_build_dbt_asset_specs_as_external_assets(
    test_jaffle_shop_manifest: dict[str, Any],
) -> None:
    assert Definitions(assets=build_dbt_asset_specs(manifest=test_jaffle_shop_manifest))


def test_build_dbt_asset_specs_preserves_translator_attributes(
    test_jaffle_shop_manifest: dict[str, Any],
) -> None:
    class Translator(DagsterDbtTranslator):
        def get_code_version(self, dbt_resource_props: Mapping[str, Any]) -> str | None:
            return "v1"

        def get_automation_condition(
            self, dbt_resource_props: Mapping[str, Any]
        ) -> AutomationCondition | None:
            return AutomationCondition.eager()

    specs = build_dbt_asset_specs(
        manifest=test_jaffle_shop_manifest,
        dagster_dbt_translator=Translator(),
    )

    assert Definitions(assets=specs)
    assert all(spec.code_version == "v1" for spec in specs)
    assert all(spec.automation_condition == AutomationCondition.eager() for spec in specs)


def _dbt_node(
    name: str,
    materialized: str,
    raw_code: str,
    *,
    nodes: tuple[str, ...] = (),
    macros: tuple[str, ...] = (),
) -> dict[str, Any]:
    return {
        "name": name,
        "unique_id": f"model.test.{name}",
        "resource_type": "model",
        "config": {"materialized": materialized},
        "raw_code": raw_code,
        "depends_on": {"nodes": list(nodes), "macros": list(macros)},
    }


@pytest.mark.parametrize(
    ("section", "unique_id", "code_field", "should_change"),
    [
        ("nodes", "model.test.bridge", "raw_code", True),
        ("macros", "macro.test.outer", "macro_sql", True),
        ("macros", "macro.test.inner", "macro_sql", True),
        ("nodes", "model.test.upstream_table", "raw_code", False),
        ("macros", "macro.test.unrelated", "macro_sql", False),
    ],
)
def test_code_version_tracks_non_asset_dependencies_when_enabled(
    section: str, unique_id: str, code_field: str, should_change: bool
) -> None:
    manifest: dict[str, Any] = {
        "nodes": {
            "model.test.result": _dbt_node(
                "result",
                "table",
                "select * from {{ ref('bridge') }}",
                nodes=("model.test.bridge",),
            ),
            "model.test.bridge": _dbt_node(
                "bridge",
                "ephemeral",
                "select {{ outer() }} from {{ ref('upstream_table') }}",
                nodes=("model.test.upstream_table",),
                macros=("macro.test.outer",),
            ),
            "model.test.upstream_table": _dbt_node("upstream_table", "table", "select 1"),
        },
        "macros": {
            "macro.test.outer": {
                "macro_sql": "{% macro outer() %}{{ inner() }}{% endmacro %}",
                "depends_on": {"macros": ["macro.test.inner"]},
            },
            "macro.test.inner": {"macro_sql": "{% macro inner() %}2{% endmacro %}"},
            "macro.test.unrelated": {"macro_sql": "{% macro unrelated() %}0{% endmacro %}"},
        },
    }
    modified = deepcopy(manifest)
    modified[section][unique_id][code_field] += " -- changed"

    enabled = DagsterDbtTranslator(
        DagsterDbtTranslatorSettings(enable_code_version_dependency_tracking=True)
    )
    original = enabled.get_asset_spec(manifest, "model.test.result", None)
    updated = enabled.get_asset_spec(modified, "model.test.result", None)
    assert (updated.code_version != original.code_version) == should_change
    assert original.deps == updated.deps

    default = DagsterDbtTranslator()
    assert (
        default.get_asset_spec(manifest, "model.test.result", None).code_version
        == default.get_asset_spec(modified, "model.test.result", None).code_version
    )
