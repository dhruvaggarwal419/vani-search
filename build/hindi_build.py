"""Hindi texts of Bhagavad-gītā / Śrīmad-Bhāgavatam / Caitanya-caritāmṛta (from the supplied Hindi PDFs) attached to the EXISTING English passages (same doc id = same verse).
Input : build/out/hindi_<book>.jsonl   one record per Hindi verse: {c, v0, v1, [ch], hdv, hsy, htl, hb, pages}  (bg: c = chapter; sb: c = canto, ch = chapter; cc: c = lila 1-3, ch = chapter)
        build/out/docs.jsonl           (doc id = line number)
Output: build/out/hindi_map.json       {doc id: [hdv, hsy, htl, hb]}                         (read by build/index.py to make the Hindi words searchable)
        site/data/hi/<n>.json          {doc id: [hdv, hsy, htl, hb]} for ids n*200 .. n*200+199  (the browser loads a shard only when Hindi is shown)
        site/data/hi/ids.json          [[first id, last id], ...] of the passages that have Hindi
        build/out/hindi_report.json    what was matched / not matched, per book
A passage that covers several verses (BG 1.16-18) gets the Hindi records of all its verses joined in order. Nothing is translated or guessed."""
import json, os, re, collections
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "build", "out"); DATA = os.path.join(ROOT, "site", "data")
SHARD = 50
LILA = {"adi": 1, "madhya": 2, "antya": 3}
import unicodedata
def fold(s): return re.sub(r"[^a-z]", "", unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode().lower())

def parse_r(c, r):
    """-> (key tuple, v0, v1) of an English passage"""
    if c == "bg":
        m = re.match(r"^BG (\d+)\.(\d+)(?:-(\d+))?$", r)
        return ((int(m[1]),), int(m[2]), int(m[3] or m[2])) if m else None
    if c == "sb":
        m = re.match(r"^SB (\d+)\.(\d+)\.(\d+)(?:-(\d+))?$", r)
        return ((int(m[1]), int(m[2])), int(m[3]), int(m[4] or m[3])) if m else None
    if c == "cc":
        m = re.match(r"^CC (\S+) (\d+)\.(\d+)(?:-(\d+))?$", r)
        lila = {"adi": 1, "mad": 2, "ant": 3}.get(fold(m[1])[:3]) if m else None
        return ((lila, int(m[2])), int(m[3]), int(m[4] or m[3])) if m and lila else None
    return None

def tidy(t):                     # OCR leaves a vertical bar for the danda: ' |' -> ' ।'; stray zero-width marks removed
    t = re.sub(r"(?<=\s)\|(?=\s|$)", "।", t).replace("\u200c", "").replace("\u200d", "")
    return re.sub(r"[ \t]+", " ", t).strip()

def main():
    docs = [json.loads(l) for l in open(f"{OUT}/docs.jsonl", encoding="utf-8")]
    hmap, report = {}, {}
    for book in ("bg", "sb", "cc"):
        path = f"{OUT}/hindi_{book}.jsonl"
        if not os.path.exists(path): continue
        H = collections.defaultdict(list)
        for l in open(path, encoding="utf-8"):
            r = json.loads(l)
            key = (r["c"],) if book == "bg" else (r["c"], r["ch"])
            H[key].append(r)
        n_doc = n_hit = 0; miss = []
        allrecs = [json.loads(l) for l in open(path, encoding="utf-8")]
        align_p = f"{OUT}/hindi_{book}_align.json"
        align = json.load(open(align_p)) if os.path.exists(align_p) else None     # build/hindi_align.py: matched by the Sanskrit verse itself
        for i, d in enumerate(docs):
            if align is not None and d["c"] == book and d.get("r"):
                n_doc += 1
                idx = align.get(str(i))
                if not idx: miss.append((i, d["r"], "no matching Hindi verse")); continue
                recs = [allrecs[k] for k in idx]
                def join(f, sep): return sep.join(x for x in (r.get(f, "") for r in recs) if x)
                hmap[i] = [tidy(join("hdv", "\n")), tidy(join("hsy", " ")), tidy(join("htl", "\n")), tidy(join("hb", "\n"))]; n_hit += 1
                continue
            if d["c"] != book or not d.get("r"): continue
            n_doc += 1
            p = parse_r(book, d["r"])
            if not p: miss.append((i, d["r"], "reference not understood")); continue
            key, a, b = p
            recs = [r for r in H.get(key, []) if r["v1"] >= a and r["v0"] <= b]
            if not recs: miss.append((i, d["r"], "no Hindi verse")); continue
            recs.sort(key=lambda r: r["v0"])
            def join(f, sep): return sep.join(x for x in (r.get(f, "") for r in recs) if x)
            hmap[i] = [join("hdv", "\n"), join("hsy", " "), join("htl", " "), join("hb", "\n")]
            n_hit += 1
        report[book] = {"english_passages": n_doc, "with_hindi": n_hit, "without_hindi": len(miss), "examples_without": miss[:30], "hindi_records": sum(len(v) for v in H.values())}
        print(book, report[book]["with_hindi"], "of", n_doc, "passages have Hindi;", len(miss), "without")
    json.dump(hmap, open(f"{OUT}/hindi_map.json", "w", encoding="utf-8"), ensure_ascii=False)
    os.makedirs(f"{DATA}/hi", exist_ok=True)
    for f in os.listdir(f"{DATA}/hi"):
        if f.endswith(".json"): os.remove(f"{DATA}/hi/{f}")
    by = collections.defaultdict(dict)
    for i, v in hmap.items(): by[i // SHARD][str(i)] = v
    for n, dct in by.items(): json.dump(dct, open(f"{DATA}/hi/{n}.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    ids = sorted(hmap); rng = []
    for i in ids:
        if rng and i == rng[-1][1] + 1: rng[-1][1] = i
        else: rng.append([i, i])
    json.dump({"shard": SHARD, "ranges": rng}, open(f"{DATA}/hi/ids.json", "w"), separators=(",", ":"))
    json.dump(report, open(f"{OUT}/hindi_report.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
if __name__ == "__main__":
    main()
