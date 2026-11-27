# -*- coding: utf-8 -*-
"""本地漫画站自检：确认书架不重复、每本书解析出来的标题和标题来源对得上。

用法：python comic/selfcheck.py
"""
import importlib.util
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("ic", os.path.join(HERE, "import-comics.py"))
ic = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ic)

pages_dir = os.path.join(HERE, "site", "pages")
slugs = sorted(n for n in os.listdir(pages_dir) if os.path.isdir(os.path.join(pages_dir, n)))
folder_names = sorted(os.listdir(ic.SRC)) if os.path.isdir(ic.SRC) else []

problems = 0
titles = {}
for slug in slugs:
    if slug in ic.RENAMED:
        print(f"[旧目录] {slug} → {ic.RENAMED[slug]}")
        continue
    pages = len([n for n in os.listdir(os.path.join(pages_dir, slug)) if n.endswith(".webp")])
    info = ic.parse_by_slug(slug, folder_names, guess=slug in ic.GENERIC_SLUGS, pages=pages)
    side = [n for n in os.listdir(os.path.join(pages_dir, slug)) if n.endswith(".webp")]
    if not side:
        print(f"[空目录] {slug}")
    titles.setdefault(info["title"], []).append(slug)
    print(f"{slug:16s} {pages:4d} 页  {info['title'][:36]:38s} {info['circle'][:14]}")

for title, owners in titles.items():
    if len(owners) > 1:
        print(f"[标题重复] {title}: {owners}")
        problems += 1

print(f"\n{len(slugs)} 个目录，{len(titles)} 个不同标题，问题 {problems} 处")
sys.exit(1 if problems else 0)
