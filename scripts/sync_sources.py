"""Sync official WA Label + AIMS calendars and compare with our race data.

  python3 scripts/sync_sources.py           # download + report differences only
  python3 scripts/sync_sources.py --apply   # also write safe fixes into data/races/*.json

Sources (no AI tokens needed):
  WA Label calendar : https://worldathletics.org/competitions/world-athletics-label-road-races/calendar-results
                      (server-rendered season only; JSON embedded in __NEXT_DATA__)
  AIMS calendar     : https://aims-worldrunning.org/calendar.html  (about 15 months ahead)
Snapshots are kept in data/sources/ so changes can be diffed over time.

What --apply changes:
  - labels.wa   <- WA level for matched races (Platinum/Gold/Elite/Label); None if not on WA list
  - labels.aims <- True if the race is on the AIMS calendar
  - next_date   <- AIMS date when ours is estimated or differs (date_status -> confirmed, notes tagged)
Matching is by name tokens + country; anything ambiguous is only reported.
"""
import json, re, glob, os, sys, subprocess, html, datetime

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "data", "sources")
os.makedirs(SRC, exist_ok=True)
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/124 Safari/537.36"
WA_URL = "https://worldathletics.org/competitions/world-athletics-label-road-races/calendar-results"
AIMS_URL = "https://aims-worldrunning.org/calendar.html"

def get(url):
    return subprocess.run(["curl", "-sL", "-m", "60", "-A", UA, url], capture_output=True, text=True, check=True).stdout

