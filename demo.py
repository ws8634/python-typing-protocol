import sys
from dataclasses import dataclass, field
from datetime import datetime, date
from enum import Enum
from typing import List, Optional, Dict, Any
import json

from validators import (
    Validator, ValidationResult, ValidationError, StrictModeError,
    ValidatorProtocol, CleanerProtocol,
    TypeValidator, StringValidator, NumberValidator,
    EmailValidator, PhoneValidator, URLValidator, IPValidator,
    EnumValidator, LengthValidator, RegexValidator,
    ListValidator, DictValidator, DataCleaner,
    BaseValidationError, TypeValidationError, ValueValidationError,
    MissingFieldError, ExtraFieldError
)

from serializers import SerializerProtocol

from registry import (
    registry, register_validator, get_validator, list_validators,
    ValidatorRegistry, ValidatorFactory,
    ValidatorNotFoundError, ValidatorAlreadyRegisteredError
)

from decorators import (
    validate_params, auto_validate, validate_method,
    with_cleaning, lazy_validate
)

from serializers import (
    BaseSerializer, Serializable, ValidatedSerializer,
    DateTimeSerializer, DateSerializer, EnumSerializer,
    field_metadata
)

from contexts import (
    ValidationSession, validation_context,
    StrictValidationContext, SafeValidationContext,
    TransactionalValidationContext, transactional_validation,
    NestedValidationContext
)

from iterators import (
    BatchValidatorIterator, FilteredValidatorIterator,
    BatchValidationResult, StreamValidationResult,
    streaming_validator, batch_streaming_validator,
    paginated_validator, ChainedValidator, ParallelValidator
)


class UserRole(Enum):
    ADMIN = "admin"
    USER = "user"
    GUEST = "guest"


def print_section(title: str) -> None:
    print("\n" + "=" * 80)
    print(f"  {title}")
    print("=" * 80)


def print_subsection(title: str) -> None:
    print("\n  " + "-" * 60)
    print(f"  {title}")
    print("  " + "-" * 60)


def demo_basic_validators() -> None:
    print_section("一、基础校验器演示")
    
    print_subsection("1.1 类型校验 (TypeValidator)")
    type_validator = TypeValidator(str)
    
    test_values = ["hello", 123, None, True, [1, 2, 3]]
    for val in test_values:
        result = type_validator(val)
        status = "✓ 通过" if result.is_valid else "✗ 失败"
        print(f"    校验值: {repr(val):20} -> {status}")
        if not result.is_valid:
            for err in result.errors:
                print(f"      错误: {err.message}")
    
    print_subsection("1.2 字符串校验 (StringValidator)")
    str_validator = StringValidator(
        min_length=3,
        max_length=10,
        allow_empty=False
    )
    
    test_strings = ["hello", "", "ab", "this is a very long string", "Python"]
    for s in test_strings:
        result = str_validator(s, "test_string")
        status = "✓ 通过" if result.is_valid else "✗ 失败"
        print(f"    校验值: {repr(s):20} -> {status}")
        if not result.is_valid:
            for err in result.errors:
                print(f"      错误: {err.message}")
    
    print_subsection("1.3 数字范围校验 (NumberValidator)")
    num_validator = NumberValidator(
        min_value=0,
        max_value=100,
        allow_negative=False,
        allow_zero=True
    )
    
    test_numbers = [0, 50, 100, -5, 150, "invalid"]
    for num in test_numbers:
        result = num_validator(num, "test_number")
        status = "✓ 通过" if result.is_valid else "✗ 失败"
        print(f"    校验值: {repr(num):20} -> {status}")
        if not result.is_valid:
            for err in result.errors:
                print(f"      错误: {err.message}")
    
    print_subsection("1.4 邮箱校验 (EmailValidator)")
    email_validator = EmailValidator()
    
    test_emails = [
        "user@example.com",
        "admin@company.co.uk",
        "invalid-email",
        "user@",
        "@example.com"
    ]
    for email in test_emails:
        result = email_validator(email)
        status = "✓ 通过" if result.is_valid else "✗ 失败"
        print(f"    邮箱: {email:30} -> {status}")
    
    print_subsection("1.5 手机号校验 (PhoneValidator)")
    phone_validator = PhoneValidator()
    
    test_phones = [
        "13812345678",
        "+8613912345678",
        "010-12345678",
        "123456",
        "invalid-phone"
    ]
    for phone in test_phones:
        result = phone_validator(phone)
        status = "✓ 通过" if result.is_valid else "✗ 失败"
        print(f"    手机号: {phone:20} -> {status}")
    
    print_subsection("1.6 URL校验 (URLValidator)")
    url_validator = URLValidator()
    
    test_urls = [
        "https://www.example.com",
        "http://localhost:8080/api",
        "ftp://files.example.com/data",
        "not-a-url",
        "www.example.com"
    ]
    for url in test_urls:
        result = url_validator(url)
        status = "✓ 通过" if result.is_valid else "✗ 失败"
        print(f"    URL: {url:40} -> {status}")
    
    print_subsection("1.7 IP地址校验 (IPValidator)")
    ip_v4_validator = IPValidator(ip_version=4)
    ip_v6_validator = IPValidator(ip_version=6)
    
    test_ips = [
        ("192.168.1.1", "IPv4"),
        ("127.0.0.1", "IPv4"),
        ("2001:db8::1", "IPv6"),
        ("256.256.256.256", "无效"),
        ("not-an-ip", "无效")
    ]
    
    for ip, desc in test_ips:
        result4 = ip_v4_validator(ip)
        result6 = ip_v6_validator(ip)
        status4 = "✓ IPv4" if result4.is_valid else "✗ IPv4"
        status6 = "✓ IPv6" if result6.is_valid else "✗ IPv6"
        print(f"    IP: {ip:20} ({desc:10}) -> {status4}, {status6}")
    
    print_subsection("1.8 枚举校验 (EnumValidator)")
    enum_validator = EnumValidator(UserRole)
    
    test_roles = ["admin", "user", "guest", "superuser", None]
    for role in test_roles:
        result = enum_validator(role, "user_role")
        status = "✓ 通过" if result.is_valid else "✗ 失败"
        print(f"    角色: {repr(role):15} -> {status}")
        if not result.is_valid:
            for err in result.errors:
                print(f"      错误: {err.message}")
    
    print_subsection("1.9 长度校验 (LengthValidator)")
    len_validator = LengthValidator(min_length=2, max_length=5)
    
    test_lengths = [[1, 2], [1], [1, 2, 3, 4, 5, 6], "ab", "a", "abcdef"]
    for item in test_lengths:
        result = len_validator(item, "test_item")
        status = "✓ 通过" if result.is_valid else "✗ 失败"
        print(f"    长度校验: {repr(item):20} -> {status}")
    
    print_subsection("1.10 正则校验 (RegexValidator)")
    regex_validator = RegexValidator(r'^[A-Z]{2}-\d{4}$')
    
    test_codes = ["AB-1234", "XY-9999", "ab-1234", "ABC-1234", "AB-123"]
    for code in test_codes:
        result = regex_validator(code, "product_code")
        status = "✓ 通过" if result.is_valid else "✗ 失败"
        print(f"    正则校验: {code:15} -> {status}")


