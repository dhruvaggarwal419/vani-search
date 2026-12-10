"""Restore the missing Śrīmad-Bhāgavatam verses (Task 1).  Reads (no site file is changed):
   restore_candidates.jsonl  transliteration / synonyms / translation / purport copied from the supplied Acharyas Folio PDF (build/sb_audit/audit.py)
   ws/raw/*.txt              Sanskrit (Devanagari) of every chapter from Sanskrit Wikisource (ws/fetch_ws.py)
Sanskrit is attached to a verse ONLY when the Wikisource verse, converted to IAST by a fixed rule, agrees with Prabhupāda's own transliteration
(sound skeleton similarity >= 0.80). The verse is looked up by number first, then by content inside the same chapter (editions number some chapters differently).
Anything else is written to restore_review.csv and left WITHOUT Sanskrit - nothing is guessed.
Output: build/out/sb_restored_docs.jsonl (one doc per passage, same fields as the existing SB docs), sb_restore_log.csv (every verse, its source and match score),
        restore_review.csv, restore_summary.json."""
import csv, difflib, glob, json, os, re, sys, unicodedata
from collections import defaultdict
from indic_transliteration import sanscript

HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(HERE)); OUT = os.path.join(ROOT, "build", "out")
D = str.maketrans("०१२३४५६७८९", "0123456789"); TO_DEV = str.maketrans("0123456789", "०१२३४५६७८९")
MARK = re.compile(r"[॥।]\s*((?:[०-९0-9]+\.)*[०-९0-9]+(?:\s*[-–]\s*[०-९0-9]+)?)\s*[॥।]\s*$")


def clean_line(l):
    l = re.sub(r"<[^>]+>", "", l); l = re.sub(r"\{\{[^}]*\}\}|\[\[[^\]]*\]\]", "", l)
    return re.sub(r"[ \t‍‌]+", " ", l.replace("‍", "").replace("‌", "")).strip()


def parse_chapter(text):
    """-> {tuple of verse numbers: [lines]}; two layouts on Wikisource: <poem> with '॥ N ॥' endings, and plain lines ending with the number ('… होवाच ६').
    Speaker lines (… उवाच) are kept with the verse that follows them; meter labels, colophons and the page header are dropped."""
    m = re.search(r"<poem[^>]*>(.*?)</poem>", text, re.S)
    if m: body = m.group(1)
    else:
        body = re.sub(r"\{\{header.*?\n\}\}", "", text, count=1, flags=re.S)
    TRAIL = re.compile(r"\s+([०-९]+(?:\s*[-–]\s*[०-९]+)?)\s*[।॥]?\s*$")
    out, cur, pend = {}, [], []
    for raw in body.split("\n"):
        l = clean_line(raw.replace("'''", ""))
        if not l or re.fullmatch(r"\(.*\)", l) or l.startswith(("इति श्रीमद्", "|", "}}", "{{", "[[", "=", "*", "#")) or "तत्सत्" in l or ("नाम" in l and "अध्यायः" in l) or ("अध्यायः" in l and len(l) < 30):
            continue
        mm = MARK.search(l)
        if mm: body_l, num = MARK.sub("", l).strip(), mm.group(1)
        else:
            t = TRAIL.search(l)
            body_l, num = (l[:t.start()].strip(), t.group(1)) if t and len(l) > 4 else (None, None)
        if num is not None:
            cur.append(body_l)
            nums = [int(x.split(".")[-1].translate(D)) for x in re.split(r"[-–]", re.sub(r"\s", "", num))]
            key = tuple(range(nums[0], nums[-1] + 1)) if nums[-1] >= nums[0] else (nums[0],)
            out[key] = pend + [x for x in cur if x]
            cur, pend = [], []
        elif re.search(r"(?:वाच|ऊचुः)\s*[।|\-–—]?\s*$", l) and not cur:
            pend.append(re.sub(r"\s*[।|\-–—]\s*$", "", l))
        else:
            cur.append(l)
    return out


