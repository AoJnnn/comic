import json, urllib.request
req = urllib.request.Request("http://127.0.0.1:8770/api/books", headers={"X-Shelf-Pass": "yuri2026", "X-Shelf-Salt": ""})
books = json.load(urllib.request.urlopen(req))
print(type(books), len(books) if isinstance(books, list) else list(books))
b = books["books"] if isinstance(books, dict) and "books" in books else books
print(json.dumps(b[0], ensure_ascii=False)[:400])
