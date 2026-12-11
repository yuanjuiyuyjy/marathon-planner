"""Import every full marathon on the WA Label list and the AIMS calendar that we don't have yet.

  python3 scripts/sync_sources.py          # refresh snapshots first
  python3 scripts/add_all_marathons.py     # writes data/races/races_auto.json (append-only)

Each new entry has only what the official lists give: name, country, region, WA level, AIMS flag,
next date (AIMS date = confirmed; WA 2026 date + 52 weeks = estimated), past dates from the AIMS race
page, and coordinates (WA venue city, or name tokens, via Open-Meteo geocoding). Chinese name = English
name until someone fills it in. Move an entry to its region file once it has been researched.
"""
import json, os, re, glob, subprocess, html, datetime, urllib.parse, concurrent.futures as cf

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(ROOT, "data", "sources")
OUT = os.path.join(ROOT, "data", "races", "races_auto.json")
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/124 Safari/537.36"
def get(u): return subprocess.run(["curl", "-sL", "-m", "30", "-A", UA, u], capture_output=True).stdout.decode("utf-8", "ignore")

# IOC code -> (中文國名, ISO2, region)
C = {
 "TPE": ("台灣", "TW", "台灣"), "JPN": ("日本", "JP", "日本"), "KOR": ("韓國", "KR", "東亞"), "CHN": ("中國", "CN", "中國"),
 "HKG": ("中國香港", "HK", "東亞"), "MAC": ("中國澳門", "MO", "東亞"), "MGL": ("蒙古", "MN", "東亞"),
 "SGP": ("新加坡", "SG", "東南亞南亞"), "MAS": ("馬來西亞", "MY", "東南亞南亞"), "THA": ("泰國", "TH", "東南亞南亞"),
 "VIE": ("越南", "VN", "東南亞南亞"), "INA": ("印尼", "ID", "東南亞南亞"), "PHI": ("菲律賓", "PH", "東南亞南亞"),
 "CAM": ("柬埔寨", "KH", "東南亞南亞"), "LAO": ("寮國", "LA", "東南亞南亞"), "MYA": ("緬甸", "MM", "東南亞南亞"),
 "IND": ("印度", "IN", "東南亞南亞"), "BAN": ("孟加拉", "BD", "東南亞南亞"), "NEP": ("尼泊爾", "NP", "東南亞南亞"),
 "SRI": ("斯里蘭卡", "LK", "東南亞南亞"), "PAK": ("巴基斯坦", "PK", "東南亞南亞"), "BHU": ("不丹", "BT", "東南亞南亞"),
 "MDV": ("馬爾地夫", "MV", "東南亞南亞"), "KAZ": ("哈薩克", "KZ", "東南亞南亞"), "UZB": ("烏茲別克", "UZ", "東南亞南亞"),
 "KGZ": ("吉爾吉斯", "KG", "東南亞南亞"),
 "AUS": ("澳洲", "AU", "大洋洲"), "NZL": ("紐西蘭", "NZ", "大洋洲"), "FIJ": ("斐濟", "FJ", "大洋洲"),
 "USA": ("美國", "US", "北美"), "CAN": ("加拿大", "CA", "北美"),
 "MEX": ("墨西哥", "MX", "中南美"), "GUA": ("瓜地馬拉", "GT", "中南美"), "CRC": ("哥斯大黎加", "CR", "中南美"),
 "PAN": ("巴拿馬", "PA", "中南美"), "DOM": ("多明尼加", "DO", "中南美"), "PUR": ("波多黎各", "PR", "中南美"),
 "CUB": ("古巴", "CU", "中南美"), "COL": ("哥倫比亞", "CO", "中南美"), "VEN": ("委內瑞拉", "VE", "中南美"),
 "ECU": ("厄瓜多", "EC", "中南美"), "PER": ("秘魯", "PE", "中南美"), "BOL": ("玻利維亞", "BO", "中南美"),
 "CHI": ("智利", "CL", "中南美"), "ARG": ("阿根廷", "AR", "中南美"), "URU": ("烏拉圭", "UY", "中南美"),
 "PAR": ("巴拉圭", "PY", "中南美"), "BRA": ("巴西", "BR", "中南美"), "ESA": ("薩爾瓦多", "SV", "中南美"),
 "HON": ("宏都拉斯", "HN", "中南美"), "NCA": ("尼加拉瓜", "NI", "中南美"), "JAM": ("牙買加", "JM", "中南美"),
 "UAE": ("阿聯", "AE", "中東非洲"), "QAT": ("卡達", "QA", "中東非洲"), "KSA": ("沙烏地阿拉伯", "SA", "中東非洲"),
 "BRN": ("巴林", "BH", "中東非洲"), "OMA": ("阿曼", "OM", "中東非洲"), "KUW": ("科威特", "KW", "中東非洲"),
 "JOR": ("約旦", "JO", "中東非洲"), "LBN": ("黎巴嫩", "LB", "中東非洲"), "ISR": ("以色列", "IL", "中東非洲"),
 "IRI": ("伊朗", "IR", "中東非洲"), "IRQ": ("伊拉克", "IQ", "中東非洲"), "EGY": ("埃及", "EG", "中東非洲"),
 "MAR": ("摩洛哥", "MA", "中東非洲"), "TUN": ("突尼西亞", "TN", "中東非洲"), "ALG": ("阿爾及利亞", "DZ", "中東非洲"),
 "NGR": ("奈及利亞", "NG", "中東非洲"), "GHA": ("迦納", "GH", "中東非洲"), "KEN": ("肯亞", "KE", "中東非洲"),
 "ETH": ("衣索比亞", "ET", "中東非洲"), "UGA": ("烏干達", "UG", "中東非洲"), "TAN": ("坦尚尼亞", "TZ", "中東非洲"),
 "RWA": ("盧安達", "RW", "中東非洲"), "RSA": ("南非", "ZA", "中東非洲"), "NAM": ("納米比亞", "NA", "中東非洲"),
 "ZIM": ("辛巴威", "ZW", "中東非洲"), "ZAM": ("尚比亞", "ZM", "中東非洲"), "MRI": ("模里西斯", "MU", "中東非洲"),
 "SEN": ("塞內加爾", "SN", "中東非洲"), "CMR": ("喀麥隆", "CM", "中東非洲"), "CIV": ("象牙海岸", "CI", "中東非洲"),
 "BOT": ("波札那", "BW", "中東非洲"), "MAW": ("馬拉威", "MW", "中東非洲"), "MOZ": ("莫三比克", "MZ", "中東非洲"),
 "BEN": ("貝南", "BJ", "中東非洲"), "TOG": ("多哥", "TG", "中東非洲"), "BUR": ("布吉納法索", "BF", "中東非洲"),
 "MAD": ("馬達加斯加", "MG", "中東非洲"), "DJI": ("吉布地", "DJ", "中東非洲"), "SUD": ("蘇丹", "SD", "中東非洲"),
}
EU = {"GBR": ("英國", "GB"), "IRL": ("愛爾蘭", "IE"), "FRA": ("法國", "FR"), "GER": ("德國", "DE"), "NED": ("荷蘭", "NL"),
      "BEL": ("比利時", "BE"), "LUX": ("盧森堡", "LU"), "SUI": ("瑞士", "CH"), "AUT": ("奧地利", "AT"), "ITA": ("義大利", "IT"),
      "ESP": ("西班牙", "ES"), "POR": ("葡萄牙", "PT"), "GRE": ("希臘", "GR"), "TUR": ("土耳其", "TR"), "CYP": ("賽普勒斯", "CY"),
      "MLT": ("馬爾他", "MT"), "DEN": ("丹麥", "DK"), "NOR": ("挪威", "NO"), "SWE": ("瑞典", "SE"), "FIN": ("芬蘭", "FI"),
      "ISL": ("冰島", "IS"), "EST": ("愛沙尼亞", "EE"), "LAT": ("拉脫維亞", "LV"), "LTU": ("立陶宛", "LT"), "POL": ("波蘭", "PL"),
      "CZE": ("捷克", "CZ"), "SVK": ("斯洛伐克", "SK"), "HUN": ("匈牙利", "HU"), "SLO": ("斯洛維尼亞", "SI"), "CRO": ("克羅埃西亞", "HR"),
      "BIH": ("波士尼亞", "BA"), "SRB": ("塞爾維亞", "RS"), "MNE": ("蒙特內哥羅", "ME"), "MKD": ("北馬其頓", "MK"), "ALB": ("阿爾巴尼亞", "AL"),
      "BUL": ("保加利亞", "BG"), "ROU": ("羅馬尼亞", "RO"), "MDA": ("摩爾多瓦", "MD"), "UKR": ("烏克蘭", "UA"), "BLR": ("白俄羅斯", "BY"),
      "RUS": ("俄羅斯", "RU"), "GEO": ("喬治亞", "GE"), "ARM": ("亞美尼亞", "AM"), "AZE": ("亞塞拜然", "AZ"), "MON": ("摩納哥", "MC"),
      "AND": ("安道爾", "AD"), "SMR": ("聖馬利諾", "SM"), "LIE": ("列支敦斯登", "LI"), "KOS": ("科索沃", "XK"), "GIB": ("直布羅陀", "GI")}
