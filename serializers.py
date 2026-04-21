import json
import inspect
from abc import ABC, abstractmethod
from dataclasses import is_dataclass, fields as dc_fields, Field as DCField
from datetime import datetime, date
from enum import Enum
from typing import (
    Any,
    Callable,
    Dict,
    Generic,
    List,
    Optional,
    Protocol,
    Type,
    TypeVar,
    Union,
    cast,
    get_type_hints,
    runtime_checkable,
)

from validators import (
    Validator,
    ValidationResult,
    ValidationError,
    StrictModeError,
    DictValidator,
)


__all__ = [
    "SerializerProtocol",
    "Serializer",
    "DateTimeSerializer",
    "DateSerializer",
    "EnumSerializer",
    "BaseSerializer",
    "Serializable",
    "ValidatedSerializer",
    "FieldMetadata",
    "field_metadata",
    "SerializationError",
    "DeserializationError",
]


T = TypeVar("T")
T_contra = TypeVar("T_contra", contravariant=True)
T_co = TypeVar("T_co", covariant=True)
T_in = TypeVar("T_in")
T_out = TypeVar("T_out")


@runtime_checkable
class SerializerProtocol(Protocol[T_contra, T_co]):
    def serialize(self, value: T_contra) -> T_co: ...

    def deserialize(self, value: Any) -> T_contra: ...


class SerializationError(Exception, Generic[T]):
    def __init__(
        self,
        message: str,
        value: Optional[T] = None,
        field_name: str = "value",
    ):
        self.message = message
        self.value = value
        self.field_name = field_name
        super().__init__(message)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "message": self.message,
            "value": self.value,
            "field_name": self.field_name,
            "error_type": self.__class__.__name__,
        }


class DeserializationError(SerializationError[T]):
    pass


class Serializer(ABC, Generic[T_in, T_out]):
    @abstractmethod
    def serialize(self, value: T_in) -> T_out: ...

    @abstractmethod
    def deserialize(self, value: Any) -> T_in: ...


class DateTimeSerializer(Serializer[datetime, str]):
    def __init__(self, format: str = "%Y-%m-%d %H:%M:%S"):
        self.format = format

    def serialize(self, value: datetime) -> str:
        if value is None:
            return None
        return value.strftime(self.format)

    def deserialize(self, value: Any) -> datetime:
        if value is None:
            return None
        if isinstance(value, datetime):
            return value
        if isinstance(value, str):
            try:
                return datetime.strptime(value, self.format)
            except ValueError as e:
                raise DeserializationError(
                    message=f"Cannot deserialize '{value}' to datetime with format '{self.format}'",
                    value=value,
                    field_name="datetime",
                ) from e
        raise DeserializationError(
            message=f"Cannot deserialize {type(value).__name__} to datetime",
            value=value,
            field_name="datetime",
        )


class DateSerializer(Serializer[date, str]):
    def __init__(self, format: str = "%Y-%m-%d"):
        self.format = format

    def serialize(self, value: date) -> str:
        if value is None:
            return None
        return value.strftime(self.format)

    def deserialize(self, value: Any) -> date:
        if value is None:
            return None
        if isinstance(value, date):
            return value
        if isinstance(value, str):
            try:
                return datetime.strptime(value, self.format).date()
            except ValueError as e:
                raise DeserializationError(
                    message=f"Cannot deserialize '{value}' to date with format '{self.format}'",
                    value=value,
                    field_name="date",
                ) from e
        raise DeserializationError(
            message=f"Cannot deserialize {type(value).__name__} to date",
            value=value,
            field_name="date",
        )


class EnumSerializer(Serializer[Enum, Any]):
    def __init__(self, use_value: bool = True):
        self.use_value = use_value

    def serialize(self, value: Enum) -> Any:
        if value is None:
            return None
        if self.use_value:
            return value.value
        return value.name

    def deserialize(self, value: Any, enum_class: Type[Enum]) -> Enum:
        if value is None:
            return None
        if isinstance(value, enum_class):
            return value
        try:
            return enum_class(value)
        except ValueError:
            try:
                return enum_class[value]
            except (ValueError, KeyError) as e:
                raise DeserializationError(
                    message=f"Cannot deserialize '{value}' to {enum_class.__name__}",
                    value=value,
                    field_name="enum",
                ) from e


class FieldMetadata:
    SERIALIZE_NAME: str = "serialize_name"
    DESERIALIZE_NAME: str = "deserialize_name"
    SERIALIZER: str = "serializer"
    DESERIALIZER: str = "deserializer"
    VALIDATOR: str = "validator"
    SKIP_SERIALIZE: str = "skip_serialize"
    SKIP_DESERIALIZE: str = "skip_deserialize"
    DEFAULT: str = "default"


