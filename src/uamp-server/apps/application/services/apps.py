"""应用：新增、编辑、启停、删除，以及对主规则与相关缓存的处理。

应用"是什么"在应用表，"怎么访问"在代理规则表。新增应用时两部分一起填写、在一个事务里同时创建应用与主规则；
接口返回时把主规则的接入字段一并带出，对前端而言与"一张表单"一致。
"""
from __future__ import annotations

import logging

from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.proxy.models import ProxyRule
from apps.proxy.services import create_rule, name_from_app, precheck_target, primary_rule, update_rule
from common.context import get_admin_id
from common.exceptions.errors import APP_CODE_EXISTS, BizError, param_error

from ..models import Application
from .cache import invalidate_app_cache
from .icon_probe import probe_app_icon

logger = logging.getLogger("uamp.app")

# 保存应用之后的两项联网检查（连通性预检、图标探测）只作提示，不阻止保存。
# 测试里把它关掉：用例里的目标地址都是不存在的内网 IP，真去连只会把每个用例拖慢好几秒。
RUN_SAVE_PROBES = True

BUSINESS_FIELDS = (
    "name", "group_id", "description", "show_in_portal", "icon_auto_refresh", "health_enabled", "health_path",
)
# 主规则里决定"应用首页在哪"的字段：其中任何一个变了，保存后要重新探测图标
ADDRESS_FIELDS = ("access_path", "target_scheme", "target_host", "target_port", "target_path", "path_mode")

NO_PRECHECK: dict = {"reachable": False, "status_code": None, "latency_ms": None, "error": "未执行连通性预检"}


def _address(rule) -> tuple:
    return tuple(getattr(rule, name) for name in ADDRESS_FIELDS)


def _precheck(rule) -> dict:
    """保存之后的连通性预检：目标刚刚校验过，这里不再校验（一次解析抖动不能让已保存成功的请求报错）。"""
    if not RUN_SAVE_PROBES:
        return dict(NO_PRECHECK)
    try:
        return precheck_target(rule.target_scheme, rule.target_host, rule.target_port, rule.target_path, validate=False)
    except Exception as exc:
        logger.warning("应用 #%s 的连通性预检失败: %s", rule.application_id, exc)
        return {**NO_PRECHECK, "error": f"预检失败：{type(exc).__name__}"}


def _probe_icon(app: Application) -> dict:
    """保存之后的图标探测：探测不到不影响应用保存，原因记在 icon_status / icon_error。"""
    if not RUN_SAVE_PROBES:
        return {"status": app.icon_status, "error": app.icon_error}
    return probe_app_icon(app)


def create_app(data: dict) -> dict:
    """新增应用与主规则（一个事务）。返回 {app, rule, precheck, icon}。

    规则的校验与单独新增规则完全一样：格式、保留路径、冲突、目标网段，不通过时整体不保存。
    """
    payload = dict(data)
    rule_data = dict(payload.pop("rule"))
    payload.pop("code", None)
    code = str(data.get("code") or "").strip()
    if not code:
        raise param_error("code", "应用编码必填")
    # 编码删除后仍然占用（会写进访问日志与操作记录，不允许被新应用复用），所以连同已删除的一起查
    if Application.all_objects.filter(code=code).exists():
        raise BizError(APP_CODE_EXISTS) from None
    with transaction.atomic():
        app = Application(code=code, **{name: payload[name] for name in BUSINESS_FIELDS if name in payload})
        try:
            app.save()
        except IntegrityError:                        # 并发创建了同一个编码：唯一索引兜底
            raise BizError(APP_CODE_EXISTS) from None
        rule = create_rule(
            application_id=app.pk, is_primary=True,
            data={**rule_data, "name": name_from_app(app.name)},
        )
    invalidate_app_cache()                            # 提交之后才能删缓存
    return {"app": app, "rule": rule, "precheck": _precheck(rule), "icon": _probe_icon(app)}


