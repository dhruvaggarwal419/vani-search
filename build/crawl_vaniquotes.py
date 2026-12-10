"""Fetch the wikitext of every page in vaniquotes 'Category:Compilations from Letters' (MediaWiki API, 40 titles per call).
Output raw/letter-topics/vq_pages.jsonl: {title, cats:[...], letters:[ "Letter to X -- Place date", ...]}"""
import re, json, os, time, html, urllib.request, urllib.parse
OUT = os.path.join(os.path.dirname(__file__), "..", "raw", "letter-topics")
cat = open(f"{OUT}/vq_cat.html", encoding="utf-8", errors="ignore").read()
pg = re.search(r'id="mw-pages".*', cat, re.S).group(0)
titles = [html.unescape(t) for _, t in re.findall(r'<li><a href="([^"]+)"[^>]*title="([^"]+)"', pg) if not t.startswith("Category:")]
print(len(titles), "pages")
done = set()
fn = f"{OUT}/vq_pages.jsonl"
if os.path.exists(fn):
    for l in open(fn, encoding="utf-8"): done.add(json.loads(l)["title"])
todo = [t for t in titles if t not in done]
def api(batch):
    u = "https://www.vaniquotes.org/w/api.php?action=query&prop=revisions&rvprop=content&rvslots=main&format=json&titles=" + urllib.parse.quote("|".join(batch))
    for t in range(6):
        try: return json.loads(urllib.request.urlopen(urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0 (research crawl; polite)"}), timeout=90).read())
        except Exception: time.sleep(3 * (t + 1))
    raise RuntimeError("api failed")
with open(fn, "a", encoding="utf-8") as out:
    for i in range(0, len(todo), 40):
        j = api(todo[i:i + 40])
        for p in j["query"]["pages"].values():
            if "revisions" not in p: continue
            w = p["revisions"][0]["slots"]["main"]["*"]
            cats = [c.split("|")[0].strip() for c in re.findall(r"\[\[Category:([^\]]+)\]\]", w)]
            lets = re.findall(r'link="(Letter to [^"]+)"', w)
            out.write(json.dumps({"title": p["title"], "cats": cats, "letters": lets, "n": len(lets)}, ensure_ascii=False) + "\n")
        out.flush(); print(i + 40, flush=True); time.sleep(0.5)
print("DONE")
