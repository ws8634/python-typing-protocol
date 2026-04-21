from concurrent.futures import ThreadPoolExecutor, as_completed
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
    Tuple,
    Type,
    TypeVar,
    Union,
    cast,
    runtime_checkable,
)
import copy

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
    "BatchValidationResult",
    "StreamValidationResult",
    "BatchValidatorIterator",
    "FilteredValidatorIterator",
    "ChainedValidator",
    "ParallelValidator",
    "streaming_validator",
    "batch_streaming_validator",
    "paginated_validator",
]


T = TypeVar("T")
T_contra = TypeVar("T_contra", contravariant=True)
T_co = TypeVar("T_co", covariant=True)


@runtime_checkable
class ValidationIteratorProtocol(Protocol[T_co]):
    def __iter__(self) -> Iterator[T_co]: ...

    def __next__(self) -> T_co: ...


@dataclass
class BatchValidationResult(Generic[T]):
    index: int
    item: T
    result: ValidationResult[Any]
    processed_at: datetime = field(default_factory=datetime.now)

    @property
    def is_valid(self) -> bool:
        return self.result.is_valid

    @property
    def errors(self) -> List[ValidationError[Any]]:
        return self.result.errors

    def to_dict(self) -> Dict[str, Any]:
        return {
            "index": self.index,
            "item": self.item,
            "is_valid": self.is_valid,
            "errors": [
                {
                    "field": e.field,
                    "message": e.message,
                    "value": e.value,
                    "rule": e.rule,
                }
                for e in self.errors
            ],
            "processed_at": self.processed_at.isoformat(),
        }


@dataclass
class StreamValidationResult(Generic[T]):
    item: T
    result: ValidationResult[Any]
    item_index: int = 0
    processed_at: datetime = field(default_factory=datetime.now)
    stream_position: int = 0

    @property
    def is_valid(self) -> bool:
        return self.result.is_valid

    @property
    def errors(self) -> List[ValidationError[Any]]:
        return self.result.errors

    def to_dict(self) -> Dict[str, Any]:
        return {
            "item_index": self.item_index,
            "item": self.item,
            "is_valid": self.is_valid,
            "errors": [
                {
                    "field": e.field,
                    "message": e.message,
                    "value": e.value,
                    "rule": e.rule,
                }
                for e in self.errors
            ],
            "stream_position": self.stream_position,
            "processed_at": self.processed_at.isoformat(),
        }


@dataclass
class ValidationStats(Generic[T]):
    total: int = 0
    valid: int = 0
    invalid: int = 0
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    batches: int = 0
    pages: int = 0
    extra: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {
            "total": self.total,
            "valid": self.valid,
            "invalid": self.invalid,
            "batches": self.batches,
            "pages": self.pages,
            "start_time": self.start_time.isoformat() if self.start_time else None,
            "end_time": self.end_time.isoformat() if self.end_time else None,
            "extra": self.extra,
        }


class BatchValidatorIterator(Generic[T], Iterator[BatchValidationResult[T]]):
    def __init__(
        self,
        items: List[T],
        validator: Union[ValidatorProtocol[Any], Dict[str, ValidatorProtocol[Any]]],
        batch_size: int = 100,
        strict: bool = False,
        auto_clean: bool = False,
    ):
        self._items = items
        self._batch_size = batch_size
        self._strict = strict
        self._auto_clean = auto_clean

        if isinstance(validator, dict):
            self._validator: ValidatorProtocol[Any] = DictValidator(
                field_validators=cast(Dict[str, Validator[Any]], validator),
                strict=False,
            )
        else:
            self._validator = validator

        self._index: int = 0
        self._total_items: int = len(items)
        self._valid_count: int = 0
        self._invalid_count: int = 0
        self._current_batch: List[BatchValidationResult[T]] = []
        self._stats: ValidationStats[T] = ValidationStats(total=self._total_items)

    def __iter__(self) -> "BatchValidatorIterator[T]":
        self._index = 0
        self._valid_count = 0
        self._invalid_count = 0
        self._stats = ValidationStats(
            total=self._total_items,
            start_time=datetime.now(),
        )
        return self

    def __next__(self) -> BatchValidationResult[T]:
        if self._index >= self._total_items:
            self._stats.end_time = datetime.now()
            raise StopIteration

        item = self._items[self._index]
        index = self._index

        if self._auto_clean:
            if isinstance(item, (str, dict, list)):
                item = cast(T, DataCleaner.strip_whitespace(item))

        try:
            result = self._validator.validate(item, f"item[{index}]")
        except StrictModeError as e:
            result = ValidationResult(
                is_valid=False,
                errors=list(e.errors),
            )

        batch_result = BatchValidationResult[T](
            index=index,
            item=self._items[self._index],
            result=result,
        )

        if result.is_valid:
            self._valid_count += 1
            self._stats.valid = self._valid_count
        else:
            self._invalid_count += 1
            self._stats.invalid = self._invalid_count

        self._index += 1

        if self._strict and not result.is_valid:
            raise StrictModeError(result.errors)

        return batch_result

    def process_batch(self) -> List[BatchValidationResult[T]]:
        batch: List[BatchValidationResult[T]] = []
        count = 0

        while count < self._batch_size and self._index < self._total_items:
            try:
                item_result = next(self)
                batch.append(item_result)
                count += 1
            except StopIteration:
                break

        if batch:
            self._stats.batches += 1

        return batch

    def process_all(self) -> List[BatchValidationResult[T]]:
        results: List[BatchValidationResult[T]] = []
        for result in self:
            results.append(result)
        return results

    @property
    def stats(self) -> ValidationStats[T]:
        return ValidationStats(
            total=self._stats.total,
            valid=self._stats.valid,
            invalid=self._stats.invalid,
            batches=self._stats.batches,
            pages=self._stats.pages,
            start_time=self._stats.start_time,
            end_time=self._stats.end_time,
            extra=self._stats.extra.copy(),
        )

    @property
    def valid_count(self) -> int:
        return self._valid_count

    @property
    def invalid_count(self) -> int:
        return self._invalid_count

    @property
    def progress(self) -> float:
        if self._total_items == 0:
            return 100.0
        return (self._index / self._total_items) * 100


