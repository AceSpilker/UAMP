"""FastAPI 应用：9 个白名单路由、统一错误响应；`python -m app` 启动后只监听 Unix socket。

这里没有"执行命令"或"按路径写文件"的接口：请求体里只有配置内容、版本号与哈希，文件写到哪、
从哪读备份、执行哪个程序全部来自 settings。成功返回 {"ok": true, "data": …}，失败返回
{"ok": false, "error": {"code", "message", "detail"}}。

接口一律是同步函数：复制配置树、nginx -t、重载后的等待都是阻塞操作，交给 FastAPI 的线程池去做，
不占住事件循环。只有认证依赖是异步的（读请求体），它在事件循环上运行。
"""

import json
import logging
import os
import socket
from collections.abc import Awaitable, Callable
from http import HTTPStatus
from typing import Annotated, Any, TypeVar, cast

import uvicorn
from fastapi import Depends, FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from pydantic import ValidationError as ModelValidationError
from starlette.exceptions import HTTPException
from starlette.types import ExceptionHandler
from uvicorn.protocols.http.h11_impl import H11Protocol

from . import (
    AGENT_VERSION,
    audit,
    history,
    nginx,
    publisher,
    schemas,
    security,
    settings,
    staging,
)
from .errors import AgentError, BadRequest, PublishError
from .fsutil import sha256_hex

logger = logging.getLogger("uamp.agent")

Model = TypeVar("Model", bound=BaseModel)


def json_body(model: type[Model]) -> Callable[..., Awaitable[Model]]:
    """请求体解析。

    直接把已经通过认证的字节按 JSON 解析，不看 Content-Type：Django 侧的客户端按字节发送请求体，
    不带 Content-Type。模型一律 extra="forbid"，多出来的字段（path、cmd……）明确拒绝，而不是悄悄忽略。
    """

    async def dependency(request: Request) -> Model:
        raw = security.raw_body(request)
        data: Any
        try:
            data = json.loads(raw) if raw else {}
        except ValueError:
            raise BadRequest("请求体不是合法的 JSON") from None
        if not isinstance(data, dict):
            raise BadRequest("请求体必须是 JSON 对象")
        try:
            return model.model_validate(data)
        except ModelValidationError as exc:
            raise BadRequest(_describe(exc)) from None

    return dependency


def _describe(exc: ModelValidationError) -> str:
    parts: list[str] = []
    for item in exc.errors():
        location = ".".join(str(piece) for piece in item.get("loc", ()))
        parts.append(f"{location or 'body'}: {item.get('msg')}")
    return "请求体不合法：" + "; ".join(parts)


def _ok(data: BaseModel) -> dict[str, Any]:
    return {"ok": True, "data": data.model_dump()}


def _error(code: str, message: str, detail: str, status: int) -> JSONResponse:
    return JSONResponse({"ok": False, "error": {"code": code, "message": message, "detail": detail}}, status_code=status)


def _action(request: Request) -> str:
    path = str(request.scope.get("path", ""))
    return path.removeprefix("/v1/").strip("/") or "unknown"


async def _on_agent_error(request: Request, exc: AgentError) -> JSONResponse:
    # 发布、回滚、重载的失败由 publisher 记录（带着是否回滚与分步结果），这里不再重复
    if not isinstance(exc, PublishError):
        audit.log(_action(request), ok=False, code=exc.code, error=exc.detail or exc.message)
    return _error(exc.wire_code, exc.message, exc.detail, exc.status)


_HTTP_CODES = {404: "NOT_FOUND", 405: "METHOD_NOT_ALLOWED"}
_HTTP_MESSAGES = {404: "接口不存在", 405: "方法不允许"}


async def _on_http_error(request: Request, exc: HTTPException) -> JSONResponse:
    # 路由不存在、方法不对等由框架在认证之前给出，不算一次操作，不写审计
    status = exc.status_code
    try:
        phrase = HTTPStatus(status).phrase
    except ValueError:
        phrase = "请求失败"
    code = _HTTP_CODES.get(status, phrase.upper().replace(" ", "_").replace("-", "_"))
    return _error(code, _HTTP_MESSAGES.get(status, phrase), "", status)


async def _on_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
    # 正常情况下走不到这里（请求体由 json_body 自己解析）；留作兜底，保证响应形状一致
    detail = "; ".join(
        f"{'.'.join(str(piece) for piece in item.get('loc', ()))}: {item.get('msg')}" for item in exc.errors()
    )
    audit.log(_action(request), ok=False, code="BAD_REQUEST", error=detail)
    return _error("BAD_REQUEST", "请求不合法", detail, 422)


