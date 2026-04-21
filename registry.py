import threading
from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum
from typing import (
    Any,
    Callable,
    Dict,
    Generic,
    Iterator,
    List,
    Optional,
    Protocol,
    Type,
    TypeVar,
    Union,
    cast,
    runtime_checkable,
)

from validators import (
    Validator,
    ValidatorProtocol,
    ValidationResult,
    ValidationError,
    StrictModeError,
    TypeValidator,
    StringValidator,
    NumberValidator,
    EmailValidator,
    PhoneValidator,
    URLValidator,
    IPValidator,
    EnumValidator,
    LengthValidator,
    RegexValidator,
    ListValidator,
    DictValidator,
)


__all__ = [
    "ValidatorRegistry",
    "registry",
    "register_validator",
    "unregister_validator",
    "get_validator",
    "list_validators",
    "ValidatorFactory",
    "RegistryError",
    "ValidatorNotFoundError",
    "ValidatorAlreadyRegisteredError",
]


T = TypeVar("T")


class RegistryError(Exception, Generic[T]):
    def __init__(
        self,
        message: str,
        validator_name: Optional[str] = None,
        value: Optional[T] = None,
    ):
        self.message = message
        self.validator_name = validator_name
        self.value = value
        super().__init__(message)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "message": self.message,
            "validator_name": self.validator_name,
            "value": self.value,
            "error_type": self.__class__.__name__,
        }


class ValidatorNotFoundError(RegistryError[T]):
    def __init__(self, validator_name: str, message: Optional[str] = None):
        if message is None:
            message = f"Validator '{validator_name}' not found in registry"
        super().__init__(message=message, validator_name=validator_name)


class ValidatorAlreadyRegisteredError(RegistryError[T]):
    def __init__(self, validator_name: str, message: Optional[str] = None):
        if message is None:
            message = f"Validator '{validator_name}' is already registered"
        super().__init__(message=message, validator_name=validator_name)


@dataclass
class ValidatorRegistration(Generic[T]):
    name: str
    validator: Union[Type[Validator[T]], Validator[T], Callable[..., Validator[T]]]
    description: str = ""
    category: str = "custom"
    version: str = "1.0.0"
    tags: List[str] = field(default_factory=list)
    metadata: Dict[str, Any] = field(default_factory=dict)
    registered_at: datetime = field(default_factory=datetime.now)
    is_factory: bool = False

    def create(self, *args: Any, **kwargs: Any) -> Validator[T]:
        if self.is_factory:
            if callable(self.validator):
                return self.validator(*args, **kwargs)
            raise TypeError(f"Factory validator '{self.name}' is not callable")
        
        if isinstance(self.validator, type) and issubclass(self.validator, Validator):
            return self.validator(*args, **kwargs)
        
        if isinstance(self.validator, Validator):
            if args or kwargs:
                import copy
                return copy.copy(self.validator)
            return self.validator
        
        raise TypeError(f"Invalid validator type for '{self.name}'")


@runtime_checkable
class ValidatorFactoryProtocol(Protocol[T]):
    def __call__(self, *args: Any, **kwargs: Any) -> Validator[T]: ...


class ValidatorFactory(Generic[T]):
    def __init__(
        self,
        factory: Union[Type[Validator[T]], ValidatorFactoryProtocol[T]],
        default_kwargs: Optional[Dict[str, Any]] = None,
    ):
        self.factory = factory
        self.default_kwargs = default_kwargs or {}

    def __call__(self, *args: Any, **kwargs: Any) -> Validator[T]:
        merged_kwargs = {**self.default_kwargs, **kwargs}
        if isinstance(self.factory, type) and issubclass(self.factory, Validator):
            return self.factory(*args, **merged_kwargs)
        return self.factory(*args, **merged_kwargs)


