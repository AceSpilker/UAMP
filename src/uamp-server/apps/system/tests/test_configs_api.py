"""系统参数接口的测试：GET 分组展示、PUT 校验（10001 字段级错误）、跨参数约束与 Agent 硬边界、操作日志。

参数值经 set_configs（系统的既有服务）落库；Redis 缓存由服务的"保存后删键"约定维护，
接口测试里缓存键在每个用例前后都会被清掉（根 conftest）。
"""
from __future__ import annotations

import json

import pytest
from django.test import override_settings

from apps.audit.models import OperationLog
from apps.system.models import Config
from apps.system.services.definitions import DEFAULT_RESERVED_PATHS, PARAMS
from apps.system.views import describe_changes
from conftest import api_url

pytestmark = pytest.mark.django_db

URL = api_url("configs/")
ITEM_FIELDS = {
    "config_key", "config_value", "value_type", "group", "label", "description", "is_builtin", "is_readonly", "sort",
    "default",
}


def item(key: str, value) -> dict:
    return {"config_key": key, "config_value": value}


def put(client, *items):
    return client.put(URL, {"items": list(items)}, format="json")


def errors_of(resp) -> list[dict]:
    body = resp.json()
    assert (resp.status_code, body["code"]) == (400, 10001)
    return body["data"]["errors"]


def all_values(client) -> dict:
    groups = client.get(URL).json()["data"]["groups"]
    return {entry["config_key"]: entry["config_value"] for group in groups for entry in group["items"]}


# ------------------------------------------------------------------ GET：分组展示
def test_get_returns_every_group_with_metadata(admin_client):
    resp = admin_client.get(URL)
    assert resp.status_code == 200
    groups = resp.json()["data"]["groups"]
    assert {group["group"] for group in groups} == {param.group for param in PARAMS}
    platform = next(group for group in groups if group["group"] == "platform")
    assert platform["label"] == "平台信息"
    entry = next(entry for entry in platform["items"] if entry["config_key"] == "platform.name")
    assert set(entry) == ITEM_FIELDS
    assert entry["config_value"] == "UAMP 统一应用管理平台" and entry["is_readonly"] is False
    version = next(entry for group in groups for entry in group["items"] if entry["config_key"] == "system.version")
    assert version["is_readonly"] is True and version["value_type"] == "string"


# ------------------------------------------------------------------ PUT：保存与回读
def test_put_round_trips_values(admin_client):
    resp = put(
        admin_client,
        item("platform.name", "新平台"),
        item("authcode.custom_enabled", "yes"),                                # bool：字符串也被规范化
        item("nginx.reserved_paths", [*DEFAULT_RESERVED_PATHS, "/extra"]),     # json 数组：必须保留全部平台保留路径
    )
    assert (resp.status_code, resp.json()["data"]) == (200, None)
    values = all_values(admin_client)
    assert values["platform.name"] == "新平台"
    assert values["authcode.custom_enabled"] is True
    assert values["nginx.reserved_paths"] == [*DEFAULT_RESERVED_PATHS, "/extra"]
    row = Config.objects.get(config_key="nginx.reserved_paths")
    assert json.loads(row.config_value) == [*DEFAULT_RESERVED_PATHS, "/extra"]
    assert (row.value_type, row.is_builtin) == ("json", True)
    # authcode.custom_enabled 规范化后（True）与默认值相同：不产生修改、也不建行（GET 读到的是默认值）
    assert Config.objects.filter(config_key="authcode.custom_enabled").exists() is False


def test_put_writes_the_operation_log_with_old_and_new_values(admin_client):
    put(admin_client, item("platform.name", "新平台名称"))
    log = OperationLog.objects.get(action="system.config.update")
    assert (log.module, log.result) == ("system", "success")
    assert "platform.name" in log.description
    assert "UAMP 统一应用管理平台" in log.description and "新平台名称" in log.description


def test_put_notes_when_the_value_does_not_change(admin_client):
    put(admin_client, item("platform.name", "UAMP 统一应用管理平台"))        # 与当前值相同：说明里不出现修改明细
    log = OperationLog.objects.get(action="system.config.update")
    assert "参数未变化" in log.description and "→" not in log.description


