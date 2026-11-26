# 从源文件夹重新对齐 site/pages 的目录名（一次性迁移，可重复执行）
import importlib.util, os, shutil, sys

HERE = os.path.dirname(os.path.abspath(__file__))
spec = importlib.util.spec_from_file_location("ic", os.path.join(HERE, "import-comics.py"))
ic = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ic)

PAGES = ic.PAGES
books = ic.gather_books()
print(f"源目录 {len(books)} 本")

# 1) 目标 slug：和 import-comics.py 的规则一致
used, plan = set(), {}
for index, (folder_name, folder, files) in enumerate(books, start=1):
    info = ic.parse_folder_name(folder_name)
    slug = ic.slugify(info["title"])
    if not slug:
        slug = f"comic-{index}"
    elif slug in used:
        slug = f"{slug}-{index}"
    used.add(slug)
    plan[slug] = (info, len(files))

# 2) 现有目录 → 页数
existing = {
    name: len([f for f in os.listdir(os.path.join(PAGES, name)) if f.endswith(".webp")])
    for name in os.listdir(PAGES)
    if os.path.isdir(os.path.join(PAGES, name))
}

# 3) 只用「页数唯一」的线索配对，配不上的宁可报警也不乱认
def unique_pages(pages, exclude):
    hits = [n for n, c in existing.items() if c == pages and n not in exclude]
    return hits[0] if len(hits) == 1 else None

assign, claimed = {}, set()
for slug, (info, count) in plan.items():
    if existing.get(slug) == count:
        assign[slug] = slug
        claimed.add(slug)

changed = True
while changed:
    changed = False
    for slug, (info, count) in plan.items():
        if slug in assign:
            continue
        hit = unique_pages(count, claimed)
        if hit:
            assign[slug] = hit
            claimed.add(hit)
            changed = True

print("\n计划：")
for slug, (info, count) in plan.items():
    print(f"  {slug:16s} <- {assign.get(slug, '(还缺)'):18s} {count:4d} 页  {info['title'][:34]}")

missing = [s for s in plan if s not in assign]
if missing:
    print(f"\n{len(missing)} 本对不上目录（页数不唯一或还没压缩），先别动")
    sys.exit(1)
if "--apply" not in sys.argv:
    print("\n（加 --apply 才会真的改名）")
    sys.exit(0)

# 4) 两阶段改名，避免同名互换时互相覆盖
temp = {}
for slug, src in assign.items():
    if src != slug:
        tmp = f"__tmp__{slug}"
        os.rename(os.path.join(PAGES, src), os.path.join(PAGES, tmp))
        temp[slug] = tmp
        print(f"改名 {src} -> {tmp}")
for slug, tmp in temp.items():
    dst = os.path.join(PAGES, slug)
    if os.path.isdir(dst):
        shutil.rmtree(os.path.join(PAGES, dst + ".__old__"), ignore_errors=True)
        os.rename(dst, dst + ".__old__")
    os.rename(os.path.join(PAGES, tmp), dst)
    print(f"落位 {tmp} -> {slug}")

for leftover in [n for n in os.listdir(PAGES) if n.endswith(".__old__")]:
    shutil.rmtree(os.path.join(PAGES, leftover))
    print(f"清理 {leftover}")

print("\n完成")
