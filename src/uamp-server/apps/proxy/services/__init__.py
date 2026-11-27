"""代理规则服务。

其他组只依赖这里导出的名字（第 3 节的模块间接口）：
    match_rule(uri) -> ProxyRule | None
    check_conflicts(access_path, target_host=None, exclude_id=None, active_only=False) -> list[dict]
    # 冲突检测覆盖全部未删除的规则：停用的规则同样占住访问路径，重新启用永远不会撞上别的规则
    precheck_target(target_scheme, target_host, target_port, target_path) -> dict
    build_fragment(version_no=None) -> dict
"""

from .config import (  # noqa: F401
    app_codes,
    assert_safe,
    assert_target_allowed,
    build_fragment,
    compute_changes,
    parse_blocks,
    platform_self_targets,
    render_content,
    render_current,
    renderable_rules,
    rules_hash,
    sha256_hex,
    upstream_allowlists,
)
from .conflicts import (  # noqa: F401
    all_conflicts,
    check_conflicts,
    conflict_error,
    reserved_paths,
    same_target_hint,
    sync_conflict_status,
    validate_path,
)
from .precheck import (  # noqa: F401
    check_target,
    precheck_target,
    target_host_status,
    target_settings,
    validate_rule_target,
)
from .rules import (  # noqa: F401
    create_rule,
    delete_rule,
    disable_rule,
    effective_primary,
    enable_rule,
    mark_rules_published,
    match_rule,
    name_from_app,
    normalize_uri_path,
    pending_rule_count,
    primary_rule,
    promote_primary,
    rule_apps,
    rule_precheck,
    rules_by_ids,
    sync_rule_status,
    update_rule,
    validate_rule,
    validate_rule_name,
)
