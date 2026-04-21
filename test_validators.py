import unittest
import re
from dataclasses import dataclass
from datetime import datetime, date
from enum import Enum
from typing import List, Optional, Dict, Any, cast
import json

from validators import (
    Validator,
    ValidatorProtocol,
    CleanerProtocol,
    ValidationResult,
    ValidationError,
    StrictModeError,
    BaseValidationError,
    FieldValidationError,
    TypeValidationError,
    ValueValidationError,
    MissingFieldError,
    ExtraFieldError,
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
    DataCleaner,
)

from decorators import (
    validate_params,
    auto_validate,
    validate_method,
    with_cleaning,
    lazy_validate,
)

from serializers import (
    Serializer,
    SerializerProtocol,
    SerializationError,
    DeserializationError,
    DateTimeSerializer,
    DateSerializer,
    EnumSerializer,
    BaseSerializer,
    Serializable,
    ValidatedSerializer,
    field_metadata,
)

from contexts import (
    ValidationContextError,
    ValidationSession,
    validation_context,
    StrictValidationContext,
    SafeValidationContext,
    TransactionalValidationContext,
    transactional_validation,
    NestedValidationContext,
)

from iterators import (
    BatchValidationResult,
    StreamValidationResult,
    ValidationIteratorProtocol,
    BatchValidatorIterator,
    FilteredValidatorIterator,
    ChainedValidator,
    ParallelValidator,
    streaming_validator,
    batch_streaming_validator,
    paginated_validator,
)

from registry import (
    ValidatorRegistry,
    registry,
    register_validator,
    unregister_validator,
    get_validator,
    list_validators,
    ValidatorFactory,
    RegistryError,
    ValidatorNotFoundError,
    ValidatorAlreadyRegisteredError,
)


class UserRole(Enum):
    ADMIN = "admin"
    USER = "user"
    GUEST = "guest"


@dataclass
class Person:
    name: str
    age: int
    email: str
    is_active: bool = True


@dataclass
class User(Serializable):
    id: int
    username: str
    email: str
    role: UserRole = UserRole.USER


class TestValidatorProtocol(unittest.TestCase):
    def test_validator_protocol_runtime_checkable(self):
        validator = StringValidator(min_length=2)
        self.assertIsInstance(validator, ValidatorProtocol)

    def test_validator_protocol_interface(self):
        class CustomValidator:
            def validate(self, value: Any, field_name: str = "value") -> ValidationResult:
                return ValidationResult(is_valid=True)

            def __call__(self, value: Any, field_name: str = "value") -> ValidationResult:
                return self.validate(value, field_name)

        validator = CustomValidator()
        self.assertIsInstance(validator, ValidatorProtocol)

    def test_validator_protocol_validate_method(self):
        validator = EmailValidator()
        result = validator.validate("test@example.com")
        self.assertTrue(result.is_valid)

    def test_validator_protocol_call_method(self):
        validator = NumberValidator(min_value=0)
        result = validator(42)
        self.assertTrue(result.is_valid)


class TestCleanerProtocol(unittest.TestCase):
    def test_cleaner_protocol_runtime_checkable(self):
        cleaner = DataCleaner.strip_whitespace
        self.assertIsInstance(cleaner, CleanerProtocol)

    def test_cleaner_protocol_with_lambda(self):
        cleaner: CleanerProtocol[str, str] = lambda x: x.upper()
        self.assertIsInstance(cleaner, CleanerProtocol)

    def test_cleaner_protocol_behavior(self):
        cleaner: CleanerProtocol[str, int] = lambda x: int(x)
        result = cleaner("42")
        self.assertEqual(result, 42)


class TestBaseValidationError(unittest.TestCase):
    def test_base_validation_error_message(self):
        error = BaseValidationError(message="Test error", value=42, field_name="test_field")
        self.assertIn("Test error", str(error))
        self.assertEqual(error.message, "Test error")
        self.assertEqual(error.value, 42)
        self.assertEqual(error.field_name, "test_field")

    def test_base_validation_error_to_dict(self):
        error = BaseValidationError(message="Test", value="value", field_name="field")
        result = error.to_dict()
        self.assertEqual(result["message"], "Test")
        self.assertEqual(result["value"], "value")
        self.assertEqual(result["field_name"], "field")
        self.assertEqual(result["error_type"], "BaseValidationError")

    def test_type_validation_error(self):
        error = TypeValidationError(str, int, value=42, field_name="test")
        self.assertIn("str", str(error))
        self.assertIn("int", str(error))
        self.assertEqual(error.expected_type, str)
        self.assertEqual(error.actual_type, int)

    def test_value_validation_error(self):
        error = ValueValidationError(message="Invalid value", value=-1, field_name="age", rule="positive")
        self.assertIn("Invalid value", str(error))
        self.assertEqual(error.rule, "positive")

    def test_missing_field_error(self):
        error = MissingFieldError(field_name="username")
        self.assertIn("username", str(error))
        self.assertIn("missing", str(error).lower())

    def test_extra_field_error(self):
        error = ExtraFieldError(field_name="extra_field", value="unexpected")
        self.assertIn("extra_field", str(error))
        self.assertIn("unexpected", str(error).lower())

    def test_strict_mode_error(self):
        errors = [
            ValidationError(field="name", message="Too short", value="ab", rule="min_length"),
            ValidationError(field="email", message="Invalid format", value="bad", rule="email"),
        ]
        error = StrictModeError(errors)
        self.assertEqual(len(error.errors), 2)
        self.assertIn("2 errors", str(error))

    def test_strict_mode_error_from_base_errors(self):
        base_errors = [
            TypeValidationError(str, int, value=42),
            ValueValidationError(message="Invalid", value=-1),
        ]
        error = StrictModeError(base_errors)
        self.assertEqual(len(error.errors), 2)

    def test_strict_mode_error_to_dict(self):
        errors = [ValidationError(field="test", message="Error", value="val", rule="rule")]
        error = StrictModeError(errors)
        result = error.to_dict()
        self.assertIn("errors", result)
        self.assertEqual(len(result["errors"]), 1)


