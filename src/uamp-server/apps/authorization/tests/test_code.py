"""授权码的纯函数：规范化、展示、生成、摘要、掩码、自定义规则。不访问数据库与 Redis。"""
import hashlib
import hmac
import re

import pytest
from django.test import override_settings

from apps.authorization.services.code import (
    ALPHABET,
    BODY_LENGTH,
    code_hint,
    custom_problem,
    display,
    format_hint,
    generate,
    has_run,
    hash_code,
    is_wellformed,
    normalize,
    validate_custom,
)
from common.exceptions.errors import BizError

# 前缀 4 位 + 正文 20 位（四组，都在字符集内：不含 I、L、O、U）
SAMPLE = "UAMP" + "ABCDE" + "FGHJK" + "MNPQR" + "STVWX"


def test_normalize_uppercases_and_drops_separators() -> None:
    assert normalize(" uamp abcd-efgh_jkmn\tpqrstv ") == "UAMPABCDEF GHJKMNPQRSTV".replace(" ", "")
    assert normalize("Team-2026") == "TEAM2026"


def test_display_groups_only_the_body() -> None:
    assert display(SAMPLE, "generated") == "UAMP-ABCDE-FGHJK-MNPQR-STVWX"
    # 自定义授权码原样显示：21–28 位的自定义授权码长得和系统生成的一样，所以按记录里的 kind 判断
    assert display("TEAM2026", "custom") == "TEAM2026"
    assert display(SAMPLE, "custom") == SAMPLE


def test_generate_uses_prefix_and_twenty_char_body() -> None:
    code = generate("partner")
    assert code == "PARTNER" + code[len("PARTNER"):]
    body = code[len("PARTNER"):]
    assert len(body) == BODY_LENGTH == 20
    assert set(body) <= set(ALPHABET)
    assert not set("ILOU") & set(body)                       # 去掉易混淆的 I、L、O、U
    assert len(ALPHABET) == 32                               # 每个字符 5 位熵，正文共 100 位


def test_generate_is_random_and_prefixed_by_param() -> None:
    assert len({generate("UAMP") for _ in range(200)}) == 200
    assert generate("").startswith("") and len(generate("")) == BODY_LENGTH


def test_hash_is_hmac_of_normalized_code_with_server_secret() -> None:
    with override_settings(AUTH_CODE_PEPPER="unit-test-pepper"):
        expected = hmac.new(b"unit-test-pepper", SAMPLE.encode(), hashlib.sha256).hexdigest()
        assert hash_code(SAMPLE) == expected
        assert re.fullmatch(r"[0-9a-f]{64}", expected)
        assert hash_code(display(SAMPLE, "generated").lower()) == expected      # 带不带分隔符、大小写都不影响
        with override_settings(AUTH_CODE_PEPPER="another-secret"):
            assert hash_code(SAMPLE) != expected


@pytest.mark.parametrize(
    "text,expected",
    [
        ("1234", True),
        ("DCBA", True),
        ("ABCD5678", True),
        ("1357", True),          # 等差递增也算顺排
        ("AAAA", False),         # 重复字符由另一条规则管
        ("ABC", False),
        ("12AB", False),
        ("A1B2", False),
    ],
)
def test_has_run(text: str, expected: bool) -> None:
    assert has_run(text) is expected


@pytest.mark.parametrize(
    "raw,fragment",
    [
        ("ABCDEFGH", "字母与数字"),          # 没有数字
        ("12345678", "字母与数字"),          # 没有字母
        ("AB12", "8 到 32"),                 # 太短
        ("A1" * 17, "8 到 32"),              # 34 位，太长
        ("AAAA1234", "连续出现 4 次"),
        ("AB123456", "顺排"),
        ("TEAM-2026!", "只含字母与数字"),
    ],
)
def test_custom_code_rules(raw: str, fragment: str) -> None:
    assert fragment in custom_problem(raw)
    with pytest.raises(BizError) as exc:
        validate_custom(raw)
    assert exc.value.code == 20014 and exc.value.http_status == 422


def test_custom_code_accepts_strong_code_and_normalizes() -> None:
    assert custom_problem("TEAM2026") is None
    assert validate_custom(" team-2026 ") == "TEAM2026"
    assert validate_custom("A1" * 16) == "A1" * 16             # 32 位，正好是上限


def test_code_hint_cannot_reveal_the_code() -> None:
    assert code_hint(SAMPLE, "generated") == "ABCDE"            # 正文第一组 5 位
    assert code_hint("TEAM2026", "custom") == "TEAM"            # 自定义取前 4 位
    assert format_hint("ABCDE", "generated") == "ABCDE-*****"
    assert format_hint("TEAM", "custom") == "TEAM-****"


def test_is_wellformed_accepts_both_kinds() -> None:
    assert is_wellformed(SAMPLE)
    assert is_wellformed("TEAM2026")
    assert is_wellformed("A1" * 16)
    for bad in ("", "ABC", "ABCDEFGH", "TEAM2026!", "A" * 29, "A" * 40):
        assert not is_wellformed(bad), bad