def update_app(app: Application, data: dict) -> dict:
    """更新业务字段（编码不可修改，提交了也忽略）；带了 rule 时更新主规则的目标与路径字段。

    访问路径或目标变了，保存后重新探测图标。返回 {app, icon}：icon 为 None 表示这次没有重新探测。
    """
    payload = dict(data)
    rule_data = payload.pop("rule", None)
    payload.pop("code", None)
    before = None
    with transaction.atomic():
        fields = [name for name in BUSINESS_FIELDS if name in payload]
        for name in fields:
            setattr(app, name, payload[name])
        if fields:
            app.save(update_fields=fields)
        if rule_data is not None:
            primary = primary_rule(app.pk)
            if primary is None:
                # 应用的规则已经被删光：按提交的接入信息重新建一条主规则
                primary = create_rule(
                    application_id=app.pk, is_primary=True,
                    data={**rule_data, "name": name_from_app(app.name)},
                )
            else:
                before = _address(primary)
                primary = update_rule(primary, rule_data)
    address_changed = rule_data is not None and (before is None or before != _address(primary))
    return {"app": app, "icon": _probe_icon(app) if address_changed else None}


def delete_app(app: Application) -> None:
    """逻辑删除：应用与其全部规则打删除标记并停用规则、授权关联一并打标记；提交后清"启用应用"缓存。

    在线会话不结束：它们失去这个应用，下一次请求即 403。健康检查随着应用消失自然停止。
    """
    with transaction.atomic():
        rules = ProxyRule.objects.filter(application_id=app.pk)
        # 先停用再打删除标记；查询集的 update() 不走 save()，更新人与更新时间要自己写
        rules.update(is_active=False, updated_by=get_admin_id(), updated_at=timezone.now())
        rules.delete()
        app.delete()
        from apps.authorization.services import remove_app_from_codes  # 认证授权组提供：授权关联打标记并失效缓存

        remove_app_from_codes(app.pk)
    invalidate_app_cache()


def _reset_health(app: Application) -> None:
    app.health_status, app.last_check_at = "unknown", None
    app.last_http_status, app.last_latency_ms, app.last_error, app.failed_count = None, None, None, 0


def enable_app(app: Application) -> Application:
    """启用：健康摘要回到"未检测"，下一次检查重新开始。立即生效，不需要重新发布配置。"""
    if app.is_active:
        return app
    app.is_active = True
    _reset_health(app)
    app.save(update_fields=["is_active", "health_status", "last_check_at", "last_http_status", "last_latency_ms",
                            "last_error", "failed_count"])
    invalidate_app_cache()
    return app


def disable_app(app: Application) -> Application:
    """停用：门户不再展示、鉴权接口对它返回 403、健康检查停止；代理规则仍保留在配置中。立即生效。"""
    if app.is_active:
        app.is_active = False
        app.save(update_fields=["is_active"])
        invalidate_app_cache()
    return app


def check_health(app_id: int) -> dict:
    """立即执行一次健康检查（监控日志组实现）：{status, http_status, latency_ms, error, checked_at}。"""
    from apps.monitor.services import check_app_now

    return check_app_now(app_id)


def app_code_stats(app_id: int) -> dict:
    """删除确认框要列的影响范围：关联的授权码数与它们的在线会话数（认证授权组实现）。"""
    from apps.authorization.services import app_code_stats as stats

    result = stats(app_id) or {}
    return {
        "code_count": int(result.get("code_count") or 0),
        "online_sessions": int(result.get("online_sessions") or 0),
    }


def primary_map(apps) -> dict[int, ProxyRule]:
    """一批应用各自的主规则 {application_id: ProxyRule}，一次查询。

    标记了主规则的取它；没有标记的取 id 最小的那条（与代理规则服务里的口径一致）。
    """
    ids = [app.pk for app in apps]
    result: dict[int, ProxyRule] = {}
    if not ids:
        return result
    rules = ProxyRule.objects.filter(application_id__in=ids).order_by("application_id", "-is_primary", "id")
    for rule in rules:
        result.setdefault(rule.application_id, rule)
    return result


__all__ = [
    "ADDRESS_FIELDS",
    "BUSINESS_FIELDS",
    "RUN_SAVE_PROBES",
    "app_code_stats",
    "check_health",
    "create_app",
    "delete_app",
    "disable_app",
    "enable_app",
    "primary_map",
    "update_app",
]