class BaseSerializer(Generic[T]):
    @staticmethod
    def default_serializer(value: Any) -> Any:
        if value is None:
            return None
        if isinstance(value, (str, int, float, bool)):
            return value
        if isinstance(value, datetime):
            return value.isoformat()
        if isinstance(value, date):
            return value.isoformat()
        if isinstance(value, Enum):
            return value.value
        if isinstance(value, list):
            return [BaseSerializer.default_serializer(item) for item in value]
        if isinstance(value, dict):
            return {k: BaseSerializer.default_serializer(v) for k, v in value.items()}
        if hasattr(value, "__dict__"):
            return BaseSerializer.to_dict(value)
        return str(value)

    @staticmethod
    def to_dict(
        obj: T,
        include: Optional[List[str]] = None,
        exclude: Optional[List[str]] = None,
        field_serializers: Optional[Dict[str, Union[Serializer[Any, Any], Callable[[Any], Any]]]] = None,
        nested: bool = True,
    ) -> Dict[str, Any]:
        if obj is None:
            return {}

        result: Dict[str, Any] = {}
        field_serializers = field_serializers or {}
        exclude = exclude or []

        if is_dataclass(obj):
            for field in dc_fields(obj):
                field_name = field.name
                if include and field_name not in include:
                    continue
                if field_name in exclude:
                    continue

                value = getattr(obj, field_name)

                if field.metadata and FieldMetadata.SERIALIZE_NAME in field.metadata:
                    output_name = field.metadata[FieldMetadata.SERIALIZE_NAME]
                else:
                    output_name = field_name

                if field.metadata and FieldMetadata.SKIP_SERIALIZE in field.metadata:
                    if field.metadata[FieldMetadata.SKIP_SERIALIZE]:
                        continue

                if field_name in field_serializers:
                    serializer = field_serializers[field_name]
                    if callable(serializer):
                        value = serializer(value)
                    elif isinstance(serializer, Serializer):
                        value = serializer.serialize(value)
                elif field.metadata and FieldMetadata.SERIALIZER in field.metadata:
                    serializer = field.metadata[FieldMetadata.SERIALIZER]
                    if callable(serializer):
                        value = serializer(value)
                    elif isinstance(serializer, Serializer):
                        value = serializer.serialize(value)
                else:
                    value = BaseSerializer._serialize_value(value, nested)

                result[output_name] = value
        else:
            for attr_name in dir(obj):
                if attr_name.startswith("_"):
                    continue
                if include and attr_name not in include:
                    continue
                if attr_name in exclude:
                    continue

                try:
                    attr_value = getattr(obj, attr_name)
                    if callable(attr_value):
                        continue

                    if attr_name in field_serializers:
                        serializer = field_serializers[attr_name]
                        if callable(serializer):
                            attr_value = serializer(attr_value)
                        elif isinstance(serializer, Serializer):
                            attr_value = serializer.serialize(attr_value)
                    else:
                        attr_value = BaseSerializer._serialize_value(attr_value, nested)

                    result[attr_name] = attr_value
                except Exception:
                    continue

        return result

    @staticmethod
    def _serialize_value(value: Any, nested: bool = True) -> Any:
        if value is None:
            return None
        if isinstance(value, (str, int, float, bool)):
            return value
        if isinstance(value, datetime):
            return value.isoformat()
        if isinstance(value, date):
            return value.isoformat()
        if isinstance(value, Enum):
            return value.value
        if isinstance(value, list):
            return [BaseSerializer._serialize_value(item, nested) for item in value]
        if isinstance(value, dict):
            return {k: BaseSerializer._serialize_value(v, nested) for k, v in value.items()}

        if nested and hasattr(value, "__dict__"):
            return BaseSerializer.to_dict(value, nested=nested)

        return str(value)

    @staticmethod
    def to_json(
        obj: T,
        include: Optional[List[str]] = None,
        exclude: Optional[List[str]] = None,
        field_serializers: Optional[Dict[str, Union[Serializer[Any, Any], Callable[[Any], Any]]]] = None,
        indent: Optional[int] = 2,
        nested: bool = True,
    ) -> str:
        dict_data = BaseSerializer.to_dict(
            obj,
            include=include,
            exclude=exclude,
            field_serializers=field_serializers,
            nested=nested,
        )
        return json.dumps(dict_data, indent=indent, ensure_ascii=False)

    @staticmethod
    def from_dict(
        data: Dict[str, Any],
        cls: Type[T],
        field_deserializers: Optional[
            Dict[str, Union[Serializer[Any, Any], Callable[[Any], Any]]]
        ] = None,
        validate: bool = False,
        strict: bool = False,
    ) -> T:
        if data is None:
            data = {}

        field_deserializers = field_deserializers or {}

        if is_dataclass(cls):
            init_kwargs: Dict[str, Any] = {}
            field_types = get_type_hints(cls)

            for field in dc_fields(cls):
                field_name = field.name

                if field.metadata and FieldMetadata.DESERIALIZE_NAME in field.metadata:
                    input_name = field.metadata[FieldMetadata.DESERIALIZE_NAME]
                else:
                    input_name = field_name

                if field.metadata and FieldMetadata.SKIP_DESERIALIZE in field.metadata:
                    if field.metadata[FieldMetadata.SKIP_DESERIALIZE]:
                        continue

                if input_name in data:
                    value = data[input_name]
                elif field.metadata and FieldMetadata.DEFAULT in field.metadata:
                    value = field.metadata[FieldMetadata.DEFAULT]
                elif field.default is not DCField.default_factory:
                    if callable(field.default):
                        continue
                    value = field.default
                else:
                    continue

                if field_name in field_deserializers:
                    deserializer = field_deserializers[field_name]
                    if callable(deserializer):
                        value = deserializer(value)
                    elif isinstance(deserializer, Serializer):
                        value = deserializer.deserialize(value)
                elif field.metadata and FieldMetadata.DESERIALIZER in field.metadata:
                    deserializer = field.metadata[FieldMetadata.DESERIALIZER]
                    if callable(deserializer):
                        value = deserializer(value)
                    elif isinstance(deserializer, Serializer):
                        value = deserializer.deserialize(value)

                expected_type = field_types.get(field_name)
                value = BaseSerializer._deserialize_value(value, expected_type)

                init_kwargs[field_name] = value

            instance = cls(**init_kwargs)

            if validate and hasattr(instance, "_validate_fields"):
                instance._validate_fields()

            return instance
        else:
            instance = cls()
            field_types = get_type_hints(cls)

            for attr_name, value in data.items():
                if hasattr(instance, attr_name):
                    if attr_name in field_deserializers:
                        deserializer = field_deserializers[attr_name]
                        if callable(deserializer):
                            value = deserializer(value)
                        elif isinstance(deserializer, Serializer):
                            value = deserializer.deserialize(value)

                    expected_type = field_types.get(attr_name)
                    value = BaseSerializer._deserialize_value(value, expected_type)

                    setattr(instance, attr_name, value)

            if validate and hasattr(instance, "_validate_fields"):
                instance._validate_fields()

            return instance

    @staticmethod
    def _deserialize_value(value: Any, expected_type: Any) -> Any:
        if value is None:
            return None

        if expected_type is None:
            return value

        origin = getattr(expected_type, "__origin__", None)

        if origin is list:
            args = getattr(expected_type, "__args__", [])
            item_type = args[0] if args else Any
            if isinstance(value, list):
                return [BaseSerializer._deserialize_value(item, item_type) for item in value]
            return value

        if origin is dict:
            args = getattr(expected_type, "__args__", [])
            value_type = args[1] if len(args) > 1 else Any
            if isinstance(value, dict):
                return {k: BaseSerializer._deserialize_value(v, value_type) for k, v in value.items()}
            return value

        if inspect.isclass(expected_type):
            if issubclass(expected_type, Enum):
                try:
                    return expected_type(value)
                except (ValueError, KeyError):
                    try:
                        return expected_type[value]
                    except (ValueError, KeyError):
                        return value

            if expected_type is datetime:
                if isinstance(value, datetime):
                    return value
                if isinstance(value, str):
                    try:
                        return datetime.fromisoformat(value)
                    except ValueError:
                        return value
                return value

            if expected_type is date:
                if isinstance(value, date):
                    return value
                if isinstance(value, str):
                    try:
                        return datetime.fromisoformat(value).date()
                    except ValueError:
                        return value
                return value

            if expected_type in (int, float, bool, str):
                try:
                    if expected_type is bool and isinstance(value, str):
                        lower_val = value.lower()
                        if lower_val in ("true", "yes", "1", "on"):
                            return True
                        if lower_val in ("false", "no", "0", "off"):
                            return False
                        return bool(value)
                    return expected_type(value)
                except (ValueError, TypeError):
                    return value

        return value

    @staticmethod
    def from_json(
        json_str: str,
        cls: Type[T],
        field_deserializers: Optional[
            Dict[str, Union[Serializer[Any, Any], Callable[[Any], Any]]]
        ] = None,
        validate: bool = False,
        strict: bool = False,
    ) -> T:
        data = json.loads(json_str)
        return BaseSerializer.from_dict(
            data,
            cls,
            field_deserializers=field_deserializers,
            validate=validate,
            strict=strict,
        )


