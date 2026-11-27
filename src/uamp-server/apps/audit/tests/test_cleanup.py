"""数据清理的测试：SQL 只 UPDATE 且条件纯时间、分批循环、Redis 游标、编排，以及 audit 的按月打标记。

全部用假游标（只记录 SQL 字符串与参数，不执行）和假的 Redis，不连数据库实例执行任何清理语句；
分区相关的清单也用打桩的 list_partitions。位点行（Checkpoint）用测试库。
"""
from __future__ import annotations

import contextlib
import re
from datetime import date, datetime, timedelta
from types import SimpleNamespace

import pytest

import apps.audit.services.cleanup as marking
import apps.system.services.cleanup as engine
from apps.audit.models import Checkpoint
from apps.system.services.partitions import month_ranges
from common.utils.time import format_dt

pytestmark = pytest.mark.django_db

NOW = datetime(2026, 11, 27, 3, 20, 0)
CUTOFF = datetime(2026, 8, 29, 3, 20, 0)          # NOW − 90 天
EPOCH_D = datetime(2000, 1, 1)
CURSOR_KEY = engine.CURSOR_KEY.format(name="operation_log")


class FakeCursor:
    """只记录、不执行：SELECT 按预先给出的顺序返回，UPDATE 返回预先给出的影响行数。"""

    def __init__(self, fetches=(), rowcounts=()):
        self._fetches = list(fetches)
        self._rowcounts = list(rowcounts)
        self.executed: list[tuple[str, tuple]] = []
        self._current = None
        self.rowcount = 0

    def execute(self, sql, params=None):
        text = " ".join(str(sql).split())
        self.executed.append((text, tuple(params) if params is not None else ()))
        if text.upper().startswith("SELECT"):
            self._current = self._fetches.pop(0) if self._fetches else None
        else:
            self.rowcount = self._rowcounts.pop(0) if self._rowcounts else 0

    def fetchone(self):
        value, self._current = self._current, None
        return value


class FakeConnection:
    @contextlib.contextmanager
    def cursor(self):
        yield self._cursor

    def __init__(self, cursor=None):
        self._cursor = cursor or FakeCursor()


@pytest.fixture
def cursor_store(monkeypatch) -> SimpleNamespace:
    """清理引擎的 Redis 替身：游标存在字典里，TTL 记下来供断言。"""
    store: dict = {}
    ttls: dict = {}
    monkeypatch.setattr(engine.cache, "get", lambda key, default=None, **kwargs: store.get(key, default))

    def fake_set(key, value, ttl, **kwargs):
        store[key] = value
        ttls[key] = ttl
        return True

    monkeypatch.setattr(engine.cache, "set", fake_set)
    return SimpleNamespace(store=store, ttls=ttls)


# ------------------------------------------------------------------ SQL 形状（只看字符串，不执行）
def test_statements_only_update_and_bound_the_time_window():
    for spec in (
        engine.USAGE_SPEC, engine.SESSION_SPEC, engine.OPERATION_LOG_SPEC,
        engine.HEALTHY_SPEC, engine.UNHEALTHY_SPEC, engine.HISTORY_SPEC,
    ):
        mark = engine._mark_sql(spec)
        assert mark.startswith(f"UPDATE {spec.table} SET is_deleted = 1, updated_by = 0, updated_at = %s ")
        assert "id BETWEEN %s AND %s" in mark                     # 每批按主键范围圈定
        joined = " ".join([engine._select_range_sql(spec), engine._probe_sql(spec), engine._next_sql(spec), mark])
        # is_deleted 是列名，不算出现 DELETE：用单词边界匹配
        assert not re.search(r"\b(DELETE|TRUNCATE|DROP)\b", joined.upper())          # 平台里没有物理删除
        for sql in (engine._select_range_sql(spec), engine._probe_sql(spec)):
            assert "NOW()" not in sql.upper()                     # 时间一律用参数传入，不用 NOW()


def test_time_conditions_are_pure_time_predicates():
    """标记条件只由时间列决定：游标丢了也只是慢一次，不会漏掉迟到的行。"""
    probe = engine._probe_sql(engine.OPERATION_LOG_SPEC)
    assert probe == (
        "SELECT id FROM operation_log WHERE id >= %s AND is_deleted = 0 "
        "AND created_at >= %s AND created_at < %s ORDER BY id LIMIT 1"
    )
    session = engine._next_sql(engine.SESSION_SPEC)
    assert "COALESCE(ended_at, expires_at)" in session
    assert "status IN ('ended', 'revoked', 'expired')" in session
    assert "status = 'healthy'" in engine._probe_sql(engine.HEALTHY_SPEC)
    assert "status = 'unhealthy'" in engine._probe_sql(engine.UNHEALTHY_SPEC)
    assert "is_current = 0" in engine._next_sql(engine.HISTORY_SPEC)


