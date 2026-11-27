"""入参校验器的纯函数测试（不连网、不连库）。

对应用例：
- RULE-007：目标字段格式——validate_port / validate_target_path / validate_host；
- RULE-008：附加请求头的保护——validate_extra_headers（保留头名、非法值、数量上限）；
- RULE-001/002：访问路径规则（权威校验器 conflicts.validate_path：保留路径 / 大小写 / 多段 / 连字符结尾）；
- resolve_host 与 is_forbidden_ip——云元数据、组播、未指定地址等禁止项（解析结果用打桩，不真连 DNS）。
"""
import socket

import pytest

from apps.proxy.services.conflicts import validate_path
from common.exceptions.errors import PARAM_INVALID, PATH_INVALID, PATH_RESERVED, BizError
from common.validators import (
    is_forbidden_ip,
    resolve_host,
    validate_extra_headers,
    validate_port,
    validate_target_path,
)


def code_of(exc: BizError) -> int:
    return exc.code


# ---------------------------------------------------------------- 端口（RULE-007）
class TestValidatePort:
    def test_合法端口原样返回(self):
        assert validate_port(1) == 1
        assert validate_port(65535) == 65535
        assert validate_port("8080") == 8080
        assert validate_port(" 80 ") == 80                      # 带空白也可以

    def test_越界与非数字被拒绝(self):
        for bad in (0, -1, 70000, 65536, "abc", "", None, "1.5"):
            with pytest.raises(BizError) as excinfo:
                validate_port(bad)
            assert code_of(excinfo.value) == PARAM_INVALID
            assert excinfo.value.data["errors"][0]["field"] == "target_port"


# ---------------------------------------------------------------- 目标路径（RULE-007）
class TestValidateTargetPath:
    def test_合法路径(self):
        assert validate_target_path(None) == "/"
        assert validate_target_path("") == "/"
        assert validate_target_path("/") == "/"
        assert validate_target_path("/app/") == "/app/"
        assert validate_target_path("/a_b-1/") == "/a_b-1/"
        assert validate_target_path("/a/b/") == "/a/b/"          # 多个目录段
        assert validate_target_path(" /app/ ") == "/app/"        # 首尾空白

    def test_非法路径被拒绝(self):
        for bad in ("app", "/app", "app/", "/a b/", "/a;rm/", "/a?b/", "//", "/a//b/", "x" * 300):
            with pytest.raises(BizError) as excinfo:
                validate_target_path(bad)
            assert code_of(excinfo.value) == PARAM_INVALID
            assert excinfo.value.data["errors"][0]["field"] == "target_path"


# ---------------------------------------------------------------- 访问路径（RULE-001/002，权威校验器）
class TestValidateAccessPath:
    def test_合法路径含长度边界(self):
        assert validate_path("/data") == "/data"
        assert validate_path("/app-1") == "/app-1"
        assert validate_path("/" + "a" * 62) == "/" + "a" * 62    # 首字符外最多 62 个，共 63 字符
        with pytest.raises(BizError) as excinfo:
            validate_path("/" + "a" * 63)                          # 64 个字符的路径
        assert code_of(excinfo.value) == PATH_INVALID

    def test_保留路径被拒绝且不区分大小写(self):
        # 只取能通过格式校验的保留路径（/_uamp、/favicon.ico、/robots.txt 因格式先被 30002 拒绝）
        for reserved in ("/admin", "/portal", "/static", "/api", "/healthz", "/readyz"):
            with pytest.raises(BizError) as excinfo:
                validate_path(reserved.upper())
            assert code_of(excinfo.value) == PATH_RESERVED

    def test_格式非法被拒绝(self):
        for bad in ("", "/", "/my_app", "/a/b", "/a b", "/Data/", "/Data"):
            with pytest.raises(BizError) as excinfo:
                validate_path(bad)
            assert code_of(excinfo.value) == PATH_INVALID

    def test_大写路径按RULE_001拒绝(self):
        with pytest.raises(BizError) as excinfo:
            validate_path("/Data")
        assert code_of(excinfo.value) == PATH_INVALID

    def test_连字符结尾按RULE_001拒绝(self):
        with pytest.raises(BizError) as excinfo:
            validate_path("/data-")
        assert code_of(excinfo.value) == PATH_INVALID


# ---------------------------------------------------------------- 附加请求头（RULE-008）
RESERVED_NAMES = (
    "Host", "Cookie", "Connection", "Upgrade", "Content-Length", "Transfer-Encoding", "Te", "Keep-Alive",
    "Proxy-Authenticate", "Proxy-Authorization", "Trailer", "Translate", "Via", "X-Forwarded-For",
    "X-Forwarded-Host", "X-Forwarded-Proto", "X-Real-IP", "Expect",
)


