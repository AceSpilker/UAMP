"""Redis 封装：键名常量与读写函数。

Redis 是平台专用的外部实例，数据随时可能被淘汰或丢失，所以这里只放**可重建**的数据：
缓存、会话热数据、限流计数、短期锁。每个键都带过期时间；正确性靠"谁改数据谁删键"保证。

两条约定：
- 读缓存一律容错：Redis 连接失败、超时都按"未命中"处理，由调用方回查数据库。
- 限流计数与锁例外：失去计数能力时宁可拒绝新的验证与登录，也不放行（strict=True 时抛 RedisUnavailable）。
导入本模块不建立连接，首次调用才连接。
"""
import json
from typing import Any

from redis.exceptions import ConnectionError as RedisConnectionError
from redis.exceptions import RedisError
from redis.exceptions import TimeoutError as RedisTimeoutError


class RedisUnavailable(RuntimeError):
    """Redis 连接失败或超时。"""


class Keys:
    """平台的全部键名。Celery 的簿记键由 global_keyprefix 加上同一个前缀。"""

    PREFIX = "uamp:"
    ADMIN_SESSION = "uamp:adm:{session_key}"           # 后台会话（Django session engine）
    SESSION = "uamp:sess:{token_hash}"                  # 授权会话热数据
    AUTHZ = "uamp:authz:{code_id}"                      # 授权码状态、有效期、已授权应用 id
    APPS_ACTIVE = "uamp:apps:active"                    # 启用中的应用 id 集合
    CONFIG = "uamp:config"                              # 全部系统参数（整包）
    AGENT_STATUS = "uamp:agent:status"                  # Agent 状态
    PUBLISH_LOCK = "uamp:lock:nginx-publish"            # 发布锁
    ADMIN_PERMS = "uamp:perm:{admin_id}"                # 管理员的权限点集合
    ADMIN_EPOCH = "uamp:admin:epoch:{admin_id}"         # 改密、重置、停用后让其他会话失效的纪元
    HEALTH_CHECKING = "uamp:health:checking:{app_id}"   # 检查中标记
    HEALTH_LAST_DISPATCH = "uamp:health:last_dispatch"  # 上一次派发健康检查的时间
    HEALTH_SUMMARY = "uamp:health:summary"              # 健康汇总（列表与工作台共用）
    THROTTLE_FAIL = "uamp:throttle:{scope}:{ident}"    # 失败计数（验证、登录）
    THROTTLE_LOCK = "uamp:throttle:{scope}:lock:{ident}"  # 达到上限后的封禁标记
    THROTTLE_RATE = "uamp:throttle:rate:{scope}:{ident}"  # 接口限流计数

    @classmethod
    def session(cls, token_hash: str) -> str:
        return cls.SESSION.format(token_hash=token_hash)

    @classmethod
    def authz(cls, code_id: int) -> str:
        return cls.AUTHZ.format(code_id=code_id)

    @classmethod
    def admin_perms(cls, admin_id: int) -> str:
        return cls.ADMIN_PERMS.format(admin_id=admin_id)

    @classmethod
    def admin_epoch(cls, admin_id: int) -> str:
        return cls.ADMIN_EPOCH.format(admin_id=admin_id)

    @classmethod
    def admin_session(cls, session_key: str) -> str:
        return cls.ADMIN_SESSION.format(session_key=session_key)


_client = None


def get_client():
    """进程内复用的连接池。连接参数固定：连接 1 秒、读写 2 秒，不让慢 Redis 拖住请求。"""
    global _client
    if _client is None:
        from django.conf import settings
        from redis import Redis

        _client = Redis.from_url(
            settings.REDIS_URL,
            decode_responses=True,
            socket_connect_timeout=1,
            socket_timeout=2,
            socket_keepalive=True,
            health_check_interval=30,
        )
    return _client


def reset_client() -> None:
    """连接信息变化（测试、配置重载）后丢弃旧连接池。"""
    global _client
    if _client is not None:
        try:
            _client.close()
        except RedisError:
            pass
    _client = None


