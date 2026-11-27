"""应用的入参与出参。

入参里的 rule（主规则）复用代理规则的字段校验；字段级错误用点号表示嵌套（rule.access_path）。
出参把主规则的接入字段与 config_status 放在顶层：没有主规则时全部为 null。
"""
from __future__ import annotations

import re

from rest_framework import serializers

from apps.app_group.models import AppGroup
from apps.app_group.serializers import Bool, Char, Int, clean_text, field
from apps.proxy.serializers import ProxyRuleSerializer, RuleInputSerializer
from common.exceptions.errors import BizError, param_error

from .services import primary_map

APP_CODE_RE = re.compile(r"^[A-Z][A-Z0-9_]{1,63}$")
# 以单个 / 开头，不含空白、反斜杠与控制字符（不能写成 //host/path 把探测引到别的主机）
HEALTH_PATH_RE = re.compile(r"^/(?![/\\])[^\s\x00-\x1f\x7f\\]*$")


def validate_app_code(value) -> str:
    if not APP_CODE_RE.fullmatch(str(value or "")):
        raise param_error("code", "应用编码须为 2–64 位大写字母、数字与下划线，并以字母开头")
    return value


def validate_health_path(value) -> str:
    text = str(value or "").strip() or "/"
    if len(text) > 256 or not HEALTH_PATH_RE.fullmatch(text):
        raise param_error("health_path", "健康检查路径须以 / 开头，不能含空白、反斜杠与控制字符")
    return text


def _prefix_rule_fields(exc: BizError) -> BizError:
    """主规则里的字段错误带上 rule. 前缀（契约：嵌套字段用点号）；没有字段明细的错误原样返回。"""
    data = dict(exc.data or {})
    if not data.get("errors"):
        return exc
    data["errors"] = [{**item, "field": f"rule.{item['field']}"} for item in data["errors"]]
    return BizError(exc.code, data=data)


class AppRuleInputSerializer(RuleInputSerializer):
    """应用接口里随应用一起提交的主规则（RuleInput）。它抛出的字段级错误（10001 / 30002 / 30004）都带上 rule. 前缀。

    嵌套序列化器的错误在字段校验阶段就抛出，不经过外层的 validate()，所以在这里包一层。
    """

    def run_validation(self, data=serializers.empty):
        try:
            return super().run_validation(data)
        except BizError as exc:
            raise _prefix_rule_fields(exc) from None


class ApplicationInputSerializer(serializers.Serializer):
    """应用的入参。PUT 为整体替换语义：未出现的可选项回到默认值。

    code 只在新增时必填；创建后不可修改，编辑时提交了也忽略。
    """

    code = field(Char, required=False, max_length=64)
    name = field(Char, max_length=128)
    group_id = field(Int, required=False, allow_null=True, default=None, min_value=1)
    description = field(Char, required=False, allow_null=True, allow_blank=True, max_length=512, default=None)
    show_in_portal = field(Bool, required=False, default=True)
    icon_auto_refresh = field(Bool, required=False, default=True)
    health_enabled = field(Bool, required=False, default=True)
    health_path = field(Char, required=False, allow_null=True, allow_blank=True, max_length=256, default="/")
    rule = AppRuleInputSerializer(required=False)

    def validate_code(self, value):
        return validate_app_code(value)

    def validate_name(self, value):
        return clean_text(value, maximum=128, name="name", label="应用名称", required=True)

    def validate_description(self, value):
        return clean_text(value, maximum=512, name="description", label="应用描述")

    def validate_group_id(self, value):
        if value is not None and not AppGroup.objects.filter(pk=value).exists():
            raise param_error("group_id", "分组不存在")
        return value

    def validate_health_path(self, value):
        return validate_health_path(value)

    def validate(self, attrs):
        # 新增与编辑是同一份表单：接入信息（主规则）必填，不提供"只改业务字段"的半截提交
        if not self.partial and "rule" not in attrs:
            raise param_error("rule", "必须填写接入信息")
        return attrs


class HealthSerializer(serializers.Serializer):
    status = Char(source="health_status", read_only=True)
    last_check_at = serializers.DateTimeField(read_only=True, allow_null=True)
    last_http_status = Int(read_only=True, allow_null=True)
    last_latency_ms = Int(read_only=True, allow_null=True)
    last_error = Char(read_only=True, allow_null=True)
    failed_count = Int(read_only=True)


