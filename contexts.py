from __future__ import annotations

from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime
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
    DictValidator,
    DataCleaner,
)


__all__ = [
    "ValidationContextError",
    "ValidationSession",
    "validation_context",
    "StrictValidationContext",
    "SafeValidationContext",
    "TransactionalValidationContext",
    "transactional_validation",
    "NestedValidationContext",
]


T = TypeVar("T")
T_contra = TypeVar("T_contra", contravariant=True)
T_co = TypeVar("T_co", covariant=True)


class ValidationContextError(Exception, Generic[T]):
    def __init__(
        self,
        message: str,
        value: Optional[T] = None,
    ):
        self.message = message
        self.value = value
        super().__init__(message)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "message": self.message,
            "value": self.value,
            "error_type": self.__class__.__name__,
        }


@dataclass
class ValidationStats(Generic[T]):
    total_validations: int = 0
    passed: int = 0
    failed: int = 0
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    duration_ms: float = 0.0
    extra: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "total_validations": self.total_validations,
            "passed": self.passed,
            "failed": self.failed,
            "start_time": self.start_time.isoformat() if self.start_time else None,
            "end_time": self.end_time.isoformat() if self.end_time else None,
            "duration_ms": self.duration_ms,
            "extra": self.extra,
        }


class ValidationSession(Generic[T]):
    def __init__(
        self,
        strict: bool = False,
        auto_clean: bool = False,
        collect_stats: bool = True,
    ):
        self.strict = strict
        self.auto_clean = auto_clean
        self.collect_stats = collect_stats

        self._errors: List[ValidationError[Any]] = []
        self._results: List[ValidationResult[Any]] = []
        self._stats: ValidationStats[T] = ValidationStats()
        self._is_enter = False

    @property
    def errors(self) -> List[ValidationError[Any]]:
        return self._errors.copy()

    @property
    def results(self) -> List[ValidationResult[Any]]:
        return self._results.copy()

    @property
    def stats(self) -> ValidationStats[T]:
        return ValidationStats(
            total_validations=self._stats.total_validations,
            passed=self._stats.passed,
            failed=self._stats.failed,
            start_time=self._stats.start_time,
            end_time=self._stats.end_time,
            duration_ms=self._stats.duration_ms,
            extra=self._stats.extra.copy(),
        )

    @property
    def is_valid(self) -> bool:
        return len(self._errors) == 0

    def __enter__(self) -> "ValidationSession[T]":
        self._is_enter = True
        if self.collect_stats:
            self._stats.start_time = datetime.now()
        return self

    def __exit__(
        self,
        exc_type: Optional[Type[BaseException]],
        exc_value: Optional[BaseException],
        traceback: Any,
    ) -> bool:
        self._is_enter = False

        if self.collect_stats:
            self._stats.end_time = datetime.now()
            if self._stats.start_time:
                duration = self._stats.end_time - self._stats.start_time
                self._stats.duration_ms = duration.total_seconds() * 1000

        if exc_type is not None:
            if isinstance(exc_value, StrictModeError):
                self._errors.extend(exc_value.errors)

        return False

    def validate(
        self,
        value: Any,
        validator: ValidatorProtocol[Any],
        field_name: str = "value",
        clean_first: Optional[bool] = None,
    ) -> ValidationResult[Any]:
        if not self._is_enter:
            raise ValidationContextError(
                "validate() must be called within a ValidationSession context"
            )

        if self.collect_stats:
            self._stats.total_validations += 1

        clean = clean_first if clean_first is not None else self.auto_clean
        if clean and isinstance(value, (str, dict, list)):
            value = DataCleaner.strip_whitespace(value)

        original_strict = validator.strict
        validator.strict = False

        try:
            result = validator.validate(value, field_name)

            if result.is_valid:
                if self.collect_stats:
                    self._stats.passed += 1
            else:
                if self.collect_stats:
                    self._stats.failed += 1
                for error in result.errors:
                    self.add_error(error)

            self._results.append(result)
            return result

        finally:
            validator.strict = original_strict

    def validate_dict(
        self,
        data: Dict[str, Any],
        field_validators: Dict[str, ValidatorProtocol[Any]],
        allow_extra: bool = True,
        required_fields: Optional[List[str]] = None,
    ) -> ValidationResult[Any]:
        validator = DictValidator(
            field_validators=cast(Dict[str, Validator[Any]], field_validators),
            allow_extra=allow_extra,
            required_fields=required_fields,
            strict=False,
        )
        return self.validate(data, validator)

    def validate_batch(
        self,
        items: List[Dict[str, Any]],
        field_validators: Dict[str, ValidatorProtocol[Any]],
        allow_extra: bool = True,
        required_fields: Optional[List[str]] = None,
    ) -> List[ValidationResult[Any]]:
        results: List[ValidationResult[Any]] = []
        for index, item in enumerate(items):
            validator = DictValidator(
                field_validators=cast(Dict[str, Validator[Any]], field_validators),
                allow_extra=allow_extra,
                required_fields=required_fields,
                strict=False,
            )
            result = self.validate(item, validator, f"item[{index}]")
            results.append(result)
        return results

    def add_error(self, error: ValidationError[Any]) -> None:
        self._errors.append(error)
        if self.strict:
            raise StrictModeError(self._errors)

    def get_error_summary(self) -> Dict[str, List[ValidationError[Any]]]:
        summary: Dict[str, List[ValidationError[Any]]] = {}
        for error in self._errors:
            if error.field not in summary:
                summary[error.field] = []
            summary[error.field].append(error)
        return summary

    def reset(self) -> None:
        self._errors = []
        self._results = []
        self._stats = ValidationStats()


