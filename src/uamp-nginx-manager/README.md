# uamp-nginx-manager（UAMP Nginx Agent）

UAMP 统一应用管理平台的 Nginx Agent：部署在 Nginx 旁的受控执行组件。只接受 9 个白名单操作，
只接收配置内容而不接收文件路径；发布前先在暂存目录做 `nginx -t`，原子替换后向 master 发 SIGHUP
并验证，失败自动回滚。不执行 shell，不读数据库，不接入任何网络。

- 设计、接口与失败处理：`docs/nginx-agent.html`；配置片段形态与目标白名单：`docs/nginx-config.html`
- 请求 / 响应字段：`docs/nginx-agent.html` 的「接口定义」一节（原 `uamp-contract.md` 设计契约已并入文档中心）

## 构建与运行

```sh
# 基础镜像必须与 nginx 服务相同（NGINX_IMAGE），nginx -t 校验的才是真正运行的版本与模块集合
docker build --build-arg NGINX_IMAGE=nginx:stable-alpine -t uamp-nginx-manager:1.1.0 .
# 容器内入口：只监听 Unix socket，不打开任何 TCP 端口
python3 -m app
```

服务定义（挂载、只读根文件系统、tmpfs、能力、`pid: service:nginx`、`network_mode: none`）见
`docs/deploy.html` 的 `nginx-manager` 一节。

## 单元测试

```sh
pip install -r requirements-dev.txt
python -m pytest
```

测试不依赖真实的 nginx、root 或 Docker：nginx 的调用、进程信息与文件系统都用临时目录和替身代替。

## 配置项

全部来自环境变量，导入时校验，任何一项不合法都拒绝启动。完整说明见 `docs/nginx-agent.html`「配置项」。

| 环境变量 | 默认值 | 说明 |
| --- | --- | --- |
| `UAMP_AGENT_TOKEN` | 必填 | 与 Django 共享的令牌，至少 32 字节随机值 |
| `UAMP_AGENT_SOCKET` | `/run/uamp-agent/agent.sock` | 监听的 Unix socket |
| `UAMP_AGENT_SOCKET_GID` | 空 | socket 文件的属组（配合 0660 限定可连接的进程） |
| `UAMP_NGINX_BIN` | `/usr/sbin/nginx` | nginx 可执行文件（只用于 `nginx -v` 与 `nginx -t -c`） |
| `UAMP_NGINX_ETC` | `/etc/nginx` | 配置树根目录，暂存校验时整体复制 |
| `UAMP_FRAGMENT_PATH` | `/etc/nginx/uamp/uamp.conf` | 配置片段的线上路径（须位于 `UAMP_NGINX_ETC` 内） |
| `UAMP_NGINX_PID_FILE` | `/run/uamp/nginx.pid` | master 进程 pid 文件 |
| `UAMP_NGINX_ERROR_LOG` | `/var/log/uamp/error.log` | 错误日志，重载后验证时扫描 |
| `UAMP_STATE_DIR` | `/var/lib/uamp-nginx-manager` | 历史备份、暂存目录、审计日志、锁文件 |
| `UAMP_UPSTREAM_ALLOWLIST` | 私有地址段与回环地址 | IP 形式代理目标的硬边界（设为空串 = 不允许任何 IP 目标） |
| `UAMP_UPSTREAM_DOMAIN_ALLOWLIST` | 空 | 允许作为代理目标的域名后缀，逗号分隔；空 = 不允许域名目标 |
| `UAMP_MAX_CONTENT_BYTES` | `1048576` | 请求体与配置内容的大小上限 |
| `UAMP_HISTORY_KEEP` | `50` | 本机保留的历史文件个数（`.conf` 与 `.json` 都计入） |
| `TZ` | `Asia/Shanghai` | 容器时区（由编排文件传入），审计与状态里的时间按它显示 |
