# -*- coding: utf-8 -*-
"""漫画站页面：口令解锁 → 书架 → 阅读器

产物（comic/site/）
------------------
index.html          页面骨架（外壳样式与主站一致）
assets/main.css     站点样式（由 generate-site.py 从主站 base.css 生成，再追加漫画页样式）
assets/app.js       全部前端逻辑（与 pack-comics.py 的格式一一对应）
assets/index.js     仅在本地 do.py 预览时存在：内联加密索引，绕过 fetch 的 file:// 限制
"""

from __future__ import annotations

import os
import shutil

HERE = os.path.dirname(os.path.abspath(__file__))
SITE = os.path.join(HERE, "site")
BASE_CSS = os.path.join(SITE, "assets", "base.css")

HTML = r"""<!doctype html>
<html lang="zh-CN">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0, viewport-fit=cover" />
    <meta name="robots" content="noindex, nofollow, noarchive" />
    <meta name="referrer" content="no-referrer" />
    <link rel="icon" type="image/svg+xml" href="./favicon.svg" />
    <title>书架 · AoJnnn / Library</title>
    <link rel="stylesheet" href="./assets/main.css" />
  </head>
  <body>
    <div id="app">
      <header class="site-header" id="site-header" hidden>
        <a class="brand" href="./">AOJNNN / LIBRARY <span>书架</span></a>
        <nav id="site-nav"></nav>
        <button class="lock-btn" id="lock-button" type="button" aria-label="锁定书架并清除记住的口令">锁定 <span aria-hidden="true">⏻</span></button>
      </header>

      <main id="main">
        <!-- 一、解锁 -->
        <section class="lib-gate" id="gate">
          <section class="page-intro">
            <span class="eyebrow">PRIVATE SHELF</span>
            <h1>书架</h1>
            <p>这里放的是私人收藏的漫画，加了一层口令加密；输入口令后才会在本地解密显示。</p>
          </section>

          <form class="gate-card" id="gate-form" autocomplete="off">
            <label class="filter-label" for="gate-pass">口令</label>
            <div class="gate-row">
              <input id="gate-pass" type="password" inputmode="text" spellcheck="false" placeholder="输入访问口令" autocomplete="current-password" />
              <button class="button" id="gate-submit" type="submit">解锁</button>
            </div>
            <label class="gate-check">
              <input id="gate-remember" type="checkbox" checked />
              <span>在这台设备上记住（30 天）</span>
            </label>
            <p class="gate-status" id="gate-status" aria-live="polite"></p>
          </form>

          <section class="lib-note">
            <span class="eyebrow">ABOUT</span>
            <p>
              页面本身是公开的，但每一页图片都是 AES-256-GCM 密文，口令只在你的浏览器里用于解密，不会发送到任何地方。
              忘记口令就只能重置。断网或换浏览器后需要重新输入。
            </p>
          </section>
        </section>

        <!-- 二、书架 -->
        <section class="lib-shelf" id="shelf" hidden>
          <section class="page-intro">
            <span class="eyebrow">COLLECTION</span>
            <h1>书架</h1>
            <p id="shelf-lead"></p>
          </section>

          <section class="lib-panel">
            <label class="lib-search">
              <span class="icon" aria-hidden="true">⌕</span>
              <input id="shelf-q" type="search" placeholder="搜书名 / 社团 / 作者 / 标签" autocomplete="off" spellcheck="false" />
            </label>
            <div class="lib-sorts" role="group" aria-label="排序">
              <span class="filter-label">排序</span>
              <button class="chip is-on" type="button" data-order="added">最近加入</button>
              <button class="chip" type="button" data-order="rating">评分</button>
              <button class="chip" type="button" data-order="pages">页数</button>
              <button class="chip" type="button" data-order="title">书名</button>
            </div>
          </section>

          <p class="lib-count" id="shelf-count"></p>
          <div class="lib-grid" id="shelf-grid"></div>
          <div class="lib-sentinel" id="shelf-sentinel" aria-hidden="true"></div>
          <p class="lib-progress" id="shelf-progress" hidden></p>
        </section>

        <!-- 三、阅读器 -->
        <section class="lib-reader" id="reader" hidden>
          <div class="reader-bar" id="reader-bar">
            <a class="reader-back" id="reader-back" href="#/shelf">← 书架</a>
            <div class="reader-title">
              <b id="reader-book"></b>
              <span id="reader-page"></span>
            </div>
            <div class="reader-mode" role="group" aria-label="翻页方式">
              <button class="reader-mode-btn is-on" type="button" data-mode="scroll">连续</button>
              <button class="reader-mode-btn" type="button" data-mode="single">单页</button>
            </div>
            <button class="reader-nav" id="reader-prev" type="button" hidden>← 上一页</button>
            <button class="reader-nav" id="reader-next" type="button" hidden>下一页 →</button>
          </div>
          <div class="reader-stage is-fit" id="reader-stage"></div>
        </section>
      </main>

      <footer id="site-footer" hidden>
        <span>© 2026 AoJnnn</span>
        <span>本地解密阅读 <i>·</i> built with plain HTML</span>
      </footer>
    </div>
    <script src="./assets/index.js"></script>
    <script src="./assets/app.js"></script>
  </body>
</html>
"""

