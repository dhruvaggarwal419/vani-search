"""Check the Hindi <-> English alignment by the Sanskrit verse itself: the Hindi verse (Devanagari, from the Hindi PDF) against the English passage's Devanagari / transliteration,
compared as sound skeletons. Reports the share of aligned pairs and lists the weak ones.  python build/hindi_check.py [sb|bg]"""
import json, re, sys, difflib, collections, os
sys.path.insert(0, os.path.dirname(__file__))
from norm import deva2iast, vnorm
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); OUT = ROOT + "/build/out"
book = sys.argv[1] if len(sys.argv) > 1 else "sb"
docs = [json.loads(l) for l in open(f"{OUT}/docs.jsonl", encoding="utf-8")]
hm = json.load(open(f"{OUT}/hindi_map.json"))
def sk(t): return re.sub(r"[^a-z]", "", vnorm(deva2iast(t)))
sims = []; weak = []
for i, v in hm.items():
    d = docs[int(i)]
    if d["c"] != book: continue
    eng = d.get("tr") or d.get("dv") or ""
    if not eng or not v[0]: continue
    a, b = sk(re.sub(r"॥.*$", "", v[0])), sk(eng)
    if len(a) < 8 or len(b) < 8: continue
    r = difflib.SequenceMatcher(None, a, b, autojunk=False).ratio(); sims.append(r)
    if r < 0.6: weak.append((int(i), d["r"], round(r, 2)))
n = len(sims); print(book, n, "pairs compared; >=0.8:", sum(1 for s in sims if s >= 0.8), "; 0.6-0.8:", sum(1 for s in sims if 0.6 <= s < 0.8), "; <0.6:", len(weak))
print(weak[:25])
json.dump(weak, open(f"{OUT}/hindi_{book}_weak.json", "w"))
