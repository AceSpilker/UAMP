"""系统参数与工作台的接口。管理员、角色的接口在 apps.admin_user。"""
from __future__ import annotations

import json
import re
from typing import Any

from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView
from rest_framework.viewsets import ViewSet

from apps.system.services import grouped_for_api, overview, set_configs
from common.authentication import AdminSessionAuthentication
from common.permissions import RolePermission
from common.responses.json import ok
from common.utils.logmeta import set_log_meta

from .serializers import ConfigUpdateSerializer

# 名称像密钥的参数（密码、令牌、密钥）在操作日志里只记"改过"，不记取值
SENSITIVE_KEY = re.compile(r"password|secret|token|credential", re.IGNORECASE)
VALUE_PREVIEW = 40                  # 修改前后的值各最多保留 40 个字符
DESCRIPTION_MAX = 512               # operation_log.description 的列宽


def describe_changes(changes: list[dict[str, Any]]) -> str:
    """操作日志的说明：改了几项、每项修改前后的值。changes 是 set_configs 的返回值 [{config_key, old, new}]。"""
    if not changes:
        return "参数未变化：提交的取值与当前相同"
    parts = []
    for change in changes:
        key = str(change.get("config_key"))
        if SENSITIVE_KEY.search(key):
            parts.append(f"{key}（已修改）")
            continue
        parts.append(f"{key}：{_preview(change.get('old'))} → {_preview(change.get('new'))}")
    text = f"修改 {len(changes)} 项：" + "；".join(parts)
    return text[:DESCRIPTION_MAX]


def _preview(value: Any) -> str:
    text = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
    return text if len(text) <= VALUE_PREVIEW else text[:VALUE_PREVIEW - 1] + "…"


class ConfigsView(ViewSet):
    """GET configs/（system:config:view）、PUT configs/（system:config:update）。"""

    authentication_classes = [AdminSessionAuthentication]
    permission_classes = [IsAuthenticated, RolePermission]
    required_permissions = {"list": "system:config:view", "update": "system:config:update"}
    log_module = "system"
    log_action = "system.config.update"

    def list(self, request):
        return ok({"groups": grouped_for_api()})

    def update(self, request):
        serializer = ConfigUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        items = serializer.validated_data["items"]
        # 类型、取值范围、跨参数约束（会话时长、Agent 硬边界）都在这里校验：不合法抛 BizError(10001)，整批不保存
        changes = set_configs({item["config_key"]: item["config_value"] for item in items})
        # 传底层 Django request：操作日志中间件读的是 process_view 拿到的那个 HttpRequest，
        # 而 DRF 的 Request 只代理属性"读取"，往它身上挂的 _uamp_log_meta 中间件看不到
        set_log_meta(request._request, target_type="config", description=describe_changes(changes))
        return ok(None)


class DashboardOverviewView(APIView):
    """GET dashboard/overview/：登录即可，不看权限点。"""

    authentication_classes = [AdminSessionAuthentication]
    permission_classes = [IsAuthenticated]

    def get(self, request):
        return ok(overview())


__all__ = ["ConfigsView", "DashboardOverviewView", "describe_changes"]
