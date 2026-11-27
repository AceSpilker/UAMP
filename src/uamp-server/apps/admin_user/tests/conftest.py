"""管理员测试的本地夹具。"""

import pytest


@pytest.fixture(autouse=True)
def _pin_config_to_defaults(monkeypatch):
    """开发服务器与测试共用 NAS Redis：uamp:config 可能被它用开发库的数据回填。登录锁定阈值等
    参数在测试期间统一钉在目录默认值上（需要改参数的用例自行 mock 服务层的 get_config）。"""

    from apps.system.services import config as system_config

    monkeypatch.setattr(system_config, "get_configs", lambda: dict(system_config.DEFAULTS))
    yield