class TestTypeValidator(unittest.TestCase):
    def test_type_validator_valid(self):
        validator = TypeValidator(str)
        result = validator("test")
        self.assertTrue(result.is_valid)
        self.assertEqual(len(result.errors), 0)

    def test_type_validator_invalid(self):
        validator = TypeValidator(str)
        result = validator(42)
        self.assertFalse(result.is_valid)
        self.assertEqual(len(result.errors), 1)
        self.assertIn("str", result.errors[0].message)
        self.assertIn("int", result.errors[0].message)

    def test_type_validator_strict_mode(self):
        validator = TypeValidator(str, strict=True)
        with self.assertRaises(StrictModeError):
            validator(42)

    def test_type_validator_strict_mode_does_not_raise_on_valid(self):
        validator = TypeValidator(str, strict=True)
        result = validator("valid")
        self.assertTrue(result.is_valid)


class TestStringValidator(unittest.TestCase):
    def test_string_validator_basic(self):
        validator = StringValidator()
        self.assertTrue(validator("test").is_valid)
        self.assertTrue(validator("").is_valid)

    def test_string_validator_min_length(self):
        validator = StringValidator(min_length=3)
        self.assertTrue(validator("abc").is_valid)
        self.assertFalse(validator("ab").is_valid)

    def test_string_validator_max_length(self):
        validator = StringValidator(max_length=5)
        self.assertTrue(validator("abcde").is_valid)
        self.assertFalse(validator("abcdef").is_valid)

    def test_string_validator_allow_empty(self):
        validator = StringValidator(allow_empty=False)
        self.assertFalse(validator("").is_valid)
        self.assertFalse(validator("   ").is_valid)
        self.assertTrue(validator("a").is_valid)

    def test_string_validator_pattern(self):
        validator = StringValidator(pattern=r"^[a-z]+$")
        self.assertTrue(validator("abc").is_valid)
        self.assertFalse(validator("ABC").is_valid)
        self.assertFalse(validator("123").is_valid)

    def test_string_validator_combined(self):
        validator = StringValidator(
            min_length=3,
            max_length=10,
            pattern=r"^[a-z_]+$",
            allow_empty=False,
        )
        self.assertTrue(validator("valid_name").is_valid)
        self.assertFalse(validator("ab").is_valid)
        self.assertFalse(validator("InvalidName").is_valid)
        self.assertFalse(validator("").is_valid)


class TestNumberValidator(unittest.TestCase):
    def test_number_validator_basic(self):
        validator = NumberValidator()
        self.assertTrue(validator(42).is_valid)
        self.assertTrue(validator(3.14).is_valid)
        self.assertTrue(validator(-10).is_valid)
        self.assertTrue(validator(0).is_valid)

    def test_number_validator_rejects_bool(self):
        validator = NumberValidator()
        self.assertFalse(validator(True).is_valid)
        self.assertFalse(validator(False).is_valid)

    def test_number_validator_min_value(self):
        validator = NumberValidator(min_value=0)
        self.assertTrue(validator(0).is_valid)
        self.assertTrue(validator(10).is_valid)
        self.assertFalse(validator(-1).is_valid)

    def test_number_validator_max_value(self):
        validator = NumberValidator(max_value=100)
        self.assertTrue(validator(100).is_valid)
        self.assertTrue(validator(50).is_valid)
        self.assertFalse(validator(101).is_valid)

    def test_number_validator_allow_negative(self):
        validator = NumberValidator(allow_negative=False)
        self.assertFalse(validator(-1).is_valid)
        self.assertTrue(validator(0).is_valid)
        self.assertTrue(validator(1).is_valid)

    def test_number_validator_allow_zero(self):
        validator = NumberValidator(allow_zero=False)
        self.assertFalse(validator(0).is_valid)
        self.assertTrue(validator(1).is_valid)
        self.assertTrue(validator(-1).is_valid)

    def test_number_validator_range(self):
        validator = NumberValidator(min_value=0, max_value=100)
        self.assertTrue(validator(0).is_valid)
        self.assertTrue(validator(50).is_valid)
        self.assertTrue(validator(100).is_valid)
        self.assertFalse(validator(-1).is_valid)
        self.assertFalse(validator(101).is_valid)

    def test_number_validator_strict_mode(self):
        validator = NumberValidator(min_value=0, strict=True)
        with self.assertRaises(StrictModeError):
            validator(-1)


class TestEmailValidator(unittest.TestCase):
    def test_email_validator_valid(self):
        validator = EmailValidator()
        valid_emails = [
            "user@example.com",
            "user.name@example.co.uk",
            "user+tag@example.org",
            "USER@EXAMPLE.COM",
        ]
        for email in valid_emails:
            with self.subTest(email=email):
                self.assertTrue(validator(email).is_valid)

    def test_email_validator_invalid(self):
        validator = EmailValidator()
        invalid_emails = [
            "not-an-email",
            "user@",
            "@example.com",
            "user@.com",
            "",
            None,
        ]
        for email in invalid_emails:
            with self.subTest(email=email):
                self.assertFalse(validator(email).is_valid)


class TestPhoneValidator(unittest.TestCase):
    def test_phone_validator_valid_chinese(self):
        validator = PhoneValidator()
        valid_phones = [
            "13812345678",
            "13912345678",
            "15012345678",
            "18612345678",
        ]
        for phone in valid_phones:
            with self.subTest(phone=phone):
                self.assertTrue(validator(phone).is_valid)

    def test_phone_validator_with_prefix(self):
        validator = PhoneValidator()
        self.assertTrue(validator("+8613812345678").is_valid)
        self.assertTrue(validator("8613812345678").is_valid)

    def test_phone_validator_with_hyphens(self):
        validator = PhoneValidator()
        self.assertTrue(validator("010-12345678").is_valid)

    def test_phone_validator_invalid(self):
        validator = PhoneValidator()
        invalid_phones = [
            "12345",
            "123456789012",
            "abcdefghijk",
            "",
            None,
        ]
        for phone in invalid_phones:
            with self.subTest(phone=phone):
                self.assertFalse(validator(phone).is_valid)