class FilteredValidatorIterator(Generic[T], Iterator[BatchValidationResult[T]]):
    def __init__(
        self,
        iterator: BatchValidatorIterator[T],
        filter_func: Callable[[BatchValidationResult[T]], bool],
    ):
        self._iterator = iterator
        self._filter_func = filter_func

    def __iter__(self) -> "FilteredValidatorIterator[T]":
        iter(self._iterator)
        return self

    def __next__(self) -> BatchValidationResult[T]:
        while True:
            item = next(self._iterator)
            if self._filter_func(item):
                return item


def streaming_validator(
    data_stream: Iterator[T],
    validator: Union[ValidatorProtocol[Any], Dict[str, ValidatorProtocol[Any]]],
    strict: bool = False,
    auto_clean: bool = False,
    yield_invalid_only: bool = False,
    yield_valid_only: bool = False,
) -> Iterator[StreamValidationResult[T]]:
    if isinstance(validator, dict):
        actual_validator: ValidatorProtocol[Any] = DictValidator(
            field_validators=cast(Dict[str, Validator[Any]], validator),
            strict=False,
        )
    else:
        actual_validator = validator

    position = 0

    try:
        for item in data_stream:
            position += 1

            original_item = item

            if auto_clean:
                if isinstance(item, (str, dict, list)):
                    item = cast(T, DataCleaner.strip_whitespace(item))

            try:
                result = actual_validator.validate(item, f"stream_item[{position-1}]")
            except StrictModeError as e:
                result = ValidationResult(
                    is_valid=False,
                    errors=list(e.errors),
                )

            stream_result = StreamValidationResult[T](
                item=original_item,
                result=result,
                item_index=position - 1,
                stream_position=position,
            )

            if result.is_valid:
                if not yield_invalid_only:
                    yield stream_result
            else:
                if not yield_valid_only:
                    yield stream_result

                if strict:
                    raise StrictModeError(result.errors)

    finally:
        pass


def batch_streaming_validator(
    data_stream: Iterator[T],
    validator: Union[ValidatorProtocol[Any], Dict[str, ValidatorProtocol[Any]]],
    batch_size: int = 100,
    strict: bool = False,
    auto_clean: bool = False,
) -> Iterator[List[StreamValidationResult[T]]]:
    if isinstance(validator, dict):
        actual_validator: ValidatorProtocol[Any] = DictValidator(
            field_validators=cast(Dict[str, Validator[Any]], validator),
            strict=False,
        )
    else:
        actual_validator = validator

    position = 0
    current_batch: List[StreamValidationResult[T]] = []

    try:
        for item in data_stream:
            position += 1

            original_item = item

            if auto_clean:
                if isinstance(item, (str, dict, list)):
                    item = cast(T, DataCleaner.strip_whitespace(item))

            try:
                result = actual_validator.validate(item, f"stream_item[{position-1}]")
            except StrictModeError as e:
                result = ValidationResult(
                    is_valid=False,
                    errors=list(e.errors),
                )

            stream_result = StreamValidationResult[T](
                item=original_item,
                result=result,
                item_index=position - 1,
                stream_position=position,
            )

            current_batch.append(stream_result)

            if len(current_batch) >= batch_size:
                yield current_batch
                current_batch = []

            if strict and not result.is_valid:
                raise StrictModeError(result.errors)

        if current_batch:
            yield current_batch

    finally:
        pass


