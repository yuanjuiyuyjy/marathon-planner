import re,json,sys,subprocess
sys.stdout.reconfigure(encoding='utf-8',errors='replace')
UA="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 Chrome/124 Safari/537.36"
out=[];off=0
while True:
    u=f"https://www.worldathletics.org/competition/calendar-results?endDate=2027-12-31&startDate=2026-08-15&disciplineId=2&offset={off}"
    s=subprocess.run(["curl","-sL","-m","60","-A",UA,u],capture_output=True).stdout.decode('utf-8','replace')
    m=re.search(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>',s,re.S)
    if not m: print('no data at',off); break
    ie=json.loads(m.group(1))['props']['pageProps']['initialEvents']
    r=ie['results']; out+=r; print(off,len(r),r[0]['startDate'] if r else None)
    if off==0: json.dump(ie['options'],open('options.json','w',encoding='utf-8'),ensure_ascii=False)
    if len(r)<100 or off>3000: break
    off+=100
json.dump(out,open('wa_cal.json','w',encoding='utf-8'),ensure_ascii=False)
print(len(out))