class TestURLValidator(unittest.TestCase):
    def test_url_validator_valid(self):
        validator = URLValidator()
        valid_urls = [
            "http://example.com",
            "https://www.example.com/path?query=1",
            "ftp://files.example.com/data",
            "http://localhost:8080",
            "http://192.168.1.1:8080/api",
        ]
        for url in valid_urls:
            with self.subTest(url=url):
                self.assertTrue(validator(url).is_valid)

    def test_url_validator_invalid(self):
        validator = URLValidator()
        invalid_urls = [
            "not-a-url",
            "www.example.com",
            "http://",
            "",
            None,
        ]
        for url in invalid_urls:
            with self.subTest(url=url):
                self.assertFalse(validator(url).is_valid)


class TestIPValidator(unittest.TestCase):
    def test_ip_validator_ipv4(self):
        validator = IPValidator()
        valid_ipv4 = [
            "192.168.1.1",
            "127.0.0.1",
            "0.0.0.0",
            "255.255.255.255",
        ]
        for ip in valid_ipv4:
            with self.subTest(ip=ip):
                self.assertTrue(validator(ip).is_valid)

    def test_ip_validator_ipv6(self):
        validator = IPValidator()
        valid_ipv6 = [
            "2001:db8::1",
            "::1",
            "2001:0db8:85a3:0000:0000:8a2e:0370:7334",
        ]
        for ip in valid_ipv6:
            with self.subTest(ip=ip):
                self.assertTrue(validator(ip).is_valid)

    def test_ip_validator_ipv4_only(self):
        validator = IPValidator(ip_version=4)
        self.assertTrue(validator("192.168.1.1").is_valid)
        self.assertFalse(validator("2001:db8::1").is_valid)

    def test_ip_validator_ipv6_only(self):
        validator = IPValidator(ip_version=6)
        self.assertTrue(validator("2001:db8::1").is_valid)
        self.assertFalse(validator("192.168.1.1").is_valid)

    def test_ip_validator_invalid(self):
        validator = IPValidator()
        invalid_ips = [
            "256.256.256.256",
            "192.168.1",
            "not-an-ip",
            "",
            None,
        ]
        for ip in invalid_ips:
            with self.subTest(ip=ip):
                self.assertFalse(validator(ip).is_valid)


class TestEnumValidator(unittest.TestCase):
    def test_enum_validator_valid(self):
        validator = EnumValidator(UserRole)
        self.assertTrue(validator("admin").is_valid)
        self.assertTrue(validator("user").is_valid)
        self.assertTrue(validator("guest").is_valid)
        self.assertTrue(validator(UserRole.ADMIN).is_valid)

    def test_enum_validator_invalid(self):
        validator = EnumValidator(UserRole)
        self.assertFalse(validator("invalid").is_valid)
        self.assertFalse(validator(None).is_valid)
        self.assertFalse(validator("").is_valid)

    def test_enum_validator_strict_mode(self):
        validator = EnumValidator(UserRole, strict=True)
        with self.assertRaises(StrictModeError):
            validator("invalid")


class TestLengthValidator(unittest.TestCase):
    def test_length_validator_strings(self):
        validator = LengthValidator(min_length=2, max_length=5)
        self.assertTrue(validator("ab").is_valid)
        self.assertTrue(validator("abcde").is_valid)
        self.assertFalse(validator("a").is_valid)
        self.assertFalse(validator("abcdef").is_valid)

    def test_length_validator_lists(self):
        validator = LengthValidator(min_length=1, max_length=3)
        self.assertTrue(validator([1]).is_valid)
        self.assertTrue(validator([1, 2, 3]).is_valid)
        self.assertFalse(validator([]).is_valid)
        self.assertFalse(validator([1, 2, 3, 4]).is_valid)

    def test_length_validator_exact(self):
        validator = LengthValidator(exact_length=3)
        self.assertTrue(validator("abc").is_valid)
        self.assertTrue(validator([1, 2, 3]).is_valid)
        self.assertFalse(validator("ab").is_valid)
        self.assertFalse(validator("abcd").is_valid)

    def test_length_validator_invalid_type(self):
        validator = LengthValidator()
        self.assertFalse(validator(42).is_valid)


class TestRegexValidator(unittest.TestCase):
    def test_regex_validator_basic(self):
        validator = RegexValidator(r"^[a-z]+$")
        self.assertTrue(validator("abc").is_valid)
        self.assertFalse(validator("ABC").is_valid)
        self.assertFalse(validator("123").is_valid)

    def test_regex_validator_with_flags(self):
        validator = RegexValidator(r"^[a-z]+$", flags=re.IGNORECASE)
        self.assertTrue(validator("abc").is_valid)
        self.assertTrue(validator("ABC").is_valid)
        self.assertFalse(validator("123").is_valid)

    def test_regex_validator_non_string(self):
        validator = RegexValidator(r"^test$")
        self.assertFalse(validator(123).is_valid)
        self.assertFalse(validator(None).is_valid)


class TestListValidator(unittest.TestCase):
    def test_list_validator_basic(self):
        validator = ListValidator(min_length=1, max_length=3)
        self.assertTrue(validator([1, 2]).is_valid)
        self.assertFalse(validator([]).is_valid)
        self.assertFalse(validator([1, 2, 3, 4]).is_valid)

    def test_list_validator_not_list(self):
        validator = ListValidator()
        self.assertFalse(validator("not a list").is_valid)
        self.assertFalse(validator(123).is_valid)

    def test_list_validator_with_item_validator(self):
        validator = ListValidator(item_validator=EmailValidator())
        self.assertTrue(validator(["a@test.com", "b@test.com"]).is_valid)
        self.assertFalse(validator(["valid@test.com", "invalid"]).is_valid)

    def test_list_validator_item_error_details(self):
        validator = ListValidator(item_validator=NumberValidator(min_value=0))
        result = validator([1, -1, 2, -3])
        self.assertFalse(result.is_valid)
        self.assertEqual(len(result.errors), 2)


