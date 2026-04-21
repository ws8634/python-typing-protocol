import re
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import datetime, date
from enum import Enum
from typing import (
    Any,
    Callable,
    Dict,
    Generic,
    Iterable,
    Iterator,
    List,
    Optional,
    Pattern,
    Protocol,
    Sequence,
    Type,
    TypeVar,
    Union,
    cast,
    runtime_checkable,
)
import ipaddress


__all__ = [
    "ValidationError",
    "ValidationResult",
    "BaseValidationError",
    "StrictModeError",
    "FieldValidationError",
    "TypeValidationError",
    "ValueValidationError",
    "MissingFieldError",
    "ExtraFieldError",
    "ValidatorProtocol",
    "CleanerProtocol",
    "Validator",
    "ValidationResult",
    "TypeValidator",
    "StringValidator",
    "NumberValidator",
    "EmailValidator",
    "PhoneValidator",
    "URLValidator",
    "IPValidator",
    "EnumValidator",
    "LengthValidator",
    "RegexValidator",
    "ListValidator",
    "DictValidator",
    "DataCleaner",
]


T = TypeVar("T")
T_co = TypeVar("T_co", covariant=True)
T_contra = TypeVar("T_contra", contravariant=True)
K = TypeVar("K")
V = TypeVar("V")


@runtime_checkable
class ValidatorProtocol(Protocol[T_contra]):
    def validate(self, value: T_contra, field_name: str = "value") -> "ValidationResult": ...

    def __call__(self, value: T_contra, field_name: str = "value") -> "ValidationResult": ...


@runtime_checkable
class CleanerProtocol(Protocol[T_contra, T_co]):
    def __call__(self, value: T_contra) -> T_co: ...


class BaseValidationError(Exception, Generic[T]):
    def __init__(
        self,
        message: str,
        value: Optional[T] = None,
        field_name: str = "value",
        rule: str = "",
    ):
        self.message = message
        self.value = value
        self.field_name = field_name
        self.rule = rule
        super().__init__(self._format_message())

    def _format_message(self) -> str:
        parts = [f"[{self.field_name}] {self.message}"]
        if self.value is not None:
            parts.append(f"(value: {self.value!r})")
        if self.rule:
            parts.append(f"(rule: {self.rule})")
        return " ".join(parts)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "message": self.message,
            "value": self.value,
            "field_name": self.field_name,
            "rule": self.rule,
            "error_type": self.__class__.__name__,
        }

    @classmethod
    def from_validation_error(cls, error: "ValidationError") -> "BaseValidationError[T]":
        return cls(
            message=error.message,
            value=error.value,
            field_name=error.field,
            rule=error.rule,
        )


class FieldValidationError(BaseValidationError[T]):
    pass


class TypeValidationError(FieldValidationError[T]):
    def __init__(
        self,
        expected_type: Union[Type[Any], str],
        actual_type: Union[Type[Any], str],
        value: Optional[T] = None,
        field_name: str = "value",
    ):
        expected_name = expected_type if isinstance(expected_type, str) else expected_type.__name__
        actual_name = actual_type if isinstance(actual_type, str) else actual_type.__name__
        super().__init__(
            message=f"Expected type {expected_name}, got {actual_name}",
            value=value,
            field_name=field_name,
            rule=f"type({expected_name})",
        )
        self.expected_type = expected_type
        self.actual_type = actual_type


class ValueValidationError(FieldValidationError[T]):
    def __init__(
        self,
        message: str,
        value: Optional[T] = None,
        field_name: str = "value",
        rule: str = "",
    ):
        super().__init__(
            message=message,
            value=value,
            field_name=field_name,
            rule=rule,
        )


class MissingFieldError(FieldValidationError[None]):
    def __init__(self, field_name: str, rule: str = "required"):
        super().__init__(
            message="Required field missing",
            value=None,
            field_name=field_name,
            rule=rule,
        )


