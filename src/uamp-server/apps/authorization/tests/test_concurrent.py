"""高并发验证不突破并发上限（NFR-001）：30 个并发验证共用一个并发上限为 5 的授权码。

并发数与会话数"恰好在限值处被截断"依赖 verify 服务的事务与行锁语义（AuthCode.select_for_update），
必须用真实 MySQL——测试库就是 MySQL（transactional_db）；Redis 承担验证限流与授权范围缓存。
每个工作线程用不同的来源 IP，结束后关闭线程内建立的数据库连接。
"""
import concurrent.futures

import pytest

from apps.authorization.services.verify import verify
from apps.permission.models import AuthSession
from apps.permission.services.access import online_session_count
from common.exceptions.errors import CODE_SESSION_LIMIT, BizError

from .conftest import UA

pytestmark = pytest.mark.django_db(transaction=True)

TOTAL_WORKERS = 30
SESSION_LIMIT = 5


def test_并发验证在线会话数不突破上限(make_app, make_rule, make_code):
    app = make_app(code="NFR1_APP", name="并发应用")
    make_rule(app, "/data")
    code, plain = make_code(
        name="并发授权码", apps=[app], max_concurrent_sessions=SESSION_LIMIT, session_duration_minutes=120,
    )

    def attempt(index: int) -> tuple[str, object]:
        from django.db import connection

        try:
            _row, token = verify(plain, ip=f"10.60.{index // 200}.{index % 200 + 1}", user_agent=UA)
            return ("ok", token)
        except BizError as exc:
            return ("denied", exc.code)
        finally:
            connection.close()                               # 关闭线程内建立的连接

    with concurrent.futures.ThreadPoolExecutor(max_workers=TOTAL_WORKERS) as pool:
        results = list(pool.map(attempt, range(TOTAL_WORKERS)))

    tokens = [value for status, value in results if status == "ok"]
    denied = [value for status, value in results if status == "denied"]

    assert len(tokens) == SESSION_LIMIT                      # 恰好在限值处截断
    assert denied and set(denied) == {CODE_SESSION_LIMIT}    # 其余全部 20007
    assert online_session_count(code.pk) == SESSION_LIMIT    # 在线会话数不突破 5
    assert AuthSession.objects.filter(code_id=code.pk).count() == SESSION_LIMIT
    code.refresh_from_db()
    assert code.usage_count == SESSION_LIMIT                 # 使用次数与成功次数一致
