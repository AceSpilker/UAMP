"""应用分组与应用菜单管理的接口：/api/v1/manage/app-groups/… 与 /api/v1/manage/portal-menus/"""
from __future__ import annotations

from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from common.permissions import RolePermission
from common.responses.json import ok
from common.utils.logmeta import set_log_meta

from .serializers import (
    AppGroupInputSerializer,
    AppGroupSerializer,
    GroupSortSerializer,
    MenuAppSerializer,
    MenuGroupSerializer,
    PortalMenuSerializer,
    group_data,
)
from .services import (
    create_group,
    delete_group,
    get_group,
    list_groups,
    portal_menu_data,
    save_portal_menu,
    sort_groups,
    update_group,
)


class AppGroupViewSet(viewsets.ViewSet):
    permission_classes = [IsAuthenticated, RolePermission]
    lookup_value_regex = r"\d+"
    http_method_names = ["get", "post", "put", "delete", "head", "options"]     # 更新只有整体替换（PUT），不提供 PATCH
    required_permissions = {
        "list": "app:group:list",
        "create": "app:group:create",
        "retrieve": "app:group:list",
        "update": "app:group:update",
        "destroy": "app:group:delete",
        "sort": "app:group:update",
    }
    log_module = "app"
    log_action = {
        "create": "app.group.create",
        "update": "app.group.update",
        "destroy": "app.group.delete",
        "sort": "app.group.sort",
    }

    def initial(self, request, *args, **kwargs):
        # PATCH 这类未提供的方法在权限判断之前就按 405 拒绝，而不是落到"无操作权限"的 403
        if request.method.lower() not in self.http_method_names:
            self.http_method_not_allowed(request, *args, **kwargs)
        return super().initial(request, *args, **kwargs)

    def list(self, request, *args, **kwargs):
        # 不分页：分组数量很少，前端一次取全
        return ok(AppGroupSerializer(list_groups(), many=True).data)

    def create(self, request, *args, **kwargs):
        serializer = AppGroupInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        group = create_group(dict(serializer.validated_data))
        set_log_meta(request, target_type="app_group", target_id=group.pk,
                     description=f"新增分组 {group.code} {group.name}")
        return ok(group_data(group))

    def retrieve(self, request, *args, **kwargs):
        return ok(group_data(get_group(kwargs["pk"])))

    def update(self, request, *args, **kwargs):
        group = get_group(kwargs["pk"])
        serializer = AppGroupInputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = dict(serializer.validated_data)
        data.pop("code", None)                     # 编码创建后不可修改，提交了也忽略
        group = update_group(group, data)
        set_log_meta(request, target_type="app_group", target_id=group.pk, description=f"编辑分组 {group.code}")
        return ok(group_data(group))

    def destroy(self, request, *args, **kwargs):
        group = get_group(kwargs["pk"])
        set_log_meta(request, target_type="app_group", target_id=group.pk, description=f"删除分组 {group.code}")
        delete_group(group)
        return ok(None)

    @action(detail=False, methods=["put"], url_path="sort")
    def sort(self, request, *args, **kwargs):
        serializer = GroupSortSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        orders = serializer.validated_data["orders"]
        sort_groups(orders)
        order_text = "、".join(f"#{item['id']}→{item['sort']}" for item in orders)
        set_log_meta(request, target_type="app_group", description=f"调整分组顺序：{order_text}")
        return ok(None)


class _MethodAction:
    """普通 APIView 没有 action，RolePermission 按视图的 action 取权限点：这里用请求方法名顶上。"""

    @property
    def action(self) -> str | None:
        method = getattr(getattr(self, "request", None), "method", "")
        return {"get": "retrieve", "put": "update", "post": "create", "delete": "destroy"}.get((method or "").lower())


class PortalMenuView(_MethodAction, APIView):
    permission_classes = [IsAuthenticated, RolePermission]
    required_permissions = {"retrieve": "app:menu:view", "update": "app:menu:update"}
    log_module = "app"
    log_action = "app.menu.update"            # 字符串：普通 APIView 没有 action 名，中间件直接用它

    def get(self, request):
        data = portal_menu_data()
        return ok({
            "groups": MenuGroupSerializer(data["groups"], many=True).data,
            "ungrouped": MenuAppSerializer(data["ungrouped"], many=True).data,
        })

    def put(self, request):
        serializer = PortalMenuSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        save_portal_menu(data)
        summary = f"分组 {len(data.get('groups') or [])} 项，应用 {len(data.get('apps') or [])} 项"
        set_log_meta(request, target_type="portal_menu", description=f"保存应用菜单（{summary}）")
        return ok(None)


__all__ = ["AppGroupViewSet", "PortalMenuView"]
