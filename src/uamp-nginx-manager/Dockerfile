ARG NGINX_IMAGE=nginx:stable-alpine
FROM ${NGINX_IMAGE}
# PIP_INDEX_URL 默认官方源；网络受限的构建环境可用 --build-arg 指向镜像源，不影响镜像内容
ARG PIP_INDEX_URL=https://pypi.org/simple
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN apk add --no-cache python3 py3-pip \
    && pip3 install --no-cache-dir --break-system-packages -i ${PIP_INDEX_URL} -r requirements.txt \
    && rm -rf /root/.cache
COPY app/ app/
CMD ["python3", "-m", "app"]
