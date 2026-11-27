"""探针接口测试（PROXY-017）：/healthz 恒 200；/readyz 依赖不可达时 503。

DB 与 Redis 的连通性、迁移状态用 monkeypatch 打桩（不真断库、不真停 Redis）：
- 数据库：替换 common.health.connection 为 cursor() 即抛异常的替身；
- Redis：替换 common.cache.ping；
- 迁移：替换 common.health.migrations_applied。
"""
import pytest

pytestmark = pytest.mark.django_db


class BrokenConnection:
    """cursor() 即失败的数据库连接替身（模拟数据库不可达）。"""

    def cursor(self):
        raise RuntimeError("数据库连接失败")


def pin(monkeypatch, *, db_ok=True, redis_ok=True, migrations=True):
    import django.db

    from common import cache
    from common import health as health_module

    if db_ok:
        # 还原为真实的默认连接（health 模块的名字指向它）
        monkeypatch.setattr(health_module, "connection", django.db.connection)
    else:
        monkeypatch.setattr(health_module, "connection", BrokenConnection())
    monkeypatch.setattr(cache, "ping", lambda: redis_ok)
    monkeypatch.setattr(health_module, "migrations_applied", lambda: migrations)


class TestHealthz:
    def test_healthz恒为200(self, client):
        resp = client.get("/healthz")
        assert resp.status_code == 200
        assert resp.content == b"ok"
        assert resp["Content-Type"].startswith("text/plain")


class TestReadyz:
    def test_依赖全部正常时返回200(self, client, monkeypatch):
        pin(monkeypatch, db_ok=True, redis_ok=True, migrations=True)
        resp = client.get("/readyz")
        assert resp.status_code == 200
        assert resp.content == b"ok"

    def test_数据库不可达返回503(self, client, monkeypatch):
        pin(monkeypatch, db_ok=False, redis_ok=True, migrations=True)
        resp = client.get("/readyz")
        assert resp.status_code == 503
        assert "database" in resp.content.decode()

    def test_Redis不可达返回503(self, client, monkeypatch):
        pin(monkeypatch, db_ok=True, redis_ok=False, migrations=True)
        resp = client.get("/readyz")
        assert resp.status_code == 503
        assert "redis" in resp.content.decode()

    def test_迁移未执行返回503(self, client, monkeypatch):
        pin(monkeypatch, db_ok=True, redis_ok=True, migrations=False)
        resp = client.get("/readyz")
        assert resp.status_code == 503
        assert "migrations" in resp.content.decode()
