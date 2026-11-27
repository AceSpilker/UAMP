"""授权码的格式、生成与摘要（纯函数，不访问数据库与 Redis）。

- 系统生成：前缀（1–8 位）+ 正文 20 位，字符集为 32 个字符（数字 + 大写字母，去掉易混淆的 I、L、O、U）；
- 自定义：8–32 位字母与数字，至少各含一个字母和一个数字，并做复杂度限制；
- 库里只存 HMAC-SHA256 摘要（混入服务端密钥 AUTH_CODE_PEPPER），明文只在生成、重新签发的响应里返回一次。
"""
import hashlib
import hmac
import re
import secrets

from django.conf import settings

from common.exceptions.errors import BizError

ALPHABET = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"      # 32 个字符，5 位熵
BODY_LENGTH = 20
GENERATED_RE = re.compile(r"^(?P<prefix>[A-Z0-9]{1,8})(?P<body>[A-Z0-9]{20})$")
CUSTOM_RE = re.compile(r"^(?=.*[A-Z])(?=.*[0-9])[A-Z0-9]{8,32}$")
PREFIX_RE = re.compile(r"^[A-Z0-9]{1,8}$")

KIND_GENERATED = "generated"
KIND_CUSTOM = "custom"


def normalize(raw: str) -> str:
    """转大写、去掉空白与分隔符。验证、查重、计算摘要都用这个形式。"""
    return re.sub(r"[\s\-_]", "", raw).upper()


def display(code: str, kind: str) -> str:
    """展示用：系统生成的授权码按 5 位一组加连字符，自定义授权码原样显示。
    按授权码记录里的 kind 判断，不用正则猜：21–28 位的自定义授权码长得和系统生成的一样。"""
    if kind != "generated":
        return code
    head, body = code[:-BODY_LENGTH], code[-BODY_LENGTH:]
    return head + "-" + "-".join(body[i:i + 5] for i in range(0, BODY_LENGTH, 5))


def generate(prefix: str) -> str:
    body = "".join(secrets.choice(ALPHABET) for _ in range(BODY_LENGTH))
    return normalize(prefix) + body


def has_run(text: str, n: int = 4) -> bool:
    """是否含 n 个连续递增或递减的字符，如 1234、ABCD、DCBA。"""
    steps = [ord(b) - ord(a) for a, b in zip(text, text[1:])]        # noqa: B905, RUF007
    return any(s != 0 and steps[i:i + n - 1] == [s] * (n - 1) for i, s in enumerate(steps[:len(steps) - n + 2]))


def validate_custom(raw: str) -> str:
    """校验管理员录入的自定义授权码，返回规范形式；不合法时抛 BizError。"""
    code = normalize(raw)
    if not CUSTOM_RE.fullmatch(code) or re.search(r"(.)\1{3}", code) or has_run(code):
        raise BizError(20014)                       # 长度、字符或复杂度不符合要求
    return code


def hash_code(code: str) -> str:
    """HMAC-SHA256(服务端密钥, 规范化授权码) 的十六进制摘要，64 位。"""
    return hmac.new(settings.AUTH_CODE_PEPPER.encode(), normalize(code).encode(), hashlib.sha256).hexdigest()


# ------------------------------------------------------------------ 在设计文档的基础上补充的部分
def is_wellformed(code: str) -> bool:
    """规范化之后的授权码是否符合两种格式之一（系统生成 / 自定义）。

    验证前先看格式：格式错误与不存在返回同一个错误码。
    """
    return bool(GENERATED_RE.fullmatch(code) or CUSTOM_RE.fullmatch(code))


def valid_prefix(prefix: str) -> bool:
    return bool(PREFIX_RE.fullmatch(normalize(prefix)))


def code_hint(code: str, kind: str) -> str:
    """掩码：系统生成取正文第一组 5 位，自定义取前 4 位。仅供列表展示与人工核对，不足以还原完整授权码。"""
    value = normalize(code)
    if kind == KIND_CUSTOM:
        return value[:4]
    return value[-BODY_LENGTH:-BODY_LENGTH + 5] if len(value) >= BODY_LENGTH else value[:5]


def format_hint(hint: str, kind: str) -> str:
    """接口里输出的掩码：ABCDE-*****（系统生成）/ ABCD-****（自定义）。库里只存前几位。"""
    return f"{hint or '?'}-{'****' if kind == KIND_CUSTOM else '*****'}"


def custom_problem(raw: str) -> str | None:
    """自定义授权码不合法时的具体原因（接口的 data.detail）；合法返回 None。判定规则与 validate_custom 相同。"""
    code = normalize(raw)
    if not re.fullmatch(r"[A-Z0-9]{8,32}", code):
        return "长度须为 8 到 32 位，且只含字母与数字"
    if not re.search(r"[A-Z]", code) or not re.search(r"[0-9]", code):
        return "须同时包含字母与数字"
    if re.search(r"(.)\1{3}", code):
        return "同一字符不能连续出现 4 次"
    if has_run(code):
        return "不能含 4 位及以上的顺排或倒排（如 1234、ABCD、DCBA）"
    return None


__all__ = [
    "ALPHABET",
    "BODY_LENGTH",
    "CUSTOM_RE",
    "GENERATED_RE",
    "KIND_CUSTOM",
    "KIND_GENERATED",
    "code_hint",
    "custom_problem",
    "display",
    "format_hint",
    "generate",
    "has_run",
    "hash_code",
    "is_wellformed",
    "normalize",
    "valid_prefix",
    "validate_custom",
]
