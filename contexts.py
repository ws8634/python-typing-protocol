from contextlib import contextmanager
from datetime import datetime
from typing import Any, Callable, Dict, List, Optional, Type, Union

from validators import (
    Validator, ValidationResult, ValidationError, StrictModeError,
    DictValidator, DataCleaner
)


class ValidationContextError(Exception):
    pass


class ValidationSession:
    def __init__(self,
                 strict: bool = False,
                 auto_clean: bool = False,
                 collect_stats: bool = True):
        self.strict = strict
        self.auto_clean = auto_clean
        self.collect_stats = collect_stats
        
        self._errors: List[ValidationError] = []
        self._results: List[ValidationResult] = []
        self._stats: Dict[str, Any] = {
            "total_validations": 0,
            "passed": 0,
            "failed": 0,
            "start_time": None,
            "end_time": None,
            "duration_ms": 0
        }
        self._is_enter = False
        self._original_strict: Dict[str, bool] = {}
    
    @property
    def errors(self) -> List[ValidationError]:
        return self._errors.copy()
    
    @property
    def results(self) -> List[ValidationResult]:
        return self._results.copy()
    
    @property
    def stats(self) -> Dict[str, Any]:
        return self._stats.copy()
    
    @property
    def is_valid(self) -> bool:
        return len(self._errors) == 0
    
    def __enter__(self) -> "ValidationSession":
        self._is_enter = True
        if self.collect_stats:
            self._stats["start_time"] = datetime.now()
        return self
    
    def __exit__(self,
                 exc_type: Optional[Type[BaseException]],
                 exc_value: Optional[BaseException],
                 traceback: Any) -> bool:
        self._is_enter = False
        
        if self.collect_stats:
            self._stats["end_time"] = datetime.now()
            if self._stats["start_time"]:
                duration = self._stats["end_time"] - self._stats["start_time"]
                self._stats["duration_ms"] = duration.total_seconds() * 1000
        
        if exc_type is not None:
            if isinstance(exc_value, StrictModeError):
                self._errors.extend(exc_value.errors)
                return True
        
        return False
    
    def validate(self,
                 value: Any,
                 validator: Validator,
                 field_name: str = "value",
                 clean_first: Optional[bool] = None) -> ValidationResult:
        if not self._is_enter:
            raise ValidationContextError("validate() must be called within a ValidationSession context")
        
        if self.collect_stats:
            self._stats["total_validations"] += 1
        
        clean = clean_first if clean_first is not None else self.auto_clean
        if clean and isinstance(value, (str, dict, list)):
            value = DataCleaner.strip_whitespace(value)
        
        original_strict = validator.strict
        validator.strict = False
        
        try:
            result = validator.validate(value, field_name)
            
            if result.is_valid:
                if self.collect_stats:
                    self._stats["passed"] += 1
            else:
                if self.collect_stats:
                    self._stats["failed"] += 1
                self._errors.extend(result.errors)
                
                if self.strict:
                    raise StrictModeError(self._errors)
            
            self._results.append(result)
            return result
        
        finally:
            validator.strict = original_strict
    
    def validate_dict(self,
                      data: Dict[str, Any],
                      field_validators: Dict[str, Validator],
                      allow_extra: bool = True,
                      required_fields: Optional[List[str]] = None) -> ValidationResult:
        validator = DictValidator(
            field_validators=field_validators,
            allow_extra=allow_extra,
            required_fields=required_fields,
            strict=False
        )
        return self.validate(data, validator)
    
    def validate_batch(self,
                       items: List[Dict[str, Any]],
                       field_validators: Dict[str, Validator],
                       allow_extra: bool = True,
                       required_fields: Optional[List[str]] = None) -> List[ValidationResult]:
        results = []
        for index, item in enumerate(items):
            validator = DictValidator(
                field_validators=field_validators,
                allow_extra=allow_extra,
                required_fields=required_fields,
                strict=False
            )
            result = self.validate(item, validator, f"item[{index}]")
            results.append(result)
        return results
    
    def add_error(self, error: ValidationError) -> None:
        self._errors.append(error)
        if self.collect_stats:
            self._stats["failed"] += 1
        if self.strict:
            raise StrictModeError(self._errors)
    
    def get_error_summary(self) -> Dict[str, List[ValidationError]]:
        summary: Dict[str, List[ValidationError]] = {}
        for error in self._errors:
            if error.field not in summary:
                summary[error.field] = []
            summary[error.field].append(error)
        return summary
    
    def reset(self) -> None:
        self._errors = []
        self._results = []
        self._stats = {
            "total_validations": 0,
            "passed": 0,
            "failed": 0,
            "start_time": None,
            "end_time": None,
            "duration_ms": 0
        }


