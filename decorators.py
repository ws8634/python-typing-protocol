import inspect
from functools import wraps
from typing import Any, Callable, Dict, List, Optional, Tuple, Type, Union
from dataclasses import is_dataclass, fields, Field as DCField

from validators import (
    Validator, ValidationResult, ValidationError, StrictModeError,
    TypeValidator, StringValidator, NumberValidator,
    EmailValidator, PhoneValidator, URLValidator, IPValidator,
    EnumValidator, LengthValidator, RegexValidator,
    ListValidator, DictValidator, DataCleaner
)


class ValidateParams:
    def __init__(self,
                 param_validators: Dict[str, Validator],
                 strict: bool = False,
                 return_errors: bool = False):
        self.param_validators = param_validators
        self.strict = strict
        self.return_errors = return_errors
    
    def __call__(self, func: Callable) -> Callable:
        @wraps(func)
        def wrapper(*args, **kwargs):
            sig = inspect.signature(func)
            bound_args = sig.bind(*args, **kwargs)
            bound_args.apply_defaults()
            
            validation_results: Dict[str, ValidationResult] = {}
            all_errors: List[ValidationError] = []
            
            for param_name, validator in self.param_validators.items():
                if param_name in bound_args.arguments:
                    value = bound_args.arguments[param_name]
                    result = validator.validate(value, param_name)
                    validation_results[param_name] = result
                    
                    if not result.is_valid:
                        all_errors.extend(result.errors)
            
            if all_errors:
                if self.strict:
                    raise StrictModeError(all_errors)
                
                if self.return_errors:
                    return None, all_errors
                
                return None
            
            return func(*args, **kwargs)
        
        return wrapper


class validate_params:
    def __init__(self,
                 param_validators: Dict[str, Validator],
                 strict: bool = False,
                 return_errors: bool = False):
        self.param_validators = param_validators
        self.strict = strict
        self.return_errors = return_errors
    
    def __call__(self, func: Callable) -> Callable:
        @wraps(func)
        def wrapper(*args, **kwargs):
            sig = inspect.signature(func)
            bound_args = sig.bind(*args, **kwargs)
            bound_args.apply_defaults()
            
            all_errors: List[ValidationError] = []
            
            for param_name, validator in self.param_validators.items():
                if param_name in bound_args.arguments:
                    value = bound_args.arguments[param_name]
                    result = validator.validate(value, param_name)
                    
                    if not result.is_valid:
                        all_errors.extend(result.errors)
            
            if all_errors:
                if self.strict:
                    raise StrictModeError(all_errors)
                
                if self.return_errors:
                    return None, all_errors
                
                return None
            
            return func(*args, **kwargs)
        
        return wrapper


class AutoValidate:
    def __init__(self,
                 field_validators: Optional[Dict[str, Validator]] = None,
                 strict: bool = False,
                 validate_on_init: bool = True,
                 validate_on_setattr: bool = True):
        self.field_validators = field_validators or {}
        self.strict = strict
        self.validate_on_init = validate_on_init
        self.validate_on_setattr = validate_on_setattr
    
    def __call__(self, cls: Type) -> Type:
        original_init = cls.__init__
        original_setattr = cls.__setattr__
        
        @wraps(original_init)
        def new_init(self, *args, **kwargs):
            original_init(self, *args, **kwargs)
            if self.validate_on_init:
                self._validate_fields()
        
        def new_setattr(self, name: str, value: Any) -> None:
            if self.validate_on_setattr and name in self.field_validators:
                validator = self.field_validators[name]
                result = validator.validate(value, name)
                if not result.is_valid:
                    if self.strict:
                        raise StrictModeError(result.errors)
                    if not hasattr(self, '_validation_errors'):
                        self._validation_errors: Dict[str, List[ValidationError]] = {}
                    self._validation_errors[name] = result.errors
            
            object.__setattr__(self, name, value)
        
        def _validate_fields(self) -> ValidationResult:
            result = ValidationResult(is_valid=True)
            self._validation_errors: Dict[str, List[ValidationError]] = {}
            
            for field_name, validator in self.field_validators.items():
                if hasattr(self, field_name):
                    value = getattr(self, field_name)
                    field_result = validator.validate(value, field_name)
                    if not field_result.is_valid:
                        result.merge(field_result)
                        self._validation_errors[field_name] = field_result.errors
            
            if self.strict and not result.is_valid:
                raise StrictModeError(result.errors)
            
            return result
        
        def get_validation_errors(self) -> Dict[str, List[ValidationError]]:
            return getattr(self, '_validation_errors', {})
        
        def is_valid(self) -> bool:
            errors = self.get_validation_errors()
            return not any(errors.values())
        
        cls.__init__ = new_init
        cls.__setattr__ = new_setattr
        cls._validate_fields = _validate_fields
        cls.get_validation_errors = get_validation_errors
        cls.is_valid = is_valid
        cls.field_validators = self.field_validators
        cls.strict = self.strict
        cls.validate_on_init = self.validate_on_init
        cls.validate_on_setattr = self.validate_on_setattr
        
        return cls


