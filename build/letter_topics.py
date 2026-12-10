"""Topic categories for every built-in Letter (site-independent, re-runnable).

Sources (cached by build/crawl_siksamrta.py and build/crawl_vaniquotes.py in raw/letter-topics/):
  * Sikṣāmṛta (vedabase.cc/en/study/siksamrta): 33 topic categories, each listing its letters  -> 33 topics
  * Vaniquotes "Compilations from Letters": 4,960 keyword compilations that quote letters       -> 11 extra topics
    + extra evidence for Sikṣāmṛta topics (e.g. the "Doctor", "Medicine" compilations support Health)
A letter gets a topic when
  (a) a reference lists it under that topic AND its own text supports the topic (keyword rule score >= 1), or
  (b) its own text strongly supports the topic (score >= STRONG; >= WEAK for letters no reference covers).
Letters left with nothing go to "Miscellaneous / personal", so every letter has >= 1 topic.

Stable letter key = the vedabase letter slug (the last part of the letter URL, e.g. letter-to-acyutananda-15);
never the numeric document id (that changes with every index rebuild).

Run:  python3 build/letter_topics.py            -> build/out/letter_topics.json + letter_topics_review.csv
      python3 build/letter_topics.py --sample 60 -> also print random assignments with the matching words
"""
import csv, collections, difflib, json, os, random, re, sys

HERE = os.path.dirname(os.path.abspath(__file__))
RAW = os.path.join(HERE, "..", "raw", "letter-topics")
OUT = os.path.join(HERE, "out")
MAXT = 8                # at most this many topics per letter
STRONG, WEAK = 6, 3     # text-only assignment: score and at least 2 different matching words (letters no reference covers: WEAK)

# ---------------------------------------------------------------- topics: key, title, source, keyword rule, vaniquotes title stems (evidence)
# rule = words/phrases (regex fragments, matched on word starts, case-insensitive, diacritics removed)
T = []
def topic(title, source, rule, vq=()):
    key = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
    T.append(dict(key=key, title=title, source=source, rule=rule, vq=[v.lower() for v in vq]))

