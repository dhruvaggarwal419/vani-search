"""SB audit (read-only on site data). Resumable: stage outputs cached in work/. Run: python3 audit.py
Sources: build/out/docs.jsonl ('sb' = site Prabhupāda SB, 'com-sb' = Acharyas Folio SB part), build/out/pdf_pages.json (page text of raw/f2/Acharyas Folio.pdf),
GRETIL BhP (gretil.htm, CC BY-NC-SA 4.0) for the independent per-chapter verse numbers of the Sanskrit text."""
import json, re, os, csv, collections, html
H = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(H)); W = os.path.join(H, "work"); os.makedirs(W, exist_ok=True)
BAL = str.maketrans({"ä":"ā","Ä":"Ā","é":"ī","É":"Ī","ü":"ū","Ü":"Ū","å":"ṛ","Å":"Ṛ","è":"ṝ","ì":"ṅ","Ì":"Ṅ","ï":"ñ","Ï":"ñ","ö":"ṭ","Ö":"Ṭ","ò":"ḍ","Ò":"Ḍ","ë":"ṇ","Ë":"Ṇ","ç":"ś","Ç":"Ś","ñ":"ṣ","Ñ":"Ṣ","à":"ṁ","À":"Ṁ","ù":"ḥ","Ù":"Ḥ","ÿ":"ḷ"})
def prog(s): print(s, flush=True); open(os.path.join(W, "progress.log"), "a").write(s + "\n")
def rng(r):
    m = re.fullmatch(r"SB (\d+)\.(\d+)\.(\d+)(?:-(\d+))?", r)
    return (int(m[1]), int(m[2]), int(m[3]), int(m[4] or m[3])) if m else None
def letters(s): return len(re.findall(r"[^\W\d_]", s))

# 1. site docs
def load(c):
    out = []
    for i, l in enumerate(open(os.path.join(ROOT, "build/out/docs.jsonl"), encoding="utf-8")):
        if l.startswith('{"c": "%s"' % c): d = json.loads(l); d["_i"] = i; out.append(d)
    return out
sb, com = load("sb"), load("com-sb"); prog(f"loaded sb={len(sb)} com-sb={len(com)}")

# 2. independent parse of the PDF (verse markers "C.C.V #dvn"); cached
cache = os.path.join(W, "pdf_verses.json")
if os.path.exists(cache): PV = json.load(open(cache))
else:
    P = json.load(open(os.path.join(ROOT, "build/out/pdf_pages.json")))
    txt = "\n".join(P[1862:22602]); lines = txt.split("\n")
    marks = [(i, re.match(r"^(\d+)\.(\d+)\.(\d+)(?:-(\d+))?\s+#dvn", l)) for i, l in enumerate(lines)]
    marks = [(i, m) for i, m in marks if m]
    PV = []
    for k, (i, m) in enumerate(marks):
        end = marks[k + 1][0] if k + 1 < len(marks) else len(lines)
        seg = lines[i:end]
        pj = next((j for j, l in enumerate(seg) if l.strip() == "PURPORT"), None)
        pur = "\n".join(seg[pj + 1:]) if pj is not None else ""
        # the purport of this verse ends where the next verse's page tail begins; trailing page-number lines are noise
        PV.append({"c": int(m[1]), "ch": int(m[2]), "v": int(m[3]), "v2": int(m[4] or m[3]), "has_tr_marker": any(l.startswith("0") and l.endswith("@tr") for l in seg), "purport": letters(pur.translate(BAL)), "seg": letters("\n".join(seg).translate(BAL))})
    json.dump(PV, open(cache, "w")); 
prog(f"pdf verse markers: {len(PV)}")

# 3. GRETIL true numbering (independent)
t = open(os.path.join(H, "gretil.htm"), encoding="utf-8").read()
G = collections.defaultdict(set)
for a, b, c in re.findall(r"BhP_(\d+)\.(\d+)\.(\d+)", t): G[(int(a), int(b))].add(int(c))
prog(f"GRETIL chapters={len(G)} verses={sum(len(v) for v in G.values())}")

