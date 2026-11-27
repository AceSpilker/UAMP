"""后台会话的后端：会话数据保存在 Redis（外部实例，平台的专用 DB 号）。

平台的库里只有 16 张业务表，没有 django_session。Redis 里的会话键随空闲过期时间自动消失；
实例重启或丢数据时管理员需要重新登录，不影响其他功能。
"""
from django.contrib.sessions.backends.base import CreateError, SessionBase, UpdateError

from . import cache
from .cache import Keys, RedisUnavailable


class SessionStore(SessionBase):
    """与 Django 自带的 cache 会话后端行为一致，只是直接使用平台的 Redis 封装。"""

    def _key(self, session_key: str) -> str:
        return Keys.admin_session(session_key)

    def load(self) -> dict:
        try:
            session_data = cache.get(self._key(self.session_key))
        except Exception:
            session_data = None
        if isinstance(session_data, dict):
            return session_data
        self._session_key = None
        return {}

    def create(self) -> None:
        # 键重复时换一个再试；Redis 不可用时无法建立会话，交给上层按"服务暂不可用"处理
        for _ in range(10000):
            self._session_key = self._get_new_session_key()
            try:
                self.save(must_create=True)
            except CreateError:
                continue
            self.modified = True
            return
        raise RuntimeError("无法生成新的后台会话键：Redis 不可用")

    def save(self, must_create: bool = False) -> None:
        if self.session_key is None:
            return self.create()
        key = self._key(self.session_key)
        try:
            if must_create:
                if not cache.add(key, self._get_session(no_load=must_create), self.get_expiry_age()):
                    raise CreateError
            elif cache.exists(key):
                cache.set(key, self._get_session(no_load=must_create), self.get_expiry_age())
            else:
                raise UpdateError
        except RedisUnavailable as exc:
            raise RuntimeError("后台会话无法写入：Redis 不可用") from exc

    def exists(self, session_key: str) -> bool:
        return bool(session_key) and cache.exists(self._key(session_key))

    def delete(self, session_key: str | None = None) -> None:
        if session_key is None:
            if self.session_key is None:
                return
            session_key = self.session_key
        cache.delete(self._key(session_key))

    @classmethod
    def clear_expired(cls) -> None:
        pass                                  # 键带过期时间，由 Redis 自行清理