S = "Siksamrta"
topic("International Preaching", S, r"europe|africa|japan|australia|london|germany|paris|moscow|russia|america|new york|los angeles|san francisco|hawaii|fiji|mexico|canada|all over the world|western countr|abroad|overseas|foreign|england|toronto|montreal|melbourne|sydney|hong kong|nairobi|tokyo|boston|seattle|dallas|paris|geneva|france", ["America", "Japan", "England", "Japanese", "Moscow", "Immigration"])
topic("Financial Management", S, r"money|dollar|rupee|cheque|check for|bank|(?<!on )account(?! of)|donation|expense|payment|funds?\b|income|budget|loan|debt|salary|bill\b|treasurer|financ|contribution|price|cost\b|rs\.|\$\d", ["Dollars", "Rupees", "Donate", "Finances", "Payment", "Contribution", "Millions of dollars"])
topic("Chanting & Japa", S, r"chant|japa\b|\brounds\b|\bbeads|hare krsna,? hare|hare krishna,? hare|maha-?mantra|sixteen rounds", ["Chanting Sixteen Rounds", "Japa"])
topic("Spiritual Master & Disciple", S, r"guru\b|spiritual master|disciple|initiat|diksa|bona fide|spiritual name|my blessings", ["My disciples", "Initiated by", "After initiation"])
topic("Preaching", S, r"preach|propagat|spread (?:the|krsna|krishna)|convert|krsna consciousness movement|krishna consciousness movement", ["Preaching", "Preaching work"])
topic("Health", S, r"(?<!good )health|\bsick|illness|\bill\b|disease|medicine|doctor|hospital|fever|treatment|operation|heart|blood pressure|diabet|cough|\bpain\b|recover", ["Doctor", "Medicine", "Hospital", "My health"])
topic("Travel", S, r"travel|journey|flight|airplane|aeroplane|plane\b|ticket|arriv|depart|tour\b|leaving for|passport|visa\b|itinerary|by train|reach(?:ing)? (?:there|bombay|calcutta|delhi)", ["Travel", "Visit", "Immigration"])
topic("Vrindavan", S, r"vrindaban|vrndavana|vrindavan|mathura|radha-?damodara|govardhana|vrndavan|keshi ghat", ["Goloka Vrndavana - Krsnaloka"])
topic("Sankirtana & Public Programs", S, r"sankirtan|\bkirtana\b|procession|public program|harinama|festival|pandal|rath", ["Sankirtana movement", "Sankirtana party"])
topic("Sadhana & Spiritual Practice", S, r"regulative principles|four rules|illicit sex|no meat|gambling|intoxicat|tobacco|rise early|mangala|spiritual life|sadhana|devotional service|strictly follow|1[0-9]? ?rounds|follow the principles", ["Cleanliness"])
topic("Lord Caitanya & Gaudiya Tradition", S, r"caitanya|gaudiya|gosvami|goswami|rupa\b|sanatana|bhaktisiddhanta|guru maharaja|nityananda|advaita|vaisnava|vaishnava|mahaprabhu", ["Grace of Lord Caitanya", "Mercy of Lord Caitanya", "Nityananda"])
topic("Book Publishing", S, r"\bbooks?\b|publish|printing|printer|bbt\b|edition|manuscript|bhagavatam|translation|proof|dictaphone|typing|editor|press\b|typesetting|paper\b|binding", ["Publishing our books", "Edition", "Pages", "Article"])
topic("Deity Worship", S, r"deit(?:y|ies)|arotik|arati (?:ceremony|time)|\barati\b(?! \w+ (?:das|dasa))|altar|temple room|bhoga|pujari|abhiseka|worship(?:ing)? (?:of )?(?:the )?(?:deit|lord|sri)", ["Deity worship", "Deity room", "Radha-Krsna worship", "Installed"])
topic("Soul, Maya & Material World", S, r"(?<!life and )\bsoul|\bmaya\b|material world|illusion|conditioned|material nature|transmigration|birth and death|material body|false ego|modes of", ["Repetition of birth and death", "Birth, death, old age and disease"])
topic("Mayapur", S, r"mayapur|mayapura|navadwip|navadvip|sridham", [])
topic("Back to Godhead Magazine", S, r"\"back to godhead\"|back to godhead (?:magazine|issue|office|press|article)|\bbtg\b|magazine", ["BTG", "Magazines"])
topic("Book Distribution", S, r"distribut|\bsell|\bsales?\b|selling|bookstall|librar|book sales|sankirtana party", ["Distributing", "Sankirtana party"])
topic("Women in Krishna Consciousness", S, r"\bwomen|\bwoman|\bladies|\blady|\bgirls?\b|sisters|female|mataji", ["Good wife"])
topic("Marriage & Family Life", S, r"marri|wedding|husband|\bwife|married life|household|grhastha|\bchild|family|baby|pregnan|divorce|engage(?:d|ment)", ["Marriage", "Husband and wife", "Good wife", "Grhastha"])
topic("Prasadam", S, r"prasadam|prasada\b|feast|offered food|cooking|kitchen|sweets|foodstuff|\bcook", ["Prasadam distribution", "Take prasadam"])
topic("Farm Projects & Cow Protection", S, r"\bfarm|\bcows?\b|cow protection|agricultur|\bbulls?\b|\boxen|\bmilk|village|new vrindaban|new vrndavana|\bplow|\bplough|tractor", ["Farms", "Farming", "Cow protection", "Killing cows"])
topic("Temple Management", S, r"temple president|manage|administ|\bgbc\b|committee|authority|temple commander|\bsecretary|\btreasurer|\bpresident", ["Temple president", "Government and management", "Department", "Secretary"])
topic("Building & Property", S, r"building|property|real estate|purchas|\bland\b|construction of|constructing (?:a|the)|\blease|\brent\b|\bhouse\b|church|mortgage|architect|renovat|\bacre", ["Buildings", "Property"])
topic("Srila Prabhupada's Personal Life", S, r"my age|my travels|my childhood|my family|my wife|when i was|my life|my father|my mother|my diet|my body|my doctor|my health|my old age|my own|i am old|i have been|my sannyasa|my first", ["My health"])
topic("Opening New Centers", S, r"new cent(?:er|re)|new temple|open(?:ing)? a cent|start(?:ing)? a cent|\bbranch|open(?:ing)? a temple|establish(?:ing)? a temple|open(?:ing)? (?:a )?new", [])
topic("Diet & Nutrition", S, r"\bdiet|nutrition|vegetarian|vitamin|protein|\bfruit|vegetable|\beat\b|eating|\bmeat\b|\bfish\b|\beggs?\b|fasting|\bghee|\bgrains?\b|\bfood", ["Vegetarian"])
topic("Training Devotees", S, r"\btrain(?:ed|ing)\b|discipline|taught|teach (?:them|him|her|the|you)|instruct(?:ed|ing) (?:them|him|her|the)|educate (?:them|him|her)", [])
topic("Sannyasa", S, r"sannyas|sanyas|swami\b|\bdanda|renounc|renunciation|saffron", ["Sannyasa", "Taking sannyasa"])
topic("Gurukula & Children's Education", S, r"gurukula|\bschool|\bchildren|education|\bteacher|\bboys\b|\bchild\b", ["Gurukula", "School", "Education", "Educational", "Krsna consciousess movement is an educational"])
topic("Devotee Association", S, r"association|\bsanga\b|associate|fellow devotees|cooperat|brotherly|\bunity\b|together|\bsociety\b", ["Cooperation", "All of you", "All Of Us"])
topic("Interpersonal Issues", S, r"quarrel|misunderstand|disagree|complain|criticis|dispute|envy|envious|jealous|offen[cs]|friction|fight|bicker|reconcil|disturb|differences", ["Disturb"])
topic("Dealing with Falldowns", S, r"fall(?:en)? down|fell down|falldown|fallen|illicit sex|gave up|give up|deviat|lapse|weakness|forgive|bad habit|\bmaya has (?:caught|attacked)|leave krsna consciousness|leaving krsna consciousness", [])
topic("Restaurants", S, r"restaurant|\bcafe\b|govinda'?s|dining|\bcaf[eé]\b", [])

