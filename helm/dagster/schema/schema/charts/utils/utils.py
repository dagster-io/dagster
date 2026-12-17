import json
from collections.abc import Mapping
from enum import Enum
from functools import lru_cache
from pathlib import Path
from typing import Any

from pydantic import (
    BaseModel as PydanticBaseModel,
    Field,
)


class SupportedKubernetes(str, Enum):
    V1_19 = "1.19.0"


class ConfigurableClass(PydanticBaseModel, extra="forbid"):
    module: str
    class_: str = Field(alias="class")
    config: dict


class BaseModel(PydanticBaseModel):
    class Config:
        """Pydantic currently does not support nullable required fields. Here, we use a workaround to
        allow this behavior.

        See https://github.com/samuelcolvin/pydantic/issues/1270#issuecomment-729555558
        """

        @staticmethod
        def schema_extra(schema, model):
            for prop, value in schema.get("properties", {}).items():
                # retrieve right field from alias or name
                field = next(x for x in model.model_fields.values() if x.alias == prop)
                if field.allow_none:
                    # only one type e.g. {'type': 'integer'}
                    if "type" in value:
                        value["anyOf"] = [{"type": value.pop("type")}]
                    # only one $ref e.g. from other model
                    elif "$ref" in value:
                        if issubclass(field.type_, PydanticBaseModel):
                            # add 'title' in schema to have the exact same behaviour as the rest
                            value["title"] = field.type_.__config__.title or field.type_.__name__
                        value["anyOf"] = [{"$ref": value.pop("$ref")}]
                    value["anyOf"].append({"type": "null"})


def create_definition_ref(definition: str, version: str = SupportedKubernetes.V1_19.value) -> str:
    """Build the ref to a Kubernetes definition.

    The ref is a URL into the yannh/kubernetes-json-schema definitions file.
    It is never emitted into a released schema: inline_kubernetes_definitions
    rewrites it to a same-document #/$defs/... ref and inlines the definition
    body at generation time (Helm >= 3.22.2 / >= 4.3.3 rejects remote $refs).
    The URL form is kept here because Pydantic resolves every #/$defs/... ref
    it sees against its own definitions, so emitting the local ref directly
    would break schema generation.
    """
    return f"https://raw.githubusercontent.com/yannh/kubernetes-json-schema/master/v{version}/_definitions.json#/definitions/{definition}"


@lru_cache(maxsize=1)
def _load_kubernetes_definitions() -> dict[str, Any]:
    """Load the vendored Kubernetes definitions.

    Snapshot of the v1.19.0 definitions from yannh/kubernetes-json-schema,
    trimmed to the transitive closure of the definitions the Helm schemas
    reference, with inner refs already rewritten to #/$defs/....
    """
    path = Path(__file__).with_name("kubernetes_definitions.json")
    with open(path, encoding="utf8") as f:
        return json.load(f)


def _collect_refs(schema: Any, refs: list[str]) -> None:
    if isinstance(schema, dict):
        for key, value in schema.items():
            if key == "$ref" and isinstance(value, str):
                refs.append(value)
            else:
                _collect_refs(value, refs)
    elif isinstance(schema, list):
        for value in schema:
            _collect_refs(value, refs)


_KUBERNETES_DEFINITIONS_URL_PREFIX = (
    "https://raw.githubusercontent.com/yannh/kubernetes-json-schema"
    f"/master/v{SupportedKubernetes.V1_19.value}/_definitions.json#/definitions/"
)


def _rewrite_remote_refs(schema: Any, definitions: dict[str, Any]) -> None:
    """Rewrite remote Kubernetes $refs to same-document #/$defs/... refs.

    A remote ref identifies its definition by the pointer after
    "#/definitions/"; the same pointer with slashes as dots is the flat $defs
    key the definition is inlined under. Any other remote $ref is an error —
    it would survive into the released schema, which Helm rejects.
    """
    if isinstance(schema, dict):
        for key, value in schema.items():
            if key == "$ref" and isinstance(value, str):
                if value.startswith(_KUBERNETES_DEFINITIONS_URL_PREFIX):
                    pointer = value[len(_KUBERNETES_DEFINITIONS_URL_PREFIX) :]
                    if pointer.replace("/", ".") not in definitions:
                        raise ValueError(f"Vendored definitions missing {value}")
                    schema[key] = f"#/$defs/{pointer.replace('/', '.')}"
                elif value.startswith("http"):
                    raise ValueError(f"Unexpected remote ref in schema: {value}")
            else:
                _rewrite_remote_refs(value, definitions)
    elif isinstance(schema, list):
        for value in schema:
            _rewrite_remote_refs(value, definitions)


def inline_kubernetes_definitions(schema: dict[str, Any]) -> dict[str, Any]:
    """Inline the Kubernetes definitions a Helm values schema references.

    Helm >= 3.22.2 / >= 4.3.3 rejects non-same-document $refs in
    values.schema.json, so the Kubernetes definitions the schema references
    (via create_definition_ref) must live inside the document. This rewrites
    each remote ref to a same-document #/$defs/... ref — the slash-separated
    definition path becomes a single flat key with dots, which are ordinary
    characters inside a JSON Pointer segment — and adds the referenced
    definitions, plus everything they reference transitively, to the schema's
    $defs, so every $ref in the document resolves locally. Definitions nothing
    references are left out.
    """
    definitions = _load_kubernetes_definitions()
    _rewrite_remote_refs(schema, definitions)
    refs: list[str] = []
    _collect_refs(schema, refs)
    needed = {
        ref[len("#/$defs/") :]
        for ref in refs
        if ref.startswith("#/$defs/") and ref[len("#/$defs/") :] in definitions
    }
    queue = sorted(needed)
    seen: set[str] = set()
    while queue:
        key = queue.pop(0)
        if key in seen:
            continue
        seen.add(key)
        inner_refs: list[str] = []
        _collect_refs(definitions[key], inner_refs)
        for ref in inner_refs:
            if not ref.startswith("#/$defs/") or ref[len("#/$defs/") :] not in definitions:
                raise ValueError(f"Unexpected ref in vendored definitions: {ref}")
            if ref[len("#/$defs/") :] not in seen:
                queue.append(ref[len("#/$defs/") :])
    defs = schema.setdefault("$defs", {})
    for key in sorted(seen):
        defs[key] = definitions[key]
    schema["$defs"] = dict(sorted(defs.items()))
    return schema


def create_json_schema_conditionals(
    enum_type_to_config_name_mapping: dict[Enum, str],
) -> list[Mapping[str, Any]]:
    return [
        {
            "if": {
                "properties": {"type": {"const": enum_type}},
            },
            "then": {"properties": {"config": {"required": [config_name]}}},
        }
        for (enum_type, config_name) in enum_type_to_config_name_mapping.items()
    ]