class TestDictValidator(unittest.TestCase):
    def test_dict_validator_basic(self):
        validator = DictValidator(
            field_validators={
                "name": StringValidator(min_length=2),
                "age": NumberValidator(min_value=0),
            }
        )
        self.assertTrue(validator({"name": "John", "age": 25}).is_valid)
        self.assertFalse(validator({"name": "J", "age": 25}).is_valid)
        self.assertFalse(validator({"name": "John", "age": -1}).is_valid)

    def test_dict_validator_not_dict(self):
        validator = DictValidator(field_validators={})
        self.assertFalse(validator("not a dict").is_valid)
        self.assertFalse(validator(123).is_valid)

    def test_dict_validator_required_fields(self):
        validator = DictValidator(
            field_validators={
                "name": StringValidator(),
                "email": EmailValidator(),
            },
            required_fields=["name", "email"],
        )
        self.assertTrue(validator({"name": "John", "email": "john@test.com"}).is_valid)
        self.assertFalse(validator({"name": "John"}).is_valid)

    def test_dict_validator_allow_extra(self):
        validator = DictValidator(
            field_validators={"name": StringValidator()},
            allow_extra=True,
        )
        self.assertTrue(validator({"name": "John", "extra": "field"}).is_valid)

    def test_dict_validator_no_extra(self):
        validator = DictValidator(
            field_validators={"name": StringValidator()},
            allow_extra=False,
        )
        self.assertFalse(validator({"name": "John", "extra": "field"}).is_valid)

    def test_dict_validator_nested(self):
        validator = DictValidator(
            field_validators={
                "user": DictValidator(
                    field_validators={
                        "name": StringValidator(min_length=2),
                        "email": EmailValidator(),
                    }
                ),
            }
        )
        valid_data = {"user": {"name": "John", "email": "john@test.com"}}
        invalid_data = {"user": {"name": "J", "email": "invalid"}}

        self.assertTrue(validator(valid_data).is_valid)
        self.assertFalse(validator(invalid_data).is_valid)


class TestDataCleaner(unittest.TestCase):
    def test_strip_whitespace_string(self):
        self.assertEqual(DataCleaner.strip_whitespace("  test  "), "test")
        self.assertEqual(DataCleaner.strip_whitespace("\ttest\n"), "test")

    def test_strip_whitespace_list(self):
        self.assertEqual(
            DataCleaner.strip_whitespace(["  a ", " b  ", "c"]),
            ["a", "b", "c"],
        )

    def test_strip_whitespace_dict(self):
        self.assertEqual(
            DataCleaner.strip_whitespace({"name": "  John  ", "email": " test@test.com "}),
            {"name": "John", "email": "test@test.com"},
        )

    def test_to_int(self):
        self.assertEqual(DataCleaner.to_int("42"), 42)
        self.assertEqual(DataCleaner.to_int(42), 42)
        self.assertEqual(DataCleaner.to_int("invalid"), None)
        self.assertEqual(DataCleaner.to_int("invalid", default=0), 0)

    def test_to_float(self):
        self.assertEqual(DataCleaner.to_float("3.14"), 3.14)
        self.assertEqual(DataCleaner.to_float(42), 42.0)
        self.assertEqual(DataCleaner.to_float("invalid"), None)

    def test_to_bool(self):
        self.assertTrue(DataCleaner.to_bool("true"))
        self.assertTrue(DataCleaner.to_bool("yes"))
        self.assertTrue(DataCleaner.to_bool("1"))
        self.assertFalse(DataCleaner.to_bool("false"))
        self.assertFalse(DataCleaner.to_bool("no"))
        self.assertFalse(DataCleaner.to_bool("0"))
        self.assertEqual(DataCleaner.to_bool(1), True)
        self.assertEqual(DataCleaner.to_bool(0), False)

    def test_apply_default(self):
        self.assertEqual(DataCleaner.apply_default(None, "default"), "default")
        self.assertEqual(DataCleaner.apply_default("", "default"), "default")
        self.assertEqual(DataCleaner.apply_default("   ", "default"), "default")
        self.assertEqual(DataCleaner.apply_default("value", "default"), "value")

    def test_mask_email(self):
        self.assertEqual(DataCleaner.mask_email("user@example.com"), "u**r@example.com")
        self.assertEqual(DataCleaner.mask_email("ab@test.com"), "a*@test.com")

    def test_mask_phone(self):
        self.assertEqual(DataCleaner.mask_phone("13812345678"), "138****5678")

    def test_mask_id_card(self):
        self.assertEqual(DataCleaner.mask_id_card("110101199001011234"), "110101********1234")

    def test_clean_batch(self):
        data = {
            "name": "  John Doe  ",
            "age": "25",
            "email": "  john@example.com  ",
        }
        rules = {
            "name": [DataCleaner.strip_whitespace],
            "age": [lambda x: DataCleaner.to_int(x, 0)],
            "email": [DataCleaner.strip_whitespace, DataCleaner.mask_email],
        }
        cleaned = DataCleaner.clean(data, rules)
        self.assertEqual(cleaned["name"], "John Doe")
        self.assertEqual(cleaned["age"], 25)
        self.assertEqual(cleaned["email"], "j**n@example.com")


class TestDecorators(unittest.TestCase):
    def test_validate_params_valid(self):
        @validate_params({
            "name": StringValidator(min_length=2),
            "age": NumberValidator(min_value=0),
        })
        def create_user(name: str, age: int) -> dict:
            return {"name": name, "age": age}

        result = create_user("John", 25)
        self.assertEqual(result, {"name": "John", "age": 25})

    def test_validate_params_invalid(self):
        @validate_params({
            "age": NumberValidator(min_value=0),
        })
        def process_age(age: int) -> int:
            return age * 2

        result = process_age(-1)
        self.assertIsNone(result)

    def test_validate_params_return_errors(self):
        @validate_params({
            "value": NumberValidator(min_value=0),
        }, return_errors=True)
        def process_value(value: int) -> int:
            return value * 2

        result, errors = process_value(-1)
        self.assertIsNone(result)
        self.assertGreater(len(errors), 0)

    def test_auto_validate_valid(self):
        @auto_validate({
            "username": StringValidator(min_length=3),
            "age": NumberValidator(min_value=18),
        })
        class User:
            def __init__(self, username: str, age: int):
                self.username = username
                self.age = age

        user = User("john_doe", 25)
        self.assertTrue(user.is_valid())

    def test_auto_validate_invalid(self):
        @auto_validate({
            "username": StringValidator(min_length=3),
        })
        class User:
            def __init__(self, username: str):
                self.username = username

        user = User("jd")
        self.assertFalse(user.is_valid())
        self.assertIn("username", user.get_validation_errors())

    def test_validate_method(self):
        class OrderService:
            @validate_method({
                "amount": NumberValidator(min_value=0.01),
            })
            def create_order(self, amount: float) -> dict:
                return {"amount": amount}

        service = OrderService()
        result = service.create_order(99.99)
        self.assertEqual(result["amount"], 99.99)

    def test_with_cleaning(self):
        @with_cleaning({
            "name": [DataCleaner.strip_whitespace],
            "age": [lambda x: DataCleaner.to_int(x, 0)],
        })
        def register(name: str, age: int) -> dict:
            return {"name": name, "age": age, "age_type": type(age).__name__}

        result = register("  John  ", "25")
        self.assertEqual(result["name"], "John")
        self.assertEqual(result["age"], 25)
        self.assertEqual(result["age_type"], "int")

    def test_lazy_validate_valid(self):
        @lazy_validate(EmailValidator(), "email")
        def send_email(email: str) -> str:
            return f"Sent to {email}"

        result, errors = send_email("valid@test.com")
        self.assertEqual(result, "Sent to valid@test.com")
        self.assertIsNone(errors)

    def test_lazy_validate_invalid(self):
        @lazy_validate(EmailValidator(), "email")
        def send_email(email: str) -> str:
            return f"Sent to {email}"

        result, errors = send_email("invalid")
        self.assertIsNone(result)
        self.assertIsNotNone(errors)


