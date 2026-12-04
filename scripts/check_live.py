"""Vérifie si KALONJI TV est en direct ou a un direct programmé, et écrit live.json.

Source : la page publique https://www.youtube.com/channel/<id>/live (sans clé).
- en direct      -> {"state": "live", "id", "title", "start"}
- direct annoncé -> {"state": "upcoming", "id", "title", "start"}  (heure prévue)
- rien           -> {"state": "none"}
Un direct ou un compte à rebours réglé dans l'espace admin (source "admin")
reste affiché jusqu'à son heure limite ("until"), sauf si YouTube montre autre chose.
Lancé toutes les 5 minutes par .github/workflows/check-live.yml
"""
import html, json, re, sys, urllib.request
from datetime import datetime, timezone, timedelta

CHANNEL_ID = "UCvR3Xm4lGRN0cYNV1bCI_qA"
URL = f"https://www.youtube.com/channel/{CHANNEL_ID}/live"
FEED = f"https://www.youtube.com/feeds/videos.xml?channel_id={CHANNEL_ID}"
MOIS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."]


def fetch(url):
    req = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130 Safari/537.36",
        "Accept-Language": "fr-FR,fr;q=0.9,en;q=0.8",
        "Cookie": "CONSENT=YES+cb; SOCS=CAI",
    })
    text = urllib.request.urlopen(req, timeout=30).read().decode("utf-8", "replace")
    # selon la version servie, les données JSON sont parfois échappées (\" au lieu de ")
    return text.replace('\\"', '"').replace("\\u0026", "&")


def iso(ts):
    return datetime.fromtimestamp(int(ts), timezone.utc).isoformat()


def detect(page):
    """Analyse la page /live. Retourne un dict d'état, ou None si la page est illisible."""
    m = re.search(r'<link rel="canonical" href="([^"]+)"', page)
    canon = m.group(1) if m else ""
    v = (re.search(r"watch\?v=([\w-]{11})", canon)
         or re.search(r'<meta property="og:url" content="[^"]*watch\?v=([\w-]{11})', page)
         or re.search(r'"videoDetails"\s*:\s*\{\s*"videoId"\s*:\s*"([\w-]{11})"', page)
         or re.search(r'"currentVideoEndpoint"\s*:\s*\{.{0,400}?/watch\?v=([\w-]{11})', page, re.S))
    if not v:
        if "/channel/" in canon or "/@" in canon:
            return {"state": "none"}     # la page renvoie vers la chaîne : pas de direct
        return None                      # page illisible (consentement / anti-robot)
    vid = v.group(1)
    title = page_title(page)
    if is_live_now(page):
        s = re.search(r'"startTimestamp"\s*:\s*"([^"]+)"', page)
        return {"state": "live", "id": vid, "title": title, "start": s.group(1) if s else None}
    s = re.search(r'"scheduledStartTime"\s*:\s*"(\d+)"', page) or re.search(r'"upcomingEventData"\s*:\s*\{\s*"startTime"\s*:\s*"(\d+)"', page)
    if s:
        return {"state": "upcoming", "id": vid, "title": title, "start": iso(s.group(1))}
    return {"state": "none"}


TITLE_PATTERNS = [
    r'<meta name="title" content="([^"]+)"',
    r'"videoDetails"\s*:\s*\{[^{}]*?"title"\s*:\s*"([^"]+)"',
    r'"videoPrimaryInfoRenderer"\s*:\s*\{\s*"title"\s*:\s*\{\s*"runs"\s*:\s*\[\s*\{\s*"text"\s*:\s*"([^"]+)"',
    r'<title>([^<]*?)(?: - YouTube)?</title>',
]


def page_title(page):
    for p in TITLE_PATTERNS:
        m = re.search(p, page)
        if m and m.group(1).strip(" -"):
            t = html.unescape(m.group(1)).replace("\\u0026", "&").strip()
            return re.sub(r"\s*\(\s*[\w./ -]*\d{4}\s*\)\s*$", "", t)
    return ""


def video_details(page):
    """Bloc « videoDetails » de la vidéo principale (avant sa longue description)."""
    i = page.find('"videoDetails"')
    if i < 0:
        return None, ""
    seg = page[i:i + 6000]
    j = seg.find('"shortDescription"')
    if j > 0:
        seg = seg[:j]
    v = re.search(r'"videoId"\s*:\s*"([\w-]{11})"', seg)
    return (v.group(1) if v else None), seg


PRIMARY_LIVE = re.compile(
    r'"videoPrimaryInfoRenderer"\s*:\s*\{.{0,2500}?"videoViewCountRenderer"\s*:\s*\{.{0,800}?"isLive"\s*:\s*true', re.S)


def is_live_now(page):
    if re.search(r'"isLiveNow"\s*:\s*true', page):
        return True
    if PRIMARY_LIVE.search(page):         # version servie aux serveurs : compteur « en cours » de la vidéo principale
        return True
    _, seg = video_details(page)
    return bool(re.search(r'"isLive"\s*:\s*true', seg))


