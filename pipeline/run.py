"""Point d'entrée des mises à jour automatiques.
  python3 run.py daily   -> 1/5 des fiches fondamentales rafraîchies (cycle complet en 5 jours ouvrés), cours de toute la base,
                            scores, ratings, portefeuille, export du site
  python3 run.py weekly  -> nouveau screening mondial (introductions en bourse), fiches des nouvelles sociétés, analyse approfondie complète
"""
import sys, json, subprocess, datetime as dt, os, time
mode=sys.argv[1] if len(sys.argv)>1 else 'daily'
D='../data'; T=dt.date.today()
import signal
def sh(cmd, timeout=None, fatal=True):
    """Lance une étape ; au-delà de `timeout` secondes elle est arrêtée (une étape non essentielle ne fait qu'un avertissement)."""
    print('>>',cmd,flush=True); p=subprocess.Popen(cmd,shell=True,start_new_session=True)
    try: rc=p.wait(timeout=timeout)
    except subprocess.TimeoutExpired:
        os.killpg(p.pid,signal.SIGKILL); print(('ÉCHEC' if fatal else 'ATTENTION'),'délai dépassé :',cmd,flush=True); return -9
    if rc!=0: print('ÉCHEC' if fatal else 'ATTENTION',cmd,flush=True)
    return rc
if mode=='weekly':
    sh('python3 screen_universe.py && python3 dedup.py',timeout=5400)
    src=json.load(open(f'{D}/screen_dedup.json'))
    known=set(json.loads(l)['symbol'] for l in open(f'{D}/universe_info.jsonl')) if os.path.exists(f'{D}/universe_info.jsonl') else set()
    new=[x for x in src if x['symbol'] not in known and (x['region']!='cn' or x['dayvalue_usd']>=2e7)]
    json.dump(new,open(f'{D}/todo_new.json','w')); print('nouvelles sociétés',len(new))
    if new: sh(f'python3 collect_info.py {D}/todo_new.json {D}/universe_info.jsonl',timeout=7200,fatal=False)
# Rafraîchissement d'une tranche (1/5) des fiches
sh('python3 -c "from screen_universe import fx_usd; import json; json.dump(fx_usd(),open(\'../data/fx_usd.json\',\'w\'))"')
rows=[json.loads(l) for l in open(f'{D}/universe_info.jsonl')]
seen={}; [seen.__setitem__(r['symbol'],r) for r in rows]
k=T.weekday()%5
slice_=[{'symbol':s,'region':r.get('region'),'exchange':r.get('exchange_code',''),'mcap_usd':r.get('mcap_usd_screen',0)} for s,r in seen.items() if (r.get('error') or (mode=='daily' and sum(map(ord,s))%5==k))]  # le cycle quotidien couvre toute la base en 5 jours ; l'hebdo ne reprend que les erreurs
tmp=f'{D}/refresh.jsonl'
if os.path.exists(tmp): os.remove(tmp)
json.dump(slice_,open(f'{D}/todo_refresh.json','w')); print('fiches à rafraîchir',len(slice_))
sh(f'python3 collect_info.py {D}/todo_refresh.json {tmp}',timeout=5400,fatal=False)  # fiches partielles conservées
# Fusion champ par champ : une réponse Yahoo partielle (limite de requêtes) ne doit jamais effacer une donnée valable.
# Si le cours manque, tout le groupe « prix » de l'ancienne fiche est conservé (cohérence cours / capitalisation / multiples).
PRICE_GRP=['currentPrice','marketCap','enterpriseValue','fiftyTwoWeekHigh','fiftyTwoWeekLow','fiftyDayAverage','twoHundredDayAverage','52WeekChange',
           'trailingPE','forwardPE','priceToBook','priceToSalesTrailing12Months','enterpriseToEbitda','enterpriseToRevenue','dividendYield']
def merge(old,new):
    if not old: return new
    m=dict(old); m.update({k:v for k,v in new.items() if v is not None})
    if new.get('currentPrice') is None:
        for k in PRICE_GRP: m[k]=old.get(k)
    return m
if os.path.exists(tmp):
    part=0; n=0
    for l in open(tmp):
        r=json.loads(l)
        if r.get('error'): continue
        n+=1; part+=(r.get('currentPrice') is None or r.get('sector') is None)
        seen[r['symbol']]=merge(seen.get(r['symbol']),r)
    print(f'fiches rafraîchies {n}, dont {part} partielles complétées par la version précédente',flush=True)
with open(f'{D}/universe_info.jsonl','w') as f:
    for r in seen.values(): f.write(json.dumps(r,default=str)+'\n')
# Nombre d'actions sur 12 mois (dilution, version B du 28/11/2026) : même tranche que les fiches ; un échec n'arrête rien (ancienne valeur gardée)
sh('python3 shares.py',timeout=2700,fatal=False)
sh('python3 market_snapshot.py',timeout=900)
# Onglets « Macro & rates » et « Agenda » (10/12/2026) : séries officielles, contrats Fed funds, calendrier économique ; un échec n'arrête rien
sh('python3 macro_dash.py',timeout=900,fatal=False)
sh('python3 agenda.py',timeout=900,fatal=False)
sh('python3 portfolio.py',timeout=900)
env='MODE=full' if mode=='weekly' else 'MODE=daily'
sh(f'{env} python3 build.py',timeout=4*3600)
sh('python3 export.py',timeout=1800)
print('TERMINÉ',dt.datetime.now().isoformat(timespec='minutes'))
