# -*- coding: utf-8 -*-
"""打开本地的「漫画管理台」：一个网页里改标签、加新书、重压单本、删书、构建。

    python edit-tags.py            # 起服务并打开浏览器
    python edit-tags.py --port 8770 --no-browser

页面里每条都是输入框，改完按「保存」直接写回 site/tags.json 并合并进 meta.json；
顶栏「一键构建」= 合并标签 + 加密打包 + 生成页面；
「新书」区会列出源目录里还没导入的文件夹，点一下就能导入并构建；
每行右边的「重压 / 删除」处理已上传过的书。
"""

import argparse
import hashlib
import hmac
import importlib.util
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import webbrowser
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

ROOT = os.path.dirname(os.path.abspath(__file__))
META = os.path.join(ROOT, "meta.json")
TAGS = os.path.join(ROOT, "site", "tags.json")
EDITABLE = ("title", "circle", "author", "tags", "rating", "note")

STEP_SCRIPTS = [
    ("合并 tags.json", ["import-comics.py", "--sync-tags"]),
    ("重新打包加密", ["pack-comics.py"]),
    ("生成页面", ["generate-site.py"]),
]

LOG_LOCK = threading.Lock()
LOG = []

# 后台任务：同一时间只跑一个，页面轮询 /api/log 拿进度
JOB = {"running": False, "name": "", "lines": [], "ok": None, "started": 0.0}


def read_json(path, fallback):
    if not os.path.exists(path):
        return fallback
    with open(path, encoding="utf-8") as fh:
        return json.load(fh)


ALPHABET = "./0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
ITERATIONS = 150_000
INDEX_CHECK_MATERIAL = b"index-check"     # 与 pack-comics.py 的常量保持一致


def read_index_header():
    """从 packs/index.enc.json.txt 里取出 salt、nonce、密文与口令校验尾。"""
    import base64

    doc = read_json(os.path.join(ROOT, "site", "packs", "index.enc.json.txt"), None)
    if not doc or not doc.get("chunks"):
        return None
    blob = base64.b64decode("".join(doc["chunks"]))
    # blob = salt(16) | nonce(12) | AES-GCM(明文) | GCM tag(16) | 口令校验尾(32)
    if len(blob) < 16 + 12 + 16 + 32:
        return None
    return {
        "iter": int(doc.get("iter") or ITERATIONS),
        "version": int(doc.get("v") or 1),
        "salt": blob[:16],
        "nonce": blob[16:28],
        "sealed": blob[28:-32],
        "check": blob[-32:],
    }


def verify_password(password: str) -> bool:
    """索引的盐是随手生成的，唯一能复算的就是口令校验尾（v2 索引末尾 32 字节 =
    PBKDF2(口令 + "|" + "index-check", 索引盐)）；老 v1 索引没有校验尾时退回整体解密。"""
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM

    header = read_index_header()
    if not header:
        return False
    material = password.encode("utf-8") + b"|" + INDEX_CHECK_MATERIAL
    check = hashlib.pbkdf2_hmac("sha256", material, header["salt"], header["iter"], 32)
    if header["version"] >= 2 and hmac.compare_digest(check, header["check"]):
        return True
    key = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8") + b"|index", header["salt"], header["iter"], 32)
    try:
        AESGCM(key).decrypt(header["nonce"], header["sealed"], None)
        return True
    except InvalidTag:
        return False


def normalize_tags(value):
    if isinstance(value, str):
        value = re.split(r"[,，、\s]+", value)
    if not isinstance(value, list):
        return []
    return [str(item).strip() for item in value if str(item).strip()]


def build_books():
    meta = read_json(META, {"books": []})
    manual = read_json(TAGS, {})
    books = []
    for book in meta.get("books", []):
        entry = {key: book.get(key, "") for key in EDITABLE}
        entry["tags"] = normalize_tags(entry["tags"])
        entry["rating"] = float(entry["rating"] or 0)
        entry["slug"] = book["slug"]
        entry["pages"] = book.get("pages", 0)
        override = manual.get(book["slug"]) or {}
        entry["manual"] = {key: value for key, value in override.items() if not key.startswith("_")}
        books.append(entry)
    books.sort(key=lambda b: (b["title"] or b["slug"]))
    return books


