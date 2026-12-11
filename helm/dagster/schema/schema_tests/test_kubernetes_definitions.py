import copy
import json
from pathlib import Path
from typing import Any

import pytest
from dagster_shared.yaml_utils import safe_load_yaml
from jsonschema import Draft202012Validator
from pydantic import BaseModel
from schema.charts.dagster.values import DagsterHelmValues
from schema.charts.dagster_user_deployments.values import DagsterUserDeploymentsHelmValues
from schema.charts.utils import utils
from schema.charts.utils.utils import create_definition_ref, inline_kubernetes_definitions
from schema.cli import _schema_json

HELM_DIR = Path(__file__).resolve().parents[2]

CHARTS: list[tuple[type[BaseModel], Path]] = [
    (DagsterHelmValues, HELM_DIR),
    (DagsterUserDeploymentsHelmValues, HELM_DIR / "charts" / "dagster-user-deployments"),
]
CHART_IDS = ["dagster", "dagster-user-deployments"]


def _refs(schema: Any) -> list[str]:
    """Every $ref in the document, found independently of the inliner's own walker."""
    if isinstance(schema, dict):
        found = [schema["$ref"]] if isinstance(schema.get("$ref"), str) else []
        return found + [ref for value in schema.values() for ref in _refs(value)]
    if isinstance(schema, list):
        return [ref for value in schema for ref in _refs(value)]
    return []


def _resolve(document: dict[str, Any], ref: str) -> Any:
    """Resolve a same-document JSON Pointer ref, failing if any segment is missing."""
    assert ref.startswith("#/"), ref
    node: Any = document
    for raw in ref[2:].split("/"):
        segment = raw.replace("~1", "/").replace("~0", "~")
        assert isinstance(node, dict) and segment in node, f"{ref} does not resolve at {segment!r}"
        node = node[segment]
    return node


def _generated_schema(model: type[BaseModel]) -> dict[str, Any]:
    # The same path `dagster-helm schema apply` writes values.schema.json from.
    return json.loads(_schema_json(model))


def _chart_values(chart_dir: Path) -> dict[str, Any]:
    with open(chart_dir / "values.yaml", encoding="utf8") as f:
        return safe_load_yaml(f)


@pytest.mark.parametrize("model, chart_dir", CHARTS, ids=CHART_IDS)
def test_generated_schema_refs_all_resolve_locally(model: type[BaseModel], chart_dir: Path) -> None:
    schema = _generated_schema(model)
    refs = _refs(schema)
    assert any(ref.startswith("#/$defs/io.k8s.") for ref in refs)
    for ref in refs:
        _resolve(schema, ref)


@pytest.mark.parametrize("model, chart_dir", CHARTS, ids=CHART_IDS)
def test_released_schema_refs_all_resolve_locally(model: type[BaseModel], chart_dir: Path) -> None:
    # The checked-in values.schema.json is what Helm loads.
    with open(chart_dir / "values.schema.json", encoding="utf8") as f:
        schema = json.load(f)
    for ref in _refs(schema):
        assert not ref.startswith("http"), ref
        _resolve(schema, ref)


@pytest.mark.parametrize("model, chart_dir", CHARTS, ids=CHART_IDS)
def test_released_schema_matches_generated(model: type[BaseModel], chart_dir: Path) -> None:
    # The tests that validate values use the generated schema, so the shipped file must match it.
    with open(chart_dir / "values.schema.json", encoding="utf8") as f:
        assert json.load(f) == _generated_schema(model)


@pytest.mark.parametrize("model, chart_dir", CHARTS, ids=CHART_IDS)
def test_chart_default_values_are_valid(model: type[BaseModel], chart_dir: Path) -> None:
    validator = Draft202012Validator(_generated_schema(model))
    errors = [error.message for error in validator.iter_errors(_chart_values(chart_dir))]
    assert errors == []