class Serializable(Generic[T]):
    def to_dict(
        self: T,
        include: Optional[List[str]] = None,
        exclude: Optional[List[str]] = None,
        field_serializers: Optional[Dict[str, Union[Serializer[Any, Any], Callable[[Any], Any]]]] = None,
        nested: bool = True,
    ) -> Dict[str, Any]:
        return BaseSerializer.to_dict(
            self,
            include=include,
            exclude=exclude,
            field_serializers=field_serializers,
            nested=nested,
        )

    def to_json(
        self: T,
        include: Optional[List[str]] = None,
        exclude: Optional[List[str]] = None,
        field_serializers: Optional[Dict[str, Union[Serializer[Any, Any], Callable[[Any], Any]]]] = None,
        indent: Optional[int] = 2,
        nested: bool = True,
    ) -> str:
        return BaseSerializer.to_json(
            self,
            include=include,
            exclude=exclude,
            field_serializers=field_serializers,
            indent=indent,
            nested=nested,
        )

    @classmethod
    def from_dict(
        cls: Type[T],
        data: Dict[str, Any],
        field_deserializers: Optional[
            Dict[str, Union[Serializer[Any, Any], Callable[[Any], Any]]]
        ] = None,
        validate: bool = False,
        strict: bool = False,
    ) -> T:
        return BaseSerializer.from_dict(
            data,
            cls,
            field_deserializers=field_deserializers,
            validate=validate,
            strict=strict,
        )

    @classmethod
    def from_json(
        cls: Type[T],
        json_str: str,
        field_deserializers: Optional[
            Dict[str, Union[Serializer[Any, Any], Callable[[Any], Any]]]
        ] = None,
        validate: bool = False,
        strict: bool = False,
    ) -> T:
        return BaseSerializer.from_json(
            json_str,
            cls,
            field_deserializers=field_deserializers,
            validate=validate,
            strict=strict,
        )


