"""一次性：去掉 generate-site.py 里 __DBG_* 调试钩子（保留真正的修复）。"""

import io
import os
import sys

PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "generate-site.py")

EDITS = [
    (
        "route hook",
        "      const slug = decodeURIComponent(raw.slice(5).split(/[?#]/)[0]);\n      window.__DBG_ROUTE__ = { raw, slug };\n",
        "      const slug = decodeURIComponent(raw.slice(5).split(/[?#]/)[0]);\n",
    ),
    (
        "open hook",
        "    el.readerPage.textContent = '';\n    window.__DBG_OPEN__ = { slug, pass: !!state.pass, books: state.books.length };\n",
        "    el.readerPage.textContent = '';\n",
    ),
    (
        "resolve hook",
        "    // 解析书目是异步的，期间用户可能已经离开阅读页\n    window.__DBG_RESOLVED__ = { slug, book: book ? book.title : null, books: state.books.length, pass: !!state.pass };\n",
        "    // 解析书目是异步的，期间用户可能已经离开阅读页\n",
    ),
]


def main() -> int:
    with io.open(PATH, encoding="utf-8") as fh:
        text = fh.read()
    for label, old, new in EDITS:
        if text.count(old) != 1:
            print(f"!! {label}: 期望 1 次，实际 {text.count(old)} 次")
            return 1
        text = text.replace(old, new)
        print(f"ok {label}")
    if "__DBG" in text:
        print("!! 还残留 __DBG")
        return 1
    with io.open(PATH, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    import ast

    ast.parse(text)
    print("语法检查通过")
    return 0


if __name__ == "__main__":
    sys.exit(main())