def test_invalid_nested_kubernetes_value_is_rejected_dagster() -> None:
    validator = Draft202012Validator(_generated_schema(DagsterHelmValues))
    values = _chart_values(HELM_DIR)

    # Probe (inlined io.k8s.api.core.v1.Probe): periodSeconds is an integer.
    good_probe = copy.deepcopy(values)
    good_probe["dagsterWebserver"]["readinessProbe"]["periodSeconds"] = 30
    assert validator.is_valid(good_probe)
    bad_probe = copy.deepcopy(values)
    bad_probe["dagsterWebserver"]["readinessProbe"]["periodSeconds"] = "often"
    assert not validator.is_valid(bad_probe)

    # A definition reached only transitively: Affinity -> NodeAffinity -> NodeSelector.
    bad_affinity = copy.deepcopy(values)
    bad_affinity["dagsterWebserver"]["affinity"] = {
        "nodeAffinity": {
            "requiredDuringSchedulingIgnoredDuringExecution": {"nodeSelectorTerms": "x"}
        }
    }
    assert not validator.is_valid(bad_affinity)


def test_invalid_nested_kubernetes_value_is_rejected_user_deployments() -> None:
    validator = Draft202012Validator(_generated_schema(DagsterUserDeploymentsHelmValues))
    values = _chart_values(HELM_DIR / "charts" / "dagster-user-deployments")
    assert validator.is_valid(values)

    # Tolerations is a nested pointer (PodSpec/properties/tolerations); its items are the inlined
    # io.k8s.api.core.v1.Toleration, which types tolerationSeconds as an integer.
    good = copy.deepcopy(values)
    good["deployments"][0]["tolerations"] = [{"key": "dedicated", "tolerationSeconds": 60}]
    assert validator.is_valid(good)
    bad = copy.deepcopy(values)
    bad["deployments"][0]["tolerations"] = [{"key": "dedicated", "tolerationSeconds": "soon"}]
    assert not validator.is_valid(bad)


def test_nested_pointer_maps_to_flat_defs_key() -> None:
    schema = {
        "properties": {
            "labels": {
                "$ref": create_definition_ref(
                    "io.k8s.apimachinery.pkg.apis.meta.v1.ObjectMeta/properties/labels"
                )
            }
        }
    }
    inline_kubernetes_definitions(schema)
    key = "io.k8s.apimachinery.pkg.apis.meta.v1.ObjectMeta.properties.labels"
    assert schema["properties"]["labels"]["$ref"] == f"#/$defs/{key}"
    assert key in schema["$defs"]


def test_inlines_transitive_closure_only() -> None:
    schema = {
        "properties": {"affinity": {"$ref": create_definition_ref("io.k8s.api.core.v1.Affinity")}}
    }
    inline_kubernetes_definitions(schema)
    defs = schema["$defs"]
    assert "io.k8s.api.core.v1.Affinity" in defs
    assert "io.k8s.api.core.v1.NodeSelectorRequirement" in defs  # reached through NodeAffinity
    assert "io.k8s.api.core.v1.Probe" not in defs  # never referenced
    for ref in _refs(schema):
        _resolve(schema, ref)


def test_existing_defs_are_kept() -> None:
    schema = {
        "$defs": {"Local": {"type": "string"}},
        "properties": {
            "local": {"$ref": "#/$defs/Local"},
            "probe": {"$ref": create_definition_ref("io.k8s.api.core.v1.Probe")},
        },
    }
    inline_kubernetes_definitions(schema)
    assert schema["$defs"]["Local"] == {"type": "string"}
    assert schema["properties"]["local"]["$ref"] == "#/$defs/Local"


def test_missing_vendored_definition_raises() -> None:
    schema = {
        "properties": {"x": {"$ref": create_definition_ref("io.k8s.api.core.v1.DoesNotExist")}}
    }
    with pytest.raises(ValueError, match="Vendored definitions missing"):
        inline_kubernetes_definitions(schema)


def test_other_remote_ref_raises() -> None:
    schema = {"properties": {"x": {"$ref": "https://example.com/schema.json#/definitions/Thing"}}}
    with pytest.raises(ValueError, match="Unexpected remote ref"):
        inline_kubernetes_definitions(schema)


def test_unresolvable_ref_inside_vendored_definitions_raises(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    definitions = {"io.k8s.api.core.v1.Broken": {"$ref": "#/$defs/io.k8s.api.core.v1.Missing"}}
    monkeypatch.setattr(utils, "_load_kubernetes_definitions", lambda: definitions)
    schema = {"properties": {"x": {"$ref": create_definition_ref("io.k8s.api.core.v1.Broken")}}}
    with pytest.raises(ValueError, match="Unexpected ref in vendored definitions"):
        inline_kubernetes_definitions(schema)