def expand(rows, key):
    S = {}; dup = collections.Counter(); bad = []
    for d in rows:
        r = rng(d["r"]) if isinstance(d, dict) and "r" in d else None
        if not r: bad.append(d); continue
        c, ch, a, b = r
        for v in range(a, b + 1): S.setdefault((c, ch, v), []).append(d)
    return S, bad
Ssb, bad_sb = expand(sb, "r"); Scom, bad_com = expand(com, "r")
Spdf = {}
for p in PV:
    for v in range(p["v"], p["v2"] + 1): Spdf.setdefault((p["c"], p["ch"], v), []).append(p)

def wcsv(name, head, rows):
    with open(os.path.join(H, name), "w", newline="", encoding="utf-8") as f: w = csv.writer(f); w.writerow(head); w.writerows(rows)
    return len(rows)

res = {}
# A. verses in the PDF (Prabhupāda's text, Acharyas Folio) that the site SB does not cover
missA = sorted(set(Spdf) - set(Ssb)); res["pdf_verses_not_in_site"] = wcsv("missing_verses.csv", ["canto", "chapter", "verse", "ref", "in_com_sb", "pdf_purport_letters", "gretil_has"], [(c, ch, v, f"SB {c}.{ch}.{v}", (c, ch, v) in Scom, max(p["purport"] for p in Spdf[(c, ch, v)]), v in G.get((c, ch), ())) for c, ch, v in missA])
extra = sorted(set(Ssb) - set(Spdf)); res["site_verses_not_in_pdf"] = wcsv("site_verses_not_in_pdf.csv", ["canto", "chapter", "verse", "ref"], [(c, ch, v, f"SB {c}.{ch}.{v}") for c, ch, v in extra])
# B. grouping differences (same verses, different grouping)
grp = []
for key in sorted(set(Ssb) & set(Spdf)):
    a = {d["r"] for d in Ssb[key]}; b = {f"SB {p['c']}.{p['ch']}.{p['v']}" + (f"-{p['v2']}" if p["v2"] != p["v"] else "") for p in Spdf[key]}
    if not (a & b) and key[2] == min(rng(d["r"])[2] for d in Ssb[key]): grp.append((*key, ";".join(sorted(a)), ";".join(sorted(b))))
res["grouping_differences"] = wcsv("grouping_differences.csv", ["canto", "chapter", "verse", "site_ref", "pdf_ref"], grp)
# C. site passage completeness
fields = {"dv": "Devanagari Sanskrit", "tr": "transliteration", "sy": "synonyms", "tl": "translation", "b": "purport"}
miss = collections.defaultdict(list)
for d in sb:
    for k in fields:
        if not (d.get(k) or "").strip(): miss[k].append(d)
for k, rows in miss.items(): res[f"site_missing_{k}"] = wcsv(f"site_missing_{k}.csv", ["ref", "doc_id", "heading", "pdf_has_purport"], [(d["r"], d["_i"], d["h"], "") for d in rows])
# D. purport absent on site but PDF has a real purport (candidate restorations), and truncated purports
nopur, trunc = [], []
for d in sb:
    r = rng(d["r"])
    if not r: continue
    ps = [p for key in [(r[0], r[1], v) for v in range(r[2], r[3] + 1)] for p in Spdf.get(key, [])]
    if not ps: continue
    pl = max(p["purport"] for p in ps); sl = letters(d.get("b") or "")
    if sl == 0 and pl >= 200: nopur.append((d["r"], d["_i"], pl))
    elif sl and pl and sl < 0.6 * pl and pl - sl > 300: trunc.append((d["r"], d["_i"], sl, pl, round(sl / pl, 2)))
