"""代理规则的入参（字段级校验与规范化）与出参。

字段级校验（格式、范围、保留路径）在这里完成；需要查库或解析域名的判断（路径冲突、目标网段）在服务层。
字段级错误统一用中文提示：DRF 自带的类型错误文案是英文（平台关闭了国际化）。
"""
from __future__ import annotations

from rest_framework import serializers

# 中文错误文案与带文案的字段构造器在本组的分组模块里（它是依赖最底层的模块）
from apps.app_group.serializers import Bool, Char, Int, field
from common.exceptions.errors import PARAM_INVALID, BizError
from common.validators import (
    validate_extra_headers,
    validate_host,
    validate_port,
    validate_target_path,
    validate_timeout,
)

from .services.conflicts import validate_path
from .services.rules import validate_rule_name


def _path_error(exc: BizError) -> BizError:
    """访问路径的 30002 / 30004 带上字段名：表单可以在访问路径的输入框下就地提示。"""
    message = str((exc.data or {}).get("detail") or exc.message)
    return BizError(exc.code, data={"errors": [{"field": "access_path", "message": message}], "detail": message})


def normalize_rule_fields(data: dict) -> dict:
    """规则字段的校验与规范化，返回可以直接写进模型的字典。

    访问路径不合法抛 30002 / 30004，其余字段不合法抛 10001（字段级）。
    """
    out = dict(data)
    if "access_path" in out:
        try:
            out["access_path"] = validate_path(out["access_path"])
        except BizError as exc:
            raise _path_error(exc) from None
    if "target_scheme" in out and out["target_scheme"] not in ("http", "https"):
        raise BizError(PARAM_INVALID, errors=[("target_scheme", "协议只能是 http 或 https")])
    if "target_host" in out:
        out["target_host"] = validate_host(out["target_host"])
    if "target_port" in out:
        out["target_port"] = validate_port(out["target_port"], "target_port")
    if "target_path" in out:
        out["target_path"] = validate_target_path(out["target_path"])
    if "path_mode" in out and out["path_mode"] not in ("keep", "strip"):
        raise BizError(PARAM_INVALID, errors=[("path_mode", "转发模式只能是 keep 或 strip")])
    if "host_header_mode" in out and out["host_header_mode"] not in ("platform", "upstream"):
        raise BizError(PARAM_INVALID, errors=[("host_header_mode", "Host 头只能是 platform 或 upstream")])
    for name in ("connect_timeout", "read_timeout", "send_timeout"):
        if name in out:
            out[name] = validate_timeout(out[name], name, maximum=3600)
    if "extra_headers" in out:
        out["extra_headers"] = validate_extra_headers(out["extra_headers"])
    if "name" in out:
        out["name"] = validate_rule_name(out["name"])
    return out


class RuleInputSerializer(serializers.Serializer):
    """应用接口里随应用一起提交的主规则（RuleInput）。"""

    access_path = field(Char, allow_blank=True, max_length=128, help_text="空值按格式非法（30002）处理")
    target_scheme = field(Char, max_length=8)
    target_host = field(Char, max_length=255)
    target_port = field(Int)
    target_path = field(Char, required=False, allow_null=True, allow_blank=True, default="/", max_length=256)
    path_mode = field(Char, required=False, default="strip", max_length=16)

    def validate(self, attrs):
        return normalize_rule_fields(attrs)


class ProxyRuleInputSerializer(RuleInputSerializer):
    """代理规则接口的入参（ProxyRuleInput）。PUT 为整体替换语义：未出现的可选项回到默认值。"""

    application_id = field(Int, required=False)
    name = field(Char, max_length=128)
    enable_websocket = field(Bool, required=False, default=False)
    host_header_mode = field(Char, required=False, default="platform", max_length=16)
    rewrite_cookie_path = field(Bool, required=False, default=True)
    connect_timeout = field(Int, required=False, default=5, allow_null=True)
    read_timeout = field(Int, required=False, default=60, allow_null=True)
    send_timeout = field(Int, required=False, default=60, allow_null=True)
    extra_headers = field(serializers.ListField, required=False, default=list, allow_null=True)
    is_active = field(Bool, required=False, default=True)
    remark = field(Char, required=False, allow_null=True, allow_blank=True, max_length=255)


class ProxyRuleSerializer(serializers.Serializer):
    """规则出参（ProxyRule）。应用编码与名称取自上下文里的 apps 映射（一次查询，避免逐条回表）。"""

    id = Int(read_only=True)
    name = Char(read_only=True)
    application_id = Int(read_only=True)
    app_code = serializers.SerializerMethodField()
    app_name = serializers.SerializerMethodField()
    access_path = Char(read_only=True)
    is_primary = Bool(read_only=True)
    target_scheme = Char(read_only=True)
    target_host = Char(read_only=True)
    target_port = Int(read_only=True)
    target_path = Char(read_only=True)
    path_mode = Char(read_only=True)
    enable_websocket = Bool(read_only=True)
    host_header_mode = Char(read_only=True)
    rewrite_cookie_path = Bool(read_only=True)
    connect_timeout = Int(read_only=True)
    read_timeout = Int(read_only=True)
    send_timeout = Int(read_only=True)
    extra_headers = serializers.ListField(child=serializers.DictField(), read_only=True)
    is_active = Bool(read_only=True)
    config_status = Char(read_only=True)
    remark = Char(read_only=True)
    created_at = serializers.DateTimeField(read_only=True)
    updated_at = serializers.DateTimeField(read_only=True)

    def _app(self, obj):
        return (self.context.get("apps") or {}).get(obj.application_id)

    def get_app_code(self, obj) -> str:
        app = self._app(obj)
        return app.code if app is not None else ""

    def get_app_name(self, obj) -> str:
        app = self._app(obj)
        return app.name if app is not None else ""


class ConflictCheckSerializer(serializers.Serializer):
    """POST proxy-rules/check-conflicts/：{access_path, target_host?, exclude_id?}"""

    access_path = field(Char, allow_blank=True, max_length=128)
    target_host = field(Char, required=False, allow_null=True, allow_blank=True, max_length=255)
    exclude_id = field(Int, required=False, allow_null=True, min_value=1)


class PrecheckSerializer(serializers.Serializer):
    """POST proxy-rules/precheck/：{target_scheme, target_host, target_port, target_path}"""

    target_scheme = field(Char, required=False, default="http", max_length=8)
    target_host = field(Char, max_length=255)
    target_port = field(Int)
    target_path = field(Char, required=False, allow_null=True, allow_blank=True, default="/", max_length=256)


__all__ = [
    "ConflictCheckSerializer",
    "PrecheckSerializer",
    "ProxyRuleInputSerializer",
    "ProxyRuleSerializer",
    "RuleInputSerializer",
    "normalize_rule_fields",
]
