"""代理规则接口：/api/v1/manage/proxy-rules/…

视图只做三件事：声明认证 / 权限点 / 日志动作，调用服务，返回统一响应体。
"""
from __future__ import annotations

from django.http import Http404
from django_filters.rest_framework import DjangoFilterBackend
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated

from common.exceptions.errors import param_error
from common.pagination import StandardPagination
from common.permissions import RolePermission
from common.responses.json import ok
from common.utils.logmeta import set_log_meta

from .filters import ProxyRuleFilter
from .models import ProxyRule
from .serializers import (
    ConflictCheckSerializer,
    PrecheckSerializer,
    ProxyRuleInputSerializer,
    ProxyRuleSerializer,
)
from .services import (
    check_conflicts,
    create_rule,
    delete_rule,
    disable_rule,
    enable_rule,
    precheck_target,
    rule_apps,
    rule_precheck,
    same_target_hint,
    target_host_status,
    update_rule,
)


def serialize_rules(rules) -> list[dict]:
    """规则出参；所属应用一次查询取齐，避免逐条回表。"""
    rules = list(rules)
    return ProxyRuleSerializer(rules, many=True, context={"apps": rule_apps(rules)}).data


def _get_rule(pk) -> ProxyRule:
    rule = ProxyRule.objects.filter(pk=pk).first()
    if rule is None:
        raise Http404
    return rule


class ProxyRuleViewSet(viewsets.ViewSet):
    permission_classes = [IsAuthenticated, RolePermission]
    filterset_class = ProxyRuleFilter
    lookup_value_regex = r"\d+"
    http_method_names = ["get", "post", "put", "delete", "head", "options"]     # 更新只有整体替换（PUT），不提供 PATCH
    required_permissions = {
        "list": "proxy:rule:list",
        "create": "proxy:rule:create",
        "retrieve": "proxy:rule:list",
        "update": "proxy:rule:update",
        "destroy": "proxy:rule:delete",
        "enable": "proxy:rule:enable",
        "disable": "proxy:rule:enable",
        "check_conflicts": "proxy:rule:list",
        "precheck": "proxy:rule:list",
    }
    log_module = "proxy"
    log_action = {
        "create": "proxy.rule.create",
        "update": "proxy.rule.update",
        "destroy": "proxy.rule.delete",
        "enable": "proxy.rule.enable",
        "disable": "proxy.rule.disable",
    }

    def initial(self, request, *args, **kwargs):
        # PATCH 这类未提供的方法在权限判断之前就按 405 拒绝，而不是落到"无操作权限"的 403
        if request.method.lower() not in self.http_method_names:
            self.http_method_not_allowed(request, *args, **kwargs)
        return super().initial(request, *args, **kwargs)

    def list(self, request, *args, **kwargs):
        queryset = DjangoFilterBackend().filter_queryset(request, ProxyRule.objects.order_by("access_path", "id"), self)
        paginator = StandardPagination()
        rows = paginator.paginate_queryset(queryset, request)
        return paginator.get_paginated_response(serialize_rules(rows))

    def create(self, request, *args, **kwargs):
        serializer = ProxyRuleInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        application_id = data.pop("application_id", None)
        if application_id is None:
            raise param_error("application_id", "必填")
        rule = create_rule(application_id=application_id, data=data)
        set_log_meta(request, target_type="proxy_rule", target_id=rule.pk,
                     description=f"新增规则 {rule.access_path} → {rule.target}（应用 #{rule.application_id}）")
        # 连通性预检只作提示，不阻止保存
        return ok({**serialize_rules([rule])[0], "precheck": rule_precheck(rule)})

    def retrieve(self, request, *args, **kwargs):
        return ok(serialize_rules([_get_rule(kwargs["pk"])])[0])

    def update(self, request, *args, **kwargs):
        rule = _get_rule(kwargs["pk"])
        serializer = ProxyRuleInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        if data.get("application_id") is not None and data["application_id"] != rule.application_id:
            raise param_error("application_id", "规则不能移动到其他应用")
        data.pop("application_id", None)
        rule = update_rule(rule, data)
        set_log_meta(request, target_type="proxy_rule", target_id=rule.pk, description=f"编辑规则 {rule.access_path}")
        return ok(serialize_rules([rule])[0])

    def destroy(self, request, *args, **kwargs):
        rule = _get_rule(kwargs["pk"])
        set_log_meta(request, target_type="proxy_rule", target_id=rule.pk, description=f"删除规则 {rule.access_path}")
        delete_rule(rule)
        return ok(None)

    @action(detail=True, methods=["post"])
    def enable(self, request, *args, **kwargs):
        rule = enable_rule(_get_rule(kwargs["pk"]))
        set_log_meta(request, target_type="proxy_rule", target_id=rule.pk, description=f"启用规则 {rule.access_path}")
        return ok(serialize_rules([rule])[0])

    @action(detail=True, methods=["post"])
    def disable(self, request, *args, **kwargs):
        rule = disable_rule(_get_rule(kwargs["pk"]))
        set_log_meta(request, target_type="proxy_rule", target_id=rule.pk, description=f"停用规则 {rule.access_path}")
        return ok(serialize_rules([rule])[0])

    @action(detail=False, methods=["post"], url_path="check-conflicts")
    def check_conflicts(self, request, *args, **kwargs):
        """表单输入时的实时检测：冲突类型、冲突的规则、目标主机是否在允许范围内。"""
        serializer = ConflictCheckSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        exclude_id = data.get("exclude_id") or None
        conflicts = check_conflicts(data["access_path"], exclude_id=exclude_id)
        allowed, message = True, ""
        target_host = (data.get("target_host") or "").strip()
        if target_host:
            allowed, message = target_host_status(target_host)
            if allowed:
                hint = same_target_hint(target_host, exclude_id=exclude_id)
                if hint:
                    message = hint["message"]      # 指向同一目标只是提示，不算冲突
        return ok({"ok": not conflicts, "conflicts": conflicts, "target_allowed": allowed, "target_message": message})

    @action(detail=False, methods=["post"])
    def precheck(self, request, *args, **kwargs):
        """目标连通性预检。先做目标地址校验：接口直接收管理员填的地址，不能变成访问任意地址的入口。"""
        serializer = PrecheckSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        return ok(precheck_target(data["target_scheme"], data["target_host"], data["target_port"], data["target_path"]))
