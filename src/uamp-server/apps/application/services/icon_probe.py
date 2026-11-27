"""图标探测：全平台唯一一处为了图标对外发请求的地方（主机校验、跳转次数、超时与大小上限都在这一个服务里）。

流程：取应用首页（主规则的目标服务 + 目标路径）→ 解析 <link rel="icon"> → 下载 → 校验转存 base64。
安全边界（探测会从平台发起请求，范围必须限定死）：
- 只抓 http / https；不带任何凭据、Cookie 与管理员会话；
- 图标地址的主机必须就是应用的目标服务（域名解析后的 IP 相同）；应用把图标放在别的主机上（如 CDN）时不抓取；
- 最多跟随 3 次跳转，每一跳都按同样的规则校验主机；
- 连接固定打到目标地址解析出的 IP：校验与连接之间解析结果被换掉，也不会连到别的机器；
- 单次请求超时取系统参数 app.icon_probe_timeout_seconds；响应体读到 256 KB 就中断。
"""
from __future__ import annotations

import logging
import re
import time
from dataclasses import dataclass
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

import httpx
from django.utils import timezone

from apps.proxy.services import primary_rule
from common.validators import resolve_host, validate_host

from ..models import Application
from . import icon_store

logger = logging.getLogger("uamp.app")

USER_AGENT = "UAMP-IconProbe/1.1"
HTML_ACCEPT = "text/html,application/xhtml+xml;q=0.9,*/*;q=0.5"
IMAGE_ACCEPT = "image/*,*/*;q=0.5"
MAX_REDIRECTS = 3
MAX_CANDIDATES = 4
REDIRECTS = (301, 302, 303, 307, 308)
STATUS_OK = "ok"
STATUS_UNCHANGED = "unchanged"
STATUS_NOT_FOUND = "not_found"
STATUS_INVALID = "invalid"
STATUS_UNREACHABLE = "unreachable"
ERROR_MAX = 256


class FetchError(Exception):
    """抓取失败。status 是图标探测结果里的一种：invalid（不允许抓）或 unreachable（连不上 / 超时）。"""

    def __init__(self, status: str, message: str):
        super().__init__(message)
        self.status = status
        self.message = message[:ERROR_MAX]


@dataclass
class FetchResponse:
    status: int
    body: bytes
    url: str                          # 跟随跳转之后的最终地址
    content_type: str = ""


def probe_timeout() -> float:
    from apps.system.services import get_config

    try:
        return float(get_config("app.icon_probe_timeout_seconds", 5))
    except (TypeError, ValueError):
        return 5.0


def _url_host(ip: str) -> str:
    return f"[{ip}]" if ":" in ip else ip


def _is_ip(host: str) -> bool:
    return host.startswith("[") or re.fullmatch(r"[0-9.]+", host) is not None


def _describe(exc: Exception) -> str:
    if isinstance(exc, httpx.TimeoutException):
        return "连接或读取超时"
    if isinstance(exc, httpx.ConnectError):
        return f"连接失败：{exc}"
    return f"{type(exc).__name__}: {exc}"[:ERROR_MAX]


# ------------------------------------------------------------------ 纯函数：解析与排序
class _LinkParser(HTMLParser):
    """收集 <link> 里与图标有关的条目：rel 为 icon / shortcut icon / apple-touch-icon。"""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links: list[dict] = []

    def handle_starttag(self, tag, attrs):
        if tag != "link":
            return
        attributes = {str(key).lower(): (value or "") for key, value in attrs}
        tokens = attributes.get("rel", "").lower().split()
        href = attributes.get("href", "").strip()
        # mask-icon 是 Safari 固定标签页专用的单色蒙版，不适合作图标
        if not href or "mask-icon" in tokens or not any("icon" in token for token in tokens):
            return
        self.links.append({
            "href": href, "sizes": attributes.get("sizes", "").lower(),
            "standard": any(token in ("icon", "shortcut") for token in tokens),
        })


def _size_score(sizes: str) -> int:
    """sizes="32x32 16x16" 取最大边；"any"（通常是 SVG，可任意缩放）按最大处理；没写 sizes 记 0。"""
    best = 0
    for token in sizes.replace(",", " ").split():
        matched = re.fullmatch(r"(\d+)\s*[xX]\s*(\d+)", token)
        if matched:
            best = max(best, int(matched.group(1)), int(matched.group(2)))
        elif token == "any":
            best = max(best, 1_000_000)
    return best