async def _on_unhandled(request: Request, exc: Exception) -> JSONResponse:
    # 堆栈只进容器日志（ServerErrorMiddleware 随后会把异常重新抛给 uvicorn 打印），不回给调用方
    logger.error("未处理的异常: %s %s", request.method, request.scope.get("path", ""), exc_info=exc)
    audit.log(_action(request), ok=False, code="INTERNAL_ERROR", error=type(exc).__name__)
    return _error("INTERNAL_ERROR", "Agent 内部错误", "", 500)


class PeerCredProtocol(H11Protocol):
    """uvicorn 的 h11 协议，外加一步：每个请求的 scope 里带上 socket 对端的身份，供审计日志记录请求来源。

    uvicorn 每收到一个请求都新建一个 scope 字典并赋给 self.scope，所以截住这次赋值最稳妥；
    在连接建立时写入的话只对连接上的第一条请求有效。
    """

    def __setattr__(self, name: str, value: Any) -> None:
        if name == "scope" and isinstance(value, dict):
            value["uamp_peer"] = audit.peer_credentials(getattr(self, "transport", None))
        super().__setattr__(name, value)


app = FastAPI(
    title="uamp-nginx-manager",
    version=AGENT_VERSION,
    dependencies=[Depends(security.verified)],              # 每个路由都先过认证与防重放
    openapi_url=None,
    docs_url=None,
    redoc_url=None,                                         # 不留文档路由，只有下面 9 个接口
    telemetry={"tracing": False, "metrics": False, "logs": False},   # Agent 不接入网络，也不需要遥测
)

_Exc = TypeVar("_Exc", bound=Exception)


def _handle(exc_class: type[_Exc], handler: Callable[[Request, _Exc], Awaitable[JSONResponse]]) -> None:
    """按异常类注册处理器。按类注册的处理器只会收到对应的异常类型，这里只是满足 Starlette 对处理器签名的要求。"""
    app.add_exception_handler(exc_class, cast("ExceptionHandler", handler))


_handle(AgentError, _on_agent_error)
_handle(HTTPException, _on_http_error)
_handle(RequestValidationError, _on_validation_error)
_handle(Exception, _on_unhandled)

_validate_body = json_body(schemas.ValidateRequest)
_publish_body = json_body(schemas.PublishRequest)
_empty_body = json_body(schemas.EmptyRequest)


def _paths() -> schemas.Paths:
    return schemas.Paths(
        nginx_bin=str(settings.NGINX_BIN),
        nginx_etc=str(settings.NGINX_ETC),
        fragment_path=str(settings.FRAGMENT_PATH),
        pid_file=str(settings.PID_FILE),
        error_log=str(settings.ERROR_LOG),
    )


def _fragment_info() -> schemas.FragmentInfo:
    path = settings.FRAGMENT_PATH
    try:
        stat = path.stat()
        digest = sha256_hex(path.read_bytes())
    except OSError:
        return schemas.FragmentInfo(exists=False)
    return schemas.FragmentInfo(
        exists=True, size=stat.st_size, hash=digest, modified_at=nginx.local_time(stat.st_mtime)
    )


@app.get("/v1/status")
def get_status() -> dict[str, Any]:
    data = schemas.StatusData(
        **nginx.status(),
        fragment=_fragment_info(),
        paths=_paths(),
        upstream_allowlist=[str(network) for network in settings.UPSTREAM_ALLOWLIST],
        upstream_domain_allowlist=list(settings.UPSTREAM_DOMAIN_ALLOWLIST),
        agent_version=AGENT_VERSION,
    )
    return _ok(data)


@app.get("/v1/config")
def get_config() -> dict[str, Any]:
    path = settings.FRAGMENT_PATH
    try:
        stat = path.stat()
        content = path.read_bytes().decode("utf-8", "replace")
    except OSError:
        return _ok(schemas.ConfigData())                    # 片段不存在：四项都是 null
    return _ok(
        schemas.ConfigData(
            content=content, hash=sha256_hex(content), size=stat.st_size, modified_at=nginx.local_time(stat.st_mtime)
        )
    )


@app.post("/v1/validate")
def post_validate(payload: Annotated[schemas.ValidateRequest, Depends(_validate_body)]) -> dict[str, Any]:
    publisher.validate(payload.content)
    audit.log("validate", ok=True)
    return _ok(schemas.ValidateData())


