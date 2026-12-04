"""Met à jour content.json avec les dernières vidéos de la chaîne YouTube KALONJI TV.

Source : le flux public YouTube (15 dernières vidéos), sans clé d'API.
- ajoute les nouvelles émissions en tête de la liste
- met à jour le nombre de vues des émissions déjà présentes
- garde les titres modifiés dans l'espace admin
Lancé chaque heure par .github/workflows/update-youtube.yml
"""
import json, re, sys, urllib.request
import xml.etree.ElementTree as ET
from datetime import datetime, timezone, timedelta

CHANNEL_ID = "UCvR3Xm4lGRN0cYNV1bCI_qA"
FEED = f"https://www.youtube.com/feeds/videos.xml?channel_id={CHANNEL_ID}"
MAX_VIDEOS = 60
NS = {"a": "http://www.w3.org/2005/Atom", "yt": "http://www.youtube.com/xml/schemas/2015",
      "media": "http://search.yahoo.com/mrss/"}
MOIS = ["janv.", "févr.", "mars", "avr.", "mai", "juin", "juil.", "août", "sept.", "oct.", "nov.", "déc."]


def date_fr(dt):
    return f"{'1er' if dt.day == 1 else dt.day} {MOIS[dt.month - 1]} {dt.year}"


def vues(n):
    if n >= 1_000_000:
        s = f"{n / 1_000_000:.1f}".rstrip("0").rstrip(".")
        return s.replace(".", ",") + "M"
    if n >= 10_000:
        return f"{round(n / 1000)}K"
    if n >= 1000:
        return f"{n / 1000:.1f}".rstrip("0").rstrip(".").replace(".", ",") + "K"
    return str(n)


def titre_propre(t):
    # retire la date en fin de titre : « … ! (12.03.2026) » ou « (05/AOUT/2025) »
    t = re.sub(r"\s*\(\s*[\w./ -]*\d{4}\s*\)\s*$", "", t.strip())
    t = re.sub(r"\s+", " ", t)
    return re.sub(r"(?<=[A-Za-zÀ-ÿ])\s*:(?=\s)", " :", t).strip()


def parse(xml_text):
    root = ET.fromstring(xml_text)
    out = []
    for e in root.findall("a:entry", NS):
        vid = e.findtext("yt:videoId", namespaces=NS)
        title = e.findtext("a:title", namespaces=NS) or ""
        pub = datetime.fromisoformat(e.findtext("a:published", namespaces=NS))
        stats = e.find("media:group/media:community/media:statistics", NS)
        views = int(stats.get("views", "0")) if stats is not None else 0
        if vid:
            out.append({"id": vid, "title": title, "published": pub, "views": views})
    return out


def merge(content, feed, now=None):
    now = now or datetime.now(timezone.utc)
    videos = content.get("videos", [])
    by_id = {v["id"]: v for v in videos}
    changed = False
    nouveaux = []
    for f in sorted(feed, key=lambda x: x["published"], reverse=True):
        v = by_id.get(f["id"])
        recent = now - f["published"] < timedelta(hours=6)
        if v is None:
            v = {"id": f["id"], "t": titre_propre(f["title"]), "d": "", "v": "", "p": date_fr(f["published"])}
            nouveaux.append(v)
            changed = True
        # vues à jour (sauf pendant un direct, où l'admin peut afficher « en direct »)
        new_v = vues(f["views"]) if f["views"] else v.get("v", "")
        if v.get("d") == "Direct" and not recent:
            v["d"] = ""          # le direct est terminé : retirer le badge
            changed = True
        if v.get("d") != "Direct" and new_v and v.get("v") != new_v:
            v["v"] = new_v
            changed = True
        if not v.get("p"):
            v["p"] = date_fr(f["published"])
            changed = True
    if nouveaux:
        videos = nouveaux + videos
    content["videos"] = videos[:MAX_VIDEOS]
    return changed or len(videos) > MAX_VIDEOS


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else "content.json"
    try:
        req = urllib.request.Request(FEED, headers={"User-Agent": "Mozilla/5.0 (KALONJI TV site updater)"})
        xml_text = urllib.request.urlopen(req, timeout=30).read().decode("utf-8")
        feed = parse(xml_text)
    except Exception as e:  # YouTube indisponible : on réessaiera à la prochaine heure
        print(f"Flux YouTube indisponible : {e}")
        return 0
    if not feed:
        print("Flux vide, rien à faire.")
        return 0
    with open(path, encoding="utf-8") as fh:
        content = json.load(fh)
    if merge(content, feed):
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(content, fh, ensure_ascii=False, indent=1)
            fh.write("\n")
        print("content.json mis à jour.")
    else:
        print("Aucun changement.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
