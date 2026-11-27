# file: uamp-server/Dockerfile
# 基础镜像可经 --build-arg PYTHON_IMAGE 覆盖（离线/内网构建时指向本地 registry）
ARG PYTHON_IMAGE=python:3.12-slim
# ---------- 第一阶段：编译依赖，产出 wheel ----------
FROM ${PYTHON_IMAGE} AS builder
# 依赖源默认官方；网络受限的构建环境可用 --build-arg 指向镜像源（仅影响构建，不影响镜像内容）
ARG PIP_INDEX_URL=https://pypi.org/simple
ARG APT_MIRROR=deb.debian.org
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /wheels
RUN sed -i "s|deb.debian.org|${APT_MIRROR}|g" /etc/apt/sources.list.d/debian.sources \
    && apt-get update \
    && apt-get install -y --no-install-recommends build-essential default-libmysqlclient-dev pkg-config \
    && rm -rf /var/lib/apt/lists/*
COPY requirements/ requirements/
RUN pip wheel --wheel-dir /wheels -i ${PIP_INDEX_URL} -r requirements/prod.txt

# ---------- 第二阶段：运行镜像 ----------
FROM ${PYTHON_IMAGE}
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 \
    DJANGO_SETTINGS_MODULE=config.settings.prod
ARG APT_MIRROR=deb.debian.org
RUN sed -i "s|deb.debian.org|${APT_MIRROR}|g" /etc/apt/sources.list.d/debian.sources \
    && apt-get update \
    && apt-get install -y --no-install-recommends default-mysql-client \
    && rm -rf /var/lib/apt/lists/* \
    && groupadd --gid 1000 uamp \
    && useradd --uid 1000 --gid 1000 --home-dir /app --shell /usr/sbin/nologin uamp
WORKDIR /app
COPY --from=builder /wheels /wheels
COPY requirements/ requirements/
RUN pip install --no-index --find-links=/wheels -r requirements/prod.txt && rm -rf /wheels
COPY . .
RUN chown -R uamp:uamp /app
USER uamp
EXPOSE 8000
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "3", \
     "--timeout", "60", "--graceful-timeout", "30", "--access-logfile", "-", "--error-logfile", "-"]