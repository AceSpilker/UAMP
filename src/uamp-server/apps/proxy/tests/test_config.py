"""配置片段生成：渲染结果与设计文档示例逐块一致、渲染后的整体自检、规则指纹的稳定性、变更清单。

渲染与自检用内存里的规则对象（不需要数据库）；系统的目标白名单参数没有数据时取默认值（私有网段），
示例目标 10.0.0.x 在默认白名单内，不需要任何网络请求。
"""
import pytest

from apps.proxy.models import ProxyRule
from apps.proxy.services.config import (
    assert_safe,
    compute_changes,
    parse_blocks,
    render_content,
    rules_hash,
    sha256_hex,
)
from common.exceptions.errors import BizError

pytestmark = pytest.mark.django_db

ALLOW = ["10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "127.0.0.0/8"]
STAMP = {"version_no": 24, "generated_at": "2026-11-25 21:30:00"}


def rule(pk: int, path: str, host: str, port: int, **kwargs) -> ProxyRule:
    """文档示例里的规则。不落库，渲染只需要字段值。"""
    base = {
        "id": pk, "name": f"规则{pk}", "application_id": pk, "access_path": path, "target_scheme": "http",
        "target_host": host, "target_port": port, "target_path": "/", "path_mode": "strip",
        "enable_websocket": False, "host_header_mode": "platform", "rewrite_cookie_path": True,
        "connect_timeout": 5, "read_timeout": 60, "send_timeout": 60, "extra_headers": [], "is_primary": True,
        "config_status": "pending", "is_active": True,
    }
    base.update(kwargs)
    return ProxyRule(**base)


DOC_RULES = [
    rule(1, "/data", "10.0.0.11", 8081, name="数据管理系统"),
    # 开启 WebSocket 的规则：read_timeout 字段保持默认的 60，渲染出来的读超时必须是 3600s（文档字段表"读超时取 3600s"）
    rule(2, "/analysis", "10.0.0.12", 8082, name="数据分析系统", path_mode="keep", enable_websocket=True),
    rule(3, "/task", "10.0.0.13", 8083, name="任务管理系统", target_path="/app/"),
]
CODES = {1: "DATA_SYS", 2: "ANALYSIS_SYS", 3: "TASK_SYS"}

# 设计文档"生成结果示例"的三个 location 块（逐字节）
DOC_BLOCKS = {
    "/data/": """# 规则 #1 数据管理系统 | 应用: DATA_SYS | 模式: 剥离前缀
location ^~ /data/ {
    # 鉴权由站点配置（uamp-platform.conf）统一提供，本片段不含鉴权指令
    # 目标地址放在变量里：Nginx 在请求时解析，启动与校验都不依赖目标是否在线
    set $uamp_target "10.0.0.11:8081";
    rewrite ^/data/(.*)$ /$1 break;
    proxy_pass http://$uamp_target;
    proxy_http_version 1.1;
    proxy_set_header Host $http_host;
    proxy_set_header X-Real-IP $remote_addr;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_set_header X-Forwarded-Host $http_host;
    proxy_set_header Cookie $uamp_upstream_cookie;
    proxy_set_header Connection "";
    proxy_connect_timeout 5s;
    proxy_read_timeout 60s;
    proxy_send_timeout 60s;
    proxy_cookie_path / "/data/";
    access_log /var/log/uamp/uamp-access.json uamp_json;
}""",
    "/analysis/": """# 规则 #2 数据分析系统 | 应用: ANALYSIS_SYS | 模式: 保留前缀
location ^~ /analysis/ {
    # 鉴权由站点配置（uamp-platform.conf）统一提供，本片段不含鉴权指令
    # 目标地址放在变量里：Nginx 在请求时解析，启动与校验都不依赖目标是否在线
    set $uamp_target "10.0.0.12:8082";
    proxy_pass http://$uamp_target;
    proxy_http_version 1.1;
    proxy_set_header Host $http_host;
    proxy_set_header X-Real-IP $remote_addr;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_set_header X-Forwarded-Host $http_host;
    proxy_set_header Cookie $uamp_upstream_cookie;
    proxy_set_header Upgrade $http_upgrade;
    proxy_set_header Connection $uamp_connection;
    proxy_connect_timeout 5s;
    proxy_read_timeout 3600s;
    proxy_send_timeout 60s;
    proxy_cookie_path / "/analysis/";
    access_log /var/log/uamp/uamp-access.json uamp_json;
}""",
    "/task/": """# 规则 #3 任务管理系统 | 应用: TASK_SYS | 模式: 剥离前缀
location ^~ /task/ {
    # 鉴权由站点配置（uamp-platform.conf）统一提供，本片段不含鉴权指令
    # 目标地址放在变量里：Nginx 在请求时解析，启动与校验都不依赖目标是否在线
    set $uamp_target "10.0.0.13:8083";
    rewrite ^/task/(.*)$ /app/$1 break;
    proxy_pass http://$uamp_target;
    proxy_http_version 1.1;
    proxy_set_header Host $http_host;
    proxy_set_header X-Real-IP $remote_addr;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_set_header X-Forwarded-Host $http_host;
    proxy_set_header Cookie $uamp_upstream_cookie;
    proxy_set_header Connection "";
    proxy_connect_timeout 5s;
    proxy_read_timeout 60s;
    proxy_send_timeout 60s;
    proxy_cookie_path / "/task/";
    access_log /var/log/uamp/uamp-access.json uamp_json;
}""",
}


def blocks_of(content: str) -> dict[str, str]:
    """把片段文本按 location 块切开 {路径: 块文本}，块文本带上面的"# 规则"注释行，与文档示例逐块比较。"""
    out, current, comment = {}, None, None
    for line in content.splitlines():
        if line.startswith("# 规则"):
            comment = line
        elif line.startswith("location "):
            current = line.split()[2]
            out[current] = [comment, line] if comment else [line]
            comment = None
        elif current is not None:
            out[current].append(line)
            if line == "}":
                current = None
    return {key: "\n".join(value) for key, value in out.items()}


def verdict(text: str, allow=None) -> tuple[int, str | None]:
    try:
        assert_safe(text, ALLOW if allow is None else allow)
    except BizError as exc:
        return exc.code, (exc.data or {}).get("detail")
    return 0, None


def block(*lines: str, path: str = "data") -> str:
    head = "# ======================================================================\n# UAMP 自动生成\n"
    return head + f"location ^~ /{path}/ {{\n" + "".join(f"    {line}\n" for line in lines) + "}\n"


T = 'set $uamp_target "10.0.0.11:8081";'
P = "proxy_pass http://$uamp_target;"
W = "rewrite ^/data/(.*)$ /$1 break;"


# ---------------------------------------------------------------- 渲染
class TestRender:
    def test_与文档示例逐块一致(self):
        text = render_content(DOC_RULES, CODES, **STAMP)
        got = blocks_of(text)
        assert got == DOC_BLOCKS
        assert list(got) == ["/analysis/", "/data/", "/task/"]        # 生成顺序：访问路径字典序
        header = text.splitlines()[:5]
        assert header[2] == "# 版本: 24 | 生成时间: 2026-11-25 21:30:00 | 规则数: 3"

    def test_规则输入顺序不影响结果(self):
        assert render_content(list(reversed(DOC_RULES)), CODES, **STAMP) == render_content(DOC_RULES, CODES, **STAMP)

    def test_版本号与生成时间只影响文件头(self):
        first = render_content(DOC_RULES, CODES, **STAMP)
        later = render_content(DOC_RULES, CODES, version_no=25, generated_at="2026-12-01 08:00:00")
        assert later != first and later.splitlines()[5:] == first.splitlines()[5:]

    def test_不带版本号时文件头写占位符(self):
        assert render_content(DOC_RULES, CODES, generated_at="x").splitlines()[2].startswith("# 版本: -")

    def test_开启websocket读超时固定3600其余超时不变(self):
        # WebSocket 规则的读超时与 read_timeout 字段无关，固定 3600s；connect/send 仍取字段值
        on = rule(4, "/ws", "10.0.0.14", 8084, enable_websocket=True, read_timeout=30, send_timeout=45)
        text = render_content([on], {4: "WS_SYS"}, **STAMP)
        assert "proxy_read_timeout 3600s;" in text
        assert "proxy_connect_timeout 5s;" in text and "proxy_send_timeout 45s;" in text
        # 未开启 WebSocket 的规则读超时仍按字段渲染
        off = rule(5, "/plain", "10.0.0.15", 8085, read_timeout=30)
        text = render_content([off], {5: "PLAIN"}, **STAMP)
        assert "proxy_read_timeout 30s;" in text

    def test_停用与冲突的规则不渲染(self, db, make_app, make_rule):
        app = make_app()
        make_rule(app, "/on")
        make_rule(app, "/off", is_active=False)
        make_rule(app, "/bad", config_status="conflict")
        from apps.proxy.services.config import renderable_rules

        paths = [item.access_path for item in renderable_rules()]
        assert "/on" in paths and "/off" not in paths and "/bad" not in paths


# ---------------------------------------------------------------- 整体自检
class TestAssertSafe:
    def test_接受文档示例片段(self):
        assert verdict(render_content(DOC_RULES, CODES, **STAMP)) == (0, None)

    def test_白名单收窄后被拒绝(self):
        assert verdict(render_content(DOC_RULES, CODES, **STAMP), ["192.168.0.0/16"])[0] == 30006

    def test_剥离到根路径与映射到子路径都通过(self):
        assert verdict(block(T, W, P)) == (0, None)
        assert verdict(block(T, "rewrite ^/data/(.*)$ /app/$1 break;", P)) == (0, None)

    def test_各类禁止写法(self):
        cases = {
            "include": block(T, P, "include /etc/passwd;"),
            "root": block(T, P, "root /srv;"),
            "alias": block(T, P, "alias /srv/;"),
            "return": block(T, P, "return 200;"),
            "auth_request off": block(T, P, "auth_request off;"),
            "lua": block(T, P, "content_by_lua 'x';"),
            "js_": block(T, P, 'js_set $x "a";'),
            "允许指令夹带 exec": block(T, P, 'proxy_set_header x-exec "a";'),
            "允许指令夹带 root": block(T, P, 'proxy_set_header x-root "/srv";'),
            "load_module": "load_module /x.so;\n" + block(T, P),
            "ssl_certificate": block(T, P, "ssl_certificate /x;"),
            "未知指令": block(T, P, "foo bar;"),
            "set 被改动": block('set $uamp_target "10.0.0.11:8081" other;', P),
            "set 带路径": block('set $uamp_target "10.0.0.11:8081/x";', P),
            "set 带协议": block('set $uamp_target "http://10.0.0.11:8081";', P),
            "set 换变量名": block('set $other "10.0.0.11:8081";', P),
            "一行两条指令": block(T + " " + P),
            "缺分号": block(T, P[:-1]),
            "没有声明目标": block("proxy_http_version 1.1;"),
            "location 非 ^~": "# head\nlocation /data/ {\n    " + T + "\n    " + P + "\n}\n",
            "rewrite 用 last": block(T, "rewrite ^/data/(.*)$ /$1 last;", P),
            "rewrite 目标缺斜杠": block(T, "rewrite ^/data/(.*)$ $1 break;", P),
            "rewrite 目标空目录": block(T, "rewrite ^/data/(.*)$ //$1 break;", P),
            "rewrite 目标不带结尾斜杠": block(T, "rewrite ^/data/(.*)$ /app$1 break;", P),
        }
        for label, text in cases.items():
            assert verdict(text)[0] == 30006, label

    def test_控制字符与超大内容(self):
        assert verdict(block(T, P, "\tproxy_http_version 1.1;"))[0] == 30006
        assert verdict("# " + "x" * 1_048_577)[0] == 30006


# ---------------------------------------------------------------- 指纹
class TestRulesHash:
    def test_内存字典的指纹稳定且与顺序无关(self):
        rows = [
            {"id": 1, "application": 1, "name": "数据", "access_path": "/data", "path_mode": "strip",
             "target_scheme": "http", "target_host": "10.0.0.11", "target_port": 8081, "target_path": "/",
             "enable_websocket": False, "host_header_mode": "platform", "rewrite_cookie_path": True,
             "connect_timeout": 5, "read_timeout": 60, "send_timeout": 60, "extra_headers": []},
            {"id": 2, "application": 2, "name": "任务", "access_path": "/task", "path_mode": "keep",
             "target_scheme": "http", "target_host": "10.0.0.13", "target_port": 8083, "target_path": "/",
             "enable_websocket": True, "host_header_mode": "platform", "rewrite_cookie_path": True,
             "connect_timeout": 5, "read_timeout": 60, "send_timeout": 60, "extra_headers": []},
        ]
        assert rules_hash(list(reversed(rows))) == rules_hash(rows)
        assert len(rules_hash(rows)) == 64
        changed = [dict(rows[0], read_timeout=120), rows[1]]
        assert rules_hash(changed) != rules_hash(rows)

    def test_停用规则不参与指纹(self, db, make_app, make_rule):
        app = make_app()
        make_rule(app, "/hash-on")
        first = rules_hash()
        make_rule(app, "/hash-off", is_active=False)
        assert rules_hash() == first

    def test_内容哈希是内容的摘要(self):
        assert sha256_hex("abc") == sha256_hex("abc") and sha256_hex("abc") != sha256_hex("abd")


# ---------------------------------------------------------------- 变更清单
class TestComputeChanges:
    def test_新增修改移除(self):
        old = block(T, W, "proxy_read_timeout 60s;", P) + block(T, P, path="gone")
        modified = block(T, W, "proxy_read_timeout 120s;", P)
        new = modified + block(T, P, path="new")
        changes = compute_changes(old, new)
        assert [item["type"] for item in changes] == ["added", "modified", "removed"]
        added, modified_change, removed = changes
        assert added["access_path"] == "/new" and added["app_code"] == ""
        assert modified_change["access_path"] == "/data"
        assert modified_change["fields"] == [
            {"name": "read_timeout", "old": 60, "new": 120},
        ]
        assert removed["access_path"] == "/gone" and removed["fields"] is None

    def test_相同内容没有变更(self):
        content = block(T, W, P)
        assert compute_changes(content, content) == []

    def test_附加请求头的变化被逐项列出(self):
        old = block(T, P, 'proxy_set_header X-Client-Name "data-sys";')
        new = block(T, P, 'proxy_set_header X-Client-Name "task-sys";')
        changes = compute_changes(old, new)
        assert len(changes) == 1 and changes[0]["type"] == "modified"
        assert changes[0]["fields"] == [{
            "name": "extra_headers",
            "old": [{"name": "X-Client-Name", "value": "data-sys"}],
            "new": [{"name": "X-Client-Name", "value": "task-sys"}],
        }]

    def test_解析器认得出规则注释(self):
        blocks = parse_blocks(DOC_BLOCKS["/data/"])
        assert blocks["/data"]["rule_id"] == 1 and blocks["/data"]["name"] == "数据管理系统"
        assert blocks["/data"]["app_code"] == "DATA_SYS"
        assert blocks["/data"]["fields"]["target_host"] == "10.0.0.11"
        assert blocks["/data"]["fields"]["path_mode"] == "strip"