class ExtraFieldError(FieldValidationError[T]):
    def __init__(self, field_name: str, value: Optional[T] = None, rule: str = "extra_field"):
        super().__init__(
            message="Unexpected field",
            value=value,
            field_name=field_name,
            rule=rule,
        )


class StrictModeError(BaseValidationError[T]):
    def __init__(self, errors: Union[List["ValidationError"], List[BaseValidationError[Any]]]):
        self.errors: List[BaseValidationError[Any]] = []
        
        for err in errors:
            if isinstance(err, ValidationError):
                self.errors.append(BaseValidationError.from_validation_error(err))
            else:
                self.errors.append(err)
        
        error_messages = [str(e) for e in self.errors]
        super().__init__(
            message=f"Validation failed with {len(self.errors)} errors",
            value=None,
            field_name="strict_mode",
            rule="strict_validation",
        )
        self._error_messages = error_messages

    def to_dict(self) -> Dict[str, Any]:
        result = super().to_dict()
        result["errors"] = [e.to_dict() for e in self.errors]
        return result


@dataclass
class ValidationError(Generic[T]):
    field: str
    message: str
    value: Optional[T] = None
    rule: str = ""
    
    def __str__(self) -> str:
        return f"[{self.field}] {self.message} (value: {self.value}, rule: {self.rule})"
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "field": self.field,
            "message": self.message,
            "value": self.value,
            "rule": self.rule,
        }
    
    def to_base_error(self) -> BaseValidationError[T]:
        return BaseValidationError(
            message=self.message,
            value=self.value,
            field_name=self.field,
            rule=self.rule,
        )


@dataclass
class ValidationResult(Generic[T]):
    is_valid: bool
    errors: List[ValidationError[Any]] = field(default_factory=list)
    data: Dict[str, Any] = field(default_factory=dict)
    validated_value: Optional[T] = None
    
    def __bool__(self) -> bool:
        return self.is_valid
    
    def add_error(self, error: ValidationError[Any]) -> None:
        self.errors.append(error)
        self.is_valid = False
    
    def merge(self, other: "ValidationResult[Any]") -> "ValidationResult[T]":
        self.errors.extend(other.errors)
        self.is_valid = self.is_valid and other.is_valid
        if other.data:
            self.data.update(other.data)
        return self
    
    def to_exception(self) -> Optional[StrictModeError]:
        if self.is_valid:
            return None
        return StrictModeError(self.errors)
    
    def raise_if_invalid(self) -> None:
        if not self.is_valid:
            raise self.to_exception()
    
    def get_error_summary(self) -> Dict[str, List[ValidationError[Any]]]:
        summary: Dict[str, List[ValidationError[Any]]] = {}
        for error in self.errors:
            if error.field not in summary:
                summary[error.field] = []
            summary[error.field].append(error)
        return summary


class Validator(ABC, Generic[T_contra]):
    def __init__(self, strict: bool = False, error_message: Optional[str] = None):
        self.strict = strict
        self.error_message = error_message
    
    @abstractmethod
    def validate(self, value: T_contra, field_name: str = "value") -> ValidationResult[Any]: ...
    
    def __call__(self, value: T_contra, field_name: str = "value") -> ValidationResult[Any]:
        return self.validate(value, field_name)
    
    def _create_error(
        self,
        message: str,
        value: Any,
        field_name: str,
        rule: str,
    ) -> ValidationError[Any]:
        if self.error_message:
            message = self.error_message
        return ValidationError(
            field=field_name,
            message=message,
            value=value,
            rule=rule,
        )


class TypeValidator(Validator[T_contra], Generic[T_contra]):
    def __init__(self, expected_type: Type[T_contra], strict: bool = False):
        super().__init__(strict=strict)
        self.expected_type = expected_type
    
    def validate(self, value: Any, field_name: str = "value") -> ValidationResult[Any]:
        result = ValidationResult[Any](is_valid=True)
        
        if not isinstance(value, self.expected_type):
            error = self._create_error(
                message=f"Expected type {self.expected_type.__name__}, got {type(value).__name__}",
                value=value,
                field_name=field_name,
                rule=f"type({self.expected_type.__name__})",
            )
            result.add_error(error)
            
            if self.strict:
                raise StrictModeError([error])
        
        return result


