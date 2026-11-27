"""授权会话：会话记录（MySQL，权威数据）与热数据（Redis）的创建、加载、续期、结束。

- MySQL auth_session 是权威记录：审计、并发计数、管理员查看都以它为准，Redis 里的热数据丢了由它回填；
- Redis uamp:sess:{token_hash} 只是热数据：会话 id、授权码 id、过期时间等，键的存活期等于会话剩余有效期；
- 浏览器 Cookie 里的明文令牌不落库，只保存它的 HMAC-SHA256 摘要（密钥与授权码相同：AUTH_CODE_PEPPER）；
- 每次验证成功都签发全新令牌，不存在会话固定问题。

分层约定：本模块是会话的最低层，只依赖 common、system 与自己的模型。authorization 反过来依赖这里的
创建与吊销，所以这里对 authorization.services 的引用一律写在函数内部（延迟导入），避免循环导入。
导入本模块不访问数据库与 Redis。
"""
from __future__ import annotations

import datetime
import hashlib
import hmac
import secrets
from datetime import timedelta

from django.conf import settings
from django.db import transaction

from apps.system.services import get_config
from common import cache
from common.cache import Keys
from common.utils.client import parse_device
from common.utils.time import now

from ..models import (
    REASON_CODE_DELETED,
    REASON_CODE_DISABLED,
    REASON_CODE_EXPIRED,
    REASON_CODE_REISSUED,
    REASON_EXPIRED,
    REASON_LOGOUT,
    REASON_REVOKED_BY_ADMIN,
    STATUS_ACTIVE,
    STATUS_ENDED,
    STATUS_EXPIRED,
    STATUS_REVOKED,
    AuthSession,
)

COOKIE_NAME = "uamp_session"            # 授权会话的 Cookie 名（HttpOnly + Secure + SameSite=Lax + Path=/）
TOKEN_BYTES = 32                        # 令牌 32 字节随机数，urlsafe 后 43 个字符
TOKEN_MAX_LENGTH = 128                  # Cookie 里超过这个长度的值一律视为无效，不去算摘要
FLUSH_INTERVAL = timedelta(seconds=60)  # MySQL 里的最近活动时间至多每 60 秒落库一次


# ------------------------------------------------------------------ 小工具
def hash_token(token: str) -> str:
    """令牌的 HMAC-SHA256 摘要（64 位十六进制）。库里与 Redis 键名都只用它，明文不落库。"""
    message = b"uamp_session:" + (token or "").encode()
    return hmac.new(settings.AUTH_CODE_PEPPER.encode(), message, hashlib.sha256).hexdigest()


def encode_time(value: datetime.datetime | None) -> str | None:
    """写进缓存的时间：ISO 字符串（北京时间，不带时区），读回后与库里的值完全相等。"""
    return value.isoformat() if value else None


def decode_time(value: str | None) -> datetime.datetime | None:
    if not value:
        return None
    try:
        return datetime.datetime.fromisoformat(value)
    except (TypeError, ValueError):
        return None


