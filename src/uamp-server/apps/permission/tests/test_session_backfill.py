"""会话回填测试（NFR-007）：Redis 未命中时 SessionStore.load 回查 MySQL 并把热数据写回 Redis。

cache.get 首次调用替换为未命中（模拟键被淘汰 / 实例丢数据），后续恢复真实读取，用来验证回填。
Redis 在测试环境可用；回填写的是本会话独有的键（uamp:sess:{token_hash}），不会与其他用例串数据。
"""
import pytest

from apps.permission.models import AuthSession
from apps.permission.services.session import SessionStore, hash_token
from common import cache
from common.cache import Keys

from .conftest import IP, UA

pytestmark = pytest.mark.django_db

DURATION = 120


@pytest.fixture
def miss_then_real(monkeypatch):
    """cache.get 只在第一次返回 None（模拟热键被淘汰），之后恢复真实读取。"""
    real_get = cache.get
    state = {"missed": False}

    def fake_get(key, default=None, **kwargs):
        if not state["missed"]:
            state["missed"] = True
            return None
        return real_get(key, default, **kwargs)

    monkeypatch.setattr(cache, "get", fake_get)
    return state


def make_session(make_code) -> tuple[AuthSession, str]:
    code, _plain = make_code(session_duration_minutes=DURATION)
    store, token = SessionStore.create(code, IP, UA)     # create 的回填挂在事务提交后：用例里不会写 Redis
    return store, token


class TestLoadBackfill:
    def test_Redis未命中回查MySQL并回填(self, make_code, miss_then_real):
        store, token = make_session(make_code)
        key = Keys.session(hash_token(token))

        loaded = SessionStore.load(token)

        assert loaded is not None and loaded.id == store.id and loaded.code_id == store.code_id
        assert loaded.row is not None                     # 数据库回查：身上带着会话记录
        assert cache.exists(key) is True                  # 热数据已回填
        hot = cache.get(key)
        assert hot["id"] == store.id and hot["code_id"] == store.code_id
        assert cache.ttl(key) > 0                         # 存活期等于会话剩余有效期

    def test_回填后再次加载走热数据不查库(self, make_code, miss_then_real, django_assert_num_queries):
        _store, token = make_session(make_code)

        assert SessionStore.load(token) is not None       # 第一次：回查并回填
        with django_assert_num_queries(0):                # 之后 cache.get 恢复真实读取：热数据命中
            loaded = SessionStore.load(token)
        assert loaded is not None and loaded.duration_minutes == DURATION

    def test_未命中且会话已过期不回填(self, make_code, miss_then_real):
        from datetime import timedelta

        from django.utils import timezone

        store, token = make_session(make_code)
        AuthSession.objects.filter(pk=store.id).update(expires_at=timezone.now() - timedelta(seconds=1))
        key = Keys.session(hash_token(token))

        assert SessionStore.load(token) is None
        assert cache.exists(key) is False                 # 过期会话不回填

    def test_未命中且会话已结束不回填(self, make_code, miss_then_real):
        store, token = make_session(make_code)
        store.close("ended", "LOGOUT")
        key = Keys.session(hash_token(token))

        assert SessionStore.load(token) is None
        assert cache.exists(key) is False

    def test_Redis完全不可用时同样由数据库兜底(self, make_code, monkeypatch):
        """Redis 客户端故障（读写都是容错的）：会话由数据库回查兜底，回填失败不影响本次请求。"""
        from redis.exceptions import ConnectionError as RedisConnectionError

        store, token = make_session(make_code)

        class BrokenClient:
            def get(self, *_args, **_kwargs):
                raise RedisConnectionError("连接失败")

            def set(self, *_args, **_kwargs):
                raise RedisConnectionError("连接失败")

        monkeypatch.setattr(cache, "get_client", lambda: BrokenClient())
        loaded = SessionStore.load(token)

        assert loaded is not None and loaded.id == store.id
        assert loaded.status == "active"
