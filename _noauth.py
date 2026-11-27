import importlib.util, os
spec = importlib.util.spec_from_file_location("ic", "import-comics.py")
ic = importlib.util.module_from_spec(spec); spec.loader.exec_module(ic)
for n in sorted(os.listdir(ic.SRC)):
    i = ic.parse_folder_name(n)
    if not (i.get("author") or "").strip():
        print(repr(i["title"])[:44], "|", n)
