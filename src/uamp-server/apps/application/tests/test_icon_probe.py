"""图标探测：结果状态与落库、候选地址、受控抓取（连接固定到目标 IP）、上传内容的校验与转存。

探测一律用替身：FakeFetcher 直接返回准备好的响应（覆盖各种状态），TargetFetcher 用 httpx.MockTransport
在内存里应答（顺带验证"连接固定打到目标解析出的 IP、Host 头保留原主机"）。没有任何真实网络请求。
"""
import io

import httpx
import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image

from apps.application.models import Application
from apps.application.services import build_upload
from apps.application.services.icon_probe import (
    FetchError,
    FetchResponse,
    TargetFetcher,
    decode_html,
    page_address,
    parse_icon_links,
    probe_app_icon,
)
from apps.application.services.icon_store import MAX_BYTES, sha256_hex, to_data_url, transcode
from common.exceptions.errors import BizError

pytestmark = pytest.mark.django_db


def png_bytes(size: tuple[int, int] = (32, 32)) -> bytes:
    image = Image.new("RGB", size, (10, 100, 200))
    out = io.BytesIO()
    image.save(out, "PNG")
    return out.getvalue()


ICON = png_bytes()
ICON_HTML = "<html><head><link rel='icon' href='/icon.png'></head></html>"


class FakeFetcher:
    """替身抓取器：按地址返回准备好的 FetchResponse 或抛 FetchError，只记录请求过的地址。"""

    def __init__(self, responses: dict[str, object] | None = None, error: FetchError | None = None):
        self.responses = responses or {}
        self.error = error
        self.requested: list[str] = []

    def problem(self, url: str) -> None:
        return None

    def get(self, url: str, *, max_bytes: int, truncate: bool = False, accept: str = "image/*,*/*;q=0.5"):
        self.requested.append(url)
        if self.error is not None:
            raise self.error
        response = self.responses.get(url)
        if isinstance(response, FetchError):
            raise response
        if isinstance(response, Exception):
            raise response
        return response


def page_response(url: str = "http://10.0.0.11:8081/app/") -> FetchResponse:
    return FetchResponse(200, ICON_HTML.encode(), url, "text/html; charset=utf-8")


def icon_response(url: str = "http://10.0.0.11:8081/icon.png") -> FetchResponse:
    return FetchResponse(200, ICON, url, "image/png")


def make_app_with_rule(make_app, make_rule, **kwargs):
    app = make_app(code="ICON_SYS", name="图标应用")
    make_rule(app, "/data", target_host="10.0.0.11", target_port=8081, target_path="/app/", **kwargs)
    return app


# ---------------------------------------------------------------- 探测状态
class TestProbeStatuses:
    def test_探测成功写入图标与应用编码(self, make_app, make_rule):
        app = make_app_with_rule(make_app, make_rule)
        fetcher = FakeFetcher({page_response().url: page_response(), icon_response().url: icon_response()})
        result = probe_app_icon(app, fetcher=fetcher)
        assert result["status"] == "ok"
        app.refresh_from_db()
        assert app.icon.startswith("data:image/png;base64,") and app.icon_source == "auto"
        _mime, stored = transcode(ICON)                                # 入库的是转码重编码后的字节
        assert app.icon_hash == sha256_hex(stored) and app.icon_error is None
        assert app.icon_source_url == icon_response().url
        # 页面地址来自主规则：剥离模式用目标路径
        assert fetcher.requested[0] == "http://10.0.0.11:8081/app/"

    def test_图标没变只更新探测时间(self, make_app, make_rule):
        app = make_app_with_rule(make_app, make_rule)
        mime, content = transcode(ICON)
        Application.objects.filter(pk=app.pk).update(
            icon=to_data_url(mime, content), icon_source="manual", icon_hash=sha256_hex(content),
        )
        fetcher = FakeFetcher({page_response().url: page_response(), icon_response().url: icon_response()})
        result = probe_app_icon(app, fetcher=fetcher)
        assert result["status"] == "unchanged"
        app.refresh_from_db()
        assert app.icon_status == "unchanged" and app.icon_source == "auto"   # 手动上传回到自动更新

    def test_首页404为not_found且保留已有图标(self, make_app, make_rule):
        app = make_app_with_rule(make_app, make_rule)
        mime, content = transcode(ICON)
        Application.objects.filter(pk=app.pk).update(icon=to_data_url(mime, content), icon_hash=sha256_hex(content))
        fetcher = FakeFetcher({page_response().url: FetchResponse(404, b"", page_response().url, "text/html")})
        assert probe_app_icon(app, fetcher=fetcher)["status"] == "not_found"
        app.refresh_from_db()
        assert app.icon.startswith("data:image/png") and app.icon_status == "not_found"

    def test_图标不是图片为invalid(self, make_app, make_rule):
        app = make_app_with_rule(make_app, make_rule)
        responses = {page_response().url: page_response(),
                     icon_response().url: FetchResponse(200, b"just text", icon_response().url, "image/png")}
        assert probe_app_icon(app, fetcher=FakeFetcher(responses))["status"] == "invalid"

    def test_连不上为unreachable(self, make_app, make_rule):
        app = make_app_with_rule(make_app, make_rule)
        error = FetchError("unreachable", "连接被拒绝")
        assert probe_app_icon(app, fetcher=FakeFetcher(error=error))["status"] == "unreachable"
        app.refresh_from_db()
        assert "连接被拒绝" in app.icon_error

    def test_页面上没有图标再试favicon(self, make_app, make_rule):
        app = make_app_with_rule(make_app, make_rule)
        blank = FetchResponse(200, b"<html><body></body></html>", page_response().url, "text/html")
        favicon = FetchResponse(200, ICON, "http://10.0.0.11:8081/favicon.ico", "image/png")
        fetcher = FakeFetcher({page_response().url: blank, "http://10.0.0.11:8081/favicon.ico": favicon})
        assert probe_app_icon(app, fetcher=fetcher)["status"] == "ok"
        assert fetcher.requested[-1] == "http://10.0.0.11:8081/favicon.ico"

    def test_没有主规则为not_found(self, make_app):
        app = make_app(code="NO_RULE_SYS", name="没有规则")
        assert probe_app_icon(app, fetcher=FakeFetcher())["status"] == "not_found"

    def test_探测不抛出意外异常(self, make_app, make_rule):
        """抓取器炸了也要按 unreachable 落库，不影响接口。"""
        app = make_app_with_rule(make_app, make_rule)
        boom = FakeFetcher(error=RuntimeError("意外错误"))
        assert probe_app_icon(app, fetcher=boom)["status"] == "unreachable"


