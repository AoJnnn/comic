import importlib.util, os
from PIL import Image
spec = importlib.util.spec_from_file_location("ic", "import-comics.py")
ic = importlib.util.module_from_spec(spec); spec.loader.exec_module(ic)

def dhash(path, size=8):
    with Image.open(path) as im:
        im = im.convert("L").resize((size + 1, size), Image.LANCZOS)
        px = list(im.getdata())
    bits = 0
    for r in range(size):
        row = px[r * (size + 1):(r + 1) * (size + 1)]
        for c in range(size):
            bits = (bits << 1) | (1 if row[c] < row[c + 1] else 0)
    return bits

names = sorted(os.listdir(ic.SRC))
src = {}
for n in names:
    files = sorted(f for f in os.listdir(os.path.join(ic.SRC, n)) if os.path.splitext(f)[1].lower() in ic.IMAGE_EXTS)
    if files:
        src[n] = dhash(os.path.join(ic.SRC, n, files[0]))
pages = os.path.join(ic.ROOT, "site", "pages")
targets = [d for d in sorted(os.listdir(pages)) if d.startswith("comic-")]
out = {}
for slug in targets:
    d = os.path.join(pages, slug)
    files = sorted(f for f in os.listdir(d) if f.endswith(".webp"))
    if not files: continue
    h = dhash(os.path.join(d, files[0]))
    best = sorted(((bin(h ^ sh).count("1"), n) for n, sh in src.items()))[:1][0]
    out[slug] = best
for slug, (dist, name) in sorted(out.items(), key=lambda kv: int(kv[0].split("-")[1])):
    print(f'{slug:10s} dist={dist:2d}  {ic.parse_folder_name(name)["title"]}  <=  {name[:44]}')
print()
print("dist 分布:", sorted(d for d, _ in out.values()))
# 是否一一对应
from collections import Counter
c = Counter(n for _, n in out.values())
print("重复认领:", [n[:30] for n, k in c.items() if k > 1])