def _steps(result: dict[str, Any]) -> list[schemas.Step]:
    return [schemas.Step(**step) for step in result["steps"]]


@app.post("/v1/publish")
def post_publish(payload: Annotated[schemas.PublishRequest, Depends(_publish_body)]) -> dict[str, Any]:
    result = publisher.publish(payload.content, payload.version_no, payload.operator, payload.content_hash)
    return _ok(
        schemas.PublishData(
            version_no=result["version_no"],
            content_hash=result["content_hash"],
            rolled_back=result["rolled_back"],
            steps=_steps(result),
        )
    )


@app.post("/v1/rollback")
def post_rollback(payload: Annotated[schemas.RollbackRequest, Depends(_publish_body)]) -> dict[str, Any]:
    result = publisher.rollback(payload.content, payload.version_no, payload.operator, payload.content_hash)
    return _ok(
        schemas.PublishData(
            version_no=result["version_no"],
            content_hash=result["content_hash"],
            rolled_back=result["rolled_back"],
            steps=_steps(result),
        )
    )


@app.post("/v1/reload")
def post_reload(payload: Annotated[schemas.EmptyRequest, Depends(_empty_body)]) -> dict[str, Any]:
    result = publisher.reload_config()
    return _ok(schemas.ReloadData(reloaded=result["reloaded"], steps=_steps(result)))


@app.post("/v1/reopen-logs")
def post_reopen_logs(payload: Annotated[schemas.EmptyRequest, Depends(_empty_body)]) -> dict[str, Any]:
    return _ok(schemas.ReopenLogsData(**publisher.reopen_logs()))


@app.get("/v1/history")
def get_history() -> dict[str, Any]:
    files = [schemas.HistoryFile(**entry) for entry in history.list_files()]
    return _ok(schemas.HistoryData(files=files))


@app.get("/v1/error-log")
def get_error_log(request: Request) -> dict[str, Any]:
    raw = request.query_params.get("lines", "200")
    if not (raw.isascii() and raw.isdigit()) or int(raw) < 1:
        raise BadRequest("lines 必须是不小于 1 的整数")
    lines, truncated = nginx.tail_lines(settings.ERROR_LOG, min(int(raw), nginx.LINE_LIMIT))
    return _ok(schemas.ErrorLogData(lines=lines, truncated=truncated))


def _check_environment() -> None:
    """启动检查：运行必需的东西不在就拒绝启动，带着错误配置运行只会在第一次发布时才暴露。"""
    problems: list[str] = []
    if not os.access(settings.NGINX_BIN, os.X_OK):
        problems.append(f"nginx 不可执行: {settings.NGINX_BIN}")
    if not (settings.NGINX_ETC / "nginx.conf").is_file():
        problems.append(f"找不到主配置: {settings.NGINX_ETC / 'nginx.conf'}")
    if not os.access(settings.FRAGMENT_PATH.parent, os.W_OK):
        problems.append(f"片段目录不可写: {settings.FRAGMENT_PATH.parent}")
    try:
        (settings.STATE_DIR / "history").mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        problems.append(f"状态目录不可用: {settings.STATE_DIR}（{exc}）")
    if problems:
        raise SystemExit("Agent 启动检查未通过: " + "；".join(problems))


def serve() -> None:
    """只监听 Unix socket：不传 host / port，uvicorn 不会再打开任何 TCP 端口。"""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    _check_environment()
    staging.purge()
    path = settings.AGENT_SOCKET
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.is_socket():
        path.unlink()                                   # 上次异常退出留下的旧 socket
    umask = os.umask(0o077)                             # 从建立到改好属组、权限之间，不让别的进程连进来
    try:
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        sock.bind(str(path))
    finally:
        os.umask(umask)
    try:
        if settings.AGENT_SOCKET_GID is not None:
            os.chown(path, -1, settings.AGENT_SOCKET_GID)   # 属组设为 web / worker 的组，需要 CAP_CHOWN
        os.chmod(path, 0o660)                               # 只有属主与同组进程能连接
        sock.listen(128)
        # proxy_headers=False：调用方只经 Unix socket 直连，前面没有反向代理，不解析任何 X-Forwarded-*
        config = uvicorn.Config(
            app, log_level="info", access_log=False, http=PeerCredProtocol, proxy_headers=False
        )
        uvicorn.Server(config).run(sockets=[sock])
    finally:
        sock.close()
