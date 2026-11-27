"""配置片段生成：渲染模板、渲染后的整体自检、规则指纹、变更清单。

安全性不依赖模板转义（这里是 Nginx 配置而不是 HTML，模板里显式关闭了自动转义），而依赖两层校验：
每个字段入库前通过白名单正则，渲染后再由 assert_safe 做整体自检——Agent 收到内容后会用相同的规则独立再校验一遍。
只渲染启用的规则，按访问路径排序，相同的规则集每次生成的内容只有"生成时间"一行不同。
"""
from __future__ import annotations

import hashlib
import json
import re
from typing import Any

from django.conf import settings
from django.template.loader import get_template
from django.utils import timezone

from common.exceptions.errors import CONFIG_UNSAFE, BizError
from common.validators import validate_target

from ..models import ProxyRule

TEMPLATE_NAME = "nginx/uamp.conf.tmpl"
MODE_LABELS = {"keep": "保留前缀", "strip": "剥离前缀"}
MAX_CONTENT_BYTES = 1_048_576
# 开启 WebSocket 的规则读超时固定取 3600s（nginx-config.md 字段表："透传 Upgrade 与 Connection 头，读超时取 3600s"，
# 生成示例的 /analysis 块即为 3600s）：长连接不能被规则的 read_timeout 字段掐断，渲染时忽略该字段取固定值
WEBSOCKET_READ_TIMEOUT = 3600
# 参与指纹计算的字段：生成到配置里的全部内容（application_id 对应注释里的应用编码，编码不可修改，二者等价）
HASH_FIELDS = (
    "id", "application", "name", "access_path", "path_mode", "target_scheme", "target_host", "target_port",
    "target_path", "enable_websocket", "host_header_mode", "rewrite_cookie_path",
    "connect_timeout", "read_timeout", "send_timeout", "extra_headers",
)

ALLOWED_DIRECTIVES = {
    "proxy_pass", "proxy_http_version", "proxy_set_header", "proxy_ssl_server_name",
    "proxy_ssl_name", "proxy_connect_timeout", "proxy_read_timeout", "proxy_send_timeout",
    "proxy_cookie_path", "access_log",
}
# 这三条指令只允许模板里的那一种写法，不接受任何其他参数形态
STRICT_LINE = {
    "location": r"^location \^~ /[a-z0-9-]+/ \{$",
    "set": r'^set \$uamp_target "(\[[0-9A-Fa-f:]+\]|[A-Za-z0-9.-]+):\d{1,5}";$',
    # 目标路径是"零个或多个以 / 结尾的目录名"：根路径是 /$1，子路径是 /app/$1；不能为空段，结尾必须带 /
    "rewrite": r"^rewrite \^/[a-z0-9-]+/\(\.\*\)\$ /(?:[A-Za-z0-9_-]+/)*\$1 break;$",
}
# 片段里绝不允许出现鉴权指令：鉴权由站点配置统一提供，片段若能写 auth_request off 就等于能关掉某个应用的鉴权
FORBIDDEN = ("include", "load_module", "ssl_certificate", "auth_request",
             "root ", "alias ", "return ", "lua", "js_", "perl", "exec")


