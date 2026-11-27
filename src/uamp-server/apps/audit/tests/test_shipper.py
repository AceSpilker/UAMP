"""访问日志采集的测试：文件身份、增量读取、半行、轮转、坏行跳过、位点与批次同进退。

文件都放在 tmp_path，位点行用测试库（db 夹具）；路径匹配与应用编码用 RuleMatcher 的注入参数打桩，
不依赖代理模块。"分区相关 SQL 一律不执行"——本文件不涉及分区。
"""
from __future__ import annotations

import json
import os
from datetime import datetime
from types import SimpleNamespace

import pytest

from apps.audit.models import AccessLog, Checkpoint
from apps.audit.services import RuleMatcher, get_checkpoint, lock_checkpoint, ship_batch, ship_once
from apps.audit.services.shipper import (
    MAX_LINE_BYTES,
    _locate,
    _read_lines,
    advance_checkpoint,
    derive_result,
    parse_line,
)

pytestmark = pytest.mark.django_db

LOG_NAME = "uamp-access.json"
TIME_FORMAT = "%Y-%m-%d %H:%M:%S"


# ------------------------------------------------------------------ 造数据
def nginx_line(*, time="2026-11-26T09:41:12+08:00", status=200, rt=0.012, uri="/data/", method="get",
               ip="10.0.0.8", sid=None, code=None, app="DATA", ua="Chrome/131", extra=True) -> str:
    """一行 Nginx JSON 日志。extra 里的字段（urt、bytes）入库时会被忽略。"""
    body = {"time": time, "status": status, "rt": rt, "uri": uri, "method": method, "ip": ip}
    if sid is not None:
        body["sid"] = sid
    if code is not None:
        body["code"] = code
    if app is not None:
        body["app"] = app
    if ua is not None:
        body["ua"] = ua
    if extra:
        body.update({"urt": 0.005, "bytes": 1024, "upstream": "10.0.0.11:8081"})
    return json.dumps(body, ensure_ascii=False)


def write_log(tmp_path, lines: list[str], *, name: str = LOG_NAME) -> str:
    path = tmp_path / name
    path.write_text("".join(line + "\n" for line in lines), encoding="utf-8")
    return str(path)


def append_log(path: str, text: str) -> None:
    with open(path, "a", encoding="utf-8") as handle:
        handle.write(text)


def matcher(match=None, app_codes=None) -> RuleMatcher:
    """默认替身：任何路径都匹配到应用 1，编码 DATA。"""
    return RuleMatcher(
        match=match or (lambda path: SimpleNamespace(application_id=1)),
        app_codes=app_codes or (lambda ids: dict.fromkeys(ids, "DATA")),
    )


def checkpoint_row() -> Checkpoint:
    return lock_checkpoint()


def ident_of(path: str) -> str:
    stat = os.stat(path)
    return f"{stat.st_dev}:{stat.st_ino}"


# ------------------------------------------------------------------ 解析（纯函数，不落库）
class TestParseLine:
    def test_maps_nginx_fields(self):
        row = parse_line(nginx_line(sid="77", code="5"))
        assert (row.request_time, row.status_code, row.request_ms) == (datetime(2026, 11, 26, 9, 41, 12), 200, 12)
        assert (row.session_id, row.code_id) == (77, 5)
        assert (row.method, row.path, row.ip) == ("GET", "/data/", "10.0.0.8")
        assert (row.app_code, row.user_agent) == ("DATA", "Chrome/131")
        assert (row.result, row.created_by, row.updated_by) == ("allow", 0, 0)      # 日志不是管理员操作

    def test_converts_to_beijing_time(self):
        row = parse_line(nginx_line(time="2026-11-26T01:41:12+00:00"))
        assert row.request_time == datetime(2026, 11, 26, 9, 41, 12)
        row = parse_line(nginx_line(time="2026-11-26T02:41:12+01:00"))
        assert row.request_time == datetime(2026, 11, 26, 9, 41, 12)

    def test_seconds_become_milliseconds(self):
        assert parse_line(nginx_line(rt="0.5")).request_ms == 500
        assert parse_line(nginx_line(rt=0)).request_ms == 0
        nan = json.dumps({"time": "2026-11-26T09:41:12+08:00", "status": 200, "rt": float("nan"), "uri": "/x/"})
        assert parse_line(nan) is None                                             # NaN 不是有效日志

    def test_bad_lines_return_none(self):
        assert parse_line("not json") is None
        assert parse_line("[1, 2]") is None                                        # 合法 JSON 但不是对象
        assert parse_line(nginx_line(time="")) is None
        assert parse_line(nginx_line(time="26/Nov/2026")) is None
        assert parse_line(nginx_line(status="abc")) is None
        assert parse_line(nginx_line(uri=123)) is None
        assert parse_line(b"\xff\xfe" + nginx_line().encode()) is None             # 解不了的字节按坏行处理
        assert parse_line(b"x" * (MAX_LINE_BYTES + 1)) is None                     # 超长行直接放弃

    def test_status_string_is_accepted(self):
        assert parse_line(nginx_line(status="404")).status_code == 404