def demo_data_cleaning() -> None:
    print_section("二、数据清洗演示")
    
    print_subsection("2.1 去空格 (strip_whitespace)")
    dirty_strings = [
        "  hello world  ",
        "\t\t tab separated \n",
        {"name": "  John  ", "email": "  john@example.com  "},
        ["  apple ", " banana  ", " cherry "]
    ]
    
    for dirty in dirty_strings:
        cleaned = DataCleaner.strip_whitespace(dirty)
        print(f"    原始: {repr(dirty)}")
        print(f"    清洗: {repr(cleaned)}")
        print()
    
    print_subsection("2.2 类型转换 (to_int, to_float, to_bool)")
    test_values = ["123", "45.6", "true", "false", "yes", "no", "invalid", None]
    
    print("    to_int 转换:")
    for val in test_values:
        result = DataCleaner.to_int(val, default=-1)
        print(f"      {repr(val):15} -> {result}")
    
    print("\n    to_float 转换:")
    for val in test_values:
        result = DataCleaner.to_float(val, default=0.0)
        print(f"      {repr(val):15} -> {result}")
    
    print("\n    to_bool 转换:")
    for val in test_values:
        result = DataCleaner.to_bool(val, default=None)
        print(f"      {repr(val):15} -> {result}")
    
    print_subsection("2.3 默认值处理 (apply_default)")
    empty_values = [None, "", "   ", "valid_value", 0, False]
    
    print("    默认值 'N/A' 处理:")
    for val in empty_values:
        result = DataCleaner.apply_default(val, "N/A")
        print(f"      {repr(val):15} -> {repr(result)}")
    
    print_subsection("2.4 数据脱敏")
    print("    邮箱脱敏:")
    emails = ["user@example.com", "admin@company.org", "ab@test.cn"]
    for email in emails:
        masked = DataCleaner.mask_email(email)
        print(f"      {email:30} -> {masked}")
    
    print("\n    手机号脱敏:")
    phones = ["13812345678", "+8613912345678", "021-12345678"]
    for phone in phones:
        masked = DataCleaner.mask_phone(phone)
        print(f"      {phone:20} -> {masked}")
    
    print("\n    身份证脱敏:")
    id_cards = ["110101199001011234", "310101198505055678"]
    for id_card in id_cards:
        masked = DataCleaner.mask_id_card(id_card)
        print(f"      {id_card:20} -> {masked}")
    
    print_subsection("2.5 批量清洗 (clean)")
    dirty_data = {
        "name": "  John Doe  ",
        "age": "25",
        "email": "  john@example.com  ",
        "phone": "13812345678"
    }
    
    clean_rules = {
        "name": [DataCleaner.strip_whitespace],
        "age": [lambda x: DataCleaner.to_int(x, 0)],
        "email": [DataCleaner.strip_whitespace, DataCleaner.mask_email],
        "phone": [DataCleaner.mask_phone]
    }
    
    cleaned_data = DataCleaner.clean(dirty_data, clean_rules)
    print(f"    原始数据: {dirty_data}")
    print(f"    清洗数据: {cleaned_data}")


def demo_decorators() -> None:
    print_section("三、装饰器演示")
    
    print_subsection("3.1 函数参数校验装饰器 (validate_params)")
    
    @validate_params({
        "name": StringValidator(min_length=2, max_length=50),
        "age": NumberValidator(min_value=0, max_value=150),
        "email": EmailValidator()
    })
    def create_user(name: str, age: int, email: str) -> dict:
        return {"name": name, "age": age, "email": email}
    
    print("    测试有效参数:")
    try:
        result = create_user("张三", 25, "zhangsan@example.com")
        print(f"      ✓ 成功: {result}")
    except Exception as e:
        print(f"      ✗ 失败: {e}")
    
    print("\n    测试无效参数 (年龄为负):")
    try:
        result = create_user("李四", -5, "lisi@example.com")
        print(f"      结果: {result}")
    except StrictModeError as e:
        print(f"      非严格模式，不抛出异常")
    except Exception as e:
        print(f"      ✗ 失败: {e}")
    
    print("\n    测试带 return_errors 的装饰器:")
    
    @validate_params({
        "value": NumberValidator(min_value=0),
    }, return_errors=True)
    def process_number(value: int) -> int:
        return value * 2
    
    result, errors = process_number(-10)
    if errors:
        print(f"      返回错误列表: {[str(e) for e in errors]}")
    else:
        print(f"      结果: {result}")
    
    print_subsection("3.2 类属性自动校验装饰器 (auto_validate)")
    
    @auto_validate({
        "username": StringValidator(min_length=3, max_length=20),
        "email": EmailValidator(),
        "age": NumberValidator(min_value=18, max_value=100)
    })
    class User:
        def __init__(self, username: str, email: str, age: int):
            self.username = username
            self.email = email
            self.age = age
        
        def __repr__(self):
            return f"User(username={self.username!r}, email={self.email!r}, age={self.age})"
    
    print("    创建有效用户:")
    try:
        user = User("john_doe", "john@example.com", 25)
        print(f"      ✓ 成功: {user}")
        print(f"      校验状态: {user.is_valid()}")
    except Exception as e:
        print(f"      ✗ 失败: {e}")
    
    print("\n    创建无效用户 (用户名太短):")
    try:
        user = User("jd", "john@example.com", 25)
        print(f"      创建结果: {user}")
        print(f"      校验状态: {user.is_valid()}")
        print(f"      错误信息: {user.get_validation_errors()}")
    except StrictModeError as e:
        print(f"      非严格模式，不抛出异常")
    
    print("\n    测试属性赋值时校验:")
    try:
        user = User("valid_user", "valid@example.com", 30)
        print(f"      初始状态: {user}")
        print(f"      尝试设置无效年龄 (10):")
        user.age = 10
        print(f"      校验状态: {user.is_valid()}")
        print(f"      错误信息: {user.get_validation_errors()}")
    except Exception as e:
        print(f"      错误: {e}")
    
    print_subsection("3.3 方法参数校验装饰器 (validate_method)")
    
    class OrderService:
        @validate_method({
            "order_id": StringValidator(min_length=8, max_length=20),
            "amount": NumberValidator(min_value=0.01, max_value=1000000)
        })
        def create_order(self, order_id: str, amount: float) -> dict:
            return {"order_id": order_id, "amount": amount, "status": "created"}
    
    service = OrderService()
    print("    创建有效订单:")
    try:
        result = service.create_order("ORD-2024-001", 99.99)
        print(f"      ✓ 成功: {result}")
    except Exception as e:
        print(f"      ✗ 失败: {e}")
    
    print("\n    创建无效订单 (金额为负):")
    try:
        result = service.create_order("ORD-2024-002", -50.0)
        print(f"      结果: {result}")
    except StrictModeError as e:
        print(f"      非严格模式")
    
    print_subsection("3.4 数据清洗装饰器 (with_cleaning)")
    
    @with_cleaning({
        "name": [DataCleaner.strip_whitespace],
        "age": [lambda x: DataCleaner.to_int(x, 0)],
        "email": [DataCleaner.strip_whitespace]
    })
    def register_user(name: str, age: int, email: str) -> dict:
        return {"name": name, "age": age, "email": email, "type": type(age).__name__}
    
    print("    测试带清洗的装饰器:")
    result = register_user("  Alice Smith  ", "28", "  alice@example.com  ")
    print(f"      清洗后结果: {result}")
    
    print_subsection("3.5 延迟校验装饰器 (lazy_validate)")
    
    @lazy_validate(EmailValidator(), "email")
    def send_email(email: str) -> str:
        return f"发送邮件到: {email}"
    
    print("    测试延迟校验装饰器:")
    
    result, errors = send_email("valid@example.com")
    if errors:
        print(f"      错误: {errors}")
    else:
        print(f"      成功: {result}")
    
    result, errors = send_email("invalid-email")
    if errors:
        print(f"      返回错误: {[str(e) for e in errors]}")
    else:
        print(f"      成功: {result}")