def sha256_hex(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def upstream_allowlists() -> tuple[list[str], list[str]]:
    """系统参数里的目标允许网段与域名后缀白名单。"""
    from apps.system.services import get_config

    allowlist = get_config("nginx.upstream_allowlist", []) or []
    domains = get_config("nginx.upstream_domain_allowlist", []) or []
    return [str(item) for item in allowlist], [str(item) for item in domains]


def platform_self_targets() -> list[str]:
    """平台自身的入口地址（主机:端口），代理规则不得指向它们。

    settings.SELF_TARGETS 是完整清单：NGINX_SELF_TARGETS 追加项 + 平台域名 + 入口端口 + Nginx 容器名 + 回环地址。
    """
    targets = getattr(settings, "SELF_TARGETS", None) or getattr(settings, "NGINX_SELF_TARGETS", None) or ()
    return [str(item) for item in targets]


def assert_target_allowed(
    scheme: str,
    host: str,
    port: int,
    allowlist: list[str],
    *,
    domain_allowlist: list[str] | None = None,
    self_targets: list[str] | None = None,
) -> None:
    """与保存规则时同一套校验（common.validators.validate_target）：网段、域名后缀、禁止项、平台自身地址。

    自检阶段不通过按 30006 报告（与 Agent 侧 TARGET_NOT_ALLOWED 的处理一致），而不是保存时的 30005。
    域名后缀白名单与平台自身地址默认取当前系统参数与配置。
    """
    if domain_allowlist is None:
        _, domain_allowlist = upstream_allowlists()
    if self_targets is None:
        self_targets = platform_self_targets()
    try:
        validate_target(
            scheme, host, port, allowlist=allowlist, domain_allowlist=domain_allowlist, self_targets=self_targets,
        )
    except BizError as exc:
        reason = (exc.data or {}).get("detail") or exc.message
        raise BizError(CONFIG_UNSAFE, detail=f"目标地址 {scheme}://{host}:{port} 不在允许范围：{reason}") from None


def assert_safe(text: str, allowlist: list[str]) -> None:
    """渲染结果的最后一道闸：任何一条不满足即拒绝发布。"""
    if len(text.encode()) > 1_048_576:
        raise BizError(30006, detail="配置内容超过 1MB")
    code = []
    for line in text.splitlines():
        if any(ord(ch) < 32 or ord(ch) == 127 for ch in line):
            raise BizError(30006, detail="配置内容含控制字符")
        code.append(line.split("#", 1)[0])                  # 注释只是说明文字，不参与检查
    for body in (c.strip() for c in code if c.strip()):
        if body == "}":
            continue
        directive = body.split()[0]
        strict = STRICT_LINE.get(directive)
        if strict and not re.fullmatch(strict, body):
            raise BizError(30006, detail=f"指令写法不合法: {body}")
        if not strict and directive not in ALLOWED_DIRECTIVES:
            raise BizError(30006, detail=f"不允许的指令: {directive}")
        if not strict and (not body.endswith(";") or body.count(";") != 1):
            raise BizError(30006, detail=f"一行只能有一条指令: {body}")
    for word in FORBIDDEN:
        if word in "\n".join(code):
            raise BizError(30006, detail=f"配置内容包含禁止内容: {word.strip()}")
    target = (r'set \$uamp_target "(\[[^\]]+\]|[^":]+):(\d+)";\s+(?:rewrite [^\n]*\n\s+)?'
              r"proxy_pass (https?)://\$uamp_target;")
    targets = re.findall(target, "\n".join(code))
    if len(targets) != "\n".join(code).count("location "):   # 每个 location 恰好声明一个目标
        raise BizError(30006, detail="存在未声明目标的 location")
    for host, port, scheme in targets:
        assert_target_allowed(scheme, host, int(port), allowlist)   # 与保存规则时同一套校验


# ------------------------------------------------------------------ 渲染
def renderable_rules() -> list[ProxyRule]:
    """参与生成的规则：未删除、已启用、且没有被标记为冲突。按访问路径在 Python 里排序，结果不依赖数据库的排序规则。"""
    rules = ProxyRule.objects.filter(is_active=True).exclude(config_status="conflict")
    return sorted(rules, key=lambda rule: rule.access_path)


def app_codes(ids: set[int]) -> dict[int, str]:
    """规则所属应用的编码（经应用模块的服务读取，一次查询）。"""
    from apps.application.services import apps_by_ids

    return {app_id: app.code for app_id, app in apps_by_ids(ids).items()}


def _normalized_headers(headers) -> list[dict]:
    """附加请求头统一成 [{"name", "value"}]（两个值都是字符串），指纹与渲染都用这一份。"""
    result = []
    for item in headers if isinstance(headers, list) else []:
        if isinstance(item, dict):
            value = "" if item.get("value") is None else str(item.get("value"))
            result.append({"name": str(item.get("name", "")), "value": value})
    return result


def rule_context(rule: ProxyRule, app_code: str) -> dict:
    """模板里的一个规则。

    host_header：platform 传平台的访问地址（$http_host，带端口），upstream 传目标地址（$uamp_target）。
    开启 WebSocket 的规则读超时固定取 3600s（文档承诺，见 WEBSOCKET_READ_TIMEOUT），其余超时仍取字段值。
    """
    path_mode = rule.path_mode if rule.path_mode in MODE_LABELS else "strip"
    return {
        "id": rule.pk if rule.pk is not None else 0,
        "name": rule.name,
        "app_code": app_code,
        "mode_label": MODE_LABELS[path_mode],
        "access_path": rule.access_path,
        "path_mode": path_mode,
        "target_path": rule.target_path or "/",
        "target_scheme": rule.target_scheme,
        "target_host": rule.target_host,
        "target_port": int(rule.target_port),
        "host_header": "$http_host" if rule.host_header_mode != "upstream" else "$uamp_target",
        "enable_websocket": bool(rule.enable_websocket),
        "is_https": rule.target_scheme == "https",
        "extra_headers": _normalized_headers(rule.extra_headers),
        "connect_timeout": int(rule.connect_timeout),
        "read_timeout": WEBSOCKET_READ_TIMEOUT if rule.enable_websocket else int(rule.read_timeout),
        "send_timeout": int(rule.send_timeout),
        "rewrite_cookie_path": bool(rule.rewrite_cookie_path),
    }


def render_content(rules: list[ProxyRule], app_codes: dict[int, str], *, version_no: int | None = None,
                   generated_at: str | None = None) -> str:
    """只渲染，不做自检。规则必须已经通过字段白名单校验。"""
    template = get_template(TEMPLATE_NAME)
    stamp = generated_at or timezone.now().strftime("%Y-%m-%d %H:%M:%S")
    context = [
        rule_context(rule, app_codes.get(rule.application_id) or f"app#{rule.application_id}")
        for rule in sorted(rules, key=lambda item: item.access_path)
    ]
    return template.render(
        {"version_no": version_no if version_no is not None else "-", "generated_at": stamp, "rules": context},
    )


def _hash_rows(rules) -> list[dict]:
    rows = []
    for rule in rules:
        if isinstance(rule, ProxyRule):
            # application 用 id 而不是取关联对象，避免逐条回表
            row = {name: getattr(rule, name) for name in HASH_FIELDS if name != "application"}
            row["application"] = rule.application_id
        else:
            row = {name: rule.get(name) for name in HASH_FIELDS}
        row["extra_headers"] = _normalized_headers(row["extra_headers"])
        rows.append(row)
    return sorted(rows, key=lambda row: (row["access_path"] or "", row["id"] or 0))


def rules_hash(rules: list | None = None) -> str:
    """规则指纹：对"全部启用规则的关键字段"按固定顺序计算的 SHA-256。

    只取决于规则集，与生成时间、版本号无关：预览时记录，发布时重新计算比对，不一致说明预览之后有人改了规则。
    """
    if rules is None:
        rules = ProxyRule.objects.filter(is_active=True).exclude(config_status="conflict").values(*HASH_FIELDS)
    payload = json.dumps(_hash_rows(rules), ensure_ascii=False, sort_keys=True, separators=(",", ":"), default=str)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def build_fragment(version_no: int | None = None) -> dict:
    """按当前规则生成配置片段，并用当前的白名单做整体自检。

    返回 {content, content_hash, rules_hash, rule_count}；内容不安全时抛 BizError(30006)。
    内容与指纹取自同一批规则，避免两次查询之间规则被改动而互相对不上。
    """
    rules = renderable_rules()
    content = render_content(rules, app_codes({rule.application_id for rule in rules}), version_no=version_no)
    allowlist, _ = upstream_allowlists()
    assert_safe(content, allowlist)
    return {
        "content": content, "content_hash": sha256_hex(content),
        "rules_hash": rules_hash(rules), "rule_count": len(rules),
    }


def render_current(version_no: int | None = None) -> str:
    """只按当前规则渲染、不做自检：用于与线上内容逐条对账（回滚后同步规则状态）。"""
    rules = renderable_rules()
    return render_content(rules, app_codes({rule.application_id for rule in rules}), version_no=version_no)


# ------------------------------------------------------------------ 变更清单
_RULE_META = re.compile(r"^#\s*规则\s*#(\d+)\s+(.*?)\s*\|\s*应用:\s*(\S*)\s*\|\s*模式:\s*(.*?)\s*$")
_LOCATION = re.compile(r"^location \^~ (/[a-z0-9-]+/) \{$")
_SET = re.compile(r'^set \$uamp_target "(\[[^\]]+\]|[^":]+):(\d+)";$')
_REWRITE = re.compile(r"^rewrite \^/[a-z0-9-]+/\(\.\*\)\$ (.+)\$1 break;$")
_PROXY_PASS = re.compile(r"^proxy_pass (https?)://\$uamp_target;$")
_DIRECTIVE = re.compile(r"^(\S+)\s+(.*);$")
# 模板固定生成的请求头：它们由其他字段决定，不作为"附加请求头"比较
_FIXED_HEADERS = {"X-Real-IP", "X-Forwarded-For", "X-Forwarded-Proto", "X-Forwarded-Host", "Cookie"}
FIELD_ORDER = (
    "rule_id", "name", "target_scheme", "target_host", "target_port", "path_mode", "target_path", "host_header_mode",
    "enable_websocket", "rewrite_cookie_path", "connect_timeout", "read_timeout", "send_timeout", "extra_headers",
)


def _block_fields(lines: list[str]) -> dict[str, Any]:
    """把一个 location 的指令还原成字段值。只认生成器的固定写法。"""
    fields: dict[str, Any] = {
        "path_mode": "keep", "target_path": "/", "enable_websocket": False, "rewrite_cookie_path": False,
        "host_header_mode": "platform", "extra_headers": [],
    }
    for line in lines:
        matched = _DIRECTIVE.match(line)
        if not matched:
            continue
        directive, args = matched.group(1), matched.group(2)
        if directive == "set":
            found = _SET.match(line)
            if found:
                fields["target_host"], fields["target_port"] = found.group(1), int(found.group(2))
        elif directive == "proxy_pass":
            found = _PROXY_PASS.match(line)
            if found:
                fields["target_scheme"] = found.group(1)
        elif directive == "rewrite":
            found = _REWRITE.match(line)
            if found:
                fields["path_mode"], fields["target_path"] = "strip", found.group(1)
        elif directive == "proxy_set_header":
            name, _, value = args.partition(" ")
            value = value.strip()
            if len(value) >= 2 and value[0] == value[-1] == '"':
                value = value[1:-1]
            if name == "Host":
                fields["host_header_mode"] = "upstream" if value == "$uamp_target" else "platform"
            elif name in ("Upgrade", "Connection"):
                fields["enable_websocket"] = value in ("$http_upgrade", "$uamp_connection")
            elif name not in _FIXED_HEADERS:
                fields["extra_headers"].append({"name": name, "value": value})
        elif directive in ("proxy_connect_timeout", "proxy_read_timeout", "proxy_send_timeout"):
            fields[directive[len("proxy_"):]] = int(args.rstrip("s"))
        elif directive == "proxy_cookie_path":
            fields["rewrite_cookie_path"] = True
    return fields


def parse_blocks(content: str) -> dict[str, dict]:
    """把片段文本解析成 {访问路径: {rule_id, name, app_code, fields}}；认不出的行跳过。"""
    blocks: dict[str, dict] = {}
    meta: dict[str, Any] = {}
    current: dict | None = None
    for raw in (content or "").splitlines():
        stripped = raw.strip()
        if stripped.startswith("#"):
            found = _RULE_META.match(stripped)
            if found:
                meta = {"rule_id": int(found.group(1)), "name": found.group(2), "app_code": found.group(3)}
            continue
        code = stripped.split("#", 1)[0].strip()
        if not code:
            continue
        found = _LOCATION.match(code)
        if found:
            current = {"access_path": found.group(1)[:-1], **meta, "lines": []}
            blocks[current["access_path"]] = current
            meta = {}
        elif code == "}":
            current = None
        elif current is not None:
            current["lines"].append(code)
    for block in blocks.values():
        block["fields"] = _block_fields(block.pop("lines"))
    return blocks


def _change(kind: str, block: dict, fields: list[dict] | None = None) -> dict:
    return {
        "type": kind, "access_path": block["access_path"], "app_code": block.get("app_code") or "",
        "rule_id": block.get("rule_id"), "name": block.get("name") or "", "fields": fields,
    }


def compute_changes(old_content: str, new_content: str) -> list[dict]:
    """变更清单：逐条列出新增、修改（含修改的字段）、移除的规则。比较的是 location 块，与文件头无关。"""
    old_blocks, new_blocks = parse_blocks(old_content), parse_blocks(new_content)
    changes = [_change("added", new_blocks[path]) for path in sorted(new_blocks.keys() - old_blocks.keys())]
    for path in sorted(new_blocks.keys() & old_blocks.keys()):
        old, new = old_blocks[path], new_blocks[path]
        old_values = {**old["fields"], "rule_id": old.get("rule_id"), "name": old.get("name") or ""}
        new_values = {**new["fields"], "rule_id": new.get("rule_id"), "name": new.get("name") or ""}
        fields = [
            {"name": name, "old": old_values.get(name), "new": new_values.get(name)}
            for name in FIELD_ORDER
            if old_values.get(name) != new_values.get(name)
        ]
        if fields:
            changes.append(_change("modified", new, fields))
    changes += [_change("removed", old_blocks[path]) for path in sorted(old_blocks.keys() - new_blocks.keys())]
    return changes


__all__ = [
    "ALLOWED_DIRECTIVES",
    "FORBIDDEN",
    "STRICT_LINE",
    "app_codes",
    "assert_safe",
    "assert_target_allowed",
    "build_fragment",
    "compute_changes",
    "parse_blocks",
    "platform_self_targets",
    "render_content",
    "render_current",
    "renderable_rules",
    "rules_hash",
    "sha256_hex",
    "upstream_allowlists",
]