@contextmanager
def validation_context(
    strict: bool = False,
    auto_clean: bool = False,
    collect_stats: bool = True,
) -> Iterator[ValidationSession[Any]]:
    session = ValidationSession[Any](
        strict=strict,
        auto_clean=auto_clean,
        collect_stats=collect_stats,
    )
    try:
        with session:
            yield session
    finally:
        pass


class StrictValidationContext(ValidationSession[T]):
    def __init__(
        self,
        auto_clean: bool = False,
        collect_stats: bool = True,
    ):
        super().__init__(
            strict=True,
            auto_clean=auto_clean,
            collect_stats=collect_stats,
        )


class SafeValidationContext(ValidationSession[T]):
    def __init__(
        self,
        auto_clean: bool = False,
        collect_stats: bool = True,
        fallback_handler: Optional[Callable[[ValidationError[Any]], None]] = None,
    ):
        super().__init__(
            strict=False,
            auto_clean=auto_clean,
            collect_stats=collect_stats,
        )
        self.fallback_handler = fallback_handler

    def add_error(self, error: ValidationError[Any]) -> None:
        super().add_error(error)
        if self.fallback_handler:
            self.fallback_handler(error)


@dataclass
class TrackedObject(Generic[T]):
    obj: T
    snapshot: Dict[str, Any] = field(default_factory=dict)


class TransactionalValidationContext(Generic[T]):
    def __init__(
        self,
        strict: bool = False,
        auto_clean: bool = False,
        collect_stats: bool = True,
    ):
        self.strict = strict
        self.auto_clean = auto_clean
        self.collect_stats = collect_stats

        self._committed: bool = False
        self._rolled_back: bool = False
        self._session: Optional[ValidationSession[T]] = None
        self._tracked: Dict[int, TrackedObject[Any]] = {}

    def __enter__(self) -> "TransactionalValidationContext[T]":
        self._session = ValidationSession[T](
            strict=self.strict,
            auto_clean=self.auto_clean,
            collect_stats=self.collect_stats,
        )
        self._session.__enter__()
        return self

    def __exit__(
        self,
        exc_type: Optional[Type[BaseException]],
        exc_value: Optional[BaseException],
        traceback: Any,
    ) -> bool:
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
    def session(self) -> Optional[ValidationSession[T]]:
        return self._session

    @property
    def is_valid(self) -> bool:
        return self._session.is_valid if self._session else True

    @property
    def errors(self) -> List[ValidationError[Any]]:
        return self._session.errors if self._session else []

    def track(
        self,
        obj: T,
        snapshot_attrs: Optional[List[str]] = None,
    ) -> None:
        obj_id = id(obj)
        if obj_id not in self._tracked:
            snapshot: Dict[str, Any] = {}
            if snapshot_attrs:
                snapshot = {attr: getattr(obj, attr) for attr in snapshot_attrs}
            elif hasattr(obj, "__dict__"):
                snapshot = obj.__dict__.copy()
            
            self._tracked[obj_id] = TrackedObject(obj=obj, snapshot=snapshot)

    def validate(
        self,
        value: Any,
        validator: ValidatorProtocol[Any],
        field_name: str = "value",
        clean_first: Optional[bool] = None,
    ) -> ValidationResult[Any]:
        if not self._session:
            raise ValidationContextError(
                "validate() must be called within a TransactionalValidationContext context"
            )
        return self._session.validate(value, validator, field_name, clean_first)

    def commit(self) -> None:
        if self._rolled_back:
            raise ValidationContextError("Cannot commit after rollback")
        if self._committed:
            raise ValidationContextError("Already committed")

        self._committed = True
        self._tracked = {}

    def rollback(self) -> None:
        if self._committed:
            raise ValidationContextError("Cannot rollback after commit")

        self._rolled_back = True

        for tracked in self._tracked.values():
            obj = tracked.obj
            snapshot = tracked.snapshot
            if hasattr(obj, "__dict__"):
                obj.__dict__.clear()
                obj.__dict__.update(snapshot)
            else:
                for attr, value in snapshot.items():
                    setattr(obj, attr, value)

        self._tracked = {}