def _dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _loads(raw: Any) -> Any:
    if raw is None:
        return None
    try:
        return json.loads(raw)
    except (TypeError, ValueError):
        return None


def get(key: str, default: Any = None, *, strict: bool = False) -> Any:
    """读一个键。strict=False（默认）时 Redis 故障按未命中处理。"""
    try:
        value = _loads(get_client().get(key))
    except (RedisConnectionError, RedisTimeoutError, RedisError) as exc:
        if strict:
            raise RedisUnavailable(str(exc)) from exc
        return default
    return default if value is None else value


def set(key: str, value: Any, ttl: int, *, strict: bool = False) -> bool:
    """写一个键并设置过期时间（秒）。"""
    try:
        return bool(get_client().set(key, _dumps(value), ex=max(int(ttl), 1)))
    except (RedisConnectionError, RedisTimeoutError, RedisError) as exc:
        if strict:
            raise RedisUnavailable(str(exc)) from exc
        return False


def add(key: str, value: Any, ttl: int, *, strict: bool = False) -> bool:
    """仅在键不存在时写入（SET NX），成功返回 True。用于生成互不重复的会话键。"""
    try:
        return bool(get_client().set(key, _dumps(value), ex=max(int(ttl), 1), nx=True))
    except (RedisConnectionError, RedisTimeoutError, RedisError) as exc:
        if strict:
            raise RedisUnavailable(str(exc)) from exc
        return False


def delete(*keys: str, strict: bool = False) -> None:
    """删除键。键不存在或 Redis 故障都不报错：删除失败只是多留一会儿缓存。"""
    keys = tuple(k for k in keys if k)
    if not keys:
        return
    try:
        get_client().delete(*keys)
    except (RedisConnectionError, RedisTimeoutError, RedisError) as exc:
        if strict:
            raise RedisUnavailable(str(exc)) from exc


def exists(key: str) -> bool:
    try:
        return bool(get_client().exists(key))
    except (RedisConnectionError, RedisTimeoutError, RedisError):
        return False


def incr(key: str, ttl: int) -> int:
    """计数加一并（首次）设置过期时间。计数是限流的依据，Redis 故障时抛 RedisUnavailable。"""
    try:
        client = get_client()
        pipe = client.pipeline()
        pipe.incr(key)
        pipe.expire(key, max(int(ttl), 1))
        value = pipe.execute()[0]
        return int(value)
    except (RedisConnectionError, RedisTimeoutError, RedisError) as exc:
        raise RedisUnavailable(str(exc)) from exc


def ttl(key: str) -> int:
    """剩余过期时间（秒）；键不存在返回 0，故障返回 -2。"""
    try:
        return int(get_client().ttl(key))
    except (RedisConnectionError, RedisTimeoutError, RedisError):
        return -2


def ping() -> bool:
    try:
        return bool(get_client().ping())
    except (RedisConnectionError, RedisTimeoutError, RedisError):
        return False


def acquire_lock(name: str, ttl: int) -> str | None:
    """拿一把带过期时间的锁，返回令牌；锁被别人持有返回 None。过期时间保证持锁方崩溃后锁会自己释放。"""
    import secrets

    token = secrets.token_hex(16)
    try:
        ok = get_client().set(name, token, ex=max(int(ttl), 1), nx=True)
    except (RedisConnectionError, RedisTimeoutError, RedisError) as exc:
        raise RedisUnavailable(str(exc)) from exc
    return token if ok else None


def release_lock(name: str, token: str | None) -> None:
    """只释放自己的锁：值与令牌一致才删除，避免误删别人的锁。"""
    if not token:
        return
    script = "if redis.call('get', KEYS[1]) == ARGV[1] then return redis.call('del', KEYS[1]) else return 0 end"
    try:
        get_client().eval(script, 1, name, token)
    except (RedisConnectionError, RedisTimeoutError, RedisError):
        pass
