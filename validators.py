import re
from typing import Any, Callable, Dict, List, Optional, Tuple, Type, Union, Pattern
from dataclasses import dataclass, field
from enum import Enum
import ipaddress


@dataclass
class ValidationError:
    field: str
    message: str
    value: Any = None
    rule: str = ""
    
    def __str__(self) -> str:
        return f"[{self.field}] {self.message} (value: {self.value}, rule: {self.rule})"


@dataclass
class ValidationResult:
    is_valid: bool
    errors: List[ValidationError] = field(default_factory=list)
    data: Dict[str, Any] = field(default_factory=dict)
    
    def __bool__(self) -> bool:
        return self.is_valid
    
    def add_error(self, error: ValidationError) -> None:
        self.errors.append(error)
        self.is_valid = False
    
    def merge(self, other: "ValidationResult") -> "ValidationResult":
        self.errors.extend(other.errors)
        self.is_valid = self.is_valid and other.is_valid
        if other.data:
            self.data.update(other.data)
        return self


class StrictModeError(Exception):
    def __init__(self, errors: List[ValidationError]):
        self.errors = errors
        super().__init__(f"Validation failed with {len(errors)} errors: "
                        f"{', '.join(str(e) for e in errors)}")


class Validator:
    def __init__(self, strict: bool = False, error_message: Optional[str] = None):
        self.strict = strict
        self.error_message = error_message
    
    def validate(self, value: Any, field_name: str = "value") -> ValidationResult:
        raise NotImplementedError("Subclasses must implement validate method")
    
    def __call__(self, value: Any, field_name: str = "value") -> ValidationResult:
        return self.validate(value, field_name)


class TypeValidator(Validator):
    def __init__(self, expected_type: Type, strict: bool = False):
        super().__init__(strict)
        self.expected_type = expected_type
    
    def validate(self, value: Any, field_name: str = "value") -> ValidationResult:
        result = ValidationResult(is_valid=True)
        if not isinstance(value, self.expected_type):
            error = ValidationError(
                field=field_name,
                message=f"Expected type {self.expected_type.__name__}, got {type(value).__name__}",
                value=value,
                rule=f"type({self.expected_type.__name__})"
            )
            result.add_error(error)
            if self.strict:
                raise StrictModeError([error])
        return result


class StringValidator(Validator):
    def __init__(self, 
                 min_length: Optional[int] = None,
                 max_length: Optional[int] = None,
                 allow_empty: bool = True,
                 pattern: Optional[Union[str, Pattern]] = None,
                 strict: bool = False):
        super().__init__(strict)
        self.min_length = min_length
        self.max_length = max_length
        self.allow_empty = allow_empty
        self.pattern = re.compile(pattern) if isinstance(pattern, str) else pattern
    
    def validate(self, value: Any, field_name: str = "value") -> ValidationResult:
        result = ValidationResult(is_valid=True)
        
        if not isinstance(value, str):
            error = ValidationError(
                field=field_name,
                message=f"Expected string, got {type(value).__name__}",
                value=value,
                rule="type(str)"
            )
            result.add_error(error)
            if self.strict:
                raise StrictModeError([error])
            return result
        
        if not self.allow_empty and value.strip() == "":
            error = ValidationError(
                field=field_name,
                message="String cannot be empty",
                value=value,
                rule="not_empty"
            )
            result.add_error(error)
            if self.strict:
                raise StrictModeError([error])
        
        if self.min_length is not None and len(value) < self.min_length:
            error = ValidationError(
                field=field_name,
                message=f"String length must be at least {self.min_length}, got {len(value)}",
                value=value,
                rule=f"min_length({self.min_length})"
            )
            result.add_error(error)
            if self.strict:
                raise StrictModeError([error])
        
        if self.max_length is not None and len(value) > self.max_length:
            error = ValidationError(
                field=field_name,
                message=f"String length must be at most {self.max_length}, got {len(value)}",
                value=value,
                rule=f"max_length({self.max_length})"
            )
            result.add_error(error)
            if self.strict:
                raise StrictModeError([error])
        
        if self.pattern is not None and not self.pattern.match(value):
            error = ValidationError(
                field=field_name,
                message=f"String does not match pattern: {self.pattern.pattern}",
                value=value,
                rule=f"pattern({self.pattern.pattern})"
            )
            result.add_error(error)
            if self.strict:
                raise StrictModeError([error])
        
        return result


