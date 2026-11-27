import json
m = json.load(open("meta.json", encoding="utf-8"))
b = next(x for x in m["books"] if x["slug"] == "av")
print("av:", b["title"], "|", b["circle"], "|", repr(b["author"]), "| tags", b["tags"], "| rating", b["rating"])
