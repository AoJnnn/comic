import importlib.util, os
spec = importlib.util.spec_from_file_location("ic", "import-comics.py")
ic = importlib.util.module_from_spec(spec); spec.loader.exec_module(ic)
for n in sorted(os.listdir(ic.SRC)):
    if "百合乱暴" in n:
        i = ic.parse_folder_name(n)
        print(ic.source_page_count(n), "|", repr(i["title"]), "| circle=", i["circle"], "| author=", i["author"])
print("--- pages dirs")
pages = os.path.join(ic.ROOT, "site", "pages")
for slug in ["3", "comic-20", "comic-10", "comic-19", "02"]:
    d = os.path.join(pages, slug)
    files = sorted(f for f in os.listdir(d) if f.endswith(".webp"))
    print(slug, len(files), files[0], files[-1])