class StringValidator(Validator[str]):
    def __init__(
        self,
        min_length: Optional[int] = None,
        max_length: Optional[int] = None,
        allow_empty: bool = True,
        pattern: Optional[Union[str, Pattern[str]]] = None,
        strict: bool = False,
    ):
        super().__init__(strict=strict)
        self.min_length = min_length
        self.max_length = max_length
        self.allow_empty = allow_empty
        self.pattern: Optional[Pattern[str]] = (
            re.compile(pattern) if isinstance(pattern, str) else pattern
        )
    
    def validate(self, value: Any, field_name: str = "value") -> ValidationResult[Any]:
        result = ValidationResult[Any](is_valid=True)
        
        if not isinstance(value, str):
            error = self._create_error(
                message=f"Expected string, got {type(value).__name__}",
                value=value,
                field_name=field_name,
                rule="type(str)",
            )
            result.add_error(error)
            if self.strict:
                raise StrictModeError([error])
            return result
        
        if not self.allow_empty and value.strip() == "":
            error = self._create_error(
                message="String cannot be empty",
                value=value,
                field_name=field_name,
                rule="not_empty",
            )
            result.add_error(error)
            if self.strict:
                raise StrictModeError([error])
        
        if self.min_length is not None and len(value) < self.min_length:
            error = self._create_error(
                message=f"String length must be at least {self.min_length}, got {len(value)}",
                value=value,
                field_name=field_name,
                rule=f"min_length({self.min_length})",
            )
            result.add_error(error)
            if self.strict:
                raise StrictModeError([error])
        
        if self.max_length is not None and len(value) > self.max_length:
            error = self._create_error(
                message=f"String length must be at most {self.max_length}, got {len(value)}",
                value=value,
                field_name=field_name,
                rule=f"max_length({self.max_length})",
            )
            result.add_error(error)
            if self.strict:
                raise StrictModeError([error])
        
        if self.pattern is not None and not self.pattern.match(value):
            error = self._create_error(
                message=f"String does not match pattern: {self.pattern.pattern}",
                value=value,
                field_name=field_name,
                rule=f"pattern({self.pattern.pattern})",
            )
            result.add_error(error)
            if self.strict:
                raise StrictModeError([error])
        
        return result


class NumberValidator(Validator[Union[int, float]]):
    def __init__(
        self,
        min_value: Optional[Union[int, float]] = None,
        max_value: Optional[Union[int, float]] = None,
        allow_negative: bool = True,
        allow_zero: bool = True,
        strict: bool = False,
    ):
        super().__init__(strict=strict)
        self.min_value = min_value
        self.max_value = max_value
        self.allow_negative = allow_negative
        self.allow_zero = allow_zero
    
    def validate(self, value: Any, field_name: str = "value") -> ValidationResult[Any]:
        result = ValidationResult[Any](is_valid=True)
        
        if not isinstance(value, (int, float)) or isinstance(value, bool):
            error = self._create_error(
                message=f"Expected number (int/float), got {type(value).__name__}",
                value=value,
                field_name=field_name,
                rule="type(number)",
            )
            result.add_error(error)
            if self.strict:
                raise StrictModeError([error])
            return result
        
        if not self.allow_negative and value < 0:
            error = self._create_error(
                message="Value cannot be negative",
                value=value,
                field_name=field_name,
                rule="positive",
            )
            result.add_error(error)
            if self.strict:
                raise StrictModeError([error])
        
        if not self.allow_zero and value == 0:
            error = self._create_error(
                message="Value cannot be zero",
                value=value,
                field_name=field_name,
                rule="non_zero",
            )
            result.add_error(error)
            if self.strict:
                raise StrictModeError([error])
        
        if self.min_value is not None and value < self.min_value:
            error = self._create_error(
                message=f"Value must be at least {self.min_value}, got {value}",
                value=value,
                field_name=field_name,
                rule=f"min({self.min_value})",
            )
            result.add_error(error)
            if self.strict:
                raise StrictModeError([error])
        
        if self.max_value is not None and value > self.max_value:
            error = self._create_error(
                message=f"Value must be at most {self.max_value}, got {value}",
                value=value,
                field_name=field_name,
                rule=f"max({self.max_value})",
            )
            result.add_error(error)
            if self.strict:
                raise StrictModeError([error])
        
        return result


