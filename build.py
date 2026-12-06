import re, urllib.request, urllib.error
from urllib.parse import urljoin
from concurrent.futures import ThreadPoolExecutor
from collections import Counter

SRC = "https://iptv-org.github.io/iptv/countries/us.m3u"
OUT = "us-clean.m3u"
UA_DEF = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"

def fetch_text(url, timeout=60):
    req = urllib.request.Request(url, headers={"User-Agent": UA_DEF})
    return urllib.request.urlopen(req, timeout=timeout).read().decode("utf-8", "ignore")

def parse(text):
    lines = text.splitlines()
    out = []
    i = 0
    while i < len(lines):
        ln = lines[i]
        if ln.startswith("#EXTINF"):
            block = [ln]
            ua = None; ref = None
            m = re.search(r'http-user-agent="([^"]+)"', ln)
            if m: ua = m.group(1)
            m = re.search(r'http-referrer="([^"]+)"', ln)
            if m: ref = m.group(1)
            gm = re.search(r'group-title="([^"]*)"', ln)
            group = gm.group(1) if gm else ""
            name = ln.rsplit(",", 1)[-1].strip()
            i += 1
            url = None
            while i < len(lines):
                l2 = lines[i]
                if l2.startswith("#EXTVLCOPT"):
                    block.append(l2)
                    m = re.search(r'http-user-agent=(.+)$', l2)
                    if m: ua = m.group(1).strip()
                    m = re.search(r'http-referrer=(.+)$', l2)
                    if m: ref = m.group(1).strip()
                    i += 1
                elif l2.strip() == "":
                    i += 1
                elif l2.startswith("#"):
                    i += 1
                else:
                    url = l2.strip(); i += 1; break
            if url:
                out.append({"name": name, "url": url, "ua": ua, "referer": ref, "group": group, "block": block})
        else:
            i += 1
    return out

DOC_KW = ["nature", "wild", "earth", "planet", "discover", "explor", "expedition", "adventure",
          "animal", "nat geo", "national geographic", "smithsonian", "magellan", "curiosity",
          "terra", "docu", "history", "love nature", "stingray", "wildearth", "real wild",
          "quest", "science", "space", "ocean", "safari", "zoo", "aquarium", "viasat nature",
          "viasat explore", "viasat history", "bbc earth", "pbs nature", "travelxp", "outdoor"]
MOV_KW = ["movie", "cinema", "film", "cine", "hbo", "cinemax", "amc", "fxm", "tcm",
          "moviesphere", "filmrise", "rakuten", "sony one", "movi", "showtime", "hallmark movies",
          "lifetime movie", "pixl", "mgm", "paramount", "warner", "axn", "mbc 2", "mbc2",
          "rotana cinema", "rotana aflam", "dubai one"]
KID_KW = ["cartoon", "kids", "boomerang", "nick", "disney", "dreamworks", "baby", "junior",
          "duck tv", "jimjam", "minimax", "animation", "anime", "pocket", "cbeebies", "cbbe",
          "ct :d", "decko", "spacetoon", "mbc 3", "jeem", "baraem", "cn ", "kidoodle", "sensical",
          "wildbrain", "moonbug", "peacock jr", "kartoon", "toonz", "pbskids", "pbs kids"]
NEWS_OK = ["bbc news", "bbc world", "sky news", "al jazeera", "abc news", "cbs news", "nbc news",
           "france 24", "euronews", "dw english", "dw (english", "trt world", "bloomberg", "cnbc",
           "gb news", "al arabiya", "alarabiya", "al hadath", "asharq", "sky news arabia",
           "al ekhbariya", "al iraqiya news", "rudaw", "kurdistan24", "cnn", "fox news", "msnbc",
           "newsmax", "i24", "africa 24", "wion", "ndtv", "cbc news", "ctv news", "global news",
           "abc news live", "live now from fox", "scripps news", "newsnation", "the first tv",
           "al nahar", "al sharqiya news", "utv iraq", "al sumaria", "al etijah", "afaq", "beladi"]
SPORT_KW = ["bein", "sports", "sport", "espn", "fox sports", "dazn", "eurosport",
            "fifa+", "red bull", "stadium", "fubo sports", "pac-12", "acc network", "sec network",
            "big ten", "nfl", "nba tv", "mlb", "nhl", "golf channel", "tennis", "racing", "fight",
            "mma", "boxing", "wrestling", "wwe", "ufc", "motor", "extreme", "fuel"]

