"""图标探测定时任务的测试（APP-006AA 每日重探测、APP-006CI 图标探测开关/失败计数/系统身份日志）。

probe_app_icon 用 monkeypatch 替换（tasks 模块里导入的名字），返回可控结果，不做任何真实网络请求；
操作日志直接查库断言。
"""
import pytest

from apps.application.tasks import probe_app_icon_task, probe_app_icons
from apps.audit.models import OperationLog

pytestmark = pytest.mark.django_db

OK = {"status": "ok", "error": None}
UNCHANGED = {"status": "unchanged", "error": None}
UNREACHABLE = {"status": "unreachable", "error": "连接被拒绝"}


class ProbeStub:
    """probe_app_icon 替身：记录被探测的应用，按 preset 返回（缺省 OK）。"""

    def __init__(self):
        self.calls: list = []
        self.results: dict[int, object] = {}

    def __call__(self, app):
        self.calls.append(app)
        preset = self.results.get(app.pk, OK)
        if isinstance(preset, Exception):
            raise preset
        return preset


@pytest.fixture
def stub(monkeypatch) -> ProbeStub:
    import apps.application.tasks as tasks_module

    fake = ProbeStub()
    monkeypatch.setattr(tasks_module, "probe_app_icon", fake)
    monkeypatch.setattr(tasks_module, "get_config", lambda *_a, **_k: True)   # 每日探测总开关默认打开
    return fake


def make_candidates(make_app):
    """四类应用：只有 auto 来源 + 自动刷新 + 启用的才参与每日探测。"""
    hit = make_app(code="PROBE_HIT", name="参与探测", icon_source="auto", icon_auto_refresh=True, is_active=True)
    manual = make_app(code="PROBE_MANUAL", name="手动图标", icon_source="manual", icon_auto_refresh=True)
    no_refresh = make_app(code="PROBE_NOREFRESH", name="关闭自动更新", icon_source="auto", icon_auto_refresh=False)
    inactive = make_app(code="PROBE_OFF", name="已停用", icon_source="auto", icon_auto_refresh=True, is_active=False)
    return hit, manual, no_refresh, inactive


class TestProbeAppIcons:
    def test_只探测自动来源且开启自动刷新的启用应用(self, make_app, stub):
        (hit, _manual, _no_refresh, _inactive) = make_candidates(make_app)
        stats = probe_app_icons()

        assert [app.pk for app in stub.calls] == [hit.pk]              # 手动图标 / 关闭自动更新 / 已停用都被过滤
        assert stats == {"skipped": 0, "checked": 1, "changed": 1, "failed": 0}

    def test_总开关关闭时整体跳过(self, make_app, monkeypatch):
        make_candidates(make_app)
        import apps.application.tasks as tasks_module

        def fail_if_called(_app):
            raise AssertionError("总开关关闭时不应探测任何应用")

        monkeypatch.setattr(tasks_module, "probe_app_icon", fail_if_called)
        monkeypatch.setattr(tasks_module, "get_config", lambda *_a, **_k: False)
        assert probe_app_icons() == {"skipped": 1, "checked": 0, "changed": 0, "failed": 0}

    def test_单个应用异常不影响其他应用(self, make_app, stub):
        first, _manual, _no_refresh, _inactive = make_candidates(make_app)
        stub.results[first.pk] = RuntimeError("探测炸了")
        stats = probe_app_icons()

        assert stats == {"skipped": 0, "checked": 0, "changed": 0, "failed": 1}

    def test_不可达计为失败(self, make_app, stub):
        hit, *_rest = make_candidates(make_app)
        stub.results[hit.pk] = UNREACHABLE
        assert probe_app_icons() == {"skipped": 0, "checked": 1, "changed": 0, "failed": 1}

    def test_状态没变不写操作日志(self, make_app, stub):
        hit, *_rest = make_candidates(make_app)
        stub.results[hit.pk] = UNCHANGED
        stats = probe_app_icons()

        assert stats["changed"] == 0
        assert not OperationLog.objects.filter(action="app.icon.probe").exists()

    def test_图标变化以系统身份写操作日志(self, make_app, stub):
        hit, *_rest = make_candidates(make_app)
        stub.results[hit.pk] = OK
        stats = probe_app_icons()

        assert stats["changed"] == 1
        row = OperationLog.objects.get(action="app.icon.probe")
        assert row.username == "system"
        assert row.admin_id is None                                    # 操作人是"系统"：没有管理员 id
        assert row.module == "app" and str(hit.pk) == str(row.target_id)
        assert "每日探测" in row.description


class TestProbeAppIconTask:
    def test_应用不存在返回None(self, db):
        assert probe_app_icon_task(99999999) is None

    def test_应用存在返回探测结果(self, make_app, monkeypatch):
        import apps.application.tasks as tasks_module

        app = make_app(code="PROBE_ONE", name="单个探测")
        seen = {}

        def fake(target):
            seen["app"] = target
            return OK

        monkeypatch.setattr(tasks_module, "probe_app_icon", fake)
        assert probe_app_icon_task(app.pk) == OK
        assert seen["app"].pk == app.pk
