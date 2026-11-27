"""代理规则：增删改查、启停、配置同步状态（config_status）、按 URI 匹配规则。

config_status 的流转：
- 新建、修改、启用 → pending（待发布）；停用 → disabled；
- 预览 / 发布时的全量冲突检测把冲突的启用规则标为 conflict（不参与生成），不再冲突的回到 pending；
- 发布成功后，参与生成的规则全部置为 published；回滚成功后按线上内容逐条对账（见 sync_rule_status）。
"""
from __future__ import annotations

import re
from typing import Any
from urllib.parse import unquote

from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.application.models import Application
from common.context import get_admin_id
from common.exceptions.errors import NOT_FOUND, BizError, param_error
from common.validators import validate_extra_headers, validate_target_path, validate_timeout

from ..models import ProxyRule
from .config import MODE_LABELS, assert_safe, compute_changes, render_content, render_current, upstream_allowlists
from .conflicts import check_conflicts, conflict_error, validate_path
from .precheck import check_target, validate_rule_target

STATUS_PENDING = "pending"
STATUS_PUBLISHED = "published"
STATUS_CONFLICT = "conflict"
STATUS_DISABLED = "disabled"
STATUSES = (STATUS_PENDING, STATUS_PUBLISHED, STATUS_CONFLICT, STATUS_DISABLED)

NAME_MAX = 50
# 名称会写进生成配置的注释行：只允许单行文本，不能含 #、花括号、尖括号与控制字符。
# 末尾三个是 Python 的 splitlines() 也当作换行的字符，放进注释会让自检把后半行当成指令
_NAME_FORBIDDEN = re.compile(r"[\x00-\x1f\x7f\x85\u2028\u2029#{}<>]")
# 写进配置片段的字段：其中任何一个变了，规则就需要重新发布
RENDER_FIELDS = (
    "name", "access_path", "path_mode", "target_scheme", "target_host", "target_port", "target_path",
    "enable_websocket", "host_header_mode", "rewrite_cookie_path", "connect_timeout", "read_timeout", "send_timeout",
    "extra_headers",
)
EDITABLE_FIELDS = (*RENDER_FIELDS, "is_active", "remark")
TIMEOUT_FIELDS = ("connect_timeout", "read_timeout", "send_timeout")
DEFAULTS: dict[str, Any] = {
    "path_mode": "strip", "target_path": "/", "enable_websocket": False, "host_header_mode": "platform",
    "rewrite_cookie_path": True, "connect_timeout": 5, "read_timeout": 60, "send_timeout": 60, "extra_headers": [],
    "is_active": True, "remark": None,
}


def _update(queryset, **fields) -> int:
    """批量更新。不走 save()，更新人与更新时间要自己写。"""
    return queryset.update(**fields, updated_by=get_admin_id(), updated_at=timezone.now())


def _save(rule: ProxyRule, **kwargs) -> None:
    """保存，并把唯一索引冲突（并发保存同一路径）翻译成 30003。"""
    try:
        with transaction.atomic():
            rule.save(**kwargs)
    except IntegrityError:
        raise conflict_error(check_conflicts(rule.access_path, exclude_id=rule.pk)) from None


# ------------------------------------------------------------------ 字段规则
def validate_rule_name(value) -> str:
    text = str(value or "").strip()
    if not 1 <= len(text) <= NAME_MAX or _NAME_FORBIDDEN.search(text):
        raise param_error("name", f"规则名称须为 1–{NAME_MAX} 个字符的单行文本，不能含 #、花括号、尖括号与控制字符")
    return text


def name_from_app(app_name: str) -> str:
    """主规则的名称取应用名称：去掉不能写进注释的字符，压成一行。"""
    text = re.sub(r"\s+", " ", _NAME_FORBIDDEN.sub(" ", str(app_name or ""))).strip()
    return (text or "主规则")[:NAME_MAX]


def _check_fields(values: dict) -> dict:
    """枚举与范围的兜底校验，返回规范化后的字段。

    序列化器已经校验过；这里再过一遍，保证绕过序列化器直接调用服务时同样不会写进非法值。
    """
    values["name"] = validate_rule_name(values.get("name"))
    if values["path_mode"] not in MODE_LABELS:
        raise param_error("path_mode", "转发模式只能是 keep 或 strip")
    if values["host_header_mode"] not in ("platform", "upstream"):
        raise param_error("host_header_mode", "Host 头只能是 platform 或 upstream")
    for name in TIMEOUT_FIELDS:
        values[name] = validate_timeout(values[name], name, maximum=3600)
    values["extra_headers"] = validate_extra_headers(values["extra_headers"])
    values["target_path"] = validate_target_path(values["target_path"])
    return values