class EmailValidator(StringValidator):
    EMAIL_PATTERN: Pattern[str] = re.compile(
        r"^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$"
    )
    
    def __init__(self, strict: bool = False):
        super().__init__(
            pattern=self.EMAIL_PATTERN,
            allow_empty=False,
            strict=strict,
        )
    
    def validate(self, value: Any, field_name: str = "email") -> ValidationResult[Any]:
        result = super().validate(value, field_name)
        for error in result.errors:
            if error.rule.startswith("pattern"):
                error.message = "Invalid email format"
                error.rule = "email"
        return result


class PhoneValidator(StringValidator):
    PHONE_PATTERNS: List[Pattern[str]] = [
        re.compile(r"^1[3-9]\d{9}$"),
        re.compile(r"^\+861[3-9]\d{9}$"),
        re.compile(r"^\d{3}-\d{8}$"),
        re.compile(r"^\d{4}-\d{7,8}$"),
    ]
    
    def __init__(self, strict: bool = False):
        super().__init__(allow_empty=False, strict=strict)
    
    def validate(self, value: Any, field_name: str = "phone") -> ValidationResult[Any]:
        result = super().validate(value, field_name)
        if not result.is_valid:
            return result
        
        value_str = str(value).strip()
        
        for pattern in self.PHONE_PATTERNS:
            if pattern.match(value_str):
                return result
        
        normalized = value_str.replace(" ", "").replace("-", "")
        if normalized.startswith("+86"):
            normalized = normalized[3:]
        elif normalized.startswith("86"):
            normalized = normalized[2:]
        
        if re.match(r"^1[3-9]\d{9}$", normalized):
            return result
        
        error = self._create_error(
            message="Invalid phone number format",
            value=value,
            field_name=field_name,
            rule="phone",
        )
        result.add_error(error)
        if self.strict:
            raise StrictModeError([error])
        
        return result


class URLValidator(Validator[str]):
    URL_PATTERN: Pattern[str] = re.compile(
        r"^(https?|ftp):\/\/"
        r"(?:(?:[A-Z0-9](?:[A-Z0-9-]{0,61}[A-Z0-9])?\.)+(?:[A-Z]{2,6}\.?|[A-Z0-9-]{2,}\.?)|"
        r"localhost|"
        r"\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})"
        r"(?::\d+)?"
        r"(?:\/?|[\/?]\S+)$",
        re.IGNORECASE,
    )
    
    def __init__(self, strict: bool = False):
        super().__init__(strict=strict)
    
    def validate(self, value: Any, field_name: str = "url") -> ValidationResult[Any]:
        result = ValidationResult[Any](is_valid=True)
        
        if not isinstance(value, str):
            error = self._create_error(
                message=f"Expected string for URL, got {type(value).__name__}",
                value=value,
                field_name=field_name,
                rule="type(str)",
            )
            result.add_error(error)
            if self.strict:
                raise StrictModeError([error])
            return result
        
        if not self.URL_PATTERN.match(value):
            error = self._create_error(
                message="Invalid URL format",
                value=value,
                field_name=field_name,
                rule="url",
            )
            result.add_error(error)
            if self.strict:
                raise StrictModeError([error])
        
        return result


