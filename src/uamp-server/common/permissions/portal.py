"""门户的授权会话认证类。

会话的加载、续期、吊销都在 apps.permission（授权会话的归属模块）。公共层不依赖业务 app，
所以这里只做转发：业务代码按文档里的路径 import，实际实现见 apps.permission.authentication。
"""
from typing import Any


def __getattr__(name: str) -> Any:
    if name in ("PortalSessionAuthentication", "HasPortalSession", "AllowAnyWithSession"):
        from apps.permission import authentication

        return getattr(authentication, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


# 以下三个名字由模块级 __getattr__ 懒加载提供：PortalSessionAuthentication / HasPortalSession / AllowAnyWithSession