def parse_icon_links(html_text: str) -> list[dict]:
    """页面里 <link rel="…icon…"> 的条目 [{href, sizes, standard}]，按出现顺序。畸形页面按没有图标处理。"""
    try:
        parser = _LinkParser()
        parser.feed(html_text or "")
        parser.close()
    except Exception:
        return []
    return parser.links


def rank_icon_links(links: list[dict]) -> list[dict]:
    """从最合适的图标地址开始排序：标准图标优先于苹果触控图标，其次 sizes 尺寸大的优先，最后按页面里的先后顺序。"""
    ranked = [{**link, "index": number, "score": _size_score(link["sizes"])} for number, link in enumerate(links)]
    return sorted(ranked, key=lambda item: (not item["standard"], -item["score"], item["index"]))


def icon_candidates(html_text: str, page_url: str, problem=None) -> tuple[list[str], str | None]:
    """页面里的图标地址（相对地址按页面地址补全），从最合适的开始；返回 (候选地址, 被主机校验拒绝的原因)。

    problem(url) 返回 None 表示允许抓取；被拒绝的地址不会出现在候选里，也不会被请求。
    """
    links = parse_icon_links(html_text)
    urls: list[str] = []
    rejected = None
    for link in rank_icon_links(links):
        url = urljoin(page_url, link["href"]).split("#", 1)[0].strip()
        if not url or url in urls:
            continue
        issue = problem(url) if problem is not None else None
        if issue:
            rejected = rejected or issue
            continue
        urls.append(url)
    return urls, rejected


def favicon_address(page_url: str) -> str:
    return urljoin(page_url, "/favicon.ico")


def page_address(rule) -> str:
    """应用首页：目标协议 + 目标主机 + 端口，再接上"剥离模式取目标路径、保留模式取访问路径"。"""
    base = rule.target_path if rule.path_mode == "strip" else rule.access_path + "/"
    host = rule.target_host
    if not host.startswith("[") and ":" in host:
        host = f"[{host}]"
    return f"{rule.target_scheme}://{host}:{rule.target_port}{base or '/'}"


def decode_html(body: bytes, content_type: str = "") -> str:
    matched = re.search(r"charset\s*=\s*\"?([A-Za-z0-9_.:-]+)", content_type or "")
    for encoding in (matched.group(1) if matched else "utf-8", "utf-8", "gb18030"):
        try:
            return body.decode(encoding)
        except (LookupError, UnicodeDecodeError):
            continue
    return body.decode("utf-8", errors="replace")