# ------------------------------------------------------------------ 会话
class SessionStore:
    """一个在线会话的内存表示。

    属性取自会话记录或 Redis 热数据。row 是对应的 AuthSession 记录：从数据库加载时带在身上，
    从 Redis 热数据加载时为 None（鉴权热路径用不到它），需要展示字段时再回查。
    """

    def __init__(
        self,
        *,
        token_hash: str,
        session_id: int,
        code_id: int,
        duration_minutes: int,
        expires_at: datetime.datetime,
        last_seen_at: datetime.datetime,
        status: str = STATUS_ACTIVE,
        row: AuthSession | None = None,
    ) -> None:
        self.token_hash = token_hash
        self.id = session_id
        self.code_id = code_id
        self.duration_minutes = duration_minutes
        self.expires_at = expires_at
        self.last_seen_at = last_seen_at            # 最近一次写进数据库的活动时间
        self.status = status
        self.row = row
        self.code_expire_at: datetime.datetime | None = None     # 授权码的结束时间：续期的上限（code_problem 时取得）

    def __repr__(self) -> str:
        return f"<SessionStore id={self.id} code_id={self.code_id} status={self.status}>"

    # ---- 标识：写入鉴权响应头，供访问日志关联会话与授权码
    @property
    def public_id(self) -> str:
        return str(self.id)

    @property
    def code_public_id(self) -> str:
        return str(self.code_id)

    def remaining_seconds(self) -> int:
        return max(0, int((self.expires_at - now()).total_seconds()))

    # ---- 构造
    @classmethod
    def from_row(cls, row: AuthSession) -> SessionStore:
        return cls(
            token_hash=row.token_hash,
            session_id=row.pk,
            code_id=row.code_id,
            duration_minutes=row.duration_minutes,
            expires_at=row.expires_at,
            last_seen_at=row.last_seen_at,
            status=row.status,
            row=row,
        )

    @classmethod
    def _from_hot(cls, token_hash: str, hot: dict) -> SessionStore | None:
        try:
            expires_at = decode_time(hot["expires_at"])
            if expires_at is None:
                return None
            last_seen_at = decode_time(hot.get("last_seen_at")) or expires_at
            return cls(
                token_hash=token_hash,
                session_id=int(hot["id"]),
                code_id=int(hot["code_id"]),
                duration_minutes=int(hot["duration_minutes"]),
                expires_at=expires_at,
                last_seen_at=last_seen_at,
            )
        except (KeyError, TypeError, ValueError):
            return None                             # 热数据不完整：当作未命中，回查数据库

    def ensure_row(self) -> AuthSession | None:
        """对应的会话记录。从 Redis 热数据加载的会话没有带记录，需要展示字段（IP、设备、登录时间）时才回查数据库。"""
        if self.row is None:
            self.row = AuthSession.objects.filter(pk=self.id).first()
        return self.row

    def _key(self) -> str:
        return Keys.session(self.token_hash)

    def payload(self) -> dict:
        """Redis 热数据的内容。"""
        return {
            "id": self.id,
            "code_id": self.code_id,
            "duration_minutes": self.duration_minutes,
            "expires_at": encode_time(self.expires_at),
            "last_seen_at": encode_time(self.last_seen_at),
        }

    def refill(self) -> None:
        """把热数据写入 Redis，存活期等于会话剩余有效期。写失败不影响会话：下次请求回查数据库并回填。"""
        remaining = self.remaining_seconds()
        if remaining <= 0 or self.status != STATUS_ACTIVE:
            return
        cache.set(self._key(), self.payload(), remaining)

    # ---- 创建与加载
    @classmethod
    def create(cls, code, ip: str, user_agent: str) -> tuple[SessionStore, str]:
        """验证成功后创建会话，返回 (会话, 令牌明文)。明文只在这一刻出现，由调用方写进 Cookie。

        过期时间 = min(当前时间 + 授权码的会话时长, 授权码结束时间)；时长同时记在会话上，
        之后调整授权码的时长只影响新会话。
        """
        current = now()
        duration = int(code.session_duration_minutes)
        expires_at = current + timedelta(minutes=duration)
        if code.expire_at is not None and code.expire_at < expires_at:
            expires_at = code.expire_at
        token = secrets.token_urlsafe(TOKEN_BYTES)
        row = AuthSession.objects.create(
            token_hash=hash_token(token),
            code_id=code.pk,
            duration_minutes=duration,
            ip=(ip or "")[:64],
            user_agent=(user_agent or "")[:512],
            device=parse_device(user_agent)[:128],
            last_seen_at=current,
            expires_at=expires_at,
        )
        store = cls.from_row(row)
        # 事务提交后才写热数据：事务回滚时不会留下一枚指向不存在会话的热键
        transaction.on_commit(store.refill)
        return store, token

    @classmethod
    def load(cls, token: str) -> SessionStore | None:
        """按令牌明文加载在线会话；不存在、已结束或已过期时返回 None。Redis 未命中时回查 MySQL 并回填。"""
        token = (token or "").strip()
        if not token or len(token) > TOKEN_MAX_LENGTH:
            return None
        token_hash = hash_token(token)
        current = now()

        hot = cache.get(Keys.session(token_hash))
        if isinstance(hot, dict):
            store = cls._from_hot(token_hash, hot)
            if store is not None:
                if store.expires_at > current:
                    return store
                cache.delete(Keys.session(token_hash))  # 键还没到存活期但会话已过期：顺手清掉
                return None

        # 回查数据库：Redis 的键被淘汰、实例重启或丢数据时，在线会话都不会失效
        row = AuthSession.objects.filter(token_hash=token_hash, status=STATUS_ACTIVE).first()
        if row is None or row.expires_at <= current:
            return None
        store = cls.from_row(row)
        store.refill()
        return store

    # ---- 授权码与授权范围（延迟导入：authorization 反过来依赖这里的创建与吊销）
    def code_problem(self) -> str | None:
        """授权码当前是否仍然有效；无效时返回结束原因（CODE_DELETED / CODE_DISABLED / CODE_EXPIRED），有效返回 None。

        只看状态与有效期，数据取自授权范围缓存（命中时不访问 MySQL）。使用次数达到上限只拒绝新的验证，
        已建立的会话保留，所以这里不看使用次数。
        """
        from apps.authorization.services import authz_snapshot, session_problem

        snapshot = authz_snapshot(self.code_id)
        self.code_expire_at = decode_time(snapshot.get("expire_at"))
        return session_problem(snapshot)

    def app_ids(self) -> set[int]:
        """这个会话可以访问的应用 id 集合（已授权且已启用）。"""
        from apps.authorization.services import authorized_app_ids

        return authorized_app_ids(self.code_id)

    # ---- 续期与结束
    def _renewed_expiry(self, current: datetime.datetime) -> datetime.datetime:
        expiry = current + timedelta(minutes=self.duration_minutes)
        if self.code_expire_at is not None and self.code_expire_at < expiry:
            expiry = self.code_expire_at                  # 不超过授权码的结束时间
        return expiry

    def record_activity(self) -> bool:
        """记一次活动并自动续期。返回 False 表示会话已结束（授权码失效），调用方按未登录处理。

        Redis 中的过期时间每次续期都更新；MySQL 中的最近活动时间与过期时间至多每 60 秒落库一次。
        总开关 session.renew_enabled 关闭后不续期：会话在"登录时间 + 会话时长"到期，只记录活动时间。
        """
        if self.status != STATUS_ACTIVE:
            return False
        reason = self.code_problem()
        if reason:
            self.close(STATUS_REVOKED, reason)
            return False

        current = now()
        renewed = bool(get_config("session.renew_enabled", True))
        flush = (current - self.last_seen_at) >= FLUSH_INTERVAL
        if renewed:
            self.expires_at = self._renewed_expiry(current)
        if flush:
            self.last_seen_at = current
        if renewed or flush:
            self.refill()
        if flush:
            AuthSession.objects.filter(pk=self.id, status=STATUS_ACTIVE).update(
                last_seen_at=self.last_seen_at,
                expires_at=self.expires_at,
                updated_at=current,
            )
        return True

    def close(self, status: str, reason: str | None) -> bool:
        """结束会话：删除 Redis 键，更新会话记录并补齐最近活动时间与过期时间。返回是否结束了一个在线会话。

        先删键再改记录：键删早了只是让下一次请求多回查一次数据库，删晚了会让已结束的会话继续放行。
        """
        current = now()
        cache.delete(self._key())
        updated = AuthSession.objects.filter(pk=self.id, status=STATUS_ACTIVE).update(
            status=status,
            end_reason=reason,
            ended_at=current,
            last_seen_at=self.last_seen_at,
            expires_at=self.expires_at,
            updated_at=current,
        )
        if updated:
            self.status = status
            if self.row is not None:
                self.row.status, self.row.end_reason, self.row.ended_at = status, reason, current
                self.row.last_seen_at, self.row.expires_at = self.last_seen_at, self.expires_at
        else:
            self.status = STATUS_REVOKED                   # 记录里已经不是在线会话（被别处结束了）
        return bool(updated)

    # ---- 与设计文档示例一致的调用形式：SessionStore.touch(session) / SessionStore.revoke(session, reason=…)
    @staticmethod
    def touch(session: SessionStore) -> bool:
        return session.record_activity()

    @staticmethod
    def revoke(session: SessionStore, reason: str) -> bool:
        return session.close(STATUS_REVOKED, reason)


__all__ = [
    "COOKIE_NAME",
    "FLUSH_INTERVAL",
    "REASON_CODE_DELETED",
    "REASON_CODE_DISABLED",
    "REASON_CODE_EXPIRED",
    "REASON_CODE_REISSUED",
    "REASON_EXPIRED",
    "REASON_LOGOUT",
    "REASON_REVOKED_BY_ADMIN",
    "STATUS_ACTIVE",
    "STATUS_ENDED",
    "STATUS_EXPIRED",
    "STATUS_REVOKED",
    "SessionStore",
    "decode_time",
    "encode_time",
    "hash_token",
]
