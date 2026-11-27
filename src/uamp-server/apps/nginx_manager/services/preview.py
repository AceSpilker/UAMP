"""配置预览：按当前规则生成片段与变更清单、冲突清单，并对新增和修改的目标做连通性预检。不调用 Agent。

预览是发布前的"所见即所得"：这里生成的内容就是确认之后发布的内容，rules_hash 也在这里交给前端，
发布时重新计算比对——预览之后有人改了规则，发布会被拒绝（30009），必须重新预览。
"""
from __future__ import annotations

import logging
from concurrent.futures import ThreadPoolExecutor

from apps.proxy.services import build_fragment, check_target, compute_changes, rules_by_ids, sync_conflict_status

from .history import current_version, next_version_no

logger = logging.getLogger("uamp.nginx")

PRECHECK_WORKERS = 8


def _precheck_one(rule, app_code: str) -> dict:
    try:
        result = check_target(rule.target_scheme, rule.target_host, rule.target_port, rule.target_path)
    except Exception as exc:                               # 预检只作提示，任何异常都不能打断预览
        result = {
            "reachable": False, "status_code": None, "latency_ms": None, "error": f"预检失败：{type(exc).__name__}",
        }
    return {"access_path": rule.access_path, "app_code": app_code, **result}


def precheck_changes(changes: list[dict]) -> list[dict]:
    """对变更清单里新增、修改的规则各做一次 TCP + HTTP 预检，并行执行（每个目标最多 3 秒）。

    结果只用于警告"地址通但服务没起"这一类 nginx -t 发现不了的问题，不阻止发布。
    """
    targets = [
        (item["rule_id"], item.get("app_code") or "")
        for item in changes if item["type"] in ("added", "modified") and item.get("rule_id")
    ]
    rules = rules_by_ids([rule_id for rule_id, _app_code in targets])
    items = [(rules[rule_id], app_code) for rule_id, app_code in targets if rule_id in rules]
    if not items:
        return []
    with ThreadPoolExecutor(max_workers=min(PRECHECK_WORKERS, len(items))) as pool:
        return list(pool.map(lambda entry: _precheck_one(*entry), items))


def build_preview() -> dict:
    """Preview（契约第 8 节）：content、content_hash、rules_hash、rule_count、version_no、changes、conflicts、precheck。

    version_no 是这次发布将得到的序号。冲突的启用规则标记为 conflict 并列在 conflicts 里，不参与生成。
    """
    conflicts = sync_conflict_status()
    version_no = next_version_no()
    fragment = build_fragment(version_no=version_no)       # 含整体自检：不安全时抛 30006
    current = current_version()
    changes = compute_changes(current.content if current is not None else "", fragment["content"])
    return {
        "content": fragment["content"],
        "content_hash": fragment["content_hash"],
        "rules_hash": fragment["rules_hash"],
        "rule_count": fragment["rule_count"],
        "version_no": version_no,
        "changes": changes,
        "conflicts": conflicts,
        "precheck": precheck_changes(changes),
    }


__all__ = ["build_preview", "precheck_changes"]
