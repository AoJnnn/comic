# -*- coding: utf-8 -*-
"""漫画本打包加密（增量）

输入
----
site/pages/<slug>/p001.webp ...   由 import-comics.py 生成的压缩页
meta.json                         书目元数据（标题、社团、标签、评分、备注）

输出
----
site/packs/<slug>.pack            每本一个 pack（MAGIC + 明文头 + 每页 AES-GCM 密文）
site/packs/index.enc.json.txt     加密后的书目索引（与书用同一口令派生，盐独立）
local/.pack-cache.json            增量缓存（不入库）：每本「页内容哈希 + 元数据指纹」

格式（必须和 site/assets/app.js 里的解析保持一致）
--------------------------------------------------
pack  = "CMCP" | ver(1) | salt(16) | iv(12) | count(4BE) | offsets((count+1)×4BE) | 每页 [nonce(12) | AES-GCM 密文]
索引  = { v, iter, chunks: [base64...] }
        base64 拼接解码后 = salt(16) | nonce(12) | AES-GCM( {books, meta} )

密钥派生（PBKDF2-SHA256）
------------------------
索引：口令明文 = PASSWORD
书籍：口令明文 = PASSWORD + "|" + "book:" + slug     ← 只给 slug 留一个尾巴，别改动
浏览器端等价实现见 app.js 的 deriveKey()。

增量规则
--------
* 页集合与每页内容哈希都没变、元数据也没变 → 复用旧 pack，不重新加密
* 有新页 / 删页 / 图变了 / 改了标签评价 → 只重打这一本

口令：环境变量 COMIC_PASSWORD，缺省 yuri2026（只影响打包，不写进任何文件）

用法
----
python pack-comics.py           增量
python pack-comics.py --force   全部重打
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import struct
import sys
import time

from cryptography.hazmat.primitives.ciphers.aead import AESGCM

HERE = os.path.dirname(os.path.abspath(__file__))
PAGES = os.path.join(HERE, "site", "pages")
PACKS = os.path.join(HERE, "site", "packs")
META = os.path.join(HERE, "meta.json")
CACHE = os.path.join(HERE, "local", ".pack-cache.json")
PASSWORD = os.environ.get("COMIC_PASSWORD", "yuri2026")

PBKDF2_ITER = 150_000
MAGIC = b"CMCP"
VERSION = 1
INDEX_VERSION = 2                      # 2 = 索引末尾带 32 字节 HMAC，可单独校验口令
INDEX_CHECK_MATERIAL = b"index-check"


def derive(material: bytes, salt: bytes) -> bytes:
    secret = PASSWORD.encode("utf-8")
    return hashlib.pbkdf2_hmac("sha256", secret + b"|" + material, salt, PBKDF2_ITER, 32)


def index_checksum(material: bytes, salt: bytes) -> bytes:
    """口令校验用：口令 + "|" + material 派生出的 32 字节，口令错就是完全不同的值。"""
    return derive(material, salt)


def page_files(slug: str) -> list[str]:
    folder = os.path.join(PAGES, slug)
    if not os.path.isdir(folder):
        return []
    return [os.path.join(folder, n) for n in sorted(os.listdir(folder)) if n.lower().endswith(".webp")]


def collect_books() -> list[dict]:
    """meta.json 里有就按 meta 走；没有的就按 pages/ 下的目录补一条（导入还在跑时也能先预览）。"""
    meta = load_json(META, {"version": 1, "tags": [], "books": []})
    known = {book["slug"] for book in meta.get("books", [])}
    if os.path.isdir(PAGES):
        for slug in sorted(os.listdir(PAGES)):
            folder = os.path.join(PAGES, slug)
            if not os.path.isdir(folder) or slug in known:
                continue
            meta.setdefault("books", []).append(
                {
                    "slug": slug,
                    "title": slug.replace("-", " ").title(),
                    "circle": "",
                    "author": "",
                    "source": "",
                    "tags": [],
                    "rating": 0,
                    "note": "",
                    "nsfw": True,
                    "added": "",
                    "order": 0,
                }
            )
    return meta


def content_hash(files: list[str]) -> str:
    h = hashlib.sha256()
    for path in files:
        h.update(os.path.basename(path).encode())
        with open(path, "rb") as fh:
            for chunk in iter(lambda: fh.read(1 << 20), b""):
                h.update(chunk)
    return h.hexdigest()


def meta_fingerprint(book: dict) -> str:
    payload = json.dumps(
        [
            book.get("title"),
            book.get("circle"),
            book.get("author"),
            book.get("source"),
            book.get("tags", []),
            book.get("rating", 0),
            book.get("note", ""),
            book.get("order", 0),
        ],
        ensure_ascii=False,
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def pack_book(slug: str, files: list[str]) -> bytes:
    salt = os.urandom(16)
    iv = os.urandom(12)
    key = derive(("book:" + slug).encode("utf-8"), salt)
    aes = AESGCM(key)

    bodies = []
    sizes = []
    for path in files:
        with open(path, "rb") as fh:
            plain = fh.read()
        nonce = os.urandom(12)
        ct = aes.encrypt(nonce, plain, None)
        bodies.append(nonce + ct)
        sizes.append(len(nonce) + len(ct))

    offsets = [0]
    for size in sizes:
        offsets.append(offsets[-1] + size)

    header = (
        MAGIC
        + bytes([VERSION])
        + salt
        + iv
        + struct.pack(">I", len(files))
        + b"".join(struct.pack(">I", o) for o in offsets)
    )
    return header + b"".join(bodies)


def pack_index(books: list[dict], meta: dict) -> str:
    salt = os.urandom(16)
    nonce = os.urandom(12)
    key = derive(b"index", salt)
    plain = json.dumps(
        {"books": books, "meta": meta.get("meta", {})},
        ensure_ascii=False,
        separators=(",", ":"),
    ).encode("utf-8")
    blob = salt + nonce + AESGCM(key).encrypt(nonce, plain, None)
    blob += index_checksum(INDEX_CHECK_MATERIAL, salt)
    encoded = base64.b64encode(blob).decode()
    return json.dumps(
        {
            "v": INDEX_VERSION,
            "iter": PBKDF2_ITER,
            "chunks": [encoded[i : i + 2048] for i in range(0, len(encoded), 2048)],
        },
        ensure_ascii=False,
    )


def load_json(path: str, default):
    if os.path.exists(path):
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    return default


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="忽略缓存，全部重打")
    args = ap.parse_args()

    if not os.path.exists(META) and not os.path.isdir(PAGES):
        print("缺少 meta.json 和 site/pages，请先运行 import-comics.py")
        return 1

    os.makedirs(PACKS, exist_ok=True)
    os.makedirs(os.path.dirname(CACHE), exist_ok=True)
    meta = collect_books()
    cache = load_json(CACHE, {})

    started = time.time()
    out_books = []
    rebuilt = 0

    for book in meta["books"]:
        slug = book["slug"]
        files = page_files(slug)
        if not files:
            print(f"! 跳过（没有页面）：{slug}")
            continue

        digest = content_hash(files)
        fp = meta_fingerprint(book)
        pack_path = os.path.join(PACKS, f"{slug}.pack")
        cached = cache.get(slug, {})

        unchanged = (
            not args.force
            and cached.get("hash") == digest
            and cached.get("fp") == fp
            and os.path.exists(pack_path)
        )

        if unchanged:
            print(f"= 未变 {slug[:40]}（{len(files)} 页）", flush=True)
        else:
            blob = pack_book(slug, files)
            with open(pack_path, "wb") as fh:
                fh.write(blob)
            cache[slug] = {"hash": digest, "fp": fp, "pages": len(files), "bytes": len(blob)}
            rebuilt += 1
            print(f"+ 打包 {slug[:40]}（{len(files)} 页 · {len(blob) / 1024 / 1024:.2f} MB）", flush=True)

        out_books.append(
            {
                "slug": slug,
                "title": book.get("title", slug),
                "circle": book.get("circle", ""),
                "author": book.get("author", ""),
                "source": book.get("source", ""),
                "tags": book.get("tags", []),
                "rating": book.get("rating", 0),
                "note": book.get("note", ""),
                "nsfw": book.get("nsfw", True),
                "pages": len(files),
                "sizeKB": round(os.path.getsize(pack_path) / 1024),
                "added": book.get("added", ""),
                "order": book.get("order", 0),
            }
        )

    keep = {f"{b['slug']}.pack" for b in out_books}
    for name in os.listdir(PACKS):
        if name.endswith(".pack") and name not in keep:
            os.remove(os.path.join(PACKS, name))
            cache.pop(name[: -len(".pack")], None)
            print(f"- 删除多余 pack {name}")

    with open(os.path.join(PACKS, "index.enc.json.txt"), "w", encoding="utf-8") as fh:
        fh.write(pack_index(out_books, meta))
    with open(CACHE, "w", encoding="utf-8") as fh:
        json.dump(cache, fh, ensure_ascii=False, indent=1, sort_keys=True)

    total = sum(b["sizeKB"] for b in out_books) / 1024
    print(
        f"\n完成：{len(out_books)} 本 / {sum(b['pages'] for b in out_books)} 页 / {total:.1f} MB；"
        f"本次重打 {rebuilt} 本；用时 {time.time() - started:.1f}s"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
