# -*- coding: utf-8 -*-
"""把漫画源文件夹导入仓库并压缩图片

源目录：D:/AllThing/Pictures/comic/<漫画文件夹>/*.webp

产物：
comic/site/pages/<书 slug>/p001.webp ...   压缩后的图片（宽 ≤1600，质量 78）
comic/meta.json                            书目元数据；新书自动登记，已有的标签/评价不会被覆盖

用法
----
python import-comics.py                 # 增量导入：只处理还没有 pages 目录的书
python import-comics.py --force         # 全部重新压缩
python import-comics.py --dry-run       # 只看会做什么
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import time
from datetime import date

try:
    from PIL import Image
except ImportError:  # pragma: no cover
    print("需要 Pillow：pip install pillow")
    raise

ROOT = os.path.dirname(os.path.abspath(__file__))
SRC = r"D:\AllThing\Pictures\comic"
# 文件夹名解析的人工修正（按字节稳定，不依赖顺序）
OVERRIDES = {
    # 括号在末尾 / 格式不规则的少数几本，靠规则拆不准，单独写死。
    # `[社团 (作者)]` 和 `[社团(作者)]` 现在都能自动拆，所以这里只剩这几本。
    "ドM裡規模女子が拘束百合えっちで女同士の良さを教え込まれちゃう本": {
        "title": "ドM裡規模女子が拘束百合えっちで女同士の良さを教え込まれちゃう本",
        "circle": "",
        "author": "",
    },
    "喜欢百合的女孩子，玩做什么都行的国王游戏，结果是～～～": {
        "title": "喜欢百合的女孩子，玩做什么都行的国王游戏，结果是～～～",
        "circle": "まぐろシャイニング",
        "author": "",
    },
}
PAGES = os.path.join(ROOT, "site", "pages")
META = os.path.join(ROOT, "meta.json")

MAX_WIDTH = 1600
QUALITY = 78
IMAGE_EXTS = {".webp", ".jpg", ".jpeg", ".png", ".gif", ".bmp"}
# 整段没有 ASCII 的书名会被兜底成 comic-N 这类目录名
GENERIC_SLUGS = {"comic", "m", "av"}


def is_generic(slug: str) -> bool:
    """comic-12 这类是按文件夹序号兜底的名字，m / av / comic 是旧版本留下的名字。"""
    if slug in GENERIC_SLUGS:
        return True
    return slug.startswith("comic-") and slug.rsplit("-", 1)[1].isdigit()
# 以前用「comic」「m-m」做兜底名留下的旧目录 → 新名字（中文标题现在用 comic-序号）
RENAMED = {"comic": "comic-1", "m-m": "m"}

# 文件夹名里这些括注是「来源 / 版本」信息，不属于标题
MAG_INFO = re.compile(r"\[中国翻訳\]|\[無修正\]|\[DL版\]|\[Digital\]|\[禁漫去碼\]|\[不可視漢化組\]|\[汉化\].*$")


def slugify(name: str) -> str:
    """ASCII 书名做 kebab；中文/日文/表情符号等整段没有 ASCII 时返回空串，交给调用方兜底。"""
    text = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")
    return text


def parse_folder_name(name: str) -> dict:
    """从文件夹名里猜社团与标题：`[社团 (作者)] 标题 (原作)` 或 `标题 [社团 (作者)]`。"""
    text = MAG_INFO.sub("", name).strip()
    text = re.sub(r"\s+", " ", text)
    for key, fixed in OVERRIDES.items():
        if key in text:
            return {"source": "", **fixed}

    circle = ""
    author = ""
    title = text

    # 括号符号不配对（`霜降りまぐろ] ...`）时先补一个左括号
    cleaned = text
    if cleaned.count("]") > cleaned.count("["):
        cleaned = "[" + cleaned
    elif cleaned.count("[") > cleaned.count("]"):
        cleaned = cleaned + "]"

    open_idx = cleaned.find("[")
    close_idx = cleaned.rfind("]")

    if open_idx >= 0 and close_idx > open_idx:
        bracket = cleaned[open_idx + 1 : close_idx]
        before = cleaned[:open_idx].strip()
        after = cleaned[close_idx + 1 :].strip()
        name_part = re.match(r"^([^()（）]+?)\s*[（(]([^()（）]+)[)）]$", bracket.strip())
        if name_part:
            circle = name_part.group(1).strip()
            author = name_part.group(2).strip()
        else:
            circle = bracket.strip()
            # 括号里的 (作者) 也顺手拆出来
            inner = re.match(r"^(.*?)\s*[（(]([^()（）]+)[)）]$", circle)
            if inner and len(inner.group(1)) > 1:
                circle = inner.group(1).strip()
                author = inner.group(2).strip()
            elif "(" in circle or "（" in circle:
                # 嵌套括号的兜底：`[社团 (作者(备注))]` 按第一个括号切
                left, _sep, right = re.split(r"([（(])", circle, maxsplit=1)
                if right:
                    circle = left.strip()
                    author = right.strip().strip("（）()").strip()
        # 括号组在开头 → 社团；在结尾 → 标题在前、社团在后
        title = (before or after).strip()
        if before and after:
            # 标题取较长的一段；长度接近时按「社区习惯」把括号组当社团
            title = before if len(before) >= len(after) else after
        # 标题以括号开头（`[原作]标题` 拆完剩 `(オリジナル) 3`）时，
        # 把开头的括号段并进标题，别让它被下面的「来源」逻辑吃掉
        head = re.match(r"^[(（]([^()（）]+)[)）]\s*(\S.*)$", title)
        if head:
            title = f"{head.group(1).strip()} {head.group(2).strip()}"

        # 标题以括号段结尾、后面还跟着序号（`百合乱暴される淫魔(オリジナル) 3`）时，
        # 括号只是标题的一部分，不能当「原作」剥掉
        source = ""
        if not re.search(r"[)）]\s*\d+\s*$", title):
            src = re.search(r"[(（]([^()（）]+)[)）]\s*_?$", title)
            if src:
                source = src.group(1).strip()
                title = title[: src.start()].strip()

    # `标题(原作) 3` 这种序号要留着：只去掉「来源」重复出现的那一段
    if source:
        dup = f"({source})"
        if title.endswith(dup):
            title = title[: -len(dup)].strip()
        title = re.sub(r"^[(（]" + re.escape(source) + r"[)）]?", "", title).strip()

    title = title.strip(" _")
    # 统一全角括号/冒号，去掉标题里残留的成对圆圈符号
    title = title.replace("（", "(").replace("）", ")")
    title = title.strip(" _")
    circle = circle.strip()
    author = author.strip()
    # 社团本身就是作者个人时（`[関谷あさみ]`、`[白玉もち]`），只留社团名
    if circle and author and circle == author:
        author = ""
    return {
        "title": title or text,
        "circle": circle,
        "author": author,
        "source": source,
    }


def gather_books() -> list[tuple[str, str, list[str]]]:
    books = []
    for entry in sorted(os.listdir(SRC)):
        folder = os.path.join(SRC, entry)
        if not os.path.isdir(folder):
            continue
        files = []
        for base, _dirs, names in os.walk(folder):
            for name in names:
                if os.path.splitext(name)[1].lower() in IMAGE_EXTS:
                    files.append(os.path.join(base, name))
        files.sort()
        books.append((entry, folder, files))
    return books


def source_page_count(name: str) -> int:
    """源文件夹里有多少张图（递归）。"""
    total = 0
    for _base, _dirs, names in os.walk(os.path.join(SRC, name)):
        total += sum(1 for n in names if os.path.splitext(n)[1].lower() in IMAGE_EXTS)
    return total


def claim_sources(folder_names: list[str]) -> list[str]:
    """把「靠标题精确匹配就能认领」的源文件夹先占掉，返回被占用的文件夹名列表。

    comic-N 只能认领剩下没人要的源；否则 `02`（百合乱暴される淫魔02）会被 comic-10 抢走。
    """
    claimed = []
    for name in folder_names:
        title_slug = slugify(parse_folder_name(name)["title"])
        if title_slug and title_slug not in RENAMED and title_slug != "m-m":
            claimed.append(name)
    return claimed


# slug → 源文件夹（文件夹名的开头，够唯一即可）。
# 早期导入时 slug 是按位次瞎兜底出来的（`comic-N`），跟书名根本对不上；
# 这张表是用「首页 dhash 比对」逐本认出来的，全部 distance 0~1，可以直接查。
SLUG_SOURCES = {
    "02": "[ハウス栽培もち (白玉もち)] 百合乱暴される淫魔02",
    "3": "[白玉もち(白玉もち)]百合乱暴される淫魔(オリジナル) -3",
    "av": "[餅犬製作所 (浅貝もっちぬ)] AV女優さやか 人格矯正記録",
    "m": "M竟在我身边 [ツナ三度 (まぐろシャイニング)]",
    "game-girls": "[xyomouse(雁)] 下空少女 GAME Girls",
    "tempt-throb": "[台北人(虫ハラ)]Tempt & Throb",
    "cr-ssi-k": "[霜降りまぐろ] cr●ssi●k 配信部屋でお泊まりお仕置き百合えっち",
    "comic-1": "(Comic1☆24)[えんどれすぱすた(元宵)]ご都合ロッカーでヘルタと××",
    "comic-4": "[xyomouse(雁)] 下空少女 〜二人の戯れ〜",
    "comic-5": "[xyomouse(雁)] 下空少女 クトゥルフの深淵",
    "comic-9": "[きらいなのみもの (泣きえくぼ)] よいこのおなにー",
    "comic-10": "[白玉もち(白玉もち)]百合乱暴される淫魔(オリジナル)-2",
    "comic-13": "[小柴胡] 误入奇怪的兼职",
    "comic-14": "[彩虹サンデー (Chipcat)] 櫥窗少女",
    "comic-15": "[彩虹サンデー (Chipcat)] 白花与蚕",
    "comic-16": "[慈堂莉桜奈] シスターコネクタ",
    "comic-17": "[放課後青春騎士(プラム)]天才×アライグマ×オオカミ",
    "comic-18": "[猫の抹茶パフェ (ちょうせつ)] 美味的女僕小祥接受了這份工作",
    "comic-19": "[白玉もち(白玉もち)]百合乱暴される淫魔(オリジナル)-1",
    "comic-20": "[白玉もち(白玉もち)]百合乱暴される淫魔(オリジナル) -3",
    "comic-21": "[蜂蜜庭園 (柊ハニカ)] ヴィーニャちゃん逃げられない!",
    "comic-22": "[蜂蜜庭園 (柊ハニカ)] 電流マッサージなんかでイくわけないじゃないですか",
    "comic-23": "[関谷あさみ] ラフスケッチ",
    "comic-24": "[雨糸] 兔耳猫尾夹心论",
    # 首页撞图，按第 2、3 页比对才认出来（distance 0）
    "comic-26": "[餅犬製作所 (浅貝もっちぬ)] アクメ姫とオタク君の毒林檎",
    "comic-27": "[餅犬製作所 (浅貝もっちぬ)] 玩具少女 無限絶頂に哭く",
    "comic-28": "[餅犬製作所 (淺貝もっちぬ)] 不感少女がおじさんに負けた日",
    "comic-30": "变成活泼又可爱的女孩子♀吧 [あむぁいおかし製作所",
    "comic-31": "喜欢百合的女孩子，玩做什么都行的国王游戏，结果是～～～ [まぐろシャイニング]",
    # 标题 slugify 后是 "m"，会和 `M竟在我身边…` 撞，单独给一个稳定 slug
    "comic-dm": "ドM裡規模女子が拘束百合えっちで女同士の良さを教え込まれちゃう本",
}
# `ドM裡規模女子…` 的标题 slugify 后也是 `m`，会和 `M竟在我身边…` 撞；
# 它没进 SLUG_SOURCES，交给下面的排序兜底。
SLUG_SKIP = {"ドM裡規模女子が拘束百合えっちで女同士の良さを教え込まれちゃう本"}


def folder_by_prefix(prefix: str, folder_names: list[str]) -> str | None:
    for name in folder_names:
        if name.startswith(prefix):
            return name
    return None


def slug_for_folder(folder_name: str, folder_names: list[str]) -> str | None:
    """这个源文件夹已经对应哪个 slug（按 SLUG_SOURCES 反查）。

    导入时必须以它为准，否则同一个文件夹会被压成新目录，越导越多。
    """
    for slug, prefix in SLUG_SOURCES.items():
        if folder_by_prefix(prefix, folder_names) == folder_name:
            return slug
    return None


def parse_by_slug(
    slug: str, folder_names: list[str], guess: bool = False, pages: int | None = None
) -> dict:
    """压缩目录名（slug）可能和文件夹名不同，这里反查最接近的那个文件夹名。

    查找顺序：
      0. SLUG_SOURCES 里显式写死的（早期 slug 是瞎兜底出来的，只能查表）
      1. slug 与某个文件夹解析出的标题完全一致（有 ASCII 的书名都能走到这一步）
      2. `标题-序号` 形式；书名本身以数字结尾（`楓と鈴2` → `2`）时用页数裁掉这种误判
      3. 剩下「整段没有 ASCII」的书名按页数认领，最后才瞎猜
    pages 是压缩目录里实际有多少页，传进来才能做第 2、3 步的页数校验。
    """
    if slug in SLUG_SOURCES:
        name = folder_by_prefix(SLUG_SOURCES[slug], folder_names)
        if name:
            return parse_folder_name(name)

    for name in folder_names:
        guess_title = slugify(parse_folder_name(name)["title"])
        if guess_title == slug and slug not in RENAMED and slug != "m-m":
            return parse_folder_name(name)

    numbered = []
    for name in folder_names:
        info = parse_folder_name(name)
        info["pages"] = source_page_count(name)
        guess_title = slugify(info["title"])
        # 带栏头的 `M竟在我身边 [ツナ三度 …] 彼女が…`：标题前面的那段才是书名
        edge = name.strip()
        head_slug = ""
        if not edge.startswith("[") and not edge.startswith("(（"):
            head = re.split(r"\s*[\[(（]", edge, maxsplit=1)[0].strip()
            head_slug = slugify(head) if head else ""
            if head and len(head) > 1 and slug.startswith(head_slug + "-") and slug[len(head_slug) + 1 :].isdigit():
                # `m-29`：旧名字 `M竟在我身边 …` 重名时加了序号后缀
                return parse_folder_name(name)
        if slug == head_slug and pages is not None and info["pages"] == pages:
            return parse_folder_name(name)
        if not guess_title or not slug.startswith(guess_title + "-"):
            continue
        if not slug[len(guess_title) + 1 :].isdigit():
            continue
        if pages is not None and info["pages"] != pages:
            # 页数对不上：slug 里的数字只是书名自带的（`百合乱暴される淫魔02` 之类）
            continue
        numbered.append(info)

    if numbered:
        if len(numbered) == 1:
            return numbered[0]
        matching = [info for info in numbered if pages is not None and info["pages"] == pages]
        if len(matching) == 1:
            return matching[0]

    if slug.startswith("comic-") and slug.rsplit("-", 1)[1].isdigit():
        # 走到这里说明 SLUG_SOURCES 没收录（新出现的目录）：按页数从「没有 ASCII 标题」
        # 的书里认一本没人要的。
        plain = []
        for name in folder_names:
            info = parse_folder_name(name)
            if slugify(info["title"]) or name in SLUG_SKIP:
                continue
            info = dict(info)
            info["name"] = name
            info["pages"] = source_page_count(name)
            plain.append(info)
        if pages is not None:
            claimed = claim_sources(folder_names)
            candidates = [info for info in plain if info["pages"] == pages and info["name"] not in claimed]
            if candidates:
                return candidates[0]

    if guess:
        candidates = []
        for name in folder_names:
            info = parse_folder_name(name)
            if slugify(info["title"]):
                continue
            info = dict(info)
            info["pages"] = source_page_count(name)
            candidates.append((name, info))
        if pages is not None:
            matching = [info for _, info in candidates if info["pages"] == pages]
            if len(matching) == 1:
                return matching[0]
        if slug.startswith("comic-") and candidates:
            n = max(1, int(slug.rsplit("-", 1)[1]))
            return candidates[(n - 1) % len(candidates)][1]
        if candidates:
            return candidates[0][1]

    return {"source": "", "title": slug, "circle": "", "author": ""}


def compress_one(src: str, dst: str) -> int:
    with Image.open(src) as im:
        im = im.convert("RGB") if im.mode not in ("RGB", "L") else im
        if im.width > MAX_WIDTH:
            height = round(im.height * MAX_WIDTH / im.width)
            im = im.resize((MAX_WIDTH, height), Image.LANCZOS)
        os.makedirs(os.path.dirname(dst), exist_ok=True)
        im.save(dst, "WEBP", quality=QUALITY, method=6)
    return os.path.getsize(dst)


def load_meta() -> dict:
    if os.path.exists(META):
        with open(META, encoding="utf-8") as fh:
            return json.load(fh)
    return {"version": 1, "tags": [], "books": []}


def save_meta(meta: dict) -> None:
    meta["books"].sort(key=lambda b: (b.get("order", 0), b["title"]))
    with open(META, "w", encoding="utf-8") as fh:
        json.dump(meta, fh, ensure_ascii=False, indent=2)
        fh.write("\n")


def rebuild_meta() -> int:
    """按 site/pages 下已压缩好的目录重建 meta.json（不重新压缩）。
    已存在的条目保留人工填的 tags / rating / note，只刷新标题、社团、作者、页数。"""
    if not os.path.isdir(PAGES):
        print(f"还没有压缩结果：{PAGES}")
        return 1

    old = {}
    if os.path.exists(META):
        with open(META, encoding="utf-8") as fh:
            old = {b["slug"]: b for b in json.load(fh).get("books", [])}

    slugs = sorted(
        name for name in os.listdir(PAGES) if os.path.isdir(os.path.join(PAGES, name))
    )
    folder_names = sorted(os.listdir(SRC)) if os.path.isdir(SRC) else []

    books = []
    for slug in slugs:
        if slug in RENAMED:
            # 旧的兜底目录（comic / m-m）已经换成新名字，残留的跳过
            continue
        folder = os.path.join(PAGES, slug)
        pages = [n for n in os.listdir(folder) if n.endswith(".webp")]
        size = sum(os.path.getsize(os.path.join(folder, n)) for n in pages)
        record = dict(old.get(slug) or {})
        record.setdefault("slug", slug)
        # 标题/社团/作者：解析出的优先，解析不出来就用旧值
        info = parse_by_slug(slug, folder_names, guess=is_generic(slug), pages=len(pages))
        record["title"] = info.get("title") or record.get("title") or slug
        record["circle"] = info["circle"] if "circle" in info else record.get("circle", "")
        record["author"] = info["author"] if "author" in info else record.get("author", "")
        record["source"] = info["source"] if "source" in info else record.get("source", "")
        record.setdefault("tags", [])
        record.setdefault("rating", 0)
        record.setdefault("note", "")
        record.setdefault("nsfw", True)
        record.setdefault("added", date.today().isoformat())
        record.setdefault("order", 0)
        record["pages"] = len(pages)
        record["sizeMB"] = round(size / 1024 / 1024, 1)
        books.append(record)

    meta = {"version": 1, "tags": [], "books": books}
    save_meta(meta)
    print(f"meta.json 已重建：{len(books)} 本 / {sum(b['pages'] for b in books)} 页")
    for book in books:
        print(f"  {book['slug']:28s} {book['pages']:4d} 页  {book['title'][:30]}")
    return 0


TAGS_JSON = os.path.join(ROOT, "site", "tags.json")


def sync_tags() -> int:
    """把 site/tags.json 里人工填的内容合并进 meta.json。

    tags.json 的形式（键就是 site/pages 下的目录名，也就是网址里的 slug）：

        {
          "comic-15": {"tags": ["百合", "日常"], "rating": 8.5, "author": "Chipcat",
                       "circle": "彩虹サンデー", "note": "第 3 卷"},
          "02": {"tags": ["百合"]}
        }

    只合并写了的字段（tags / rating / author / circle / title / note），没写的回到默认值
    （空标签、评分 0、空作者…）：tags.json 是这几个字段的唯一事实来源，
    --rebuild-meta 负责重建书名/社团，两边不打架。
    """
    if not os.path.exists(TAGS_JSON):
        print(f"没有 {TAGS_JSON}，先建一个（格式见 README）")
        return 1
    if not os.path.exists(META):
        print(f"还没有 {META}，先跑一次 import-comics.py")
        return 1

    with open(TAGS_JSON, encoding="utf-8") as fh:
        manual = json.load(fh)
    if not isinstance(manual, dict):
        print('tags.json 顶层应该是对象：{ "slug": { ... } }')
        return 1

    with open(META, encoding="utf-8") as fh:
        meta = json.load(fh)

    known = {book["slug"]: book for book in meta.get("books", [])}
    fields = ("tags", "rating", "author", "circle", "title", "note")
    defaults = {"tags": [], "rating": 0, "author": "", "circle": "", "title": "", "note": ""}
    changed = 0
    unknown = []
    # 只看 tags.json，正文由 --rebuild-meta 维护。这里把「slug 没写某个字段」理解为
    # 「这个字段不想要了」，回到默认值——否则表格里清空标签/评分永远不生效。
    # 书名和社团只允许 tags.json 覆盖，没写就保留 meta 里从文件夹解析出来的值，
    # 免得只填了标签就把书名清空。
    # 书名、社团、作者由文件夹名解析出来，只有 tags.json 里明确写了才覆盖；
    # 其余（tags / rating / note）没写就回默认值，否则表格里清空永远不生效。
    override_only = ("title", "circle", "author")
    for slug, book in known.items():
        values = manual.get(slug) or {}
        if not isinstance(values, dict):
            values = {}
        touched = False
        for field in fields:
            if field in values and values[field] is not None:
                if field == "tags":
                    fresh = [str(t).strip() for t in values[field] if str(t).strip()]
                elif field == "rating":
                    value = float(values[field])
                    # 0 分保持整数 0，免得 meta.json 里出现 0 -> 0.0 的无意义改动
                    fresh = 0 if value == 0 else round(value, 1)
                else:
                    fresh = values[field]
                # 写了空字符串等于「没写」：从文件夹名解析出来的值得保留
                if field in override_only and not str(fresh).strip():
                    continue
            elif field in override_only:
                continue
            else:
                fresh = defaults[field]
            if book.get(field) != fresh:
                book[field] = fresh
                touched = True
        if touched:
            changed += 1
            print(f"  {slug:28s} {str(book.get('title') or '')[:26]}")
    for slug in manual:
        if slug.startswith("_"):
            continue
        if slug not in known:
            unknown.append(slug)

    save_meta(meta)
    print(f"tags.json 已合并：{changed} 本有更新，共 {len(known)} 本")
    if unknown:
        print("!! 这些 slug 不在 meta.json 里（拼错了？）：" + ", ".join(unknown))
        return 1
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="已有图片也重新压缩")
    ap.add_argument(
        "--only",
        action="append",
        default=[],
        metavar="SLUG",
        help="只重压指定的书（可重复）；换图后页数没变也能强制重压",
    )
    ap.add_argument("--rebuild-meta", action="store_true", help="按压缩好的目录重建 meta.json")
    ap.add_argument("--sync-tags", action="store_true", help="把 site/tags.json 里人工填的标签/作者/评分合并进 meta.json")
    ap.add_argument("--dry-run", action="store_true")
    args = ap.parse_args()

    if args.sync_tags:
        return sync_tags()
    if args.rebuild_meta:
        return rebuild_meta()

    if not os.path.isdir(SRC):
        print(f"找不到源目录 {SRC}")
        return 1

    meta = load_meta()
    known = {b["slug"]: b for b in meta["books"]}
    used_slugs = set(known)

    books = gather_books()
    print(f"源目录共 {len(books)} 本书")

    total_bytes = 0
    total_pages = 0
    started = time.time()

    for index, (folder_name, folder, files) in enumerate(books, start=1):
        info = parse_folder_name(folder_name)
        mapped = slug_for_folder(folder_name, [b[0] for b in books])
        slug = mapped or slugify(info["title"])
        if not slug:
            # 中文/日文整段没有 ASCII：用 comic-序号，序号固定跟着文件夹排序走
            slug = f"comic-{index}"
        if not mapped and slug in used_slugs:
            rec = known.get(slug)
            same = bool(rec) and (
                rec.get("title") == info["title"] or int(rec.get("pages") or -1) == len(files)
            )
            if not same:
                # 撞了别人的目录名（比如新的 comic-17 已经存在）：加序号，绝不覆盖
                base = slug
                bump = 2
                while f"{base}-{bump}" in used_slugs:
                    bump += 1
                slug = f"{base}-{bump}"

        target_dir = os.path.join(PAGES, slug)
        existing = 0
        if os.path.isdir(target_dir):
            existing = len([n for n in os.listdir(target_dir) if n.endswith(".webp")])

        if args.only and slug not in args.only:
            continue
        force_this = args.force or slug in args.only
        skippable = (not force_this) and existing == len(files) and existing > 0
        if skippable:
            size = sum(os.path.getsize(os.path.join(target_dir, n)) for n in os.listdir(target_dir) if n.endswith(".webp"))
            pages = existing
            print(f"[{index}/{len(books)}] 跳过（已导入）{info['title'][:30]} · {pages} 页")
        else:
            if not files:
                print(f"[{index}/{len(books)}] 空文件夹，跳过：{folder_name}")
                continue
            if args.dry_run:
                print(f"[{index}/{len(books)}] 将导入 {info['title'][:30]} · {len(files)} 页")
                continue
            if os.path.isdir(target_dir):
                for name in os.listdir(target_dir):
                    os.remove(os.path.join(target_dir, name))
            size = 0
            for n, src in enumerate(files, start=1):
                dst = os.path.join(target_dir, f"p{n:03d}.webp")
                size += compress_one(src, dst)
                print(f"    · p{n:03d} {size / 1024 / 1024:.1f} MB 累计", flush=True)
            pages = len(files)
            print(f"[{index}/{len(books)}] 导入 {info['title'][:30]} · {pages} 页 · {size / 1024 / 1024:.1f} MB", flush=True)

        record = known.get(slug) or {
            "slug": slug,
            "title": info["title"],
            "circle": info["circle"],
            "author": info["author"],
            "source": info["source"],
            "tags": [],
            "rating": 0,
            "note": "",
            "nsfw": True,
            "added": date.today().isoformat(),
            "order": 0,
        }
        # 标题/社团只在首次登记时写入，之后允许人工改
        if slug not in used_slugs:
            record["title"] = info["title"]
            record["circle"] = info["circle"]
            record["author"] = info["author"]
            record["source"] = info["source"]
        record["pages"] = pages
        record["sizeMB"] = round(size / 1024 / 1024, 1)
        known[slug] = record
        used_slugs.add(slug)
        total_bytes += size
        total_pages += pages

    if args.dry_run:
        return 0

    meta["books"] = list(known.values())
    save_meta(meta)

    total_pages = sum(int(b.get("pages") or 0) for b in meta["books"])
    total_bytes = sum(float(b.get("sizeMB") or 0) for b in meta["books"]) * 1024 * 1024
    print(
        f"\n完成：{len(meta['books'])} 本 / {total_pages} 页 / "
        f"{total_bytes / 1024 / 1024:.1f} MB，用时 {time.time() - started:.0f}s"
    )
    print(f"元数据：{META}（标签、评分、备注请直接编辑这个文件的 books[].tags / rating / note）")
    return 0


if __name__ == "__main__":
    sys.exit(main())
