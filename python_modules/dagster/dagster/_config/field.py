from typing import Any, cast, overload

from dagster_shared.seven import is_subclass

import dagster._check as check
from dagster._annotations import public
from dagster._builtins import BuiltinEnum
from dagster._config import UserConfigSchema
from dagster._config.config_type import Array, ConfigAnyInstance, ConfigType, ConfigTypeKind
from dagster._config.field_utils import FIELD_NO_DEFAULT_PROVIDED, Map, all_optional_type
from dagster._core.errors import DagsterInvalidConfigError, DagsterInvalidDefinitionError
from dagster._serdes import serialize_value
from dagster._utils import is_enum_value
from dagster._utils.typing_api import (
    is_closed_python_optional_type,
    is_closed_python_union_type,
    is_typing_type,
)


def _is_config_type_class(obj) -> bool:
    return isinstance(obj, type) and is_subclass(obj, ConfigType)


def helpful_list_error_string() -> str:
    return "Please use a python list (e.g. [int]) or dagster.Array (e.g. Array(int)) instead."


VALID_CONFIG_DESC = """
1. A Python primitive type that resolve to dagster config
   types: int, float, bool, str.

2. A dagster config type: Int, Float, Bool, String, StringSource, Path, Any,
   Array, Noneable, Selector, Shape, Permissive, etc.

3. A bare python dictionary, which is wrapped in Shape. Any
   values in the dictionary get resolved by the same rules, recursively.

4. A bare python list of length one which itself is config type.
   Becomes Array with list element as an argument.
"""


@overload
def resolve_to_config_type(obj: ConfigType | UserConfigSchema) -> ConfigType:
    pass


@overload
def resolve_to_config_type(obj: object) -> ConfigType | bool:
    pass


def resolve_to_config_type(obj: object) -> ConfigType | bool:
    from dagster._config.field_utils import convert_fields_to_dict_type

    # Short circuit if it's already a Config Type
    if isinstance(obj, ConfigType):
        return obj

    if isinstance(obj, dict):
        # Dicts of the special form {type: value} are treated as Maps
        # mapping from the type to value type, otherwise treat as dict type
        if len(obj) == 1:
            key = next(iter(obj.keys()))
            key_type = resolve_to_config_type(key)
            if not isinstance(key, str):
                if not key_type:
                    raise DagsterInvalidDefinitionError(
                        f"Invalid key in map specification: {key!r} in map {obj}"
                    )

                if not key_type.kind == ConfigTypeKind.SCALAR:  # type: ignore
                    raise DagsterInvalidDefinitionError(
                        f"Non-scalar key in map specification: {key!r} in map {obj}"
                    )

                inner_type = resolve_to_config_type(obj[key])  # ty: ignore[invalid-argument-type]

                if not inner_type:
                    raise DagsterInvalidDefinitionError(
                        f"Invalid value in map specification: {obj[key]!r} in map {obj}"  # ty: ignore[invalid-argument-type]
                    )
                return Map(key_type, inner_type)
        return convert_fields_to_dict_type(obj)  # ty: ignore[invalid-argument-type]

    if isinstance(obj, list):
        if len(obj) != 1:
            raise DagsterInvalidDefinitionError("Array specifications must only be of length 1")

        inner_type = resolve_to_config_type(obj[0])

        if not inner_type:
            raise DagsterInvalidDefinitionError(
                f"Invalid member of array specification: {obj[0]!r} in list {obj}"
            )
        return Array(inner_type)

    if BuiltinEnum.contains(obj):
        return ConfigType.from_builtin_enum(obj)

    from dagster._config.primitive_mapping import (
        is_supported_config_python_builtin,
        remap_python_builtin_for_config,
    )

    if is_supported_config_python_builtin(obj):
        return remap_python_builtin_for_config(obj)

    if obj is None:
        return ConfigAnyInstance

    # Special error messages for passing a DagsterType
    from dagster._core.types.dagster_type import DagsterType, List, ListType
    from dagster._core.types.python_set import Set, _TypedPythonSet
    from dagster._core.types.python_tuple import Tuple, _TypedPythonTuple

    if _is_config_type_class(obj):
        check.param_invariant(
            False,
            "dagster_type",
            f"Cannot pass config type class {obj} to resolve_to_config_type. This error usually"
            " occurs when you pass a dagster config type class instead of a class instance into"
            ' another dagster config type. E.g. "Noneable(Permissive)" should instead be'
            ' "Noneable(Permissive())".',
        )

    if isinstance(obj, type) and is_subclass(obj, DagsterType):
        raise DagsterInvalidDefinitionError(
            f"You have passed a DagsterType class {obj!r} to the config system. "
            "The DagsterType and config schema systems are separate. "
            f"Valid config values are:\n{VALID_CONFIG_DESC}"
        )

    if is_closed_python_optional_type(obj):
        raise DagsterInvalidDefinitionError(
            "Cannot use typing.Optional as a config type. If you want this field to be "
            "optional, please use Field(<type>, is_required=False), and if you want this field to "
            "be required, but accept a value of None, use dagster.Noneable(<type>)."
        )

    if is_typing_type(obj) and not is_closed_python_union_type(obj):
        raise DagsterInvalidDefinitionError(
            f"You have passed in {obj} to the config system. Types from "
            "the typing module in python are not allowed in the config system. "
            "You must use types that are imported from dagster or primitive types "
            "such as bool, int, etc."
        )

    if obj is List or isinstance(obj, ListType):
        raise DagsterInvalidDefinitionError(
            "Cannot use List in the context of config. " + helpful_list_error_string()
        )

    if obj is Set or isinstance(obj, _TypedPythonSet):
        raise DagsterInvalidDefinitionError(
            "Cannot use Set in the context of a config field. " + helpful_list_error_string()
        )

    if obj is Tuple or isinstance(obj, _TypedPythonTuple):
        raise DagsterInvalidDefinitionError(
            "Cannot use Tuple in the context of a config field. " + helpful_list_error_string()
        )

    if isinstance(obj, DagsterType):
        raise DagsterInvalidDefinitionError(
            f"You have passed an instance of DagsterType {obj.display_name} to the config "
            f"system (Repr of type: {obj!r}). "
            "The DagsterType and config schema systems are separate. "
            f"Valid config values are:\n{VALID_CONFIG_DESC}",
        )

    # This means that this is an error and we are return False to a callsite
    # We do the error reporting there because those callsites have more context
    return False


