"""内容安全校验：大小、控制字符、指令白名单、目标网段。

Agent 不信任上游。Django 生成配置时已逐字段校验并在渲染后自检，这里对收到的内容独立再校验一遍，
任何一层不通过都不会写入文件。与 Django 侧相比这里更进一步：白名单里的每条指令都只接受模板能生成的
那几种参数形态。只按指令名放行是不够的——那样一行 proxy_pass http://169.254.169.254/; 就能绕开目标
网段，一行 proxy_set_header Cookie $http_cookie; 就能把平台会话 Cookie 原样转发给应用。

片段的结构固定为：注释行与若干个 location 块，块外没有任何指令，块内不嵌套别的块。
"""

import ipaddress
import re
from dataclasses import dataclass

from . import settings
from .errors import ContentError, ContentTooLargeError

# 平台保留路径（nginx-config.md）：应用 location 不得占用
RESERVED_SEGMENTS = frozenset(
    {"admin", "portal", "static", "api", "_uamp", "healthz", "readyz", "favicon.ico", "robots.txt"}
)

# 与 Django 的 access_path 规则一致：单段、小写、字母或数字开头、最长 63 个字符
_ACCESS_SEGMENT = r"[a-z0-9][a-z0-9-]{0,62}"

# 三条固定写法的指令：只接受模板里的那一种形态，其余任何参数形态一律拒绝。
# _LOCATION_RE 匹配整行；_SET_RE、_REWRITE_RE 匹配去掉指令名与结尾分号之后的参数部分。
_LOCATION_RE = re.compile(r"^location \^~ /(?P<segment>" + _ACCESS_SEGMENT + r")/ \{$")
_SET_RE = re.compile(r'^\$uamp_target "(?P<host>\[[0-9A-Fa-f:]+\]|[A-Za-z0-9.-]+):(?P<port>[0-9]{1,5})"$')
_REWRITE_RE = re.compile(r"^\^/(?P<segment>" + _ACCESS_SEGMENT + r")/\(\.\*\)\$ /(?:[A-Za-z0-9_-]+/)*\$1 break$")

_PROXY_PASS_RE = re.compile(r"https?://\$uamp_target")

# 与 Django 侧对请求头值的约束相同：值里不能有双引号、分号、井号、反斜杠与花括号——防止拼入配置后改变指令结构
_HEADER_NAME = r"[A-Za-z0-9!#$%&'*+.^_|~-]+"
_HEADER_VALUE_EXCLUDED = '"\\;#{}'


def _printable(excluded: str, start: int) -> str:
    """可打印 ASCII 去掉 excluded 之后的字符类内容（逐字符转义，避免手写区间出错）。"""
    return "".join(re.escape(chr(code)) for code in range(start, 0x7F) if chr(code) not in excluded)


_QUOTED_VALUE = '"(?P<quoted>[' + _printable(_HEADER_VALUE_EXCLUDED, 0x20) + r']*)"'
_BARE_VALUE = "(?P<bare>[" + _printable(_HEADER_VALUE_EXCLUDED, 0x21) + "]+)"
_HEADER_NAME_RE = re.compile(_HEADER_NAME)
_HEADER_VALUE_RE = re.compile("(?:" + _QUOTED_VALUE + "|" + _BARE_VALUE + ")")

# proxy_cookie_path <源路径> <目标路径>：路径只能是若干段小写字母、数字与连字符，不接受正则写法
_PATH_VALUE = r'(?:/(?:[a-z0-9-]+/)*|"/(?:[a-z0-9-]+/)*")'
_PROXY_COOKIE_PATH_RE = re.compile(_PATH_VALUE + " " + _PATH_VALUE)

_TIMEOUT_RE = re.compile(r"[0-9]{1,7}(?:ms|s|m|h)?")
_ARG_PATTERNS = {
    "proxy_http_version": re.compile(r"1\.[01]"),
    "proxy_ssl_server_name": re.compile(r"(?:on|off)"),
    "proxy_ssl_name": re.compile(r"(?:[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?|\[[0-9A-Fa-f:]+\])"),
    "proxy_connect_timeout": _TIMEOUT_RE,
    "proxy_read_timeout": _TIMEOUT_RE,
    "proxy_send_timeout": _TIMEOUT_RE,
}

ALLOWED_DIRECTIVES = frozenset(
    {"location", "set", "rewrite", "proxy_pass", "proxy_set_header", "proxy_cookie_path", "access_log"}
    | set(_ARG_PATTERNS)
)

_NEVER_ALLOWED = {
    "include": "include 由平台配置决定，片段不能引入其他文件",
    "load_module": "片段不能加载模块",
    "ssl_certificate": "证书由平台站点配置提供",
    "ssl_certificate_key": "证书由平台站点配置提供",
    "auth_request": "鉴权由站点配置统一提供，片段里出现 auth_request 就等于能关掉某个应用的鉴权",
    "auth_request_set": "鉴权由站点配置统一提供，片段不能出现 auth_request 系列指令",
    "root": "片段只做代理，不能对外提供文件",
    "alias": "片段只做代理，不能对外提供文件",
    "return": "片段只做代理，不能自己构造响应或跳转",
}

