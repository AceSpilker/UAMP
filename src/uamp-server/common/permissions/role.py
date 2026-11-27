"""RolePermission：按视图声明的权限点校验；超级管理员直接放行。

视图上这样声明（键是 ViewSet 的 action 名）：
    class ApplicationViewSet(ModelViewSet):
        permission_classes = [IsAuthenticated, RolePermission]
        required_permissions = {
            "list": "app:application:list",   "retrieve": "app:application:view",
            "create": "app:application:create", "update": "app:application:update",
            "destroy": "app:application:delete", "enable": "app:application:enable",
        }
普通APIView（没有 action）直接写字符串：required_permissions = "nginx:config:publish"。
"""
from rest_framework.permissions import BasePermission

from .catalog import match_permission


class RolePermission(BasePermission):
    message = "无操作权限"

    def has_permission(self, request, view):
        user = request.user
        if not user or not getattr(user, "is_authenticated", False):
            return False
        if getattr(user, "is_superuser", False):
            return True
        required = getattr(view, "required_permissions", None)
        if isinstance(required, dict):
            action = getattr(view, "action", None)
            # action 可能是列表（list_route 之类的多映射），逐一取所需权限点
            actions = action if isinstance(action, (list, tuple)) else [action]
            codes = [required.get(a) for a in actions]
            codes = [c for c in codes if c]
            if not codes:
                # 未声明权限点的动作：只读放行；写操作没有声明权限点属于编码疏漏，一律拒绝
                return request.method in ("GET", "HEAD", "OPTIONS")
            granted = getattr(user, "permission_codes", ()) or ()
            return all(any(match_permission(str(p), code) for p in granted) for code in codes)
        if required is None:
            return request.method in ("GET", "HEAD", "OPTIONS")
        granted = getattr(user, "permission_codes", ()) or ()
        return any(match_permission(str(p), str(required)) for p in granted)
