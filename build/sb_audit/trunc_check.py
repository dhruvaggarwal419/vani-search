"""Refines purport_shorter_than_pdf.csv: is the site purport cut off (its end is inside the PDF purport, with more text after) or does it simply differ?"""
import json,re,csv,os
H=os.path.dirname(os.path.abspath(__file__)); ROOT=os.path.dirname(os.path.dirname(H))
exec(open(os.path.join(H,'audit.py')).read().split('# 1. site docs')[0])   # BAL, helpers only
P=json.load(open(os.path.join(ROOT,'build/out/pdf_pages.json'))); lines="\n".join(P[1862:22602]).translate(BAL).split("\n")
marks=[(i,re.match(r"^(\d+)\.(\d+)\.(\d+)(?:-(\d+))?\s+#dvn",l)) for i,l in enumerate(lines)]; marks=[(i,m) for i,m in marks if m]
pur={}
for k,(i,m) in enumerate(marks):
    end=marks[k+1][0] if k+1<len(marks) else len(lines); seg=lines[i:end]
    pj=next((j for j,l in enumerate(seg) if l.strip()=="PURPORT"),None)
    pur[f"SB {m[1]}.{m[2]}.{m[3]}"+(f"-{m[4]}" if m[4] and m[4]!=m[3] else "")]="\n".join(seg[pj+1:]) if pj is not None else ""
norm=lambda s:re.sub(r"[^a-zāīūṛṝḷṅñṭḍṇśṣṁḥ]","",s.lower())
docs={}
for i,l in enumerate(open(os.path.join(ROOT,'build/out/docs.jsonl'),encoding='utf-8')):
    if l.startswith('{"c": "sb"'): d=json.loads(l); docs[d['r']]=d
out=[]
for r in csv.DictReader(open(os.path.join(H,'purport_shorter_than_pdf.csv'))):
    p=norm(pur.get(r['ref'],"")); s=norm(docs[r['ref']].get('b',''))
    if not p: v="no_pdf_text_found"
    else:
        tail=s[-80:]; pos=p.find(tail)
        if pos<0: v="site_tail_not_in_pdf(differs)"
        else:
            rest=len(p)-(pos+len(tail)); v="SITE_TRUNCATED(pdf continues %d letters)"%rest if rest>300 else "same_ending(pdf has extra start/noise)"
    out.append((r['ref'],r['doc_id'],r['site_letters'],r['pdf_letters'],v))
with open(os.path.join(H,'purport_truncation_check.csv'),'w',newline='',encoding='utf-8') as f: w=csv.writer(f); w.writerow(['ref','doc_id','site_letters','pdf_letters','verdict']); w.writerows(out)
import collections; print(collections.Counter(re.sub(r'\(.*','',x[4]) for x in out))