class ApplicationSerializer(serializers.Serializer):
    """应用出参（Application）。主规则取自上下文里的 primaries 映射（一批应用一次查询）。"""

    id = Int(read_only=True)
    code = Char(read_only=True)
    name = Char(read_only=True)
    icon = serializers.SerializerMethodField()
    icon_source = serializers.SerializerMethodField()
    icon_source_url = Char(read_only=True, allow_null=True)
    icon_hash = Char(read_only=True, allow_null=True)
    icon_checked_at = serializers.DateTimeField(read_only=True, allow_null=True)
    icon_status = Char(read_only=True, allow_null=True)
    icon_error = Char(read_only=True, allow_null=True)
    icon_auto_refresh = Bool(read_only=True)
    description = Char(read_only=True, allow_null=True)
    group_id = Int(read_only=True, allow_null=True)
    group_name = serializers.SerializerMethodField()
    sort = Int(read_only=True)
    is_active = Bool(read_only=True)
    show_in_portal = Bool(read_only=True)
    health_enabled = Bool(read_only=True)
    health_path = Char(read_only=True)
    access_path = serializers.SerializerMethodField()
    target_scheme = serializers.SerializerMethodField()
    target_host = serializers.SerializerMethodField()
    target_port = serializers.SerializerMethodField()
    target_path = serializers.SerializerMethodField()
    path_mode = serializers.SerializerMethodField()
    config_status = serializers.SerializerMethodField()
    health = serializers.SerializerMethodField()
    created_by = Int(read_only=True)
    created_at = serializers.DateTimeField(read_only=True)
    updated_at = serializers.DateTimeField(read_only=True)

    def _primary(self, obj):
        return (self.context.get("primaries") or {}).get(obj.pk)

    def _from_primary(self, obj, name):
        rule = self._primary(obj)
        return getattr(rule, name) if rule is not None else None

    def get_icon(self, obj) -> str:
        return obj.icon or ""

    def get_icon_source(self, obj) -> str:
        return obj.icon_source or ""

    def get_group_name(self, obj) -> str | None:
        return (self.context.get("groups") or {}).get(obj.group_id)

    def get_access_path(self, obj):
        return self._from_primary(obj, "access_path")

    def get_target_scheme(self, obj):
        return self._from_primary(obj, "target_scheme")

    def get_target_host(self, obj):
        return self._from_primary(obj, "target_host")

    def get_target_port(self, obj):
        return self._from_primary(obj, "target_port")

    def get_target_path(self, obj):
        return self._from_primary(obj, "target_path")

    def get_path_mode(self, obj):
        return self._from_primary(obj, "path_mode")

    def get_config_status(self, obj):
        return self._from_primary(obj, "config_status")

    def get_health(self, obj) -> dict:
        return HealthSerializer(obj).data


def app_context(apps) -> dict:
    """序列化一批应用需要的上下文：各自的主规则与分组名称。"""
    apps = list(apps)
    group_ids = {app.group_id for app in apps if app.group_id}
    names = dict(AppGroup.objects.filter(id__in=group_ids).values_list("id", "name")) if group_ids else {}
    return {"primaries": primary_map(apps), "groups": names}


def app_data(app, context: dict | None = None) -> dict:
    return ApplicationSerializer(app, context=context or app_context([app])).data


def apps_data(apps) -> list[dict]:
    apps = list(apps)
    return ApplicationSerializer(apps, many=True, context=app_context(apps)).data


def rules_data(app) -> list[dict]:
    """应用的全部规则（详情用）：主规则排第一。"""
    rules = sorted(app.rules.all(), key=lambda rule: (not rule.is_primary, rule.pk))
    return ProxyRuleSerializer(rules, many=True, context={"apps": {app.pk: app}}).data


__all__ = [
    "AppRuleInputSerializer",
    "ApplicationInputSerializer",
    "ApplicationSerializer",
    "HealthSerializer",
    "app_context",
    "app_data",
    "apps_data",
    "rules_data",
    "validate_app_code",
    "validate_health_path",
]
