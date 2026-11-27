"""content_guard 的单元测试（PUB-002 / PUB-007）：大小、控制字符、指令白名单、固定写法、目标网段。"""

import ipaddress

import pytest
from support import SAMPLE, block

from app import content_guard, errors, settings

TARGET_DENIED = "TARGET_NOT_ALLOWED"
DENIED = "FORBIDDEN_DIRECTIVE"


def rejected(text: str, code: str = DENIED) -> str:
    with pytest.raises(errors.ContentError) as info:
        content_guard.check(text)
    assert info.value.code == code
    return info.value.detail


def without(line: str, fragment: str | None = None) -> str:
    """从片段里去掉包含 line 的那些行。"""
    return "".join(
        raw + "\n" for raw in (fragment or block()).splitlines() if line not in raw
    )


# ---------- 接受 ----------


def test_real_generated_sample_is_accepted() -> None:
    content_guard.check(SAMPLE)                          # 设计文档里真实生成的三条规则
    content_guard.check(SAMPLE.replace("\n", "\r\n"))    # CRLF 换行同样接受


def test_comment_only_and_empty_fragments_are_accepted() -> None:
    content_guard.check("")
    content_guard.check("# UAMP 配置片段尚未发布。\n# 首次发布后由 Agent 原子替换本文件。\n")


@pytest.mark.parametrize(
    "target",
    [
        "10.0.0.1:80",
        "172.16.0.1:8000",
        "172.31.255.254:1",
        "192.168.1.1:65535",
        "127.0.0.1:8081",
        "127.255.255.255:1",
        "[::ffff:a00:11]:80",            # 10.0.0.17 的 IPv4 映射写法
    ],
)
def test_targets_inside_the_default_allowlist_are_accepted(target: str) -> None:
    content_guard.check(block(target=target))


@pytest.mark.parametrize(
    "rewrite", ["/$1", "/app/$1", "/a-b_9/nested/x/$1"]
)
def test_template_rewrite_forms_are_accepted(rewrite: str) -> None:
    content_guard.check(block(rewrite=rewrite))
    content_guard.check(block(rewrite=None))              # 保留前缀：没有 rewrite


def test_template_directives_are_accepted() -> None:
    content_guard.check(
        block(
            rewrite="/app/$1",
            extra=(
                "proxy_set_header X-Real-IP $remote_addr;",
                "proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;",
                "proxy_set_header X-Forwarded-Proto $scheme;",
                "proxy_set_header X-Forwarded-Host $http_host;",
                "proxy_set_header Cookie $uamp_upstream_cookie;",
                "proxy_set_header Upgrade $http_upgrade;",
                "proxy_set_header Connection $uamp_connection;",
                'proxy_set_header Cookie "";',
                'proxy_set_header X-Client-Name "data-sys";',
                'proxy_set_header X-Empty "";',
                "proxy_ssl_server_name on;",
                "proxy_ssl_name 10.0.0.11;",
                "proxy_connect_timeout 500ms;",
                "proxy_read_timeout 1h;",
                'proxy_cookie_path "/data/" "/data/";',
            ),
        )
    )
    content_guard.check(block().replace("http://$uamp_target", "https://$uamp_target"))


def test_comments_do_not_take_part_in_the_check() -> None:
    content_guard.check(
        "# 规则 #1 数据管理系统 | 应用: DATA_SYS | 模式: 剥离前缀 { root /etc; return 301;\n"
        + block().replace("    set", "    set", 1)
        + "location ^~ /task/ {  # 任务管理系统\n"
        + block(segment="task").split("\n", 1)[1]
    )


# ---------- 明确禁止的指令 ----------


@pytest.mark.parametrize(
    ("line", "word"),
    [
        ("include /etc/passwd;", "include"),
        ("auth_request off;", "auth_request"),
        ("auth_request_set $x $upstream_http_x;", "auth_request"),
        ("root /srv/uamp;", "root"),
        ("alias /srv/;", "alias"),
        ('return 301 https://evil.example/;', "return"),
        ("lua_code_cache off;", "lua"),
        ('content_by_lua "ngx.say(1)";', "lua"),
        ("js_import hello from js/hello.js;", "js_"),
        ('perl_set $x "1";', "perl"),
        ("ssl_certificate /etc/nginx/certs/other.pem;", "ssl_certificate"),
        ("load_module modules/ngx_http_js_module.so;", "load_module"),
        ("try_files $uri =404;", "try_files"),
        ("error_page 404 = @fallback;", "error_page"),
        ("add_header X-Frame-Options DENY;", "add_header"),
    ],
)
def test_forbidden_directives_are_rejected(line: str, word: str) -> None:
    assert word in rejected(block(extra=(line,)))


@pytest.mark.parametrize("line", ["include /etc/passwd;", "root /srv;", "auth_request off;"])
def test_forbidden_directives_outside_any_location_are_rejected(line: str) -> None:
    assert line.split()[0] in rejected(line + "\n" + block())