class IPValidator(Validator[str]):
    def __init__(self, ip_version: Optional[int] = None, strict: bool = False):
        super().__init__(strict=strict)
        self.ip_version = ip_version
    
    def validate(self, value: Any, field_name: str = "ip") -> ValidationResult[Any]:
        result = ValidationResult[Any](is_valid=True)
        
        if not isinstance(value, str):
            error = self._create_error(
                message=f"Expected string for IP, got {type(value).__name__}",
                value=value,
                field_name=field_name,
                rule="type(str)",
            )
            result.add_error(error)
            if self.strict:
                raise StrictModeError([error])
            return result
        
        try:
            ip = ipaddress.ip_address(value)
            if self.ip_version is not None and ip.version != self.ip_version:
                error = self._create_error(
                    message=f"Expected IPv{self.ip_version}, got IPv{ip.version}",
                    value=value,
                    field_name=field_name,
                    rule=f"ipv{self.ip_version}",
                )
                result.add_error(error)
                if self.strict:
                    raise StrictModeError([error])
        except ValueError:
            error = self._create_error(
                message="Invalid IP address format",
                value=value,
                field_name=field_name,
                rule="ip",
            )
            result.add_error(error)
            if self.strict:
                raise StrictModeError([error])
        
        return result


class EnumValidator(Validator[Any]):
    def __init__(self, enum_class: Type[Enum], strict: bool = False):
        super().__init__(strict=strict)
        self.enum_class = enum_class
        self.valid_values: List[Any] = [e.value for e in enum_class]
    
    def validate(self, value: Any, field_name: str = "value") -> ValidationResult[Any]:
        result = ValidationResult[Any](is_valid=True)
        
        if isinstance(value, self.enum_class):
            return result
        
        if value not in self.valid_values:
            error = self._create_error(
                message=f"Value must be one of {self.valid_values}, got {value}",
                value=value,
                field_name=field_name,
                rule=f"enum({self.enum_class.__name__})",
            )
            result.add_error(error)
            if self.strict:
                raise StrictModeError([error])
        
        return result


class LengthValidator(Validator[Sequence[Any]]):
    def __init__(
        self,
        min_length: Optional[int] = None,
        max_length: Optional[int] = None,
        exact_length: Optional[int] = None,
        strict: bool = False,
    ):
        super().__init__(strict=strict)
        self.min_length = min_length
        self.max_length = max_length
        self.exact_length = exact_length
    
    def validate(self, value: Any, field_name: str = "value") -> ValidationResult[Any]:
        result = ValidationResult[Any](is_valid=True)
        
        try:
            length = len(value)
        except TypeError:
            error = self._create_error(
                message=f"Cannot get length of type {type(value).__name__}",
                value=value,
                field_name=field_name,
                rule="length",
            )
            result.add_error(error)
            if self.strict:
                raise StrictModeError([error])
            return result
        
        if self.exact_length is not None and length != self.exact_length:
            error = self._create_error(
                message=f"Length must be exactly {self.exact_length}, got {length}",
                value=value,
                field_name=field_name,
                rule=f"exact_length({self.exact_length})",
            )
            result.add_error(error)
            if self.strict:
                raise StrictModeError([error])
        
        if self.min_length is not None and length < self.min_length:
            error = self._create_error(
                message=f"Length must be at least {self.min_length}, got {length}",
                value=value,
                field_name=field_name,
                rule=f"min_length({self.min_length})",
            )
            result.add_error(error)
            if self.strict:
                raise StrictModeError([error])
        
        if self.max_length is not None and length > self.max_length:
            error = self._create_error(
                message=f"Length must be at most {self.max_length}, got {length}",
                value=value,
                field_name=field_name,
                rule=f"max_length({self.max_length})",
            )
            result.add_error(error)
            if self.strict:
                raise StrictModeError([error])
        
        return result


