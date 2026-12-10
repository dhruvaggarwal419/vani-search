"""DRY RUN ONLY. Builds restore_candidates.jsonl (inside build/sb_audit) = what WOULD be inserted into the site's SB for every verse the site lacks.
Nothing in site/, build/out/ or the database is touched. No text is generated: every field is copied from the Acharyas Folio PDF
(via its 'com-sb' documents for transliteration / synonyms / translation, and the PDF page text for the purport) and the Sanskrit comes later from GRETIL / Wikisource.
Purport rule: text after the heading PURPORT up to the next verse marker ('C.C.V #dvn'), the next '..@tr' marker or a 'COMMENTARY' heading. Anything that still
contains another ācārya's heading is flagged 'REVIEW'. Needs: audit.py run first (missing_verses.csv)."""
import json, re, csv, os
H = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(os.path.dirname(H))
exec(open(os.path.join(H, 'audit.py')).read().split('# 1. site docs')[0])
P = json.load(open(os.path.join(ROOT, 'build/out/pdf_pages.json')))
starts = [0]; txt = []; off = 0
for i in range(1862, 22602): txt.append(P[i])
lines = "\n".join(txt).translate(BAL).split("\n")
marks = [(i, re.match(r"^(\d+)\.(\d+)\.(\d+)(?:-(\d+))?\s+#dvn", l)) for i, l in enumerate(lines)]; marks = [(i, m) for i, m in marks if m]
pur = {}
for k, (i, m) in enumerate(marks):
    end = marks[k + 1][0] if k + 1 < len(marks) else len(lines); seg = lines[i:end]
    pj = next((j for j, l in enumerate(seg) if l.strip() == "PURPORT"), None); body = []; flag = ""
    if pj is not None:
        for l in seg[pj + 1:]:
            if re.match(r"^\d\d\.\d\d\.\d+\S*\s*@tr", l) or l.strip() == "COMMENTARY": break
            body.append(l)
        t = "\n".join(body).strip()
        if re.search(r"^(Viśvanātha|Sanātana|Śrīdhara|Jīva|Vijayadhvaja|Vallabha|Madhva)", t, re.M): flag = "REVIEW: other ācārya heading inside"
        pur[(int(m[1]), int(m[2]), int(m[3]), int(m[4] or m[3]))] = (t, flag)
com = {}
for l in open(os.path.join(ROOT, 'build/out/docs.jsonl'), encoding='utf-8'):
    if l.startswith('{"c": "com-sb"'):
        d = json.loads(l); r = rng(d['r']); com[r] = d
n = ok = 0
with open(os.path.join(H, 'restore_candidates.jsonl'), 'w', encoding='utf-8') as f:
    for row in csv.DictReader(open(os.path.join(H, 'missing_verses.csv'))):
        c, ch, v = int(row['canto']), int(row['chapter']), int(row['verse'])
        key = next((k for k in com if k[0] == c and k[1] == ch and k[2] <= v <= k[3]), None)
        if not key or key[2] != v: continue          # only the first verse of a grouped passage starts a record
        d = com[key]; t, fl = pur.get(key, ("", ""))
        rec = {"ref": d['r'], "canto": c, "chapter": ch, "translit": d.get('tr', ''), "synonyms": d.get('sy', ''), "translation": d.get('tl', ''), "purport": t, "purport_flag": fl,
               "pdf_pages": d.get('pg'), "source": "Acharyas Folio.pdf (Prabhupāda's translation/purport as printed there)", "sanskrit_devanagari": None, "sanskrit_source": "TODO GRETIL/Wikisource"}
        rec["needs_review"] = [x for x in ([fl] if fl else []) + (["no translation in PDF"] if not rec['translation'] else []) + (["no transliteration in PDF"] if not rec['translit'] else []) if x]
        f.write(json.dumps(rec, ensure_ascii=False) + "\n"); n += 1; ok += not rec['needs_review']
print("candidate records:", n, " without review flags:", ok)
