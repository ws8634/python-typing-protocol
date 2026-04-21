from typing import Any, Callable, Dict, List, Optional, Tuple, Union, Generator, Iterator
from dataclasses import dataclass, field
from datetime import datetime

from validators import (
    Validator, ValidationResult, ValidationError, StrictModeError,
    DictValidator, DataCleaner
)


@dataclass
class BatchValidationResult:
    index: int
    item: Any
    result: ValidationResult
    processed_at: datetime = field(default_factory=datetime.now)
    
    @property
    def is_valid(self) -> bool:
        return self.result.is_valid
    
    @property
    def errors(self) -> List[ValidationError]:
        return self.result.errors


@dataclass
class StreamValidationResult:
    item: Any
    result: ValidationResult
    item_index: int = 0
    processed_at: datetime = field(default_factory=datetime.now)
    stream_position: int = 0
    
    @property
    def is_valid(self) -> bool:
        return self.result.is_valid
    
    @property
    def errors(self) -> List[ValidationError]:
        return self.result.errors


class BatchValidatorIterator:
    def __init__(self,
                 items: List[Any],
                 validator: Union[Validator, Dict[str, Validator]],
                 batch_size: int = 100,
                 strict: bool = False,
                 auto_clean: bool = False):
        self._items = items
        self._batch_size = batch_size
        self._strict = strict
        self._auto_clean = auto_clean
        
        if isinstance(validator, dict):
            self._validator = DictValidator(
                field_validators=validator,
                strict=False
            )
        else:
            self._validator = validator
        
        self._index = 0
        self._total_items = len(items)
        self._valid_count = 0
        self._invalid_count = 0
        self._current_batch: List[BatchValidationResult] = []
        self._stats: Dict[str, Any] = {
            "total": self._total_items,
            "valid": 0,
            "invalid": 0,
            "batches_processed": 0,
            "start_time": None,
            "end_time": None
        }
    
    def __iter__(self) -> "BatchValidatorIterator":
        self._index = 0
        self._valid_count = 0
        self._invalid_count = 0
        self._stats["start_time"] = datetime.now()
        self._stats["valid"] = 0
        self._stats["invalid"] = 0
        self._stats["batches_processed"] = 0
        return self
    
    def __next__(self) -> BatchValidationResult:
        if self._index >= self._total_items:
            self._stats["end_time"] = datetime.now()
            raise StopIteration
        
        item = self._items[self._index]
        index = self._index
        
        if self._auto_clean:
            if isinstance(item, (str, dict, list)):
                item = DataCleaner.strip_whitespace(item)
        
        try:
            result = self._validator.validate(item, f"item[{index}]")
        except StrictModeError as e:
            result = ValidationResult(
                is_valid=False,
                errors=e.errors
            )
        
        batch_result = BatchValidationResult(
            index=index,
            item=self._items[self._index],
            result=result
        )
        
        if result.is_valid:
            self._valid_count += 1
            self._stats["valid"] = self._valid_count
        else:
            self._invalid_count += 1
            self._stats["invalid"] = self._invalid_count
        
        self._index += 1
        
        if self._strict and not result.is_valid:
            raise StrictModeError(result.errors)
        
        return batch_result
    
    def process_batch(self) -> List[BatchValidationResult]:
        batch: List[BatchValidationResult] = []
        count = 0
        
        while count < self._batch_size and self._index < self._total_items:
            try:
                item_result = next(self)
                batch.append(item_result)
                count += 1
            except StopIteration:
                break
        
        if batch:
            self._stats["batches_processed"] += 1
        
        return batch
    
    def process_all(self) -> List[BatchValidationResult]:
        results: List[BatchValidationResult] = []
        for result in self:
            results.append(result)
        return results
    
    @property
    def stats(self) -> Dict[str, Any]:
        return self._stats.copy()
    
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


