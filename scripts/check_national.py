"""Look for national-federation course certification wording on official sites (homepage + 要項/概要 pages).
python3 scripts/check_national.py [country ...]   -> prints race id, hits, page where found"""
import json, glob, subprocess, re, sys, urllib.parse, concurrent.futures as cf
UA = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/124 Safari/537.36"
PATS = {"日本": ["日本陸上競技連盟公認", "日本陸連公認", "陸連公認", "公認コース", "公認記録"],
        "韓國": ["대한육상연맹 공인", "육상연맹 공인", "공인코스", "공인 코스", "공인기록"],
        "台灣": ["田徑協會認證", "田協認證", "田徑協會公認", "丈量認證", "丈量員丈量"],
        "中國": ["中国田径协会", "中國田徑協會", "中国田协", "A1类", "金牌赛事"]}
LINK = re.compile(r'<a[^>]+href="([^"#]+)"[^>]*>([^<]{0,40}(?:要項|要綱|概要|outline|Outline|규정|요강|大會資訊|賽事資訊|竞赛规程|規程|简章)[^<]{0,20})</a>')
def get(u): return subprocess.run(["curl", "-sL", "-m", "25", "-A", UA, u], capture_output=True).stdout.decode("utf-8", "ignore")
def chk(r):
    pats = PATS.get(r["country"]); u = r.get("website")
    if not pats or not u: return r["id"], None, None
    home = get(u); pages = [(u, home)]
    for href, _ in LINK.findall(home)[:4]: pages.append((urllib.parse.urljoin(u, href), get(urllib.parse.urljoin(u, href))))
    for pu, s in pages:
        hit = [p for p in pats if p in s]
        if hit: return r["id"], hit, pu
    return r["id"], [], None
want = set(sys.argv[1:])
races = [r for f in glob.glob("data/races/*.json") for r in json.load(open(f, encoding="utf-8")) if not want or r["country"] in want]
with cf.ThreadPoolExecutor(10) as ex:
    for x in ex.map(chk, races):
        if x[1] is not None: print(*x)