V = "Vaniquotes"
topic("Initiation, Gayatri & Sacred Thread", V, r"initiat|sacred thread|gayatri|brahmana initiation|second initiation|spiritual name|\bceremon|fire sacrifice|yajna", ["Sacred thread", "Ceremony", "Ritualistic ceremony", "Chanting gayatri", "Gayatri mantra", "Initiated by", "After initiation"])
topic("Ratha-yatra & Festivals", V, r"ratha|rath yatra|jagannath|car festival|janmastami|gaura-?purnima|festival", ["Ratha-yatra car festival of Lord Jagannatha", "Full moon"])
topic("My Guru Maharaja Bhaktisiddhanta", V, r"bhaktisiddhanta|guru maharaja|my spiritual master|gaudiya math|saraswati thakur|sarasvati thakura", ["My Guru Maharaja - Bhaktisiddhanta", "My spiritual master Bhaktisiddhanta"])
topic("New Vrindavan", V, r"new vrindaban|new vrndavana|new vrindavana|new vrindavan", ["New Vrndavana"])
topic("ISKCON Leadership, GBC & BBT", V, r"\bgbc\b|governing body|trustee|\bbbt\b|leader|leadership|temple president|\bpresidents?\b|\bsecretary|zonal|iskcon society|iskcon management", ["Leaders", "Leadership", "Trustee", "BBT trustees", "BBT and ISKCON", "BBT", "Temple president", "Secretary", "Institution"])
topic("Encouragement & Appreciation", V, r"encourag|appreciat|congratulat|well done|(?:very|so) much pleased|great pleasure", ["Encouragement", "Appreciate", "Appreciation"])
topic("Varnasrama, Brahmacari & Grhastha", V, r"varnasrama|brahmacari|brahmacarini|grhastha|social order|four varnas|\bbrahmana|ksatriya|vaisya|\bsudra|asrama", ["Varnasrama", "Brahmacari", "Grhastha", "Mercantile class - vaisya", "Intelligent class"])
topic("Other Religions & Christianity", V, r"christian|jesus|\bbible\b|muslim|mohammed|buddh|\bhindu|\bjew|church|other religion|lord jesus|catholic|islam", ["Christianity", "Jesus", "Other religions"])
topic("Politics & Government", V, r"politic|government|prime minister|president nixon|congress|communis|election|\bminister|parliament|democra|\bmayor|\bstate\b", ["Political", "Politicians", "Politics", "Political parties", "Government"])
topic("Philosophy, Science & Kali-yuga", V, r"scien|philosoph|kali-?yuga|kali yuga|atheis|darwin|evolution|\bmoon\b|rocket|logic|argument", ["Science of God", "Spiritual science", "Transcendental science", "Modern scientists", "Material scientists", "Krsna philosophy", "Understand the philosophy", "Vaisnava philosophy", "Bhagavad gita philosophy", "Kali-yuga", "Going to the moon"])
topic("Death & Passing Away", V, r"\bdeath\b|passing away|passed away|\bdied\b|funeral|samadhi|leaving this body|departed|demise|\bdying\b", ["Birth, death, old age and disease", "At the time of death", "After death", "Repetition of birth and death", "Passing Away", "Leaving this body", "Samadhi"])

