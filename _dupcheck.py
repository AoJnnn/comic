import os, hashlib
SRC = r"D:\AllThing\Pictures\comic"
EXTS = {".webp", ".jpg", ".jpeg", ".png"}
def book_sig(path):
    """把整本书所有图片的内容哈希串联，作为这本书的指纹。"""
    h = hashlib.sha256()
    files = sorted(f for f in os.listdir(path) if os.path.splitext(f)[1].lower() in EXTS)
    for f in files:
        with open(os.path.join(path, f), "rb") as fh:
            h.update(hashlib.sha256(fh.read()).digest())
    return h.hexdigest(), len(files)

entries = []
for name in sorted(os.listdir(SRC)):
    p = os.path.join(SRC, name)
    if os.path.isdir(p):
        sig, n = book_sig(p)
        entries.append((sig, n, name))
print("源文件夹数量:", len(entries))
from collections import defaultdict
groups = defaultdict(list)
for sig, n, name in entries:
    groups[sig].append((n, name))
dups = {s: v for s, v in groups.items() if len(v) > 1}
print("内容完全相同的组数:", len(dups))
for sig, members in dups.items():
    print("  同一本书:")
    for n, name in members:
        print(f"    {n:4d} 页 | {name}")
