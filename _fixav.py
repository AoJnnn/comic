import json, os
p = "site/tags.json"
d = json.load(open(p, encoding="utf-8"))
d.pop("av", None)
with open(p, "w", encoding="utf-8") as fh:
    json.dump(d, fh, ensure_ascii=False, indent=2); fh.write("\n")
print("av removed:", "av" in d)
