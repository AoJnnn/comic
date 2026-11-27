# -*- coding: utf-8 -*-
"""一次性：把 generate-site.py 里的 APP_JS 改成「阅读页不依赖内存书目」的版本。

原来 route() 只在内存里已有书目（解锁过、或解锁流程刚跑完）时才打开阅读页，
直接刷新 / 用链接打开 #/read/<slug> 会落到「这一本不在书架里，可能已经删掉了」。
这里做三处修改：

1. parseRoute()：把 ?page=N 从 slug 里剥掉
2. openReader()：先 await resolveBook(slug)，resolveBook 会用手上记住的口令现场解索引，
   没有口令就直接跳回 #/shelf 去解锁
3. route()：阅读页不再要求 unlocked；离开阅读页时清空 stage

改完手工 review，再跑 generate-site.py 与测试脚本。
"""

import io
import os
import sys

PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "generate-site.py")

OLD_PARSE = """    if (raw.startsWith('read/')) return { name: 'reader', slug: decodeURIComponent(raw.slice(5)) };"""

NEW_PARSE = """    if (raw.startsWith('read/')) {
      // `#/read/comic-15?page=17`：页码参数属于 query，不是 slug 的一部分
      const slug = decodeURIComponent(raw.slice(5).split(/[?#]/)[0]);
      return { name: 'reader', slug };
    }"""

OLD_VISIBILITY = """    el.reader.hidden = state.route.name !== 'reader' || !unlocked;"""

NEW_VISIBILITY = """    el.reader.hidden = state.route.name !== 'reader';"""

OLD_OPEN = """  async function openReader(slug) {
    const book = findBook(slug);
    state.route = { name: 'reader', slug };
    el.reader.hidden = false;
    el.shelf.hidden = true;
    el.gate.hidden = true;
    el.readerBook.textContent = book ? book.title : slug;
    el.readerPage.textContent = '';

    if (!book) {"""

NEW_OPEN = """  /* 直接用链接打开阅读页（或在阅读页刷新）时内存里还没有书目：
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

    if (!book) {"""

OLD_AFTER_CHECK = """      el.readerStage.innerHTML = '<p class="reader-missing">这一本不在书架里，可能已经删掉了。</p>';
      return;
    }

    const page = Math.min(Math.max(readFromHash(), 1), book.pages);"""

NEW_AFTER_CHECK = """      el.readerStage.innerHTML = '<p class="reader-missing">这一本不在书架里，可能已经删掉了。</p>';
      return;
    }
    el.readerBook.textContent = book.title;

    const page = Math.min(Math.max(readFromHash(), 1), book.pages);"""

OLD_LEAVE = """      el.shelf.hidden = false;
      el.reader.hidden = true;
      el.gate.hidden = true;
      el.shelfLead.textContent ="""

NEW_LEAVE = """      el.shelf.hidden = false;
      el.reader.hidden = true;
      el.gate.hidden = true;
      // 阅读器内容藏着时仍会撑高页面：离开阅读页就清空，回来后按 hash 里的页码重开
      if (el.readerStage.childElementCount) {
        clearStage();
        state.reading = null;
      }
      el.shelfLead.textContent ="""

EDITS = [
    ("parseRoute", OLD_PARSE, NEW_PARSE),
    ("reader visibility", OLD_VISIBILITY, NEW_VISIBILITY),
    ("openReader", OLD_OPEN, NEW_OPEN),
    ("openReader title", OLD_AFTER_CHECK, NEW_AFTER_CHECK),
    ("route leave", OLD_LEAVE, NEW_LEAVE),
]


def main() -> int:
    with io.open(PATH, encoding="utf-8") as fh:
        text = fh.read()

    for label, old, new in EDITS:
        count = text.count(old)
        if count != 1:
            print(f"!! {label}: 期望出现 1 次，实际 {count} 次")
            return 1
        text = text.replace(old, new)
        print(f"ok {label}")

    with io.open(PATH, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)

    import ast

    ast.parse(text)
    print("语法检查通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
