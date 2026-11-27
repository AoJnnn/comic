import json
m = json.load(open("meta.json", encoding="utf-8"))
books = sorted(m["books"], key=lambda b: b.get("order", 0))
print(f"{'slug':12s} {'页':>4s}  {'书名':38s} {'社团':16s} {'作者':16s} tags")
for b in books:
    print(f"{b['slug']:12s} {b['pages']:4d}  {b['title'][:36]:38s} {(b.get('circle') or '')[:14]:16s} {(b.get('author') or '')[:14]:16s} {','.join(b.get('tags') or [])[:20]}")
print("total", len(books), "pages", sum(b["pages"] for b in books))
print("缺作者:", [b["slug"] for b in books if not (b.get("author") or "").strip()])