MAIN_CSS = r"""
/* ---------- 漫画页 ---------- */

main {
  min-height: 62vh;
}

/* 一、解锁 */

.gate-card {
  margin: 40px 0 0;
  padding: 26px 26px 22px;
  border: 1px solid var(--line);
  background: rgba(255, 255, 255, 0.28);
}

.gate-row {
  display: flex;
  flex-wrap: wrap;
  gap: 10px;
  margin-top: 8px;
}

#gate-pass {
  flex: 1 1 220px;
  min-width: 0;
  height: 40px;
  padding: 0 12px;
  border: 1px solid var(--line);
  background: #faf8f2;
  color: var(--ink);
  font: 16px/1.4 var(--sans);
  outline: none;
}

#gate-pass:focus {
  border-color: var(--blue);
}

.gate-check {
  display: flex;
  align-items: center;
  gap: 8px;
  margin-top: 14px;
  color: var(--muted);
  font-size: 13px;
}

.gate-status {
  margin: 12px 0 0;
  min-height: 20px;
  color: var(--red);
  font-size: 13px;
  line-height: 1.7;
}

.gate-status.is-ok {
  color: var(--blue);
}

.lib-note {
  max-width: 640px;
  margin-top: 56px;
  padding-top: 32px;
  border-top: 1px solid var(--line);
}

.lib-note p {
  margin: 12px 0 0;
  color: var(--muted);
  font-size: 13px;
  line-height: 1.9;
}

/* 锁定按钮：首页那枚 GitHub 文字链在手机上是 display:none，
   这里按同样字号单独重画一个，保持「文字 + 细底线」的样子，不加按钮边框 */

.lock-btn {
  margin-left: auto;
  padding: 0 0 2px;
  border: 0;
  border-bottom: 1px solid transparent;
  background: none;
  color: var(--muted);
  font: 12px/1.4 var(--sans);
  letter-spacing: 0.06em;
  cursor: pointer;
  transition: color 0.18s, border-color 0.18s;
}

.lock-btn:hover,
.lock-btn:focus-visible {
  color: var(--red);
  border-bottom-color: var(--red);
  outline: none;
}

/* 二、书架 */

.lib-panel {
  display: flex;
  flex-wrap: wrap;
  gap: 12px 18px;
  align-items: center;
  margin: 0 0 20px;
  padding: 18px 22px;
  border: 1px solid var(--line);
  background: rgba(255, 255, 255, 0.28);
}

.lib-search {
  display: flex;
  flex: 1 1 240px;
  align-items: center;
  gap: 8px;
  min-width: 0;
  height: 38px;
  padding: 0 12px;
  border: 1px solid var(--line);
  background: #faf8f2;
  color: var(--muted);
}

.lib-search:focus-within {
  border-color: var(--blue);
}

.lib-search input {
  flex: 1;
  min-width: 0;
  border: 0;
  background: transparent;
  color: var(--ink);
  font: 15px/1.4 var(--sans);
  outline: none;
}

.lib-sorts {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
}

.lib-count {
  margin: 0 0 14px;
  color: var(--muted);
  font-size: 12px;
  font-variant-numeric: tabular-nums;
}

.lib-count b {
  color: var(--ink);
  font-weight: normal;
}

.lib-grid {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(210px, 1fr));
  gap: 22px 20px;
  border-top: 1px solid var(--line);
  padding-top: 24px;
}

.book-card {
  display: flex;
  flex-direction: column;
  gap: 10px;
  min-width: 0;
}

.book-thumb {
  position: relative;
  display: block;
  aspect-ratio: 3 / 4;
  overflow: hidden;
  border: 1px solid var(--line);
  background: rgba(255, 255, 255, 0.4);
  color: var(--muted);
  text-decoration: none;
}

.book-thumb img {
  width: 100%;
  height: 100%;
  object-fit: cover;
  display: block;
  filter: blur(14px);
  transform: scale(1.06);
  opacity: 0;
  transition: opacity 0.35s, filter 0.35s;
}

.book-thumb.is-ready img {
  filter: none;
  transform: none;
  opacity: 1;
}

.book-thumb .thumb-hint {
  position: absolute;
  inset: 0;
  display: grid;
  place-items: center;
  font-size: 12px;
  letter-spacing: 0.08em;
  pointer-events: none;
}

.book-thumb.is-ready .thumb-hint {
  display: none;
}

.book-title {
  margin: 0;
  font-family: var(--serif);
  font-size: 16px;
  line-height: 1.4;
  overflow-wrap: anywhere;
}

.book-title a {
  border-bottom: 1px solid transparent;
  transition: color 0.18s, border-color 0.18s;
}

.book-title a:hover {
  color: var(--red);
  border-color: var(--red);
}

.book-sub {
  margin: -4px 0 0;
  color: var(--muted);
  font-size: 12px;
  line-height: 1.6;
}

.book-facts {
  display: flex;
  flex-wrap: wrap;
  gap: 2px 10px;
  color: var(--muted);
  font-size: 11px;
  font-variant-numeric: tabular-nums;
}

.book-facts .stars {
  color: var(--red);
  letter-spacing: 0.06em;
}

.book-facts .stars.is-empty {
  color: var(--line);
}

.book-tags {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
}

.book-tags span {
  padding: 1px 7px;
  border: 1px solid var(--line);
  color: var(--muted);
  font-size: 11px;
  line-height: 1.7;
}

.lib-progress {
  margin: 22px 0 0;
  color: var(--muted);
  font-size: 12px;
  text-align: center;
}

.lib-progress[hidden] {
  display: none;
}

.lib-sentinel {
  height: 1px;
}

.lib-empty {
  grid-column: 1 / -1;
  margin: 0;
  padding: 28px 0;
  color: var(--muted);
  font-size: 13px;
}

/* 三、阅读器（进入后隐藏站点导航和页脚，占满整屏） */

body.is-reading {
  overflow: hidden;
}

body.is-reading #site-header,
body.is-reading #site-footer,
body.is-reading .site-header,
body.is-reading footer {
  display: none !important;
}

body.is-reading #main,
body.is-reading .lib-reader {
  height: 100vh;
  height: 100dvh;
  overflow: hidden;
}

body.is-reading #app {
  padding: 0;
  max-width: none;
}

.lib-reader {
  display: flex;
  flex-direction: column;
  background: var(--paper);
}

.reader-bar {
  flex: none;
  z-index: 20;
  display: flex;
  align-items: center;
  gap: 12px;
  padding: 8px max(14px, calc((100vw - 1080px) / 2));
  border-bottom: 1px solid var(--line);
  background: rgba(245, 242, 234, 0.96);
}

.reader-back {
  flex: none;
  color: var(--red);
  font-size: 13px;
  white-space: nowrap;
}

.reader-back:hover {
  color: var(--blue);
}

.reader-title {
  flex: 1;
  min-width: 0;
  text-align: center;
  overflow: hidden;
}

.reader-title b {
  display: block;
  font-family: var(--serif);
  font-size: 15px;
  font-weight: normal;
  overflow: hidden;
  white-space: nowrap;
  text-overflow: ellipsis;
}

.reader-title span {
  color: var(--muted);
  font-size: 11px;
  font-variant-numeric: tabular-nums;
}

.reader-mode {
  flex: none;
  display: flex;
  border: 1px solid var(--line);
}

.reader-mode-btn {
  padding: 5px 10px;
  border: 0;
  background: transparent;
  color: var(--muted);
  font: 12px/1.4 var(--sans);
  cursor: pointer;
  -webkit-tap-highlight-color: transparent;
}

.reader-mode-btn + .reader-mode-btn {
  border-left: 1px solid var(--line);
}

.reader-mode-btn.is-on {
  background: var(--ink);
  color: var(--paper);
}

.reader-nav {
  flex: none;
  padding: 6px 12px;
  border: 1px solid var(--line);
  background: #faf8f2;
  color: var(--ink);
  font: 13px/1.4 var(--sans);
  cursor: pointer;
  white-space: nowrap;
}

.reader-nav:disabled {
  color: var(--line);
  cursor: default;
}

.reader-nav[hidden] {
  display: none;
}

.reader-stage {
  flex: 1 1 auto;
  min-height: 0;
  overflow-y: auto;
  overflow-x: hidden;
  -webkit-overflow-scrolling: touch;
  background: #ede9df;
  scroll-behavior: auto;
}

/* 连续：页与页首尾相接，没有间距和边框，方便一路下滑 */
.reader-stage.is-scroll {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 0;
}

/* 单页：居中一张图，铺满可用高度 */
.reader-stage.is-single {
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 10px;
}

.reader-stage img {
  display: block;
  background: rgba(255, 255, 255, 0.4);
}

.reader-stage.is-scroll img {
  width: 100%;
  height: auto;
  flex: none;
}

.reader-stage.is-scroll.is-narrow img {
  max-width: 620px;
}

.reader-stage.is-scroll.is-fit img {
  max-width: 820px;
}

.reader-stage.is-scroll.is-wide img {
  max-width: 100%;
}

.reader-stage.is-single img {
  max-width: 100%;
  max-height: 100%;
  width: auto;
  height: auto;
  object-fit: contain;
  border: 1px solid var(--line);
  cursor: pointer;
}

.reader-stage.is-single.is-narrow img {
  max-width: min(100%, 620px);
}

.reader-stage.is-single.is-fit img {
  max-width: min(100%, 820px);
}

.reader-missing {
  margin: auto;
  padding: 30px 0;
  color: var(--muted);
  font-size: 13px;
}

/* ---------- 移动端 ---------- */

@media (max-width: 720px) {
  .gate-card {
    padding: 18px 16px 16px;
  }

  .lib-panel {
    padding: 12px 14px;
  }

  .lib-search {
    flex-basis: 100%;
    height: 42px;
  }

  .lib-search input {
    font-size: 16px;
  }

  .lib-grid {
    grid-template-columns: repeat(2, minmax(0, 1fr));
    gap: 18px 12px;
    padding-top: 18px;
  }

  .book-title {
    font-size: 14px;
  }

  .reader-bar {
    gap: 8px;
    padding: 6px 12px;
  }

  .reader-title b {
    font-size: 13px;
  }

  .reader-mode-btn {
    padding: 5px 8px;
    font-size: 11px;
  }

  .reader-nav {
    padding: 5px 6px;
    font-size: 11px;
  }

  .reader-stage.is-single {
    padding: 0;
  }
}
"""

