"""`python -m app`：启动 Nginx Agent，只监听 Unix socket。"""

from .main import serve

if __name__ == "__main__":
    serve()