class ValidatedSerializer(BaseSerializer):
    @staticmethod
    def validate_and_serialize(
        obj: T,
        field_validators: Optional[Dict[str, Validator[Any]]] = None,
        strict: bool = False,
        include: Optional[List[str]] = None,
        exclude: Optional[List[str]] = None,
        field_serializers: Optional[
            Dict[str, Union[Serializer[Any, Any], Callable[[Any], Any]]]] = None,
    ) -> Dict[str, Any]:
        if field_validators:
            errors: List[ValidationError[Any]] = []
            for field_name, validator in field_validators.items():
                if hasattr(obj, field_name):
                    value = getattr(obj, field_name)
                    result = validator.validate(value, field_name)
                    if not result.is_valid:
                        errors.extend(result.errors)

            if errors:
                if strict:
                    raise StrictModeError(errors)

        return BaseSerializer.to_dict(
            obj,
            include=include,
            exclude=exclude,
            field_serializers=field_serializers,
        )

    @staticmethod
    def deserialize_and_validate(
        data: Dict[str, Any],
        cls: Type[T],
        field_validators: Optional[Dict[str, Validator[Any]]] = None,
        strict: bool = False,
        field_deserializers: Optional[
            Dict[str, Union[Serializer[Any, Any], Callable[[Any], Any]]]] = None,
    ) -> T:
        instance = BaseSerializer.from_dict(
            data,
            cls,
            field_deserializers=field_deserializers,
        )

        if field_validators:
            errors: List[ValidationError[Any]] = []
            for field_name, validator in field_validators.items():
                if hasattr(instance, field_name):
                    value = getattr(instance, field_name)
                    result = validator.validate(value, field_name)
                    if not result.is_valid:
                        errors.extend(result.errors)

            if errors:
                if strict:
                    raise StrictModeError(errors)

        return instance


def field_metadata(
    serialize_name: Optional[str] = None,
    deserialize_name: Optional[str] = None,
    serializer: Optional[Union[Serializer[Any, Any], Callable[[Any], Any]]] = None,
    deserializer: Optional[Union[Serializer[Any, Any], Callable[[Any], Any]]] = None,
    validator: Optional[Validator[Any]] = None,
    skip_serialize: bool = False,
    skip_deserialize: bool = False,
    default: Any = None,
) -> Dict[str, Any]:
    metadata: Dict[str, Any] = {}
    if serialize_name:
        metadata[FieldMetadata.SERIALIZE_NAME] = serialize_name
    if deserialize_name:
        metadata[FieldMetadata.DESERIALIZE_NAME] = deserialize_name
    if serializer:
        metadata[FieldMetadata.SERIALIZER] = serializer
    if deserializer:
        metadata[FieldMetadata.DESERIALIZER] = deserializer
    if validator:
        metadata[FieldMetadata.VALIDATOR] = validator
    if skip_serialize:
        metadata[FieldMetadata.SKIP_SERIALIZE] = skip_serialize
    if skip_deserialize:
        metadata[FieldMetadata.SKIP_DESERIALIZE] = skip_deserialize
    if default is not None:
        metadata[FieldMetadata.DEFAULT] = default
    return metadata