res["site_no_purport_but_pdf_has_purport"] = wcsv("purport_absent_on_site_present_in_pdf.csv", ["ref", "doc_id", "pdf_purport_letters"], nopur)
res["site_purport_shorter_than_pdf"] = wcsv("purport_shorter_than_pdf.csv", ["ref", "doc_id", "site_letters", "pdf_letters", "ratio"], trunc)
short = [(d["r"], d["_i"], letters(d["b"])) for d in sb if d.get("b") and letters(d["b"]) < 120]
res["site_very_short_purport(<120 letters)"] = wcsv("very_short_purports.csv", ["ref", "doc_id", "letters"], short)
# E. numbering anomalies and duplicates
res["non_standard_refs"] = wcsv("numbering_anomalies.csv", ["ref", "doc_id", "heading"], [(d["r"], d["_i"], d["h"]) for d in bad_sb])
dups = [(r, [d["_i"] for d in ds]) for r, ds in collections.Counter(d["r"] for d in sb).items() if ds > 1]
dups = [(r, n) for r, n in collections.Counter(d["r"] for d in sb).items() if n > 1]
overl = [(f"SB {k[0]}.{k[1]}.{k[2]}", ";".join(d["r"] for d in v)) for k, v in sorted(Ssb.items()) if len({d["r"] for d in v}) > 1]
res["duplicate_refs"] = wcsv("duplicates.csv", ["ref", "count"], dups); res["verses_covered_by_overlapping_passages"] = wcsv("overlaps.csv", ["verse", "passages"], overl)
# F. chapter table: site vs PDF vs GRETIL
chap = []
for (c, ch) in sorted({(k[0], k[1]) for k in Spdf} | set(G) | {(k[0], k[1]) for k in Ssb}):
    s = {k[2] for k in Ssb if k[:2] == (c, ch)}; p = {k[2] for k in Spdf if k[:2] == (c, ch)}; g = G.get((c, ch), set())
    chap.append((c, ch, len(s), len(p), len(g), max(s | {0}), max(p | {0}), max(g | {0}), len(p - s)))
res["chapters_examined"] = wcsv("chapters.csv", ["canto", "chapter", "site_verses", "pdf_verses", "gretil_verses", "site_max", "pdf_max", "gretil_max", "pdf_not_on_site"], chap)
res["cantos"] = len({c for c, *_ in chap}); res["chapters_with_missing_verses"] = sum(1 for r in chap if r[-1])
# G. gaps in numbering (within chapter, in PDF = Prabhupāda text)
gaps = []
for (c, ch) in sorted({(k[0], k[1]) for k in Spdf}):
    p = sorted(k[2] for k in Spdf if k[:2] == (c, ch)); miss_n = [v for v in range(1, p[-1] + 1) if v not in set(p)]
    if miss_n: gaps.append((c, ch, ",".join(map(str, miss_n[:40]))))
res["pdf_numbering_gaps(chapters)"] = wcsv("pdf_numbering_gaps.csv", ["canto", "chapter", "missing_numbers"], gaps)
sgaps = []
for (c, ch) in sorted({(k[0], k[1]) for k in Ssb}):
    p = sorted(k[2] for k in Ssb if k[:2] == (c, ch)); miss_n = [v for v in range(1, p[-1] + 1) if v not in set(p)]
    if miss_n: sgaps.append((c, ch, len(miss_n), ",".join(map(str, miss_n[:60]))))
res["site_numbering_gaps(chapters)"] = wcsv("site_numbering_gaps.csv", ["canto", "chapter", "n_missing", "missing_numbers(first 60)"], sgaps)
res["site_passages"] = len(sb); res["site_verses_covered"] = len(Ssb); res["pdf_passages"] = len(PV); res["pdf_verses"] = len(Spdf); res["com_sb_passages"] = len(com); res["gretil_verses"] = sum(len(v) for v in G.values())
res["pdf_passages_not_in_com_sb(parse check)"] = len({(p['c'], p['ch'], p['v']) for p in PV} - {(rng(d['r'])[0], rng(d['r'])[1], rng(d['r'])[2]) for d in com if rng(d['r'])})
json.dump(res, open(os.path.join(H, "summary.json"), "w"), indent=1, ensure_ascii=False); prog(json.dumps(res, indent=1, ensure_ascii=False))