@pytest.mark.parametrize(
    ("status", "expected"),
    [(200, "allow"), (302, "allow"), (404, "allow"), (401, "unauthorized"), (403, "forbidden"),
     (500, "error"), (502, "error"), (599, "error")],
)
def test_derive_result(status, expected):
    assert derive_result(status) == expected


# ------------------------------------------------------------------ 读取（真实临时文件）
def test_read_lines_stops_at_complete_lines(tmp_path):
    path = tmp_path / "a.log"
    first, second, third = b'{"a":1}\n', b'{"a":2}\n', b'{"a":3}\n'
    path.write_bytes(first + second + third + b'{"a":4')               # 末尾是没有换行符的半行
    with open(path, "rb") as handle:
        fd = handle.fileno()
        read = _read_lines(fd, 0, 10)
        assert [bytes(line) for line in read.lines] == [first[:-1], second[:-1], third[:-1]]   # 行内容不含换行符
        assert read.offset == len(first + second + third)               # 半行不计入位点
        assert read.more is False                                       # 后面只剩半行，不算"还有内容"

        limited = _read_lines(fd, 0, 2)
        assert len(limited.lines) == 2 and limited.more is True
        again = _read_lines(fd, limited.offset, 2)                      # 从位点继续
        assert [bytes(line) for line in again.lines] == [third[:-1]]


# ------------------------------------------------------------------ 定位
def make_checkpoint(ident: str, offset: int) -> Checkpoint:
    return Checkpoint(name="access_log", file_ident=ident, file_offset=offset)


def test_locate_first_run_starts_from_zero(tmp_path):
    path = write_log(tmp_path, [nginx_line()])
    source = _locate(path, make_checkpoint("", 0))
    assert (source.path, source.ident, source.offset) == (path, ident_of(path), 0)
    assert (source.switched, source.rotated) == (False, False)


def test_locate_resumes_from_checkpoint(tmp_path):
    path = write_log(tmp_path, [nginx_line(), nginx_line()])
    source = _locate(path, make_checkpoint(ident_of(path), 100))
    assert (source.offset, source.rotated) == (100, False)


def test_locate_restarts_after_truncation(tmp_path):
    path = write_log(tmp_path, [nginx_line()])
    source = _locate(path, make_checkpoint(ident_of(path), 10_000))    # 位点超出文件长度：文件被重建过
    assert (source.offset, source.rotated) == (0, True)


def test_locate_drains_rotated_file_first(tmp_path):
    path = write_log(tmp_path, [nginx_line(), nginx_line()])
    old_ident = ident_of(path)
    rotated = tmp_path / (LOG_NAME + ".1")
    os.rename(path, rotated)                                           # logrotate：旧文件改名、inode 不变
    write_log(tmp_path, [nginx_line()])                                # Nginx 随即写出的新文件
    source = _locate(path, make_checkpoint(old_ident, 50))
    assert source.path == str(rotated) and source.ident == old_ident
    assert (source.offset, source.switched, source.rotated) == (50, True, True)


def test_locate_when_rotated_file_is_gone(tmp_path):
    old_ident = "9:4711"                                               # 位点指向的文件既不在原位也找不到改名后的
    path = write_log(tmp_path, [nginx_line()])
    source = _locate(path, make_checkpoint(old_ident, 500))
    assert (source.path, source.offset, source.rotated) == (path, 0, True)