class FilteredValidatorIterator:
    def __init__(self,
                 iterator: BatchValidatorIterator,
                 filter_func: Callable[[BatchValidationResult], bool]):
        self._iterator = iterator
        self._filter_func = filter_func
    
    def __iter__(self) -> "FilteredValidatorIterator":
        iter(self._iterator)
        return self
    
    def __next__(self) -> BatchValidationResult:
        while True:
            item = next(self._iterator)
            if self._filter_func(item):
                return item


def streaming_validator(
    data_stream: Iterator[Any],
    validator: Union[Validator, Dict[str, Validator]],
    strict: bool = False,
    auto_clean: bool = False,
    yield_invalid_only: bool = False,
    yield_valid_only: bool = False
) -> Generator[StreamValidationResult, None, Dict[str, Any]]:
    if isinstance(validator, dict):
        actual_validator = DictValidator(
            field_validators=validator,
            strict=False
        )
    else:
        actual_validator = validator
    
    stats = {
        "total": 0,
        "valid": 0,
        "invalid": 0,
        "start_time": datetime.now(),
        "end_time": None
    }
    position = 0
    
    try:
        for item in data_stream:
            stats["total"] += 1
            position += 1
            
            original_item = item
            
            if auto_clean:
                if isinstance(item, (str, dict, list)):
                    item = DataCleaner.strip_whitespace(item)
            
            try:
                result = actual_validator.validate(item, f"stream_item[{position-1}]")
            except StrictModeError as e:
                result = ValidationResult(
                    is_valid=False,
                    errors=e.errors
                )
            
            stream_result = StreamValidationResult(
                item=original_item,
                result=result,
                item_index=position - 1,
                stream_position=position
            )
            
            if result.is_valid:
                stats["valid"] += 1
                if not yield_invalid_only:
                    yield stream_result
            else:
                stats["invalid"] += 1
                if not yield_valid_only:
                    yield stream_result
                
                if strict:
                    raise StrictModeError(result.errors)
    
    finally:
        stats["end_time"] = datetime.now()
    
    return stats


def batch_streaming_validator(
    data_stream: Iterator[Any],
    validator: Union[Validator, Dict[str, Validator]],
    batch_size: int = 100,
    strict: bool = False,
    auto_clean: bool = False
) -> Generator[List[StreamValidationResult], None, Dict[str, Any]]:
    if isinstance(validator, dict):
        actual_validator = DictValidator(
            field_validators=validator,
            strict=False
        )
    else:
        actual_validator = validator
    
    stats = {
        "total": 0,
        "valid": 0,
        "invalid": 0,
        "batches": 0,
        "start_time": datetime.now(),
        "end_time": None
    }
    position = 0
    current_batch: List[StreamValidationResult] = []
    
    try:
        for item in data_stream:
            stats["total"] += 1
            position += 1
            
            original_item = item
            
            if auto_clean:
                if isinstance(item, (str, dict, list)):
                    item = DataCleaner.strip_whitespace(item)
            
            try:
                result = actual_validator.validate(item, f"stream_item[{position-1}]")
            except StrictModeError as e:
                result = ValidationResult(
                    is_valid=False,
                    errors=e.errors
                )
            
            stream_result = StreamValidationResult(
                item=original_item,
                result=result,
                item_index=position - 1,
                stream_position=position
            )
            
            if result.is_valid:
                stats["valid"] += 1
            else:
                stats["invalid"] += 1
            
            current_batch.append(stream_result)
            
            if len(current_batch) >= batch_size:
                stats["batches"] += 1
                yield current_batch
                current_batch = []
            
            if strict and not result.is_valid:
                raise StrictModeError(result.errors)
        
        if current_batch:
            stats["batches"] += 1
            yield current_batch
    
    finally:
        stats["end_time"] = datetime.now()
    
    return stats


