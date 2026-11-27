import json, urllib.request
def get(path):
    req = urllib.request.Request("http://127.0.0.1:8770" + path, headers={"X-Shelf-Pass": "yuri2026", "X-Shelf-Salt": ""})
    return json.load(urllib.request.urlopen(req))

def post(path, body):
    data = json.dumps(body).encode()
    req = urllib.request.Request("http://127.0.0.1:8770" + path, data=data, method="POST",
                                 headers={"Content-Type": "application/json", "X-Shelf-Pass": "yuri2026", "X-Shelf-Salt": ""})
    return json.load(urllib.request.urlopen(req))

doc = get("/api/books")
books = doc["books"]
av = next(b for b in books if b["slug"] == "av")
print("BEFORE", av["tags"], av["rating"], "author=", av["author"])
av["tags"] = ["验收标签", "测试"]
av["rating"] = 8.2
av["author"] = "浅貝もっちぬ"
res = post("/api/save", {"books": books})
print("SAVE", res)

meta = json.load(open("meta.json", encoding="utf-8"))
m = next(b for b in meta["books"] if b["slug"] == "av")
print("META ", m["tags"], m["rating"], "author=", m["author"])

# 还原
av["tags"] = []
av["rating"] = 0
av["author"] = ""
print("RESTORE", post("/api/save", {"books": books}))
meta = json.load(open("meta.json", encoding="utf-8"))
m = next(b for b in meta["books"] if b["slug"] == "av")
print("META ", m["tags"], m["rating"], "author=", repr(m["author"]))