class TestSerializers(unittest.TestCase):
    def test_base_serializer_to_dict(self):
        person = Person(name="John", age=25, email="john@test.com")
        result = BaseSerializer.to_dict(person)
        self.assertEqual(result["name"], "John")
        self.assertEqual(result["age"], 25)
        self.assertEqual(result["email"], "john@test.com")
        self.assertTrue(result["is_active"])

    def test_base_serializer_to_dict_include(self):
        person = Person(name="John", age=25, email="john@test.com")
        result = BaseSerializer.to_dict(person, include=["name", "age"])
        self.assertIn("name", result)
        self.assertIn("age", result)
        self.assertNotIn("email", result)

    def test_base_serializer_to_dict_exclude(self):
        person = Person(name="John", age=25, email="john@test.com")
        result = BaseSerializer.to_dict(person, exclude=["email"])
        self.assertIn("name", result)
        self.assertIn("age", result)
        self.assertNotIn("email", result)

    def test_base_serializer_to_json(self):
        person = Person(name="John", age=25, email="john@test.com")
        json_str = BaseSerializer.to_json(person)
        result = json.loads(json_str)
        self.assertEqual(result["name"], "John")
        self.assertEqual(result["age"], 25)

    def test_base_serializer_from_dict(self):
        data = {"name": "Jane", "age": 30, "email": "jane@test.com"}
        person = BaseSerializer.from_dict(data, Person)
        self.assertEqual(person.name, "Jane")
        self.assertEqual(person.age, 30)
        self.assertEqual(person.email, "jane@test.com")

    def test_base_serializer_from_json(self):
        json_str = '{"name": "Jane", "age": 30, "email": "jane@test.com"}'
        person = BaseSerializer.from_json(json_str, Person)
        self.assertEqual(person.name, "Jane")
        self.assertEqual(person.age, 30)

    def test_serializable_to_dict(self):
        user = User(id=1, username="johndoe", email="john@test.com")
        result = user.to_dict()
        self.assertEqual(result["id"], 1)
        self.assertEqual(result["username"], "johndoe")

    def test_serializable_from_dict(self):
        data = {"id": 2, "username": "janedoe", "email": "jane@test.com", "role": "admin"}
        user = User.from_dict(data)
        self.assertEqual(user.id, 2)
        self.assertEqual(user.username, "janedoe")
        self.assertEqual(user.role, UserRole.ADMIN)

    def test_date_time_serializer(self):
        serializer = DateTimeSerializer("%Y-%m-%d %H:%M:%S")
        dt = datetime(2024, 6, 15, 10, 30, 0)
        serialized = serializer.serialize(dt)
        self.assertEqual(serialized, "2024-06-15 10:30:00")
        
        deserialized = serializer.deserialize("2024-06-15 10:30:00")
        self.assertEqual(deserialized, dt)

    def test_date_serializer(self):
        serializer = DateSerializer("%Y/%m/%d")
        d = date(2024, 6, 15)
        serialized = serializer.serialize(d)
        self.assertEqual(serialized, "2024/06/15")

    def test_enum_serializer(self):
        serializer = EnumSerializer(use_value=True)
        serialized = serializer.serialize(UserRole.ADMIN)
        self.assertEqual(serialized, "admin")

    def test_serialization_error(self):
        error = SerializationError(message="Failed to serialize", value={"test": "data"})
        self.assertIn("Failed to serialize", str(error))
        self.assertEqual(error.value, {"test": "data"})

    def test_deserialization_error(self):
        error = DeserializationError(message="Failed to deserialize", value="invalid")
        self.assertIn("Failed to deserialize", str(error))


