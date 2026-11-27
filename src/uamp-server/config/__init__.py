"""Django 工程包。导入 Celery 应用，使 @shared_task 与 config.celery:app 成为同一个实例。"""
from .celery import app as celery_app

__all__ = ("celery_app",)
