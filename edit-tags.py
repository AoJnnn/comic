# -*- coding: utf-8 -*-
"""打开本地的标签编辑器：批量改标签 / 评分 / 作者，存回 site/tags.json。

    python edit-tags.py            # 起服务并打开浏览器
    python edit-tags.py --port 8770 --no-browser

页面里每条都是输入框，改完按「保存」，只有真正改过的字段才写进 site/tags.json；
接着点「开始同步」会依次跑 import-comics.py --sync-tags、pack-comics.py、generate-site.py，
本地 8767 的预览刷新后就能看到效果。
"""

import argparse
import hashlib
import hmac
import json
import os
import re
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
    position: sticky; top: 0; z-index: 5; padding: 14px 24px 12px;
    background: rgba(245, 242, 234, .97); border-bottom: 1px solid var(--line);
  }
  h1 { margin: 0 0 4px; font-size: 18px; font-weight: normal; letter-spacing: .04em; }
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
  main { padding: 0 24px 80px; overflow-x: auto; }
  #main > table { border-collapse: collapse; width: 100%; min-width: 940px; }
  th, td { padding: 6px 8px; border-bottom: 1px solid var(--line); text-align: left; vertical-align: middle; }
  th {
    position: sticky; top: var(--bar-h, 116px); z-index: 2;
    background: var(--paper); color: var(--muted); font-weight: normal; font-size: 12px;
    box-shadow: inset 0 -1px 0 var(--line);
  }
  td input {
    width: 100%; padding: 5px 7px; border: 1px solid var(--line); background: #fffdf8;
    color: var(--ink); font: 13px/1.4 var(--sans);
  }
  td input:focus { outline: 1px solid var(--blue); outline-offset: -1px; }
  td.cover-cell input { display: none; }
  tr.dirty td { background: #fbf3ee; }
  .slug { color: var(--muted); font-size: 12px; font-family: Consolas, monospace; white-space: nowrap; }
  .pages { color: var(--muted); font-size: 12px; white-space: nowrap; }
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
  td.num { color: var(--muted); font-size: 12px; text-align: right; padding-right: 4px; }
  .cover-cell { width: 52px; padding: 4px; }
  .cover-cell img {
    display: block; width: 44px; height: 62px; object-fit: cover;
    background: #ece7db; border: 1px solid var(--line);
  }
  th.w-cov { width: 52px; }
</style>
</head>
<body>
<header>
  <h1>编号 + 标签编辑器</h1>
  <div class="hint">直接改表格 → 保存 → 开始同步（合并 tags.json、重新打包、生成页面）。本地预览 http://127.0.0.1:8767/ 刷新就能看到。</div>
  <div class="bar">
    <button class="primary" id="save">保存到 tags.json</button>
    <button id="sync">开始同步（打包 + 生成）</button>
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
  <table>
    <thead id="head">
      <tr><th class="w-num">#</th><th>书名</th><th>社团</th><th>作者</th><th class="w-cov">封面</th><th>TAGS</th><th class="w-num">评分</th><th>备注</th><th class="w-pages">slug · 页数</th></tr>
    </thead>
    <tbody id="rows"></tbody>
  </table>
</main>
<script>
const state = { books: [], original: new Map() };
const $ = (id) => document.getElementById(id);

// 顶栏是 sticky 的，表头得吸在顶栏下沿；顶栏高度随日志展开变化，所以用变量 + ResizeObserver 量。
function syncStickyTop() {
  const bar = document.querySelector('header');
  if (bar) document.documentElement.style.setProperty('--bar-h', bar.offsetHeight + 'px');
}
window.addEventListener('load', syncStickyTop);
window.addEventListener('resize', syncStickyTop);
if (window.ResizeObserver) {
  const bar = document.querySelector('header');
  if (bar) new ResizeObserver(syncStickyTop).observe(bar);
}

function status(text, kind) {
  const node = $('status');
  node.textContent = text || '';
  node.className = kind || '';
}

function tagText(value) {
  return Array.isArray(value) ? value.join('，') : String(value || '');
}

function cells(book, index) {
  // 行里绝不能出现 <thead>/<tr>：thead 是 script 里的字符串，如果出现在 <tbody> 里会被
  // HTML 解析器"foster parent"挪到表格前面，页面上就会看到标题行跑到第一行上面。
  const make = (key, value, cls) => {
    const input = document.createElement('input');
    input.value = value;
    input.dataset.key = key;
    if (cls) input.className = cls;
    return input;
  };
  const tr = document.createElement('tr');
  tr.dataset.slug = book.slug;

  const num = document.createElement('td');
  num.className = 'num';
  num.textContent = String(index + 1);
  tr.appendChild(num);

  const title = document.createElement('td');
  title.appendChild(make('title', book.title));
  tr.appendChild(title);

  const circle = document.createElement('td');
  circle.appendChild(make('circle', book.circle));
  tr.appendChild(circle);

  const author = document.createElement('td');
  author.appendChild(make('author', book.author));
  tr.appendChild(author);

  const cover = document.createElement('td');
  cover.className = 'cover-cell';
  if (book.cover) {
    const img = document.createElement('img');
    img.src = book.cover;
    img.alt = book.title || book.slug;
    img.loading = 'lazy';
    cover.appendChild(img);
  }
  tr.appendChild(cover);

  const tags = document.createElement('td');
  tags.appendChild(make('tags', tagText(book.tags)));
  tr.appendChild(tags);

  const rating = document.createElement('td');
  rating.appendChild(make('rating', book.rating || ''));
  tr.appendChild(rating);

  const note = document.createElement('td');
  note.appendChild(make('note', book.note || ''));
  tr.appendChild(note);

  const slug = document.createElement('td');
  slug.className = 'slug';
  slug.textContent = book.slug + ' · ' + book.pages + ' 页';
  slug.title = '#/read/' + book.slug;
  tr.appendChild(slug);

  tr.addEventListener('input', () => {
    const before = state.original.get(book.slug);
    const now = readRow(tr);
    const dirty = ['title', 'circle', 'author', 'tags', 'rating', 'note'].some((key) => String(before[key]) !== String(now[key]));
    tr.classList.toggle('dirty', dirty);
    const dirtyCount = document.querySelectorAll('tr.dirty').length;
    status(dirtyCount ? dirtyCount + ' 条未保存' : '没有改动', dirtyCount ? '' : 'ok');
  });
  return tr;
}

function readRow(tr) {
  const row = { slug: tr.dataset.slug };
  tr.querySelectorAll('input').forEach((input) => {
    row[input.dataset.key] = input.value;
  });
  return row;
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
  // 表头在页面 HTML 里写死（不放进 <tbody>），这里只确认一次确实在位。
  const head = $('head');
  if (!head.querySelector('th')) {
    head.innerHTML =
      '<tr><th class="w-num">#</th><th>书名</th><th>社团</th><th>作者</th><th class="w-cov">封面</th>' +
      '<th>标签（逗号分隔）</th><th class="w-num">评分</th><th>备注</th><th class="w-pages">slug · 页数</th></tr>';
  }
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
  return true;
}

function collect() {
  return [...document.querySelectorAll('#rows tr')].map(readRow);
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
  status('已写入 site/tags.json（' + data.books + ' 本）', 'ok');
  await load(state.pass);
}

async function sync() {
  $('sync').disabled = true;
  $('log').classList.add('show');
  $('log').textContent = '开始…';
  status('运行中…');
  try {
    const res = await fetch('/api/sync', { method: 'POST', headers: { 'X-Shelf-Pass': state.pass, 'X-Shelf-Salt': saltBase } });
    const data = await res.json();
    $('log').textContent = (data.log || []).join('\n');
    syncStickyTop();
    status(data.ok ? '同步完成' : '同步失败，看下面的日志', data.ok ? 'ok' : 'err');
  } catch (error) {
    status('同步失败：' + error.message, 'err');
  } finally {
    $('sync').disabled = false;
  }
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
$('reload').addEventListener('click', () => (state.pass ? load(state.pass) : null));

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
            self._send(200, json.dumps(result, ensure_ascii=False))
        elif self.path.startswith("/api/sync"):
            done = run_pipeline()
            with LOG_LOCK:
                log = list(LOG)
            self._send(200, json.dumps({"ok": done, "log": log}, ensure_ascii=False))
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