def demo_serializers() -> None:
    print_section("四、序列化与反序列化演示")
    
    print_subsection("4.1 对象转字典 (to_dict)")
    
    @dataclass
    class Person:
        name: str
        age: int
        email: str
        is_active: bool = True
    
    person = Person(
        name="张三",
        age=30,
        email="zhangsan@example.com",
        is_active=True
    )
    
    print(f"    原始对象: {person}")
    dict_result = BaseSerializer.to_dict(person)
    print(f"    转字典: {dict_result}")
    
    print("\n    包含和排除字段:")
    dict_include = BaseSerializer.to_dict(person, include=["name", "age"])
    print(f"      包含 [name, age]: {dict_include}")
    
    dict_exclude = BaseSerializer.to_dict(person, exclude=["email"])
    print(f"      排除 [email]: {dict_exclude}")
    
    print_subsection("4.2 对象转 JSON (to_json)")
    
    json_result = BaseSerializer.to_json(person, indent=2)
    print("    JSON 输出:")
    for line in json_result.split("\n"):
        print(f"      {line}")
    
    print_subsection("4.3 嵌套对象序列化")
    
    @dataclass
    class Address:
        city: str
        street: str
        zip_code: str
    
    @dataclass
    class Employee:
        name: str
        age: int
        address: Address
        tags: List[str]
    
    employee = Employee(
        name="李四",
        age=35,
        address=Address(city="北京", street="朝阳区建国路", zip_code="100022"),
        tags=["开发", "Python", "后端"]
    )
    
    print(f"    原始对象: {employee}")
    nested_dict = BaseSerializer.to_dict(employee)
    print(f"    嵌套序列化: {json.dumps(nested_dict, ensure_ascii=False, indent=2)}")
    
    print_subsection("4.4 自定义序列化器")
    
    @dataclass
    class Event:
        title: str
        event_date: date
        created_at: datetime
        status: UserRole = field(default=UserRole.USER)
    
    event = Event(
        title="技术分享会",
        event_date=date(2024, 6, 15),
        created_at=datetime(2024, 6, 1, 10, 30, 0),
        status=UserRole.ADMIN
    )
    
    custom_serializers = {
        "event_date": DateSerializer("%Y/%m/%d"),
        "created_at": DateTimeSerializer("%Y-%m-%d %H:%M:%S")
    }
    
    print(f"    原始日期: {event.event_date}, {event.created_at}")
    custom_dict = BaseSerializer.to_dict(event, field_serializers=custom_serializers)
    print(f"    自定义序列化: {custom_dict}")
    
    print_subsection("4.5 字典转对象 (from_dict)")
    
    user_data = {
        "name": "王五",
        "age": 28,
        "email": "wangwu@example.com"
    }
    
    print(f"    原始字典: {user_data}")
    person_obj = BaseSerializer.from_dict(user_data, Person)
    print(f"    转对象: {person_obj}")
    print(f"    对象类型: {type(person_obj).__name__}")
    print(f"    name 属性: {person_obj.name}")
    print(f"    age 属性: {person_obj.age}")
    
    print_subsection("4.6 JSON 转对象 (from_json)")
    
    json_str = '''
    {
        "name": "赵六",
        "age": 32,
        "email": "zhaoliu@example.com",
        "is_active": false
    }
    '''
    
    print(f"    原始 JSON:")
    for line in json_str.strip().split("\n"):
        print(f"      {line}")
    
    person_from_json = BaseSerializer.from_json(json_str, Person)
    print(f"\n    转对象: {person_from_json}")
    
    print_subsection("4.7 使用 Serializable 基类")
    
    @dataclass
    class Product(Serializable):
        id: int
        name: str
        price: float
        category: str
        in_stock: bool = True
    
    product = Product(
        id=1001,
        name="笔记本电脑",
        price=5999.99,
        category="电子设备"
    )
    
    print(f"    使用 Serializable 基类:")
    print(f"      to_dict(): {product.to_dict()}")
    print(f"      to_json(): {product.to_json()}")
    
    new_product_data = {"id": 1002, "name": "无线鼠标", "price": 99.0, "category": "配件"}
    new_product = Product.from_dict(new_product_data)
    print(f"      from_dict(): {new_product}")
    
    print_subsection("4.8 带验证的序列化 (ValidatedSerializer)")
    
    field_validators = {
        "name": StringValidator(min_length=2),
        "price": NumberValidator(min_value=0.01)
    }
    
    print("    有效数据序列化:")
    valid_product = {"name": "键盘", "price": 299.0}
    try:
        result = ValidatedSerializer.validate_and_serialize(
            Product(1, "键盘", 299.0, "配件"),
            field_validators=field_validators
        )
        print(f"      ✓ 成功: {result}")
    except Exception as e:
        print(f"      ✗ 失败: {e}")
    
    print("\n    反序列化并验证:")
    valid_data = {"id": 5, "name": "显示器", "price": 1599.0, "category": "显示设备"}
    try:
        obj = ValidatedSerializer.deserialize_and_validate(
            valid_data,
            Product,
            field_validators=field_validators
        )
        print(f"      ✓ 成功: {obj}")
    except Exception as e:
        print(f"      ✗ 失败: {e}")