for k, (zh, iso) in EU.items(): C[k] = (zh, iso, "歐洲")
ZH2IOC = {v[0]: k for k, v in C.items()}
ZH2IOC.update({"南韓": "KOR", "香港": "HKG", "澳門": "MAC", "阿拉伯聯合大公國": "UAE", "沙烏地": "KSA"})

STOP = {"marathon", "international", "intl", "city", "the", "half", "run", "race", "of", "and", "full", "maraton", "marathons",
        "road", "classic", "running", "festival", "presented", "by", "official", "bank", "de", "di", "del", "la", "le", "du", "des",
        "maratona", "maratón", "marathonien", "marató", "maraton", "maratonas", "world", "edition", "annual", "th", "st", "nd", "rd",
        "standard", "chartered", "tcs", "asics", "adidas", "nike", "puma", "hoka", "new", "balance", "mainichi"}
def toks(s): return {t for t in re.findall(r"[a-z0-9À-ɏ]+", (s or "").lower()) if t not in STOP and len(t) > 1 and not t.isdigit()}

# ---------- existing races ----------
os.makedirs(os.path.join(ROOT, "data", "later"), exist_ok=True)
for f in glob.glob(os.path.join(ROOT, "data", "later", "*.json")):
    os.replace(f, os.path.join(ROOT, "data", "races", os.path.basename(f)))