class TestContexts(unittest.TestCase):
    def test_validation_session_basic(self):
        with ValidationSession() as session:
            result1 = session.validate("test@example.com", EmailValidator(), "email")
            result2 = session.validate(25, NumberValidator(min_value=0), "age")
            
            self.assertTrue(result1.is_valid)
            self.assertTrue(result2.is_valid)
            self.assertTrue(session.is_valid)
            self.assertEqual(len(session.errors), 0)

    def test_validation_session_with_errors(self):
        with ValidationSession() as session:
            session.validate("valid@test.com", EmailValidator(), "email1")
            session.validate("invalid", EmailValidator(), "email2")
            session.validate(-1, NumberValidator(min_value=0), "age")
            
            self.assertFalse(session.is_valid)
            self.assertEqual(len(session.errors), 2)

    def test_validation_session_stats(self):
        with ValidationSession(collect_stats=True) as session:
            session.validate("a@test.com", EmailValidator(), "email1")
            session.validate("invalid", EmailValidator(), "email2")
            session.validate("b@test.com", EmailValidator(), "email3")
            
            stats = session.stats
            self.assertEqual(stats.total_validations, 3)
            self.assertEqual(stats.passed, 2)
            self.assertEqual(stats.failed, 1)

    def test_strict_validation_context(self):
        with self.assertRaises(StrictModeError):
            with StrictValidationContext() as ctx:
                ctx.validate("invalid", EmailValidator(), "email")

    def test_safe_validation_context(self):
        errors_collected = []
        
        def handler(error):
            errors_collected.append(error)
        
        with SafeValidationContext(fallback_handler=handler) as ctx:
            ctx.validate("invalid", EmailValidator(), "email")
            ctx.validate("valid@test.com", EmailValidator(), "email2")
        
        self.assertEqual(len(errors_collected), 1)
        self.assertFalse(ctx.is_valid)

    def test_transactional_validation_commit(self):
        class TempObject:
            def __init__(self):
                self.value = 0
        
        obj = TempObject()
        
        with TransactionalValidationContext() as ctx:
            ctx.track(obj)
            obj.value = 100
            ctx.validate("valid@test.com", EmailValidator(), "email")
            ctx.commit()
        
        self.assertEqual(obj.value, 100)
        self.assertTrue(ctx._committed)

    def test_transactional_validation_rollback(self):
        class TempObject:
            def __init__(self):
                self.value = 0
        
        obj = TempObject()
        obj.value = 50
        
        with self.assertRaises(StrictModeError):
            with TransactionalValidationContext(strict=True) as ctx:
                ctx.track(obj)
                obj.value = 100
                ctx.validate("invalid", EmailValidator(), "email")
        
        self.assertEqual(obj.value, 50)

    def test_nested_validation_context(self):
        with NestedValidationContext("root") as root:
            root.validate("root@test.com", EmailValidator(), "root_email")
            
            with root.create_child("child1") as child1:
                child1.validate("invalid", EmailValidator(), "child1_email")
            
            with root.create_child("child2") as child2:
                child2.validate("child2@test.com", EmailValidator(), "child2_email")
        
        self.assertFalse(root.is_valid)
        self.assertEqual(len(root.all_errors), 1)
        
        error_tree = root.get_error_tree()
        self.assertEqual(error_tree.name, "root")
        self.assertEqual(len(error_tree.children), 2)

    def test_validation_context_helper(self):
        with validation_context() as ctx:
            ctx.validate("test@test.com", EmailValidator(), "email")
        
        self.assertTrue(ctx.is_valid)


class TestIterators(unittest.TestCase):
    def test_batch_validator_iterator_valid(self):
        items = [
            {"name": "John", "age": 25},
            {"name": "Jane", "age": 30},
        ]
        validator = {
            "name": StringValidator(min_length=2),
            "age": NumberValidator(min_value=0),
        }
        iterator = BatchValidatorIterator(items, validator)
        
        results = list(iterator)
        self.assertEqual(len(results), 2)
        self.assertTrue(all(r.is_valid for r in results))
        self.assertEqual(iterator.valid_count, 2)
        self.assertEqual(iterator.invalid_count, 0)

    def test_batch_validator_iterator_invalid(self):
        items = [
            {"name": "John", "age": 25},
            {"name": "J", "age": -1},
            {"name": "Jane", "age": 30},
        ]
        validator = {
            "name": StringValidator(min_length=2),
            "age": NumberValidator(min_value=0),
        }
        iterator = BatchValidatorIterator(items, validator)
        
        results = list(iterator)
        self.assertEqual(iterator.valid_count, 2)
        self.assertEqual(iterator.invalid_count, 1)

    def test_batch_validator_iterator_progress(self):
        items = [{"name": f"User {i}"} for i in range(10)]
        validator = {"name": StringValidator(min_length=1)}
        iterator = BatchValidatorIterator(items, validator, batch_size=3)
        
        self.assertEqual(iterator.progress, 0.0)
        
        for _ in range(5):
            next(iterator)
        
        self.assertGreater(iterator.progress, 0)
        self.assertLess(iterator.progress, 100)
        
        list(iterator)
        self.assertEqual(iterator.progress, 100.0)

    def test_filtered_validator_iterator(self):
        items = [
            {"name": "John", "age": 25},
            {"name": "J", "age": -1},
            {"name": "Jane", "age": 30},
        ]
        validator = {
            "name": StringValidator(min_length=2),
            "age": NumberValidator(min_value=0),
        }
        base_iterator = BatchValidatorIterator(items, validator)
        filtered = FilteredValidatorIterator(
            base_iterator,
            filter_func=lambda r: not r.is_valid
        )
        
        invalid_results = list(filtered)
        self.assertEqual(len(invalid_results), 1)

    def test_chained_validator(self):
        validator = ChainedValidator([
            StringValidator(min_length=5),
            RegexValidator(r"^[a-z_]+$"),
        ])
        
        self.assertTrue(validator("valid_name").is_valid)
        self.assertFalse(validator("ab").is_valid)
        self.assertFalse(validator("InvalidName").is_valid)

    def test_chained_validator_stop_on_error(self):
        validator = ChainedValidator([
            StringValidator(min_length=5),
            RegexValidator(r"^[a-z_]+$"),
        ], stop_on_error=True)
        
        result = validator("ab")
        self.assertFalse(result.is_valid)
        self.assertEqual(len(result.errors), 1)

    def test_chained_validator_continue_on_error(self):
        validator = ChainedValidator([
            StringValidator(min_length=5),
            RegexValidator(r"^[a-z_]+$"),
        ], stop_on_error=False)
        
        result = validator("AB")
        self.assertFalse(result.is_valid)
        self.assertEqual(len(result.errors), 2)

    def test_streaming_validator(self):
        def data_generator():
            yield "user1@test.com"
            yield "invalid"
            yield "user2@test.com"
        
        results = list(streaming_validator(data_generator(), EmailValidator()))
        
        self.assertEqual(len(results), 3)
        valid_count = sum(1 for r in results if r.is_valid)
        self.assertEqual(valid_count, 2)

    def test_streaming_validator_yield_invalid_only(self):
        def data_generator():
            yield "user1@test.com"
            yield "invalid"
            yield "user2@test.com"
            yield "bad-email"
        
        results = list(streaming_validator(
            data_generator(),
            EmailValidator(),
            yield_invalid_only=True
        ))
        
        self.assertEqual(len(results), 2)
        self.assertFalse(any(r.is_valid for r in results))

    def test_batch_streaming_validator(self):
        def data_generator():
            for i in range(5):
                if i % 2 == 0:
                    yield f"user{i}@test.com"
                else:
                    yield f"invalid-{i}"
        
        batches = list(batch_streaming_validator(
            data_generator(),
            EmailValidator(),
            batch_size=2
        ))
        
        self.assertEqual(len(batches), 3)
        self.assertEqual(sum(len(b) for b in batches), 5)

    def test_paginated_validator(self):
        pages_data = [
            [{"name": "Page1 User1"}, {"name": "Page1 User2"}],
            [{"name": "Page2 User1"}],
        ]
        
        def page_getter(page_num):
            if page_num < len(pages_data):
                return pages_data[page_num], page_num < len(pages_data) - 1
            return [], False
        
        validator = {"name": StringValidator(min_length=1)}
        results = list(paginated_validator(page_getter, validator, start_page=0))
        
        self.assertEqual(len(results), 3)
        self.assertTrue(all(r.is_valid for r in results))

    def test_validation_iterator_protocol(self):
        items = [{"name": "Test"}]
        validator = {"name": StringValidator()}
        iterator = BatchValidatorIterator(items, validator)
        
        self.assertIsInstance(iterator, ValidationIteratorProtocol)