def _assert_renderable(rule: ProxyRule) -> None:
    """把这一条规则单独渲染成片段并自检。

    字段白名单管不到组合效果：请求头的值里夹着 location、exec 这类字样时，发布前的整体自检才会拒绝，
    而且报不出是哪条规则。保存时先渲染一遍，问题在表单里就暴露出来。
    """
    content = render_content([rule], {rule.application_id: "APP"}, version_no=0, generated_at="check")
    allowlist, _ = upstream_allowlists()
    assert_safe(content, allowlist)


def validate_rule(rule: ProxyRule, *, exclude_id: int | None = None) -> None:
    """保存、启用前的规则判断：访问路径（格式、保留路径、冲突）→ 目标地址（网段、域名后缀）→ 渲染自检。

    不通过抛 BizError(30002 / 30004 / 30003 / 30005 / 30006)。
    """
    rule.access_path = validate_path(rule.access_path)
    conflicts = check_conflicts(rule.access_path, exclude_id=exclude_id)
    if conflicts:
        raise conflict_error(conflicts)
    rule.target_scheme, rule.target_host, rule.target_port, _ = validate_rule_target(
        rule.target_scheme, rule.target_host, rule.target_port,
    )
    _assert_renderable(rule)


def _get_application(application_id: int) -> Application:
    app = Application.objects.filter(pk=application_id).first()
    if app is None:
        raise BizError(NOT_FOUND, detail="应用不存在") from None
    return app


# ------------------------------------------------------------------ 增删改
def create_rule(*, application_id: int, data: dict, is_primary: bool = False) -> ProxyRule:
    """新增规则（为已有应用追加路径，或随应用一起创建主规则）。"""
    _get_application(application_id)
    values = _check_fields({**DEFAULTS, **{key: data[key] for key in EDITABLE_FIELDS if key in data}})
    rule = ProxyRule(
        application_id=application_id, is_primary=is_primary,
        config_status=STATUS_PENDING if values["is_active"] else STATUS_DISABLED, **values,
    )
    validate_rule(rule)
    _save(rule)
    return rule


def update_rule(rule: ProxyRule, data: dict) -> ProxyRule:
    """更新规则。写进配置的字段有变化时置为待发布；未启用的规则保持 disabled。"""
    before, previous_status = {name: getattr(rule, name) for name in RENDER_FIELDS}, rule.config_status
    for name in EDITABLE_FIELDS:
        if name in data:
            setattr(rule, name, data[name])
    values = _check_fields({key: getattr(rule, key) for key in EDITABLE_FIELDS})
    for key, value in values.items():
        setattr(rule, key, value)
    validate_rule(rule, exclude_id=rule.pk)
    changed = any(getattr(rule, name) != before[name] for name in RENDER_FIELDS)
    if not rule.is_active:
        rule.config_status = STATUS_DISABLED
    elif changed or previous_status == STATUS_CONFLICT:
        rule.config_status = STATUS_PENDING
    _save(rule)
    return rule


def delete_rule(rule: ProxyRule) -> None:
    """逻辑删除：访问路径随之可以给新的规则使用；内容留在配置历史里，下次发布才在 Nginx 上生效。"""
    with transaction.atomic():
        application_id = rule.application_id
        if rule.is_active:
            rule.is_active = False
            rule.save(update_fields=["is_active"])
        rule.delete()
        if rule.is_primary:
            promote_primary(application_id)


def enable_rule(rule: ProxyRule) -> ProxyRule:
    """启用：重新执行冲突检测（与全部未删除的规则比较）与目标地址校验（白名单可能已被收紧）。"""
    if rule.is_active:
        return rule
    validate_rule(rule, exclude_id=rule.pk)
    rule.is_active, rule.config_status = True, STATUS_PENDING
    _save(rule, update_fields=["is_active", "config_status"])
    return rule


def disable_rule(rule: ProxyRule) -> ProxyRule:
    """停用：规则不参与生成，下次发布后它的 location 才从 Nginx 上消失。"""
    if rule.is_active or rule.config_status != STATUS_DISABLED:
        rule.is_active, rule.config_status = False, STATUS_DISABLED
        _save(rule, update_fields=["is_active", "config_status"])
    return rule


# ------------------------------------------------------------------ 主规则
def effective_primary(rules: list[ProxyRule]) -> ProxyRule | None:
    """一组按 id 升序的规则里，哪一条是主规则：标记为主规则的那条；没有标记时取 id 最小的那条。"""
    for rule in rules:
        if rule.is_primary:
            return rule
    return rules[0] if rules else None


def primary_rule(application_id: int) -> ProxyRule | None:
    rules = list(ProxyRule.objects.filter(application_id=application_id).order_by("id"))
    return effective_primary(rules)


def promote_primary(application_id: int) -> ProxyRule | None:
    """主规则被删除后，把该应用剩余规则中 id 最小的一条提升为主规则。"""
    rule = ProxyRule.objects.filter(application_id=application_id).order_by("id").first()
    if rule is None:
        return None
    if not rule.is_primary:
        rule.is_primary = True
        rule.save(update_fields=["is_primary"])
    return rule


