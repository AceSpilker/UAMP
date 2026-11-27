ARG NGINX_IMAGE=nginx:stable-alpine
FROM ${NGINX_IMAGE}
# 依赖源默认官方；网络受限的构建环境可用 --build-arg 指向镜像源（仅影响构建，不影响镜像内容）
ARG PIP_INDEX_URL=https://pypi.org/simple
ARG APK_MIRROR=dl-cdn.alpinelinux.org
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app
COPY requirements.txt .
RUN sed -i "s|dl-cdn.alpinelinux.org|${APK_MIRROR}|g" /etc/apk/repositories \
    && apk add --no-cache python3 py3-pip \
    && pip3 install --no-cache-dir --break-system-packages -i ${PIP_INDEX_URL} -r requirements.txt \
    && rm -rf /root/.cache
COPY app/ app/
CMD ["python3", "-m", "app"]