# ------------------------------------------------------------------ 受控抓取
class TargetFetcher:
    """只连应用自己目标服务器的抓取器。

    get(url) 之前先校验地址（协议、凭据、主机），跟随跳转时每一跳都重新校验；
    真正建连用的是目标地址解析出的 IP，URL 里的主机名只用来拼 Host 头与 SNI。
    """

    def __init__(self, target_host: str, *, timeout: float, resolve=resolve_host, client: httpx.Client | None = None):
        self.host = validate_host(target_host)
        self.host_name = self.host.strip("[]").lower()
        self.timeout = float(timeout)
        self.resolve = resolve
        self.ips: list[str] = list(resolve(self.host))   # 解析失败抛 socket.gaierror，由调用方按 unreachable 处理
        if not self.ips:
            raise OSError("目标地址没有解析出 IP")
        self.deadline = time.monotonic() + self.timeout * 2      # 整个探测过程的总时限
        self._own_client = client is None
        self._client = client or httpx.Client(verify=False, trust_env=False, follow_redirects=False)
        self._turn = 0

    def close(self) -> None:
        if self._own_client:
            self._client.close()

    def problem(self, url: str) -> str | None:
        """地址为什么不允许抓；允许返回 None。"""
        parts = urlsplit(url)
        if parts.scheme not in ("http", "https"):
            return "图标地址只支持 http / https"
        if parts.username or parts.password:
            return "图标地址不能带用户名或密码"
        host = (parts.hostname or "").strip("[]").lower()
        if not host:
            return "图标地址缺少主机"
        if host == self.host_name:
            return None
        try:
            ips = set(self.resolve(host))
        except Exception:
            return f"图标地址的主机 {host} 无法解析，不能确认与应用目标相同，未抓取"
        if not ips or not ips <= set(self.ips):
            return f"图标地址的主机 {host} 不是应用自己的目标服务器，未抓取"
        return None

    def get(self, url: str, *, max_bytes: int, truncate: bool = False, accept: str = IMAGE_ACCEPT) -> FetchResponse:
        """抓一个地址。truncate=True 时响应体读到 max_bytes 就中断并返回已读部分（用于页面），否则超限报错。"""
        current = url
        for hop in range(MAX_REDIRECTS + 1):
            issue = self.problem(current)
            if issue:
                raise FetchError(STATUS_INVALID, issue)
            status, headers, body = self._request(current, max_bytes=max_bytes, truncate=truncate, accept=accept)
            if status not in REDIRECTS:
                return FetchResponse(status, body, current, headers.get("content-type", ""))
            location = (headers.get("location") or "").strip()
            if not location:
                return FetchResponse(status, b"", current, headers.get("content-type", ""))
            if hop == MAX_REDIRECTS:
                raise FetchError(STATUS_INVALID, f"跳转次数超过 {MAX_REDIRECTS} 次")
            current = urljoin(current, location)
        raise FetchError(STATUS_INVALID, f"跳转次数超过 {MAX_REDIRECTS} 次")

    def _request(self, url: str, *, max_bytes: int, truncate: bool, accept: str) -> tuple[int, dict, bytes]:
        """发一次请求（不跟随跳转）：连到目标 IP，带上原主机的 Host 头与 SNI。返回 (状态码, 响应头, 正文)。"""
        parts = urlsplit(url)
        https = parts.scheme == "https"
        port = parts.port or (443 if https else 80)
        ip = self.ips[self._turn % len(self.ips)]
        self._turn += 1
        target = f"{parts.scheme}://{_url_host(ip)}:{port}{parts.path or '/'}"
        if parts.query:
            target += f"?{parts.query}"
        remaining = self.deadline - time.monotonic()
        if remaining <= 0.05:
            raise FetchError(STATUS_UNREACHABLE, "探测超时")
        budget = min(self.timeout, remaining)
        headers = {"Host": parts.netloc, "User-Agent": USER_AGENT, "Accept": accept}
        name = parts.hostname or ""
        extensions = {"sni_hostname": name} if https and not _is_ip(name) else None
        try:
            with self._client.stream(
                "GET", target, headers=headers, extensions=extensions, timeout=httpx.Timeout(budget, connect=budget),
            ) as response:
                chunks: list[bytes] = []
                total = 0
                for chunk in response.iter_bytes():
                    total += len(chunk)
                    if total > max_bytes and truncate:
                        chunks.append(chunk[: max_bytes - (total - len(chunk))])    # 读到上限就中断
                        break
                    if total > max_bytes:
                        raise FetchError(STATUS_INVALID, "图标超过大小限制（256KB）")
                    chunks.append(chunk)
                lowered = {str(key).lower(): value for key, value in response.headers.items()}
                return response.status_code, lowered, b"".join(chunks)
        except FetchError:
            raise
        except httpx.HTTPError as exc:
            raise FetchError(STATUS_UNREACHABLE, _describe(exc)) from exc
        except OSError as exc:
            raise FetchError(STATUS_UNREACHABLE, f"连接失败：{exc}") from exc


# ------------------------------------------------------------------ 探测主流程
def icon_state(app: Application) -> dict:
    """接口里的图标部分：{status, icon, icon_source, icon_source_url, icon_hash, icon_checked_at, icon_error}。"""
    return {
        "status": app.icon_status, "icon": app.icon or "", "icon_source": app.icon_source or "",
        "icon_source_url": app.icon_source_url, "icon_hash": app.icon_hash,
        "icon_checked_at": app.icon_checked_at, "icon_error": app.icon_error,
    }


def _save_result(app: Application, status: str, error: str | None, *, mime: str = "", content: bytes = b"",
                 source_url: str | None = None, digest: str | None = None, switch_to_auto: bool = False) -> dict:
    """把一次探测的结果写回应用。失败时已有的图标保持不变。"""
    app.icon_checked_at, app.icon_status = timezone.now(), status
    app.icon_error = (error or "")[:ERROR_MAX] or None
    fields = ["icon_checked_at", "icon_status", "icon_error"]
    if content:
        app.icon, app.icon_source, app.icon_source_url, app.icon_hash = (
            icon_store.to_data_url(mime, content), "auto", source_url, digest,
        )
        fields += ["icon", "icon_source", "icon_source_url", "icon_hash"]
    elif switch_to_auto and app.icon_source != "auto":
        # 管理员点了"自动探测"：即使图标没有变化，也从手动上传回到自动更新
        app.icon_source = "auto"
        fields.append("icon_source")
    app.save(update_fields=fields)
    return {"status": status, "error": app.icon_error}


