import hashlib, os
pages = r"D:\AllThing\Documents\program\comic\site\pages"
def book_hash(slug):
    d = os.path.join(pages, slug)
    h = hashlib.sha256()
    for f in sorted(os.listdir(d)):
        if not f.endswith(".webp"): continue
        h.update(f.encode())
        with open(os.path.join(d, f), "rb") as fh:
            h.update(fh.read())
    return h.hexdigest()
a, b = book_hash("3"), book_hash("comic-20")
print("3       ", a)
print("comic-20", b)
print("identical:", a == b)
for slug in ["3", "comic-20"]:
    d = os.path.join(pages, slug)
    sizes = [os.path.getsize(os.path.join(d, f)) for f in sorted(os.listdir(d)) if f.endswith(".webp")]
    print(slug, "files", len(sizes), "bytes", sum(sizes), "first", sizes[0], "last", sizes[-1])