@contextmanager
def transactional_validation(
    strict: bool = False,
    auto_clean: bool = False,
    collect_stats: bool = True,
) -> Iterator[TransactionalValidationContext[Any]]:
    ctx = TransactionalValidationContext[Any](
        strict=strict,
        auto_clean=auto_clean,
        collect_stats=collect_stats,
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


@dataclass
class ValidationContextNode(Generic[T]):
    name: str
    errors: List[ValidationError[Any]] = field(default_factory=list)
    children: List["ValidationContextNode[T]"] = field(default_factory=list)
    
    def to_dict(self) -> Dict[str, Any]:
        return {
            "name": self.name,
            "errors": [error.to_dict() for error in self.errors],
            "children": [child.to_dict() for child in self.children],
        }


class NestedValidationContext(Generic[T]):
    def __init__(
        self,
        name: str,
        strict: bool = False,
        auto_clean: bool = False,
        collect_stats: bool = True,
    ):
        self.name = name
        self.strict = strict
        self.auto_clean = auto_clean
        self.collect_stats = collect_stats

        self._session: Optional[ValidationSession[T]] = None
        self._parent: Optional["NestedValidationContext[T]"] = None
        self._children: List["NestedValidationContext[T]"] = []

    def __enter__(self) -> "NestedValidationContext[T]":
        self._session = ValidationSession[T](
            strict=self.strict,
            auto_clean=self.auto_clean,
            collect_stats=self.collect_stats,
        )
        self._session.__enter__()
        return self

    def __exit__(
        self,
        exc_type: Optional[Type[BaseException]],
        exc_value: Optional[BaseException],
        traceback: Any,
    ) -> bool:
        if self._session:
            self._session.__exit__(exc_type, exc_value, traceback)
        return False

    @property
    def session(self) -> Optional[ValidationSession[T]]:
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
    def all_errors(self) -> List[ValidationError[Any]]:
        errors: List[ValidationError[Any]] = []
        if self._session:
            errors.extend(self._session.errors)
        for child in self._children:
            errors.extend(child.all_errors)
        return errors

    def create_child(
        self,
        name: str,
        strict: Optional[bool] = None,
        auto_clean: Optional[bool] = None,
    ) -> "NestedValidationContext[T]":
        child = NestedValidationContext[T](
            name=name,
            strict=strict if strict is not None else self.strict,
            auto_clean=auto_clean if auto_clean is not None else self.auto_clean,
            collect_stats=self.collect_stats,
        )
        child._parent = self
        self._children.append(child)
        return child

    def validate(
        self,
        value: Any,
        validator: ValidatorProtocol[Any],
        field_name: str = "value",
        clean_first: Optional[bool] = None,
    ) -> ValidationResult[Any]:
        if not self._session:
            raise ValidationContextError(
                "validate() must be called within a NestedValidationContext context"
            )
        return self._session.validate(value, validator, field_name, clean_first)

    def get_error_tree(self) -> ValidationContextNode[T]:
        node = ValidationContextNode[T](
            name=self.name,
            errors=self._session.errors if self._session else [],
        )
        for child in self._children:
            node.children.append(child.get_error_tree())
        return node