class TestRegistry(unittest.TestCase):
    def setUp(self):
        self.test_registry = ValidatorRegistry(auto_register_builtin=True)

    def test_registry_auto_register_builtin(self):
        self.assertIn("email", self.test_registry)
        self.assertIn("string", self.test_registry)
        self.assertIn("number", self.test_registry)
        self.assertIn("phone", self.test_registry)
        self.assertIn("url", self.test_registry)
        self.assertIn("ip", self.test_registry)
        self.assertIn("enum", self.test_registry)
        self.assertIn("length", self.test_registry)
        self.assertIn("regex", self.test_registry)
        self.assertIn("list", self.test_registry)
        self.assertIn("dict", self.test_registry)
        self.assertIn("type", self.test_registry)

    def test_registry_list_names(self):
        names = self.test_registry.list_names()
        self.assertIn("email", names)
        self.assertIn("number", names)

    def test_registry_list_by_category(self):
        basic = self.test_registry.list_by_category("basic")
        self.assertIn("string", basic)
        self.assertIn("number", basic)
        
        format_category = self.test_registry.list_by_category("format")
        self.assertIn("email", format_category)
        self.assertIn("phone", format_category)

    def test_registry_list_by_tag(self):
        tagged = self.test_registry.list_by_tag("format")
        self.assertIn("email", tagged)
        self.assertIn("url", tagged)

    def test_registry_categories(self):
        categories = self.test_registry.categories()
        self.assertIn("basic", categories)
        self.assertIn("format", categories)
        self.assertIn("collection", categories)

    def test_registry_tags(self):
        tags = self.test_registry.tags()
        self.assertIn("basic", tags)
        self.assertIn("format", tags)
        self.assertIn("collection", tags)

    def test_registry_create_validator(self):
        validator = self.test_registry.create("email")
        self.assertIsInstance(validator, EmailValidator)
        
        result = validator.validate("test@example.com")
        self.assertTrue(result.is_valid)

    def test_registry_create_with_args(self):
        validator = self.test_registry.create("number", min_value=0, max_value=100)
        
        self.assertTrue(validator.validate(50).is_valid)
        self.assertFalse(validator.validate(-1).is_valid)
        self.assertFalse(validator.validate(101).is_valid)

    def test_registry_validate(self):
        result = self.test_registry.validate("email", "test@example.com")
        self.assertTrue(result.is_valid)
        
        result = self.test_registry.validate("email", "invalid")
        self.assertFalse(result.is_valid)

    def test_registry_register_custom(self):
        class CustomValidator(Validator[str]):
            def validate(self, value: str, field_name: str = "value") -> ValidationResult:
                if value == "special":
                    return ValidationResult(is_valid=True)
                return ValidationResult(
                    is_valid=False,
                    errors=[ValidationError(
                        field=field_name,
                        message="Must be 'special'",
                        value=value,
                        rule="custom",
                    )]
                )

        self.test_registry.register(
            name="custom_special",
            validator=CustomValidator,
            description="Custom validator for 'special' value",
            category="custom",
            tags=["custom", "special"],
        )
        
        self.assertIn("custom_special", self.test_registry)
        
        validator = self.test_registry.create("custom_special")
        self.assertTrue(validator.validate("special").is_valid)
        self.assertFalse(validator.validate("other").is_valid)

    def test_registry_register_factory(self):
        factory = ValidatorFactory(
            StringValidator,
            default_kwargs={"min_length": 5},
        )
        
        self.test_registry.register(
            name="factory_min5",
            validator=factory,
            category="custom",
        )
        
        validator = self.test_registry.create("factory_min5")
        self.assertTrue(validator.validate("abcde").is_valid)
        self.assertFalse(validator.validate("abcd").is_valid)

    def test_registry_register_decorator(self):
        @register_validator(
            name="decorated_validator",
            description="Test decorator",
            category="custom",
        )
        class DecoratedValidator(Validator[str]):
            def validate(self, value: str, field_name: str = "value") -> ValidationResult:
                return ValidationResult(is_valid=True)

        self.assertIn("decorated_validator", registry)
        self.addCleanup(lambda: unregister_validator("decorated_validator"))

    def test_registry_unregister(self):
        class TempValidator(Validator[str]):
            def validate(self, value: str, field_name: str = "value") -> ValidationResult:
                return ValidationResult(is_valid=True)

        self.test_registry.register("temp_validator", TempValidator)
        self.assertIn("temp_validator", self.test_registry)
        
        self.test_registry.unregister("temp_validator")
        self.assertNotIn("temp_validator", self.test_registry)

    def test_registry_unregister_nonexistent(self):
        result = self.test_registry.unregister("nonexistent")
        self.assertFalse(result)

    def test_registry_already_registered(self):
        class TempValidator(Validator[str]):
            def validate(self, value: str, field_name: str = "value") -> ValidationResult:
                return ValidationResult(is_valid=True)

        self.test_registry.register("temp", TempValidator)
        
        with self.assertRaises(ValidatorAlreadyRegisteredError):
            self.test_registry.register("temp", TempValidator)

    def test_registry_already_registered_overwrite(self):
        class ValidatorV1(Validator[str]):
            def validate(self, value: str, field_name: str = "value") -> ValidationResult:
                return ValidationResult(is_valid=True)

        class ValidatorV2(Validator[str]):
            def validate(self, value: str, field_name: str = "value") -> ValidationResult:
                return ValidationResult(is_valid=False)

        self.test_registry.register("versioned", ValidatorV1)
        self.test_registry.register("versioned", ValidatorV2, overwrite=True)
        
        validator = self.test_registry.create("versioned")
        self.assertFalse(validator.validate("test").is_valid)

    def test_registry_not_found(self):
        with self.assertRaises(ValidatorNotFoundError):
            self.test_registry.get("nonexistent_validator")

    def test_registry_get_validator_helper(self):
        registration = get_validator("email")
        self.assertEqual(registration.name, "email")
        self.assertEqual(registration.category, "format")

    def test_registry_list_validators_helper(self):
        all_validators = list_validators()
        self.assertIn("email", all_validators)
        
        format_validators = list_validators(category="format")
        self.assertIn("email", format_validators)
        self.assertIn("phone", format_validators)
        
        basic_validators = list_validators(tag="basic")
        self.assertIn("string", basic_validators)

    def test_registry_len(self):
        count = len(self.test_registry)
        self.assertGreater(count, 0)

    def test_registry_iter(self):
        names = list(self.test_registry)
        self.assertIn("email", names)
        self.assertIn("number", names)

    def test_registry_getitem(self):
        registration = self.test_registry["email"]
        self.assertEqual(registration.name, "email")

    def test_registry_clear(self):
        class TempValidator(Validator[str]):
            def validate(self, value: str, field_name: str = "value") -> ValidationResult:
                return ValidationResult(is_valid=True)

        self.test_registry.register("temp_custom", TempValidator)
        self.assertIn("temp_custom", self.test_registry)
        
        self.test_registry.clear(include_builtin=False)
        self.assertNotIn("temp_custom", self.test_registry)
        self.assertIn("email", self.test_registry)

    def test_registry_clear_include_builtin(self):
        self.test_registry.clear(include_builtin=True)
        self.assertEqual(len(self.test_registry), 0)

    def test_validator_factory(self):
        factory = ValidatorFactory(
            NumberValidator,
            default_kwargs={"min_value": 0, "max_value": 100},
        )
        
        validator = factory()
        self.assertTrue(validator.validate(50).is_valid)
        self.assertFalse(validator.validate(-1).is_valid)
        
        validator2 = factory(min_value=50)
        self.assertFalse(validator2.validate(25).is_valid)
        self.assertTrue(validator2.validate(75).is_valid)

    def test_registry_error_to_dict(self):
        error = RegistryError(message="Test error", validator_name="test", value="data")
        result = error.to_dict()
        self.assertEqual(result["message"], "Test error")
        self.assertEqual(result["validator_name"], "test")
        self.assertEqual(result["value"], "data")
        self.assertEqual(result["error_type"], "RegistryError")