@contextmanager
def validation_context(strict: bool = False,
                       auto_clean: bool = False,
                       collect_stats: bool = True):
    session = ValidationSession(
        strict=strict,
        auto_clean=auto_clean,
        collect_stats=collect_stats
    )
    try:
        with session:
            yield session
    finally:
        pass


class StrictValidationContext(ValidationSession):
    def __init__(self,
                 auto_clean: bool = False,
                 collect_stats: bool = True):
        super().__init__(
            strict=True,
            auto_clean=auto_clean,
            collect_stats=collect_stats
        )


class SafeValidationContext(ValidationSession):
    def __init__(self,
                 auto_clean: bool = False,
                 collect_stats: bool = True,
                 fallback_handler: Optional[Callable[[ValidationError], None]] = None):
        super().__init__(
            strict=False,
            auto_clean=auto_clean,
            collect_stats=collect_stats
        )
        self.fallback_handler = fallback_handler
    
    def add_error(self, error: ValidationError) -> None:
        super().add_error(error)
        if self.fallback_handler:
            self.fallback_handler(error)


class TransactionalValidationContext:
    def __init__(self,
                 strict: bool = False,
                 auto_clean: bool = False,
                 collect_stats: bool = True):
        self.strict = strict
        self.auto_clean = auto_clean
        self.collect_stats = collect_stats
        
        self._committed: bool = False
        self._rolled_back: bool = False
        self._session: Optional[ValidationSession] = None
        self._snapshot: Dict[str, Any] = {}
        self._tracked_objects: List[Any] = []
    
    def __enter__(self) -> "TransactionalValidationContext":
        self._session = ValidationSession(
            strict=self.strict,
            auto_clean=self.auto_clean,
            collect_stats=self.collect_stats
        )
        self._session.__enter__()
        return self
    
    def __exit__(self,
                 exc_type: Optional[Type[BaseException]],
                 exc_value: Optional[BaseException],
                 traceback: Any) -> bool:
        if self._session:
            self._session.__exit__(exc_type, exc_value, traceback)
        
        if exc_type is not None:
            self.rollback()
            return False
        
        if not self._committed and not self._rolled_back:
            if self._session and self._session.is_valid:
                self.commit()
            else:
                self.rollback()
        
        return True
    
    @property
    def session(self) -> Optional[ValidationSession]:
        return self._session
    
    @property
    def is_valid(self) -> bool:
        return self._session.is_valid if self._session else True
    
    @property
    def errors(self) -> List[ValidationError]:
        return self._session.errors if self._session else []
    
    def track(self, obj: Any, snapshot_attrs: Optional[List[str]] = None) -> None:
        if obj not in self._tracked_objects:
            self._tracked_objects.append(obj)
            if snapshot_attrs:
                self._snapshot[id(obj)] = {
                    attr: getattr(obj, attr) for attr in snapshot_attrs
                }
            elif hasattr(obj, '__dict__'):
                self._snapshot[id(obj)] = obj.__dict__.copy()
    
    def validate(self,
                 value: Any,
                 validator: Validator,
                 field_name: str = "value",
                 clean_first: Optional[bool] = None) -> ValidationResult:
        if not self._session:
            raise ValidationContextError("validate() must be called within a TransactionalValidationContext context")
        return self._session.validate(value, validator, field_name, clean_first)
    
    def commit(self) -> None:
        if self._rolled_back:
            raise ValidationContextError("Cannot commit after rollback")
        if self._committed:
            raise ValidationContextError("Already committed")
        
        self._committed = True
        self._snapshot = {}
    
    def rollback(self) -> None:
        if self._committed:
            raise ValidationContextError("Cannot rollback after commit")
        
        self._rolled_back = True
        
        for obj in self._tracked_objects:
            obj_id = id(obj)
            if obj_id in self._snapshot:
                snapshot = self._snapshot[obj_id]
                if hasattr(obj, '__dict__'):
                    obj.__dict__.clear()
                    obj.__dict__.update(snapshot)
                else:
                    for attr, value in snapshot.items():
                        setattr(obj, attr, value)
        
        self._snapshot = {}