existing = []
for f in glob.glob(os.path.join(ROOT, "data", "races", "*.json")):
    existing += json.load(open(f, encoding="utf-8"))
auto = json.load(open(OUT, encoding="utf-8")) if os.path.exists(OUT) else []
known = [(ZH2IOC.get(r.get("country")), toks(r.get("name_en")) | toks(r.get("city_en")), r.get("next_date"), r.get("past_dates") or []) for r in existing]
ids = {r["id"] for r in existing}

def near(d1, dates, days=45):
    if not d1: return False
    a = datetime.date.fromisoformat(d1)
    for d in dates:
        if not d: continue
        b = datetime.date.fromisoformat(d)
        for shift in (0, 52, -52):
            if abs((a - b - datetime.timedelta(weeks=shift)).days) <= days: return True
    return False

def is_known(cc, name, date):
    t = toks(name)
    if not t: return True
    for kcc, kt, kd, kp in known:
        if kcc and kcc != cc: continue
        if kt and (kt <= t or t <= kt or len(kt & t) >= 2): return True
        if kt & t and near(date, [kd] + kp): return True
    return False

# ---------- candidates ----------
today = datetime.date.today().isoformat()
wa = json.load(open(sorted(glob.glob(os.path.join(SRC, "wa_label_*.json")))[-1], encoding="utf-8"))
aims = json.load(open(os.path.join(SRC, "aims_calendar.json"), encoding="utf-8"))
NOT = re.compile(r"half|semi|mitja|media marat|meia marat|halvmara|polmara|pulmara|21 ?k|10 ?k|5 ?k|25 ?k|15 ?k|halb|mezza|medio|demi|halv|puoli|1/2|\brun\b|lauf|course|corrida|loop|mile|relay|ekiden|trail|ultra|bangsaen(10|21)|hatyai21", re.I)
MAR = re.compile(r"marat|marathon|42", re.I)
LV = {"Platinum": "Platinum", "Gold": "Gold", "Elite": "Elite", "Label": "Label"}

cands = {}
for e in aims:
    if "M" not in e["dist"] or e["date"] < today or NOT.search(e["name"]) and "M" not in e["dist"]: continue
    key = (e["country"], e["name"])
    if key not in cands or e["date"] < cands[key]["date"]:
        cands[key] = {"name": e["name"], "cc": e["country"], "date": e["date"], "aims_id": e["aims_id"], "wa": None, "venue": None,
                      "half": "H" in e["dist"]}
for e in wa:
    if not MAR.search(e["name"]) or NOT.search(e["name"]): continue
    t = toks(e["name"])
    hit = next((c for c in cands.values() if c["cc"] == e["country"] and t and (toks(c["name"]) & t) and
                (toks(c["name"]) <= t or t <= toks(c["name"]) or len(toks(c["name"]) & t) >= 2)), None)
    if hit:
        hit["wa"] = e["level"]; hit["venue"] = e["venue"]; hit["wa_date"] = e["date"]
    else:
        cands[(e["country"], e["name"])] = {"name": e["name"], "cc": e["country"], "date": None, "aims_id": None, "wa": e["level"],
                                            "venue": e["venue"], "wa_date": e["date"], "half": False}
