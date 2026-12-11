"""Build the race planner.

  python3 scripts/build.py            # merge + validate + fetch missing weather + build
  python3 scripts/build.py --no-wx    # skip weather fetch

Inputs : data/races/*.json   (one array per region; source of truth, edit these)
         data/weather.json   (cache of race-day hourly weather, auto-filled)
         src/template.html   (page)
Outputs: dist/index.html + dist/races.json + dist/weather.json  (published artifact)
         跑馬選賽手冊.html                                     (offline single file, double-click to open)
         docs/  (public read-only site for GitHub Pages)
"""
import json, glob, os, sys, subprocess, re
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
J = lambda *p: os.path.join(ROOT, *p)
REGIONS = {"台灣", "日本", "東亞", "中國", "東南亞南亞", "大洋洲", "歐洲", "北美", "中南美", "中東非洲"}
DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$")

races, seen, problems = [], set(), []
for f in sorted(glob.glob(J("data", "races", "*.json"))):
    try:
        arr = json.load(open(f, encoding="utf-8"))
    except Exception as e:
        sys.exit(f"JSON 格式錯誤：{f}\n{e}")
    for r in arr:
        rid = r.get("id")
        tag = f"{os.path.basename(f)}:{rid}"
        if not rid or rid in seen:
            problems.append(f"{tag} id 缺漏或重複"); continue
        seen.add(rid)
        if r.get("region") not in REGIONS: problems.append(f"{tag} region 不合法：{r.get('region')}")
        if r.get("next_date") and not DATE.match(r["next_date"]): problems.append(f"{tag} next_date 格式錯誤")
        if r.get("lat") is None: problems.append(f"{tag} 缺座標（無法抓氣溫）")
        if not r.get("past_dates"): problems.append(f"{tag} 缺往年日期（無法抓氣溫）")
        if not r.get("website"): problems.append(f"{tag} 缺官網")
        # keep only https article links
        r["articles"] = [a for a in (r.get("articles") or []) if str(a.get("url", "")).startswith("http")]
        races.append(r)

races.sort(key=lambda r: r.get("next_date") or "9999")
os.makedirs(J("dist"), exist_ok=True)
json.dump(races, open(J("dist", "races.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))

if "--no-wx" not in sys.argv:
    subprocess.run([sys.executable, J("scripts", "fetch_weather.py"), J("dist", "races.json"), J("data", "weather.json")], check=False,
                   stdout=subprocess.DEVNULL)
wx = json.load(open(J("data", "weather.json"), encoding="utf-8")) if os.path.exists(J("data", "weather.json")) else {}
wx = {k: v for k, v in wx.items() if k in seen}
for v in wx.values():  # trim decimals
    for e in v:
        for h in e["hours"]:
            for k in ("t", "at", "ws", "pr"):
                if h.get(k) is not None: h[k] = round(h[k], 1)
json.dump(wx, open(J("dist", "weather.json"), "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))

tpl = open(J("src", "template.html"), encoding="utf-8").read()
open(J("dist", "index.html"), "w", encoding="utf-8").write(tpl)
inline = "window.__RACES=%s;window.__WX=%s;" % (json.dumps(races, ensure_ascii=False).replace("<", "\\u003c"),
                                              json.dumps(wx, ensure_ascii=False).replace("<", "\\u003c"))
offline = "<!doctype html><html lang=\"zh-Hant\"><head><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width,initial-scale=1\"></head><body>" \
          + tpl.replace("/*__INLINE_DATA__*/", inline) + "</body></html>"
open(J("跑馬選賽手冊.html"), "w", encoding="utf-8").write(offline)

# public read-only site for GitHub Pages (docs/): no favorites / season / community posting
os.makedirs(J("docs"), exist_ok=True)
head = "<!doctype html><html lang=\"zh-Hant\"><head><meta charset=\"utf-8\"><meta name=\"viewport\" content=\"width=device-width,initial-scale=1\"></head><body>"
open(J("docs", "index.html"), "w", encoding="utf-8").write(head + tpl.replace("/*__INLINE_DATA__*/", "window.__PUBLIC=true;") + "</body></html>")
for fn in ("races.json", "weather.json"):
    open(J("docs", fn), "w", encoding="utf-8").write(open(J("dist", fn), encoding="utf-8").read())
open(J("docs", ".nojekyll"), "w").close()

nowx = [r["id"] for r in races if not wx.get(r["id"])]
print(f"賽事 {len(races)} 場；有氣溫資料 {len(races)-len(nowx)} 場")
if problems:
    print(f"\n需要補的資料（{len(problems)}）："); [print(" -", p) for p in problems]