class auto_validate:
    def __init__(self,
                 field_validators: Optional[Dict[str, Validator]] = None,
                 strict: bool = False,
                 validate_on_init: bool = True,
                 validate_on_setattr: bool = True):
        self.field_validators = field_validators or {}
        self.strict = strict
        self.validate_on_init = validate_on_init
        self.validate_on_setattr = validate_on_setattr
    
    def __call__(self, cls: Type) -> Type:
        original_init = cls.__init__
        original_setattr = cls.__setattr__
        
        @wraps(original_init)
        def new_init(self, *args, **kwargs):
            original_init(self, *args, **kwargs)
            if self.validate_on_init:
                self._validate_fields()
        
        def new_setattr(self, name: str, value: Any) -> None:
            if self.validate_on_setattr and name in self.field_validators:
                validator = self.field_validators[name]
                result = validator.validate(value, name)
                if not result.is_valid:
                    if self.strict:
                        raise StrictModeError(result.errors)
                    if not hasattr(self, '_validation_errors'):
                        self._validation_errors: Dict[str, List[ValidationError]] = {}
                    self._validation_errors[name] = result.errors
            
            object.__setattr__(self, name, value)
        
        def _validate_fields(self) -> ValidationResult:
            result = ValidationResult(is_valid=True)
            self._validation_errors: Dict[str, List[ValidationError]] = {}
            
            for field_name, validator in self.field_validators.items():
                if hasattr(self, field_name):
                    value = getattr(self, field_name)
                    field_result = validator.validate(value, field_name)
                    if not field_result.is_valid:
                        result.merge(field_result)
                        self._validation_errors[field_name] = field_result.errors
            
            if self.strict and not result.is_valid:
                raise StrictModeError(result.errors)
            
            return result
        
        def get_validation_errors(self) -> Dict[str, List[ValidationError]]:
            return getattr(self, '_validation_errors', {})
        
        def is_valid(self) -> bool:
            errors = self.get_validation_errors()
            return not any(errors.values())
        
        cls.__init__ = new_init
        cls.__setattr__ = new_setattr
        cls._validate_fields = _validate_fields
        cls.get_validation_errors = get_validation_errors
        cls.is_valid = is_valid
        cls.field_validators = self.field_validators
        cls.strict = self.strict
        cls.validate_on_init = self.validate_on_init
        cls.validate_on_setattr = self.validate_on_setattr
        
        return cls


class ValidateMethod:
    def __init__(self,
                 param_validators: Dict[str, Validator],
                 strict: bool = False):
        self.param_validators = param_validators
        self.strict = strict
    
    def __call__(self, method: Callable) -> Callable:
        @wraps(method)
        def wrapper(instance, *args, **kwargs):
            sig = inspect.signature(method)
            bound_args = sig.bind(instance, *args, **kwargs)
            bound_args.apply_defaults()
            
            all_errors: List[ValidationError] = []
            
            for param_name, validator in self.param_validators.items():
                if param_name in bound_args.arguments:
                    value = bound_args.arguments[param_name]
                    result = validator.validate(value, param_name)
                    
                    if not result.is_valid:
                        all_errors.extend(result.errors)
            
            if all_errors:
                if self.strict:
                    raise StrictModeError(all_errors)
            
            return method(instance, *args, **kwargs)
        
        return wrapper


class validate_method:
    def __init__(self,
                 param_validators: Dict[str, Validator],
                 strict: bool = False):
        self.param_validators = param_validators
        self.strict = strict
    
    def __call__(self, method: Callable) -> Callable:
        @wraps(method)
        def wrapper(instance, *args, **kwargs):
            sig = inspect.signature(method)
            bound_args = sig.bind(instance, *args, **kwargs)
            bound_args.apply_defaults()
            
            all_errors: List[ValidationError] = []
            
            for param_name, validator in self.param_validators.items():
                if param_name in bound_args.arguments:
                    value = bound_args.arguments[param_name]
                    result = validator.validate(value, param_name)
                    
                    if not result.is_valid:
                        all_errors.extend(result.errors)
            
            if all_errors:
                if self.strict:
                    raise StrictModeError(all_errors)
            
            return method(instance, *args, **kwargs)
        
        return wrapper


def with_cleaning(clean_rules: Dict[str, List[Callable]]) -> Callable:
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        def wrapper(*args, **kwargs):
            sig = inspect.signature(func)
            bound_args = sig.bind(*args, **kwargs)
            bound_args.apply_defaults()
            
            cleaned_kwargs = {}
            for param_name, value in bound_args.arguments.items():
                if param_name in clean_rules:
                    for rule in clean_rules[param_name]:
                        value = rule(value)
                cleaned_kwargs[param_name] = value
            
            return func(**cleaned_kwargs)
        
        return wrapper
    return decorator


def lazy_validate(validator: Validator, field_name: str = "value") -> Callable:
    def decorator(func: Callable) -> Callable:
        @wraps(func)
        def wrapper(value: Any, *args, **kwargs):
            result = validator.validate(value, field_name)
            if not result.is_valid:
                return None, result.errors
            return func(value, *args, **kwargs), None
        return wrapper
    return decorator
