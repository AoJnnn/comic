# -*- coding: utf-8 -*-
"""一条命令：把源目录里的新增漫画一直做到可以预览 / 上线的状态。

依次做五件事（任何一步失败就停下，不会带着半套数据往下走）：

  1. 导入     新文件夹压缩进 site/pages/，写 meta.json（已导入的书自动跳过）
  2. 重建元数据  按文件夹名重解析标题 / 社团 / 作者，保留手工填的 tags / rating / note
  3. 合并标签   把 site/tags.json 的改动并进 meta.json
  4. 加密打包   site/packs/*.pack + 索引（增量：内容没变的书不重打）
  5. 生成页面   site/index.html、assets/app.js、assets/main.css

用法
----
python build.py               # 全流程
python build.py --no-import   # 只改了标签时用：跳过导入和重建，合并标签 → 打包 → 生成
python build.py --dry-run     # 只打印每本会做什么，不写文件

加一本新漫画：
    把文件夹放进 D:\\AllThing\\Pictures\\comic\\  →  python build.py  →  刷新预览
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
PAGES = os.path.join(ROOT, "site", "pages")


def run(label, args, dry_run):
    print(f"\n== {label}：python {' '.join(args)}", flush=True)
    started = time.time()
    if dry_run:
        if "import-comics.py" not in args[0]:
            print("   （dry-run：这一步不执行）", flush=True)
            return 0
        proc = subprocess.run(
            [sys.executable, "-u"] + args + ["--dry-run"],
            cwd=ROOT,
            env=dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1"),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        for line in (proc.stdout or "").strip().splitlines()[-14:]:
            print("   " + line, flush=True)
        return proc.returncode
    # 正常跑：直接透传子进程输出，看得见进度
    proc = subprocess.call(
        [sys.executable, "-u"] + args,
        cwd=ROOT,
        env=dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1"),
    )
    print(f"   （{time.time() - started:.1f}s）", flush=True)
    return proc


def count_books():
    if not os.path.isdir(PAGES):
        return 0, 0
    books = [d for d in os.listdir(PAGES) if os.path.isdir(os.path.join(PAGES, d))]
    pages = 0
    for book in books:
        pages += len([f for f in os.listdir(os.path.join(PAGES, book)) if f.endswith(".webp")])
    return len(books), pages


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-import", action="store_true", help="跳过导入与重建元数据（只更新标签时用）")
    ap.add_argument("--dry-run", action="store_true", help="只打印会做什么")
    ap.add_argument(
        "--only",
        action="append",
        default=[],
        metavar="SLUG",
        help="只重压这几本书（换了图片、页数没变时用）；可写多次",
    )
    args = ap.parse_args()

    before = count_books()

    steps = []
    if not args.no_import:
        import_args = ["import-comics.py"]
        for slug in args.only:
            import_args += ["--only", slug]
        steps += [
            ("导入新漫画（压缩）", import_args),
            ("重建元数据（标题/社团/作者）", ["import-comics.py", "--rebuild-meta"]),
        ]
    steps += [
        ("合并标签 site/tags.json", ["import-comics.py", "--sync-tags"]),
        ("加密打包", ["pack-comics.py"]),
        ("生成页面", ["generate-site.py"]),
    ]

    for label, argv in steps:
        code = run(label, argv, args.dry_run)
        if code != 0:
            print(f"\n!! {label} 失败（退出码 {code}），后续步骤没有执行。", flush=True)
            return code

    after = count_books()
    print(f"\n完成：{after[0]} 本 / {after[1]} 页", end="")
    if after != before and before[0]:
        print(f"（原来 {before[0]} 本 / {before[1]} 页）", end="")
    print()
    print("本地预览：python do.py --port 8766   线上发布：pwsh -File _deploy.ps1 -KeepRepo")
    return 0


if __name__ == "__main__":
    sys.exit(main())