def test_proxy_pass_cannot_name_a_host_directly() -> None:
    # 目标只能来自 set $uamp_target；直接写在 proxy_pass 里就绕开了目标网段
    for literal in (
        "http://169.254.169.254/latest/meta-data/",
        "http://10.0.0.11:8081/",
        "https://$http_host/",
        "http://$uamp_target/path/",
        "$uamp_target",
    ):
        rejected(block().replace("http://$uamp_target", literal))


def test_platform_session_cookie_cannot_be_forwarded() -> None:
    for line in (
        "proxy_set_header Cookie $http_cookie;",
        'proxy_set_header cookie "a=b";',
        'proxy_set_header Cookie "$http_cookie";',
    ):
        assert "Cookie" in rejected(block(extra=(line,)))


# ---------- set / rewrite / location 的固定写法 ----------


@pytest.mark.parametrize(
    "line",
    [
        'set $uamp_target "$http_host";',
        "set $uamp_target 10.0.0.1:80;",
        'set $uamp_target "10.0.0.1";',
        'set $uamp_target "user:pass@10.0.0.1:80";',
        'set $uamp_target "http://10.0.0.1:80";',
        'set $uamp_target "10.0.0.1:80/x";',
        'set $uamp_target "10.0.0.1:$port";',
        "set $uamp_target '10.0.0.1:80';",
        'set $other "10.0.0.1:80";',
    ],
)
def test_other_set_forms_are_rejected(line: str) -> None:
    assert "set" in rejected(block(extra=(line,)))


def test_set_with_braced_variable_syntax_is_rejected() -> None:
    # "${...}" 是 nginx 的另一种变量写法，模板不会生成；它带花括号，按"花括号"规则拒绝同样成立
    assert "嵌套" in rejected(block(extra=('set "${uamp_target}" "10.0.0.1:80";',)))


@pytest.mark.parametrize(
    "line",
    [
        "rewrite ^/data/(.*)$ /$1 last;",
        "rewrite ^/data/(.*)$ /$1 permanent;",
        "rewrite ^/data/(.*)$ https://evil.example/$1 break;",
        "rewrite ^/data/(.*)$ /app$1 break;",
        "rewrite ^/data/(.*)$ //$1 break;",
        "rewrite ^/data/(.*)$ /app//x/$1 break;",
        "rewrite ^/data/(.*)$ /App/$1 break;",
        "rewrite ^/other/(.*)$ /$1 break;",        # 前缀必须与所在 location 一致
        "rewrite ^/data/(.*) /$1 break;",
        "rewrite ^/data/(.*)$ /$1 break redirect;",
        "rewrite ^ /index.html break;",
    ],
)
def test_other_rewrite_forms_are_rejected(line: str) -> None:
    assert "rewrite" in rejected(block(extra=(line,)))


@pytest.mark.parametrize(
    "header",
    [
        "location /data/ {",
        "location ~ ^/data {",
        "location ^~ /a/b/ {",
        "location ^~ /Data/ {",
        "location = /data {",
        "location @named {",
        "location ^~ /data {",
        "location ^~ /data/{",
        'location ^~ /data/ { set $uamp_target "10.0.0.1:80";',
        "location ^~ /-data/ {",
        "location ^~ /" + "a" * 64 + "/ {",
    ],
)
def test_other_location_forms_are_rejected(header: str) -> None:
    assert "location" in rejected(header + "\n" + block().split("\n", 1)[1])


@pytest.mark.parametrize("segment", ["admin", "portal", "static", "api", "healthz", "readyz"])
def test_reserved_paths_are_rejected(segment: str) -> None:
    assert "保留路径" in rejected(block(segment=segment))


@pytest.mark.parametrize("segment", ["_uamp", "favicon.ico", "robots.txt"])
def test_paths_outside_the_single_segment_form_are_rejected(segment: str) -> None:
    rejected(block(segment=segment))


# ---------- 结构 ----------


def test_each_location_declares_exactly_one_target() -> None:
    assert "未声明目标" in rejected(without("set $uamp_target"))
    rejected(without("proxy_pass"))
    assert "多个目标" in rejected(block(extra=('set $uamp_target "10.0.0.12:8082";',)))
    rejected(block(extra=("proxy_pass https://$uamp_target;",)))
    rejected(block().replace("proxy_pass http://$uamp_target;", "proxy_pass http://uamp_backend;"))


def test_duplicate_locations_are_rejected() -> None:
    assert "重复" in rejected(block() + block())
    content_guard.check(block(segment="data") + block(segment="task"))


@pytest.mark.parametrize(
    "extra",
    [
        ("if ($request_method = POST) {", "    return 403;", "}"),
        ("location ^~ /x/ {", "}"),
        ("limit_except GET {", "    deny all;", "}"),
    ],
)
def test_block_nesting_is_rejected(extra: tuple[str, ...]) -> None:
    rejected(block(extra=extra))


def test_unbalanced_braces_are_rejected() -> None:
    assert "没有闭合" in rejected(block().rsplit("}", 1)[0])        # 少一个 }
    rejected(block() + "}\n")                                       # 多一个 }


def test_one_directive_per_line() -> None:
    assert "一行只能有一条" in rejected(
        block(extra=("proxy_read_timeout 5s; proxy_send_timeout 5s;",))
    )
    rejected(block(extra=("proxy_read_timeout 5s proxy_send_timeout 5s;",)))