def demo_contexts() -> None:
    print_section("五、上下文管理器演示")
    
    print_subsection("5.1 基础验证上下文 (ValidationSession)")
    
    print("    创建验证会话:")
    with ValidationSession(strict=False, auto_clean=True) as session:
        print("      会话开始...")
        
        result1 = session.validate(
            "test@example.com",
            EmailValidator(),
            "user_email"
        )
        print(f"      邮箱验证: {'✓ 通过' if result1.is_valid else '✗ 失败'}")
        
        result2 = session.validate(
            25,
            NumberValidator(min_value=0, max_value=100),
            "age"
        )
        print(f"      年龄验证: {'✓ 通过' if result2.is_valid else '✗ 失败'}")
        
        result3 = session.validate(
            "invalid-email",
            EmailValidator(),
            "bad_email"
        )
        print(f"      无效邮箱: {'✓ 通过' if result3.is_valid else '✗ 失败'}")
        
        print(f"\n      会话状态:")
        print(f"        是否有效: {session.is_valid}")
        print(f"        错误数量: {len(session.errors)}")
        for err in session.errors:
            print(f"          - {err}")
        
        print(f"\n      统计信息: {session.stats}")
    
    print("\n    验证上下文结束")
    
    print_subsection("5.2 使用便捷上下文管理器 (validation_context)")
    
    with validation_context(strict=False, collect_stats=True) as ctx:
        print("      验证多个字段...")
        
        ctx.validate("user@domain.com", EmailValidator(), "email")
        ctx.validate("13812345678", PhoneValidator(), "phone")
        ctx.validate("https://example.com", URLValidator(), "url")
        ctx.validate(-10, NumberValidator(min_value=0), "negative")
        
        print(f"      统计: {ctx.stats}")
        print(f"      错误: {[str(e) for e in ctx.errors]}")
    
    print_subsection("5.3 严格模式上下文 (StrictValidationContext)")
    
    print("    测试严格模式 (遇到错误立即抛出):")
    try:
        with StrictValidationContext() as ctx:
            print("      验证第一个有效字段...")
            ctx.validate("valid@example.com", EmailValidator(), "email1")
            print("      ✓ 第一个通过")
            
            print("      验证第二个无效字段...")
            ctx.validate("invalid", EmailValidator(), "email2")
            print("      ✓ 第二个通过")  # 不会执行到这里
    except StrictModeError as e:
        print(f"      ✗ 捕获到 StrictModeError:")
        for err in e.errors:
            print(f"        - {err}")
    
    print_subsection("5.4 安全验证上下文 (SafeValidationContext)")
    
    def log_error(error: ValidationError) -> None:
        print(f"        [日志记录] 错误: {error.message}")
    
    print("    测试安全上下文 (带回退处理):")
    with SafeValidationContext(fallback_handler=log_error) as ctx:
        ctx.validate("good@example.com", EmailValidator(), "email1")
        ctx.validate("bad-email", EmailValidator(), "email2")
        ctx.validate("another-bad", EmailValidator(), "email3")
        
        print(f"      最终状态: 有效={ctx.is_valid}, 错误数={len(ctx.errors)}")
    
    print_subsection("5.5 事务性验证上下文 (TransactionalValidationContext)")
    
    print("    测试事务性上下文 (支持回滚):")
    
    class TempObject:
        def __init__(self):
            self.value = 0
            self.name = ""
        
        def __repr__(self):
            return f"TempObject(value={self.value}, name={self.name!r})"
    
    obj = TempObject()
    obj.value = 100
    obj.name = "初始值"
    
    print(f"      对象初始状态: {obj}")
    
    try:
        with TransactionalValidationContext(strict=True) as ctx:
            print(f"      进入事务...")
            ctx.track(obj)
            
            obj.value = 200
            obj.name = "修改值"
            print(f"      修改后: {obj}")
            
            print("      验证有效数据...")
            ctx.validate("valid@test.com", EmailValidator(), "email")
            print("      ✓ 验证通过")
            
            print("      提交事务...")
            ctx.commit()
            print(f"      ✓ 提交后: {obj}")
            
    except Exception as e:
        print(f"      ✗ 异常: {e}")
        print(f"      回滚后: {obj}")
    
    print("\n    测试事务回滚场景:")
    obj2 = TempObject()
    obj2.value = 50
    obj2.name = "测试2"
    
    print(f"      对象初始状态: {obj2}")
    
    try:
        with TransactionalValidationContext(strict=True) as ctx:
            ctx.track(obj2)
            
            obj2.value = 999
            obj2.name = "将被回滚"
            print(f"      修改后: {obj2}")
            
            print("      验证无效数据 (将触发回滚)...")
            ctx.validate("not-an-email", EmailValidator(), "bad_email")
            
    except StrictModeError as e:
        print(f"      ✗ 触发 StrictModeError")
        print(f"      回滚后: {obj2}")
    
    print_subsection("5.6 嵌套验证上下文 (NestedValidationContext)")
    
    print("    测试嵌套上下文:")
    
    with NestedValidationContext("根上下文", strict=False) as root_ctx:
        print(f"      进入: {root_ctx.name}")
        
        root_ctx.validate("root@example.com", EmailValidator(), "root_email")
        
        with root_ctx.create_child("子上下文1") as child1:
            print(f"        进入: {child1.name}")
            child1.validate("child1@test.com", EmailValidator(), "child1_email")
            child1.validate("invalid", EmailValidator(), "child1_bad")
        
        with root_ctx.create_child("子上下文2") as child2:
            print(f"        进入: {child2.name}")
            child2.validate("child2@test.com", EmailValidator(), "child2_email")
        
        print(f"\n      整体有效性: {root_ctx.is_valid}")
        print(f"      所有错误数: {len(root_ctx.all_errors)}")
        
        print(f"\n      错误树结构:")
        error_tree = root_ctx.get_error_tree()
        print(json.dumps(error_tree.to_dict(), indent=2, ensure_ascii=False))