class NumberValidator(Validator):
    def __init__(self,
                 min_value: Optional[Union[int, float]] = None,
                 max_value: Optional[Union[int, float]] = None,
                 allow_negative: bool = True,
                 allow_zero: bool = True,
                 strict: bool = False):
        super().__init__(strict)
        self.min_value = min_value
        self.max_value = max_value
        self.allow_negative = allow_negative
        self.allow_zero = allow_zero
    
    def validate(self, value: Any, field_name: str = "value") -> ValidationResult:
        result = ValidationResult(is_valid=True)
        
        if not isinstance(value, (int, float)) or isinstance(value, bool):
            error = ValidationError(
                field=field_name,
                message=f"Expected number (int/float), got {type(value).__name__}",
                value=value,
                rule="type(number)"
            )
            result.add_error(error)
            if self.strict:
                raise StrictModeError([error])
            return result
        
        if not self.allow_negative and value < 0:
            error = ValidationError(
                field=field_name,
                message="Value cannot be negative",
                value=value,
                rule="positive"
            )
            result.add_error(error)
            if self.strict:
                raise StrictModeError([error])
        
        if not self.allow_zero and value == 0:
            error = ValidationError(
                field=field_name,
                message="Value cannot be zero",
                value=value,
                rule="non_zero"
            )
            result.add_error(error)
            if self.strict:
                raise StrictModeError([error])
        
        if self.min_value is not None and value < self.min_value:
            error = ValidationError(
                field=field_name,
                message=f"Value must be at least {self.min_value}, got {value}",
                value=value,
                rule=f"min({self.min_value})"
            )
            result.add_error(error)
            if self.strict:
                raise StrictModeError([error])
        
        if self.max_value is not None and value > self.max_value:
            error = ValidationError(
                field=field_name,
                message=f"Value must be at most {self.max_value}, got {value}",
                value=value,
                rule=f"max({self.max_value})"
            )
            result.add_error(error)
            if self.strict:
                raise StrictModeError([error])
        
        return result


class EmailValidator(StringValidator):
    EMAIL_PATTERN = re.compile(
        r'^[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}$'
    )
    
    def __init__(self, strict: bool = False):
        super().__init__(
            pattern=self.EMAIL_PATTERN,
            allow_empty=False,
            strict=strict
        )
    
    def validate(self, value: Any, field_name: str = "email") -> ValidationResult:
        result = super().validate(value, field_name)
        for error in result.errors:
            if error.rule.startswith("pattern"):
                error.message = "Invalid email format"
                error.rule = "email"
        return result


class PhoneValidator(StringValidator):
    PHONE_PATTERNS = [
        re.compile(r'^1[3-9]\d{9}$'),
        re.compile(r'^\+861[3-9]\d{9}$'),
        re.compile(r'^\d{3}-\d{8}$'),
        re.compile(r'^\d{4}-\d{7,8}$'),
    ]
    
    def __init__(self, strict: bool = False):
        super().__init__(allow_empty=False, strict=strict)
    
    def validate(self, value: Any, field_name: str = "phone") -> ValidationResult:
        result = super().validate(value, field_name)
        if not result.is_valid:
            return result
        
        value_str = str(value).strip().replace(" ", "").replace("-", "")
        if value_str.startswith("+86"):
            value_str = value_str[3:]
        elif value_str.startswith("86"):
            value_str = value_str[2:]
        
        if not re.match(r'^1[3-9]\d{9}$', value_str):
            error = ValidationError(
                field=field_name,
                message="Invalid phone number format",
                value=value,
                rule="phone"
            )
            result.add_error(error)
            if self.strict:
                raise StrictModeError([error])
        
        return result


class URLValidator(Validator):
    URL_PATTERN = re.compile(
        r'^(https?|ftp):\/\/'
        r'(?:(?:[A-Z0-9](?:[A-Z0-9-]{0,61}[A-Z0-9])?\.)+(?:[A-Z]{2,6}\.?|[A-Z0-9-]{2,}\.?)|'
        r'localhost|'
        r'\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})'
        r'(?::\d+)?'
        r'(?:\/?|[\/?]\S+)$',
        re.IGNORECASE
    )
    
    def __init__(self, strict: bool = False):
        super().__init__(strict)
    
    def validate(self, value: Any, field_name: str = "url") -> ValidationResult:
        result = ValidationResult(is_valid=True)
        
        if not isinstance(value, str):
            error = ValidationError(
                field=field_name,
                message=f"Expected string for URL, got {type(value).__name__}",
                value=value,
                rule="type(str)"
            )
            result.add_error(error)
            if self.strict:
                raise StrictModeError([error])
            return result
        
        if not self.URL_PATTERN.match(value):
            error = ValidationError(
                field=field_name,
                message="Invalid URL format",
                value=value,
                rule="url"
            )
            result.add_error(error)
            if self.strict:
                raise StrictModeError([error])
        
        return result