def paginated_validator(
    page_getter: Callable[[int], Tuple[List[T], bool]],
    validator: Union[ValidatorProtocol[Any], Dict[str, ValidatorProtocol[Any]]],
    start_page: int = 0,
    strict: bool = False,
    auto_clean: bool = False,
) -> Iterator[StreamValidationResult[T]]:
    if isinstance(validator, dict):
        actual_validator: ValidatorProtocol[Any] = DictValidator(
            field_validators=cast(Dict[str, Validator[Any]], validator),
            strict=False,
        )
    else:
        actual_validator = validator

    current_page = start_page
    global_index = 0

    try:
        while True:
            page_items, has_more = page_getter(current_page)

            if not page_items:
                break

            for item in page_items:
                original_item = item

                if auto_clean:
                    if isinstance(item, (str, dict, list)):
                        item = cast(T, DataCleaner.strip_whitespace(item))

                try:
                    result = actual_validator.validate(
                        item, f"page_{current_page}_item[{global_index}]"
                    )
                except StrictModeError as e:
                    result = ValidationResult(
                        is_valid=False,
                        errors=list(e.errors),
                    )

                stream_result = StreamValidationResult[T](
                    item=original_item,
                    result=result,
                    item_index=global_index,
                    stream_position=current_page,
                )

                yield stream_result
                global_index += 1

                if strict and not result.is_valid:
                    raise StrictModeError(result.errors)

            if not has_more:
                break

            current_page += 1

    finally:
        pass


class ChainedValidator(Generic[T], Validator[T]):
    def __init__(
        self,
        validators: List[ValidatorProtocol[T]],
        stop_on_error: bool = True,
        strict: bool = False,
    ):
        super().__init__(strict=strict)
        self._validators = validators
        self._stop_on_error = stop_on_error

    def validate(self, value: T, field_name: str = "value") -> ValidationResult[Any]:
        final_result = ValidationResult[Any](is_valid=True)

        for validator in self._validators:
            result = validator.validate(value, field_name)
            final_result.merge(result)

            if self._stop_on_error and not result.is_valid:
                break

        if self.strict and not final_result.is_valid:
            raise StrictModeError(final_result.errors)

        return final_result

    def __call__(self, value: T, field_name: str = "value") -> ValidationResult[Any]:
        return self.validate(value, field_name)


class ParallelValidator(Generic[T]):
    def __init__(
        self,
        validator: Union[ValidatorProtocol[T], Dict[str, ValidatorProtocol[T]]],
        max_workers: int = 4,
        strict: bool = False,
        auto_clean: bool = False,
    ):
        if isinstance(validator, dict):
            self._validator: ValidatorProtocol[T] = DictValidator(
                field_validators=cast(Dict[str, Validator[Any]], validator),
                strict=False,
            )
        else:
            self._validator = validator

        self._max_workers = max_workers
        self._strict = strict
        self._auto_clean = auto_clean

    def validate_parallel(
        self,
        items: List[T],
        show_progress: bool = False,
    ) -> List[BatchValidationResult[T]]:
        try:
            from concurrent.futures import ThreadPoolExecutor, as_completed
        except ImportError:
            return self._validate_sequential(items)

        results: List[Optional[BatchValidationResult[T]]] = [None] * len(items)

        def validate_item(
            index: int,
            item: T,
        ) -> Tuple[int, BatchValidationResult[T]]:
            original_item = item

            if self._auto_clean:
                if isinstance(item, (str, dict, list)):
                    item = cast(T, DataCleaner.strip_whitespace(item))

            try:
                result = self._validator.validate(item, f"item[{index}]")
            except StrictModeError as e:
                result = ValidationResult(
                    is_valid=False,
                    errors=list(e.errors),
                )

            batch_result = BatchValidationResult[T](
                index=index,
                item=original_item,
                result=result,
            )

            return index, batch_result

        with ThreadPoolExecutor(max_workers=self._max_workers) as executor:
            futures = {
                executor.submit(validate_item, i, item): i
                for i, item in enumerate(items)
            }

            for future in as_completed(futures):
                try:
                    index, result = future.result()
                    results[index] = result

                    if self._strict and not result.is_valid:
                        raise StrictModeError(result.errors)
                except Exception as e:
                    if self._strict:
                        raise

        return [r for r in results if r is not None]

    def _validate_sequential(
        self,
        items: List[T],
    ) -> List[BatchValidationResult[T]]:
        iterator = BatchValidatorIterator[T](
            items=items,
            validator=self._validator,
            strict=self._strict,
            auto_clean=self._auto_clean,
        )
        return iterator.process_all()
