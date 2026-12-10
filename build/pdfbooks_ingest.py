"""Four text-edition PDFs -> one passage per PDF page, plus the PDF's own bookmark index (chapter -> passage), for Vāṇī Search v1.

  Brahmachari          (Bhakti Vikāsa Swami: Brahmacarya in Kṛṣṇa Consciousness + A Brahmacārī Reader)   group "Brahmachari Reader"
  Brain Gain           (Danavir Goswami, OCR text edition)                                              group "Brahmachari Reader"
  Satsvarūpa Dāsa Goswami compilation: Śrīla Prabhupāda-līlāmṛta, 6 volumes                              group "Prabhupada Lila"
  Giriraj Maharaj Memories (Giriraj Swami: I'll Build You a Temple - The Juhu Story)                    group "Prabhupada Lila"

Source PDFs: ~/Downloads (argv: --src DIR).   Output (build/out):
  <key>_docs.jsonl       one doc per PDF page, line p-1 = PDF page p (ids = collection start + p - 1, nothing skipped)
  <key>_structure.json   book metadata + the index tree (every entry: id, title, PDF page, children) taken ONLY from the PDF's own bookmarks
  pdfbooks_manifest.json progress manifest (per book: pages done, source file, size, timestamp)  - a finished book is skipped (use --force)
  pdfbooks_errors.log    pages that raised an error (the page is kept, empty, and the run goes on)
Index = the PDF bookmark outline (entries on the PDF's index pages themselves are left out). Nothing is invented: an entry that cannot be placed on a
page is written to pdfbooks_review.csv.

Text: running heads and printed page numbers (top / bottom strip) are removed (the printed number becomes the page label). Paragraph structure is
kept; bold / italic / indent are kept as private-use markers that the reader turns into <b> <i> and a quotation block:
  U+E001/U+E002 italic   U+E003/U+E004 bold   U+E010 heading line   U+E011 sub-heading line   U+E012 indented quotation line
Usage: python build/pdfbooks_ingest.py [--force] [--only key] [--src DIR]"""
import csv, json, os, re, sys, time, unicodedata
import fitz

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(ROOT, "build", "out")
SRC = os.path.expanduser(next((sys.argv[i + 1] for i, a in enumerate(sys.argv) if a == "--src"), "~/Downloads"))
I1, I2, B1, B2, H1, H2, Q1 = "", "", "", "", "", "", ""

BOOKS = {
    "brahmachari": dict(file="Brahmachari_Formatted.pdf", name="Brahmachari", group="Brahmachari Reader", first=26,
                        orig="Brahmacarya in Kṛṣṇa Consciousness (including A Brahmacārī Reader)", author="Bhakti Vikāsa Swami", flatten=False, ni_ranges=[],
                        note="Printed page numbers are shown first, the PDF page second."),
    "braingain": dict(file="Brain_Gain_Text_Edition.pdf", name="Brain Gain", group="Brahmachari Reader", first=20,
                      orig="Brain Gain: The Wisdom of Celibacy and Chastity", author="His Holiness Danavir Goswami", flatten=False, ni_ranges=[],
                      note="This is an OCR text edition: the text was read from scanned pages by the publisher of the PDF, so some words may contain recognition errors."),
    "satsvarupa": dict(file="Srila_Prabhupada_Lilamrita_Indexed.pdf", name="Sarsvarup Maharaj Compilations", group="Prabhupada Lila", first=19,
                       orig="Śrīla Prabhupāda-līlāmṛta (6 volumes in one PDF)", author="Satsvarūpa Dāsa Goswami", flatten=False, ni_ranges=[],
                       note="Volumes 1–6 of Śrīla Prabhupāda-līlāmṛta."),
    "juhu": dict(file="Juhu_Story_Text_Edition.pdf", name="Giriraj Maharaj Memories", group="Prabhupada Lila", first=9,
                 orig="I'll Build You a Temple: The Juhu Story", author="Giriraj Swami", flatten=True, ni_ranges=[(621, 698)],
                 note="Original title: I'll Build You a Temple — The Juhu Story. The Index of Verses and General Index (PDF pages 621–694) are shown but not searched."),
}