@contextmanager
def transactional_validation(strict: bool = False,
                              auto_clean: bool = False,
                              collect_stats: bool = True):
    ctx = TransactionalValidationContext(
        strict=strict,
        auto_clean=auto_clean,
        collect_stats=collect_stats
    )
    try:
        with ctx:
            yield ctx
        if not ctx._committed and not ctx._rolled_back:
            if ctx.is_valid:
                ctx.commit()
            else:
                ctx.rollback()
    except Exception:
        ctx.rollback()
        raise


class NestedValidationContext:
    def __init__(self,
                 name: str,
                 strict: bool = False,
                 auto_clean: bool = False,
                 collect_stats: bool = True):
        self.name = name
        self.strict = strict
        self.auto_clean = auto_clean
        self.collect_stats = collect_stats
        
        self._session: Optional[ValidationSession] = None
        self._parent: Optional["NestedValidationContext"] = None
        self._children: List["NestedValidationContext"] = []
    
    def __enter__(self) -> "NestedValidationContext":
        self._session = ValidationSession(
            strict=self.strict,
            auto_clean=self.auto_clean,
            collect_stats=self.collect_stats
        )
        self._session.__enter__()
        return self
    
    def __exit__(self,
                 exc_type: Optional[Type[BaseException]],
                 exc_value: Optional[BaseException],
                 traceback: Any) -> bool:
        if self._session:
            self._session.__exit__(exc_type, exc_value, traceback)
        return False
    
    @property
    def session(self) -> Optional[ValidationSession]:
        return self._session
    
    @property
    def is_valid(self) -> bool:
        if self._session and not self._session.is_valid:
            return False
        for child in self._children:
            if not child.is_valid:
                return False
        return True
    
    @property
    def all_errors(self) -> List[ValidationError]:
        errors = []
        if self._session:
            errors.extend(self._session.errors)
        for child in self._children:
            errors.extend(child.all_errors)
        return errors
    
    def create_child(self,
                     name: str,
                     strict: Optional[bool] = None,
                     auto_clean: Optional[bool] = None) -> "NestedValidationContext":
        child = NestedValidationContext(
            name=name,
            strict=strict if strict is not None else self.strict,
            auto_clean=auto_clean if auto_clean is not None else self.auto_clean,
            collect_stats=self.collect_stats
        )
        child._parent = self
        self._children.append(child)
        return child
    
    def validate(self,
                 value: Any,
                 validator: Validator,
                 field_name: str = "value",
                 clean_first: Optional[bool] = None) -> ValidationResult:
        if not self._session:
            raise ValidationContextError("validate() must be called within a NestedValidationContext context")
        return self._session.validate(value, validator, field_name, clean_first)
    
    def get_error_tree(self) -> Dict[str, Any]:
        tree: Dict[str, Any] = {
            "name": self.name,
            "errors": [str(e) for e in self._session.errors] if self._session else [],
            "children": []
        }
        for child in self._children:
            tree["children"].append(child.get_error_tree())
        return tree