APP_JS = r"""/* 漫画书架 + 阅读器
   加密格式由 pack-comics.py 生成：
   pack  = "CMCP" | ver(1) | salt(16) | iv(12) | count(4BE) | offsets((count+1)×4BE) | 每页 [nonce12 | AES-GCM 密文]
   索引  = { v, iter, chunks: [base64...] }，拼接解码后 = salt(16) | nonce(12) | AES-GCM(书目 JSON)
   口令只在本机内存里派生密钥（PBKDF2-SHA256），不上传。 */

(() => {
  'use strict';

  const ITER_FALLBACK = 150000;
  const KEY_STORE = 'comic.key.v1';
  const MEM_STORE = 'comic.mem.v1';
  const REMEMBER_DAYS = 30;

  const state = {
    key: null,
    books: [],
    total: [],
    rendered: 0,
    order: 'added',
    q: '',
    route: { name: 'gate' },
    pageCache: new Map(),
    reading: null,
    mode: recallValue('comic.mode.v1', 'scroll') === 'single' ? 'single' : 'scroll',
    width: 'fit',
  };

  const el = {
    header: document.getElementById('site-header'),
    nav: document.getElementById('site-nav'),
    lock: document.getElementById('lock-button'),
    footer: document.getElementById('site-footer'),
    gate: document.getElementById('gate'),
    gateForm: document.getElementById('gate-form'),
    gatePass: document.getElementById('gate-pass'),
    gateRemember: document.getElementById('gate-remember'),
    gateStatus: document.getElementById('gate-status'),
    shelf: document.getElementById('shelf'),
    shelfLead: document.getElementById('shelf-lead'),
    shelfQ: document.getElementById('shelf-q'),
    shelfGrid: document.getElementById('shelf-grid'),
    shelfCount: document.getElementById('shelf-count'),
    shelfProgress: document.getElementById('shelf-progress'),
    shelfSentinel: document.getElementById('shelf-sentinel'),
    reader: document.getElementById('reader'),
    readerBack: document.getElementById('reader-back'),
    readerBook: document.getElementById('reader-book'),
    readerPage: document.getElementById('reader-page'),
    readerPrev: document.getElementById('reader-prev'),
    readerNext: document.getElementById('reader-next'),
    readerStage: document.getElementById('reader-stage'),
  };

  const esc = (value) =>
    String(value == null ? '' : value).replace(/[&<>"']/g, (ch) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[ch]));

  const fmt = (value) => Number(value || 0).toLocaleString('zh-CN');

  const b64 = (text) => Uint8Array.from(atob(text), (ch) => ch.charCodeAt(0));

  const bufToB64 = (buf) => {
    const bytes = new Uint8Array(buf);
    let out = '';
    for (let i = 0; i < bytes.length; i += 0x8000) out += String.fromCharCode.apply(null, bytes.subarray(i, i + 0x8000));
    return btoa(out);
  };

  const b64ToBuf = (text) => b64(text).buffer;

  const subtle = window.crypto && window.crypto.subtle;
  const hasWebCrypto = !!(subtle && window.crypto.subtle.deriveKey);

  /* ---------- 记忆的口令（30 天，可只在本标签页） ---------- */

  function storage(kind) {
    try {
      return kind === 'session' ? window.sessionStorage : window.localStorage;
    } catch (error) {
      return null;
    }
  }

  function rememberPass(pass) {
    const local = storage('local');
    const session = storage('session');
    if (!local || !session) return;
    const until = Date.now() + REMEMBER_DAYS * 864e5;
    if (el.gateRemember.checked) {
      local.setItem(KEY_STORE, JSON.stringify({ pass, until }));
      session.removeItem(MEM_STORE);
    } else {
      session.setItem(MEM_STORE, pass);
      local.removeItem(KEY_STORE);
    }
  }

  function savedPass() {
    const session = storage('session');
    if (session && session.getItem(MEM_STORE)) return session.getItem(MEM_STORE);
    const local = storage('local');
    if (!local) return '';
    try {
      const raw = JSON.parse(local.getItem(KEY_STORE) || 'null');
      if (raw && raw.pass && raw.until > Date.now()) return raw.pass;
      if (raw) local.removeItem(KEY_STORE);
    } catch (error) {
      local.removeItem(KEY_STORE);
    }
    return '';
  }

  function forgetPass() {
    ['local', 'session'].forEach((kind) => {
      const store = storage(kind);
      if (!store) return;
      store.removeItem(KEY_STORE);
      store.removeItem(MEM_STORE);
    });
  }

  // 阅读器偏好（翻页方式、画面宽度）记在本机
  function persistValue(key, value) {
    const store = storage('local');
    if (!store) return;
    try {
      store.setItem(key, String(value));
    } catch (error) {
      /* 无痕模式写不进去就算了 */
    }
  }

  function recallValue(key, fallback) {
    const store = storage('local');
    if (!store) return fallback;
    try {
      return store.getItem(key) || fallback;
    } catch (error) {
      return fallback;
    }
  }

  /* ---------- 密钥派生 ---------- */

  // 与 pack-comics.py 的 derive() 完全一致：
  //   密钥字节 = PBKDF2-SHA256(口令 + "|" + material, salt, iter, 32)
  //   material = "book:" + slug 或 "index"
  async function deriveKey(materialText, salt, pass) {
    if (!hasWebCrypto) throw new Error('浏览器不支持 WebCrypto，请用新版 Chrome / Edge / Safari 打开');
    const material = await subtle.importKey(
      'raw',
      new TextEncoder().encode(pass + '|' + materialText),
      'PBKDF2',
      false,
      ['deriveKey']
    );
    return subtle.deriveKey(
      { name: 'PBKDF2', salt, iterations: state.iterations || ITER_FALLBACK, hash: 'SHA-256' },
      material,
      { name: 'AES-GCM', length: 256 },
      false,
      ['decrypt']
    );
  }

  /* ---------- 索引 ---------- */

  async function loadIndexDoc() {
    if (window.__COMIC_INDEX__) return window.__COMIC_INDEX__;
    const here = location.pathname.replace(/[^/]*$/, '');
    const paths = [`${here}packs/index.enc.json.txt`, 'packs/index.enc.json.txt'];
    let lastError = new Error('没有找到索引文件');
    for (const path of paths) {
      try {
        const response = await fetch(path, { cache: 'no-cache' });
        if (!response.ok) throw new Error('HTTP ' + response.status);
        return await response.json();
      } catch (error) {
        lastError = error;
      }
    }
    throw lastError;
  }

  async function unlockWith(pass) {
    const doc = await loadIndexDoc();
    state.iterations = doc.iter || ITER_FALLBACK;
    const joined = (doc.chunks || []).join('').trim();
    if (joined.indexOf('-') >= 0 || joined.indexOf('_') >= 0) {
      throw new Error('索引文件被改坏了（base64 里出现了 - 或 _），请重新跑 pack-comics.py');
    }
    const blob = b64(joined);
    const salt = blob.slice(0, 16);
    const nonce = blob.slice(16, 28);
    // v2 索引末尾 32 字节是口令校验尾（PBKDF2(口令 + "|" + "index-check")），
    // 不属于密文；不切掉的话 AES-GCM 会连 tag 一起校验，一定失败。
    const version = doc.v || 1;
    const sealed = version >= 2 ? blob.slice(28, blob.length - 32) : blob.slice(28);
    if (version >= 2 && blob.length < 28 + 32) {
      throw new Error('索引文件不完整，请刷新页面重试');
    }

    const key = await deriveKey('index', salt, pass);
    let payload;
    try {
      payload = await subtle.decrypt({ name: 'AES-GCM', iv: nonce }, key, sealed);
    } catch (error) {
      if (version >= 2) {
        const check = await deriveCheck(salt, pass);
        if (!check) throw new Error('口令不对');
      }
      throw new Error('口令不对，或者数据没有完整下载');
    }
    const parsed = JSON.parse(new TextDecoder().decode(payload));
    return { doc, pass, key, data: parsed };
  }

  // 只比口令校验尾：口令错就返回 false，用于区分「口令错」和「文件坏了」
  async function deriveCheck(salt, pass) {
    const material = await subtle.importKey(
      'raw',
      new TextEncoder().encode(pass + '|index-check'),
      'PBKDF2',
      false,
      ['deriveBits']
    );
    const bits = await subtle.deriveBits(
      { name: 'PBKDF2', salt, iterations: state.iterations || ITER_FALLBACK, hash: 'SHA-256' },
      material,
      256
    );
    const doc = await loadIndexDoc();
    const joined = (doc.chunks || []).join('').trim();
    const blob = b64(joined);
    const tail = blob.slice(blob.length - 32);
    const mine = new Uint8Array(bits);
    let diff = 0;
    for (let i = 0; i < 32; i += 1) diff |= mine[i] ^ tail[i];
    return diff === 0;
  }

  /* ---------- pack 解析（只解 header） ---------- */

  function parsePackHeader(buffer) {
    const view = new DataView(buffer);
    const magic = String.fromCharCode(view.getUint8(0), view.getUint8(1), view.getUint8(2), view.getUint8(3));
    if (magic !== 'CMCP') throw new Error('不是有效的漫画包');
    const version = view.getUint8(4);
    const salt = new Uint8Array(buffer.slice(5, 21));
    const iv = new Uint8Array(buffer.slice(21, 33));
    const count = view.getUint32(33);
    const offsets = [];
    for (let i = 0; i <= count; i += 1) offsets.push(view.getUint32(37 + i * 4));
    const bodyStart = 37 + (count + 1) * 4;
    return { version, salt, iv, count, offsets, bodyStart, buffer };
  }

  function pageBase(slug) {
    const here = location.pathname.replace(/[^/]*$/, '');
    return `${here}packs/${encodeURIComponent(slug)}.pack`;
  }

  /* 每次只解需要的几页：先取响应头里的 Content-Range 确定包大小，
     再用 Range 只下「明文头部 + 目标页那一段」，一本 11 MB 的包只看一页也只要几 KB。 */
  async function loadPageRange(slug, index) {
    const url = pageBase(slug);
    const response = await fetch(url, { method: 'GET', headers: { Range: 'bytes=0-8191' }, cache: 'force-cache' });
    if (!response.ok && response.status !== 206) throw new Error('HTTP ' + response.status);

    const range = response.headers.get('Content-Range');
    const total = range ? Number(range.split('/')[1]) : 0;
    let head = new Uint8Array(await response.arrayBuffer());
    if (!total) head = new Uint8Array(await (await fetch(url, { cache: 'force-cache' })).arrayBuffer());

    const view = new DataView(head.buffer, head.byteOffset, head.byteLength);
    const count = view.getUint32(33);
    const bodyStart = 37 + (count + 1) * 4;
    if (head.byteLength < bodyStart) {
      const full = new Uint8Array(await (await fetch(url, { cache: 'force-cache' })).arrayBuffer());
      head = full;
    }
    const headView = new DataView(head.buffer, head.byteOffset, head.byteLength);
    const start = bodyStart + headView.getUint32(37 + index * 4);
    const end = bodyStart + headView.getUint32(37 + (index + 1) * 4);

    let chunk;
    if (head.byteLength >= end) {
      chunk = head.slice(start, end);
    } else {
      const part = await fetch(url, { headers: { Range: `bytes=${start}-${end - 1}` }, cache: 'force-cache' });
      if (!part.ok && part.status !== 206) throw new Error('HTTP ' + part.status);
      chunk = new Uint8Array(await part.arrayBuffer());
    }

    const salt = head.slice(5, 21);
    const key = await deriveKey('book:' + slug, salt, state.pass);
    const nonce = chunk.slice(0, 12);
    const plain = await subtle.decrypt({ name: 'AES-GCM', iv: nonce }, key, chunk.slice(12));
    return { plain, total };
  }

  async function fetchPage(book, index) {
    const cacheKey = book.slug + ':' + index;
    if (state.pageCache.has(cacheKey)) return state.pageCache.get(cacheKey);
    const { plain } = await loadPageRange(book.slug, index);
    state.pageCache.set(cacheKey, plain);
    return plain;
  }

  /* ---------- 路由 ---------- */

  function parseRoute() {
    const raw = location.hash.replace(/^#\/?/, '');
    if (raw.startsWith('read/')) {
      // `#/read/comic-15?page=17`：页码参数属于 query，不是 slug 的一部分
      const slug = decodeURIComponent(raw.slice(5).split(/[?#]/)[0]);
      return { name: 'reader', slug };
    }
    if (raw === 'shelf') return { name: 'shelf' };
    return { name: 'gate' };
  }

  function buildNav() {
    el.nav.innerHTML = '';
  }

  function setActiveNav(name) {
    el.nav.querySelectorAll('[data-nav]').forEach((link) => {
      link.classList.toggle('active', link.dataset.nav === name);
    });
  }

  function route() {
    state.route = parseRoute();
    const unlocked = !!state.pass;

    el.gate.hidden = state.route.name !== 'gate';
    el.shelf.hidden = state.route.name !== 'shelf' || !unlocked;
    el.reader.hidden = state.route.name !== 'reader';

    if (!unlocked) {
      document.body.classList.remove('is-reading');
      el.header.hidden = true;
      el.footer.hidden = true;
      state.route = { name: 'gate' };
      el.gate.hidden = false;
      el.shelf.hidden = true;
      el.reader.hidden = true;
      if (el.gatePass) setTimeout(() => el.gatePass.focus(), 60);
      return;
    }

    if (state.route.name === 'shelf' || state.route.name === 'gate') {
      document.body.classList.remove('is-reading');
      el.header.hidden = false;
      el.footer.hidden = false;
      setActiveNav('shelf');
      el.shelf.hidden = false;
      el.reader.hidden = true;
      el.gate.hidden = true;
      // 阅读器内容藏着时仍会撑高页面：离开阅读页就清空，回来后按 hash 里的页码重开
      if (el.readerStage.childElementCount) {
        clearStage();
        state.reading = null;
      }
      el.shelfLead.textContent = `共 ${fmt(state.books.length)} 本，${fmt(
        state.books.reduce((sum, book) => sum + (book.pages || 0), 0)
      )} 页。静态页面是公开的，图片内容在本地解密后才显示。`;
      renderShelf();
    } else {
      // 阅读页：整屏显示，隐藏站点导航和页脚
      setActiveNav('');
      state.reading = null;
      el.header.hidden = true;
      el.footer.hidden = true;
      document.body.classList.add('is-reading');
      openReader(state.route.slug);
    }
  }

  /* ---------- 书架 ---------- */

  function sortBooks(books) {
    const list = books.slice();
    const byTitle = (a, b) => String(a.title).localeCompare(String(b.title), 'zh-Hans-CN');
    if (state.order === 'rating') {
      list.sort((a, b) => (b.rating || 0) - (a.rating || 0) || byTitle(a, b));
    } else if (state.order === 'pages') {
      list.sort((a, b) => (b.pages || 0) - (a.pages || 0) || byTitle(a, b));
    } else if (state.order === 'title') {
      list.sort(byTitle);
    } else {
      list.sort((a, b) => String(b.added || '').localeCompare(String(a.added || '')) || byTitle(a, b));
    }
    return list;
  }

  function matchBooks() {
    const query = state.q.trim().toLowerCase();
    const list = state.books.filter((book) => {
      if (!query) return true;
      const hay = [book.title, book.circle, book.author, book.source, (book.tags || []).join(' '), book.note]
        .join(' ')
        .toLowerCase();
      return hay.includes(query);
    });
    return sortBooks(list);
  }

  function starsHtml(rating) {
    const value = Math.max(0, Math.min(10, Number(rating) || 0));
    if (!value) return '<span class="stars is-empty">未评分</span>';
    return `<span class="stars">${'★'.repeat(Math.round(value / 2))}${'☆'.repeat(5 - Math.round(value / 2))}</span>`;
  }

  function cardHtml(book) {
    const sub = [book.circle, book.author && '作者 ' + book.author].filter(Boolean).join(' · ');
    const tags = (book.tags || []).slice(0, 4).map((tag) => `<span>${esc(tag)}</span>`).join('');
    return `<article class="book-card">
      <a class="book-thumb" href="#/read/${encodeURIComponent(book.slug)}" data-slug="${esc(book.slug)}">
        <span class="thumb-hint">解密封面…</span>
      </a>
      <h3 class="book-title"><a href="#/read/${encodeURIComponent(book.slug)}">${esc(book.title)}</a></h3>
      ${sub ? `<p class="book-sub">${esc(sub)}</p>` : ''}
      <div class="book-facts"><span>${fmt(book.pages)} 页</span><span>${starsHtml(book.rating)}</span></div>
      ${tags ? `<div class="book-tags">${tags}</div>` : ''}
    </article>`;
  }

  const PAGE_STEP = 12;

  function renderNext() {
    const total = state.total.length;
    if (state.rendered >= total) {
      updateShelfProgress();
      return;
    }
    const end = Math.min(state.rendered + PAGE_STEP, total);
    const html = state.total.slice(state.rendered, end).map(cardHtml).join('');
    el.shelfGrid.insertAdjacentHTML('beforeend', html);
    const batch = state.total.slice(state.rendered, end);
    state.rendered = end;
    setCovers(batch);
    updateShelfProgress();
  }

  function updateShelfProgress() {
    el.shelfProgress.hidden = state.total.length === 0;
    el.shelfProgress.textContent =
      state.rendered >= state.total.length
        ? `已显示全部 ${fmt(state.total.length)} 本`
        : `已显示 ${fmt(state.rendered)} / ${fmt(state.total.length)} 本，继续下滑自动加载`;
  }

  function renderShelf() {
    state.total = matchBooks();
    state.rendered = 0;
    el.shelfGrid.innerHTML = '';
    el.shelfCount.innerHTML = `共 <b>${fmt(state.books.length)}</b> 本 · 当前 <b>${fmt(state.total.length)}</b> 本`;
    if (!state.total.length) {
      el.shelfGrid.innerHTML = '<p class="lib-empty">没有符合条件的书，换个关键词试试。</p>';
      updateShelfProgress();
      return;
    }
    renderNext();
  }

  function setCovers(books) {
    const nodes = [...el.shelfGrid.querySelectorAll('.book-thumb')].filter((node) => !node.dataset.done);
    books.forEach((book, index) => {
      const node = nodes[index];
      if (!node) return;
      node.dataset.done = '1';
      fetchPage(book, 0)
        .then((buffer) => {
          const url = URL.createObjectURL(new Blob([buffer], { type: 'image/webp' }));
          const img = document.createElement('img');
          img.alt = book.title;
          img.loading = 'lazy';
          img.decoding = 'async';
          img.addEventListener('load', () => {
            node.classList.add('is-ready');
          });
          img.src = url;
          node.prepend(img);
        })
        .catch(() => {
          node.classList.add('is-ready');
        });
    });
  }

  /* ---------- 阅读器 ---------- */

  function findBook(slug) {
    return state.books.find((book) => book.slug === slug) || null;
  }

  function readFromHash() {
    const match = location.hash.match(/#\/read\/([^/?]+)(?:\?page=(\d+))?/);
    return match ? Math.max(1, Number(match[2]) || 1) : 1;
  }

  function slugFromHash() {
    const match = location.hash.match(/#\/read\/([^/?]+)/);
    return match ? decodeURIComponent(match[1]) : '';
  }

  function setPageHash(slug, page) {
    const next = `#/read/${encodeURIComponent(slug)}?page=${page}`;
    if (location.hash !== next) history.replaceState(null, '', next);
  }

  function mode() {
    return state.mode === 'single' ? 'single' : 'scroll';
  }

  function setMode(next, persist) {
    state.mode = next === 'single' ? 'single' : 'scroll';
    if (persist) persistValue('comic.mode.v1', state.mode);
    document.querySelectorAll('.reader-mode [data-mode]').forEach((node) => {
      node.classList.toggle('is-on', node.dataset.mode === state.mode);
    });
  }

  function readerStageClass() {
    // 连续模式页与页之间不留缝，宽窄档位只影响宽度
    return `reader-stage is-${mode()} is-${state.width || 'fit'}`;
  }

  function pageNode(book, index) {
    const img = document.createElement('img');
    img.alt = `${book.title} 第 ${index + 1} 页`;
    img.decoding = 'async';
    img.loading = 'lazy';
    img.dataset.index = String(index);
    img.src = placeholderSvg(index + 1);
    return img;
  }

  function placeholderSvg(number) {
    const svg = `<svg xmlns="http://www.w3.org/2000/svg" width="1200" height="1700"><rect width="100%" height="100%" fill="#ede9df"/><text x="600" y="850" font-family="Georgia,serif" font-size="54" fill="#b9b2a4" text-anchor="middle">第 ${number} 页 · 解密中…</text></svg>`;
    return 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(svg);
  }

  async function fillPage(img, book, index) {
    try {
      const buffer = await fetchPage(book, index);
      const url = URL.createObjectURL(new Blob([buffer], { type: 'image/webp' }));
      img.dataset.url = url;
      img.src = url;
      img.classList.add('is-loaded');
    } catch (error) {
      img.classList.add('is-failed');
      img.alt = `${book.title} 第 ${index + 1} 页解密失败：${error.message}`;
    }
  }

  function clearStage() {
    el.readerStage.querySelectorAll('img[data-url]').forEach((img) => URL.revokeObjectURL(img.dataset.url));
    el.readerStage.innerHTML = '';
  }

  /* 连续模式：先把所有页的占位图铺好（保持排版不跳），再按需解密
     已滚过的页保留在 DOM 里，滑动时不会白屏 */
  let scrollObserver = null;

  async function openScrollReader(book, startPage) {
    clearStage();
    el.readerStage.className = readerStageClass();
    el.readerPrev.hidden = true;
    el.readerNext.hidden = true;
    el.readerPage.textContent = `${startPage} / ${book.pages}`;

    const frag = document.createDocumentFragment();
    for (let i = 0; i < book.pages; i += 1) frag.appendChild(pageNode(book, i));
    el.readerStage.appendChild(frag);

    const images = [...el.readerStage.querySelectorAll('img')];
    const queue = [];
    let pumping = false;

    const pump = async () => {
      if (pumping) return;
      pumping = true;
      while (queue.length) {
        const index = queue.shift();
        const img = images[index];
        if (!img || img.classList.contains('is-loaded')) continue;
        await fillPage(img, book, index);
      }
      pumping = false;
    };

    const request = (index) => {
      if (index < 0 || index >= images.length) return;
      const img = images[index];
      if (!img || img.classList.contains('is-loaded') || queue.includes(index)) return;
      queue.push(index);
      pump();
    };

    if (scrollObserver) scrollObserver.disconnect();
    if ('IntersectionObserver' in window) {
      scrollObserver = new IntersectionObserver(
        (entries) => {
          entries.forEach((entry) => {
            if (!entry.isIntersecting) return;
            const index = Number(entry.target.dataset.index);
            request(index);
            request(index + 1);
            request(index + 2);
          });
        },
        { root: el.readerStage, rootMargin: '1400px 0px' }
      );
      images.forEach((img) => scrollObserver.observe(img));
    }

    state.reading = {
      book,
      page: startPage,
      images,
      jump: (page) => {
        const target = images[Math.min(Math.max(page, 1), book.pages) - 1];
        if (target) el.readerStage.scrollTop = target.offsetTop - el.readerStage.offsetTop;
        state.reading.page = page;
        setPageHash(book.slug, page);
      },
      request,
    };

    request(startPage - 1);
    request(startPage);
    request(startPage - 2);

    requestAnimationFrame(() => {
      const target = images[startPage - 1];
      if (target && startPage > 1) el.readerStage.scrollTop = target.offsetTop - el.readerStage.offsetTop;
      else el.readerStage.scrollTop = 0;
    });

    if (!state.scrollBound) {
      state.scrollBound = true;
      let ticking = false;
      el.readerStage.addEventListener('scroll', () => {
        if (ticking || mode() !== 'scroll' || !state.reading || !state.reading.images) return;
        ticking = true;
        requestAnimationFrame(() => {
          ticking = false;
          const reading = state.reading;
          if (!reading || !reading.images) return;
          const viewport = el.readerStage.getBoundingClientRect().top + el.readerStage.clientHeight / 3;
          let current = 1;
          for (const img of reading.images) {
            const box = img.getBoundingClientRect();
            if (box.top <= viewport) current = Number(img.dataset.index) + 1;
            else break;
          }
          if (current !== reading.page) {
            reading.page = current;
            setPageHash(reading.book.slug, current);
            el.readerPage.textContent = `${current} / ${reading.book.pages}`;
          }
        });
      });
    }
    window.scrollTo({ top: 0 });
  }

  /* 单页模式：整屏一张图，左右滑动/键盘/按钮翻页 */
  async function openSingleReader(book, page) {
    clearStage();
    if (scrollObserver) {
      scrollObserver.disconnect();
      scrollObserver = null;
    }
    el.readerStage.className = readerStageClass();
    el.readerPrev.hidden = false;
    el.readerNext.hidden = false;
    el.readerPrev.disabled = page <= 1;
    el.readerNext.disabled = page >= book.pages;
    el.readerPage.textContent = `${page} / ${book.pages}`;
    state.reading = { book, page };

    const img = pageNode(book, page - 1);
    img.loading = 'eager';
    img.addEventListener('click', () => step(1));
    el.readerStage.appendChild(img);

    try {
      const buffer = await fetchPage(book, page - 1);
      const url = URL.createObjectURL(new Blob([buffer], { type: 'image/webp' }));
      img.dataset.url = url;
      img.src = url;
      img.classList.add('is-loaded');
      prepareNext(book, page);
    } catch (error) {
      el.readerStage.innerHTML = `<p class="reader-missing">这一页没能解密（${esc(error.message)}），刷新页面试试。</p>`;
    }
  }

  /* 直接用链接打开阅读页（或在阅读页刷新）时内存里还没有书目：
     先用手上记住的口令现场解一次索引；没有口令或解不开就回书架去解锁，
     而不是丢一个「不在书架里」的空阅读页。 */
  async function resolveBook(slug) {
    if (state.books.length) {
      const known = findBook(slug);
      if (known) return known;
    }
    const pass = state.pass || savedPass();
    if (pass) {
      try {
        const result = await unlockWith(pass);
        state.pass = pass;
        state.books = (result.data.books || []).slice();
        const book = findBook(slug);
        if (book) return book;
      } catch (error) {
        state.pass = '';
        forgetPass();
        el.gateStatus.textContent = '需要重新输入口令。';
      }
    }
    location.replace('#/shelf');
    return null;
  }

  async function openReader(slug) {
    state.route = { name: 'reader', slug };
    el.reader.hidden = false;
    el.shelf.hidden = true;
    el.gate.hidden = true;
    el.readerBook.textContent = slug;
    el.readerPage.textContent = '';

    const book = await resolveBook(slug);
    // 解析书目是异步的，期间用户可能已经离开阅读页
    if (state.route.name !== 'reader' || state.route.slug !== slug) return;

    if (!book) {
      el.readerStage.className = 'reader-stage is-single';
      el.readerStage.innerHTML = '<p class="reader-missing">这一本不在书架里，可能已经删掉了。</p>';
      return;
    }
    el.readerBook.textContent = book.title;

    const page = Math.min(Math.max(readFromHash(), 1), book.pages);
    if (mode() === 'scroll') await openScrollReader(book, page);
    else await openSingleReader(book, page);
  }

  function prepareNext(book, page) {
    if (page >= book.pages) return;
    fetchPage(book, page).catch(() => null);
  }

  async function step(delta) {
    const reading = state.reading;
    if (!reading) return;
    const next = reading.page + delta;
    if (next < 1 || next > reading.book.pages) return;
    if (mode() === 'scroll' && reading.jump) {
      reading.jump(next);
      el.readerPage.textContent = `${next} / ${reading.book.pages}`;
      return;
    }
    setPageHash(reading.book.slug, next);
    await openReader(reading.book.slug);
  }

  /* ---------- 事件 ---------- */

  function bind() {
    el.gateForm.addEventListener('submit', async (event) => {
      event.preventDefault();
      const pass = el.gatePass.value;
      if (!pass) {
        el.gateStatus.textContent = '请输入口令';
        return;
      }
      el.gateStatus.classList.remove('is-ok');
      el.gateStatus.textContent = '正在解密索引…';
      const submit = el.gateForm.querySelector('button[type="submit"]');
      submit.disabled = true;
      try {
        const result = await unlockWith(pass);
        rememberPass(pass);
        state.pass = pass;
        state.books = (result.data.books || []).slice();
        el.gatePass.value = '';
        el.gateStatus.classList.add('is-ok');
        el.gateStatus.textContent = '解锁成功';
        buildNav();
        if (location.hash === '' || location.hash === '#/' || location.hash === '#') location.hash = '#/shelf';
        else route();
      } catch (error) {
        el.gateStatus.textContent = error.message || '解锁失败';
        el.gatePass.select();
      } finally {
        submit.disabled = false;
      }
    });

    el.lock.addEventListener('click', () => {
      forgetPass();
      state.pass = '';
      state.books = [];
      state.pageCache.clear();
      el.gateStatus.textContent = '已锁定，并清除了这台设备上记住的口令。';
      el.gateStatus.classList.remove('is-ok');
      location.hash = '#/';
    });

    el.shelfQ.addEventListener('input', () => {
      state.q = el.shelfQ.value;
      renderShelf();
    });

    document.querySelector('.lib-sorts').addEventListener('click', (event) => {
      const button = event.target.closest('[data-order]');
      if (!button) return;
      state.order = button.dataset.order;
      document.querySelectorAll('.lib-sorts [data-order]').forEach((node) => {
        node.classList.toggle('is-on', node.dataset.order === state.order);
      });
      renderShelf();
    });

    if ('IntersectionObserver' in window) {
      new IntersectionObserver(
        (entries) => {
          if (entries.some((entry) => entry.isIntersecting)) renderNext();
        },
        { rootMargin: '600px 0px' }
      ).observe(el.shelfSentinel);
    }

    el.readerPrev.addEventListener('click', () => step(-1));
    el.readerNext.addEventListener('click', () => step(1));

    document.querySelector('.reader-mode').addEventListener('click', async (event) => {
      const button = event.target.closest('[data-mode]');
      if (!button || button.dataset.mode === mode()) return;
      setMode(button.dataset.mode, true);
      if (state.route.name !== 'reader') return;
      const page = state.reading ? state.reading.page : readFromHash();
      // 用路由里的 slug：hash 里的问号是 query，不能拿正则从 hash 里抠
      const slug = state.route.slug;
      state.reading = null;
      await openReader(slug);
      if (mode() === 'scroll' && state.reading && state.reading.jump && page > 1) state.reading.jump(page);
    });

    document.addEventListener('keydown', (event) => {
      if (state.route.name !== 'reader') return;
      if (event.target && /input|textarea/i.test(event.target.tagName)) return;
      if (event.key === 'ArrowRight' && mode() === 'single') {
        event.preventDefault();
        step(1);
      } else if (event.key === 'ArrowLeft' && mode() === 'single') {
        event.preventDefault();
        step(-1);
      } else if (event.key === 'Home') {
        event.preventDefault();
        el.readerStage.scrollTo({ top: 0, behavior: 'smooth' });
      }
    });

    // 单页模式下的左右滑动翻页
    let touchX = null;
    let touchY = null;
    el.readerStage.addEventListener('touchstart', (event) => {
      if (mode() !== 'single' || event.touches.length !== 1) return;
      touchX = event.touches[0].clientX;
      touchY = event.touches[0].clientY;
    }, { passive: true });
    el.readerStage.addEventListener('touchend', (event) => {
      if (touchX === null || mode() !== 'single') return;
      const dx = event.changedTouches[0].clientX - touchX;
      const dy = event.changedTouches[0].clientY - touchY;
      touchX = null;
      touchY = null;
      if (Math.abs(dx) < 48 || Math.abs(dx) < Math.abs(dy)) return;
      step(dx < 0 ? 1 : -1);
    }, { passive: true });

    window.addEventListener('hashchange', route);
  }

  function syncReaderControls() {
    document.querySelectorAll('.reader-mode [data-mode]').forEach((node) => {
      node.classList.toggle('is-on', node.dataset.mode === mode());
    });
  }

  async function boot() {
    bind();
    buildNav();
    syncReaderControls();
    const pass = savedPass();
    if (!pass) {
      route();
      return;
    }
    el.gateStatus.textContent = '正在用记住的口令解锁…';
    try {
      const result = await unlockWith(pass);
      state.pass = pass;
      state.books = (result.data.books || []).slice();
      route();
    } catch (error) {
      forgetPass();
      el.gateStatus.textContent = '记住的口令失效了，请重新输入。';
      route();
    }
  }

  boot();
})();
"""


