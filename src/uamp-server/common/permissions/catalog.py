"""权限点目录：固定常量，由版本控制维护。格式为 模块:资源:动作。

角色是权限点的集合，支持通配：app:* 表示应用管理全部功能，proxy:rule:* 表示代理规则的全部动作。
高危操作（发布、回滚、重载、重新签发、强制下线）各自单独成点，便于职责分离。
"""
from __future__ import annotations

# 模块 → 资源 → 动作
PERMISSIONS: dict[str, dict[str, tuple[str, ...]]] = {
    "app": {
        "application": ("list", "view", "create", "update", "delete", "enable"),
        "group": ("list", "create", "update", "delete"),
        "menu": ("view", "update"),
    },
    "auth": {
        "code": ("list", "view", "create", "update", "delete", "enable", "extend", "reissue", "assign",
                 "revoke-session"),
        "usage": ("list", "export"),
    },
    "proxy": {
        "rule": ("list", "create", "update", "delete", "enable"),
    },
    "nginx": {
        "config": ("view", "validate", "publish", "rollback", "reload"),
        "log": ("view",),
    },
    "monitor": {
        "health": ("view", "check"),
        "nginx": ("view",),
        "access-log": ("list", "export"),
    },
    "system": {
        "admin": ("list", "create", "update", "enable", "reset-password"),
        "role": ("list", "create", "update", "delete"),
        "config": ("view", "update"),
    },
    "audit": {
        "operation-log": ("list",),
    },
}

MODULE_LABELS = {
    "app": "应用管理",
    "auth": "授权管理",
    "proxy": "代理管理",
    "nginx": "Nginx 配置",
    "monitor": "运行监控",
    "system": "系统管理",
    "audit": "审计日志",
}

RESOURCE_LABELS = {
    ("app", "application"): "应用",
    ("app", "group"): "应用分组",
    ("app", "menu"): "门户菜单",
    ("auth", "code"): "授权码",
    ("auth", "usage"): "授权使用记录",
    ("proxy", "rule"): "代理规则",
    ("nginx", "config"): "配置",
    ("nginx", "log"): "错误日志",
    ("monitor", "health"): "健康检查",
    ("monitor", "nginx"): "Nginx 状态",
    ("monitor", "access-log"): "访问日志",
    ("system", "admin"): "管理员",
    ("system", "role"): "角色",
    ("system", "config"): "系统参数",
    ("audit", "operation-log"): "操作日志",
}

ACTION_LABELS = {
    "list": "查看列表",
    "view": "查看详情",
    "create": "新增",
    "update": "编辑",
    "delete": "删除",
    "enable": "启用与停用",
    "reissue": "重新签发",
    "extend": "延期与提前失效",
    "assign": "授权分配",
    "revoke-session": "强制下线",
    "export": "导出",
    "validate": "校验",
    "publish": "发布",
    "rollback": "回滚",
    "reload": "重载",
    "check": "立即检查",
}

# 全部权限点（展开后的集合）
ALL_PERMISSIONS: frozenset[str] = frozenset(
    f"{module}:{resource}:{action}"
    for module, resources in PERMISSIONS.items()
    for resource, actions in resources.items()
    for action in actions
)

# 后台菜单：页面键 → (路由, 进入所需的权限点；None 表示登录即可, 所属分组)
MENUS: tuple[tuple[str, str, str | None, str], ...] = (
    ("dashboard", "/admin/dashboard", None, "dashboard"),
    ("app.list", "/admin/app/list", "app:application:list", "app"),
    ("app.group", "/admin/app/group", "app:group:list", "app"),
    ("app.menu", "/admin/app/menu", "app:menu:view", "app"),
    ("auth.code", "/admin/auth/code", "auth:code:list", "auth"),
    ("auth.assign", "/admin/auth/assign", "auth:code:assign", "auth"),
    ("auth.usage", "/admin/auth/usage", "auth:usage:list", "auth"),
    ("proxy.rule", "/admin/proxy/rule", "proxy:rule:list", "proxy"),
    ("proxy.nginx", "/admin/proxy/nginx", "nginx:config:view", "proxy"),
    ("proxy.publish", "/admin/proxy/publish", "nginx:config:view", "proxy"),
    ("proxy.history", "/admin/proxy/history", "nginx:config:view", "proxy"),
    ("monitor.health", "/admin/monitor/health", "monitor:health:view", "monitor"),
    ("monitor.nginx", "/admin/monitor/nginx", "monitor:nginx:view", "monitor"),
    ("monitor.access-log", "/admin/monitor/access-log", "monitor:access-log:list", "monitor"),
    ("system.admin", "/admin/system/admin", "system:admin:list", "system"),
    ("system.role", "/admin/system/role", "system:role:list", "system"),
    ("system.config", "/admin/system/config", "system:config:view", "system"),
    ("system.operation-log", "/admin/system/operation-log", "audit:operation-log:list", "system"),
)

MENU_GROUPS = ("dashboard", "app", "auth", "proxy", "monitor", "system")
MENU_GROUP_LABELS = {
    "dashboard": "工作台",
    "app": "应用管理",
    "auth": "授权管理",
    "proxy": "代理管理",
    "monitor": "运行监控",
    "system": "系统管理",
}


def match_permission(granted: str, required: str) -> bool:
    """granted 是否覆盖 required。支持 * 与 模块:* 与 模块:资源:* 三种通配。"""
    if not granted:
        return False
    if granted == "*":
        return True
    g_parts = granted.split(":")
    r_parts = required.split(":")
    for g, r in zip(g_parts, r_parts, strict=False):
        if g == "*":
            return True
        if g != r:
            return False
    return len(g_parts) == len(r_parts)


def has_permission(permissions, required: str) -> bool:
    return any(match_permission(str(p), required) for p in permissions or ())


def menus_for(permissions, is_superuser: bool = False) -> list[str]:
    """当前管理员可以进入的页面键列表，顺序与后台菜单一致。"""
    keys = []
    for page_key, _path, permission, _group in MENUS:
        if permission is None or is_superuser or has_permission(permissions, permission):
            keys.append(page_key)
    return keys


def permission_catalog() -> list[dict]:
    """权限点目录（按模块分组），供权限树渲染：[{module, label, resources: [{resource, label, actions}]}]。"""
    modules = []
    for module, resources in PERMISSIONS.items():
        module_item = {
            "module": module,
            "label": MODULE_LABELS.get(module, module),
            "resources": [],
        }
        for resource, actions in resources.items():
            module_item["resources"].append({
                "resource": resource,
                "label": RESOURCE_LABELS.get((module, resource), resource),
                "actions": [
                    {
                        "code": f"{module}:{resource}:{action}",
                        "action": action,
                        "label": ACTION_LABELS.get(action, action),
                    }
                    for action in actions
                ],
            })
        modules.append(module_item)
    return modules