class IPValidator(Validator):
    def __init__(self, ip_version: Optional[int] = None, strict: bool = False):
        super().__init__(strict)
        self.ip_version = ip_version
    
    def validate(self, value: Any, field_name: str = "ip") -> ValidationResult:
        result = ValidationResult(is_valid=True)
        
        if not isinstance(value, str):
            error = ValidationError(
                field=field_name,
                message=f"Expected string for IP, got {type(value).__name__}",
                value=value,
                rule="type(str)"
            )
            result.add_error(error)
            if self.strict:
                raise StrictModeError([error])
            return result
        
        try:
            ip = ipaddress.ip_address(value)
            if self.ip_version is not None and ip.version != self.ip_version:
                error = ValidationError(
                    field=field_name,
                    message=f"Expected IPv{self.ip_version}, got IPv{ip.version}",
                    value=value,
                    rule=f"ipv{self.ip_version}"
                )
                result.add_error(error)
                if self.strict:
                    raise StrictModeError([error])
        except ValueError:
            error = ValidationError(
                field=field_name,
                message="Invalid IP address format",
                value=value,
                rule="ip"
            )
            result.add_error(error)
            if self.strict:
                raise StrictModeError([error])
        
        return result


class EnumValidator(Validator):
    def __init__(self, enum_class: Type[Enum], strict: bool = False):
        super().__init__(strict)
        self.enum_class = enum_class
        self.valid_values = [e.value for e in enum_class]
    
    def validate(self, value: Any, field_name: str = "value") -> ValidationResult:
        result = ValidationResult(is_valid=True)
        
        if isinstance(value, self.enum_class):
            return result
        
        if value not in self.valid_values:
            error = ValidationError(
                field=field_name,
                message=f"Value must be one of {self.valid_values}, got {value}",
                value=value,
                rule=f"enum({self.enum_class.__name__})"
            )
            result.add_error(error)
            if self.strict:
                raise StrictModeError([error])
        
        return result


class LengthValidator(Validator):
    def __init__(self,
                 min_length: Optional[int] = None,
                 max_length: Optional[int] = None,
                 exact_length: Optional[int] = None,
                 strict: bool = False):
        super().__init__(strict)
        self.min_length = min_length
        self.max_length = max_length
        self.exact_length = exact_length
    
    def validate(self, value: Any, field_name: str = "value") -> ValidationResult:
        result = ValidationResult(is_valid=True)
        
        try:
            length = len(value)
        except TypeError:
            error = ValidationError(
                field=field_name,
                message=f"Cannot get length of type {type(value).__name__}",
                value=value,
                rule="length"
            )
            result.add_error(error)
            if self.strict:
                raise StrictModeError([error])
            return result
        
        if self.exact_length is not None and length != self.exact_length:
            error = ValidationError(
                field=field_name,
                message=f"Length must be exactly {self.exact_length}, got {length}",
                value=value,
                rule=f"exact_length({self.exact_length})"
            )
            result.add_error(error)
            if self.strict:
                raise StrictModeError([error])
        
        if self.min_length is not None and length < self.min_length:
            error = ValidationError(
                field=field_name,
                message=f"Length must be at least {self.min_length}, got {length}",
                value=value,
                rule=f"min_length({self.min_length})"
            )
            result.add_error(error)
            if self.strict:
                raise StrictModeError([error])
        
        if self.max_length is not None and length > self.max_length:
            error = ValidationError(
                field=field_name,
                message=f"Length must be at most {self.max_length}, got {length}",
                value=value,
                rule=f"max_length({self.max_length})"
            )
            result.add_error(error)
            if self.strict:
                raise StrictModeError([error])
        
        return result