new = [c for c in cands.values() if c["cc"] in C and not is_known(c["cc"], c["name"], c["date"] or c.get("wa_date"))
       and not any(a["name_en"] == c["name"] for a in auto)]
skipped = sorted({c["cc"] for c in cands.values() if c["cc"] not in C})
print(f"候選 {len(cands)} 場，未收錄 {len(new)} 場" + (f"；未知國碼略過：{skipped}" if skipped else ""))

# ---------- enrich (AIMS past dates, geocode) ----------
def aims_past(aid):
    t = html.unescape(re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", re.sub(r"<script.*?</script>", "", get(f"https://www.aims-worldrunning.org/races/{aid}.html"), flags=re.S))))
    if "Past events" not in t: return []
    seg = t.split("Past events", 1)[1].split("Contact details")[0]
    out = []
    for m in re.finditer(r"(?:Mon|Tue|Wed|Thu|Fri|Sat|Sun) (\d{1,2}) ([A-Z][a-z]+) (\d{4})", seg):
        try: out.append(datetime.datetime.strptime(" ".join(m.groups()), "%d %B %Y").date().isoformat())
        except ValueError: pass
    return sorted(set(out))[-5:]

def geocode(c):
    iso = C[c["cc"]][1]
    qs = []
    if c.get("venue"): qs.append(c["venue"].split(" (")[0])
    words = [w for w in re.findall(r"[A-Za-zÀ-ɏ'’-]+", c["name"]) if w.lower() not in STOP and len(w) > 2]
    qs += words + [" ".join(words[i:i + 2]) for i in range(len(words) - 1)]
    for q in qs:
        j = json.loads(get("https://geocoding-api.open-meteo.com/v1/search?count=1&countryCode=%s&name=%s" % (iso, urllib.parse.quote(q))) or "{}")
        r = (j.get("results") or [None])[0]
        if r: return round(r["latitude"], 2), round(r["longitude"], 2), r.get("name")
    return None, None, None

def build(c):
    past = aims_past(c["aims_id"]) if c["aims_id"] else []
    nd, status = c["date"], "confirmed" if c["date"] else "estimated"
    if c.get("wa_date"):
        wd = datetime.date.fromisoformat(c["wa_date"])
        if wd.isoformat() < today: past = sorted(set(past + [c["wa_date"]]))[-5:]
        if not nd:
            nd = c["wa_date"] if c["wa_date"] >= today else (wd + datetime.timedelta(weeks=52)).isoformat()
            status = "confirmed" if c["wa_date"] >= today else "estimated"
    lat, lon, city = geocode(c)
    zh, iso, region = C[c["cc"]]
    rid = "a_" + re.sub(r"[^a-z0-9]+", "_", c["name"].lower()).strip("_")[:40]
    return {"id": rid, "name_zh": c["name"], "name_en": c["name"], "country": zh, "city": city, "region": region,
            "lat": lat, "lon": lon, "distances": ["full", "half"] if c["half"] else ["full"],
            "labels": {"wa": LV.get(c["wa"]), "aims": bool(c["aims_id"]), "wmm": False, "national": None, "other": None},
            "next_date": nd, "date_status": status, "start_time": {"full": None, "half": None}, "cutoff": {"full": None, "half": None},
            "past_dates": past, "registration": {"open": None, "close": None, "method": None, "fee": None, "note": None},
            "website": None, "course": {"elevation_gain_m": None, "elevation_range_m": None, "flat_score": None, "type": None, "desc": None, "records": None},
            "travel": {"airport": None, "direct_from_tpe": None, "flight_hours": None, "airlines": None, "transport": None, "est_flight_twd": None},
            "articles": [], "notes": "自動匯入（WA/AIMS 官方名單），細節待補" + ("；日期依去年同週推估" if status == "estimated" else ""),
            "auto": True}

with cf.ThreadPoolExecutor(8) as ex:
    built = list(ex.map(build, new))
for b in built:
    while b["id"] in ids: b["id"] += "_2"
    ids.add(b["id"]); auto.append(b)
auto.sort(key=lambda r: r["next_date"] or "9999")
json.dump(auto, open(OUT, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print(f"寫入 {OUT}：共 {len(auto)} 場自動匯入；無座標 {sum(1 for r in auto if r['lat'] is None)} 場；無往年日期 {sum(1 for r in auto if not r['past_dates'])} 場")
