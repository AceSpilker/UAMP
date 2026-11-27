"""数据库路由：平台的库里只建自己的 16 张表。

Django 自带的 auth_group、auth_permission、django_content_type、django_session 平台不使用
（管理员模型扩展自 AbstractUser，但不用它的分组与权限明细表；后台会话保存在 Redis）。
MIGRATION_MODULES 已把它们排除在迁移之外，这里再拦住迁移后的自动建表与 --run-syncdb。
"""


class UampRouter:
    EXCLUDED_APPS = {"auth", "contenttypes", "sessions"}

    def allow_migrate(self, db, app_label, model_name=None, **hints):
        return app_label not in self.EXCLUDED_APPS