def demo_iterators() -> None:
    print_section("六、迭代器与生成器演示")
    
    print_subsection("6.1 批量验证迭代器 (BatchValidatorIterator)")
    
    test_users = [
        {"name": "张三", "email": "zhangsan@example.com", "age": 25},
        {"name": "李四", "email": "invalid-email", "age": 30},
        {"name": "王五", "email": "wangwu@example.com", "age": 150},
        {"name": "赵六", "email": "zhaoliu@example.com", "age": 28},
        {"name": "", "email": "test@example.com", "age": 35},
    ]
    
    field_validators = {
        "name": StringValidator(min_length=2, max_length=20, allow_empty=False),
        "email": EmailValidator(),
        "age": NumberValidator(min_value=0, max_value=120)
    }
    
    print("    创建迭代器，批量验证用户数据:")
    iterator = BatchValidatorIterator(
        items=test_users,
        validator=field_validators,
        batch_size=2,
        auto_clean=True
    )
    
    print("    逐一遍历验证结果:")
    for batch_result in iterator:
        status = "✓ 通过" if batch_result.is_valid else "✗ 失败"
        print(f"      索引 {batch_result.index}: {status}")
        if not batch_result.is_valid:
            for err in batch_result.errors:
                print(f"        - 错误: {err}")
    
    print(f"\n    最终统计:")
    print(f"      总数: {iterator.stats.total}")
    print(f"      通过: {iterator.stats.valid}")
    print(f"      失败: {iterator.stats.invalid}")
    print(f"      进度: {iterator.progress:.1f}%")
    
    print_subsection("6.2 分批处理 (process_batch)")
    
    iterator2 = BatchValidatorIterator(
        items=test_users,
        validator=field_validators,
        batch_size=2
    )
    
    print("    按批次处理:")
    batch_num = 1
    while True:
        batch = iterator2.process_batch()
        if not batch:
            break
        
        valid_count = sum(1 for r in batch if r.is_valid)
        print(f"      批次 {batch_num}: {len(batch)} 项, 通过 {valid_count}")
        for r in batch:
            status = "✓" if r.is_valid else "✗"
            print(f"        {status} 索引 {r.index}: {r.item}")
        batch_num += 1
    
    print_subsection("6.3 过滤迭代器 (FilteredValidatorIterator)")
    
    iterator3 = BatchValidatorIterator(items=test_users, validator=field_validators)
    filtered = FilteredValidatorIterator(
        iterator=iterator3,
        filter_func=lambda x: not x.is_valid
    )
    
    print("    只显示验证失败的项:")
    for result in filtered:
        print(f"      失败项 {result.index}: {result.item}")
        for err in result.errors:
            print(f"        - {err}")
    
    print_subsection("6.4 流式验证生成器 (streaming_validator)")
    
    def data_generator():
        test_emails = [
            "user1@example.com",
            "invalid-email",
            "user2@example.com",
            "bad@",
            "user3@test.org"
        ]
        for email in test_emails:
            yield email
    
    print("    使用生成器进行流式验证:")
    
    gen = streaming_validator(
        data_stream=data_generator(),
        validator=EmailValidator(),
        auto_clean=True
    )
    
    total = 0
    valid = 0
    for result in gen:
        total += 1
        if result.is_valid:
            valid += 1
            status = "✓"
        else:
            status = "✗"
        print(f"      {status} 项 {result.item_index}: {result.item!r}")
        if not result.is_valid:
            for err in result.errors:
                print(f"        - {err}")
    
    print(f"\n    流式验证统计: 总数={total}, 通过={valid}")
    
    print_subsection("6.5 分批流式验证 (batch_streaming_validator)")
    
    def large_data_generator():
        for i in range(15):
            if i % 3 == 0:
                yield f"user{i}@example.com"
            else:
                yield f"invalid-{i}"
    
    print("    分批流式验证 (每批5个):")
    
    batch_gen = batch_streaming_validator(
        data_stream=large_data_generator(),
        validator=EmailValidator(),
        batch_size=5,
        auto_clean=True
    )
    
    batch_num = 1
    for batch in batch_gen:
        valid_count = sum(1 for r in batch if r.is_valid)
        print(f"      批次 {batch_num}: {len(batch)} 项, 有效={valid_count}")
        for r in batch:
            status = "✓" if r.is_valid else "✗"
            print(f"        {status} {r.item!r}")
        batch_num += 1
    
    print_subsection("6.6 分页验证生成器 (paginated_validator)")
    
    pages_data = [
        [{"name": "页1用户1", "age": 25}, {"name": "页1用户2", "age": 30}],
        [{"name": "页2用户1", "age": -5}, {"name": "页2用户2", "age": 40}],
        [{"name": "页3用户1", "age": 35}]
    ]
    
    def page_getter(page_num: int):
        if page_num < len(pages_data):
            return pages_data[page_num], page_num < len(pages_data) - 1
        return [], False
    
    page_validators = {
        "name": StringValidator(min_length=2),
        "age": NumberValidator(min_value=0)
    }
    
    print("    分页验证:")
    
    page_gen = paginated_validator(
        page_getter=page_getter,
        validator=page_validators,
        start_page=0,
        auto_clean=True
    )
    
    for result in page_gen:
        status = "✓" if result.is_valid else "✗"
        print(f"      {status} 页{result.stream_position} 项{result.item_index}: {result.item}")
        if not result.is_valid:
            for err in result.errors:
                print(f"        - {err}")
    
    print_subsection("6.7 链式验证器 (ChainedValidator)")
    
    chained = ChainedValidator(
        validators=[
            StringValidator(min_length=5, max_length=20),
            RegexValidator(r'^[a-zA-Z0-9_]+$'),
        ],
        stop_on_error=True,
        strict=False
    )
    
    test_values = ["valid_user", "ab", "has spaces", "good_user_123"]
    
    print("    链式验证 (先长度，再格式):")
    for val in test_values:
        result = chained(val, "username")
        status = "✓ 通过" if result.is_valid else "✗ 失败"
        print(f"      {val:20} -> {status}")
        if not result.is_valid:
            for err in result.errors:
                print(f"        - {err.message}")
    
    print_subsection("6.8 并行验证器 (ParallelValidator)")
    
    large_test_data = [
        {"email": f"user{i}@example.com" if i % 2 == 0 else f"invalid-{i}"}
        for i in range(10)
    ]
    
    print("    并行验证 (10条数据):")
    
    parallel = ParallelValidator(
        validator={"email": EmailValidator()},
        max_workers=4,
        auto_clean=True
    )
    
    results = parallel.validate_parallel(large_test_data)
    
    valid_count = sum(1 for r in results if r.is_valid)
    print(f"      总数: {len(results)}, 有效: {valid_count}")
    
    for r in results[:5]:
        status = "✓" if r.is_valid else "✗"
        print(f"        {status} 索引{r.index}: {r.item}")
    print("        ...")