# ---------- WA ----------
s = get(WA_URL)
d = json.loads(re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', s, re.S).group(1))
wa = [{"name": e["name"], "venue": e.get("venue"), "country": e.get("country"), "date": e.get("startDate"),
       "level": e.get("competitionSubgroup")} for e in d["props"]["pageProps"]["minisiteCalendarEvents"]["results"]]
wa_season = wa[0]["date"][:4] if wa else "?"
json.dump(wa, open(os.path.join(SRC, f"wa_label_{wa_season}.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)

# ---------- AIMS ----------
s = get(AIMS_URL)
aims, month = [], None
MONTHS = {m: i for i, m in enumerate(["January", "February", "March", "April", "May", "June", "July", "August",
                                      "September", "October", "November", "December"], 1)}
parts = re.split(r'<h3 class="calendar-month-header">\s*([A-Z][a-z]+) (\d{4})\s*</h3>', s)
for i in range(1, len(parts) - 2, 3):
    month = (int(parts[i + 1]), MONTHS[parts[i]])
    for body in parts[i + 2].split('<div class="calendar-item">')[1:]:
        day = re.search(r'calendar-date[^"]*">\s*(\d{1,2})', body)
        name = re.search(r'/races/(\d+)\.html">([^<]+)</a>', body)
        cc = re.search(r'countries/\d+\.html">([A-Z]{3})</a>', body)
        dist = re.search(r'</span>\s*([A-Z,]+)</span>', body)
        if day and name:
            aims.append({"name": html.unescape(name.group(2)).strip(), "aims_id": name.group(1),
                         "country": cc.group(1) if cc else None,
                         "date": "%04d-%02d-%02d" % (month[0], month[1], int(day.group(1))),
                         "dist": dist.group(1).split(",") if dist else []})
json.dump(aims, open(os.path.join(SRC, "aims_calendar.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(f"WA {wa_season}: {len(wa)} 場 label 賽事；AIMS 行事曆：{len(aims)} 場")

# ---------- matching ----------
CC = {"台灣": "TPE", "日本": "JPN", "韓國": "KOR", "南韓": "KOR", "中國": "CHN", "香港": "HKG", "澳門": "MAC", "中國香港": "HKG", "中國澳門": "MAC", "新加坡": "SGP",
      "馬來西亞": "MAS", "泰國": "THA", "越南": "VIE", "印度": "IND", "澳洲": "AUS", "紐西蘭": "NZL"}
STOP = {"marathon", "international", "intl", "city", "the", "half", "run", "race", "of", "and", "full", "&", "-", "maraton",
        "marathons", "road", "classic", "running", "festival", "2026", "2027", "standard", "chartered", "tcs", "presented"}
def toks(name):
    return {t for t in re.findall(r"[a-z0-9]+", (name or "").lower()) if t not in STOP and len(t) > 1}

OVR_PATH = os.path.join(SRC, "match_overrides.json")
OVR = json.load(open(OVR_PATH, encoding="utf-8")) if os.path.exists(OVR_PATH) else {}

def best(race, pool, kind):
    """Jaccard name similarity within the same country. Overrides: {race_id: {"wa"|"aims": "none" | exact source name}}."""
    o = OVR.get(race["id"], {}).get(kind)
    if o == "none": return None, []
    if o:
        hit = [e for e in pool if e["name"] == o]
        return (hit[0] if hit else None), []
    cc = CC.get(race.get("country"))
    mine = toks(race.get("name_en"))
    if not mine: return None, []
    cands = []
    for e in pool:
        if cc and e.get("country") and e["country"] != cc: continue
        if "H" in e.get("dist", ["M"]) and "M" not in e.get("dist", ["M"]) and "half" not in race.get("distances", []): continue
        theirs = toks(e["name"])
        cover = len(mine & theirs) / len(mine)
        if cover: cands.append((cover, -len(theirs - mine), e))
    cands.sort(key=lambda x: (-x[0], -x[1]))
    near = [c[2]["name"] for c in cands[:3]]
    if not cands or cands[0][0] < 1: return None, near
    if len(cands) > 1 and cands[1][:2] == cands[0][:2] and cands[1][2]["name"] != cands[0][2]["name"]: return None, near
    return cands[0][2], []

LV = {"Platinum": "Platinum", "Gold": "Gold", "Elite": "Elite", "Label": "Label", "Elite Platinum": "Platinum"}
apply = "--apply" in sys.argv
today = datetime.date.today().isoformat()
report = []
matched_wa = set()
ASIA = set(CC.values()) - {"AUS", "NZL"}
for f in sorted(glob.glob(os.path.join(ROOT, "data", "races", "*.json"))):
    races = json.load(open(f, encoding="utf-8")); changed = False
    for r in races:
        cc = CC.get(r.get("country"))
        if not cc: continue
        # WA: only full-marathon-ish names
        wpool = [e for e in wa if "half" not in e["name"].lower() or "half" in r.get("distances", [])]
        w, wc = best(r, wpool, "wa"); matched_wa.add(w["name"]) if w else None
        lvl = LV.get(w["level"]) if w else None
        if w and lvl != r["labels"].get("wa"):
            report.append(f"[WA]   {r['id']:<16} 我們:{r['labels'].get('wa')} → 官方:{lvl}（{w['name']}）")
            if apply: r["labels"]["wa"] = lvl; changed = True
        elif not w and r["labels"].get("wa") and not wc:
            report.append(f"[WA]   {r['id']:<16} 我們標 {r['labels'].get('wa')}，但 WA {wa_season} 名單找不到")
        elif not w and wc and r["labels"].get("wa"):
            report.append(f"[WA?]  {r['id']:<16} 多個可能：{wc}")
        # AIMS
        apool = [e for e in aims if e["date"] >= today]
        a, ac = best(r, apool, "aims")
        if a:
            if not r["labels"].get("aims"):
                report.append(f"[AIMS] {r['id']:<16} 在 AIMS 行事曆（{a['name']}）→ 標為 AIMS")
                if apply: r["labels"]["aims"] = True; changed = True
            if a["date"] != r.get("next_date") and abs((datetime.date.fromisoformat(a["date"]) - datetime.date.fromisoformat(r["next_date"])).days) < 120:
                if r.get("date_status") == "confirmed" and not OVR.get(r["id"], {}).get("trust_aims_date"):
                    report.append(f"[日期衝突] {r['id']:<12} 我們:{r.get('next_date')}（confirmed）vs AIMS:{a['date']}，請人工確認")
                    continue
                report.append(f"[日期] {r['id']:<16} 我們:{r.get('next_date')}（{r.get('date_status')}）→ AIMS:{a['date']}")
                if apply:
                    r["next_date"] = a["date"]; r["date_status"] = "confirmed"; changed = True
                    r["notes"] = ((r.get("notes") or "") + "（日期依 AIMS 行事曆）").strip()
            elif r.get("date_status") != "confirmed" and a["date"] == r.get("next_date"):
                report.append(f"[日期] {r['id']:<16} AIMS 證實 {a['date']} → confirmed")
                if apply: r["date_status"] = "confirmed"; changed = True
        elif ac:
            report.append(f"[AIMS?] {r['id']:<15} 多個可能：{ac}")
    if apply and changed:
        json.dump(races, open(f, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
missing = [e for e in wa if e["country"] in ASIA and e["name"] not in matched_wa and not re.search(r"half|10k|21k|25k|5km|bangsaen10|bangsaen21|hatyai21", e["name"], re.I)]
if missing:
    report.append(f"\n[WA 名單上、我們還沒收錄的亞洲 label 全馬 {len(missing)} 場]")
    report += [f"  {e['level']:<9}{e['date']}  {e['country']}  {e['name']}" for e in missing]
print("\n".join(report) if report else "沒有差異")
print(f"\n共 {len(report)} 項{'（已套用）' if apply else '（僅報告，加 --apply 才會寫入）'}")
