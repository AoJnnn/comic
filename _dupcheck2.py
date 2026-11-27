import os, hashlib
SRC = r"D:\AllThing\Pictures\comic"
EXTS = {".webp", ".jpg", ".jpeg", ".png"}

def hashes(path, exts):
    h = hashlib.sha256()
    files = sorted(f for f in os.listdir(path) if os.path.splitext(f)[1].lower() in exts)
    for f in files:
        with open(os.path.join(path, f), "rb") as fh:
            h.update(hashlib.sha256(fh.read()).digest())
    return h.hexdigest(), len(files)

srcs = []
for name in sorted(os.listdir(SRC)):
    p = os.path.join(SRC, name)
    if not os.path.isdir(p):
        continue
    sig, n = hashes(p, EXTS)
    srcs.append((sig, n, name))

# 单独统计每个源里各张图的哈希（用于逐张比对，忽略压缩差异不可能，但页数是能对上的）
from collections import Counter
pagecount = Counter(n for _, n, _ in srcs)
print("页数分布（重复的页数才值得注意）:")
for n, c in sorted(pagecount.items()):
    if c > 1:
        print(f"  {n} 页 × {c}")
for sig, n, name in srcs:
    if n == 35:
        print(f"  35 页: {name}")

# 图书馆里还剩哪些目录，页数是多少
pages = r"D:\AllThing\Documents\program\comic\site\pages"
lib = {}
for d in sorted(os.listdir(pages)):
    p = os.path.join(pages, d)
    if os.path.isdir(p):
        lib[d] = len([f for f in os.listdir(p) if f.endswith(".webp")])
import json
print("\n库内 31 本页数:")
for d, n in sorted(lib.items(), key=lambda kv: kv[1]):
    print(f"  {n:4d}  {d}")