def fold(s):
    s = unicodedata.normalize("NFKD", s)
    return re.sub(r"[^a-z0-9]+", " ", "".join(c for c in s if not unicodedata.combining(c)).lower()).strip()


def is_bold(sp): return bool(sp["flags"] & 16) or "Bold" in sp["font"]
def is_ital(sp): return bool(sp["flags"] & 2) or "Italic" in sp["font"] or "Oblique" in sp["font"]


def page_lines(page):
    """[(x0, y0, y1, size, [spans], block_no)] of text lines, reading order"""
    out = []
    for bi, b in enumerate(page.get_text("dict", sort=True)["blocks"]):
        if b["type"] != 0:
            continue
        for l in b["lines"]:
            sp = [s for s in l["spans"] if s["text"].strip() or s["text"]]
            if sp:
                out.append((l["bbox"][0], l["bbox"][1], l["bbox"][3], max(s["size"] for s in sp), sp, bi))
    return out


def body_stats(doc, sample):
    """body font size and the left margin of body text, from sample pages"""
    from collections import Counter
    sz, xs = Counter(), Counter()
    for p in sample:
        for x0, y0, y1, size, sp, bi in page_lines(doc[p - 1]):
            n = sum(len(s["text"]) for s in sp)
            sz[round(size, 1)] += n
    body = sz.most_common(1)[0][0] if sz else 11
    for p in sample:
        H = doc[p - 1].rect.height
        for x0, y0, y1, size, sp, bi in page_lines(doc[p - 1]):
            if abs(size - body) < 0.6 and 0.08 * H < y0 < 0.92 * H:
                xs[round(x0)] += sum(len(s["text"]) for s in sp)
    return body, (xs.most_common(1)[0][0] if xs else 50)


def line_text(spans, dom_bold, dom_ital):
    out = ""
    for s in spans:
        t = s["text"].replace("­", "")
        if not t:
            continue
        if not t.strip():
            out += t; continue
        b, i = is_bold(s) and not dom_bold, is_ital(s) and not dom_ital
        lead, core, tail = re.match(r"^(\s*)(.*?)(\s*)$", t, re.S).groups()
        if b: core = B1 + core + B2
        if i: core = I1 + core + I2
        out += lead + core + tail
    return out


def clean_markers(t):           # adjacent markers of one run (</b><b>) merge
    for a, b in ((B2 + B1, ""), (I2 + I1, ""), (B2 + " " + B1, " "), (I2 + " " + I1, " ")):
        t = t.replace(a, b)
    return t


def page_text(page, body, left):
    """-> (printed page label or '', text with markers). Header / footer strips are dropped."""
    H = page.rect.height
    ls = page_lines(page)
    label = ""
    keep = []
    for x0, y0, y1, size, sp, bi in ls:
        txt = "".join(s["text"] for s in sp).strip()
        if size < body - 1.2 and (y1 < 0.085 * H or y0 > 0.925 * H):          # running head / foot: small type in the top or bottom strip
            if re.fullmatch(r"[ivxlcdm]+|\d{1,4}", txt, re.I) and not label:
                label = txt
            continue
        keep.append((x0, y0, y1, size, sp, bi))
    # blocks -> paragraphs: a new paragraph where the block changes
    paras, cur, curb = [], [], None
    for L in keep:
        if curb is not None and L[5] != curb and cur:
            paras.append(cur); cur = []
        cur.append(L); curb = L[5]
    if cur:
        paras.append(cur)
    out = []
    for P in paras:
        sp_all = [s for L in P for s in L[4] if s["text"].strip()]
        if not sp_all:
            continue
        dom_b = all(is_bold(s) for s in sp_all)
        dom_i = all(is_ital(s) for s in sp_all)
        size = max(L[3] for L in P)
        lines = [clean_markers(line_text(L[4], dom_b, dom_i)).strip() for L in P]
        lines = [x for x in lines if x]
        if not lines:
            continue
        plain = [re.sub("[-]", "", x) for x in lines]
        avg = sum(len(x) for x in plain) / len(plain)
        verse = len(lines) >= 2 and avg < 42 and not any(x.endswith("-") for x in plain)
        if verse:
            txt = "\n".join(x for x in lines)
        else:
            txt = ""
            for x in lines:
                txt = txt + x if (txt.endswith("-") and x[:1].islower()) else (txt + " " + x if txt else x)       # a hyphen at the line end is kept (never guessed away)
        txt = re.sub(r"[ \t]+", " ", txt).strip()
        x0 = min(L[0] for L in P)
        if dom_b and len(plain) <= 4 and avg < 110:
            mark = H1 if size > body + 0.8 else H2
            txt = mark + txt.replace("\n", " ")
        elif x0 > left + 10 and not dom_b:
            txt = "\n".join(Q1 + t for t in txt.split("\n"))
        if dom_i and not dom_b:
            txt = I1 + txt.replace("\n", I2 + "\n" + I1) + I2 if not txt.startswith(Q1) else txt
        out.append(txt)
    return label, "\n\n".join(out)


