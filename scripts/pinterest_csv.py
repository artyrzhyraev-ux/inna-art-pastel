#!/usr/bin/env python3
"""Make the Pinterest bulk-upload CSV (Settings → Bulk create Pins).

One pin per painting, spread over the days: --per-day pins a day (default 3),
starting --start (YYYY-MM-DD). Each pin links to its painting page and goes to
the board of its collection (Pinterest creates missing boards automatically).

    python3 scripts/pinterest_csv.py --start 2026-12-08
"""
import argparse, csv, datetime, json, os

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SITE = json.load(open(os.path.join(ROOT, "content", "site.json"), encoding="utf-8"))
DATA = json.load(open(os.path.join(ROOT, "content", "paintings.json"), encoding="utf-8"))
URL = SITE["url"].rstrip("/")

BOARD = {c["slug"]: c["title"] for c in DATA["collections"]}
SUBJECT = {"autumn": "Autumn Landscape", "winter": "Winter Landscape", "waterfalls": "Waterfall Landscape",
           "lakes-and-sea": "Lake Landscape", "fields-and-meadows": "Meadow Landscape", "skies-and-dreams": "Landscape"}
SUBJECT_OVERRIDE = {"tropical-shore": "Seascape", "island-of-calm": "Seascape", "city-under-the-dome": "Dreamy Skyscape",
                    "fantasy": "Fantasy Landscape", "moonlit-night": "Night Landscape", "lavender-field": "Lavender Field Landscape",
                    "flower-meadow": "Wildflower Meadow", "in-the-cherry-grove": "Cherry Blossom Landscape"}
ROOMS = {"autumn": "a cosy living room or reading corner", "winter": "a calm bedroom or a festive living room",
         "waterfalls": "a fresh, green interior or a home office", "lakes-and-sea": "a serene bedroom or bathroom",
         "fields-and-meadows": "a bright kitchen or living room", "skies-and-dreams": "a living room that needs a glow of colour"}
KEYWORDS = {
    "autumn": "autumn landscape painting, fall wall art, birch trees art",
    "winter": "winter landscape painting, snowy forest art, christmas wall art",
    "waterfalls": "waterfall painting, forest waterfall art, nature wall art",
    "lakes-and-sea": "lake painting, calm water art, seascape wall art",
    "fields-and-meadows": "meadow painting, wildflower art, summer landscape art",
    "skies-and-dreams": "sunset painting, sky art, dreamy landscape art",
}
BASE_KW = "pastel painting, soft pastel art, landscape wall art, original artwork, handmade art"
ORDER = ["winter", "skies-and-dreams", "lakes-and-sea", "autumn", "fields-and-meadows", "waterfalls"]
TIMES = ["09:00:00", "15:00:00", "20:00:00", "12:00:00", "18:00:00"]  # UTC


def queue():
    by = {c: [p for p in DATA["paintings"] if p["collection"] == c] for c in ORDER}
    feat = [p for p in DATA["paintings"] if p.get("featured")]
    for c in by:  # featured first, then newest
        by[c].sort(key=lambda p: (not p.get("featured"), -(p.get("year") or 0)))
    out = []
    while any(by.values()):
        for c in ORDER:
            if by[c]: out.append(by[c].pop(0))
    if feat and out[0] is not feat[0]:
        out.remove(feat[0]); out.insert(0, feat[0])
    return out


def row(p, when):
    s, c = p["slug"], p["collection"]
    subj = SUBJECT_OVERRIDE.get(s, SUBJECT[c])
    title = f"{p['title']} — Original Soft Pastel {subj} Painting"
    if len(title) > 100: title = f"{p['title']} — Soft Pastel Painting"
    size = f"{p['height_cm']} × {p['width_cm']} cm"
    year = f", {p['year']}" if p.get("year") else ""
    desc = (f"{p['description']} Original soft and extra-soft pastel painting on paper, {size}{year}, "
            f"hand-painted and signed by the artist Inna. A one-of-a-kind piece of {subj.lower()} wall art "
            f"for {ROOMS[c]}, or a thoughtful gift for someone who loves nature. "
            f"More paintings from the {BOARD[c]} collection at innaartpastel.store")
    assert len(desc) <= 500, (s, len(desc))
    return {"Title": title, "Media URL": f"{URL}/pins/{s}.jpg", "Pinterest board": BOARD[c], "Thumbnail": "",
            "Description": desc, "Link": f"{URL}/paintings/{s}/", "Publish date": when,
            "Keywords": f"{KEYWORDS[c]}, {BASE_KW}"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--start", required=True, help="first publish day, YYYY-MM-DD")
    ap.add_argument("--per-day", type=int, default=3)
    ap.add_argument("--out", default=os.path.join(ROOT, "pinterest", "pins.csv"))
    a = ap.parse_args()
    day0 = datetime.date.fromisoformat(a.start)
    rows = []
    for i, p in enumerate(queue()):
        d = day0 + datetime.timedelta(days=i // a.per_day)
        rows.append(row(p, f"{d.isoformat()}T{TIMES[i % a.per_day]}"))
    os.makedirs(os.path.dirname(a.out), exist_ok=True)
    with open(a.out, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader(); w.writerows(rows)
    print(f"{len(rows)} pins, {rows[0]['Publish date'][:10]} → {rows[-1]['Publish date'][:10]} -> {a.out}")


if __name__ == "__main__":
    main()
