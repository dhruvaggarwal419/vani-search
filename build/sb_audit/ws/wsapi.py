import json, urllib.parse, urllib.request, time
UA = "VaniSearchRestorer/1.0 (non-commercial scripture research)"
def api(**p):
    p["format"] = "json"
    url = "https://sa.wikisource.org/w/api.php?" + urllib.parse.urlencode(p)
    for i in range(8):
        try:
            return json.load(urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": UA}), timeout=60))
        except urllib.error.HTTPError as e:
            wait = int(e.headers.get("Retry-After", 0) or 0) or 20 * (i + 1)        # rate limit: wait as told, then continue
            time.sleep(min(wait, 120)); err = e
        except Exception as e:
            time.sleep(3 * (i + 1)); err = e
    raise err