def build_tree(toc, first, flatten):
    """PDF bookmarks -> nested nodes (only entries on or after the first content page); ids are stable (order of the outline)"""
    nodes, stack, n = [], [], 0
    for lv, title, pg in toc:
        n += 1
        if pg < first or pg < 1:
            continue
        lv = min(lv, 2) if flatten else lv
        nd = {"id": n, "t": re.sub(r"\s+", " ", title).strip(), "p": pg, "lv": lv, "c": []}
        while stack and stack[-1]["lv"] >= lv:
            stack.pop()
        (stack[-1]["c"] if stack else nodes).append(nd)
        stack.append(nd)
    return nodes


def flat(nodes, path=()):
    for nd in nodes:
        yield nd, path
        yield from flat(nd["c"], path + (nd,))


def para_index(text, title):
    """index of the paragraph where the passage title appears (heading line), else None"""
    tail = re.split(r"\s+[—–]\s+", title, 1)[-1]
    tail = re.sub(r"^\d+(\.\d+)*[.\s]+", "", tail)
    k = fold(tail)[:28]
    if len(k) < 6:
        return None
    for i, p in enumerate(text.split("\n\n")):
        if k in fold(re.sub("[-]", "", p))[: len(k) + 40]:
            return i
    return None


def run(key, cfg, force):
    man_p = os.path.join(OUT, "pdfbooks_manifest.json")
    man = json.load(open(man_p)) if os.path.exists(man_p) else {}
    src = os.path.join(SRC, cfg["file"])
    doc = fitz.open(src)
    N = doc.page_count
    ent = man.get(key, {})
    if not force and ent.get("done") and ent.get("pages") == N and ent.get("size") == os.path.getsize(src) and os.path.exists(f"{OUT}/{key}_docs.jsonl"):
        print(f"{key}: up to date ({N} pages)"); return
    t0 = time.time()
    toc = doc.get_toc()
    tree = build_tree(toc, cfg["first"], cfg["flatten"])
    fl = [(nd, path) for nd, path in flat(tree)]
    # active node of a page: the last node (outline order) that starts on or before the page
    starts = sorted(fl, key=lambda x: (x[0]["p"], x[0]["id"]))
    body, left = body_stats(doc, [p for p in range(cfg["first"], min(N, cfg["first"] + 400), 7)])
    print(f"{key}: {N} pages, {len(toc)} bookmarks ({len(fl)} used), body {body}pt left {left}")
    errs, review, rows = [], [], []
    ni_rng = cfg["ni_ranges"]
    texts = []
    for p in range(1, N + 1):
        try:
            label, txt = page_text(doc[p - 1], body, left)
        except Exception as e:
            errs.append(f"{key} p.{p}: {e!r}"); label, txt = "", ""
        texts.append((label, txt))
    for nd, _ in fl:                                    # printed page label of every index entry (shown beside the PDF page)
        nd["l"] = texts[nd["p"] - 1][0] if 1 <= nd["p"] <= N else ""
    for p in range(1, N + 1):
        label, txt = texts[p - 1]
        act = None
        new = []
        for nd, path in starts:
            if nd["p"] < p: act = (nd, path)
            elif nd["p"] == p: new.append((nd, path))
            else: break
        ps = []
        if new:
            pis = [para_index(txt, nd["t"]) for nd, _ in new]
            late = any((pi or 0) > 0 for pi in pis)
            if act and late:
                ps.append([act[0]["id"], act[0]["t"], 1, 0])
            for (nd, _), pi in zip(new, pis):
                ps.append([nd["id"], nd["t"], 0, pi or 0])
                if pi is None:
                    review.append((key, nd["id"], nd["t"], p, "title not found as a heading on its page (kept at the top of the page)"))
        elif act:
            ps.append([act[0]["id"], act[0]["t"], 1, 0])
        cur = (new[-1] if new else act)
        t = cur[0]["t"] if cur else ("Cover" if p == 1 else "Front matter")
        par = cur[1][-1] if cur and cur[1] else None
        h = par["t"] if par else (cur[0]["t"] if cur else cfg["name"])
        ni = (p < cfg["first"] and not (cfg["first"] > 1 and False)) or any(a <= p <= b for a, b in ni_rng) or not txt.strip()
        pgl = (f"p. {label}" + (f" (PDF {p})" if label and label != str(p) else "")) if label else f"PDF p. {p}"
        d = {"c": key, "t": t, "h": h, "d": h, "p": pgl, "b": txt or "[This PDF page has no text — it is a picture or blank page.]", "pg": (f"p. {label}" + (f" (PDF {p})" if label and label != str(p) else "")) if label else f"PDF p. {p}",
             "pdf": f"{key}-{(p - 1) // 50}.pdf", "pdfp": (p - 1) % 50 + 1, "pn": p, "ps": ps, "tw": 3}
        if ni:
            d["ni"] = 1
        rows.append(d)
    with open(f"{OUT}/{key}_docs.jsonl", "w", encoding="utf-8") as f:
        for d in rows:
            f.write(json.dumps(d, ensure_ascii=False) + "\n")
    def slim(nd): return {"id": nd["id"], "t": nd["t"], "p": nd["p"], "l": nd.get("l", ""), "c": [slim(c) for c in nd["c"]]}
    json.dump({"key": key, "name": cfg["name"], "group": cfg["group"], "original_title": cfg["orig"], "author": cfg["author"], "note": cfg["note"], "pages_total": N,
               "first_content_page": cfg["first"], "source_pdf": cfg["file"], "tree": [slim(n) for n in tree]},
              open(f"{OUT}/{key}_structure.json", "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    with open(f"{OUT}/pdfbooks_review.csv", "a", newline="", encoding="utf-8") as f:
        csv.writer(f).writerows(review)
    if errs:
        open(f"{OUT}/pdfbooks_errors.log", "a").write("\n".join(errs) + "\n")
    man[key] = {"done": True, "pages": N, "size": os.path.getsize(src), "file": cfg["file"], "nodes": len(fl), "review": len(review), "errors": len(errs), "at": time.strftime("%F %T")}
    json.dump(man, open(man_p, "w"), indent=1)
    print(f"{key}: {N} docs, {len(fl)} index entries, {len(review)} titles to review, {len(errs)} page errors, {time.time() - t0:.0f}s")


if __name__ == "__main__":
    os.makedirs(OUT, exist_ok=True)
    only = next((sys.argv[i + 1] for i, a in enumerate(sys.argv) if a == "--only"), None)
    rp = f"{OUT}/pdfbooks_review.csv"
    if os.path.exists(rp) and not only:
        os.remove(rp)
    for k, cfg in BOOKS.items():
        if only and k != only:
            continue
        run(k, cfg, "--force" in sys.argv)