# topics whose words are distinctive: ONE matching word is enough to confirm a reference; the others need 2
LENIENT = {"restaurants", "mayapur", "vrindavan", "new-vrindavan", "ratha-yatra-festivals", "sannyasa", "deity-worship", "prasadam", "farm-projects-cow-protection", "death-passing-away", "other-religions-christianity", "politics-government", "dealing-with-falldowns", "opening-new-centers", "my-guru-maharaja-bhaktisiddhanta", "initiation-gayatri-sacred-thread", "interpersonal-issues", "diet-nutrition", "back-to-godhead-magazine", "travel"}
MISC = dict(key="miscellaneous-personal", title="Miscellaneous / personal", source="rule", rule="", vq=[])
KEYS = [t["key"] for t in T]
for t in T + [MISC]:
    t["re"] = re.compile(r"(?<![a-z0-9])(?:" + t["rule"] + ")", re.I) if t["rule"] else None

# ---------------------------------------------------------------- helpers
FOLD = str.maketrans({"ā": "a", "ī": "i", "ū": "u", "ṛ": "r", "ṝ": "r", "ṅ": "n", "ñ": "n", "ṇ": "n", "ṭ": "t", "ḍ": "d", "ś": "s", "ṣ": "s", "ṁ": "m", "ṃ": "m", "ḥ": "h", "é": "e", "è": "e",
                      "Ā": "a", "Ī": "i", "Ū": "u", "Ś": "s", "Ṣ": "s", "Ṛ": "r", "Ṇ": "n", "Ṭ": "t", "Ḍ": "d", "’": "'", "‘": "'"})
fold = lambda s: (s or "").translate(FOLD).lower()
slug = lambda u: u.rstrip("/").split("/")[-1]
nm = lambda s: re.sub(r"[^a-z0-9]", "", fold(s))
MON = {m: i for i, m in enumerate("january february march april may june july august september october november december".split(), 1)}

def parse_link(link):
    """'Letter to X -- Place 14 March, 1967' or '... March 13, 1970' -> (name, iso date) or (name, None)"""
    m = re.match(r"Letter to (.+?)(?: --| \d{3,}| [A-Z][A-Za-z .,]*?)? ?(?:(\d{1,2}) ([A-Za-z]+),? (\d{4})|([A-Za-z]+) (\d{1,2}),? (\d{4})|[A-Za-z]* ?(\d{4}))\s*$", link)
    if not m: return None
    name = re.split(r" --", link[len("Letter to "):])[0]
    if m.group(2): d, mo, y = m.group(2), m.group(3), m.group(4)
    elif m.group(5): mo, d, y = m.group(5), m.group(6), m.group(7)
    else: return nm(name), None
    mo = MON.get(mo.lower())
    return (nm(name), f"{y}-{mo:02d}-{int(d):02d}") if mo else (nm(name), None)

def load_letters():
    L = []
    for l in open(os.path.join(HERE, "out", "docs.jsonl"), encoding="utf-8"):
        d = json.loads(l)
        if d.get("c") == "letters": L.append(d)
    return L

