"""Hindi text of a passage, transliterated to IAST exactly as the browser reads a Devanagari query (deva2iast), for the search index only (never stored in the page data)."""
import json, os, re
from norm import deva2iast
OUT = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "build", "out")
_HM = None
def hindi_map():
    global _HM
    if _HM is None:
        p = os.path.join(OUT, "hindi_map.json")
        _HM = json.load(open(p, encoding="utf-8")) if os.path.exists(p) else {}
    return _HM
STOP = set(json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "hindi_stop.json"), encoding="utf-8")))
def hindi_text(i):
    v = hindi_map().get(str(i))
    if not v: return ""
    words = re.split(r"([\u0900-\u097f]+)", re.sub("‹q›", " ", " \n".join(v)))
    return deva2iast("".join("" if (j % 2 and w in STOP) else w for j, w in enumerate(words)))   # common Hindi function words (में, के, है …) are not indexed