class TestGenericTypes(unittest.TestCase):
    def test_validation_result_generic(self):
        result: ValidationResult[str] = ValidationResult(is_valid=True, validated_value="test")
        self.assertEqual(result.validated_value, "test")

    def test_validation_error_generic(self):
        error: ValidationError[str] = ValidationError(
            field="test",
            message="Test error",
            value="invalid_value",
            rule="test_rule",
        )
        self.assertEqual(error.value, "invalid_value")

    def test_batch_validation_result_generic(self):
        result: BatchValidationResult[Dict[str, Any]] = BatchValidationResult(
            index=0,
            item={"name": "test"},
            result=ValidationResult(is_valid=True),
        )
        self.assertEqual(result.item["name"], "test")

    def test_stream_validation_result_generic(self):
        result: StreamValidationResult[str] = StreamValidationResult(
            item="test@example.com",
            result=ValidationResult(is_valid=True),
            item_index=0,
        )
        self.assertEqual(result.item, "test@example.com")


class TestIntegration(unittest.TestCase):
    def test_complete_validation_flow(self):
        user_data = {
            "username": "  john_doe  ",
            "email": "  john@example.com  ",
            "age": "25",
            "phone": "13812345678",
        }
        
        clean_rules = {
            "username": [DataCleaner.strip_whitespace],
            "email": [DataCleaner.strip_whitespace],
            "age": [lambda x: DataCleaner.to_int(x, 0)],
        }
        cleaned = DataCleaner.clean(user_data, clean_rules)
        
        validator = DictValidator({
            "username": StringValidator(min_length=3, max_length=20),
            "email": EmailValidator(),
            "age": NumberValidator(min_value=18, max_value=100),
            "phone": PhoneValidator(),
        })
        
        result = validator.validate(cleaned)
        self.assertTrue(result.is_valid)

    def test_serialize_deserialize_round_trip(self):
        original = Person(name="John", age=25, email="john@test.com")
        
        serialized = BaseSerializer.to_dict(original)
        deserialized = BaseSerializer.from_dict(serialized, Person)
        
        self.assertEqual(deserialized.name, original.name)
        self.assertEqual(deserialized.age, original.age)
        self.assertEqual(deserialized.email, original.email)

    def test_context_with_iterator(self):
        items = [
            {"name": "User 1", "email": "user1@test.com"},
            {"name": "U2", "email": "invalid"},
            {"name": "User 3", "email": "user3@test.com"},
        ]
        
        with ValidationSession() as session:
            validator = {
                "name": StringValidator(min_length=3),
                "email": EmailValidator(),
            }
            results = session.validate_batch(items, validator)
            
            self.assertEqual(len(results), 3)
            self.assertFalse(session.is_valid)

    def test_protocol_compliance(self):
        def validate_with_protocol(
            validator: ValidatorProtocol[Any],
            value: Any,
        ) -> bool:
            result = validator.validate(value)
            return result.is_valid
        
        email_validator = EmailValidator()
        self.assertTrue(validate_with_protocol(email_validator, "test@test.com"))
        self.assertFalse(validate_with_protocol(email_validator, "invalid"))

    def test_registry_with_protocol(self):
        validator = registry.create("email")
        self.assertIsInstance(validator, ValidatorProtocol)


if __name__ == "__main__":
    unittest.main(verbosity=2)
