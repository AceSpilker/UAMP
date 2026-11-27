#!/usr/bin/env python3
"""生成平台密钥：每行一个 secrets.token_urlsafe(48)（64 个字符，URL 安全）。

用于 SECRET_KEY、AUTH_CODE_PEPPER、AGENT_TOKEN，三项各自独立生成：

    python3 scripts/gen_secret.py              # 生成 1 个
    python3 scripts/gen_secret.py --count 3    # 生成 3 个

除了密钥本身不输出任何别的内容，方便在脚本里直接取值。
"""
from __future__ import annotations

import argparse
import secrets

LENGTH = 48                                  # 48 字节随机数 → 64 个字符


def generate(count: int = 1) -> list[str]:
    return [secrets.token_urlsafe(LENGTH) for _ in range(count)]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="生成平台密钥（每行一个）")
    parser.add_argument("--count", "-n", type=int, default=1, help="生成几个，默认 1")
    options = parser.parse_args(argv)
    if options.count < 1:
        parser.error("--count 必须是正整数")          # 退出码 2
    for value in generate(options.count):
        print(value)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
