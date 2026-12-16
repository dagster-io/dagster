import textwrap
from collections.abc import Mapping
from pathlib import Path
from typing import Any, cast

import click
import yaml
from dagster_shared import check
from dagster_shared.serdes.objects import EnvRegistryKey
from dagster_shared.seven import load_module_object
from pydantic import BaseModel, TypeAdapter

from dagster.components.scaffold.scaffold import (
    NoParams,
    ScaffolderUnavailableReason,
    ScaffoldFormatOptions,
    ScaffoldRequest,
    get_scaffolder,
)


class ComponentDumper(yaml.Dumper):
    def write_line_break(self) -> None:  # ty: ignore[incompatible-method-override]
        # add an extra line break between top-level keys
        if self.indent == 0:
            super().write_line_break()
        super().write_line_break()

    # Format list elements with indentation - see https://github.com/yaml/pyyaml/issues/234
    def increase_indent(self, flow=False, *args, **kwargs):
        return super().increase_indent(flow=flow, indentless=False)


def scaffold_component(
    request: ScaffoldRequest[Any],
    yaml_attributes: Mapping[str, Any] | None = None,
) -> None:
    if request.scaffold_format == "yaml":
        mode = "a" if request.append else "w"
        file_path = request.target_path if request.append else request.target_path / "defs.yaml"
        with open(file_path, mode) as f:
            if request.append:
                f.write("---\n")
            component_data = {"type": request.type_name, "attributes": yaml_attributes or {}}
            yaml.dump(
                component_data, f, Dumper=ComponentDumper, sort_keys=False, default_flow_style=False
            )
            f.writelines([""])
    elif request.scaffold_format == "python":
        with open(request.target_path / "component.py", "w", encoding="utf-8") as f:
            fqtn = request.type_name
            check.invariant("." in fqtn, "Component must be a fully qualified type name")
            module_path, class_name = (
                ".".join(fqtn.split(".")[:-1]),
                fqtn.split(".")[-1],
            )
            f.write(
                textwrap.dedent(
                    f"""
                        import dagster as dg
                        from {module_path} import {class_name}

                        @dg.component_instance
                        def load(context: dg.ComponentLoadContext) -> {class_name}: ...
                """
                ).lstrip()
            )
    else:
        check.assert_never(request.scaffold_format)


def scaffold_object(
    path: Path,
    typename: str,
    json_params: str | None,
    scaffold_format: str,
    project_root: Path | None,
    append: bool = False,
) -> None:
    from dagster.components.component.component import Component

    key = EnvRegistryKey.from_typename(typename)
    obj = load_module_object(key.namespace, key.name)

    scaffolder = get_scaffolder(obj)

    if isinstance(scaffolder, ScaffolderUnavailableReason):
        raise Exception(
            f"Object type {typename} does not have a scaffolder. Reason: {scaffolder.message}."
        )

    check.invariant(
        scaffold_format in ["yaml", "python"],
        f"scaffold must be either 'yaml' or 'python'. Got {scaffold_format}.",
    )

    params_model = parse_params_model(obj=obj, json_params=json_params)

    click.echo(f"Creating defs at {path}.")
    if not path.exists():
        path.mkdir(parents=True)

    scaffolder.scaffold(
        ScaffoldRequest(
            type_name=typename,
            target_path=path,
            scaffold_format=cast("ScaffoldFormatOptions", scaffold_format),
            project_root=project_root,
            params=params_model,
            append=append,
        ),
    )

    if isinstance(obj, type) and issubclass(obj, Component) and not append:
        defs_yaml_path = path / "defs.yaml"
        defs_yml_path = path / "defs.yml"
        component_py_path = path / "component.py"
        if not (defs_yaml_path.exists() or defs_yml_path.exists() or component_py_path.exists()):
            raise Exception(
                f"Currently all components require a defs.yaml, defs.yml, or component.py file. "
                f"Please ensure your implementation of scaffold writes this file at {defs_yaml_path} or {component_py_path}."
            )


def parse_params_model(obj: object, json_params: str | None) -> BaseModel:
    scaffolder = get_scaffolder(obj)

    if isinstance(scaffolder, ScaffolderUnavailableReason):
        raise Exception(f"Object {obj} does not have a scaffolder. Reason: {scaffolder.message}.")

    # Get the params model class from the scaffolder
    params_model_cls = scaffolder.get_scaffold_params()

    if params_model_cls is NoParams and not (not json_params or json_params.strip() == "{}"):
        check.invariant(not json_params or json_params.strip() == "{}", "Input should be null")
        return NoParams()

    scaffold_params = TypeAdapter(params_model_cls).validate_json(json_params or "{}")
    json_params_dict = scaffold_params.model_dump()

    return params_model_cls.model_validate(json_params_dict or {})
