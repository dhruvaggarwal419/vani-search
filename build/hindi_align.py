"""Align the Hindi verses of a chapter with the English passages of the same chapter by the SOUND of the Sanskrit verse (never by guessing).
Per chapter: dynamic programming over the two ordered lists; a Hindi verse may join its neighbours into one group (BBT groups verses differently in the two languages), an English passage
may be matched with a run of Hindi verses and the other way round; unmatched ones are left unmatched (their Hindi text is not attached). Similarity = Dice overlap of the 3-grams of the
sound skeletons (vnorm of the IAST) of the verse text.
Writes build/out/hindi_<book>_align.json: {doc id: [hindi record indices]} and prints how many English passages / Hindi verses were matched.  python build/hindi_align.py sb"""
import json, re, sys, os, collections
sys.path.insert(0, os.path.dirname(__file__))
from norm import deva2iast, vnorm
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); OUT = ROOT + "/build/out"
book = sys.argv[1] if len(sys.argv) > 1 else "sb"
def sk(t): return re.sub(r"[^a-z]", "", vnorm(t))
def grams(s): return {s[i:i + 3] for i in range(len(s) - 2)}
def dice(a, b): return 2 * len(a & b) / (len(a) + len(b)) if a and b else 0.0
import hashlib
docs = [json.loads(l) for l in open(f"{OUT}/docs.jsonl", encoding="utf-8")]
_h = hashlib.md5(); _h.update(open(f"{OUT}/hindi_{book}.jsonl", "rb").read()); _h.update(open(__file__, "rb").read())
for _d in docs:
    if _d["c"] == book: _h.update((_d.get("r", "") + "|" + (_d.get("tr") or "")[:40]).encode())
_sig = _h.hexdigest()
if os.path.exists(f"{OUT}/hindi_{book}_align.meta") and open(f"{OUT}/hindi_{book}_align.meta").read() == _sig and os.path.exists(f"{OUT}/hindi_{book}_align.json") and "--force" not in sys.argv:
    print(book, "alignment is up to date (same Hindi file, same English passages)"); sys.exit(0)
H = [json.loads(l) for l in open(f"{OUT}/hindi_{book}.jsonl", encoding="utf-8")]
key = (lambda r: (r["c"],)) if book in ("bg", "cc") else (lambda r: (r["c"], r["ch"]))   # cc: c = lila (1 Ādi, 2 Madhya, 3 Antya): the whole lila is aligned in one piece (chapter limits of the Hindi PDFs are not trusted)
hch = collections.defaultdict(list)
for k, r in enumerate(H): hch[key(r)].append(k)
ech = collections.defaultdict(list)
for i, d in enumerate(docs):
    if d["c"] != book or not d.get("r"): continue
    m = re.match(r"^(?:SB|CC \S+|BG) (\d+)(?:\.(\d+))?\.(\d+)", d["r"]) if book != "cc" else None
    if book == "sb":
        m = re.match(r"^SB (\d+)\.(\d+)\.(\d+)", d["r"])
        if m: ech[(int(m[1]), int(m[2]))].append(i)
    elif book == "bg":
        m = re.match(r"^BG (\d+)\.(\d+)", d["r"])
        if m: ech[(int(m[1]),)].append(i)
    elif book == "cc":
        m = re.match(r"^CC (\S+) (\d+)\.(\d+)", d["r"])
        if m:
            lila = {"adi": 1, "mad": 2, "ant": 3}.get(re.sub(r"[^a-z]", "", __import__("unicodedata").normalize("NFKD", m[1]).encode("ascii", "ignore").decode().lower())[:3])
            if lila: ech[(lila,)].append((int(m[2]), int(m[3]), i))
MAXRUN = 6
result = {}; stats = collections.Counter(); weak = []
for ck, hl in hch.items():
    el = ech.get(ck, [])
    if book == "cc": el = [i for _, _, i in sorted(el)]
    if not el: stats["chapter without English"] += 1; continue
    hg = [grams(sk(deva2iast(H[k]["hdv"]))) for k in hl]
    eg = []
    for i in el:
        d = docs[i]; t = d.get("tr") or deva2iast(d.get("dv", "")) or ""
        eg.append(grams(sk(t)))
    m, n = len(hl), len(el)
    NEG = -1e9
    BAND = None if m * n < 400000 else max(300, int(0.04 * max(m, n)))
    dp = {(0, 0): 0.0}; bp = {}
    def U(gs, a, b):
        u = set()
        for g in gs[a:b]: u |= g
        return u
    runs = [(1, 1), (2, 1), (1, 2), (3, 1), (1, 3), (4, 1), (1, 4), (5, 1), (6, 1), (1, 5), (1, 6)] if BAND else [(a, b) for a in range(1, MAXRUN + 1) for b in ((1,) if a > 1 else range(1, MAXRUN + 1))]
    for i in range(m + 1):
        c = int(i * n / max(m, 1))
        for j in range(max(0, c - BAND) if BAND else 0, min(n, c + BAND) + 1 if BAND else n + 1):
            cur = dp.get((i, j), NEG)
            if cur == NEG: continue
            def relax(ni, nj, sc, mv):
                if sc > dp.get((ni, nj), NEG): dp[(ni, nj)] = sc; bp[(ni, nj)] = (i, j, mv)
            if i < m: relax(i + 1, j, cur - 0.3, "h")
            if j < n: relax(i, j + 1, cur - 0.3, "e")
            for a, b in runs:
                if i + a > m or j + b > n: continue
                sv = dice(U(hg, i, i + a), U(eg, j, j + b))
                if sv < 0.3: continue
                relax(i + a, j + b, cur + (sv - 0.25) * (a + b), (a, b, sv))
    i, j = m, n; path = []
    while (i, j) != (0, 0):
        pi, pj, mv = bp[(i, j)]; path.append((pi, pj, mv)); i, j = pi, pj
    for pi, pj, mv in reversed(path):
        if isinstance(mv, tuple):
            a, b, s = mv
            for jj in range(pj, pj + b): result[el[jj]] = [hl[k] for k in range(pi, pi + a)]
            stats["matched"] += 1; stats["english_matched"] += b; stats["hindi_matched"] += a
            if s < 0.5: weak.append((docs[el[pj]]["r"], round(s, 2)))
        elif mv == "h": stats["hindi_unmatched"] += 1
        else: stats["english_unmatched"] += 1
json.dump({str(k): v for k, v in result.items()}, open(f"{OUT}/hindi_{book}_align.json", "w"))
print(book, dict(stats), "weak matches (<0.5):", len(weak), weak[:10])
open(f"{OUT}/hindi_{book}_align.meta", "w").write(_sig)