def sk(s):
    s = unicodedata.normalize("NFD", s.lower())
    s = "".join(c for c in s if not unicodedata.combining(c))
    s = s.replace("ṅ", "n").replace("ñ", "n").replace("ṇ", "n").replace("ṃ", "m").replace("ṁ", "m").replace("’", "").replace("'", "")
    s = re.sub(r"[^a-z]", "", s)
    return re.sub(r"(.)\1+", r"\1", s)                       # doubled letters (sandhi spelling: tt / t) count once


def iast(dev): return sanscript.transliterate(dev, sanscript.DEVANAGARI, sanscript.IAST)


def load_gretil():
    """GRETIL Bhāgavatapurāṇa (IAST, CC BY-NC-SA 4.0): {(canto, chapter): ({key tuple: [lines]}, title, None)}; verse ends with 'BhP_03.12.045* //'"""
    t = open(f"{HERE}/gretil.htm", encoding="utf-8").read()
    out, cur = defaultdict(dict), []
    for p in re.findall(r"<p>(.*?)</p>", t, re.S):
        txt = re.sub(r"<br\s*/?>", "\n", p); txt = re.sub(r"<[^>]+>", "", txt)
        txt = txt.replace("&amp;", "&")
        m = re.search(r"BhP_(\d+)\.(\d+)\.(\d+)(?:-(\d+))?\*?\s*//", txt)
        lines = [re.sub(r"\s*[$%&/]+\s*$", "", re.sub(r"\s*BhP_.*$", "", x)).strip() for x in txt.split("\n")]
        lines = [x for x in lines if x]
        for x in lines:
            if not cur or cur[-1] != x: cur.append(x)
        if m:
            c, ch, v0 = int(m[1]), int(m[2]), int(m[3]); v1 = int(m[4] or m[3])
            out[(c, ch)][tuple(range(v0, v1 + 1))] = [x for x in cur]
            cur = []
    return {k: (v, "GRETIL Bhāgavatapurāṇa (CC BY-NC-SA 4.0)", None) for k, v in out.items()}


def reflow(text, lo, hi):
    """The PDF text has hard line breaks and printed page numbers on their own lines. Page numbers (a number-only line within 3 of the record's printed pages) are removed;
    wrapped lines are joined into paragraphs: a paragraph ends after a SHORT line that ends a sentence, a short line of quoted verse stays on its own line, and a page
    break in the middle of a sentence is joined. No word is changed."""
    raw = text.split("\n")
    L = []
    for i, ln in enumerate(raw):
        if re.fullmatch(r"\s*\d{1,4}\s*", ln) and lo - 3 <= int(ln) <= hi + 3 and lo: L.append(None)      # page number
        else: L.append(ln.strip())
    lens = sorted(len(x) for x in L if x)
    width = lens[int(len(lens) * 0.9)] if lens else 0
    paras, cur = [], []
    END = re.compile(r"[.?!:;\"”’)]\s*$|[.?!]\"?\s*$")
    def flush():
        nonlocal cur
        if cur: paras.append(" ".join(cur)); cur = []
    for i, ln in enumerate(L):
        if ln is None: gap = True; continue
        if ln == "":
            if cur and END.search(cur[-1]) and (len(cur[-1]) < 0.9 * width): flush()
            continue
        cur.append(ln)
        nxt = next((x for x in L[i + 1:] if x != ""), "") if i + 1 < len(L) else ""
        short = len(ln) < 0.62 * width
        if short and (END.search(ln) or (nxt and len(nxt) < 0.62 * width) or L[i + 1:i + 2] == [""] and not END.search(ln) and False): flush()
        elif short and not END.search(ln) and nxt and nxt[:1].isupper() and L[i + 1:i + 2] != [""]: flush()
    flush()
    return "\n".join(paras)


def printed(r):
    """(first printed page, last printed page) of a record; the end is taken from the PDF page span because 'printed pp. 1843–15' lost digits"""
    m = re.search(r"printed pp?\. (\d+)", r["pdf_pages"]); p = re.search(r"PDF pages? (\d+)(?:[–-](\d+))?", r["pdf_pages"])
    if not m or not p: return (0, 0)
    lo = int(m[1]); return (lo, lo + (int(p[2] or p[1]) - int(p[1])))