class RegexValidator(Validator[str]):
    def __init__(
        self,
        pattern: Union[str, Pattern[str]],
        flags: int = 0,
        strict: bool = False,
    ):
        super().__init__(strict=strict)
        self.pattern: Pattern[str] = (
            re.compile(pattern, flags) if isinstance(pattern, str) else pattern
        )
    
    def validate(self, value: Any, field_name: str = "value") -> ValidationResult[Any]:
        result = ValidationResult[Any](is_valid=True)
        
        if not isinstance(value, str):
            error = self._create_error(
                message=f"Expected string for regex match, got {type(value).__name__}",
                value=value,
                field_name=field_name,
                rule="type(str)",
            )
            result.add_error(error)
            if self.strict:
                raise StrictModeError([error])
            return result
        
        if not self.pattern.match(value):
            error = self._create_error(
                message=f"Value does not match pattern: {self.pattern.pattern}",
                value=value,
                field_name=field_name,
                rule=f"regex({self.pattern.pattern})",
            )
            result.add_error(error)
            if self.strict:
                raise StrictModeError([error])
        
        return result


class ListValidator(Validator[List[T]], Generic[T]):
    def __init__(
        self,
        item_validator: Optional[Validator[T]] = None,
        min_length: Optional[int] = None,
        max_length: Optional[int] = None,
        strict: bool = False,
    ):
        super().__init__(strict=strict)
        self.item_validator = item_validator
        self.min_length = min_length
        self.max_length = max_length
    
    def validate(self, value: Any, field_name: str = "value") -> ValidationResult[Any]:
        result = ValidationResult[Any](is_valid=True)
        
        if not isinstance(value, list):
            error = self._create_error(
                message=f"Expected list, got {type(value).__name__}",
                value=value,
                field_name=field_name,
                rule="type(list)",
            )
            result.add_error(error)
            if self.strict:
                raise StrictModeError([error])
            return result
        
        if self.min_length is not None and len(value) < self.min_length:
            error = self._create_error(
                message=f"List must have at least {self.min_length} items, got {len(value)}",
                value=value,
                field_name=field_name,
                rule=f"min_length({self.min_length})",
            )
            result.add_error(error)
            if self.strict:
                raise StrictModeError([error])
        
        if self.max_length is not None and len(value) > self.max_length:
            error = self._create_error(
                message=f"List must have at most {self.max_length} items, got {len(value)}",
                value=value,
                field_name=field_name,
                rule=f"max_length({self.max_length})",
            )
            result.add_error(error)
            if self.strict:
                raise StrictModeError([error])
        
        if self.item_validator:
            for index, item in enumerate(value):
                item_field = f"{field_name}[{index}]"
                item_result = self.item_validator.validate(item, item_field)
                if not item_result.is_valid:
                    result.merge(item_result)
                    if self.strict:
                        raise StrictModeError(result.errors)
        
        return result


class DictValidator(Validator[Dict[K, V]], Generic[K, V]):
    def __init__(
        self,
        field_validators: Dict[str, Validator[Any]],
        allow_extra: bool = True,
        required_fields: Optional[List[str]] = None,
        strict: bool = False,
    ):
        super().__init__(strict=strict)
        self.field_validators = field_validators
        self.allow_extra = allow_extra
        self.required_fields = required_fields or list(field_validators.keys())
    
    def validate(self, value: Any, field_name: str = "value") -> ValidationResult[Any]:
        result = ValidationResult[Any](is_valid=True)
        validated_data: Dict[str, Any] = {}
        
        if not isinstance(value, dict):
            error = self._create_error(
                message=f"Expected dict, got {type(value).__name__}",
                value=value,
                field_name=field_name,
                rule="type(dict)",
            )
            result.add_error(error)
            if self.strict:
                raise StrictModeError([error])
            return result
        
        for req_field in self.required_fields:
            if req_field not in value:
                error = self._create_error(
                    message="Required field missing",
                    value=None,
                    field_name=req_field,
                    rule="required",
                )
                result.add_error(error)
                if self.strict:
                    raise StrictModeError(result.errors)
        
        if not self.allow_extra:
            for key in value.keys():
                if key not in self.field_validators:
                    error = self._create_error(
                        message="Unexpected field",
                        value=value.get(key),
                        field_name=cast(str, key),
                        rule="extra_field",
                    )
                    result.add_error(error)
                    if self.strict:
                        raise StrictModeError(result.errors)
        
        for field_name_val, validator in self.field_validators.items():
            if field_name_val in value:
                nested_field = (
                    f"{field_name}.{field_name_val}"
                    if field_name != "value"
                    else field_name_val
                )
                field_result = validator.validate(value[field_name_val], nested_field)
                if field_result.is_valid:
                    validated_data[field_name_val] = value[field_name_val]
                result.merge(field_result)
                if self.strict and not result.is_valid:
                    raise StrictModeError(result.errors)
        
        result.data = validated_data
        return result


