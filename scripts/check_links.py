"""Check every race website (and article link) responds. python3 scripts/check_links.py [--articles]"""
import json, glob, sys, urllib.request, ssl, concurrent.futures as cf
ctx = ssl.create_default_context()
def check(url):
    import subprocess
    ua = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/124 Safari/537.36"
    out = subprocess.run(["curl", "-sL", "-o", "/dev/null", "-m", "20", "-A", ua, "-w", "%{http_code}", url], capture_output=True, text=True).stdout.strip()
    code = int(out) if out.isdigit() else 0
    return (code if code else "無回應"), url
jobs = []
for f in sorted(glob.glob("data/races/*.json")):
    for r in json.load(open(f, encoding="utf-8")):
        if r.get("website"): jobs.append((r["id"], "官網", r["website"]))
        if "--articles" in sys.argv:
            for a in r.get("articles") or []: jobs.append((r["id"], "文章", a["url"]))
with cf.ThreadPoolExecutor(12) as ex:
    res = list(ex.map(lambda j: (j, check(j[2])), jobs))
bad = [(j, s) for j, s in res if not (isinstance(s[0], int) and (s[0] < 400 or s[0] in (403, 429)))]
print(f"檢查 {len(jobs)} 個連結，有問題 {len(bad)} 個")
for (rid, kind, url), (st, final) in bad: print(f" - {rid} {kind} {st} {url}")