# ------------------------------------------------------------------ 小表：按主键区间分批
def test_mark_in_range_batches_by_primary_key():
    cur = FakeCursor(fetches=[(1, 12001)], rowcounts=[5000, 5000, 2001])
    sleeps: list[float] = []
    marked = engine.mark_in_range(
        FakeConnection(cur), engine.OPERATION_LOG_SPEC, lower=EPOCH_D, cutoff=CUTOFF, now=NOW, sleep=sleeps.append,
    )
    assert marked == 12001
    assert len(cur.executed) == 4                                            # 一次圈区间 + 三批 UPDATE
    select_params = cur.executed[0][1]
    assert select_params == (EPOCH_D, CUTOFF)
    updates = cur.executed[1:]
    assert all(sql.startswith("UPDATE operation_log SET is_deleted = 1") for sql, _params in updates)
    assert [params[3:] for _sql, params in updates] == [(1, 5000), (5001, 10000), (10001, 12001)]
    assert all(params[:3] == (NOW, EPOCH_D, CUTOFF) for _sql, params in updates)   # updated_at 取任务传入的时间
    assert sleeps == [engine.BATCH_PAUSE, engine.BATCH_PAUSE]                # 最后一批之后不再等待


def test_mark_in_range_without_rows_runs_one_select():
    cur = FakeCursor(fetches=[(None, None)])
    marked = engine.mark_in_range(FakeConnection(cur), engine.OPERATION_LOG_SPEC, lower=EPOCH_D, cutoff=CUTOFF, now=NOW)
    assert (marked, len(cur.executed)) == (0, 1)


# ------------------------------------------------------------------ 大表：Redis 游标续走
def test_cursor_key_has_the_uamp_prefix_and_a_ttl(cursor_store):
    cur = FakeCursor(fetches=[None, None])
    engine.mark_with_cursor(FakeConnection(cur), engine.OPERATION_LOG_SPEC, cutoff=CUTOFF, now=NOW, lower=EPOCH_D)
    assert CURSOR_KEY in cursor_store.store and CURSOR_KEY.startswith("uamp:cleanup:cursor:")
    assert cursor_store.ttls[CURSOR_KEY] == engine.CURSOR_TTL                # 180 天：很久不跑才过期
    assert cursor_store.store[CURSOR_KEY] == [format_dt(CUTOFF), 0]


def test_cursor_resumes_and_steps_back_a_little(cursor_store):
    cur = FakeCursor(fetches=[(150,), None, (2000,)], rowcounts=[1000])
    sleeps: list[float] = []
    marked = engine.mark_with_cursor(
        FakeConnection(cur), engine.OPERATION_LOG_SPEC, cutoff=CUTOFF, now=NOW, lower=EPOCH_D, sleep=sleeps.append,
    )
    assert marked == 1000
    # 每批按 BATCH_SIZE 圈主键范围（这里实际只有 1000 行，rowcount 由假游标给出）
    assert cur.executed[1][1] == (NOW, EPOCH_D, CUTOFF, 150, 150 + engine.BATCH_SIZE - 1)
    assert sleeps == [engine.BATCH_PAUSE]
    # 下一轮的起点取"本轮区间之后的第一条"再往回退 1000 个 id：容许极小范围内后写入、时间更早的记录
    assert cursor_store.store[CURSOR_KEY] == [format_dt(CUTOFF), 1000]


def test_cursor_continues_from_the_stored_position(cursor_store):
    previous_through = CUTOFF - timedelta(days=1)
    cursor_store.store[CURSOR_KEY] = [format_dt(previous_through), 100]
    cur = FakeCursor(fetches=[None, None])
    engine.mark_with_cursor(FakeConnection(cur), engine.OPERATION_LOG_SPEC, cutoff=CUTOFF, now=NOW, lower=EPOCH_D)
    start = previous_through - engine.CURSOR_TIME_MARGIN
    assert cur.executed[0][1] == (100, start, CUTOFF)                        # 只处理新过期的区间


def test_nothing_to_do_when_the_retention_window_has_not_moved(cursor_store):
    cursor_store.store[CURSOR_KEY] = [format_dt(CUTOFF), 500]
    cur = FakeCursor()
    marked = engine.mark_with_cursor(
        FakeConnection(cur), engine.OPERATION_LOG_SPEC, cutoff=CUTOFF - timedelta(days=1), now=NOW,
    )
    assert marked == 0 and cur.executed == []                                # 保留期调大或当天重跑：直接跳过
    assert CURSOR_KEY in cursor_store.store                                  # 游标保持不变


