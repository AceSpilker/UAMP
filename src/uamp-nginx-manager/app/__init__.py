"""UAMP Nginx Agent（工程名 uamp-nginx-manager）。

部署在 Nginx 旁的受控执行组件：只接受白名单内的 9 个操作，只接收配置内容而不接收文件路径，
发布前先在暂存目录校验，失败自动回滚。入口是 `python -m app`（见 main.serve），只监听 Unix socket。

这里不放任何会在导入时读取环境变量或触碰文件系统的代码：settings 只在被导入时才校验配置。
"""

AGENT_VERSION = "1.1.0"