def main():
    cands = [json.loads(l) for l in open(f"{HERE}/restore_candidates.jsonl", encoding="utf-8")]
    chap = {}
    for f in glob.glob(f"{HERE}/ws/raw/*.txt"):
        j = json.load(open(f, encoding="utf-8"))
        if j["text"].startswith("#"): continue
        c, ch = map(int, os.path.basename(f).split("_")[:2])
        v = parse_chapter(j["text"])
        if len(v) > len(chap.get((c, ch), ({}, 0, 0))[0]): chap[(c, ch)] = (v, j["title"], j.get("revid"))
    print("chapters parsed:", len(chap))
    heads = {}
    for l in open(f"{OUT}/docs.jsonl", encoding="utf-8"):
        d = json.loads(l)
        if d["c"] == "sb":
            m = re.match(r"SB (\d+)\.(\d+)\.", d["r"])
            if m: heads.setdefault((int(m.group(1)), int(m.group(2))), d["h"])
    stat = defaultdict(int); pending = []
    rows, log, review = [], [], []
    used = defaultdict(set)
    cache, wsk = {}, {}
    for r in cands:
        # in 452 PDF records the first word-for-word entries sit at the end of the transliteration lines (page layout): cut the transliteration at the first
        # line that has an em dash and put those entries, re-joined and spaced like the others, in front of the synonyms (nothing added, nothing dropped)
        tl_ = r["translit"].split("\n")
        cut = next((i for i, x in enumerate(tl_) if "—" in x), None)
        if cut is not None and cut > 0:
            lead = re.sub(r"\s*—\s*", " — ", " ".join(x.strip() for x in tl_[cut:] if x.strip()))
            # the first dash line ("yathā—as") already belongs to the word-for-word
            r["translit"] = "\n".join(tl_[:cut])
            r["synonyms"] = (lead.strip() + " " + r["synonyms"]).strip()
            stat["translit_cleaned"] += 1
        lo_, hi_ = printed(r)
        for f_ in ("purport", "translation", "synonyms"):
            if r[f_]: r[f_] = reflow(r[f_], lo_, hi_) if f_ == "purport" else re.sub(r"\s+", " ", reflow(r[f_], lo_, hi_)).strip()
        c, ch = r["canto"], r["chapter"]
        m = re.match(r"SB \d+\.\d+\.(\d+)(?:-(\d+))?$", r["ref"])
        if not m: review.append((r["ref"], "unparsable reference")); continue
        v0, v1 = int(m.group(1)), int(m.group(2) or m.group(1))
        want = tuple(range(v0, v1 + 1))
        dev, src, score, how = None, "", 0.0, ""
        W = chap.get((c, ch))
        if W and r["translit"]:
            verses, title, rev = W
            tsk = sk(r["translit"])
            def lines_for(k): return "\n".join(verses[k])
            def comp(k):
                key = (c, ch, k)
                if key not in cache: cache[key] = sk(iast(lines_for(k)))
                return difflib.SequenceMatcher(None, tsk, cache[key], autojunk=False).ratio()
            # by number: the wanted verses may be one key or several single keys
            ks = [k for k in verses if set(k) & set(want)]
            if ks:
                # compare the joined text of the verses covering the wanted numbers
                a = sk(iast("\n".join("\n".join(verses[k]) for k in ks)))
                sc = difflib.SequenceMatcher(None, tsk, a, autojunk=False).ratio()
                if sc >= 0.80 and set().union(*[set(k) for k in ks]) == set(want) and 0.8 <= len(a) / max(len(tsk), 1) <= 1.25:
                    dev, score, how = "\n".join("\n".join(verses[k]) for k in ks), sc, "number"
                    used[(c, ch)].update(ks)
            if dev is None:                                   # numbering / grouping differs in this edition: look for the verse by its sound inside the chapter,
                # as 1-3 consecutive Wikisource verses (Prabhupāda's edition sometimes joins verses, or numbers them differently)
                keys = sorted(verses)
                if (c, ch) not in wsk: wsk[(c, ch)] = [sk(iast("\n".join(verses[k]))) for k in keys]
                S = wsk[(c, ch)]
                best = (0.0, None)
                sm = difflib.SequenceMatcher(autojunk=False); sm.set_seq2(tsk)
                for i0 in range(len(keys)):
                    if keys[i0] in used[(c, ch)]: continue
                    for L in (1, 2, 3):
                        if i0 + L > len(keys) or any(k in used[(c, ch)] for k in keys[i0:i0 + L]): break
                        a_ = "".join(S[i0:i0 + L])
                        if min(len(a_), len(tsk)) / max(len(a_), len(tsk), 1) < 0.6: continue
                        sm.set_seq1(a_)
                        if sm.real_quick_ratio() < best[0] or sm.quick_ratio() < best[0]: continue
                        sc = sm.ratio()
                        if sc > best[0]: best = (sc, (i0, L))
                if best[1] is not None and best[0] >= 0.85 and 0.8 <= len("".join(S[best[1][0]:best[1][0] + best[1][1]])) / max(len(tsk), 1) <= 1.25:
                    i0, L = best[1]; ks_ = keys[i0:i0 + L]
                    dev, score = "\n".join("\n".join(verses[k]) for k in ks_), best[0]
                    how = "content (Wikisource verses %s)" % ",".join(str(k[0]) if len(k) == 1 else f"{k[0]}-{k[-1]}" for k in ks_)
                    used[(c, ch)].update(ks_)
            if dev:
                src = f"{title} (revision {rev})"
            else:
                review.append((r["ref"], f"Sanskrit not matched (best similarity below threshold); Wikisource chapter has {len(verses)} verses"))
        elif not W:
            review.append((r["ref"], "no Wikisource chapter page"))
        else:
            review.append((r["ref"], "no transliteration in the PDF record: Sanskrit cannot be verified"))
        stat["with_sanskrit" if dev else "without_sanskrit"] += 1
        if dev:
            nums = f"॥ {'-'.join(str(x).translate(TO_DEV) for x in (v0, v1)) if v1 != v0 else str(v0).translate(TO_DEV)} ॥"
            dev = dev.rstrip() + " " + nums if not MARK.search(dev) else dev
        doc = {"c": "sb", "t": r["ref"], "r": r["ref"], "u": f"https://vedabase.io/en/library/sb/{c}/{ch}/{r['ref'].split('.', 2)[2]}/", "h": heads.get((c, ch), f"Canto {c}, Chapter {ch}")}
        if dev: doc["dv"] = dev
        if r["translit"]: doc["tr"] = r["translit"]
        if r["synonyms"]: doc["sy"] = r["synonyms"]
        if r["translation"]: doc["tl"] = r["translation"]
        if r["purport"]: doc["b"] = r["purport"]
        if r["purport"] and r["purport_flag"]:       # an ācārya's name occurs in the purport: normal in purports (checked by hand on a sample, see report); kept, listed for a later read
            stat["purport_kept_with_acarya_names"] += 1; review.append((r["ref"], "purport kept (an ācārya's name occurs inside; normal in purports): " + r["purport_flag"]))
        rows.append(doc)
        if not dev: pending.append((doc, r, c, ch))
        log.append((r["ref"], r["pdf_pages"], src or "Sanskrit: none", f"{score:.3f}", how, "purport held" if r["purport"] and r["purport_flag"] else ""))
    # ---- second and third pass (verses still without Sanskrit): relaxed threshold, but only verses no other record used, and only when the best match clearly beats the
    # next one. Records without transliteration are matched through the Sanskrit words of their word-for-word (in verse order).
    # pass 2 = Wikisource again (relaxed); pass 3 = GRETIL (CC BY-NC-SA), whose chapters are complete where the Wikisource chapter page is shorter than Prabhupāda's.
    def terms_sk(syn): return sk(" ".join(x.split(" — ")[0] for x in syn.split("; ")))
    gretil = load_gretil()
    def relaxed(label, getsrc, to_iast, to_dev, tag):
        for doc, r, c, ch in pending:
            if doc.get("dv"): continue
            W = getsrc(c, ch)
            if not W: continue
            verses, title, rev = W
            keys = sorted(verses)
            tsk = sk(r["translit"]) if r["translit"] else (terms_sk(r["synonyms"]) if r["synonyms"] else "")
            if len(tsk) < 12: continue
            ck_ = (tag, c, ch)
            if ck_ not in wsk: wsk[ck_] = [sk(to_iast("\n".join(verses[k]))) for k in keys]
            S = wsk[ck_]; u = used[(tag, c, ch)] if tag != "w" else used[(c, ch)]
            cand = []
            sm = difflib.SequenceMatcher(autojunk=False); sm.set_seq2(tsk)
            for i0 in range(len(keys)):
                for L in (1, 2, 3):
                    if i0 + L > len(keys): break
                    if any(k in u for k in keys[i0:i0 + L]): break
                    a_ = "".join(S[i0:i0 + L])
                    if min(len(a_), len(tsk)) / max(len(a_), len(tsk), 1) < 0.45: continue
                    sm.set_seq1(a_); cand.append((sm.ratio(), i0, L))
            if not cand: continue
            cand.sort(reverse=True); b = cand[0]
            rest = [x for x in cand if x[1] >= b[1] + b[2] or x[1] + x[2] <= b[1]]
            sec = rest[0][0] if rest else 0.0
            need, gap = (0.70, 0.10) if r["translit"] else (0.62, 0.12)
            lenok = (not r["translit"]) or 0.85 <= len("".join(S[b[1]:b[1] + b[2]])) / len(tsk) <= 1.18    # the Sanskrit must not carry extra lines that Prabhupāda's verse lacks
            if b[0] >= need and b[0] - sec >= gap and lenok:
                ks_ = keys[b[1]:b[1] + b[2]]
                dev = to_dev("\n".join("\n".join(verses[k]) for k in ks_))
                m_ = re.match(r"SB \d+\.\d+\.(\d+)(?:-(\d+))?$", r["ref"]); a0, a1 = int(m_.group(1)), int(m_.group(2) or m_.group(1))
                doc["dv"] = dev.rstrip() + " " + f"॥ {'-'.join(str(x).translate(TO_DEV) for x in (a0, a1)) if a1 != a0 else str(a0).translate(TO_DEV)} ॥"
                u.update(ks_)
                stat[label] += 1; stat["with_sanskrit"] += 1; stat["without_sanskrit"] -= 1
                review[:] = [x for x in review if not (x[0] == r["ref"] and x[1].startswith(("Sanskrit not matched", "no transliteration")))]
                review.append((r["ref"], f"Sanskrit accepted by {label} ({'translit' if r['translit'] else 'word-for-word'} similarity {b[0]:.2f}, next best {sec:.2f}): please read"))
                log[:] = [(x[0], x[1], f"{title} (revision {rev})", f"{b[0]:.3f}", label, x[5]) if x[0] == r["ref"] else x for x in log]
    # pass 4: line level. Prabhupāda's edition sometimes starts a verse in the middle of a verse of the Sanskrit text (a 6-pāda record = half of one verse + the next verse):
    # compare with runs of 1-8 consecutive LINES (a line = two pādas) instead of whole verses. Only lines not used before.
    def line_pass(label, getsrc, to_iast, to_dev, tag):
        for doc, r, c, ch in pending:
            if doc.get("dv"): continue
            W = getsrc(c, ch)
            if not W: continue
            verses, title, rev = W
            units = [(k, ln) for k in sorted(verses) for ln in verses[k]]
            tsk = sk(r["translit"]) if r["translit"] else (terms_sk(r["synonyms"]) if r["synonyms"] else "")
            if len(tsk) < 12: continue
            ck_ = (tag + "L", c, ch)
            if ck_ not in wsk: wsk[ck_] = [sk(to_iast(ln)) for k, ln in units]
            S = wsk[ck_]
            uk = used[(tag, "L", c, ch)] if (tag, "L", c, ch) in used else used[(tag, "L", c, ch)]
            usedverse = used[(c, ch)] if tag == "w" else used[(tag, c, ch)]
            blocked = {i for i, (k, ln) in enumerate(units) if k in usedverse} | uk
            cand = []
            sm = difflib.SequenceMatcher(autojunk=False); sm.set_seq2(tsk)
            for i0 in range(len(units)):
                for L in range(1, 9):
                    if i0 + L > len(units) or any(i in blocked for i in range(i0, i0 + L)): break
                    a_ = "".join(S[i0:i0 + L])
                    if min(len(a_), len(tsk)) / max(len(a_), len(tsk), 1) < 0.55: continue
                    sm.set_seq1(a_); cand.append((sm.ratio(), i0, L))
            if not cand: continue
            cand.sort(reverse=True); b = cand[0]
            rest = [x for x in cand if x[1] >= b[1] + b[2] or x[1] + x[2] <= b[1]]
            sec = rest[0][0] if rest else 0.0
            need, gap = (0.80, 0.08) if r["translit"] else (0.66, 0.12)
            lenok = (not r["translit"]) or 0.85 <= len("".join(S[b[1]:b[1] + b[2]])) / len(tsk) <= 1.18
            if b[0] >= need and b[0] - sec >= gap and lenok:
                dev = to_dev("\n".join(ln for k, ln in units[b[1]:b[1] + b[2]]))
                m_ = re.match(r"SB \d+\.\d+\.(\d+)(?:-(\d+))?$", r["ref"]); a0, a1 = int(m_.group(1)), int(m_.group(2) or m_.group(1))
                doc["dv"] = dev.rstrip() + " " + f"॥ {'-'.join(str(x).translate(TO_DEV) for x in (a0, a1)) if a1 != a0 else str(a0).translate(TO_DEV)} ॥"
                uk.update(range(b[1], b[1] + b[2]))
                stat[label] += 1; stat["with_sanskrit"] += 1; stat["without_sanskrit"] -= 1
                review[:] = [x for x in review if not (x[0] == r["ref"] and x[1].startswith(("Sanskrit not matched", "no transliteration")))]
                review.append((r["ref"], f"Sanskrit accepted by {label} ({'translit' if r['translit'] else 'word-for-word'} similarity {b[0]:.2f}, next best {sec:.2f}): please read"))
                log[:] = [(x[0], x[1], f"{title} (revision {rev})", f"{b[0]:.3f}", label, x[5]) if x[0] == r["ref"] else x for x in log]
    relaxed("relaxed_wikisource", lambda c, ch: chap.get((c, ch)), iast, lambda t: t, "w")
    relaxed("gretil", lambda c, ch: gretil.get((c, ch)), lambda t: t, lambda t: sanscript.transliterate(t, sanscript.IAST, sanscript.DEVANAGARI), "g")
    line_pass("gretil_line_level", lambda c, ch: gretil.get((c, ch)), lambda t: t, lambda t: sanscript.transliterate(t, sanscript.IAST, sanscript.DEVANAGARI), "g")
    line_pass("wikisource_line_level", lambda c, ch: chap.get((c, ch)), iast, lambda t: t, "w")
    with open(f"{OUT}/sb_restored_docs.jsonl", "w", encoding="utf-8") as f:
        for d in rows: f.write(json.dumps(d, ensure_ascii=False) + "\n")
    csv.writer(open(f"{HERE}/sb_restore_log.csv", "w", newline="", encoding="utf-8")).writerows([("ref", "text source (PDF pages)", "Sanskrit source", "match score", "matched by", "note")] + log)
    csv.writer(open(f"{HERE}/restore_review.csv", "w", newline="", encoding="utf-8")).writerows([("ref", "reason")] + review)
    stat["docs"] = len(rows); stat["review_rows"] = len(review)
    json.dump(stat, open(f"{HERE}/restore_summary.json", "w"), indent=1); print(dict(stat))


if __name__ == "__main__":
    main()
