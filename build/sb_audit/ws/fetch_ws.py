"""Fetch the Sanskrit (Devanagari) wikitext of every Bhāgavatam chapter from Sanskrit Wikisource (API, descriptive User-Agent, 1.5 s between requests).
Resumable: raw/<canto>_<chapter>_<variant>.txt is skipped when present. Only the original Sanskrit verses are used from here."""
import json, os, re, time
from wsapi import api
D = str.maketrans("०१२३४५६७८९", "0123456789")
titles = json.load(open("titles.json", encoding="utf-8"))
os.makedirs("raw", exist_ok=True)
todo = []
for t in titles:
    m = re.match(r"श्रीमद्भागवतपुराणम्/(स्कन्धः|स्कन्दः|स्कंध)\s*([०-९]+)(?:/(?:पूर्वार्धः|उत्तरार्धः))?/अध्यायः\s*([०-९]+)$", t)
    if m: todo.append((int(m.group(2).translate(D)), int(m.group(3).translate(D)), m.group(1), t))
import collections
by = collections.defaultdict(list)
for c, ch, v, t in sorted(todo): by[(c, ch)].append((["स्कन्धः", "स्कन्दः", "स्कंध"].index(v), v, t))
print(len(by), "chapters")
for (c, ch), vs in sorted(by.items()):
    if any(os.path.exists(f"raw/{c}_{ch}_{v}.txt") and not json.load(open(f"raw/{c}_{ch}_{v}.txt"))["text"].startswith("#") and len(json.load(open(f"raw/{c}_{ch}_{v}.txt"))["text"]) > 800 for _, v, _ in vs): continue
    for _, v, t in sorted(vs):
        f = f"raw/{c}_{ch}_{v}.txt"
        if not os.path.exists(f):
            r = api(action="query", prop="revisions", rvprop="content|ids", rvslots="main", titles=t)
            p = next(iter(r["query"]["pages"].values()))
            txt = p["revisions"][0]["slots"]["main"]["*"] if "revisions" in p else ""
            open(f, "w", encoding="utf-8").write(json.dumps({"title": t, "revid": p.get("revisions", [{}])[0].get("revid"), "text": txt}, ensure_ascii=False))
            time.sleep(1.2)
        j = json.load(open(f))
        if not j["text"].startswith("#") and len(j["text"]) > 800: break
print("done")
