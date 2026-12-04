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
MOIS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."]


def fetch(url):
    req = urllib.request.Request(url, headers={
        "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/130 Safari/537.36",
        "Accept-Language": "fr-FR,fr;q=0.9,en;q=0.8",
        "Cookie": "CONSENT=YES+cb; SOCS=CAI",
    })
    return urllib.request.urlopen(req, timeout=30).read().decode("utf-8", "replace")


def iso(ts):
    return datetime.fromtimestamp(int(ts), timezone.utc).isoformat()


def detect(page):
    """Analyse la page /live. Retourne un dict d'état, ou None si la page est illisible."""
    m = re.search(r'<link rel="canonical" href="([^"]+)"', page)
    if not m:
        return None                      # page de consentement / anti-robot : on ne sait pas
    canon = m.group(1)
    v = re.search(r"watch\?v=([\w-]{11})", canon)
    if not v:
        return {"state": "none"}         # la page renvoie vers la chaîne : pas de direct
    vid = v.group(1)
    t = re.search(r'<meta name="title" content="([^"]*)"', page) or re.search(r'<title>(.*?)(?: - YouTube)?</title>', page)
    title = html.unescape(t.group(1)).strip() if t else ""
    title = re.sub(r"\s*\(\s*[\w./ -]*\d{4}\s*\)\s*$", "", title)
    if re.search(r'"isLiveNow"\s*:\s*true', page):
        s = re.search(r'"startTimestamp"\s*:\s*"([^"]+)"', page)
        return {"state": "live", "id": vid, "title": title, "start": s.group(1) if s else None}
    s = re.search(r'"scheduledStartTime"\s*:\s*"(\d+)"', page) or re.search(r'"upcomingEventData"\s*:\s*\{\s*"startTime"\s*:\s*"(\d+)"', page)
    if s:
        return {"state": "upcoming", "id": vid, "title": title, "start": iso(s.group(1))}
    return {"state": "none"}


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
    try:
        found = detect(fetch(URL))
    except Exception as e:
        print(f"YouTube indisponible : {e}")
        return 0
    if found is None:
        print("Page YouTube illisible (consentement ou contrôle anti-robot) : état inchangé.")
        return 0
    now = datetime.now(timezone.utc)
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