# ------------------------------------------------------------------ PUT：校验与整批原子性
def test_put_rejects_unknown_readonly_and_malformed_values(admin_client):
    errors = errors_of(put(admin_client, item("no.such.key", 1)))
    assert (errors[0]["field"], errors[0]["message"]) == ("no.such.key", "未知的参数")

    errors = errors_of(put(admin_client, item("system.version", "V2")))
    assert errors[0]["field"] == "system.version" and "只读" in errors[0]["message"]

    errors = errors_of(put(admin_client, item("session.default_duration_minutes", "abc")))
    assert errors[0]["field"] == "session.default_duration_minutes" and "整数" in errors[0]["message"]

    errors = errors_of(put(admin_client, item("authcode.verify_fail_limit", 0)))
    assert errors[0]["field"] == "authcode.verify_fail_limit" and "不能小于 1" in errors[0]["message"]

    errors = errors_of(put(admin_client, item("authcode.prefix", "uamp")))
    assert "格式不正确" in errors[0]["message"]                              # 前缀只能是大写字母与数字

    resp = admin_client.put(URL, {}, format="json")
    assert errors_of(resp)[0]["field"] == "items"
    resp = admin_client.put(URL, {"items": []}, format="json")
    assert errors_of(resp)[0]["field"] == "items"
    resp = admin_client.put(URL, {"items": ["platform.name"]}, format="json")
    assert errors_of(resp)[0]["field"] == "items.0"                          # 每一项必须是对象


def test_put_rejects_duplicate_keys_in_one_batch(admin_client):
    errors = errors_of(put(admin_client, item("platform.name", "A"), item("platform.name", "B")))
    assert (errors[0]["field"], errors[0]["message"]) == ("items.1.config_key", "同一批里出现了重复的参数")


def test_put_validates_json_arrays_by_kind(admin_client):
    errors = errors_of(put(admin_client, item("nginx.upstream_allowlist", ["not-a-cidr"])))
    assert "网段" in errors[0]["message"]
    errors = errors_of(put(admin_client, item("nginx.upstream_domain_allowlist", ["-bad-"])))
    assert "域名后缀" in errors[0]["message"]
    errors = errors_of(put(admin_client, item("nginx.reserved_paths", ["/admin"])))
    assert "保留路径" in errors[0]["message"]                                # 必须包含全部平台保留路径


def test_put_is_atomic_per_batch(admin_client):
    resp = put(admin_client, item("platform.name", "好名字"), item("no.such.key", 1))
    assert resp.status_code == 400
    assert all_values(admin_client)["platform.name"] == "UAMP 统一应用管理平台"   # 一项不合法：整批不保存
    assert Config.objects.filter(config_key="platform.name").exists() is False


# ------------------------------------------------------------------ 跨参数约束与 Agent 硬边界
def test_upstream_allowlist_must_stay_inside_the_agent_boundary(admin_client):
    hard = ["10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "127.0.0.0/8", "203.0.113.0/24"]
    with override_settings(NGINX_UPSTREAM_ALLOWLIST_HARD=hard, NGINX_UPSTREAM_DOMAIN_ALLOWLIST_HARD=["example.com"]):
        errors = errors_of(put(admin_client, item("nginx.upstream_allowlist", ["9.0.0.0/8"])))
        assert errors[0]["field"] == "nginx.upstream_allowlist" and "硬边界" in errors[0]["message"]
        errors = errors_of(put(admin_client, item("nginx.upstream_domain_allowlist", ["evil.com"])))
        assert errors[0]["field"] == "nginx.upstream_domain_allowlist" and "硬边界" in errors[0]["message"]
        resp = put(admin_client, item("nginx.upstream_allowlist", ["10.1.2.0/24", "203.0.113.0/24"]))
        assert resp.status_code == 200                                       # 边界内的网段可以保存
        resp = put(admin_client, item("nginx.upstream_domain_allowlist", ["sub.example.com"]))
        assert resp.status_code == 200                                       # 硬边界后缀的子域名也可以


def test_default_session_duration_cannot_exceed_the_maximum(admin_client):
    errors = errors_of(put(
        admin_client,
        item("session.max_duration_minutes", 120),
        item("session.default_duration_minutes", 200),
    ))
    assert errors[0]["field"] == "session.default_duration_minutes" and "最大会话时长" in errors[0]["message"]
    resp = put(admin_client, item("session.max_duration_minutes", 120), item("session.default_duration_minutes", 100))
    assert resp.status_code == 200


# ------------------------------------------------------------------ 操作日志的说明文案（纯函数）
def test_describe_changes_hides_sensitive_values():
    changes = [{"config_key": "auth.token_ttl", "old": "3600", "new": "7200"}]
    assert describe_changes(changes) == "修改 1 项：auth.token_ttl（已修改）"     # 名称像令牌：只记改过，不记取值


def test_describe_changes_previews_values_and_truncates():
    changes = [{"config_key": "platform.name", "old": "x" * 100, "new": {"k": "v"}}]
    text = describe_changes(changes)
    assert text.startswith("修改 1 项：platform.name：")
    assert "xxxx…" in text and '"k": "v"' in text                             # 长值截断到 40 字符
    many = [{"config_key": f"key{index}", "old": "旧" * 100, "new": "新" * 100} for index in range(40)]
    assert len(describe_changes(many)) == 512                                 # 不超过 description 列宽


def test_describe_changes_without_changes():
    assert describe_changes([]) == "参数未变化：提交的取值与当前相同"
