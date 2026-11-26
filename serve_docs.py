#!/usr/bin/env python3
"""文档中心开发服务器：静态服务 + no-cache 响应头。

用法：python3 serve_docs.py [端口]（默认 8931）
固定服务脚本旁边的 docs/ 目录，在哪个目录下执行都可以。
文档迭代频繁，no-cache 让浏览器每次回源校验（未修改返回 304，很快），
彻底避免"文件已改、页面还是旧的"的缓存问题。
"""
import sys
from functools import partial
from pathlib import Path
from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler

DOCS_DIR = Path(__file__).resolve().parent / "docs"


class NoCacheHandler(SimpleHTTPRequestHandler):
    def end_headers(self):
        self.send_header("Cache-Control", "no-cache, must-revalidate")
        super().end_headers()

    def log_message(self, fmt, *args):  # 安静模式，只记错误
        if self.command not in ("GET", "HEAD"):
            super().log_message(fmt, *args)


if __name__ == "__main__":
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 8931
    handler = partial(NoCacheHandler, directory=str(DOCS_DIR))
    server = ThreadingHTTPServer(("127.0.0.1", port), handler)
    print(f"docs server on http://127.0.0.1:{port} (no-cache, {DOCS_DIR})")
    server.serve_forever()
