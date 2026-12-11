"""Fetch historical race-day hourly weather from Open-Meteo archive (ERA5).
Usage: python3 weather.py races.json weather.json
Output: {race_id: [{date, start_hour, hours:[{h, t, rh, ws, pr}]}]}
Keeps cache so reruns only fetch missing dates.
"""
import json, sys, time, urllib.request, os

src, out = sys.argv[1], sys.argv[2]
races = json.load(open(src))
cache = json.load(open(out)) if os.path.exists(out) else {}

def start_hour(r):
    st = (r.get("start_time") or {})
    s = st.get("full") or st.get("half") or "07:00"
    try:
        h, m = s.split(":")[:2]
        return int(h), int(m)
    except Exception:
        return 7, 0

for r in races:
    rid = r["id"]
    if r.get("lat") is None or r.get("lon") is None:
        continue
    have = {e["date"] for e in cache.get(rid, [])}
    entries = cache.get(rid, [])
    sh, sm = start_hour(r)
    for d in (r.get("past_dates") or [])[-5:]:
        if not d or d in have or d > "2026-12-01":
            continue
        url = ("https://archive-api.open-meteo.com/v1/archive?latitude=%s&longitude=%s"
               "&start_date=%s&end_date=%s&hourly=temperature_2m,relative_humidity_2m,"
               "wind_speed_10m,precipitation,apparent_temperature&timezone=auto" % (r["lat"], r["lon"], d, d))
        for attempt in range(3):
            try:
                import subprocess; j = json.loads(subprocess.run(["curl", "-s", "-m", "30", url], capture_output=True, text=True, check=True).stdout)
                break
            except Exception as e:
                print("retry", rid, d, e, file=sys.stderr); time.sleep(3); j = None
        if not j or "hourly" not in j:
            continue
        H = j["hourly"]
        hours = []
        for i, t in enumerate(H["time"]):
            hh = int(t[11:13])
            if sh - 1 <= hh <= sh + 7:
                hours.append({"h": hh, "t": H["temperature_2m"][i], "rh": H["relative_humidity_2m"][i],
                              "ws": H["wind_speed_10m"][i], "pr": H["precipitation"][i],
                              "at": H["apparent_temperature"][i]})
        entries.append({"date": d, "start": "%02d:%02d" % (sh, sm), "hours": hours})
        time.sleep(0.2)
    entries.sort(key=lambda e: e["date"])
    cache[rid] = entries
    json.dump(cache, open(out, "w"), ensure_ascii=False)
    print(rid, len(entries))