# ---------------------------------------------------------------- 纯函数
class TestPureFunctions:
    def test_解析与排序(self):
        html = ("<link rel='shortcut icon' href='/a.ico' sizes='16x16'>"
                "<link rel='icon' href='/b.ico' sizes='32x32'>"
                "<link rel='mask-icon' href='/c.svg'>")
        links = parse_icon_links(html)
        assert [item["href"] for item in links] == ["/a.ico", "/b.ico"]

    def test_页面地址(self):
        rule = type("R", (), {"target_path": "/app/", "path_mode": "strip", "target_host": "10.0.0.11",
                              "target_port": 8081, "target_scheme": "http", "access_path": "/data"})()
        assert page_address(rule) == "http://10.0.0.11:8081/app/"
        rule.target_path, rule.path_mode = "/", "keep"
        assert page_address(rule) == "http://10.0.0.11:8081/data/"

    def test_编码推断(self):
        assert decode_html("中文".encode("gb18030"), "text/html; charset=GBK") == "中文"
        assert decode_html("中文".encode()) == "中文"


# ---------------------------------------------------------------- 受控抓取（MockTransport）
class TestTargetFetcher:
    def test_连接固定打到目标IP且Host头保留(self, db):
        seen = []

        def handler(request: httpx.Request) -> httpx.Response:
            seen.append((request.url.host, request.headers.get("host")))
            return httpx.Response(200, content=ICON, headers={"content-type": "image/png"})

        fetcher = TargetFetcher(
            "10.0.0.11", timeout=5.0, resolve=lambda host: ["10.0.0.11"],
            client=httpx.Client(transport=httpx.MockTransport(handler)),
        )
        try:
            response = fetcher.get("http://10.0.0.11:8081/icon.png", max_bytes=MAX_BYTES)
            assert response.status == 200 and response.body == ICON
        finally:
            fetcher.close()
        assert seen == [("10.0.0.11", "10.0.0.11:8081")]            # 连接目标是 IP，Host 头是原主机与端口

    def test_跨主机跳转被拦截(self):
        addresses = {"10.0.0.11": ["10.0.0.11"], "10.9.9.9": ["10.9.9.9"]}

        def handler(request: httpx.Request) -> httpx.Response:
            return httpx.Response(302, headers={"location": "http://10.9.9.9/icon.png"})

        fetcher = TargetFetcher(
            "10.0.0.11", timeout=5.0, resolve=lambda host: addresses[host],
            client=httpx.Client(transport=httpx.MockTransport(handler)),
        )
        try:
            with pytest.raises(FetchError) as excinfo:
                fetcher.get("http://10.0.0.11/icon.png", max_bytes=MAX_BYTES)
            assert excinfo.value.status == "invalid"
        finally:
            fetcher.close()


# ---------------------------------------------------------------- 上传
class TestUpload:
    def test_PNG上传转存为64px以内的dataURL(self):
        uploaded = SimpleUploadedFile("icon.png", png_bytes((100, 80)))
        data_url, digest = build_upload(uploaded)
        assert data_url.startswith("data:image/png;base64,") and len(digest) == 64

    def test_超大与不支持的类型被拒绝(self):
        with pytest.raises(BizError) as oversize:
            build_upload(SimpleUploadedFile("icon.png", b"\x89PNG\r\n\x1a\n" + b"\x00" * MAX_BYTES))
        assert oversize.value.code == 10001
        with pytest.raises(BizError) as wrong_type:
            build_upload(SimpleUploadedFile("icon.gif", b"GIF89a" + b"\x00" * 16))
        assert wrong_type.value.code == 10001

    def test_上传接口转为手动来源(self, admin_client, make_app, make_rule):
        app = make_app_with_rule(make_app, make_rule)
        resp = admin_client.post(
            f"/api/v1/manage/apps/{app.pk}/icon/upload/",
            {"file": SimpleUploadedFile("icon.png", png_bytes((48, 48)))},
            format="multipart",
        )
        body = resp.json()
        assert body["code"] == 0 and body["data"]["icon_source"] == "manual"
        app.refresh_from_db()
        assert app.icon.startswith("data:image/png") and app.icon_status == "ok"