class ValidatorRegistry:
    def __init__(self, auto_register_builtin: bool = True):
        self._lock = threading.RLock()
        self._validators: Dict[str, ValidatorRegistration[Any]] = {}
        
        if auto_register_builtin:
            self._register_builtin_validators()

    def _register_builtin_validators(self) -> None:
        builtins: List[Dict[str, Any]] = [
            {
                "name": "type",
                "validator": TypeValidator,
                "description": "Type validation validator",
                "category": "basic",
                "tags": ["type", "basic"],
            },
            {
                "name": "string",
                "validator": StringValidator,
                "description": "String validation with length and pattern",
                "category": "basic",
                "tags": ["string", "length", "pattern", "basic"],
            },
            {
                "name": "number",
                "validator": NumberValidator,
                "description": "Number validation with range",
                "category": "basic",
                "tags": ["number", "range", "basic"],
            },
            {
                "name": "email",
                "validator": EmailValidator,
                "description": "Email format validation",
                "category": "format",
                "tags": ["email", "format"],
            },
            {
                "name": "phone",
                "validator": PhoneValidator,
                "description": "Phone number format validation",
                "category": "format",
                "tags": ["phone", "format"],
            },
            {
                "name": "url",
                "validator": URLValidator,
                "description": "URL format validation",
                "category": "format",
                "tags": ["url", "format"],
            },
            {
                "name": "ip",
                "validator": IPValidator,
                "description": "IP address validation (IPv4/IPv6)",
                "category": "format",
                "tags": ["ip", "ipv4", "ipv6", "format"],
            },
            {
                "name": "enum",
                "validator": EnumValidator,
                "description": "Enum value validation",
                "category": "basic",
                "tags": ["enum", "basic"],
            },
            {
                "name": "length",
                "validator": LengthValidator,
                "description": "Length validation for sequences",
                "category": "basic",
                "tags": ["length", "sequence", "basic"],
            },
            {
                "name": "regex",
                "validator": RegexValidator,
                "description": "Regex pattern validation",
                "category": "format",
                "tags": ["regex", "pattern", "format"],
            },
            {
                "name": "list",
                "validator": ListValidator,
                "description": "List validation with item validator",
                "category": "collection",
                "tags": ["list", "collection", "nested"],
            },
            {
                "name": "dict",
                "validator": DictValidator,
                "description": "Dict validation with field validators",
                "category": "collection",
                "tags": ["dict", "collection", "nested", "object"],
            },
        ]

        for config in builtins:
            self._validators[config["name"]] = ValidatorRegistration(
                name=config["name"],
                validator=config["validator"],
                description=config["description"],
                category=config["category"],
                tags=config["tags"],
                is_factory=True,
            )

    def register(
        self,
        name: str,
        validator: Union[Type[Validator[T]], Validator[T], ValidatorFactory[T], Callable[..., Validator[T]]],
        description: str = "",
        category: str = "custom",
        version: str = "1.0.0",
        tags: Optional[List[str]] = None,
        metadata: Optional[Dict[str, Any]] = None,
        overwrite: bool = False,
    ) -> ValidatorRegistration[T]:
        with self._lock:
            if name in self._validators and not overwrite:
                raise ValidatorAlreadyRegisteredError(name)
            
            is_factory = (
                isinstance(validator, ValidatorFactory)
                or (isinstance(validator, type) and issubclass(validator, Validator))
                or callable(validator)
            )
            
            if isinstance(validator, ValidatorFactory):
                actual_validator = validator
                is_factory = True
            else:
                actual_validator = validator

            registration = ValidatorRegistration(
                name=name,
                validator=actual_validator,
                description=description,
                category=category,
                version=version,
                tags=tags or [],
                metadata=metadata or {},
                is_factory=is_factory,
            )
            
            self._validators[name] = registration
            return registration

    def unregister(self, name: str) -> bool:
        with self._lock:
            if name in self._validators:
                del self._validators[name]
                return True
            return False

    def get(self, name: str) -> ValidatorRegistration[Any]:
        with self._lock:
            if name not in self._validators:
                raise ValidatorNotFoundError(name)
            return self._validators[name]

    def create(
        self,
        name: str,
        *args: Any,
        **kwargs: Any,
    ) -> Validator[Any]:
        registration = self.get(name)
        return registration.create(*args, **kwargs)

    def validate(
        self,
        name: str,
        value: Any,
        field_name: str = "value",
        *args: Any,
        **kwargs: Any,
    ) -> ValidationResult:
        validator = self.create(name, *args, **kwargs)
        return validator.validate(value, field_name)

    def list_names(self) -> List[str]:
        with self._lock:
            return list(self._validators.keys())

    def list_by_category(self, category: str) -> List[str]:
        with self._lock:
            return [
                name
                for name, reg in self._validators.items()
                if reg.category == category
            ]

    def list_by_tag(self, tag: str) -> List[str]:
        with self._lock:
            return [
                name
                for name, reg in self._validators.items()
                if tag in reg.tags
            ]

    def get_all(self) -> Dict[str, ValidatorRegistration[Any]]:
        with self._lock:
            return {k: v for k, v in self._validators.items()}

    def categories(self) -> List[str]:
        with self._lock:
            return sorted({reg.category for reg in self._validators.values()})

    def tags(self) -> List[str]:
        with self._lock:
            all_tags: set[str] = set()
            for reg in self._validators.values():
                all_tags.update(reg.tags)
            return sorted(all_tags)

    def exists(self, name: str) -> bool:
        with self._lock:
            return name in self._validators

    def __contains__(self, name: str) -> bool:
        return self.exists(name)

    def __getitem__(self, name: str) -> ValidatorRegistration[Any]:
        return self.get(name)

    def __iter__(self) -> Iterator[str]:
        return iter(self.list_names())

    def __len__(self) -> int:
        with self._lock:
            return len(self._validators)

    def clear(self, include_builtin: bool = False) -> None:
        with self._lock:
            if include_builtin:
                self._validators.clear()
            else:
                self._validators = {
                    k: v
                    for k, v in self._validators.items()
                    if v.category != "custom"
                }


registry = ValidatorRegistry(auto_register_builtin=True)


def register_validator(
    name: str,
    description: str = "",
    category: str = "custom",
    version: str = "1.0.0",
    tags: Optional[List[str]] = None,
    metadata: Optional[Dict[str, Any]] = None,
    overwrite: bool = False,
) -> Callable[
    [Union[Type[Validator[T]], Validator[T], ValidatorFactory[T]]],
    Union[Type[Validator[T]], Validator[T], ValidatorFactory[T]],
]:
    def decorator(
        validator: Union[Type[Validator[T]], Validator[T], ValidatorFactory[T]],
    ) -> Union[Type[Validator[T]], Validator[T], ValidatorFactory[T]]:
        registry.register(
            name=name,
            validator=validator,
            description=description,
            category=category,
            version=version,
            tags=tags,
            metadata=metadata,
            overwrite=overwrite,
        )
        return validator

    return decorator


def unregister_validator(name: str) -> bool:
    return registry.unregister(name)


def get_validator(name: str) -> ValidatorRegistration[Any]:
    return registry.get(name)


def list_validators(
    category: Optional[str] = None,
    tag: Optional[str] = None,
) -> List[str]:
    if category:
        return registry.list_by_category(category)
    if tag:
        return registry.list_by_tag(tag)
    return registry.list_names()
