# uamp-server

UAMP 统一应用管理平台的后端：Django + DRF 的模块化单体，提供全部 HTTP API（管理员认证、门户、内部鉴权、管理接口）与 Celery 异步任务（健康检查、日志采集、数据清理）。
工程结构、配置约定与各模块职责见 `docs/backend-design.html`，接口清单见 `docs/api-reference.html`，数据库设计见 `docs/database-design.html`。

## 本地运行

需要 Python 3.12 与可访问的外部 MySQL、Redis（连接信息在 `.env` 中填写，见下）。

```sh
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements/dev.txt   # dev 含 PyMySQL，本地无需编译 mysqlclient

cp .env.example .env                  # 环境变量示例；manage.py 启动时自动读取本目录下的 .env
python manage.py migrate              # 建表（连外部 MySQL）
python manage.py createsuperuser      # 首个超级管理员
python manage.py init_data            # 内置角色、预置分组、系统参数（幂等）
python manage.py runserver            # 开发服务 http://127.0.0.1:8000
```

异步任务另开终端运行（定时调度见 `docs/backend-design.html` 的「Celery 队列与调度」）：

```sh
celery -A config worker -Q default,io -l INFO
celery -A config beat -l INFO
```

## 测试与检查

```sh
pytest                # pytest.ini 已指定 config.settings.dev；--reuse-db 复用测试库，结构变化后加 --create-db
ruff check .          # ruff.toml；迁移文件不检查
```

测试直接用开发环境的外部 MySQL（Django 自动建 `test_<库名>` 并在结束后删除），运行账号建不了库时，`MYSQL_USER` / `MYSQL_PASSWORD` 需指向有建库权限的账号。

## 部署

生产部署用 Docker Compose，编排、`.env` 与 Nginx 配置在 `src/deploy/`，步骤见 `docs/deploy.html`；本地开发如何连 Nginx Agent（TCP 走 `AGENT_BASE_URL`）见 `.env.example` 内注释。
