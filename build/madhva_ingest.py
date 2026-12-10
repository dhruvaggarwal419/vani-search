"""madhva.in Gīta Prasthana (Śrī Madhvācārya's Gītā Bhāṣya & Gītā Tātparya) -> build/out/madhva_docs.jsonl.

A standalone book in the group "Ācārya commentaries". Documents carry NO "r" (reference) field, so
refs.json gets no entry for them and the Bhagavad-gītā verse pages never link to this book.
Run build/madhva_fetch.py first (downloads raw/madhva/). Same document schema as ingest.py.
"""
import html
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
RAW = os.path.join(ROOT, "raw", "madhva")
OUT = os.path.join(ROOT, "build", "out")
BASE = "https://madhva.in/gita_prasthana/"

KEY = "gp"
NAME = "Gīta Prasthana — Madhvācārya's Gītā Bhāṣya & Tātparya (madhva.in)"
GROUP = "Ācārya commentaries"
CREDIT = ("Source: madhva.in — Gīta Bhāṣya and Gīta Tātparya of Śrī Madhvācārya (Sanskrit, public domain); "
          "English translation and notes © Madhukrishna Sudhindra.")


def text_of(s):
    s = re.sub(r"<br\s*/?>", "\n", s)
    s = re.sub(r"<[^>]+>", "", s)
    return re.sub(r"[ \t\r\f\v]+", " ", re.sub(r"\s*\n\s*", "\n", html.unescape(s))).strip()


def elements(page):
    """[(id suffix after 'page-', text)] for every <div id="page-…"> in order."""
    return [(m.group(1), text_of(m.group(2))) for m in
            re.finditer(r'<div id="page-([a-z-]+)"[^>]*>(.*?)</div>', page, flags=re.S)]


def toc_headings(toc):
    """file name -> chapter heading, read from the accordion of the contents page."""
    out = {}
    parts = re.split(r'<button class="accordion-button[^"]*"[^>]*>(.*?)</button>', toc, flags=re.S)
    for i in range(1, len(parts), 2):
        head = text_of(parts[i])
        for f in re.findall(r'href="(gita_\d\d_\d\dd\.html)"', parts[i + 1]):
            out.setdefault(f, head)
    return out


def sections(els):
    """Group the elements after the verse into 'bha' (Bhāṣya) and 'tat' (Tātparya) sections, plus notes."""
    sec = {"bha": [], "tat": []}
    notes = []
    for k, v in els:
        if not v:
            continue
        if k == "note":
            notes.append(v)
        m = re.match(r"(bha|tat)-(.+)", k)
        if m:
            sec[m.group(1)].append((m.group(2), v))
    return sec, notes


def render(items, title):
    """One commentary section as readable lines: summary, then Devanagari / IAST / English per block."""
    lines, summary = [], ""
    blocks, cur = [], {}
    for k, v in items:
        base = re.sub(r"r$", "", k) if k in ("textr", "tlitr", "tranr") else k
        if k == "title":
            continue
        if k == "summary":
            summary = v; continue
        if base == "pada":
            continue                                         # word-for-word of the commentary: too noisy
        kind = {"text": "dv", "quote": "dv", "tlit": "tr", "qlit": "tr", "tran": "tl", "qtran": "tl"}.get(base)
        if not kind:
            continue
        if kind == "dv" and cur.get("tl"):                   # a new Sanskrit block starts after the English of the last
            blocks.append(cur); cur = {}
        cur.setdefault(kind, []).append(v)
    if cur:
        blocks.append(cur)
    out = [title]
    if summary:
        out.append(summary)
    for b in blocks:
        for kind in ("dv", "tr", "tl"):
            if b.get(kind):
                out.append(" ".join(b[kind]))
    return "\n".join(out) if len(out) > 1 else ""


def load(docs):
    toc = open(f"{RAW}/gita_prasthana_ltocd.html", encoding="utf-8").read()
    heads = toc_headings(toc)
    names = []
    for n in re.findall(r'href="(gita_\d\d_\d\dd\.html)"', toc):
        if n not in names:
            names.append(n)
    for n in names:
        path = f"{RAW}/{n}"
        if not os.path.exists(path):
            continue
        els = elements(open(path, encoding="utf-8").read())
        title = next((v for k, v in els if k == "title"), "")
        if not title:
            continue
        first = lambda key: next((v for k, v in els if k == key and v), "")
        sec, notes = sections(els)
        parts = []
        bha = render(sec["bha"], "Commentary — Gīta Bhāṣya")
        tat = render(sec["tat"], "Commentary — Gīta Tātparya")
        if notes:
            parts.append("\n".join(notes))
        if bha:
            parts.append(bha)
        if tat:
            parts.append(tat)
        parts.append(CREDIT)
        d = {"c": KEY, "t": f"Gīta Prasthana — {title}", "u": BASE + n.replace("d.html", ".html"),
             "h": heads.get(n, ""), "b": "\n\n".join(parts)}
        for fld, key in (("dv", "text"), ("tr", "tlit"), ("sy", "pada"), ("tl", "tran")):
            v = first(key)
            if v:
                d[fld] = v
        docs.append(d)


def main():
    docs = []
    load(docs)
    os.makedirs(OUT, exist_ok=True)
    with open(f"{OUT}/madhva_docs.jsonl", "w", encoding="utf-8") as f:
        for d in docs:
            f.write(json.dumps(d, ensure_ascii=False) + "\n")
    json.dump([[KEY, NAME, GROUP]], open(f"{OUT}/madhva_collections.json", "w", encoding="utf-8"), ensure_ascii=False)
    print(len(docs), "documents ->", f"{OUT}/madhva_docs.jsonl")


if __name__ == "__main__":
    main()