def paginated_validator(
    page_getter: Callable[[int], Tuple[List[Any], bool]],
    validator: Union[Validator, Dict[str, Validator]],
    start_page: int = 0,
    strict: bool = False,
    auto_clean: bool = False
) -> Generator[StreamValidationResult, None, Dict[str, Any]]:
    if isinstance(validator, dict):
        actual_validator = DictValidator(
            field_validators=validator,
            strict=False
        )
    else:
        actual_validator = validator
    
    stats = {
        "total": 0,
        "valid": 0,
        "invalid": 0,
        "pages": 0,
        "start_time": datetime.now(),
        "end_time": None
    }
    current_page = start_page
    global_index = 0
    
    try:
        while True:
            page_items, has_more = page_getter(current_page)
            stats["pages"] += 1
            
            if not page_items:
                break
            
            for item in page_items:
                stats["total"] += 1
                original_item = item
                
                if auto_clean:
                    if isinstance(item, (str, dict, list)):
                        item = DataCleaner.strip_whitespace(item)
                
                try:
                    result = actual_validator.validate(item, f"page_{current_page}_item[{global_index}]")
                except StrictModeError as e:
                    result = ValidationResult(
                        is_valid=False,
                        errors=e.errors
                    )
                
                stream_result = StreamValidationResult(
                    item=original_item,
                    result=result,
                    item_index=global_index,
                    stream_position=current_page
                )
                
                if result.is_valid:
                    stats["valid"] += 1
                else:
                    stats["invalid"] += 1
                
                yield stream_result
                global_index += 1
                
                if strict and not result.is_valid:
                    raise StrictModeError(result.errors)
            
            if not has_more:
                break
            
            current_page += 1
    
    finally:
        stats["end_time"] = datetime.now()
    
    return stats


class ChainedValidator:
    def __init__(self,
                 validators: List[Validator],
                 stop_on_error: bool = True,
                 strict: bool = False):
        self._validators = validators
        self._stop_on_error = stop_on_error
        self._strict = strict
    
    def validate(self, value: Any, field_name: str = "value") -> ValidationResult:
        final_result = ValidationResult(is_valid=True)
        
        for validator in self._validators:
            result = validator.validate(value, field_name)
            final_result.merge(result)
            
            if self._stop_on_error and not result.is_valid:
                break
        
        if self._strict and not final_result.is_valid:
            raise StrictModeError(final_result.errors)
        
        return final_result
    
    def __call__(self, value: Any, field_name: str = "value") -> ValidationResult:
        return self.validate(value, field_name)


class ParallelValidator:
    def __init__(self,
                 validator: Union[Validator, Dict[str, Validator]],
                 max_workers: int = 4,
                 strict: bool = False,
                 auto_clean: bool = False):
        if isinstance(validator, dict):
            self._validator = DictValidator(
                field_validators=validator,
                strict=False
            )
        else:
            self._validator = validator
        
        self._max_workers = max_workers
        self._strict = strict
        self._auto_clean = auto_clean
    
    def validate_parallel(self,
                          items: List[Any],
                          show_progress: bool = False) -> List[BatchValidationResult]:
        try:
            from concurrent.futures import ThreadPoolExecutor, as_completed
        except ImportError:
            return self._validate_sequential(items)
        
        results: List[BatchValidationResult] = [None] * len(items)
        
        def validate_item(index: int, item: Any) -> Tuple[int, BatchValidationResult]:
            original_item = item
            
            if self._auto_clean:
                if isinstance(item, (str, dict, list)):
                    item = DataCleaner.strip_whitespace(item)
            
            try:
                result = self._validator.validate(item, f"item[{index}]")
            except StrictModeError as e:
                result = ValidationResult(
                    is_valid=False,
                    errors=e.errors
                )
            
            batch_result = BatchValidationResult(
                index=index,
                item=original_item,
                result=result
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
    
    def _validate_sequential(self, items: List[Any]) -> List[BatchValidationResult]:
        iterator = BatchValidatorIterator(
            items=items,
            validator=self._validator,
            strict=self._strict,
            auto_clean=self._auto_clean
        )
        return iterator.process_all()
