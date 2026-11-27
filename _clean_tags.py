import json, os
p = os.path.join("site", "tags.json")
data = json.load(open(p, encoding="utf-8"))
slugs = set(os.listdir(os.path.join("site", "pages")))
stale = [k for k in data if not k.startswith("_") and k not in slugs]
for k in stale:
    data.pop(k)
with open(p, "w", encoding="utf-8") as fh:
    json.dump(data, fh, ensure_ascii=False, indent=2); fh.write("\n")
print("removed stale:", stale)
print("keys now:", [k for k in data if not k.startswith("_")])
