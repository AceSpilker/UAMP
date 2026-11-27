"""后台守卫中间件（AdminGuardMiddleware）的接口测试。

对应用例：
- AUTH-014：IP 黑名单——命中的 IP 访问平台接口被拒（门户 20010，后台接口 40006，均为 403）；
- ADMIN-006：后台 IP 白名单——配置后非白名单 IP 访问 /api/v1/admin/ 与 /api/v1/manage/ 返回 40006，空则不限制；
- AUTH-015：验证 / 退出 / 登录接口的 Origin 校验——缺 Origin 或第三方站点返回 403，中间件把 BizError
  收敛成统一响应体 {code, message, data}。

系统参数用 monkeypatch 替换 apps.system.services.get_configs（守卫在每次调用时才导入该名字，可以替换），
不读写参数表。IP 用测试客户端的 REMOTE_ADDR 或 X-Real-IP 构造：测试直连后端（REMOTE_ADDR=127.0.0.1），
按 get_client_ip 的规则 X-Real-IP 才可信。
"""
import pytest

from common.exceptions.errors import ADMIN_IP_DENIED, CSRF_FAILED, IP_BLOCKED

pytestmark = pytest.mark.django_db

BLOCKLIST_CONFIGS = {"security.ip_blocklist": ["203.0.113.0/24"]}
ALLOWLIST_CONFIGS = {"security.admin_ip_allowlist": ["127.0.0.1/32", "10.30.0.0/16"]}
BLOCKED_IP = "203.0.113.5"


def _pin_configs(monkeypatch, configs: dict) -> None:
    from apps.system import services

    monkeypatch.setattr(services, "get_configs", lambda: configs)


def body_code(resp) -> int:
    return resp.json()["code"]


# ---------------------------------------------------------------- IP 黑名单（AUTH-014）
class TestIpBlocklist:
    def test_黑名单IP访问门户接口返回403与20010(self, client, monkeypatch):
        _pin_configs(monkeypatch, BLOCKLIST_CONFIGS)
        resp = client.get("/api/v1/portal/platform/", REMOTE_ADDR=BLOCKED_IP)
        assert resp.status_code == 403
        assert body_code(resp) == IP_BLOCKED

    def test_黑名单IP经X_Real_IP同样被拒(self, client, monkeypatch):
        """测试客户端默认 REMOTE_ADDR=127.0.0.1（回环，可信来源），X-Real-IP 即客户端地址。"""
        _pin_configs(monkeypatch, BLOCKLIST_CONFIGS)
        resp = client.get("/api/v1/portal/platform/", HTTP_X_REAL_IP="203.0.113.7")
        assert resp.status_code == 403
        assert body_code(resp) == IP_BLOCKED

    def test_黑名单IP访问manage接口返回403(self, admin_client, monkeypatch):
        """后台接口的黑名单拒绝用 40006（api-reference：20010 用于门户与被代理接口，40006 用于管理后台）。"""
        _pin_configs(monkeypatch, BLOCKLIST_CONFIGS)
        resp = admin_client.get("/api/v1/manage/apps/", REMOTE_ADDR=BLOCKED_IP)
        assert resp.status_code == 403
        assert body_code(resp) == ADMIN_IP_DENIED

    def test_非黑名单IP正常放行(self, admin_client, monkeypatch):
        _pin_configs(monkeypatch, BLOCKLIST_CONFIGS)
        resp = admin_client.get("/api/v1/manage/apps/", REMOTE_ADDR="198.51.100.9")
        assert resp.status_code == 200                                     # 守卫放行，接口正常执行


# ---------------------------------------------------------------- 后台白名单（ADMIN-006）
class TestAdminAllowlist:
    def test_白名单外的IP访问后台返回40006(self, admin_client, monkeypatch):
        """admin_client 在 127.0.0.1（白名单内）登录；换白名单外的地址再调接口。"""
        _pin_configs(monkeypatch, ALLOWLIST_CONFIGS)
        resp = admin_client.get("/api/v1/manage/apps/", REMOTE_ADDR="203.0.113.9")
        assert resp.status_code == 403
        assert body_code(resp) == ADMIN_IP_DENIED

    def test_白名单内的IP正常放行(self, admin_client, monkeypatch):
        _pin_configs(monkeypatch, ALLOWLIST_CONFIGS)
        resp = admin_client.get("/api/v1/manage/apps/", REMOTE_ADDR="10.30.4.5")
        assert resp.status_code == 200

    def test_白名单为空时不限制(self, client, monkeypatch):
        _pin_configs(monkeypatch, {})                                      # 默认空名单
        resp = client.get("/api/v1/manage/apps/", REMOTE_ADDR="203.0.113.9")
        # 守卫放行（未登录的 40004 由认证层给出，而不是守卫的 40006）
        assert resp.status_code == 401
        assert body_code(resp) == 40004


# ---------------------------------------------------------------- Origin 校验（AUTH-015）
class TestOriginCheck:
    def test_verify缺Origin返回403统一响应体(self, client):
        """缺 Origin 的验证请求返回 403 + 20010；中间件把业务异常收敛为统一响应体。"""
        resp = client.post("/api/v1/portal/verify/", {"code": "UAMP12345123451234512345"}, format="json")
        assert resp.status_code == 403
        assert body_code(resp) == IP_BLOCKED
        assert set(resp.json().keys()) == {"code", "message", "data"}

    def test_verify第三方Origin被拒(self, client):
        resp = client.post(
            "/api/v1/portal/verify/", {"code": "UAMP12345123451234512345"},
            format="json", HTTP_ORIGIN="https://evil.example",
        )
        assert resp.status_code == 403
        assert body_code(resp) == IP_BLOCKED

    def test_verify平台Origin放行(self, client):
        """Origin 与请求主机一致（测试客户端主机名是 testserver）时通过守卫，到达验证逻辑（401 + 20001）。"""
        resp = client.post(
            "/api/v1/portal/verify/", {"code": "UAMP00000000000000000000"},
            format="json", HTTP_ORIGIN="http://testserver",
        )
        assert resp.status_code == 401                                     # 守卫已放行：401 来自"授权码不存在"
        assert body_code(resp) == 20001

    def test_login缺Origin返回403与40007(self, client):
        """后台登录接口缺 Origin：返回 CSRF 失败（40007）。"""
        resp = client.post("/api/v1/admin/auth/login/", {"username": "x", "password": "y"}, format="json")
        assert resp.status_code == 403
        assert body_code(resp) == CSRF_FAILED

    def test_安全方法不校验Origin(self, client):
        """GET 不做 Origin 校验：门户公开接口匿名可访问。"""
        resp = client.get("/api/v1/portal/platform/", HTTP_ORIGIN="https://evil.example")
        assert resp.status_code == 200
        assert body_code(resp) == 0