def build() -> int:
    if not os.path.exists(BASE_CSS):
        raise SystemExit("缺少 assets/base.css")

    with open(BASE_CSS, encoding="utf-8", errors="replace") as fh:
        base = fh.read()

    os.makedirs(os.path.join(SITE, "assets"), exist_ok=True)
    with open(os.path.join(SITE, "assets", "main.css"), "w", encoding="utf-8") as fh:
        fh.write(base.rstrip() + "\n" + MAIN_CSS)

    with open(os.path.join(SITE, "assets", "app.js"), "w", encoding="utf-8") as fh:
        fh.write(APP_JS)

    with open(os.path.join(SITE, "index.html"), "w", encoding="utf-8") as fh:
        fh.write(HTML)

    # 加密页不入书签/搜索引擎
    nojekyll = os.path.join(SITE, ".nojekyll")
    with open(nojekyll, "w", encoding="utf-8") as fh:
        fh.write("")

    robots = os.path.join(SITE, "robots.txt")
    with open(robots, "w", encoding="utf-8") as fh:
        fh.write("User-agent: *\nDisallow: /\n")

    print("站点已生成：")
    for name in ("index.html", "robots.txt", "assets/main.css", "assets/app.js"):
        path = os.path.join(SITE, name)
        print(f"  {name:20s} {os.path.getsize(path) / 1024:.1f} KB")
    return 0


if __name__ == "__main__":
    raise SystemExit(build())