def from_watch(page, vid):
    """Lit l'état d'une page de vidéo précise (watch?v=...)."""
    if is_live_now(page):
        s = re.search(r'"startTimestamp"\s*:\s*"([^"]+)"', page)
        st = "live"
    else:
        m = re.search(r'"scheduledStartTime"\s*:\s*"(\d+)"', page) or re.search(r'"upcomingEventData"\s*:\s*\{\s*"startTime"\s*:\s*"(\d+)"', page)
        if not m:
            return None
        s, st = m, "upcoming"
    title = page_title(page)
    start = (s.group(1) if st == "live" else iso(s.group(1))) if s else None
    return {"state": st, "id": vid, "title": title, "start": start}


def from_feed(now):
    """Plan B : regarde les vidéos les plus récentes de la chaîne une par une."""
    import xml.etree.ElementTree as ET
    ns = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015"}
    root = ET.fromstring(fetch(FEED))
    found = []
    for e in root.findall("a:entry", ns)[:4]:
        vid = e.findtext("yt:videoId", namespaces=ns)
        pub = datetime.fromisoformat(e.findtext("a:published", namespaces=ns))
        if not vid or now - pub > timedelta(days=8):
            continue
        r = from_watch(fetch(f"https://www.youtube.com/watch?v={vid}"), vid)
        print(f"  vidéo {vid} : {r['state'] if r else 'terminée / normale'}")
        if r:
            found.append(r)
    live = [r for r in found if r["state"] == "live"]
    if live:
        return live[0]
    up = sorted((r for r in found if r["state"] == "upcoming" and r.get("start")), key=lambda r: r["start"])
    return up[0] if up else {"state": "none"}


def date_fr(dt):
    return f"{'1er' if dt.day == 1 else dt.day} {MOIS[dt.month - 1]} {dt.year}"


def apply(old, found, content, now):
    """Décide du nouveau live.json et met à jour la liste des émissions (badge Direct)."""
    new = found
    if found["state"] == "none" and old.get("source") == "admin":
        until = old.get("until")
        if until and now < datetime.fromisoformat(until):
            new = old                    # réglage manuel encore valable
    # badge « Direct » dans la liste des émissions
    vids = content.get("videos", [])
    changed_content = False
    if new.get("state") == "live" and new.get("id"):
        v = next((x for x in vids if x["id"] == new["id"]), None)
        if v is None:
            vids.insert(0, {"id": new["id"], "t": new.get("title") or "En direct", "d": "Direct", "v": "", "p": date_fr(now)})
            changed_content = True
        elif v.get("d") != "Direct":
            v["d"] = "Direct"
            changed_content = True
    if old.get("state") == "live" and old.get("id") and not (new.get("state") == "live" and new.get("id") == old["id"]):
        for x in vids:
            if x["id"] == old["id"] and x.get("d") == "Direct":
                x["d"] = ""
                changed_content = True
    content["videos"] = vids
    return new, changed_content


def main():
    live_path, content_path = (sys.argv[1:3] + ["live.json", "content.json"][len(sys.argv[1:3]):])[:2]
    now = datetime.now(timezone.utc)
    found = None
    try:
        page = fetch(URL)
        c = re.search(r'<link rel="canonical" href="([^"]+)"', page)
        marks = {k: page.count(k) for k in ('"isLiveNow":true', '"isLive":true', '"scheduledStartTime"', '"videoDetails"', 'og:url')}
        print(f"Page /live : {len(page)} octets, canonical = {c.group(1) if c else 'absent'}, repères = {marks}")
        found = detect(page)
    except Exception as e:
        print(f"Page /live indisponible : {e}")
    if not found or found["state"] != "live":
        try:
            print("Vérification des dernières vidéos…")
            fb = from_feed(now)
            if fb["state"] == "live" or not found or (found["state"] == "none" and fb["state"] == "upcoming"):
                found = fb
        except Exception as e:
            print(f"Flux YouTube indisponible : {e}")
    if found is None:
        print("YouTube illisible : état inchangé.")
        return 0
    print("Résultat :", found.get("state"), found.get("id", ""))
    try:
        old = json.load(open(live_path, encoding="utf-8"))
    except Exception:
        old = {"state": "none"}
    content = json.load(open(content_path, encoding="utf-8"))
    new, changed_content = apply(old, found, content, now)
    keys = ("state", "id", "title", "start", "source", "until")
    if {k: new.get(k) for k in keys} != {k: old.get(k) for k in keys}:
        with open(live_path, "w", encoding="utf-8") as fh:
            json.dump({k: new[k] for k in keys if new.get(k) is not None}, fh, ensure_ascii=False, indent=1)
            fh.write("\n")
        print("live.json :", new.get("state"), new.get("id", ""))
    else:
        print("Direct : aucun changement (", new.get("state"), ")")
    if changed_content:
        with open(content_path, "w", encoding="utf-8") as fh:
            json.dump(content, fh, ensure_ascii=False, indent=1)
            fh.write("\n")
        print("content.json : badge Direct mis à jour")
    return 0


if __name__ == "__main__":
    sys.exit(main())
