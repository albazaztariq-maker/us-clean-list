import re, urllib.request, urllib.error
from urllib.parse import urljoin
from concurrent.futures import ThreadPoolExecutor
from collections import Counter

SRC = "https://iptv-org.github.io/iptv/countries/us.m3u"
OUT = "us-clean.m3u"
UA_DEF = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"


# Standing rule (Hussein, 2026-12-20): icons that do not show in TiviMate
# are SVG logos - replace ONLY those with PNG; logos already displaying
# (incl. Wikimedia .svg.png thumbnails, which ARE png) stay untouched.
def png_logo(u):
    if not u or ".svg" not in u.lower():
        return u
    if u.lower().split("?")[0].endswith(".png") or "format=png" in u.lower():
        return u
    m = re.match(r"(https?://(?:upload|thumb)\.wikimedia\.org/wikipedia/[^/]+)/([0-9a-f]/[0-9a-f]{2})/([^/?#]+\.svg)$", u, re.I)
    if m:
        return f"{m.group(1)}/thumb/{m.group(2)}/{m.group(3)}/500px-{m.group(3)}.png"
    if "static.wikia.nocookie.net" in u and ".svg/revision/" in u:
        base, _, q = u.partition("?")
        if "/scale-to-width-down/" not in base:
            base = base.rstrip("/") + "/scale-to-width-down/512"
        return base + "?" + (q + "&" if q else "") + "format=png"
    if u.lower().endswith(".svg"):
        # other hosts: try same-path PNG (verified for some); caller
        # keeps it only as logo candidate - SVG itself never displays.
        return u[:-4] + ".png"
    return u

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
            ln = re.sub(r'(tvg-logo|group-logo)="([^"]*)"', lambda m: f'{m.group(1)}="{png_logo(m.group(2))}"', ln)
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
          "viasat explore", "viasat history", "bbc earth", "pbs nature", "travelxp", "outdoor", "travel channel", "investigation discovery"]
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


# Naming format (Hussein, 2026-12-19): "Name |1080P|HD" for 720p+,
# "Name |576P|" below. Resolution measured from the stream master
# playlist (RESOLUTION) or the source-declared (NNNp) tag; never invented.
def fmt_name(name, p=0):
    m = re.search(r'\|(\d{3,4})P\|', name) or re.search(r'\((\d{3,4})p\)', name)
    if not p and m: p = int(m.group(1))
    base = re.sub(r'\s*\|\d{3,4}P\|(HD)?\s*$', '', name)
    base = re.sub(r'\s*\((\d{3,4}p|4K|UHD|HD|SD)\)\s*$', '', base, flags=re.I)
    base = re.sub(r'\s+HD\s*$', '', base)
    base = re.sub(r'\s+', ' ', base).strip()
    if p >= 720: return f"{base} |{p}P|HD"
    if p: return f"{base} |{p}P|"
    return base

def nkey(name):
    n = re.sub(r'\s*\[[^\]]*\]\s*$', '', name)
    n = re.sub(r'\s*\((\d{3,4}p|HD|SD|4K)\)\s*$', '', n, flags=re.I)
    return re.sub(r'\s+', ' ', n).strip().lower()


# ---- Country | category grouping (2026-12-17) ----
COUNTRY_AR = {
 "united states":"أمريكا","united kingdom":"بريطانيا","qatar":"قطر","united arab emirates":"الإمارات",
 "saudi arabia":"السعودية","egypt":"مصر","iraq":"العراق","france":"فرنسا","germany":"ألمانيا",
 "czechia":"التشيك","canada":"كندا","australia":"أستراليا","international":"دولي","india":"الهند",
 "turkey":"تركيا","spain":"إسبانيا","italy":"إيطاليا","netherlands":"هولندا","brazil":"البرازيل",
 "mexico":"المكسيك","japan":"اليابان","south korea":"كوريا الجنوبية","china":"الصين","russia":"روسيا",
}
CAT_AR = {"DOC":"وثائقيات واكتشاف","MOV":"أفلام","SPORT":"رياضة","KID":"أطفال","NEWS":"أخبار"}
CAT_RANK = ["رياضة","أفلام","وثائقيات واكتشاف","أطفال","أخبار"]
# omxx international/English feeds that fit this list's categories (live iptv-org source)
OMXX_US = re.compile(r"bbc earth middle east|national geographic (wild )?middle east|animal planet europe|"
                     r"travel channel emea|tcm middle east|cartoon network mena|star movies middle east|"
                     r"investigation discovery europe|bein sports english", re.I)
_country_by_url = {}
_country_by_name = {}

def _load_country_index():
    try:
        for e in parse(fetch_text("https://iptv-org.github.io/iptv/index.country.m3u")):
            _country_by_url[e["url"]] = e.get("group", "")
            _country_by_name.setdefault(nkey(e["name"]), e.get("group", ""))
            if "omxx" in e["url"] and OMXX_US.search(e["name"]):
                cat = categorize(e)
                if cat and not e["url"].endswith(".mpd"):
                    k = nkey(e["name"])
                    if k not in pool:
                        e["cat"] = cat
                        pool[k] = e
    except Exception as ex:
        print("country index fail", ex)