def test_full_walk_ignores_the_cursor(cursor_store):
    cursor_store.store[CURSOR_KEY] = [format_dt(CUTOFF - timedelta(days=1)), 500]
    cur = FakeCursor(fetches=[None, None])
    engine.mark_with_cursor(
        FakeConnection(cur), engine.OPERATION_LOG_SPEC, cutoff=CUTOFF, now=NOW, lower=EPOCH_D, full=True,
    )
    assert cur.executed[0][1] == (0, EPOCH_D, CUTOFF)                        # 每月 1 日：从头全量走一遍


@pytest.mark.parametrize("raw", ["junk", [format_dt(CUTOFF)], [format_dt(CUTOFF), "abc"], None])
def test_corrupt_cursor_means_full_walk(cursor_store, raw):
    if raw is not None:
        cursor_store.store[CURSOR_KEY] = raw
    cur = FakeCursor(fetches=[None, None])
    engine.mark_with_cursor(FakeConnection(cur), engine.OPERATION_LOG_SPEC, cutoff=CUTOFF, now=NOW, lower=EPOCH_D)
    assert cur.executed[0][1] == (0, EPOCH_D, CUTOFF)                        # 游标损坏/缺失：从头走，结果一致


def test_month_windows_keep_each_statement_inside_one_partition(cursor_store):
    lower, cutoff = datetime(2026, 10, 15), datetime(2026, 12, 15)
    cur = FakeCursor(fetches=[None, None, None, None])
    engine.mark_with_cursor(
        FakeConnection(cur), engine.OPERATION_LOG_SPEC, cutoff=cutoff, now=NOW, lower=lower,
        windows=month_ranges,
    )
    probes = [params for _sql, params in cur.executed[:3]]
    assert probes == [
        (0, lower, datetime(2026, 11, 1)),
        (0, datetime(2026, 11, 1), datetime(2026, 12, 1)),
        (0, datetime(2026, 12, 1), cutoff),
    ]                                                                        # 日期字面量都落在同一自然月内


# ------------------------------------------------------------------ 编排：system.cleanup_data 的六类数据
def patch_marks(monkeypatch) -> dict:
    calls: dict = {}

    def fake_in_range(conn, spec, *, lower, cutoff, now, sleep):
        calls[spec.name] = cutoff
        return 1

    def fake_with_cursor(conn, spec, *, cutoff, now, lower=engine.EPOCH, windows=None, full=False, sleep=None):
        calls[spec.name] = (cutoff, full)
        return 2

    monkeypatch.setattr(engine, "mark_in_range", fake_in_range)
    monkeypatch.setattr(engine, "mark_with_cursor", fake_with_cursor)
    monkeypatch.setattr(engine, "get_config", lambda key, default=None: default)
    monkeypatch.setattr(engine, "connection", FakeConnection(FakeCursor(fetches=[None])))
    return calls


def test_cleanup_all_marks_every_rule_with_its_retention(monkeypatch):
    calls = patch_marks(monkeypatch)
    result = engine.cleanup_all(now=NOW, sleep=lambda seconds: None)
    assert set(result) == {
        "auth_code_usage", "auth_session", "operation_log", "app_health_check_healthy",
        "app_health_check_unhealthy", "nginx_config_history",
    }
    assert result == {
        "auth_code_usage": 1, "auth_session": 1, "operation_log": 1,
        "app_health_check_healthy": 2, "app_health_check_unhealthy": 2, "nginx_config_history": 0,
    }
    assert calls["auth_code_usage"] == NOW - timedelta(days=180)
    assert calls["auth_session"] == NOW - timedelta(days=90)
    assert calls["operation_log"] == NOW - timedelta(days=365)
    healthy_cutoff, full = calls["app_health_check_healthy"]
    assert healthy_cutoff == NOW - timedelta(days=7) and full is False
    assert calls["app_health_check_unhealthy"][0] == NOW - timedelta(days=180)


def test_cleanup_all_full_walk_on_the_first_of_the_month(monkeypatch):
    calls = patch_marks(monkeypatch)
    engine.cleanup_all(now=datetime(2026, 12, 1, 3, 0, 0))
    assert calls["app_health_check_healthy"][1] is True                      # 每月 1 日全量复核