def demo_protocol_and_type_safety() -> None:
    print_section("八、Protocol 接口与类型安全演示")

    print_subsection("8.1 ValidatorProtocol - 结构子类型 (Structural Subtyping)")

    print("    ValidatorProtocol 定义了校验器接口:")
    print("      - validate(value, field_name) -> ValidationResult")
    print("      - __call__(value, field_name) -> ValidationResult")
    print()

    print("    验证内置校验器实现了 ValidatorProtocol:")
    email_validator = EmailValidator()
    number_validator = NumberValidator(min_value=0)

    print(f"      EmailValidator 是 ValidatorProtocol 实例: {isinstance(email_validator, ValidatorProtocol)}")
    print(f"      NumberValidator 是 ValidatorProtocol 实例: {isinstance(number_validator, ValidatorProtocol)}")
    print()

    print("    自定义类实现 ValidatorProtocol (无需继承):")

    class CustomUsernameValidator:
        def validate(self, value: str, field_name: str = "value") -> ValidationResult:
            if not isinstance(value, str):
                return ValidationResult(
                    is_valid=False,
                    errors=[ValidationError(
                        field=field_name,
                        message="必须是字符串类型",
                        value=value,
                        rule="type"
                    )]
                )
            if len(value) < 3:
                return ValidationResult(
                    is_valid=False,
                    errors=[ValidationError(
                        field=field_name,
                        message="长度至少3个字符",
                        value=value,
                        rule="min_length"
                    )]
                )
            return ValidationResult(is_valid=True, validated_value=value)

        def __call__(self, value: str, field_name: str = "value") -> ValidationResult:
            return self.validate(value, field_name)

    custom_validator = CustomUsernameValidator()
    print(f"      CustomUsernameValidator 是 ValidatorProtocol 实例: {isinstance(custom_validator, ValidatorProtocol)}")

    print("\n    使用 Protocol 类型注解的函数:")

    def check_value(validator: ValidatorProtocol[str], value: str, field_name: str = "value") -> str:
        result = validator.validate(value, field_name)
        if result.is_valid:
            return f"✓ 校验通过: {value}"
        return f"✗ 校验失败: {[e.message for e in result.errors]}"

    test_values = ["valid_user", "ab", 123]
    for val in test_values:
        result = check_value(custom_validator, str(val) if isinstance(val, int) else val)
        print(f"      {repr(val)} -> {result}")

    print_subsection("8.2 CleanerProtocol - 清洗器接口")

    print("    CleanerProtocol 定义了数据清洗器接口:")
    print("      - __call__(value) -> transformed_value")
    print()

    print("    验证 DataCleaner 方法实现了 CleanerProtocol:")
    print(f"      DataCleaner.strip_whitespace 是 CleanerProtocol 实例: {isinstance(DataCleaner.strip_whitespace, CleanerProtocol)}")
    print()

    print("    定义带泛型类型注解的清洗器:")

    def safe_to_int(value: Any, default: int = 0) -> int:
        try:
            return int(value)
        except (ValueError, TypeError):
            return default

    int_cleaner: CleanerProtocol[Any, int] = lambda x: safe_to_int(x, 0)
    print(f"      int_cleaner 是 CleanerProtocol 实例: {isinstance(int_cleaner, CleanerProtocol)}")
    print(f"      int_cleaner('42') = {int_cleaner('42')}")
    print(f"      int_cleaner('invalid') = {int_cleaner('invalid')}")

    print_subsection("8.3 SerializerProtocol - 序列化器接口")

    print("    SerializerProtocol 定义了序列化器接口:")
    print("      - serialize(value) -> serialized_form")
    print("      - deserialize(value) -> original_form")
    print()

    print("    验证内置序列化器实现了 SerializerProtocol:")
    dt_serializer = DateTimeSerializer("%Y-%m-%d %H:%M:%S")
    print(f"      DateTimeSerializer 是 SerializerProtocol 实例: {isinstance(dt_serializer, SerializerProtocol)}")

    print("\n    自定义序列化器实现 SerializerProtocol:")

    class PriceSerializer:
        def serialize(self, value: float) -> str:
            return f"${value:.2f}"

        def deserialize(self, value: str) -> float:
            cleaned = value.replace("$", "").replace(",", "")
            return float(cleaned)

    price_serializer = PriceSerializer()
    print(f"      PriceSerializer 是 SerializerProtocol 实例: {isinstance(price_serializer, SerializerProtocol)}")

    original = 99.99
    serialized = price_serializer.serialize(original)
    deserialized = price_serializer.deserialize(serialized)
    print(f"      原始值: {original}")
    print(f"      序列化: {serialized}")
    print(f"      反序列化: {deserialized}")

    print_subsection("8.4 统一异常体系")

    print("    异常继承结构:")
    print("      BaseValidationError")
    print("        ├── TypeValidationError")
    print("        ├── ValueValidationError")
    print("        ├── MissingFieldError")
    print("        ├── ExtraFieldError")
    print("        └── StrictModeError")
    print()

    print("    使用 isinstance 进行异常捕获:")

    try:
        raise TypeValidationError(expected_type=str, actual_type=int, value=42, field_name="username")
    except BaseValidationError as e:
        print(f"      捕获到 BaseValidationError: {e.message}")
        print(f"      详细信息: {e.to_dict()}")

    print("\n    继承自定义异常:")

    class PasswordStrengthError(ValueValidationError):
        def __init__(self, value: str, field_name: str = "password"):
            super().__init__(
                message="密码强度不足，需要包含大小写字母和数字",
                value=value,
                field_name=field_name,
                rule="password_strength"
            )
            self.min_length = 8
            self.require_uppercase = True
            self.require_lowercase = True
            self.require_digit = True

    try:
        raise PasswordStrengthError(value="weak", field_name="password")
    except ValueValidationError as e:
        print(f"      捕获到 ValueValidationError: {e.message}")
        print(f"      rule: {e.rule}")

    print_subsection("8.5 插件式注册器 (ValidatorRegistry)")

    print("    全局注册器已内置校验器:")
    all_validators = list_validators()
    print(f"      总数: {len(all_validators)}")
    print(f"      名称: {sorted(all_validators)}")
    print()

    print("    按分类查看:")
    basic = list_validators(category="basic")
    format_category = list_validators(category="format")
    collection = list_validators(category="collection")
    print(f"      basic: {sorted(basic)}")
    print(f"      format: {sorted(format_category)}")
    print(f"      collection: {sorted(collection)}")
    print()

    print("    使用注册器创建校验器:")
    email_v = registry.create("email")
    result = email_v.validate("test@example.com")
    print(f"      registry.create('email') 结果: {'✓ 通过' if result.is_valid else '✗ 失败'}")

    number_v = registry.create("number", min_value=0, max_value=100)
    print(f"      registry.create('number', min_value=0, max_value=100)")
    print(f"        validate(50): {'✓ 通过' if number_v.validate(50).is_valid else '✗ 失败'}")
    print(f"        validate(150): {'✓ 通过' if number_v.validate(150).is_valid else '✗ 失败'}")

    print("\n    注册自定义校验器:")

    class PasswordStrengthValidator(Validator[str]):
        def __init__(self, min_length: int = 8, strict: bool = False):
            super().__init__(strict=strict)
            self.min_length = min_length

        def validate(self, value: str, field_name: str = "password") -> ValidationResult:
            errors = []
            if not isinstance(value, str):
                errors.append(ValidationError(
                    field=field_name,
                    message="密码必须是字符串",
                    value=value,
                    rule="type"
                ))
                return ValidationResult(is_valid=False, errors=errors)

            if len(value) < self.min_length:
                errors.append(ValidationError(
                    field=field_name,
                    message=f"密码长度至少 {self.min_length} 个字符",
                    value=value,
                    rule="min_length"
                ))
            if not any(c.isupper() for c in value):
                errors.append(ValidationError(
                    field=field_name,
                    message="密码需要包含大写字母",
                    value=value,
                    rule="uppercase"
                ))
            if not any(c.islower() for c in value):
                errors.append(ValidationError(
                    field=field_name,
                    message="密码需要包含小写字母",
                    value=value,
                    rule="lowercase"
                ))
            if not any(c.isdigit() for c in value):
                errors.append(ValidationError(
                    field=field_name,
                    message="密码需要包含数字",
                    value=value,
                    rule="digit"
                ))

            return ValidationResult(
                is_valid=len(errors) == 0,
                errors=errors,
                validated_value=value if len(errors) == 0 else None
            )

    registry.register(
        name="password_strength",
        validator=PasswordStrengthValidator,
        description="密码强度校验器",
        category="security",
        tags=["password", "security", "validation"]
    )
    print("      已注册 'password_strength' 校验器")

    pwd_validator = registry.create("password_strength", min_length=8)
    test_passwords = ["weak", "StrongPass1", "NoDigits", "nodigits123"]
    for pwd in test_passwords:
        result = pwd_validator.validate(pwd)
        status = "✓ 通过" if result.is_valid else "✗ 失败"
        print(f"      {pwd!r:15} -> {status}")
        if not result.is_valid:
            for err in result.errors:
                print(f"          - {err.message}")

    print("\n    使用装饰器注册校验器:")

    @register_validator(
        name="hex_color",
        description="十六进制颜色码校验器",
        category="format",
        tags=["color", "format", "hex"]
    )
    class HexColorValidator(Validator[str]):
        def validate(self, value: str, field_name: str = "value") -> ValidationResult:
            if not isinstance(value, str):
                return ValidationResult(
                    is_valid=False,
                    errors=[ValidationError(
                        field=field_name,
                        message="颜色码必须是字符串",
                        value=value,
                        rule="type"
                    )]
                )
            import re
            pattern = r'^#([A-Fa-f0-9]{6}|[A-Fa-f0-9]{3})$'
            if not re.match(pattern, value):
                return ValidationResult(
                    is_valid=False,
                    errors=[ValidationError(
                        field=field_name,
                        message="无效的十六进制颜色码",
                        value=value,
                        rule="hex_color"
                    )]
                )
            return ValidationResult(is_valid=True, validated_value=value)

    print("      已使用装饰器注册 'hex_color' 校验器")

    color_validator = registry.create("hex_color")
    test_colors = ["#FF5733", "#fff", "#invalid", "123456"]
    for color in test_colors:
        result = color_validator.validate(color)
        status = "✓ 通过" if result.is_valid else "✗ 失败"
        print(f"      {color!r:12} -> {status}")

    print("\n    使用 ValidatorFactory 创建带默认参数的校验器:")

    positive_number_factory = ValidatorFactory(
        NumberValidator,
        default_kwargs={"min_value": 0, "allow_negative": False}
    )

    registry.register(
        name="positive_number",
        validator=positive_number_factory,
        description="非负数字校验器",
        category="basic",
        tags=["number", "positive"]
    )

    positive_v = registry.create("positive_number")
    test_numbers = [0, 100, -5, 3.14]
    for num in test_numbers:
        result = positive_v.validate(num)
        status = "✓ 通过" if result.is_valid else "✗ 失败"
        print(f"      {num!r:8} -> {status}")

    print("\n    注销校验器:")
    registry.unregister("password_strength")
    registry.unregister("hex_color")
    registry.unregister("positive_number")
    print("      已注销自定义校验器")

    print_subsection("8.6 泛型类型注解示例")

    print("    ValidationResult 泛型:")
    result_str: ValidationResult[str] = ValidationResult(
        is_valid=True,
        validated_value="test_value"
    )
    print(f"      result_str.validated_value: {result_str.validated_value!r}")
    print(f"      result_str.is_valid: {result_str.is_valid}")

    print("\n    BatchValidationResult 泛型:")
    batch_result: BatchValidationResult[Dict[str, Any]] = BatchValidationResult(
        index=0,
        item={"name": "张三", "age": 25},
        result=ValidationResult(is_valid=True)
    )
    print(f"      batch_result.item['name']: {batch_result.item['name']!r}")

    print("\n    Validator 基类泛型:")
    str_validator: Validator[str] = StringValidator(min_length=2)
    result = str_validator("hello")
    print(f"      Validator[str] 校验 'hello': {'✓ 通过' if result.is_valid else '✗ 失败'}")

    print_subsection("8.7 完整类型安全流程示例")

    print("    演示完整的类型安全数据处理流程:")
    print("    " + "-" * 50)

    @dataclass
    class UserRegistration:
        username: str
        email: str
        age: int
        password: str

    print("\n    步骤1: 定义带类型注解的校验器字典:")

    registration_validators: Dict[str, ValidatorProtocol[Any]] = {
        "username": StringValidator(min_length=3, max_length=20),
        "email": EmailValidator(),
        "age": NumberValidator(min_value=18, max_value=120),
        "password": registry.create("password_strength", min_length=8)
            if "password_strength" in registry
            else StringValidator(min_length=8)
    }

    print("      校验器字典类型: Dict[str, ValidatorProtocol[Any]]")

    print("\n    步骤2: 定义带类型注解的清洗规则:")

    clean_rules: Dict[str, List[CleanerProtocol[Any, Any]]] = {
        "username": [DataCleaner.strip_whitespace],
        "email": [DataCleaner.strip_whitespace],
        "age": [lambda x: DataCleaner.to_int(x, 0)],
    }

    print("      清洗规则类型: Dict[str, List[CleanerProtocol[Any, Any]]]")

    print("\n    步骤3: 处理用户输入数据:")

    raw_data = {
        "username": "  john_doe  ",
        "email": "  john@example.com  ",
        "age": "25",
        "password": "StrongPass123"
    }

    print(f"      原始数据: {raw_data}")

    cleaned_data = DataCleaner.clean(raw_data, clean_rules)
    print(f"      清洗后: {cleaned_data}")

    print("\n    步骤4: 验证清洗后的数据:")

    dict_validator = DictValidator(
        field_validators=registration_validators,
        required_fields=["username", "email", "age", "password"]
    )

    result = dict_validator.validate(cleaned_data)

    if result.is_valid:
        print("      ✓ 所有验证通过!")
        user = UserRegistration(**cleaned_data)
        print(f"      创建用户对象: {user}")
    else:
        print("      ✗ 验证失败:")
        for err in result.errors:
            print(f"        - {err.field}: {err.message}")

    if "password_strength" in registry:
        registry.unregister("password_strength")


