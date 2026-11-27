"""链路标识测试（SYS-008）：每个响应都带 X-Trace-Id；异常响应体里的 data.trace_id 与响应头一致。

- 头由 TraceIdMiddleware 统一写入：合法的传入 X-Trace-Id 被透传（统一小写），非法或缺失时新生成；
- 500 的统一响应体由 DRF 异常处理器生成（common/exceptions/handlers.py），data.trace_id 取自同一个
  请求上下文——用门户公开接口 platform 打桩抛 RuntimeError 端到端验证，不依赖具体业务。
"""
import re

import pytest

pytestmark = pytest.mark.django_db

TRACE_ID_RE = re.compile(r"^[0-9a-f]{8,64}$")


def test_任意接口响应带X_Trace_Id(client):
    resp = client.get("/healthz")
    assert resp.status_code == 200
    assert TRACE_ID_RE.fullmatch(resp["X-Trace-Id"])


def test_合法传入的trace_id被透传并转为小写(client):
    resp = client.get("/healthz", HTTP_X_TRACE_ID="ABC12345")
    assert resp["X-Trace-Id"] == "abc12345"


def test_非法传入的trace_id重新生成(client):
    resp = client.get("/healthz", HTTP_X_TRACE_ID="<script>1")
    assert TRACE_ID_RE.fullmatch(resp["X-Trace-Id"])
    assert resp["X-Trace-Id"] != "<script>1"


def test_500响应体的trace_id与响应头一致(client, monkeypatch):
    """人为触发服务器内部错误：统一响应体 data.trace_id 可用于在日志中检索这次请求。"""
    import apps.portal.views as portal_views

    def boom(*_args, **_kwargs):
        raise RuntimeError("人为注入的内部错误")

    monkeypatch.setattr(portal_views, "platform_info", boom)
    resp = client.get("/api/v1/portal/platform/")
    assert resp.status_code == 500
    body = resp.json()
    assert body["code"] == 10005 and "trace_id" in body["data"]
    assert body["data"]["trace_id"] == resp["X-Trace-Id"]
    assert TRACE_ID_RE.fullmatch(body["data"]["trace_id"])