def test_locate_waits_for_the_new_file(tmp_path):
    source = _locate(str(tmp_path / LOG_NAME), make_checkpoint("9:4711", 500))
    assert source is None                                              # 轮转后新文件还没写出来：这一轮先不读


# ------------------------------------------------------------------ 入库（位点与批次同进退）
def test_first_batch_reads_the_whole_file_and_advances_checkpoint(tmp_path):
    path = write_log(tmp_path, [nginx_line(sid="77", code="5"), nginx_line(status=502, rt=0.2, app="OA", uri="/oa/")])
    # 只有 /data/ 前缀匹配到应用 1；/oa/ 没有规则，应用编码沿用日志里的 app 字段
    rules = matcher(match=lambda path: SimpleNamespace(application_id=1) if path.startswith("/data/") else None)
    rows, more, skipped, rotated = ship_batch(log_path=path, matcher=rules)
    assert (rows, more, skipped, rotated) == (2, False, 0, False)
    checkpoint = checkpoint_row()
    assert (checkpoint.file_ident, checkpoint.file_offset) == (ident_of(path), os.stat(path).st_size)
    stored = {row.app_code: row for row in AccessLog.objects.all()}
    assert set(stored) == {"DATA", "OA"}
    assert stored["OA"].status_code == 502 and stored["OA"].request_ms == 200 and stored["OA"].result == "error"
    assert stored["OA"].application_id is None
    assert stored["DATA"].session_id == 77 and stored["DATA"].code_id == 5


def test_next_batch_reads_only_new_lines(tmp_path):
    path = write_log(tmp_path, [nginx_line()])
    assert ship_batch(log_path=path, matcher=matcher())[0] == 1
    assert ship_batch(log_path=path, matcher=matcher()) == (0, False, 0, False)     # 没有新内容
    append_log(path, nginx_line(status=401, uri="/x/", sid=None) + "\n")
    rows, more, skipped, rotated = ship_batch(log_path=path, matcher=matcher())
    assert (rows, more, skipped, rotated) == (1, False, 0, False)
    assert AccessLog.objects.filter(result="unauthorized").count() == 1
    assert checkpoint_row().file_offset == os.stat(path).st_size


def test_batch_respects_the_line_limit(tmp_path, monkeypatch):
    from apps.audit.services import shipper

    monkeypatch.setattr(shipper, "BATCH_MAX_LINES", 3)
    path = write_log(tmp_path, [nginx_line(uri=f"/data/{index}") for index in range(5)])
    assert ship_batch(log_path=path, matcher=matcher())[:2] == (3, True)           # 一批最多 1000 行（这里缩到 3）
    assert ship_batch(log_path=path, matcher=matcher()) == (2, False, 0, False)
    assert AccessLog.objects.count() == 5
    assert checkpoint_row().file_offset == os.stat(path).st_size


def test_partial_trailing_line_waits_for_the_rest(tmp_path):
    path = write_log(tmp_path, [nginx_line()])
    append_log(path, '{"time":"2026-11-26T09:41:12+08:00","status":20')            # 半行：还没有换行符
    rows, more, skipped, rotated = ship_batch(log_path=path, matcher=matcher())
    assert (rows, more, skipped, rotated) == (1, False, 0, False)
    offset = checkpoint_row().file_offset
    assert offset == os.stat(path).st_size - len('{"time":"2026-11-26T09:41:12+08:00","status":20')
    append_log(path, '0,"rt":0.01,"uri":"/data/"}\n')                              # 半行补全
    rows, more, skipped, rotated = ship_batch(log_path=path, matcher=matcher())
    assert (rows, more, skipped, rotated) == (1, False, 0, False)
    assert AccessLog.objects.count() == 2
    assert checkpoint_row().file_offset == os.stat(path).st_size