class TestValidateExtraHeaders:
    def test_合法请求头通过并规范化(self):
        result = validate_extra_headers([{"name": "X-Tenant", "value": "team-1"}, {"name": "X-Flag", "value": None}])
        assert result == [{"name": "X-Tenant", "value": "team-1"}, {"name": "X-Flag", "value": ""}]

    def test_保留头名一律拒绝(self):
        for name in RESERVED_NAMES:
            with pytest.raises(BizError) as excinfo:
                validate_extra_headers([{"name": name, "value": "x"}])
            assert code_of(excinfo.value) == PARAM_INVALID
            assert excinfo.value.data["errors"][0]["field"] == "extra_headers.0.name"

    def test_非法头名被拒绝(self):
        for name in ("", "Host: x", "a b", "头", "a" * 129):
            with pytest.raises(BizError) as excinfo:
                validate_extra_headers([{"name": name, "value": "x"}])
            assert code_of(excinfo.value) == PARAM_INVALID

    def test_超过20项被拒绝(self):
        items = [{"name": f"X-H{index}", "value": "v"} for index in range(21)]
        with pytest.raises(BizError) as excinfo:
            validate_extra_headers(items)
        assert code_of(excinfo.value) == PARAM_INVALID
        assert "20" in excinfo.value.data["errors"][0]["message"]
        assert len(validate_extra_headers(items[:20])) == 20     # 20 项恰好通过

    def test_值含危险字符被拒绝(self):
        for value in ('a"b', "a;b", "a#b", "a\\b", "a{b", "a}b", "a\nb", "a\x00b"):
            with pytest.raises(BizError) as excinfo:
                validate_extra_headers([{"name": "X-Ok", "value": value}])
            assert code_of(excinfo.value) == PARAM_INVALID
            assert excinfo.value.data["errors"][0]["field"] == "extra_headers.0.value"

    def test_其他形态错误被拒绝(self):
        with pytest.raises(BizError):
            validate_extra_headers("X-Tenant=1")                 # 字符串不是数组
        with pytest.raises(BizError):
            validate_extra_headers([("X-Tenant", "1")])          # 元组不是对象
        with pytest.raises(BizError):
            validate_extra_headers([{"name": "X-A", "value": "1"}, {"name": "x-a", "value": "2"}])  # 重名
        with pytest.raises(BizError):
            validate_extra_headers([{"name": "X-Big", "value": "v" * 1025}])                        # 值超长


# ---------------------------------------------------------------- 主机解析与禁止 IP
class TestResolveHost:
    def test_IP字面量直接返回标准写法(self):
        assert resolve_host("10.0.0.11") == ["10.0.0.11"]
        assert resolve_host("127.0.0.1") == ["127.0.0.1"]
        assert resolve_host("[::1]") == ["::1"]

    def test_域名解析结果去重(self, monkeypatch):
        """getaddrinfo 打桩：多个结果按首次出现顺序去重，不做真实 DNS 查询。"""
        infos = [
            (socket.AF_INET, None, socket.IPPROTO_TCP, "", ("10.0.0.4", 0)),
            (socket.AF_INET, None, socket.IPPROTO_TCP, "", ("10.0.0.8", 0)),
            (socket.AF_INET, None, socket.IPPROTO_TCP, "", ("10.0.0.4", 0)),
        ]
        monkeypatch.setattr("common.validators.socket.getaddrinfo", lambda *a, **k: infos)
        assert resolve_host("app.internal") == ["10.0.0.4", "10.0.0.8"]

    def test_解析失败抛gaierror(self, monkeypatch):
        def boom(*_args, **_kwargs):
            raise socket.gaierror(" Name or service not known")

        monkeypatch.setattr("common.validators.socket.getaddrinfo", boom)
        with pytest.raises(socket.gaierror):
            resolve_host("missing.invalid")


class TestIsForbiddenIp:
    def test_禁止地址一律识别(self):
        for ip in ("169.254.169.254", "0.0.0.0", "0.1.2.3", "224.0.0.1", "239.255.255.250",   # 元数据/未指定/组播
                   "240.0.0.1", "255.255.255.255", "::", "fe80::1", "ff02::1"):
            assert is_forbidden_ip(ip) is True, ip

    def test_普通地址放行且非法值视为禁止(self):
        # 回环 ::1 与链路本地 fe80::/10 属于禁止项（is_reserved / is_link_local）
        for ip in ("10.0.0.5", "172.16.8.9", "192.168.1.10", "8.8.8.8", "fd00::5"):
            assert is_forbidden_ip(ip) is False, ip
        assert is_forbidden_ip("not-an-ip") is True