def save_books(payload):
    """把前端表格里的值写成 site/tags.json 的完整记录（每本一条）。

    tags / rating / author / note 以表格为准（清空就是清空）；
    title / circle 只有和 meta 不同才写，避免把从文件夹名解析出来的值当成人工改动。
    """
    meta = read_json(META, {"books": []})
    by_slug = {book["slug"]: book for book in meta.get("books", [])}
    manual = read_json(TAGS, {})
    notes = {key: value for key, value in manual.items() if key.startswith("_")}
    rows = {}

    for item in payload.get("books", []):
        slug = item.get("slug")
        book = by_slug.get(slug)
        if not book:
            continue
        tags = normalize_tags(item.get("tags", []))
        try:
            rating = round(float(item.get("rating") or 0), 1)
        except (TypeError, ValueError):
            rating = 0.0
        rating = max(0.0, min(10.0, rating))
        row = {
            "tags": tags,
            "rating": rating,
            "author": str(item.get("author") or "").strip(),
            "note": str(item.get("note") or "").strip(),
        }
        for key in ("title", "circle"):
            value = str(item.get(key) or "").strip()
            current = str(book.get(key) or "")
            if value != current:
                row[key] = value
                if not value:
                    row["_reset_" + key] = True
        rows[slug] = row

    # meta 里存在、表格里没有的书（比如新导入还没刷新）保留原记录
    for slug, values in manual.items():
        if slug.startswith("_") or slug in rows:
            continue
        rows[slug] = values

    with open(TAGS, "w", encoding="utf-8", newline="\n") as fh:
        json.dump({**notes, **rows}, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    return {"books": len(rows)}


def sync_tags_now():
    """只跑合并这一步：把 tags.json 写进 meta.json，页面刷新就能看到。"""
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
    try:
        proc = subprocess.run(
            [sys.executable, "-u", "import-comics.py", "--sync-tags"],
            cwd=ROOT,
            env=env,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
    except OSError as error:
        return False, f"启动失败：{error}"
    tail = ((proc.stdout or "") + (proc.stderr or "")).strip().splitlines()
    return proc.returncode == 0, " / ".join(tail[-2:])


def run_pipeline():
    with LOG_LOCK:
        LOG.clear()

    def emit(line):
        stamp = time.strftime("%H:%M:%S")
        with LOG_LOCK:
            LOG.append(f"[{stamp}] {line}")

    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
    for label, args in STEP_SCRIPTS:
        emit(f"== {label}：python {' '.join(args)}")
        try:
            proc = subprocess.run(
                [sys.executable, "-u"] + args,
                cwd=ROOT,
                env=env,
                capture_output=True,
                text=True,
                encoding="utf-8",
                errors="replace",
            )
        except OSError as error:
            emit(f"启动失败：{error}")
            return False
        for line in (proc.stdout or "").strip().splitlines()[-12:]:
            emit("  " + line)
        for line in (proc.stderr or "").strip().splitlines()[-8:]:
            emit("  ! " + line)
        if proc.returncode != 0:
            emit(f"!! {label} 失败（退出码 {proc.returncode}）")
            return False
    emit("全部完成，本地预览刷新一下；线上要你自己 push（pwsh -File _deploy.ps1 -KeepRepo）")
    return True


# ---------------------------------------------------------------- 后台任务

def _job_emit(line):
    stamp = time.strftime("%H:%M:%S")
    with LOG_LOCK:
        JOB["lines"].append(f"[{stamp}] {line}")


def _job_run(name, steps):
    with LOG_LOCK:
        JOB.update(running=True, name=name, lines=[], ok=None, started=time.time())
    _job_emit(f"== {name}")
    ok = True
    env = dict(os.environ, PYTHONIOENCODING="utf-8", PYTHONUNBUFFERED="1")
    for label, args in steps:
        _job_emit(f"-- {label}")
        try:
            proc = subprocess.Popen(
                [sys.executable, "-u"] + args,
                cwd=ROOT,
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
            )
        except OSError as error:
            _job_emit(f"!! 启动失败：{error}")
            ok = False
            break
        for line in proc.stdout:
            line = line.rstrip()
            if line:
                _job_emit("   " + line)
        code = proc.wait()
        if code != 0:
            _job_emit(f"!! {label} 失败（退出码 {code}）")
            ok = False
            break
    _job_emit("完成。" if ok else "有步骤失败，看上面的日志。")
    with LOG_LOCK:
        JOB.update(running=False, ok=ok)


def start_job(name, steps):
    with LOG_LOCK:
        if JOB["running"]:
            return False
        JOB.update(running=True, name=name, lines=[], ok=None, started=time.time())
    threading.Thread(target=_job_run, args=(name, steps), daemon=True).start()
    return True


def job_state(since=0):
    with LOG_LOCK:
        return {
            "running": JOB["running"],
            "name": JOB["name"],
            "ok": JOB["ok"],
            "total": len(JOB["lines"]),
            "lines": JOB["lines"][since:],
        }


def jd_steps(kind, slug=""):
    """按动作拼出要跑的命令序列。"""
    build = [
        ("合并标签", ["import-comics.py", "--sync-tags"]),
        ("加密打包", ["pack-comics.py"]),
        ("生成页面", ["generate-site.py"]),
    ]
    if kind == "build":
        return build
    if kind == "import-new":
        return [
            ("导入新漫画（压缩）", ["import-comics.py"]),
            ("重建元数据", ["import-comics.py", "--rebuild-meta"]),
        ] + build
    if kind == "reimport":
        return [
            ("重压这一本", ["import-comics.py", "--only", slug]),
            ("重建元数据", ["import-comics.py", "--rebuild-meta"]),
        ] + build
    if kind == "delete":
        return [
            ("重建元数据", ["import-comics.py", "--rebuild-meta"]),
        ] + build
    return []


def delete_book(slug):
    """删掉一本：压缩页、加密包、meta 记录、tags 记录。"""
    pages = os.path.join(ROOT, "site", "pages", slug)
    pack = os.path.join(ROOT, "site", "packs", f"{slug}.pack")
    if os.path.isdir(pages):
        shutil.rmtree(pages)
    if os.path.exists(pack):
        os.remove(pack)
    meta = read_json(META, {"books": []})
    meta["books"] = [b for b in meta.get("books", []) if b.get("slug") != slug]
    with open(META, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(meta, fh, ensure_ascii=False, indent=2)
        fh.write("\n")
    manual = read_json(TAGS, {})
    if slug in manual:
        manual.pop(slug)
        with open(TAGS, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(manual, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
    return True


_IC = None


def importer():
    """把 import-comics.py 当模块加载，复用它的解析/映射函数。"""
    global _IC
    if _IC is None:
        path = os.path.join(ROOT, "import-comics.py")
        spec = importlib.util.spec_from_file_location("import_comics", path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _IC = module
    return _IC


def scan_new():
    """源目录里还没导入的文件夹。"""
    ic = importer()
    if not os.path.isdir(ic.SRC):
        return [], ic.SRC
    folders = sorted(
        name for name in os.listdir(ic.SRC) if os.path.isdir(os.path.join(ic.SRC, name))
    )
    meta = read_json(META, {"books": []})
    slugs = {b.get("slug") for b in meta.get("books", [])}
    pages_dir = os.path.join(ROOT, "site", "pages")
    if os.path.isdir(pages_dir):
        slugs |= {name for name in os.listdir(pages_dir)}
    already = set()
    for name in folders:
        mapped = ic.slug_for_folder(name, folders)
        if mapped:
            already.add(name)
    out = []
    for name in folders:
        if name in already:
            continue
        info = ic.parse_folder_name(name)
        candidate = ic.slugify(info["title"])
        if candidate and candidate in slugs:
            continue  # 导过了，只是映射表里没写
        pages = ic.source_page_count(name)
        out.append(
            {
                "folder": name,
                "title": info["title"],
                "circle": info["circle"],
                "author": info["author"],
                "pages": pages,
            }
        )
    return out, ic.SRC


PAGE = r"""<!doctype html>
<html lang="zh-CN">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>编号 + 标签编辑器</title>
<style>
  :root {
    --ink: #25231f; --muted: #817c72; --paper: #f5f2ea; --line: #d9d3c7; --red: #c34d35; --blue: #315c6b;
    --sans: "Trebuchet MS", "Microsoft YaHei", sans-serif;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0; background: var(--paper); color: var(--ink);
    font: 14px/1.5 var(--sans);
  }
  header {
    padding: 14px 24px 12px;
    background: rgba(245, 242, 234, .97); border-bottom: 1px solid var(--line);
  }  h1 { margin: 0 0 4px; font-size: 18px; font-weight: normal; letter-spacing: .04em; }
  .hint { color: var(--muted); font-size: 12px; }
  .bar { display: flex; gap: 10px; align-items: center; margin-top: 10px; flex-wrap: wrap; }
  button {
    padding: 7px 14px; border: 1px solid var(--line); background: #faf8f2; color: var(--ink);
    font: 13px/1.4 var(--sans); cursor: pointer;
  }
  button.primary { background: var(--ink); border-color: var(--ink); color: var(--paper); }
  button:disabled { color: var(--line); cursor: default; }
  #status { color: var(--muted); font-size: 12px; }
  #status.ok { color: var(--blue); }
  #status.err { color: var(--red); }
  main { padding: 0 24px 80px; }
  /* 用 div 网格代替 <table>：tbody 里一旦出现 thead/tr 这类标签，HTML 解析器会把行提到表格外面，
     表头就会跑到第一行上面或下面；div 没有这个问题。 */
  .grid { min-width: 1000px; }
  .gr {
    display: grid;
    grid-template-columns: 52px minmax(200px, 1.4fr) minmax(120px, 1fr) minmax(120px, 1fr) 64px
                           minmax(150px, 1.2fr) 66px minmax(110px, 1fr) 118px 92px;
    gap: 0 10px; align-items: center;
    padding: 6px 0; border-bottom: 1px solid var(--line);
  }
  .gr.head {
    position: sticky; top: 0; z-index: 3;
    background: var(--paper); color: var(--muted); font-size: 12px;
    border-top: 1px solid var(--line);
  }
  .gr input {
    width: 100%; padding: 5px 7px; border: 1px solid var(--line); background: #fffdf8;
    color: var(--ink); font: 13px/1.4 var(--sans); box-sizing: border-box;
  }
  .gr input:focus { outline: 1px solid var(--blue); outline-offset: -1px; }
  .gr.dirty { background: #fbf3ee; }
  .num { color: var(--muted); font-size: 12px; text-align: right; padding-right: 4px; }
  .cover-cell img {
    display: block; width: 44px; height: 62px; object-fit: cover;
    background: #ece7db; border: 1px solid var(--line);
  }
  .slug { color: var(--muted); font-size: 12px; font-family: Consolas, monospace; white-space: nowrap; }
  #log {
    margin: 10px 0 0; padding: 10px 12px; max-height: 200px; overflow: auto;
    background: #fffdf8; border: 1px solid var(--line); display: none;
    font: 12px/1.5 Consolas, monospace; white-space: pre-wrap;
  }
  #log.show { display: block; }
  .w-num { width: 64px; }
  .w-cov { width: 108px; }
  .w-pages { width: 76px; }
  #gate { max-width: 520px; margin: 48px 24px; padding: 20px; border: 1px solid var(--line); background: #fffdf8; }
  #gate p { margin: 0 0 12px; }
  #gate input { width: 100%; padding: 8px 10px; border: 1px solid var(--line); font: 14px var(--sans); }
  #gate button { margin-top: 12px; }
  #main { display: none; }
  #main.show { display: block; }
  #newbox {
    margin: 12px 0; padding: 10px 14px; border: 1px dashed var(--line); background: #fffdf8;
    font-size: 13px;
  }
  #newbox.has { border-style: solid; border-color: #d9b48f; background: #fdf6ee; }
  #newbox .list { margin: 6px 0 0; padding: 0; list-style: none; }
  #newbox li { padding: 3px 0; color: var(--ink); }
  #newbox li span.meta { color: var(--muted); font-size: 12px; }
  .ops { display: flex; gap: 4px; }
  .ops button {
    padding: 3px 6px; font-size: 11px; line-height: 1.2;
    border: 1px solid var(--line); background: #fffdf8; color: var(--muted); cursor: pointer;
  }
  .ops button:hover { border-color: var(--red); color: var(--red); }
  button[disabled] { opacity: .45; cursor: default; }
</style>
</head>
<body>
<header>
  <h1>漫画管理台</h1>
  <div class="hint">改表格 → 保存（自动合并进 meta.json）→ 一键构建（加密打包 + 生成页面）。本地预览 http://127.0.0.1:8767/ 刷新就能看到。</div>
  <div class="bar">
    <button class="primary" id="save">保存到 tags.json</button>
    <button id="sync">一键构建（打包 + 生成）</button>
    <button id="import-new">扫描新书</button>
    <button id="reload">重新读取</button>
    <span id="status"></span>
  </div>
  <div id="log"></div>
</header>
<section id="gate">
  <p>输入口令（和书架同一个）后开始编辑。</p>
  <input id="gate-pass" type="password" autocomplete="current-password" placeholder="口令">
  <button class="primary" id="gate-go" type="button">进入编辑</button>
  <span id="gate-msg" class="hint"></span>
</section>
<main id="main">
  <div id="newbox"></div>
  <div class="grid" id="grid">
    <div class="gr head" id="head">
      <span>#</span><span>书名</span><span>社团</span><span>作者</span><span>封面</span><span>标签（逗号分隔）</span><span>评分</span><span>备注</span><span>slug · 页数</span><span>操作</span>
    </div>
    <div id="rows"></div>
  </div>
</main>
<script>
const state = { books: [], original: new Map() };
const $ = (id) => document.getElementById(id);

function status(text, kind) {
  const node = $('status');
  node.textContent = text || '';
  node.className = kind || '';
}

function tagText(value) {
  return Array.isArray(value) ? value.join('，') : String(value || '');
}

function cells(book, index) {
  // 每行是一个 div 网格（不是 <tr>），表头也是同一套 class，列宽对得上，也不会被 HTML 解析器挪位。
  const make = (key, value) => {
    const input = document.createElement('input');
    input.value = value;
    input.dataset.key = key;
    return input;
  };
  const row = document.createElement('div');
  row.className = 'gr';
  row.dataset.slug = book.slug;

  const num = document.createElement('div');
  num.className = 'num';
  num.textContent = String(index + 1);
  row.appendChild(num);

  const title = document.createElement('div');
  title.appendChild(make('title', book.title));
  row.appendChild(title);

  const circle = document.createElement('div');
  circle.appendChild(make('circle', book.circle));
  row.appendChild(circle);

  const author = document.createElement('div');
  author.appendChild(make('author', book.author));
  row.appendChild(author);

  const cover = document.createElement('div');
  cover.className = 'cover-cell';
  if (book.cover) {
    const img = document.createElement('img');
    img.src = book.cover;
    img.alt = book.title || book.slug;
    img.loading = 'lazy';
    cover.appendChild(img);
  }
  row.appendChild(cover);

  const tags = document.createElement('div');
  tags.appendChild(make('tags', tagText(book.tags)));
  row.appendChild(tags);

  const rating = document.createElement('div');
  rating.appendChild(make('rating', book.rating || ''));
  row.appendChild(rating);

  const note = document.createElement('div');
  note.appendChild(make('note', book.note || ''));
  row.appendChild(note);

  const slug = document.createElement('div');
  slug.className = 'slug';
  slug.textContent = book.slug + ' · ' + book.pages + ' 页';
  slug.title = '#/read/' + book.slug;
  row.appendChild(slug);

  const ops = document.createElement('div');
  ops.className = 'ops';
  const reimport = document.createElement('button');
  reimport.type = 'button';
  reimport.textContent = '重压';
  reimport.title = '换了图片但页数没变时点这个：只重压这一本';
  reimport.addEventListener('click', () => runJob('reimport', book.slug));
  const remove = document.createElement('button');
  remove.type = 'button';
  remove.textContent = '删除';
  remove.title = '删掉这本书（压缩页 + 加密包 + 元数据）';
  remove.addEventListener('click', () => {
    if (!confirm('确定删掉《' + (book.title || book.slug) + '》？源目录里的原图不会动。')) return;
    runJob('delete', book.slug);
  });
  ops.append(reimport, remove);
  row.appendChild(ops);

  row.addEventListener('input', () => {
    const before = state.original.get(book.slug);
    const now = readRow(row);
    const dirty = ['title', 'circle', 'author', 'tags', 'rating', 'note'].some((key) => String(before[key]) !== String(now[key]));
    row.classList.toggle('dirty', dirty);
    const dirtyCount = document.querySelectorAll('#rows .gr.dirty').length;
    status(dirtyCount ? dirtyCount + ' 条未保存' : '没有改动', dirtyCount ? '' : 'ok');
  });
  return row;
}

function readRow(row) {
  const out = { slug: row.dataset.slug };
  row.querySelectorAll('input').forEach((input) => {
    out[input.dataset.key] = input.value;
  });
  return out;
}

async function load(pass) {
  status('读取中…');
  const res = await fetch('/api/books', { headers: { 'X-Shelf-Pass': pass, 'X-Shelf-Salt': saltBase } });
  if (res.status === 401) {
    status('口令不对', 'err');
    localStorage.removeItem('comic.edit.pass.v1');
    $('main').classList.remove('show');
    $('gate').style.display = '';
    return false;
  }
  const data = await res.json();
  state.books = data.books || [];
  state.saltB64 = data.salt;
  state.original = new Map();
  const body = $('rows');
  body.innerHTML = '';
  state.books.forEach((book, index) => {
    const normalized = { ...book, tags: tagText(book.tags), rating: book.rating || '' };
    state.original.set(book.slug, { ...normalized });
    body.appendChild(cells(normalized, index));
  });
  $('gate').style.display = 'none';
  $('main').classList.add('show');
  status(state.books.length + ' 本');
  loadNew();
  return true;
}

function collect() {
  return [...document.querySelectorAll('#rows .gr')].map(readRow);
}

async function save() {
  status('保存中…');
  const res = await fetch('/api/save', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', 'X-Shelf-Pass': state.pass, 'X-Shelf-Salt': saltBase },
    body: JSON.stringify({ books: collect() }),
  });
  const data = await res.json();
  if (!res.ok) {
    status('保存失败：' + (data.error || res.status), 'err');
    return;
  }
  status('已写入 site/tags.json（' + data.books + ' 本）· ' + (data.synced ? '已合并进 meta.json' : '合并失败：' + (data.sync || '')), data.synced ? 'ok' : 'err');
  await load(state.pass);
}

async function sync() {
  return runJob('build');
}

// 统一的后台任务：POST /api/action 起任务，再轮询 /api/log 把日志滚出来。
let polling = null;

function setBusy(busy) {
  for (const id of ['sync', 'import-new', 'save', 'reload']) {
    const node = $(id);
    if (node) node.disabled = busy;
  }
}

async function runJob(kind, slug) {
  if (polling) return;
  setBusy(true);
  $('log').classList.add('show');
  $('log').textContent = '开始…';
  status('运行中…');
  try {
    const res = await fetch('/api/action', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Shelf-Pass': state.pass, 'X-Shelf-Salt': saltBase },
      body: JSON.stringify({ kind, slug: slug || '' }),
    });
    const data = await res.json();
    if (!res.ok) {
      status('启动失败：' + (data.error || res.status), 'err');
      setBusy(false);
      return;
    }
    await poll();
  } catch (error) {
    status('失败：' + error.message, 'err');
    setBusy(false);
  }
}

function poll() {
  return new Promise((resolve) => {
    let since = 0;
    const tick = async () => {
      try {
        const res = await fetch('/api/log?since=' + since, { headers: { 'X-Shelf-Pass': state.pass, 'X-Shelf-Salt': saltBase } });
        const data = await res.json();
        if (data.lines && data.lines.length) {
          $('log').textContent += (since ? '\n' : '') + data.lines.join('\n');
          $('log').scrollTop = $('log').scrollHeight;
          since = data.total;
        }
        if (data.running) {
          setTimeout(tick, 800);
          return;
        }
        polling = null;
        setBusy(false);
        status(data.ok ? '完成' : '有步骤失败，看下面的日志', data.ok ? 'ok' : 'err');
        await load(state.pass);
        loadNew();
        resolve();
      } catch (error) {
        polling = null;
        setBusy(false);
        status('日志读取失败：' + error.message, 'err');
        resolve();
      }
    };
    polling = setTimeout(tick, 400);
  });
}

async function loadNew() {
  const res = await fetch('/api/new', { headers: { 'X-Shelf-Pass': state.pass, 'X-Shelf-Salt': saltBase } });
  if (!res.ok) return;
  const data = await res.json();
  const box = $('newbox');
  box.innerHTML = '';
  const items = data.books || [];
  if (!items.length) {
    box.className = '';
    box.textContent = '源目录里没有新漫画（' + data.source + '）。把文件夹放进去后点右上角「扫描新书」。';
    return;
  }
  box.className = 'has';
  const head = document.createElement('div');
  head.innerHTML = '发现 <strong>' + items.length + '</strong> 本还没导入的漫画，点「导入这些新书」会压缩 + 打包 + 生成页面：';
  const btn = document.createElement('button');
  btn.className = 'primary';
  btn.textContent = '导入这些新书';
  btn.style.margin = '8px 0 4px';
  btn.addEventListener('click', () => runJob('import-new'));
  const list = document.createElement('ul');
  list.className = 'list';
  items.slice(0, 40).forEach((item) => {
    const li = document.createElement('li');
    li.innerHTML = '《' + item.title + '》<span class="meta"> · ' + item.pages + ' 页 · ' +
      (item.circle || '无社团') + (item.author ? ' / ' + item.author : '') + '</span>';
    list.appendChild(li);
  });
  box.append(head, btn, list);
}

// 口令只用来核对是不是本人；salt 由服务器给，写回时用服务器给的 key 头。
let saltBase = null;

async function enter(pass) {
  $('gate-msg').textContent = '';
  try {
    const probe = await fetch('/api/books', { headers: { 'X-Shelf-Pass': pass } });
    if (probe.status === 401) {
      $('gate-msg').textContent = '口令不对';
      state.pass = '';
      return;
    }
    state.pass = pass;
    const ok = await load(pass);
    if (ok) localStorage.setItem('comic.edit.pass.v1', pass);
  } catch (error) {
    $('gate-msg').textContent = '出错了：' + error.message;
  }
}

$('gate-go').addEventListener('click', () => enter($('gate-pass').value.trim()));
$('gate-pass').addEventListener('keydown', (event) => {
  if (event.key === 'Enter') enter($('gate-pass').value.trim());
});
$('save').addEventListener('click', () => (state.pass ? save() : null));
$('sync').addEventListener('click', sync);
$('import-new').addEventListener('click', () => (state.pass ? runJob('import-new') : null));
$('reload').addEventListener('click', () => (state.pass ? load(state.pass).then(loadNew) : null));

$('gate-pass').focus();
</script>
</body>
</html>
"""


class Handler(BaseHTTPRequestHandler):
    server_version = "ComicTags/1.0"

    def log_message(self, fmt, *args):  # 静音
        pass

    def _send(self, status, body, content_type="application/json; charset=utf-8"):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _cover_path(self, slug: str) -> str | None:
        folder = os.path.join(ROOT, "site", "pages", slug)
        if not os.path.isdir(folder):
            return None
        names = sorted(name for name in os.listdir(folder) if name.lower().endswith(".webp"))
        return os.path.join(folder, names[0]) if names else None

    def _authorized(self) -> tuple[bool, str]:
        """用浏览器送来的口令 + 服务器自己的 salt 跑一次 PBKDF2，判断对不对。"""
        given = (self.headers.get("X-Shelf-Pass") or "").strip()
        if not given:
            return False, ""
        try:
            return verify_password(given), given
        except (ValueError, OSError):
            return False, ""

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            self._send(200, PAGE, "text/html; charset=utf-8")
            return
        if self.path.startswith("/api/pages/"):
            slug = self.path[len("/api/pages/"):].split("?")[0]
            if slug.endswith(".webp"):
                slug = slug[: -len(".webp")]
            path = self._cover_path(slug)
            if not path:
                self._send(404, json.dumps({"error": "no cover"}))
                return
            with open(path, "rb") as fh:
                self._send(200, fh.read(), "image/webp")
            return
        if self.path.startswith("/api/books"):
            ok, _ = self._authorized()
            if not ok:
                self._send(401, json.dumps({"error": "口令不对"}, ensure_ascii=False))
                return
            books = build_books()
            for book in books:
                book["cover"] = f"/api/pages/{book['slug']}.webp"
            self._send(200, json.dumps({"books": books, "today": date.today().isoformat()}, ensure_ascii=False))
            return
        if self.path.startswith("/api/new"):
            ok, _ = self._authorized()
            if not ok:
                self._send(401, json.dumps({"error": "口令不对"}, ensure_ascii=False))
                return
            try:
                books, source = scan_new()
            except (OSError, ValueError) as error:
                self._send(500, json.dumps({"error": str(error)}, ensure_ascii=False))
                return
            self._send(200, json.dumps({"books": books, "source": source}, ensure_ascii=False))
            return
        if self.path.startswith("/api/log"):
            ok, _ = self._authorized()
            if not ok:
                self._send(401, json.dumps({"error": "口令不对"}, ensure_ascii=False))
                return
            since = 0
            if "since=" in self.path:
                try:
                    since = int(self.path.split("since=")[1].split("&")[0])
                except ValueError:
                    since = 0
            self._send(200, json.dumps(job_state(since), ensure_ascii=False))
            return
        self._send(404, json.dumps({"error": "not found"}))

    def do_POST(self):
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length else b"{}"
        ok, _ = self._authorized()
        if not ok:
            self._send(401, json.dumps({"error": "口令不对"}, ensure_ascii=False))
            return
        if self.path.startswith("/api/save"):
            try:
                payload = json.loads(raw.decode("utf-8"))
                result = save_books(payload)
            except (ValueError, OSError) as error:
                self._send(500, json.dumps({"error": str(error)}, ensure_ascii=False))
                return
            synced, sync_tail = sync_tags_now()
            result["synced"] = synced
            result["sync"] = sync_tail
            self._send(200, json.dumps(result, ensure_ascii=False))
        elif self.path.startswith("/api/sync"):
            done = run_pipeline()
            with LOG_LOCK:
                log = list(LOG)
            self._send(200, json.dumps({"ok": done, "log": log}, ensure_ascii=False))
        elif self.path.startswith("/api/action"):
            try:
                payload = json.loads(raw.decode("utf-8") or "{}")
            except ValueError:
                payload = {}
            kind = str(payload.get("kind") or "")
            slug = str(payload.get("slug") or "")
            if kind not in ("build", "import-new", "reimport", "delete"):
                self._send(400, json.dumps({"error": "未知动作"}, ensure_ascii=False))
                return
            if kind == "delete":
                if not slug:
                    self._send(400, json.dumps({"error": "缺少 slug"}, ensure_ascii=False))
                    return
                try:
                    delete_book(slug)
                except OSError as error:
                    self._send(500, json.dumps({"error": str(error)}, ensure_ascii=False))
                    return
            labels = {
                "build": "一键构建",
                "import-new": "导入新书",
                "reimport": "重压 " + slug,
                "delete": "删除 " + slug,
            }
            started = start_job(labels[kind], jd_steps(kind, slug))
            if not started:
                self._send(409, json.dumps({"error": "已经有一个任务在跑"}, ensure_ascii=False))
                return
            self._send(200, json.dumps({"ok": True, "job": labels[kind]}, ensure_ascii=False))
        else:
            self._send(404, json.dumps({"error": "not found"}))


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--port", type=int, default=8770)
    ap.add_argument("--no-browser", action="store_true")
    args = ap.parse_args()

    if not os.path.exists(META):
        print(f"还没有 {META}")
        return 1

    server = ThreadingHTTPServer(("127.0.0.1", args.port), Handler)
    url = f"http://127.0.0.1:{args.port}/"
    print(f"标签编辑器：{url}")
    print("改完点「保存到 tags.json」→「开始同步」；Ctrl+C 结束。")
    if not args.no_browser:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n已退出")
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