# 换行（0x0a）、回车（0x0d）之外的控制字符（含制表符）、DEL、C1 控制字符、Unicode 行/段分隔符
_CONTROL_RE = re.compile(r"[\x00-\x09\x0b\x0c\x0e-\x1f\x7f-\x9f\u2028\u2029]")
_NAME_RE = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_NUMERIC_HOST_RE = re.compile(r"[0-9.]+")


def _reject(lineno: int, reason: str) -> ContentError:
    return ContentError("FORBIDDEN_DIRECTIVE", f"第 {lineno} 行: {reason}")


def _forbidden_reason(name: str) -> str | None:
    reason = _NEVER_ALLOWED.get(name)
    if reason is not None:
        return f"禁止的指令 {name}：{reason}"
    if "lua" in name or name.startswith(("js_", "perl")) or "exec" in name:
        return f"禁止的指令 {name}：不允许脚本类扩展"
    return None


@dataclass
class _Location:
    segment: str
    lineno: int
    targets: int = 0        # set $uamp_target 的条数
    passes: int = 0         # proxy_pass 的条数
    rewrites: int = 0

    @property
    def title(self) -> str:
        return f"location ^~ /{self.segment}/"


def check_target(host: str, port: int, where: str) -> None:
    """IP 目标按网段判断，域名目标按后缀判断（Agent 不接入网络，不解析域名）。链路本地、组播与未指定地址始终禁止。"""
    if not 1 <= port <= 65535:
        raise ContentError("TARGET_NOT_ALLOWED", f"{where}: 端口不在 1–65535 内")
    bare = host[1:-1] if host.startswith("[") else host
    try:
        address: ipaddress.IPv4Address | ipaddress.IPv6Address | None = ipaddress.ip_address(bare)
    except ValueError:
        address = None
    if address is None:
        # 全是数字和点却不是合法 IP（10.1、10.0.0.999）：写法不合法，不当作域名处理
        if host.startswith("[") or _NUMERIC_HOST_RE.fullmatch(bare):
            raise ContentError("TARGET_NOT_ALLOWED", f"{where}: 主机写法不合法") from None
        _check_domain(bare, where)
        return
    candidates = [address]
    mapped = getattr(address, "ipv4_mapped", None)      # [::ffff:a9fe:a9fe] 这类 IPv4 映射地址按内层的 IPv4 判断
    if mapped is not None:
        candidates.append(mapped)
    for item in candidates:
        if item.is_link_local or item.is_multicast or item.is_unspecified:
            raise ContentError("TARGET_NOT_ALLOWED", f"{where}: 链路本地、组播与未指定地址始终禁止")
    allowed = any(
        item.version == network.version and item in network
        for item in candidates
        for network in settings.UPSTREAM_ALLOWLIST
    )
    if not allowed:
        raise ContentError("TARGET_NOT_ALLOWED", f"{where}: 不在允许网段内")


def _check_domain(host: str, where: str) -> None:
    name = host.lower().rstrip(".")
    allowed = any(
        name == suffix or name.endswith(f".{suffix}") for suffix in settings.UPSTREAM_DOMAIN_ALLOWLIST
    )
    if not allowed:
        raise ContentError(
            "TARGET_NOT_ALLOWED", f"{where}: 域名目标不在允许的域名后缀内（Agent 不解析域名，只按后缀判断）"
        )


def check(content: str) -> None:
    """不通过时抛 ContentTooLargeError 或 ContentError（FORBIDDEN_DIRECTIVE / TARGET_NOT_ALLOWED），具体原因在 detail 里。"""
    try:
        data = content.encode("utf-8")
    except UnicodeEncodeError:
        raise ContentError("FORBIDDEN_DIRECTIVE", "配置内容不是合法的 Unicode 文本") from None
    if len(data) > settings.MAX_CONTENT_BYTES:
        raise ContentTooLargeError(f"配置内容 {len(data)} 字节，超过上限 {settings.MAX_CONTENT_BYTES} 字节")
    control = _CONTROL_RE.search(content)
    if control is not None:
        raise ContentError("FORBIDDEN_DIRECTIVE", f"配置内容含控制字符 U+{ord(control.group()):04X}")

    seen: set[str] = set()
    current: _Location | None = None
    for lineno, raw in enumerate(content.splitlines(), start=1):
        body = raw.split("#", 1)[0].strip()        # 注释只是说明文字，不参与检查
        if not body:
            continue
        if current is None:
            current = _open_location(body, lineno, seen)
        elif body == "}":
            _close_location(current, lineno)
            current = None
        else:
            _check_directive(body, current, lineno)
    if current is not None:
        raise _reject(current.lineno, f"{current.title} 没有闭合")