class RegexValidator(Validator):
    def __init__(self,
                 pattern: Union[str, Pattern],
                 flags: int = 0,
                 strict: bool = False):
        super().__init__(strict)
        self.pattern = re.compile(pattern, flags) if isinstance(pattern, str) else pattern
    
    def validate(self, value: Any, field_name: str = "value") -> ValidationResult:
        result = ValidationResult(is_valid=True)
        
        if not isinstance(value, str):
            error = ValidationError(
                field=field_name,
                message=f"Expected string for regex match, got {type(value).__name__}",
                value=value,
                rule="type(str)"
            )
            result.add_error(error)
            if self.strict:
                raise StrictModeError([error])
            return result
        
        if not self.pattern.match(value):
            error = ValidationError(
                field=field_name,
                message=f"Value does not match pattern: {self.pattern.pattern}",
                value=value,
                rule=f"regex({self.pattern.pattern})"
            )
            result.add_error(error)
            if self.strict:
                raise StrictModeError([error])
        
        return result


class ListValidator(Validator):
    def __init__(self,
                 item_validator: Optional[Validator] = None,
                 min_length: Optional[int] = None,
                 max_length: Optional[int] = None,
                 strict: bool = False):
        super().__init__(strict)
        self.item_validator = item_validator
        self.min_length = min_length
        self.max_length = max_length
    
    def validate(self, value: Any, field_name: str = "value") -> ValidationResult:
        result = ValidationResult(is_valid=True)
        
        if not isinstance(value, list):
            error = ValidationError(
                field=field_name,
                message=f"Expected list, got {type(value).__name__}",
                value=value,
                rule="type(list)"
            )
            result.add_error(error)
            if self.strict:
                raise StrictModeError([error])
            return result
        
        if self.min_length is not None and len(value) < self.min_length:
            error = ValidationError(
                field=field_name,
                message=f"List must have at least {self.min_length} items, got {len(value)}",
                value=value,
                rule=f"min_length({self.min_length})"
            )
            result.add_error(error)
            if self.strict:
                raise StrictModeError([error])
        
        if self.max_length is not None and len(value) > self.max_length:
            error = ValidationError(
                field=field_name,
                message=f"List must have at most {self.max_length} items, got {len(value)}",
                value=value,
                rule=f"max_length({self.max_length})"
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


class DictValidator(Validator):
    def __init__(self,
                 field_validators: Dict[str, Validator],
                 allow_extra: bool = True,
                 required_fields: Optional[List[str]] = None,
                 strict: bool = False):
        super().__init__(strict)
        self.field_validators = field_validators
        self.allow_extra = allow_extra
        self.required_fields = required_fields or list(field_validators.keys())
    
    def validate(self, value: Any, field_name: str = "value") -> ValidationResult:
        result = ValidationResult(is_valid=True)
        validated_data = {}
        
        if not isinstance(value, dict):
            error = ValidationError(
                field=field_name,
                message=f"Expected dict, got {type(value).__name__}",
                value=value,
                rule="type(dict)"
            )
            result.add_error(error)
            if self.strict:
                raise StrictModeError([error])
            return result
        
        for req_field in self.required_fields:
            if req_field not in value:
                error = ValidationError(
                    field=req_field,
                    message="Required field missing",
                    value=None,
                    rule="required"
                )
                result.add_error(error)
                if self.strict:
                    raise StrictModeError(result.errors)
        
        if not self.allow_extra:
            for key in value.keys():
                if key not in self.field_validators:
                    error = ValidationError(
                        field=key,
                        message="Unexpected field",
                        value=value.get(key),
                        rule="extra_field"
                    )
                    result.add_error(error)
                    if self.strict:
                        raise StrictModeError(result.errors)
        
        for field_name_val, validator in self.field_validators.items():
            if field_name_val in value:
                nested_field = f"{field_name}.{field_name_val}" if field_name != "value" else field_name_val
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
    def strip_whitespace(value: Any) -> Any:
        if isinstance(value, str):
            return value.strip()
        if isinstance(value, list):
            return [DataCleaner.strip_whitespace(item) for item in value]
        if isinstance(value, dict):
            return {k: DataCleaner.strip_whitespace(v) for k, v in value.items()}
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
    def apply_default(value: Any, default: Any) -> Any:
        if value is None or value == "" or (isinstance(value, str) and value.strip() == ""):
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
    def clean(data: Any, rules: Dict[str, List[Callable]]) -> Any:
        if isinstance(data, dict):
            result = {}
            for key, value in data.items():
                if key in rules:
                    for rule in rules[key]:
                        value = rule(value)
                result[key] = value
            return result
        return data
