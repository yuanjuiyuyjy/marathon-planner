"""Create skeleton race entries from the official WA / AIMS snapshots (run sync_sources.py first).

  python3 scripts/add_from_sources.py data/sources/new_races.json data/races/races_new.json

Input: a JSON list like
  [{"wa": "Bank of China Wuhan Marathon", "id": "wuhan", "name_zh": "武漢馬拉松", "city": "武漢", "region": "中國"},
   {"aims": "Hsinchu City Marathon", "id": "hsinchu", "name_zh": "新竹市馬拉松", "city": "新竹", "region": "台灣", "geo": "Hsinchu"}]
For each entry it fills, without AI: WA level, AIMS flag, next date (AIMS > WA date + 52 weeks, marked estimated),
past dates + website from the AIMS race page, and coordinates via Open-Meteo geocoding.
Everything else stays null for later research. Existing ids in the output file are kept (not overwritten).
"""
import json, os, re, sys, subprocess, html, datetime, urllib.parse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/124 Safari/537.36"
def get(url): return subprocess.run(["curl", "-sL", "-m", "40", "-A", UA, url], capture_output=True, text=True).stdout
SRC = os.path.join(ROOT, "data", "sources")
wa_file = sorted(f for f in os.listdir(SRC) if f.startswith("wa_label_"))[-1]
WA = {e["name"]: e for e in json.load(open(os.path.join(SRC, wa_file), encoding="utf-8"))}
AIMS = json.load(open(os.path.join(SRC, "aims_calendar.json"), encoding="utf-8"))
CTRY = {"CHN": "中國", "KOR": "韓國", "JPN": "日本", "TPE": "台灣", "THA": "泰國", "IND": "印度", "MAS": "馬來西亞",
        "VIE": "越南", "MAC": "中國澳門", "HKG": "中國香港", "SGP": "新加坡"}
LV = {"Platinum": "Platinum", "Gold": "Gold", "Elite": "Elite", "Label": "Label"}
today = datetime.date.today()

def aims_page(aims_id):
    s = get(f"https://www.aims-worldrunning.org/races/{aims_id}.html")
    t = html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", re.sub(r"<script.*?</script>", "", s, flags=re.S))))
    past = []
    if "Past events" in t:
        for m in re.finditer(r"(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun) (\d{1,2}) ([A-Z][a-z]+) (\d{4})", t.split("Past events", 1)[1].split("Contact details")[0]):
            past.append(datetime.datetime.strptime(" ".join(m.groups()), "%d %B %Y").date().isoformat())
    site = None
    if "Contact details" in t:
        m = re.search(r"\b((?:https?://)?(?:www\.)?[a-z0-9-]+(?:\.[a-z0-9-]+)+(?:/[^\s]*)?)", t.split("Contact details", 1)[1].split(" E: ", 1)[-1])
        if m: site = m.group(1) if m.group(1).startswith("http") else "https://" + m.group(1)
    return sorted(set(past))[-5:], site

def geocode(q):
    j = json.loads(get("https://geocoding-api.open-meteo.com/v1/search?count=1&name=" + urllib.parse.quote(q)) or "{}")
    r = (j.get("results") or [None])[0]
    return (round(r["latitude"], 2), round(r["longitude"], 2)) if r else (None, None)

spec, out = sys.argv[1], sys.argv[2]
existing = json.load(open(out, encoding="utf-8")) if os.path.exists(out) else []
have = {r["id"] for r in existing}
for sp in json.load(open(spec, encoding="utf-8")):
    if sp["id"] in have: continue
    w = WA.get(sp.get("wa")) if sp.get("wa") else None
    a = None
    aname = sp.get("aims")
    if aname: a = next((e for e in AIMS if e["name"] == aname and e["date"] >= today.isoformat()), None)
    cc = (w or a or {}).get("country")
    past, site, nd, status = [], None, None, "estimated"
    if a:
        past, site = aims_page(a["aims_id"])
        nd, status = a["date"], "confirmed"
    if w:
        wd = datetime.date.fromisoformat(w["date"])
        if wd >= today and not nd: nd, status = w["date"], "confirmed"
        elif wd < today:
            past = sorted(set(past + [w["date"]]))
            if not nd: nd = (wd + datetime.timedelta(weeks=52)).isoformat()
    city_q = sp.get("geo") or (w["venue"].split(" (")[0] if w and w.get("venue") else sp.get("city"))
    lat, lon = geocode(city_q)
    existing.append({
        "id": sp["id"], "name_zh": sp["name_zh"], "name_en": (w or a)["name"], "country": CTRY.get(cc, cc),
        "city": sp.get("city"), "region": sp["region"], "lat": lat, "lon": lon,
        "distances": sp.get("distances", ["full"]),
        "labels": {"wa": LV.get(w["level"]) if w else None, "aims": bool(a), "wmm": False, "national": sp.get("national"), "other": None},
        "next_date": nd, "date_status": status, "start_time": {"full": sp.get("start"), "half": None}, "cutoff": {"full": None, "half": None},
        "past_dates": past, "registration": {"open": None, "close": None, "method": None, "fee": None, "note": None},
        "website": site, "course": {"elevation_gain_m": None, "elevation_range_m": None, "flat_score": None, "type": None, "desc": None, "records": None},
        "travel": {"airport": None, "direct_from_tpe": None, "flight_hours": None, "airlines": None, "transport": None, "est_flight_twd": None},
        "articles": [], "notes": "由 WA/AIMS 官方名單自動建立，其餘欄位待補" + ("；日期依去年同週推估" if status == "estimated" else ""),
    })
    print(sp["id"], nd, status, lat, lon, site, len(past))
json.dump(existing, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