@pytest.mark.parametrize(
    "line",
    [
        'proxy_set_header X-A "a\\"b";',
        'proxy_set_header X-A "a;b";',
        'proxy_set_header X-A "a#b";',
        'proxy_set_header X-A "a{b}";',
        'proxy_set_header X-A "a b',
        "proxy_set_header X-A a b;",
        'proxy_set_header X-A "a\\\\b";',
        'proxy_set_header "X-A" "b";',
    ],
)
def test_header_values_cannot_change_the_instruction_structure(line: str) -> None:
    rejected(block(extra=(line,)))


def test_access_log_must_stay_in_the_platform_log_directory() -> None:
    for line in (
        "access_log /etc/nginx/uamp/x.log uamp_json;",
        "access_log /var/log/uamp/../nginx/access.log uamp_json;",
        "access_log off;",
        "access_log /var/log/uamp-access.json uamp_json;",
    ):
        rejected(block(extra=(line,)))


@pytest.mark.parametrize(
    "line",
    [
        "proxy_http_version 2;",
        "proxy_ssl_server_name maybe;",
        "proxy_ssl_name $host;",
        "proxy_connect_timeout 5 seconds;",
        "proxy_connect_timeout -1s;",
        "proxy_read_timeout $timeout;",
        'proxy_cookie_path ~^/foo(.*) ^/bar$1;',
        'proxy_cookie_path / "/Data/";',
    ],
)
def test_arguments_of_whitelisted_directives_are_constrained(line: str) -> None:
    rejected(block(extra=(line,)))


# ---------- 控制字符与大小 ----------


@pytest.mark.parametrize("control", ["\t", "\x00", "\x0b", "\x1b", "\x7f", "\x85", "\u2028"])
def test_control_characters_are_rejected(control: str) -> None:
    assert "控制字符" in rejected("# 规则 名称" + control + "\n" + block())
    rejected(block(extra=("proxy_set_header X-A \"a" + control + "b\";",)))


def test_oversized_content_is_too_large(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "MAX_CONTENT_BYTES", 200)
    with pytest.raises(errors.ContentTooLargeError) as info:
        content_guard.check(block())
    assert info.value.status == 413


def test_unencodable_text_is_rejected() -> None:
    rejected("# \ud800")


# ---------- 目标地址 ----------


@pytest.mark.parametrize(
    "target",
    [
        "8.8.8.8:80",
        "172.32.0.1:80",
        "192.169.0.1:80",
        "126.255.255.255:1",
        "169.254.169.254:80",            # 链路本地（云元数据接口）
        "[fe80::1]:80",
        "0.0.0.0:80",                    # 未指定
        "224.0.0.1:80",                  # 组播
        "10.0.0.1:0",
        "10.0.0.1:65536",
        "10.1:80",                       # 全是数字和点，却不是合法地址
        "10.0.0.999:80",
        "[::ffff:a9fe:a9fe]:80",         # 169.254.169.254 的 IPv4 映射写法
        "[::1]:80",
        "[fd00::1]:80",
        "[:::]:80",
        "evil.example:80",               # 域名后缀白名单为空：不允许任何域名目标
    ],
)
def test_targets_outside_the_allowlist_are_rejected(target: str) -> None:
    rejected(block(target=target), TARGET_DENIED)


def test_special_addresses_stay_denied_even_when_allowlisted(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        settings,
        "UPSTREAM_ALLOWLIST",
        (ipaddress.ip_network("0.0.0.0/0"), ipaddress.ip_network("::/0")),
    )
    content_guard.check(block(target="8.8.8.8:80"))                       # 放开之后普通地址可用
    content_guard.check(block(target="[2606:4700::1111]:443"))
    for target in ("0.0.0.0:80", "224.0.0.1:80", "169.254.169.254:80", "[fe80::1]:80", "[ff02::1]:80", "[::]:80"):
        rejected(block(target=target), TARGET_DENIED)


def test_ipv6_targets_need_an_ipv6_entry(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        settings,
        "UPSTREAM_ALLOWLIST",
        settings.UPSTREAM_ALLOWLIST + (ipaddress.ip_network("fd00::/8"),),
    )
    content_guard.check(block(target="[fd00::1]:8081"))
    rejected(block(target="[::1]:80"), TARGET_DENIED)


def test_domain_targets_must_match_an_allowlisted_suffix(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "UPSTREAM_DOMAIN_ALLOWLIST", ("data-app", "corp.local"))
    for target in ("data-app:8000", "corp.local:80", "x.corp.local:80", "a.b.corp.local:80"):
        content_guard.check(block(target=target))
    # 后缀匹配以点为边界（RULE-006）
    for target in ("evildcorp.local:80", "other:80", "xdata-app:80", "corp.local.evil.example:80"):
        rejected(block(target=target), TARGET_DENIED)


def test_check_target_reports_the_port_range() -> None:
    with pytest.raises(errors.ContentError) as info:
        content_guard.check_target("10.0.0.1", 70000, "测试")
    assert info.value.code == TARGET_DENIED
    assert "端口" in info.value.detail