def probe_app_icon(app: Application, *, fetcher: TargetFetcher | None = None, timeout: float | None = None) -> dict:
    """探测一次图标并落库。返回 {status, error}：ok / unchanged / not_found / invalid / unreachable。

    探测失败不影响应用的使用，原因记在 icon_status 与 icon_error；已有的图标保持不变。本函数不抛异常。
    fetcher 供测试传入替身；不传时按主规则的目标新建一个只连该目标的抓取器。
    """
    try:
        return _probe(app, fetcher=fetcher, timeout=timeout)
    except Exception as exc:
        logger.warning("探测应用 #%s 的图标时出现未预料的错误: %s", app.pk, exc)
        return _save_result(app, STATUS_UNREACHABLE, f"探测失败：{type(exc).__name__}")


def _probe(app: Application, *, fetcher: TargetFetcher | None, timeout: float | None) -> dict:
    seconds = float(timeout) if timeout else probe_timeout()
    primary = primary_rule(app.pk)
    if primary is None:
        return _save_result(app, STATUS_NOT_FOUND, "应用没有主规则，无法探测图标")
    entry = page_address(primary)
    if fetcher is not None:
        return _probe_with(fetcher, app, entry)
    try:
        own = TargetFetcher(primary.target_host, timeout=seconds)
    except (OSError, ValueError) as exc:
        return _save_result(app, STATUS_UNREACHABLE, f"目标地址 {primary.target_host} 无法解析：{exc}")
    try:
        return _probe_with(own, app, entry)
    finally:
        own.close()


def _probe_with(fetcher: TargetFetcher, app: Application, page_url: str) -> dict:
    try:
        page = fetcher.get(page_url, max_bytes=icon_store.MAX_BYTES, truncate=True, accept=HTML_ACCEPT)
    except FetchError as exc:
        return _save_result(app, exc.status, f"应用首页获取失败：{exc.message}")
    if page.status >= 400:
        return _save_result(app, STATUS_NOT_FOUND, f"应用首页返回 HTTP {page.status}")

    candidates, rejected = icon_candidates(decode_html(page.body, page.content_type), page.url, fetcher.problem)
    if not candidates and rejected:
        return _save_result(app, STATUS_INVALID, rejected)
    if not candidates:
        candidates = [favicon_address(page.url)]        # 页面里没有声明图标：再试 /favicon.ico

    failures: list[FetchError] = []
    for url in candidates[:MAX_CANDIDATES]:
        try:
            response = fetcher.get(url, max_bytes=icon_store.MAX_BYTES)
            if response.status >= 400:
                failures.append(FetchError(STATUS_NOT_FOUND, f"图标地址返回 HTTP {response.status}"))
                continue
            mime, content = icon_store.transcode(response.body)
        except FetchError as exc:
            failures.append(exc)
            continue
        except icon_store.IconInvalid as exc:
            failures.append(FetchError(STATUS_INVALID, str(exc)))
            continue
        digest = icon_store.sha256_hex(content)
        # 与库里的最新值比较（传入的 app 实例可能已经落后）：哈希没变只更新探测时间
        current = Application.objects.filter(pk=app.pk).values_list("icon_hash", "icon").first()
        if current is not None and current[0] == digest and current[1]:
            return _save_result(app, STATUS_UNCHANGED, None, switch_to_auto=True)
        return _save_result(
            app, STATUS_OK, None, mime=mime, content=content, source_url=response.url[:512], digest=digest,
        )
    return _failure(app, failures)


def _failure(app: Application, failures: list[FetchError]) -> dict:
    """候选都没有成功：连接问题优先报告（unreachable），其次内容问题（invalid），最后才是没找到。"""
    for status in (STATUS_UNREACHABLE, STATUS_INVALID, STATUS_NOT_FOUND):
        for failure in failures:
            if failure.status == status:
                return _save_result(app, status, failure.message)
    return _save_result(app, STATUS_NOT_FOUND, "页面上没有找到图标")


__all__ = [
    "STATUS_INVALID",
    "STATUS_NOT_FOUND",
    "STATUS_OK",
    "STATUS_UNCHANGED",
    "STATUS_UNREACHABLE",
    "FetchError",
    "FetchResponse",
    "TargetFetcher",
    "decode_html",
    "favicon_address",
    "icon_candidates",
    "icon_state",
    "page_address",
    "parse_icon_links",
    "probe_app_icon",
    "probe_timeout",
    "rank_icon_links",
]