def test_rotation_drains_old_file_then_switches(tmp_path):
    path = write_log(tmp_path, [nginx_line(uri="/data/1"), nginx_line(uri="/data/2")])
    checkpoint = checkpoint_row()
    advance_checkpoint(checkpoint, ident_of(path), len(nginx_line(uri="/data/1")) + 1)   # 假装上一轮只读了第一行
    rotated = tmp_path / (LOG_NAME + ".1")
    os.rename(path, rotated)
    live = write_log(tmp_path, [nginx_line(uri="/data/3")])

    rows, more, skipped, rotated_flag = ship_batch(log_path=path, matcher=matcher())
    assert (rows, more, rotated_flag) == (1, True, True)                            # 旧文件剩下的第二行
    checkpoint.refresh_from_db()
    assert checkpoint.file_ident == ident_of(str(rotated))                          # 位点还在旧文件上
    assert checkpoint.file_offset == os.stat(rotated).st_size

    rows, more, skipped, rotated_flag = ship_batch(log_path=path, matcher=matcher())
    assert (rows, more, skipped, rotated_flag) == (1, False, 0, True)               # 切到新文件，从 0 开始
    checkpoint.refresh_from_db()
    assert checkpoint.file_ident == ident_of(live) and checkpoint.file_offset == os.stat(live).st_size
    # 第一行在位点之前、从未入库（位点只前进不回退），入库的是第二、三行
    assert AccessLog.objects.count() == 2


def test_missing_log_file_is_quiet(tmp_path):
    rows, more, skipped, rotated = ship_batch(log_path=str(tmp_path / "none.json"), matcher=matcher())
    assert (rows, more, skipped, rotated) == (0, False, 0, False)


def test_unparseable_lines_are_skipped(tmp_path):
    path = write_log(tmp_path, [nginx_line(), "oops", "[1,2]", "", nginx_line(status=403, uri="/data/x")])
    rows, more, skipped, rotated = ship_batch(log_path=path, matcher=matcher())
    assert (rows, more, skipped, rotated) == (2, False, 3, False)                   # 空行也算跳过
    assert AccessLog.objects.count() == 2
    assert checkpoint_row().file_offset == os.stat(path).st_size                    # 位点不会停在坏行上


def test_ship_once_loops_until_drained(tmp_path, monkeypatch):
    from apps.audit.services import shipper

    monkeypatch.setattr(shipper, "BATCH_MAX_LINES", 3)
    path = write_log(tmp_path, [nginx_line(uri=f"/data/{index}") for index in range(8)])
    summary = ship_once(log_path=path, matcher=matcher())
    assert summary == {"shipped": 8, "skipped": 0, "batches": 3, "rotated": False}
    assert AccessLog.objects.count() == 8


# ------------------------------------------------------------------ 路径匹配（打桩的规则服务）
def test_matcher_caches_by_first_path_segment():
    calls = []

    def match(path: str):
        calls.append(path)
        return SimpleNamespace(application_id=1)

    m = matcher(match)
    assert m.resolve("/data/a?x=1") == 1
    assert m.resolve("/data/b") == 1
    assert m.resolve("/other/c") == 1
    assert len(calls) == 2                                                     # /data 只查一次；查询串不参与匹配


def test_matcher_failure_treats_as_unmatched():
    def boom(path: str):
        raise RuntimeError("rules unavailable")

    m = matcher(match=boom)
    assert m.resolve("/data/a") is None


def test_codes_for_fetches_missing_codes_once():
    calls = []

    def app_codes(ids):
        calls.append(set(ids))
        return {1: "DATA"}

    m = matcher(app_codes=app_codes)
    assert m.codes_for({1, 2}) == {1: "DATA"}                                       # 2 取不到：沿用日志里的 app 字段
    assert m.codes_for({1, 3}) == {1: "DATA"}
    assert calls == [{1, 2}, {3}]                                                   # 已缓存的 1 不会再查


def test_unmatched_rows_keep_the_log_app_code(tmp_path):
    path = write_log(tmp_path, [nginx_line(app="KEEP")])
    rows, _more, _skipped, _rotated = ship_batch(log_path=path, matcher=matcher(match=lambda path: None))
    assert rows == 1
    row = AccessLog.objects.get()
    assert row.application_id is None and row.app_code == "KEEP"


def test_checkpoint_row_is_created_once():
    first = get_checkpoint()
    second = get_checkpoint()
    assert first.pk == second.pk
    assert (first.file_ident, first.file_offset) == ("", 0)
