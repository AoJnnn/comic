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
        src[n] = [dhash(os.path.join(ic.SRC, n, f)) for f in files]
pages = os.path.join(ic.ROOT, "site", "pages")
for slug in ["comic-26"]:
    d = os.path.join(pages, slug)
    files = sorted(f for f in os.listdir(d) if f.endswith(".webp"))
    print(slug, "pages", len(files))
    for idx in [0, 1, 2]:
        h = dhash(os.path.join(d, files[idx]))
        best = sorted(((min(bin(h ^ sh).count("1") for sh in shs), n) for n, shs in src.items()))[:3]
        print(" img", idx, "->", [(dist, n[:30]) for dist, n in best])
