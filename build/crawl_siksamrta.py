"""Crawl vedabase.cc Sikṣāmṛta: for each of its 33 categories, list the letter slugs it contains.
Output: raw/letter-topics/siksamrta.json = {category: [letter slug, ...]}; resumable (cache in raw/letter-topics/pages/)."""
import re, json, os, time, html, urllib.request, urllib.parse, concurrent.futures as cf
OUT = os.path.join(os.path.dirname(__file__), "..", "raw", "letter-topics")
os.makedirs(f"{OUT}/pages", exist_ok=True)
def fetch(url):
    for t in range(5):
        try:
            return urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (research crawl; polite)"}), timeout=40).read().decode("utf-8", "ignore")
        except Exception as e:
            time.sleep(2 * (t + 1))
    return None
def page(cat, n):
    fn = f"{OUT}/pages/{re.sub(r'[^A-Za-z0-9]+', '_', cat)}_{n}.html"
    if os.path.exists(fn): return open(fn, encoding="utf-8").read()
    s = fetch(f"https://vedabase.cc/en/study/siksamrta/?cat={urllib.parse.quote(cat)}&page={n}")
    if s is None: raise RuntimeError(f"failed {cat} {n}")
    open(fn, "w", encoding="utf-8").write(s); time.sleep(0.25); return s
def slugs(s): return list(dict.fromkeys(re.findall(r'/en/library/letters/([^/"]+)/', s)))
home = open(f"{OUT}/siks.html", encoding="utf-8").read()
cats = list(dict.fromkeys(urllib.parse.unquote(html.unescape(c)) for c in re.findall(r'\?cat=([^"&]+)', home)))
print(len(cats), "categories")
def crawl(cat):
    out, n = [], 1
    while True:
        s = page(cat, n); sl = slugs(s)
        new = [x for x in sl if x not in out]
        if not sl or not new: break
        out += new
        if f"page={n+1}" not in s: break
        n += 1
    return cat, out
res = {}
with cf.ThreadPoolExecutor(4) as ex:
    for cat, out in ex.map(crawl, cats):
        res[cat] = out; print(cat, len(out), flush=True)
json.dump(res, open(f"{OUT}/siksamrta.json", "w"), ensure_ascii=False, indent=0)
print("DONE")