def _open_location(body: str, lineno: int, seen: set[str]) -> _Location:
    name = body.split(None, 1)[0]
    match = _LOCATION_RE.fullmatch(body)
    if match is None:
        reason = _forbidden_reason(name.rstrip("{;"))
        if reason is None:
            if name == "location" or "{" in body or "}" in body:
                reason = "片段里只能有 location 块，写法只能是 location ^~ /xxx/ {"
            else:
                reason = f"不允许的指令: {name.rstrip(';')}（片段里只能有 location 块）"
        raise _reject(lineno, reason)
    segment = match.group("segment")
    if segment in RESERVED_SEGMENTS:
        raise _reject(lineno, f"/{segment}/ 是平台保留路径")
    if segment in seen:
        raise _reject(lineno, f"{_Location(segment, lineno).title} 重复")
    seen.add(segment)
    return _Location(segment, lineno)


def _close_location(location: _Location, lineno: int) -> None:
    if location.targets != 1:
        reason = "存在未声明目标的 location" if location.targets == 0 else "声明了多个目标"
        raise _reject(lineno, f"{location.title} {reason}，必须恰好有一条 set $uamp_target")
    if location.passes != 1:
        raise _reject(lineno, f"{location.title} 必须恰好有一条 proxy_pass http://$uamp_target;")


def _check_directive(body: str, location: _Location, lineno: int) -> None:
    if "{" in body or "}" in body:
        raise _reject(lineno, "不允许的块嵌套，片段里只能有 location 块")
    if not body.endswith(";") or body.count(";") != 1:
        raise _reject(lineno, "一行只能有一条以分号结尾的指令")
    statement = body[:-1]
    name, _, args = statement.partition(" ")
    args = args.strip()
    if not _NAME_RE.fullmatch(name):
        raise _reject(lineno, "无法识别的指令")
    reason = _forbidden_reason(name)
    if reason is not None:
        raise _reject(lineno, reason)

    if name == "set":
        match = _SET_RE.fullmatch(args)
        if match is None:
            raise _reject(lineno, 'set 只接受模板中的一种写法: set $uamp_target "主机:端口";')
        host, port = match.group("host"), int(match.group("port"))
        check_target(host, port, f"{location.title} 的目标 {host}:{port}")
        location.targets += 1
    elif name == "rewrite":
        match = _REWRITE_RE.fullmatch(args)
        if match is None or match.group("segment") != location.segment:
            raise _reject(
                lineno,
                f"rewrite 只接受模板中的一种写法: rewrite ^/{location.segment}/(.*)$ /…/$1 break;",
            )
        location.rewrites += 1
        if location.rewrites > 1:
            raise _reject(lineno, f"{location.title} 内只能有一条 rewrite")
    elif name == "proxy_pass":
        if not _PROXY_PASS_RE.fullmatch(args):
            raise _reject(
                lineno, "proxy_pass 只能是 proxy_pass http://$uamp_target; 目标必须通过 set $uamp_target 声明"
            )
        location.passes += 1
    elif name == "proxy_set_header":
        _check_set_header(args, lineno)
    elif name == "proxy_cookie_path":
        if not _PROXY_COOKIE_PATH_RE.fullmatch(args):
            raise _reject(lineno, 'proxy_cookie_path 只接受 proxy_cookie_path / "/路径/"; 这种写法')
    elif name == "access_log":
        _check_access_log(args, lineno)
    else:
        pattern = _ARG_PATTERNS.get(name)
        if pattern is None:
            raise _reject(lineno, f"不允许的指令: {name}")
        if not pattern.fullmatch(args):
            raise _reject(lineno, f"指令写法不合法: {body}")


def _check_set_header(args: str, lineno: int) -> None:
    name, _, value = args.partition(" ")
    match = _HEADER_VALUE_RE.fullmatch(value) if _HEADER_NAME_RE.fullmatch(name) else None
    if match is None:
        raise _reject(
            lineno,
            '指令写法不合法: proxy_set_header 头名称 "值";（值里不能有双引号、分号、井号、反斜杠与花括号）',
        )
    quoted, bare = match.group("quoted"), match.group("bare")
    if name.lower() == "cookie" and not (quoted == "" or bare == "$uamp_upstream_cookie"):
        # 平台会话 Cookie 的剥离由站点配置统一提供；写成 $http_cookie 就等于把平台令牌转发给了应用
        raise _reject(lineno, 'Cookie 头只能是 $uamp_upstream_cookie（已剥离平台会话）或 ""')


def _check_access_log(args: str, lineno: int) -> None:
    log_dir = settings.ERROR_LOG.parent
    pattern = re.escape(str(log_dir)) + r"/[A-Za-z0-9._-]+ [A-Za-z0-9_]+"
    if not re.fullmatch(pattern, args):
        raise _reject(
            lineno, f"access_log 只能写 {log_dir} 目录下的日志文件（暂存校验会把这个目录改写到暂存目录）"
        )