def has_kw(name, kws):
    n = name.lower()
    return any(k in n for k in kws)

def categorize(ch):
    n = ch["name"].lower(); g = ch["group"].lower()
    if "[geo-blocked]" in n:
        return None
    if has_kw(n, ["bein"]):
        return "SPORT"
    if "documentary" in g or has_kw(n, DOC_KW):
        return "DOC"
    if "movies" in g or "movie" in g or has_kw(n, MOV_KW):
        return "MOV"
    if "kids" in g or "animation" in g or has_kw(n, KID_KW):
        return "KID"
    if has_kw(n, NEWS_OK):
        return "NEWS"
    if "sports" in g or has_kw(n, SPORT_KW):
        return "SPORT"
    return None

def nkey(name):
    n = re.sub(r'\s*\[[^\]]*\]\s*$', '', name)
    n = re.sub(r'\s*\((\d{3,4}p|HD|SD|4K)\)\s*$', '', n, flags=re.I)
    return re.sub(r'\s+', ' ', n).strip().lower()

entries = parse(fetch_text(SRC))
pool = {}
for ch in entries:
    cat = categorize(ch)
    if not cat or ch["url"].endswith(".mpd"):
        continue
    k = nkey(ch["name"])
    if k not in pool:
        ch["cat"] = cat
        pool[k] = ch
cands = list(pool.values())
print(f"candidates: {len(cands)}", Counter(c["cat"] for c in cands))

def fetch(url, ua=None, referer=None, timeout=9, rng=None):
    h = {"User-Agent": ua or UA_DEF}
    if referer: h["Referer"] = referer
    if rng: h["Range"] = rng
    req = urllib.request.Request(url, headers=h)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status, r.read(131072)

def test(ch):
    ua, ref = ch.get("ua"), ch.get("referer")
    try:
        status, body = fetch(ch["url"], ua, ref)
        text = body.decode("utf-8", "ignore")
        if "#EXTM3U" not in text:
            return (ch, False)
        items = [l.strip() for l in text.splitlines() if l.strip() and not l.startswith("#")]
        if not items:
            return (ch, False)
        if "#EXT-X-STREAM-INF" in text:
            vurl = urljoin(ch["url"], items[0])
            s2, b2 = fetch(vurl, ua, ref)
            t2 = b2.decode("utf-8", "ignore")
            if "#EXTM3U" not in t2:
                return (ch, False)
            segs = [l.strip() for l in t2.splitlines() if l.strip() and not l.startswith("#")]
            if not segs:
                return (ch, False)
            seg = urljoin(vurl, segs[0])
        else:
            seg = urljoin(ch["url"], items[0])
        try:
            s, _ = fetch(seg, ua, ref, rng="bytes=0-2047")
            return (ch, s in (200, 206))
        except Exception:
            return (ch, False)
    except Exception:
        return (ch, False)

results = []
with ThreadPoolExecutor(max_workers=12) as ex:
    for r in ex.map(test, cands):
        results.append(r)
passed = [c for c, ok in results if ok]
print(f"PASS {len(passed)} / {len(cands)}", Counter(c["cat"] for c in passed))

GROUPS = {"DOC": "وثائقيات وطبيعة واستكشاف", "MOV": "أفلام", "SPORT": "رياضة", "KID": "أطفال", "NEWS": "أخبار"}
by_cat = {}
for ch in passed:
    by_cat.setdefault(ch["cat"], []).append(ch)
out = ["#EXTM3U"]
for cat in ["DOC", "MOV", "SPORT", "KID", "NEWS"]:
    for ch in sorted(by_cat.get(cat, []), key=lambda c: c["name"].lower()):
        block = []
        for ln in ch["block"]:
            if ln.startswith("#EXTINF"):
                if 'group-title="' in ln:
                    ln = re.sub(r'group-title="[^"]*"', f'group-title="{GROUPS[cat]}"', ln)
                else:
                    ln = ln.replace("#EXTINF:-1 ", f'#EXTINF:-1 group-title="{GROUPS[cat]}" ', 1)
            block.append(ln)
        out.extend(block)
        out.append(ch["url"])
with open(OUT, "w") as f:
    f.write("\n".join(out) + "\n")
print("wrote", OUT)