def demo_advanced_features() -> None:
    print_section("七、高级特性演示")
    
    print_subsection("7.1 嵌套数据校验")
    
    nested_validator = DictValidator(
        field_validators={
            "user": DictValidator(
                field_validators={
                    "name": StringValidator(min_length=2),
                    "email": EmailValidator(),
                    "contact": DictValidator(
                        field_validators={
                            "phone": PhoneValidator(),
                            "address": StringValidator(min_length=5)
                        }
                    )
                }
            ),
            "items": ListValidator(
                item_validator=DictValidator(
                    field_validators={
                        "product": StringValidator(min_length=1),
                        "quantity": NumberValidator(min_value=1)
                    }
                ),
                min_length=1
            )
        },
        allow_extra=False,
        required_fields=["user", "items"]
    )
    
    valid_nested_data = {
        "user": {
            "name": "张三",
            "email": "zhangsan@example.com",
            "contact": {
                "phone": "13812345678",
                "address": "北京市朝阳区"
            }
        },
        "items": [
            {"product": "笔记本电脑", "quantity": 1},
            {"product": "鼠标", "quantity": 2}
        ]
    }
    
    invalid_nested_data = {
        "user": {
            "name": "张",
            "email": "invalid",
            "contact": {
                "phone": "123",
                "address": "北京"
            }
        },
        "items": []
    }
    
    print("    有效嵌套数据:")
    result = nested_validator(valid_nested_data, "order")
    print(f"      校验结果: {'✓ 通过' if result.is_valid else '✗ 失败'}")
    if result.is_valid:
        print(f"      验证的数据: {result.data}")
    
    print("\n    无效嵌套数据:")
    result = nested_validator(invalid_nested_data, "order")
    print(f"      校验结果: {'✓ 通过' if result.is_valid else '✗ 失败'}")
    if not result.is_valid:
        print(f"      错误列表:")
        for err in result.errors:
            print(f"        - {err}")
    
    print_subsection("7.2 严格模式 vs 普通模式")
    
    print("    普通模式 (收集所有错误):")
    normal_validator = StringValidator(min_length=5, max_length=10, strict=False)
    
    try:
        result = normal_validator("ab", "test")
        print(f"      结果: {'通过' if result.is_valid else '失败'}")
        print(f"      错误: {[str(e) for e in result.errors]}")
    except StrictModeError:
        print("      不会抛出异常 (普通模式)")
    
    print("\n    严格模式 (遇到错误立即抛出):")
    strict_validator = StringValidator(min_length=5, max_length=10, strict=True)
    
    try:
        result = strict_validator("ab", "test")
        print(f"      结果: 通过")
    except StrictModeError as e:
        print(f"      抛出异常: {e}")
    
    print_subsection("7.3 列表数据校验")
    
    list_validator = ListValidator(
        item_validator=EmailValidator(),
        min_length=2,
        max_length=5
    )
    
    test_lists = [
        ["a@test.com", "b@test.com", "c@test.com"],
        ["invalid", "b@test.com"],
        ["only-one@test.com"],
        ["a@test.com", "b@test.com", "c@test.com", "d@test.com", "e@test.com", "f@test.com"]
    ]
    
    print("    邮箱列表校验 (要求2-5个有效邮箱):")
    for i, lst in enumerate(test_lists):
        result = list_validator(lst, f"emails[{i}]")
        status = "✓ 通过" if result.is_valid else "✗ 失败"
        print(f"      列表 {i}: {lst}")
        print(f"        状态: {status}")
        if not result.is_valid:
            for err in result.errors:
                print(f"        - {err}")
    
    print_subsection("7.4 完整业务场景示例")
    
    print("    模拟用户注册流程:")
    print("    " + "-" * 50)
    
    registration_data = {
        "username": "  test_user  ",
        "email": "  test@example.com  ",
        "password": "Secret123",
        "confirm_password": "Secret123",
        "phone": "13812345678",
        "age": "25"
    }
    
    print(f"    原始注册数据: {registration_data}")
    
    with validation_context(strict=False, auto_clean=True, collect_stats=True) as ctx:
        print("\n    步骤1: 清洗数据")
        clean_rules = {
            "username": [DataCleaner.strip_whitespace],
            "email": [DataCleaner.strip_whitespace],
            "phone": [DataCleaner.strip_whitespace],
            "age": [lambda x: DataCleaner.to_int(x, 0)]
        }
        cleaned_data = DataCleaner.clean(registration_data, clean_rules)
        print(f"      清洗后: {cleaned_data}")
        
        print("\n    步骤2: 验证字段")
        registration_validators = {
            "username": StringValidator(min_length=4, max_length=20, pattern=r'^[a-zA-Z0-9_]+$'),
            "email": EmailValidator(),
            "password": StringValidator(min_length=8),
            "phone": PhoneValidator(),
            "age": NumberValidator(min_value=18, max_value=100)
        }
        
        for field, validator in registration_validators.items():
            if field in cleaned_data:
                result = ctx.validate(cleaned_data[field], validator, field)
                status = "✓" if result.is_valid else "✗"
                print(f"      {status} {field}: {cleaned_data[field]!r}")
        
        print("\n    步骤3: 验证密码一致性")
        if cleaned_data.get("password") != cleaned_data.get("confirm_password"):
            ctx.add_error(ValidationError(
                field="confirm_password",
                message="密码确认不匹配",
                value=cleaned_data.get("confirm_password"),
                rule="password_match"
            ))
            print(f"      ✗ 密码确认: 不匹配")
        else:
            print(f"      ✓ 密码确认: 匹配")
        
        print("\n    步骤4: 脱敏敏感数据")
        sensitive_data = {
            "email": DataCleaner.mask_email(cleaned_data["email"]),
            "phone": DataCleaner.mask_phone(cleaned_data["phone"])
        }
        print(f"      脱敏后: {sensitive_data}")
        
        print("\n    步骤5: 验证结果汇总")
        print(f"      整体状态: {'✓ 通过' if ctx.is_valid else '✗ 失败'}")
        print(f"      统计信息: {ctx.stats}")
        
        if ctx.errors:
            print(f"      错误列表:")
            for err in ctx.errors:
                print(f"        - {err}")
        else:
            print(f"      ✓ 所有验证通过，可以创建用户!")


def main() -> None:
    print("\n" + "=" * 80)
    print("  Python 数据验证与序列化工具库 - 完整演示")
    print("  运行时间: " + datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
    print("=" * 80)
    
    demo_basic_validators()
    demo_data_cleaning()
    demo_decorators()
    demo_serializers()
    demo_contexts()
    demo_iterators()
    demo_advanced_features()
    demo_protocol_and_type_safety()
    
    print("\n" + "=" * 80)
    print("  演示完成!")
    print("=" * 80)
    print("\n  模块结构:")
    print("    - validators.py: 核心校验器 (含 Protocol 接口)")
    print("    - decorators.py: 装饰器")
    print("    - serializers.py: 序列化与反序列化 (含 Protocol 接口)")
    print("    - contexts.py: 上下文管理器")
    print("    - iterators.py: 迭代器与生成器")
    print("    - registry.py: 插件式注册器")
    print("    - demo.py: 本演示程序")


if __name__ == "__main__":
    main()
