"""Devanagari for the 9 existing SB passages that have none (site_missing_dv.csv): from Sanskrit Wikisource, accepted only when it agrees with the passage's own
transliteration (>= 0.80). Writes build/out/sb_dv_fix.json {ref: dv} and dvfix_log.csv. Existing text is not changed otherwise."""
import csv, difflib, glob, json, os, re
from build_restore import parse_chapter, sk, iast, D, TO_DEV, MARK, OUT, HERE
chap = {}
for f in glob.glob(f"{HERE}/ws/raw/*.txt"):
    j = json.load(open(f, encoding="utf-8"))
    if j["text"].startswith("#"): continue
    c, ch = map(int, os.path.basename(f).split("_")[:2]); v = parse_chapter(j["text"])
    if len(v) > len(chap.get((c, ch), ({}, 0, 0))[0]): chap[(c, ch)] = (v, j["title"], j.get("revid"))
fix, log = {}, []
miss = [r["ref"] for r in csv.DictReader(open(f"{HERE}/site_missing_dv.csv", encoding="utf-8"))]
for l in open(f"{OUT}/docs.jsonl", encoding="utf-8"):
    d = json.loads(l)
    if d["c"] != "sb" or d.get("r") not in miss or d.get("dv"): continue
    m = re.match(r"SB (\d+)\.(\d+)\.(\d+)(?:-(\d+))?$", d["r"]); c, ch, v0 = int(m[1]), int(m[2]), int(m[3]); v1 = int(m[4] or v0)
    W = chap.get((c, ch)); best = (0, None, "")
    if W and d.get("tr"):
        tsk = sk(d["tr"])
        for k, lines in W[0].items():
            sc = difflib.SequenceMatcher(None, tsk, sk(iast("\n".join(lines))), autojunk=False).ratio()
            if sc > best[0]: best = (sc, k, "\n".join(lines))
    ok = best[1] is not None and best[0] >= 0.80
    if ok:
        k = best[1]; fix[d["r"]] = best[2] + " " + f"॥ {'-'.join(str(x).translate(TO_DEV) for x in (k[0], k[-1])) if len(k) > 1 else str(k[0]).translate(TO_DEV)} ॥"
    log.append((d["r"], f"{best[0]:.3f}", "accepted" if ok else "NOT accepted (flag for review)", W[1] if W else ""))
json.dump(fix, open(f"{OUT}/sb_dv_fix.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
csv.writer(open(f"{HERE}/dvfix_log.csv", "w", newline="", encoding="utf-8")).writerows([("ref", "score", "result", "source")] + log)
print(log)