def rules_by_ids(ids) -> dict[int, ProxyRule]:
    """按 id 取规则 {id: ProxyRule}，一次查询；已删除的规则不在其中。"""
    wanted = {int(item) for item in (ids or ()) if item}
    if not wanted:
        return {}
    return {rule.pk: rule for rule in ProxyRule.objects.filter(id__in=wanted)}


def rule_apps(rules) -> dict[int, Application]:
    """规则所属应用的映射 {id: Application}，一次查询，供输出应用编码与名称。"""
    from apps.application.services import apps_by_ids

    return apps_by_ids({rule.application_id for rule in rules})


# ------------------------------------------------------------------ 匹配
def normalize_uri_path(uri: str) -> str:
    """按 Nginx 匹配 location 之前的做法归一化请求路径：去查询串、百分号解码、合并斜杠、消化 . 与 ..。

    鉴权子请求拿到的是浏览器发来的原始地址（/data%2Fx、//data/x、/./data/x、/data/../api/x），
    而 Nginx 是按归一化之后的路径选择 location 的。这里不照样归一化，就会把请求算到另一个应用头上。
    """
    path = unquote(str(uri or "").split("?", 1)[0])
    segments: list[str] = []
    for segment in path.split("/"):
        if segment in ("", "."):
            continue
        if segment == "..":
            if segments:
                segments.pop()
            continue
        segments.append(segment)
    return "/" + "/".join(segments)


def match_rule(uri: str) -> ProxyRule | None:
    """按原始 URI（去查询串）匹配未删除的规则：前缀匹配，最长优先，以 / 为边界。

    /data 匹配 /data、/data/x，不匹配 /datax；没有匹配返回 None。已停用但尚未重新发布的规则同样会命中——
    它的 location 还在线上，鉴权必须照样进行。
    """
    segments = [segment for segment in normalize_uri_path(uri).split("/") if segment]
    candidates = ["/" + "/".join(segments[:size]) for size in range(len(segments), 0, -1)]
    wanted = set(candidates)
    best: ProxyRule | None = None
    for rule in ProxyRule.objects.filter(access_path__in=candidates):
        # 库的排序规则不区分大小写：/Data 不能命中 /data，这里再按原样比一次
        if rule.access_path in wanted and (best is None or len(rule.access_path) > len(best.access_path)):
            best = rule
    return best


# ------------------------------------------------------------------ 发布后的状态同步
def rule_precheck(rule: ProxyRule) -> dict:
    return check_target(rule.target_scheme, rule.target_host, rule.target_port, rule.target_path)


def pending_rule_count() -> int:
    return ProxyRule.objects.filter(is_active=True, config_status=STATUS_PENDING).count()


def mark_rules_published() -> int:
    """发布成功：参与生成的规则（启用且未标记冲突）全部置为已发布。"""
    return _update(ProxyRule.objects.filter(is_active=True).exclude(config_status=STATUS_CONFLICT),
                   config_status=STATUS_PUBLISHED)


def sync_rule_status(content: str) -> None:
    """回滚成功后按线上内容对账：当前规则渲染出来与线上那一块一致 → published；不一致或不在线上 → pending。

    对账依赖"片段格式固定"这一点，所以复用变更清单的解析器。无法生成当前内容时（例如某个目标已不在白名单）
    保守处理：启用中的规则全部置为待发布。
    """
    active = ProxyRule.objects.filter(is_active=True).exclude(config_status=STATUS_CONFLICT)
    try:
        current = render_current()
    except Exception:
        _update(active, config_status=STATUS_PENDING)
        return
    # 与线上不一致（added / modified）或线上已经没有这个 location（removed）的规则，都回到待发布
    changed = {item["rule_id"] for item in compute_changes(content, current) if item["rule_id"]}
    _update(active.filter(id__in=changed), config_status=STATUS_PENDING)
    _update(active.exclude(id__in=changed), config_status=STATUS_PUBLISHED)


__all__ = [
    "EDITABLE_FIELDS",
    "RENDER_FIELDS",
    "STATUSES",
    "STATUS_CONFLICT",
    "STATUS_DISABLED",
    "STATUS_PENDING",
    "STATUS_PUBLISHED",
    "check_target",
    "compute_changes",
    "create_rule",
    "delete_rule",
    "disable_rule",
    "effective_primary",
    "enable_rule",
    "mark_rules_published",
    "match_rule",
    "name_from_app",
    "normalize_uri_path",
    "pending_rule_count",
    "primary_rule",
    "promote_primary",
    "rule_apps",
    "rule_precheck",
    "rules_by_ids",
    "sync_rule_status",
    "update_rule",
    "validate_rule",
    "validate_rule_name",
]
