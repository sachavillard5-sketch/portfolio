"""Sauvegarde / restauration de l'état du pipeline dans les fichiers publiés du site (dossier state/),
pour que chaque mise à jour automatique reparte de la précédente (les sessions planifiées démarrent à vide)."""
import json, sys, os, glob
D='../data'; S='../data/state'
CODE=['indicators.py','chart_patterns.py','perf_ratios.py','deep.py','rating.py','features.py','build.py','export.py','portfolio.py','portfolio_opt.py',
      'market_snapshot.py','screen_universe.py','dedup.py','collect_info.py','run.py','state_io.py','scoring.py','rescore.py','verify.py','watchdog.py','second_check.py','macro_fred.py','factors.py','regime.py','bt_macro.py','sector_phase.json','track.py','fxrates.py','datacheck.py','catalysts.py','i18n.py','ffdata.py','bt_topdown.py','topdown.py','netlify_deploy.py','ledger.py','model_b.py','shares.py','weekly_email.py','market_signal.py','macro_dash.py','agenda.py','cb_calendar.json','fredapi.py']
def rnd(v):
    if isinstance(v,float): return float(f'{v:.6g}')
    return v
def pack():
    os.makedirs(S,exist_ok=True)
    rows={}
    for l in open(f'{D}/universe_info.jsonl'):
        r=json.loads(l); rows[r['symbol']]=r
    rows=[r for r in rows.values() if not r.get('error')]
    cols=sorted({k for r in rows for k in r})
    data=[[rnd((r.get(c)[:200] if c=='longBusinessSummary' and isinstance(r.get(c),str) else r.get(c))) for c in cols] for r in rows]
    half=(len(data)+1)//2
    for i,part in enumerate([data[:half],data[half:]]):
        json.dump({'cols':cols,'rows':part},open(f'{S}/info_{i}.json','w'),separators=(',',':'),default=str)
    for f in ['deep_cache.json','news.json','fx_usd.json','second_source.json','fund_prev.json','archive_index.json','shares_hist.json','email_log.json','signal_log.json']:
        if os.path.exists(f'{D}/{f}'): os.replace(f'{D}/{f}',f'{S}/{f}') if False else open(f'{S}/{f}','w').write(open(f'{D}/{f}').read())
    open(f'{S}/positions.json','w').write(open('positions.json').read())
    if os.path.exists('ledger.json'): open(f'{S}/ledger.json','w').write(open('ledger.json').read())   # historique réel du compte (ledger.py)
    # track record : ../data/track/<nom>.json -> state/track_<nom>.json
    if os.path.isdir(f'{D}/track'):
        for p in glob.glob(f'{D}/track/*.json'): open(f'{S}/track_'+os.path.basename(p),'w').write(open(p).read())
    bundle={f:open(f).read() for f in CODE}; bundle['../index.html']=open('../index.html').read()  # page du site
    json.dump(bundle,open(f'{S}/pipeline_code.json','w'))
    print({os.path.basename(p):round(os.path.getsize(p)/1e6,2) for p in glob.glob(f'{S}/*')})
def unpack(src):
    """src : dossier où les fichiers state/* ont été téléchargés."""
    os.makedirs(D,exist_ok=True)
    with open(f'{D}/universe_info.jsonl','w') as f:
        for i in (0,1):
            p=f'{src}/info_{i}.json'
            if not os.path.exists(p): continue
            j=json.load(open(p))
            for row in j['rows']: f.write(json.dumps(dict(zip(j['cols'],row)))+'\n')
    for fn in ['deep_cache.json','news.json','fx_usd.json','second_source.json','fund_prev.json','archive_index.json','shares_hist.json','email_log.json','signal_log.json']:
        if os.path.exists(f'{src}/{fn}'): open(f'{D}/{fn}','w').write(open(f'{src}/{fn}').read())
    if os.path.exists(f'{src}/positions.json'): open('positions.json','w').write(open(f'{src}/positions.json').read())
    if os.path.exists(f'{src}/ledger.json'): open('ledger.json','w').write(open(f'{src}/ledger.json').read())
    os.makedirs(f'{D}/track',exist_ok=True)
    for p in glob.glob(f'{src}/track_*.json'): open(f'{D}/track/'+os.path.basename(p)[6:],'w').write(open(p).read())
def paths():
    """Fichiers publiés à relire pour restaurer l'état (les tâches planifiées appellent : python3 state_io.py paths)."""
    import datetime as dt
    st=['state/info_0.json','state/info_1.json','state/deep_cache.json','state/news.json','state/fx_usd.json','state/positions.json',
        'state/second_source.json','state/ledger.json','state/track_model.json','state/track_recos.json','state/track_model_b.json','state/fund_prev.json','state/archive_index.json','state/shares_hist.json','state/email_log.json','state/signal_log.json']+[f'state/track_{k}_{y}.json' for k in ('snap','snapalt') for y in range(2026,dt.date.today().year+1)]
    return st+['data/track_record.json']
def publishmap(root=os.path.dirname(os.path.dirname(os.path.abspath(__file__)))):
    """Correspondance chemin publié -> fichier local pour une mise à jour des données (state/news.json exclu : il appartient aux tâches news)."""
    m={f'data/{os.path.basename(p)}':p for p in sorted(glob.glob(f'{root}/data/site/*.json')) if not os.path.basename(p).startswith('charts_core') and os.path.basename(p)!='news.json'}
    m.update({f'state/{os.path.basename(p)}':p for p in sorted(glob.glob(f'{root}/data/state/*.json')) if os.path.basename(p)!='news.json'})
    return m
if __name__=='__main__':
    if sys.argv[1]=='pack': pack()
    elif sys.argv[1]=='unpack': unpack(sys.argv[2])
    elif sys.argv[1]=='paths': print(json.dumps(paths()))
    elif sys.argv[1]=='publishmap': print(json.dumps(publishmap()))
    elif sys.argv[1]=='code':  # restaure le code depuis state/pipeline_code.json
        for k,v in json.load(open(sys.argv[2])).items(): open(k,'w').write(v)
        print('code restauré')