def has_implicit_default(config_type):
    if config_type.kind == ConfigTypeKind.NONEABLE:
        return True

    return all_optional_type(config_type)


@public
class Field:
    """Defines the schema for a configuration field.

    Fields are used in config schema instead of bare types when one wants to add a description,
    a default value, or to mark it as not required.

    Config fields are parsed according to their schemas in order to yield values available at
    job execution time through the config system. Config fields can be set on ops, on
    loaders for custom, and on other pluggable components of the system, such as resources, loggers,
    and executors.


    Args:
        config (Any): The schema for the config. This value can be any of:

            1. A Python primitive type that resolves to a Dagster config type
               (:py:class:`~python:int`, :py:class:`~python:float`, :py:class:`~python:bool`,
               :py:class:`~python:str`, or :py:class:`~python:list`).

            2. A Dagster config type:

               * :py:data:`~dagster.Any`
               * :py:class:`~dagster.Array`
               * :py:data:`~dagster.Bool`
               * :py:data:`~dagster.Enum`
               * :py:data:`~dagster.Float`
               * :py:data:`~dagster.Int`
               * :py:data:`~dagster.IntSource`
               * :py:data:`~dagster.Noneable`
               * :py:class:`~dagster.Permissive`
               * :py:class:`~dagster.ScalarUnion`
               * :py:class:`~dagster.Selector`
               * :py:class:`~dagster.Shape`
               * :py:data:`~dagster.String`
               * :py:data:`~dagster.StringSource`

            3. A bare python dictionary, which will be automatically wrapped in
               :py:class:`~dagster.Shape`. Values of the dictionary are resolved recursively
               according to the same rules.

            4. A bare python list of length one which itself is config type.
               Becomes :py:class:`Array` with list element as an argument.

        default_value (Any):
            A default value for this field, conformant to the schema set by the ``dagster_type``
            argument. If a default value is provided, ``is_required`` should be ``False``.

            Note: for config types that do post processing such as Enum, this value must be
            the pre processed version, ie use ``ExampleEnum.VALUE.name`` instead of
            ``ExampleEnum.VALUE``

        is_required (bool):
            Whether the presence of this field is required. Defaults to true. If ``is_required``
            is ``True``, no default value should be provided.

        description (str):
            A human-readable description of this config field.

        is_secret (bool):
            Whether this field contains sensitive data that should be masked in UIs. Defaults to False.

    Examples:
        .. code-block:: python

            @op(
                config_schema={
                    'word': Field(str, description='I am a word.'),
                    'repeats': Field(Int, default_value=1, is_required=False),
                }
            )
            def repeat_word(context):
                return context.op_config['word'] * context.op_config['repeats']
    """

    def _resolve_config_arg(self, config):
        if isinstance(config, ConfigType):
            return config

        config_type = resolve_to_config_type(config)
        if not config_type:
            raise DagsterInvalidDefinitionError(
                f"Attempted to pass {config!r} to a Field that expects a valid "
                "dagster type usable in config (e.g. Dict, Int, String et al)."
            )
        return config_type

    def __init__(
        self,
        config: Any,
        default_value: Any = FIELD_NO_DEFAULT_PROVIDED,
        is_required: bool | None = None,
        description: str | None = None,
        is_secret: bool = False,
    ):
        from dagster._config.post_process import resolve_defaults
        from dagster._config.validate import validate_config

        self.config_type = check.inst(self._resolve_config_arg(config), ConfigType)

        self._description = check.opt_str_param(description, "description")
        self._is_secret = check.bool_param(is_secret, "is_secret")

        check.opt_bool_param(is_required, "is_required")

        if default_value != FIELD_NO_DEFAULT_PROVIDED:
            check.param_invariant(
                not (callable(default_value)), "default_value", "default_value cannot be a callable"
            )

        if is_required is True:
            check.param_invariant(
                default_value == FIELD_NO_DEFAULT_PROVIDED,
                "default_value",
                "required arguments should not specify default values",
            )

        from dagster._config.field_utils import env_var_to_config_dict, is_dagster_env_var

        if is_dagster_env_var(default_value):
            default_value = env_var_to_config_dict(default_value)

        self._default_value = default_value

        # check explicit default value
        if self.default_provided:
            if self.config_type.kind == ConfigTypeKind.ENUM and is_enum_value(default_value):
                raise DagsterInvalidDefinitionError(
                    "You have passed into a python enum value as the default value "
                    f"into of a config enum type {self.config_type.given_name}. You must pass in the underlying "
                    "string represention as the default value. "
                    f"One of {[ev.config_value for ev in self.config_type.enum_values]}."  # type: ignore
                )

            evr = validate_config(self.config_type, default_value)
            if not evr.success:
                raise DagsterInvalidConfigError(
                    "Invalid default_value for Field. Ensure all required config entries are provided and all values match the expected types.",
                    evr.errors,
                    default_value,
                )

        if is_required is None:
            is_optional = has_implicit_default(self.config_type) or self.default_provided
            is_required = not is_optional

            # on implicitly optional - set the default value
            # by resolving the defaults of the type
            if is_optional and not self.default_provided:
                evr = resolve_defaults(self.config_type, None)
                if not evr.success:
                    raise DagsterInvalidConfigError(
                        "Unable to resolve implicit default_value for Field.",
                        evr.errors,
                        None,
                    )
                self._default_value = evr.value
        self._is_required = is_required

    @public
    @property
    def is_required(self) -> bool:
        """Whether a value for this field must be provided at runtime.

        Cannot be True if a default value is provided.
        """
        return self._is_required

    @public
    @property
    def default_provided(self) -> bool:
        """Was a default value provided.

        Returns:
            bool: Yes or no
        """
        return self._default_value != FIELD_NO_DEFAULT_PROVIDED

    @public
    @property
    def default_value(self) -> Any:
        """The default value for the field.

        Raises an exception if no default value was provided.
        """
        check.invariant(self.default_provided, "Asking for default value when none was provided")
        return self._default_value

    @public
    @property
    def description(self) -> str | None:
        """A human-readable description of this config field, if provided."""
        return self._description

    @public
    @property
    def is_secret(self) -> bool:
        """Whether this field contains sensitive data that should be masked in UIs."""
        return self._is_secret

    @property
    def default_value_as_json_str(self) -> str:
        check.invariant(self.default_provided, "Asking for default value when none was provided")
        return serialize_value(self.default_value)

    def __repr__(self) -> str:
        return ("Field({config_type}, default={default}, is_required={is_required})").format(
            config_type=self.config_type,
            default=(
                "@" if self._default_value == FIELD_NO_DEFAULT_PROVIDED else self._default_value
            ),
            is_required=self.is_required,
        )


def check_opt_field_param(obj: object, param_name: str) -> Field | None:
    return check.opt_inst_param(cast("Field | None", obj), param_name, Field)
