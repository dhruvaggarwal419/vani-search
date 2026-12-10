"""Download madhva.in Gīta Prasthana (Madhvācārya's Gītā Bhāṣya & Tātparya) page by page into raw/madhva/.
Resume-able: pages already on disk are skipped. Polite: one request at a time, a pause after each.
Contents page: https://madhva.in/gita_prasthana/gita_prasthana_ltocd.html"""
import os, re, sys, time, urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "raw", "madhva")
BASE = "https://madhva.in/gita_prasthana/"
UA = "Mozilla/5.0 (VaniSearch research indexer)"
PAUSE = float(os.environ.get("MADHVA_PAUSE", "0.6"))


def get(name):
    path = os.path.join(RAW, name)
    if os.path.exists(path) and os.path.getsize(path) > 500:
        return open(path, encoding="utf-8").read(), False
    for tries in range(12):
        try:
            req = urllib.request.Request(BASE + name, headers={"User-Agent": UA})
            html = urllib.request.urlopen(req, timeout=30).read().decode("utf-8")
            if "<title>Page Not Found</title>" in html:
                raise RuntimeError("404 " + name)
            open(path, "w", encoding="utf-8").write(html)
            time.sleep(PAUSE)
            return html, True
        except Exception as e:
            print("retry", name, e, file=sys.stderr)
            time.sleep(min(60, 5 * (tries + 1)))
    raise RuntimeError("failed " + name)


def page_names(toc):
    seen, out = set(), []
    for n in re.findall(r'href="(gita_\d\d_\d\dd\.html)"', toc):
        if n not in seen:
            seen.add(n); out.append(n)
    return out


if __name__ == "__main__":
    os.makedirs(RAW, exist_ok=True)
    toc, _ = get("gita_prasthana_ltocd.html")
    names = page_names(toc)
    print(len(names), "pages in the contents")
    for i, n in enumerate(names, 1):
        _, new = get(n)
        if new and i % 25 == 0:
            print(f"{i}/{len(names)}", flush=True)
    print("fetch done")
