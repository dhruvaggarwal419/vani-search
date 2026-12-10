"""Site files of the four PDF books (build/pdfbooks_ingest.py): site/data/pb-<key>.json (index tree) and site/pdf/<key>-<k>.pdf (50-page parts, made by
copying pages with insert_pdf - images untouched) so a page can be shown as in the PDF. Run after build/index.py (build.sh does)."""
import json, os, sys
import fitz
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "build", "out"); DATA = os.path.join(ROOT, "site", "data"); PDF = os.path.join(ROOT, "site", "pdf")
SRC = os.path.expanduser(next((sys.argv[i + 1] for i, a in enumerate(sys.argv) if a == "--src"), "~/Downloads"))
os.makedirs(PDF, exist_ok=True)
for key in ("brahmachari", "braingain", "satsvarupa", "juhu"):
    sp = f"{OUT}/{key}_structure.json"
    if not os.path.exists(sp):
        continue
    S = json.load(open(sp, encoding="utf-8"))
    json.dump(S, open(f"{DATA}/pb-{key}.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    src = os.path.join(SRC, S["source_pdf"])
    if not os.path.exists(src):
        print(key, "source PDF not found, PDF parts skipped"); continue
    d0 = fitz.open(src); n = (d0.page_count + 49) // 50
    for k in range(n):
        path = f"{PDF}/{key}-{k}.pdf"
        if os.path.exists(path):
            continue
        d = fitz.open(); d.insert_pdf(d0, from_page=k * 50, to_page=min((k + 1) * 50, d0.page_count) - 1)
        d.save(path, garbage=4, deflate=True, deflate_fonts=True)
    print(f"{key}: index file + {n} PDF parts")