def country_of(ch):
    n = ch["name"].lower()
    if re.search(r"\bbein\b|al jazeera", n): return "قطر"
    if re.search(r"bbc earth|animal planet|travel channel|tcm|cartoon network|star movies|investigation discovery|national geographic middle east|nat geo wild middle east", n): return "دولي"
    if "sky news arabia" in n: return "الإمارات"
    if re.search(r"al arabiya|al hadath|asharq", n): return "السعودية"
    if re.search(r"bbc|sky news|gb news", n): return "بريطانيا"
    if re.search(r"france 24", n): return "فرنسا"
    if re.search(r"\bdw\b", n): return "ألمانيا"
    if re.search(r"trt world", n): return "تركيا"
    if re.search(r"euronews", n): return "دولي"
    raw = _country_by_url.get(ch["url"]) or _country_by_name.get(nkey(ch["name"])) or ""
    return COUNTRY_AR.get(raw.strip().lower(), raw.strip() or "أمريكا")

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
_load_country_index()
cands = list(pool.values())
print(f"candidates: {len(cands)}", Counter(c["cat"] for c in cands))

def fetch(url, ua=None, referer=None, timeout=9, rng=None):
    h = {"User-Agent": ua or UA_DEF}
    if referer: h["Referer"] = referer
    if rng: h["Range"] = rng
    req = urllib.request.Request(url, headers=h)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.status, r.read(131072)


def seg_probe(seg_url, ua, ref):
    # measure actual height from a segment when master has no RESOLUTION
    import subprocess, tempfile, os
    try:
        h = {"User-Agent": ua or UA_DEF}
        if ref: h["Referer"] = ref
        h["Range"] = "bytes=0-400000"
        data = urllib.request.urlopen(urllib.request.Request(seg_url, headers=h), timeout=12).read()
        fd, path = tempfile.mkstemp(suffix=".ts"); os.write(fd, data); os.close(fd)
        try:
            r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0",
                                "-show_entries", "stream=width,height", "-of", "csv=p=0", path],
                               capture_output=True, text=True, timeout=20)
        finally:
            os.unlink(path)
        m = re.search(r'(\d{3,5}),(\d{3,5})', r.stdout)
        if m:
            w, hh = int(m.group(1)), int(m.group(2))
            return hh if w >= hh else w
    except Exception:
        pass
    return 0

def test(ch):
    ua, ref = ch.get("ua"), ch.get("referer")
    try:
        status, body = fetch(ch["url"], ua, ref)
        text = body.decode("utf-8", "ignore")
        if "#EXTM3U" not in text:
            return (ch, False, 0)
        ress = re.findall(r'RESOLUTION=(\d+)x(\d+)', text)
        p = 0
        if ress:
            w, h = max(((int(a), int(b)) for a, b in ress), key=lambda x: x[0] * x[1])
            p = h if w >= h else w
        items = [l.strip() for l in text.splitlines() if l.strip() and not l.startswith("#")]
        if not items:
            return (ch, False, p)
        if "#EXT-X-STREAM-INF" in text:
            vurl = urljoin(ch["url"], items[0])
            s2, b2 = fetch(vurl, ua, ref)
            t2 = b2.decode("utf-8", "ignore")
            if "#EXTM3U" not in t2:
                return (ch, False, p)
            segs = [l.strip() for l in t2.splitlines() if l.strip() and not l.startswith("#")]
            if not segs:
                return (ch, False, p)
            seg = urljoin(vurl, segs[0])
        else:
            seg = urljoin(ch["url"], items[0])
        try:
            s, _ = fetch(seg, ua, ref, rng="bytes=0-2047")
            if s in (200, 206) and not p:
                p = seg_probe(seg, ua, ref)
            return (ch, s in (200, 206), p)
        except Exception:
            return (ch, False, p)
    except Exception:
        return (ch, False, 0)

results = []
with ThreadPoolExecutor(max_workers=12) as ex:
    for r in ex.map(test, cands):
        results.append(r)
passed = []
for c, ok, p in results:
    if ok:
        c["p"] = p
        passed.append(c)
print(f"PASS {len(passed)} / {len(cands)}", Counter(c["cat"] for c in passed))

def sort_key(ch):
    country = country_of(ch)
    cat = CAT_AR[ch["cat"]]
    cr = 0 if country == "أمريكا" else (90 if country == "دولي" else 50)
    return (cr, country, CAT_RANK.index(cat), ch["name"].lower())
out = ["#EXTM3U"]
for ch in sorted(passed, key=sort_key):
    grp = f"{country_of(ch)} | {CAT_AR[ch['cat']]}"
    block = []
    for ln in ch["block"]:
        if ln.startswith("#EXTINF"):
            if 'group-title="' in ln:
                ln = re.sub(r'group-title="[^"]*"', f'group-title="{grp}"', ln)
            else:
                ln = ln.replace("#EXTINF:-1 ", f'#EXTINF:-1 group-title="{grp}" ', 1)
            ln = ln.rsplit(",", 1)[0] + "," + fmt_name(ch["name"], ch.get("p", 0))
        block.append(ln)
    out.extend(block)
    out.append(ch["url"])
with open(OUT, "w") as f:
    f.write("\n".join(out) + "\n")
print("wrote", OUT)
