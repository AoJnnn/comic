# -*- coding: utf-8 -*-
"""本地预览：把 comic/site 起在 http://127.0.0.1:8766

用法
----
python do.py            预览（需要先跑过 pack-comics.py）
python do.py --port 9000
"""

from __future__ import annotations

import argparse
import functools
import http.server
import os
import socketserver

HERE = os.path.dirname(os.path.abspath(__file__))
SITE = os.path.join(HERE, "site")


class Handler(http.server.SimpleHTTPRequestHandler):
    extensions_map = {
        **http.server.SimpleHTTPRequestHandler.extensions_map,
        ".webp": "image/webp",
        ".pack": "application/octet-stream",
        ".txt": "text/plain; charset=utf-8",
        ".js": "text/javascript; charset=utf-8",
        ".css": "text/css; charset=utf-8",
    }

    def log_message(self, fmt, *args):  # 安静一点
        pass


class Server(socketserver.ThreadingTCPServer):
    allow_reuse_address = True


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8766)
    args = ap.parse_args()

    if not os.path.isdir(SITE):
        print("还没有 site 目录，先运行 python generate-site.py")
        return 1

    handler = functools.partial(Handler, directory=SITE)
    with Server(("127.0.0.1", args.port), handler) as httpd:
        print(f"预览：http://127.0.0.1:{args.port}/")
        httpd.serve_forever()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