def main():
    letters = load_letters()
    by_slug = {slug(d["u"]): d for d in letters}
    byname = collections.defaultdict(list); bydate = collections.defaultdict(list)
    for s, d in by_slug.items():
        n = nm(d["t"].replace("Letter to:", ""))
        byname[(n, d.get("d") or "")].append(s); bydate[d.get("d") or ""].append((n, s))

    def find(name, date):
        r = byname.get((name, date))
        if r: return r
        if date:   # same date, similar name (spelling variants: Hamsaduta / Hansaduta)
            c = [(difflib.SequenceMatcher(None, name, n).ratio(), s) for n, s in bydate.get(date, [])]
            c = [x for x in c if x[0] >= 0.75]
            if c: return [max(c)[1]]
        return []

    # --- reference 1: Siksamrta lists letter slugs per category
    sik = json.load(open(os.path.join(RAW, "siksamrta.json"), encoding="utf-8"))
    sik_title = {"Chanting & Japa": "Chanting & Japa"}
    ref = collections.defaultdict(lambda: collections.defaultdict(set))    # slug -> topic key -> {sources}
    tkey = {t["title"].lower(): t["key"] for t in T}
    miss_cat = [c for c in sik if c.lower() not in tkey]
    assert not miss_cat, miss_cat
    for cat, ss in sik.items():
        for s in ss:
            if s in by_slug: ref[s][tkey[cat.lower()]].add("siksamrta")
    # --- reference 2: vaniquotes compilations quote letters; the compilation title tells the topic
    vq_stats = collections.Counter(); unmatched = 0
    for l in open(os.path.join(RAW, "vq_pages.jsonl"), encoding="utf-8"):
        v = json.loads(l)
        title = re.sub(r"\s*\((?:[^)]*)\)\s*$", "", v["title"]).strip().lower()
        ks = [t["key"] for t in T if any(title == st or title.startswith(st + " ") or title.startswith(st + "(") or title.startswith(st) and len(title) - len(st) <= 2 for st in t["vq"])]
        if not ks: continue
        for lk in v["letters"]:
            p = parse_link(lk)
            r = find(*p) if p and p[1] else []
            if not r: unmatched += 1
            for s in r:
                for k in ks: ref[s][k].add("vaniquotes"); vq_stats[k] += 1

    # --- content score
    def score(d, t):
        if not t["re"]: return 0, 0
        head = fold(" ".join([d.get("t", ""), d.get("s", ""), str(d.get("g", ""))]))
        lines = d.get("b", "").split("\n")
        body = fold("\n".join(lines[3:] if len(lines) > 8 else lines))     # skip the date / address block at the top
        hh = t["re"].findall(head); bb = t["re"].findall(body)
        return min(len(bb), 10) + 3 * min(len(hh), 3), len(set(m.lower() for m in hh + bb))

    letters_out, rows = {}, []
    cnt = collections.Counter(); why = {}
    nref = 0
    for s, d in by_slug.items():
        covered = s in ref
        nref += covered
        got = {}
        for t in T:
            (sc, nd), k = score(d, t), t["key"]; r = ref.get(s, {}).get(k)
            if r and sc >= (1 if k in LENIENT else 2): got[k] = ("reference+text", sorted(r), sc)
            elif sc >= (STRONG if covered else WEAK) and (nd >= 2 or not covered): got[k] = ("text", [], sc)
        if not got and covered:     # referenced but no rule fired: keep the strongest reference topics (siksamrta first), up to 2
            cand = sorted(ref[s].items(), key=lambda kv: (-len(kv[1]), KEYS.index(kv[0])))[:2]
            for k, r in cand: got[k] = ("reference-only", sorted(r), 0)
        if not got: got[MISC["key"]] = ("none", [], 0)
        rank = {"reference+text": 0, "text": 1, "reference-only": 2, "none": 3}
        order = sorted(got, key=lambda k: (rank[got[k][0]], -got[k][2]))[:MAXT]       # long letters touch many words: keep the best MAXT topics
        got = {k: got[k] for k in order}
        letters_out[s] = order
        why[s] = got
        for k in got: cnt[k] += 1
        rows.append([s, d.get("d", ""), d.get("t", "").replace("Letter to: ", ""), "; ".join(letters_out[s]), "; ".join(f"{k}:{got[k][0]}" for k in letters_out[s])])

    topics = [dict(key=t["key"], title=t["title"], source=t["source"], count=cnt[t["key"]]) for t in T] + [dict(key=MISC["key"], title=MISC["title"], source="rule", count=cnt[MISC["key"]])]
    json.dump(dict(topics=topics, letters=letters_out, key="vedabase letter slug (last part of the letter URL)"), open(os.path.join(OUT, "letter_topics.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    with open(os.path.join(OUT, "letter_topics_review.csv"), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f); w.writerow(["letter_key", "date", "recipient", "topics", "how_assigned"]); w.writerows(rows)
    n = len(by_slug)
    print(f"letters {n}; referenced by siksamrta/vaniquotes {nref}; topics {len(topics)}; with >=1 topic {sum(1 for v in letters_out.values() if v)}; misc-only {cnt[MISC['key']]}")
    print(f"vaniquotes quote-links not matched to one of our letters (for the used compilations): {unmatched}")
    for t in sorted(topics, key=lambda t: -t["count"]): print(f"  {t['count']:5d}  {t['title']}  [{t['source']}]")
    if "--sample" in sys.argv:
        k = int(sys.argv[sys.argv.index("--sample") + 1]); random.seed(7)
        pairs = [(s, kk) for s in by_slug for kk in why[s]]
        for s, kk in random.sample(pairs, k):
            d = by_slug[s]; t = next((x for x in T if x["key"] == kk), MISC)
            how, srcs, sc = why[s][kk]
            body = d.get("b", ""); m = t["re"].search(fold(body)) if t["re"] else None
            ctx = body[max(0, m.start() - 70): m.end() + 70].replace("\n", " ") if m else body[:140].replace("\n", " ")
            print(f"\n[{t['title']}] {s} ({how} {srcs} score {sc})\n   …{ctx}…")

if __name__ == "__main__":
    main()
