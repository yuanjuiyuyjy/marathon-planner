import json,glob,re,sys,datetime,unicodedata,os
sys.stdout.reconfigure(encoding='utf-8',errors='replace')
APPLY="--apply" in sys.argv
FORCE=set(a[8:] for a in sys.argv if a.startswith("--force="))
wa=json.load(open(sys.argv[1],encoding='utf-8'))
today='2026-12-12'
STOP=set("marathon international intl city the half run race of and full maraton marathon- by presented de la le du di in for a an 10k 5k km k road".split())
def toks(s):
    s=unicodedata.normalize('NFKD',s or '').encode('ascii','ignore').decode().lower()
    return {t for t in re.findall(r'[a-z]+',s) if t not in STOP and len(t)>2}
def lvl(e):
    m=re.search(r'Label Road Races – (\w+)',e.get('competitionGroup') or ''); return m.group(1) if m else None
W=[dict(e,t=toks(e['name'])|toks(e['venue'].split(' (')[0]),lv=lvl(e),cc=(re.search(r'\((\w+)\)',e['venue']) or [None,None])[1]) for e in wa if e['startDate']>=today]
def dd(a,b): return abs((datetime.date.fromisoformat(a)-datetime.date.fromisoformat(b)).days)
OV=json.load(open('data/sources/match_overrides.json',encoding='utf-8'))
SKIP={'beijing','barcelona','a_bank_of_cyprus_nicosia_marathon','a_maratona_di_san_valentino','a_colombo_marathon','a_ring_running_series','osaka','ts_women'}
MATCHED=set()
rep={'date_est':[],'date_conf':[],'level':[],'same':0}
for f in sorted(glob.glob('data/races/*.json')):
    raw=open(f,encoding='utf-8').read(); d=json.loads(raw); ch=False
    for r in d:
        nd=r.get('next_date')
        if not nd or nd<today: continue
        if OV.get(r['id'],{}).get('wa')=='none' or r['id'] in SKIP: continue
        t=toks(r.get('name_en'))|toks(OV.get(r['id'],{}).get('wa') if isinstance(OV.get(r['id'],{}).get('wa'),str) else '')
        if not t: continue
        best=None
        for e in W:
            if dd(e['startDate'],nd)>40: continue
            inter=t&e['t']
            if not inter: continue
            sc=len(inter)/len(t)
            # half vs full guard
            eh='half' in e['name'].lower(); rh=r.get('distances')==['half']
            if eh!=rh and ('half' in e['name'].lower()): sc-=0.5
            if re.search(r'\b(10k|5k|10 km|5km|mile)\b',e['name'].lower()): sc-=0.5
            if best is None or sc>best[0] or (sc==best[0] and bool(e['lv'])>bool(best[1]['lv'])): best=(sc,e)
        if not best or best[0]<0.6: continue
        e=best[1]; MATCHED.add(e['id']); fn=os.path.basename(f)[6:-5]
        line=f"{fn}:{r['id']} | {r.get('name_en')} => {e['name']} [{e['cc']}] sc={best[0]:.2f}"
        if e['startDate']!=nd:
            k='date_est' if r.get('date_status')!='confirmed' else 'date_conf'
            rep[k].append(f"{line} | {nd}({r.get('date_status')}) -> {e['startDate']}")
            if APPLY and (k=='date_est' or r['id'] in FORCE):
                r['next_date']=e['startDate']; r['date_status']='confirmed'; ch=True
        else:
            rep['same']+=1
            if APPLY and r.get('date_status')!='confirmed': r['date_status']='confirmed'; ch=True
        if e['lv'] and e['startDate'][:4]=='2027' and r['labels'].get('wa')!=e['lv']:
            rep['level'].append(f"{line} | wa {r['labels'].get('wa')} -> {e['lv']}")
            if APPLY: r['labels']['wa']=e['lv']; ch=True
    if APPLY and ch:
        open(f,'w',encoding='utf-8',newline='\n').write(json.dumps(d,ensure_ascii=False,indent=1)+('\n' if raw.endswith('\n') else ''))
for k in('date_est','date_conf','level'):
    print('==',k,len(rep[k]))
    for x in rep[k]: print('  ',x)
print('same date:',rep['same'])

print('== unmatched WA label events from today (marathon-ish)')
for e in sorted(W,key=lambda e:e['startDate']):
    if e['lv'] and e['id'] not in MATCHED and not re.search(r'half|10k|10 k|5k|mile|semi|mitja|medio|meia|mezza|15k|20k|12k|halv',e['name'].lower()):
        print('  ',e['startDate'],e['lv'],e['cc'],e['name'])