class DataCleaner:
    @staticmethod
    def strip_whitespace(value: T) -> T:
        if isinstance(value, str):
            return cast(T, value.strip())
        if isinstance(value, list):
            return cast(T, [DataCleaner.strip_whitespace(item) for item in value])
        if isinstance(value, dict):
            return cast(
                T,
                {k: DataCleaner.strip_whitespace(v) for k, v in value.items()},
            )
        return value
    
    @staticmethod
    def to_int(value: Any, default: Optional[int] = None) -> Optional[int]:
        if isinstance(value, int):
            return value
        if isinstance(value, str):
            try:
                return int(value.strip())
            except (ValueError, TypeError):
                return default
        return default
    
    @staticmethod
    def to_float(value: Any, default: Optional[float] = None) -> Optional[float]:
        if isinstance(value, float):
            return value
        if isinstance(value, int):
            return float(value)
        if isinstance(value, str):
            try:
                return float(value.strip())
            except (ValueError, TypeError):
                return default
        return default
    
    @staticmethod
    def to_bool(value: Any, default: Optional[bool] = None) -> Optional[bool]:
        if isinstance(value, bool):
            return value
        if isinstance(value, str):
            lower_val = value.strip().lower()
            if lower_val in ("true", "yes", "1", "on"):
                return True
            if lower_val in ("false", "no", "0", "off"):
                return False
            return default
        if isinstance(value, (int, float)):
            return bool(value)
        return default
    
    @staticmethod
    def apply_default(value: Any, default: T) -> Union[Any, T]:
        if (
            value is None
            or value == ""
            or (isinstance(value, str) and value.strip() == "")
        ):
            return default
        return value
    
    @staticmethod
    def mask_email(email: str) -> str:
        if not isinstance(email, str) or "@" not in email:
            return email
        local, domain = email.split("@", 1)
        if len(local) <= 2:
            masked_local = local[0] + "*" * (len(local) - 1)
        else:
            masked_local = local[0] + "*" * (len(local) - 2) + local[-1]
        return f"{masked_local}@{domain}"
    
    @staticmethod
    def mask_phone(phone: str) -> str:
        if not isinstance(phone, str):
            phone = str(phone)
        digits = "".join([c for c in phone if c.isdigit()])
        if len(digits) == 11:
            return f"{digits[:3]}****{digits[-4:]}"
        if len(digits) > 4:
            return f"{'*' * (len(digits) - 4)}{digits[-4:]}"
        return phone
    
    @staticmethod
    def mask_id_card(id_card: str) -> str:
        if not isinstance(id_card, str):
            id_card = str(id_card)
        if len(id_card) == 18:
            return f"{id_card[:6]}********{id_card[-4:]}"
        if len(id_card) > 6:
            return f"{id_card[:3]}{'*' * (len(id_card) - 7)}{id_card[-4:]}"
        return id_card
    
    @staticmethod
    def clean(
        data: Dict[str, Any], rules: Dict[str, List[CleanerProtocol[Any, Any]]]
    ) -> Dict[str, Any]:
        result: Dict[str, Any] = {}
        for key, value in data.items():
            if key in rules:
                for rule in rules[key]:
                    value = rule(value)
            result[key] = value
        return result