def test_cleanup_all_keeps_only_the_newest_config_versions(monkeypatch):
    patch_marks(monkeypatch)
    cur = FakeCursor(fetches=[(1234,), (1, 1234)], rowcounts=[3])
    monkeypatch.setattr(engine, "connection", FakeConnection(cur))
    result = engine.cleanup_all(now=NOW)
    assert result["nginx_config_history"] == 3
    sql, params = cur.executed[0]
    assert sql == (
        "SELECT version_no FROM nginx_config_history WHERE is_deleted = 0 "
        "ORDER BY version_no DESC LIMIT 1 OFFSET %s"
    )
    assert params == (engine.CONFIG_HISTORY_KEEP - 1,)                       # 保留最近 200 个版本
    assert cur.executed[1][0].startswith("SELECT MIN(id), MAX(id) FROM nginx_config_history")
    assert cur.executed[2][0].startswith("UPDATE nginx_config_history SET is_deleted = 1")   # 圈出区间后打标记


# ------------------------------------------------------------------ audit.mark_access_log：按月分区打标记
def test_mark_access_log_uses_the_earliest_bound_and_month_windows(db, monkeypatch):
    Checkpoint.objects.create(name="access_log", file_ident="9:1", file_offset=10)
    Checkpoint.objects.filter(name="access_log").update(created_at=datetime(2026, 8, 5, 12, 0, 0))
    monkeypatch.setattr(marking, "list_partitions", lambda using=None: [
        {"name": "p202609", "upper_bound": date(2026, 9, 1), "tail": False, "rows": 0},
        {"name": "pmax", "upper_bound": None, "tail": True, "rows": 0},
    ])
    monkeypatch.setattr(marking, "get_config", lambda key, default=None: default)
    captured: dict = {}

    def fake_mark(conn, spec, *, cutoff, now, lower, windows, full):
        captured.update(spec=spec, cutoff=cutoff, now=now, lower=lower, windows=windows, full=full)
        return 42

    monkeypatch.setattr(marking, "mark_with_cursor", fake_mark)
    result = marking.mark_access_log(now=NOW)
    assert result == {"cutoff": "2026-08-29 03:20:00", "marked": 42, "full": False}
    assert captured["spec"] is marking.ACCESS_LOG_SPEC
    assert captured["cutoff"] == NOW - timedelta(days=90)                    # log.access_retention_days 默认 90 天
    assert captured["lower"] == datetime(2026, 8, 1)                         # 最早分区/位点行的月份，取整到月初
    assert captured["windows"] is month_ranges                               # 按自然月切，语句里做分区裁剪
    assert captured["full"] is False                                         # 27 日不是 1 日：增量


def test_mark_access_log_full_walk_on_the_first_of_the_month(db, monkeypatch):
    monkeypatch.setattr(marking, "list_partitions", lambda using=None: [])
    monkeypatch.setattr(marking, "get_config", lambda key, default=None: default)
    captured: dict = {}

    def fake_mark(conn, spec, *, cutoff, now, lower, windows, full):
        captured["full"] = full
        return 0

    monkeypatch.setattr(marking, "mark_with_cursor", fake_mark)
    marking.mark_access_log(now=datetime(2026, 12, 1, 3, 20, 0))
    assert captured["full"] is True


def test_mark_access_log_follows_the_retention_config(db, monkeypatch):
    monkeypatch.setattr(marking, "list_partitions", lambda using=None: [])

    def fake_config(key, default=None):
        return 7 if key == "log.access_retention_days" else default

    monkeypatch.setattr(marking, "get_config", fake_config)
    captured: dict = {}

    def fake_mark(conn, spec, *, cutoff, now, lower, windows, full):
        captured["cutoff"] = cutoff
        return 0

    monkeypatch.setattr(marking, "mark_with_cursor", fake_mark)
    marking.mark_access_log(now=NOW)
    assert captured["cutoff"] == NOW - timedelta(days=7)


def test_earliest_start_falls_back_to_the_cutoff_month(db, monkeypatch):
    monkeypatch.setattr(marking, "list_partitions", lambda using=None: [])
    # "取月初"只把日期取整，保留时间部分——作为扫描下界足够早即可
    assert marking.earliest_start(NOW) == datetime(2026, 11, 1, 3, 20)       # 没有任何历史：当月月初

    Checkpoint.objects.create(name="access_log", file_ident="", file_offset=0)
    Checkpoint.objects.filter(name="access_log").update(created_at=datetime(2026, 9, 10, 8, 0, 0))
    assert marking.earliest_start(NOW) == datetime(2026, 9, 1, 8, 0)         # 位点创建月份 − 4 天再取月初

    monkeypatch.setattr(marking, "list_partitions", lambda using=None: [
        {"name": "p202606", "upper_bound": date(2026, 6, 1), "tail": False, "rows": 0},
        {"name": "pmax", "upper_bound": None, "tail": True, "rows": 0},
    ])
    assert marking.earliest_start(NOW) == datetime(2026, 5, 1)               # 最早的月份分区下界（该分支取整到零点）
