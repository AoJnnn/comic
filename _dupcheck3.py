import os, hashlib
SRC = r"D:\AllThing\Pictures\comic"
EXTS = {".webp", ".jpg", ".jpeg", ".png"}
pages = r"D:\AllThing\Documents\program\comic\site\pages"

def first_page_hash(path, exts):
    files = sorted(f for f in os.listdir(path) if os.path.splitext(f)[1].lower() in exts)
    if not files:
        return None, 0
    with open(os.path.join(path, files[0]), "rb") as fh:
        return hashlib.sha256(fh.read()).hexdigest()[:16], len(files)

# 源里两个 47 页的文件夹，看它们首页是否相同
print("== 源里所有 47 页文件夹 ==")
for name in sorted(os.listdir(SRC)):
    p = os.path.join(SRC, name)
    if os.path.isdir(p):
        h, n = first_page_hash(p, EXTS)
        if n == 47:
            print(f"  {n} 页 首页={h}  {name}")

print("\n== 库里 47 页的 ==")
for d in sorted(os.listdir(pages)):
    p = os.path.join(pages, d)
    if os.path.isdir(p):
        h, n = first_page_hash(p, {".webp"})
        if n == 47:
            print(f"  {n} 页 首页={h}  {d}")

# comic-20 已删，用 packs 里的残留检查
print("\n== comic-20 / 3 相关 ==")
print("site/pages/comic-20 存在:", os.path.isdir(os.path.join(pages, "comic-20")))
print("site/packs/comic-20.pack 存在:", os.path.exists(os.path.join(ROOT := os.path.dirname(pages), "packs", "comic-20.pack")))
