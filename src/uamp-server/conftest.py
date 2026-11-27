"""pytest 公共夹具：接口测试用的客户端与管理员账号。

接口测试直接用开发环境的外部 MySQL：Django 会新建 test_<库名> 并在结束后删除，所以运行测试时
MYSQL_USER / MYSQL_PASSWORD 指向有建库权限的账号（见 backend-design.md 的"测试策略"）。
"""
import itertools

import pytest
from rest_framework.test import APIClient

from apps.admin_user.models import Admin, AdminRole, Role

PASSWORD = "Uamp12345678"
_counters = {name: itertools.count(1) for name in ("role", "admin", "group", "app", "code", "rule")}


def seq(name: str) -> int:
    return next(_counters[name])


def api_url(path: str) -> str:
    """apps/ → /api/v1/manage/apps/；以 / 开头的原样返回。"""
    return path if path.startswith("/") else "/api/v1/manage/" + path


def now_str() -> str:
    from django.utils import timezone

    return timezone.now().strftime("%Y-%m-%d %H:%M:%S")


# 测试客户端的主机名是 testserver；后台守卫接受"协议://当前请求的主机名"作为 Origin
TEST_ORIGIN = "http://testserver"


def login(username: str, password: str = PASSWORD) -> APIClient:
    """走真实登录接口建立后台会话（登录接口要求带 Origin）。"""
    client = APIClient()
    resp = client.post(
        "/api/v1/admin/auth/login/",
        {"username": username, "password": password},
        format="json",
        HTTP_ORIGIN=TEST_ORIGIN,
    )
    assert resp.status_code == 200, resp.content
    return client


@pytest.fixture
def client(db) -> APIClient:
    return APIClient()


@pytest.fixture
def superadmin(db) -> Admin:
    return Admin.objects.create_superuser(username="superadmin", password=PASSWORD, display_name="超级管理员")


@pytest.fixture
def make_role(db):
    def _make(permissions=("*",), code: str | None = None, name: str | None = None, **kwargs) -> Role:
        n = seq("role")
        return Role.objects.create(
            code=code or f"ROLE_{n}",
            name=name or f"角色{n}",
            permissions=list(permissions),
            **kwargs,
        )

    return _make


@pytest.fixture
def make_admin(db, make_role):
    """建一个管理员并分配一个拥有指定权限点的角色。默认拥有全部权限点。"""

    def _make(username: str | None = None, password: str = PASSWORD, permissions=("*",), is_superuser: bool = False,
              display_name: str | None = None, **kwargs) -> Admin:
        n = seq("admin")
        admin = Admin.objects.create_user(
            username=username or f"admin{n}",
            password=password,
            display_name=display_name or f"管理员{n}",
            is_superuser=is_superuser,
            **kwargs,
        )
        if permissions:
            role = make_role(permissions=permissions)
            AdminRole.objects.create(admin=admin, role=role)
        return admin

    return _make


@pytest.fixture
def admin(make_admin) -> Admin:
    return make_admin()


@pytest.fixture
def admin_client(admin) -> APIClient:
    return login(admin.username)


@pytest.fixture
def superadmin_client(superadmin) -> APIClient:
    return login(superadmin.username)


# 用例之间会互相串数据的键：测试库每个用例后回滚、行 id 被复用，而 Redis 里的键还留着
STALE_KEY_PATTERNS = (
    "uamp:throttle:*", "uamp:perm:*", "uamp:config", "uamp:authz:*", "uamp:apps:*", "uamp:sess:*",
    "uamp:admin:*", "uamp:adm:*", "uamp:agent:*", "uamp:health:*", "uamp:lock:*",
)


@pytest.fixture(autouse=True)
def _isolate_cache(db):
    """每个用例前后清掉限流计数与各类缓存，避免用例之间互相影响（只动平台的 uamp: 前缀键）。"""
    from common import cache

    def clear():
        try:
            client = cache.get_client()
            keys = []
            for pattern in STALE_KEY_PATTERNS:
                keys += list(client.scan_iter(match=pattern, count=200))
            if keys:
                client.delete(*keys)
        except Exception:
            pass

    clear()
    yield
    clear()
