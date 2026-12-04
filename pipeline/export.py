"""Transforme l'état du pipeline en fichiers JSON du site (data/site/*.json)."""
import json, numpy as np, pandas as pd, yfinance as yf, datetime as dt, os, warnings
warnings.filterwarnings('ignore')
D='../data'; OUT='../data/site'; os.makedirs(OUT,exist_ok=True)
from rating import W_BLOCKS, W_FAM, ERP
from i18n import en_list, en_check

def r4(v):
    if v is None: return None
    if isinstance(v,(bool,np.bool_)): return bool(v)
    if isinstance(v,(int,np.integer)): return int(v)
    try:
        f=float(v)
        if not np.isfinite(f): return None
        if f==0: return 0
        mag=abs(f)
        return round(f, 2 if mag>=100 else (3 if mag>=1 else 4))
    except Exception: return v

def clean(o):
    # chiffres du compte donnés par Sacha (montant, performances 1A / Max) : affichés tels quels, sans arrondi (+192,29 % devenait +192,30 %)
    if isinstance(o,dict): return {k:(v if k=='tr_reported' else clean(v)) for k,v in o.items()}
    if isinstance(o,(list,tuple)): return [clean(v) for v in o]
    if isinstance(o,(float,np.floating,int,np.integer,np.bool_)): return r4(o)
    if isinstance(o,(pd.Timestamp,dt.date)): return str(o)[:10]
    return o

def dump(name,obj):
    p=f'{OUT}/{name}'; json.dump(clean(obj),open(p,'w'),ensure_ascii=False,separators=(',',':'))
    return os.path.getsize(p)

def macro_regime(E):
    """Régime macro calculé par regime.py (même calcul que celui utilisé dans le rating)."""
    import regime as RG
    return RG.compute(universe_diffusion=float(E.loc[E.eligible,'above_sma200'].mean()))

def blocks_b(r):
    """Blocs du modèle publié (B offensif, 3/12/2026), percentiles 0-100 dans le secteur."""
    return {'momentum':r.get('b_momentum'),'value':r.get('b_value_b'),'dilution':r.get('b_dilution'),'cash':r.get('f_cash')}

def thesis(r, recs):
    fam={k[2:]:r[k] for k in r.index if k.startswith('f_') and pd.notna(r[k])}
    blocks={k:v for k,v in blocks_b(r).items() if v is not None and pd.notna(v)}
    names={'momentum':'Price & earnings momentum','value':'Intrinsic value','dilution':'Share count (buybacks)','cash':'Cash quality'}
    fnames={'growth':'Growth','profitability':'Profitability','valuation':'Valuation','cash':'Cash quality','solvency':'Solvency','efficiency':'Efficiency','shareholder':'Shareholder yield','liquidity':'Liquidity'}
    st=sorted(blocks.items(),key=lambda x:-x[1]); fs=sorted(fam.items(),key=lambda x:-x[1])
    pros=[f'{names[k]} strong ({v:.0f}/100)' for k,v in st[:2] if v>=60]+[f'{fnames[k]} in top tier of sector ({v:.0f})' for k,v in fs[:2] if v>=70]
    cons=[f'{names[k]} weak ({v:.0f}/100)' for k,v in st[::-1][:2] if v<45]+[f'{fnames[k]} weak vs sector ({v:.0f})' for k,v in fs[::-1][:2] if v<35]
    d=r.get('dilution_12m')
    if d is not None and pd.notna(d) and d<=-0.02: pros.insert(0,f'Buybacks: {d:+.1%} shares in 12 months')
    if d is not None and pd.notna(d) and d>=0.05: cons.insert(0,f'Share issuance: {d:+.1%} shares in 12 months')
    return pros[:4],cons[:4]

if __name__=='__main__':
    S=pd.read_pickle(f'{D}/build_state.pkl'); E,recs,views,feats,deep,core=S['E'],S['recs'],S['views'],S['feats'],S['deep'],S['core']
    asof=str(dt.date.today())
    port=json.load(open(f'{D}/portfolio.json'))
    port_t=set(p['ticker'] for p in port['positions'])
    # date de clôture des cours utilisés (la plus fréquente de l'univers serré)
    pdates=[f['series']['d'][-1] for f in feats.values() if isinstance(f,dict) and f.get('series')]
    prices_asof=max(set(pdates),key=pdates.count) if pdates else asof
    # ---------- Bascule du 3/12/2026 : le site publie le modèle « B offensif » (model_b.py) ; l'ancien modèle (rating.py) reste calculé
    # et suivi en parallèle (son top 10 et ses ratings) pour une comparaison honnête.
    import model_b
    fxu=json.load(open(f'{D}/fx_usd.json'))
    El0=E[E.eligible&E.score.notna()]
    b0=El0[El0.rating.isin(['Strong Buy','Buy'])].sort_values('score',ascending=False)
    alt_long=list(pd.concat([b0[b0.rating=='Strong Buy'],b0[b0.rating=='Buy']]).head(10).index)   # top 10 de l'ancien modèle (même règle qu'avant)
    ratings_a={s:recs[s]['rating'] for s in E.index if s in recs}; scores_a=E.score.to_dict()
    RB=model_b.update(prices_asof,E,S['RF'],pd.DataFrame({'price':El0.price,'ccy':El0.ccy}),fxu,alt_long=alt_long,port_syms=[p['ticker'] for p in port['positions']])
    scb=RB['sc']
    E['score_a']=E['score']; E['rating_a']=pd.Series(ratings_a).reindex(E.index)
    E['score']=scb.score_b.reindex(E.index)
    E['b_value_b']=scb.value_b.reindex(E.index); E['b_dilution']=scb.b_dil.reindex(E.index); E['dilution_12m']=scb.dilution.reindex(E.index)
    from rating import scenarios, kelly
    for s in E.index:
        rc=recs.get(s)
        if rc is None: continue
        r=E.loc[s]; rt=RB['ratings'].get(s,'Not rated')
        rc.update({'rating_a':rc.get('rating'),'why_a':rc.get('why'),'rating':rt,'why':RB['why'].get(s,[]),'since':RB['since'].get(s),'note':None})
        if pd.notna(r.score):
            rc['scen']=scenarios(r.price,r.target_central,r.score,r.target_low if pd.notna(r.target_low) else None,r.target_high if pd.notna(r.target_high) else None,r.vol_1y)
        rc['kelly']=kelly(rc.get('scen'),rc.get('rr')) if rt in ('Strong Buy','Buy') else 0.0
        strong=sum(1 for v in blocks_b(r).values() if v is not None and pd.notna(v) and v>=60)
        c=3 if (pd.notna(r.score) and r.score>=75 and strong>=3) else (2 if (pd.notna(r.score) and r.score>=65 and strong>=2) else 1)
        rc['conviction']=min(c,2) if r.reliability!='A' else c
    E['rating']=pd.Series({s:recs[s]['rating'] for s in E.index if s in recs}).reindex(E.index)
    # ---------- univers large (colonnes du plus important au moins important)
    cols=['sym','name','sector','industry','zone','country','desc','mcap_usd','rating','score','price','ccy','ret_ytd','ret_1y','ret_3m','pe','fpe','peg','ev_ebitda','ps','pb',
          'fcf_yield','div_yield','gross_m','op_m','net_m','roe','roa','rev_g','eps_g','de','nd_ebitda','current','beta','vol_1y','maxdd_1y','upside_cons','n_analysts',
          'reco_mean','short_pct','insiders','institutions','adv_usd','employees','exp_ret','rr','target_central','stop','t1','trend_d','trend_w','trend_m',
          'b_ratios','b_momentum','b_graph','b_value','b_tech','b_macro','b_sentiment','coverage','reliability','core','port','exchange','website','flags',
          'b_value_b','b_dilution','dilution_12m','f_cash','score_a','rating_a','ret_1d','ret_1w','ret_1m']   # variations courtes : carte du marché (4/12/2026)
    rows=[]
    for s,r in E.iterrows():
        rc=recs.get(s,{})
        v={'sym':s,'name':r.longName,'sector':r.sector,'industry':r.industry,'zone':r.zone,'country':r.country,'desc':(r.longBusinessSummary or '')[:160] if isinstance(r.longBusinessSummary,str) else '',
           'mcap_usd':r.mcap_usd,'rating':rc.get('rating'),'score':r.score,'price':r.price,'ccy':r.ccy,'employees':r.fullTimeEmployees,'exchange':r.get('exchange'),'website':r.website,
           'rr':rc.get('rr'),'stop':rc.get('stop'),'t1':rc.get('t1'),'core':bool(r.core) if 'core' in r else False,'port':s in port_t,'flags':'; '.join(en_list(r['data_flags'])) if isinstance(r['data_flags'],list) else ''}
        for c in cols:
            if c not in v: v[c]=r.get(c)
        rows.append([v[c] for c in cols])
    n1=dump('universe_large.json',{'asof':asof,'cols':cols,'rows':rows})
    # ---------- fiches détaillées (univers serré + portefeuille)
    SECOND=json.load(open(f'{D}/second_source.json')) if os.path.exists(f'{D}/second_source.json') else {}
    fiches={}; charts={}
    # Catalyseurs datés (prochains résultats, dividende) — relus à chaque mise à jour ; une panne n'empêche pas l'export
    try:
        import catalysts
        CAT=catalysts.fetch([s for s in core if s in E.index])
    except Exception as ex: CAT={}; print('ATTENTION catalyseurs non mis à jour :',ex)
    for s in core:
        if s not in E.index: continue
        r=E.loc[s]; rc=recs.get(s,{}); d=deep.get(s,{}) or {}; f=feats.get(s,{}) or {}
        pros,cons=thesis(r,recs)
        fiches[s]={'sym':s,'name':r.longName,'sector':r.sector,'industry':r.industry,'country':r.country,'zone':r.zone,'ccy':r.ccy,'fin_ccy':r.fin,'desc':r.longBusinessSummary,'website':r.website,
          'price':r.price,'mcap_usd':r.mcap_usd,'rating':rc.get('rating'),'why':en_list(rc.get('why')),'note':rc.get('note'),'score':r.score,'coverage':r.coverage,'reliability':r.reliability,
          'blocks':blocks_b(r),'blocks_a':{k:r['b_'+k] for k in W_BLOCKS},'score_a':r.score_a,'rating_a':rc.get('rating_a'),'why_a':en_list(rc.get('why_a')),
          'since':rc.get('since'),'dilution_12m':r.get('dilution_12m'),'model':model_b.NAME,'families':{k[2:]:r[k] for k in r.index if k.startswith('f_')},
          'levels':{'stop':rc.get('stop'),'t1':rc.get('t1'),'t2':rc.get('t2'),'rr':rc.get('rr'),'entry_low':(max([x for x in rc.get('supports',[]) if x<r.price] or [r.price-(r.atr or 0)])),'entry_high':r.price},
          'scenarios':rc.get('scen'),'kelly':rc.get('kelly'),'conviction':rc.get('conviction'),'pros':pros,'cons':cons,
          'value':{'central':r.target_central,'multiples':r.fv_mult,'consensus':r.fv_cons,'dcf':r.fv_dcf_used,'dispersion':r.method_disp,'exp_ret':r.exp_ret,'req_ret':r.req_ret,'alpha':r.alpha_exp,'beta':r.beta},
          'filters':{'piotroski':r.piotroski,'piotroski_detail':d.get('piotroski_detail'),'altman':r.altman,'beneish':r.beneish,'beneish_alert':bool(r.get('beneish_alert') or False),'ok':r.filters_ok},
          'catalysts':CAT.get(s) or {},'checks':[en_check(c) for c in d.get('checks',[])],'sec':d.get('sec'),'second':SECOND.get(s),'flags':en_list(r['data_flags']),'ratios':d.get('ratios',{}),'basis':d.get('basis'),'pe_basis':d.get('pe_basis'),'fcf_adj':d.get('fcf_adj'),'ttm':d.get('ttm'),'history':d.get('history',{}),'trend':d.get('trend',{}),
          'revisions':{'rev_30d':d.get('rev_30d'),'rev_90d':d.get('rev_90d'),'up30':d.get('rev_up30'),'down30':d.get('rev_down30')},'surprises':d.get('surprises'),
          'insider_net_pct':d.get('insider_net_pct'),'inst_change':d.get('inst_change'),'reco_now':d.get('reco_now'),'reco_trend':d.get('reco_trend'),
          'patterns':rc.get('patterns'),'supports':rc.get('supports'),'resistances':rc.get('resistances'),'sr_touches':rc.get('sr_touches'),'tech_fam':rc.get('tech_fam'),'tech_signals':rc.get('tech_signals'),
          'trends':{'d':r.trend_d,'w':r.trend_w,'m':r.trend_m},'perf':{'ytd':r.ret_ytd,'1y':r.ret_1y,'3m':r.ret_3m,'1m':r.ret_1m,'vol':r.vol_1y,'maxdd':r.maxdd_1y,'cvar95':r.cvar95},
          'apt':json.loads(r.apt_betas) if isinstance(r.get('apt_betas'),str) else None,'apt_fit':r.apt_fit,'fiscal_year_end':d.get('fiscal_year_end'),'semiannual':d.get('semiannual'),
          'profile':{k:r.get(k) for k in ['fullTimeEmployees','exchange','averageVolume','beta','trailingPE','forwardPE','priceToBook','enterpriseToEbitda','grossMargins','operatingMargins','profitMargins','returnOnEquity','returnOnAssets','revenueGrowth','earningsGrowth','debtToEquity','currentRatio','quickRatio','totalCash','totalDebt','ebitda','totalRevenue','netIncomeToCommon','freeCashflow','operatingCashflow','dividendYield','payoutRatio','fiftyTwoWeekHigh','fiftyTwoWeekLow','fiftyDayAverage','twoHundredDayAverage','targetMeanPrice','targetHighPrice','targetLowPrice','recommendationMean','recommendationKey','numberOfAnalystOpinions','heldPercentInsiders','heldPercentInstitutions','shortPercentOfFloat','overallRisk','auditRisk','trailingEps','forwardEps','bookValue','sharesOutstanding','mostRecentQuarter','earningsTimestamp']}}
        if 'series' in f: charts[s]=f['series']
    n2=dump('core.json',{'asof':asof,'rf':S['RF'],'erp':ERP,'fiches':fiches})
    # Graphiques répartis en 8 fichiers (chargés à la demande) pour garder un site léger
    n3=0
    for k in range(8):
        n3+=dump(f'charts_{k}.json',{s:v for s,v in charts.items() if sum(map(ord,s))%8==k})
    # ---------- recommandations
    El=E[E.eligible&E.score.notna()]
    buys=E.loc[[s for s in RB['ST']['hold_long'] if s in E.index]].sort_values('score',ascending=False)    # portefeuille modèle (10 lignes)
    shorts=E.loc[[s for s in RB['ST']['hold_short'] if s in E.index]].sort_values('score')                 # liste à éviter (5)
    def card(s):
        r=E.loc[s]; rc=recs[s]; pros,cons=thesis(r,recs)
        return {'sym':s,'name':r.longName,'sector':r.sector,'zone':r.zone,'rating':rc['rating'],'note':rc.get('note'),'score':r.score,'price':r.price,'ccy':r.ccy,
                'target':r.target_central,'exp_ret':(rc.get('scen') or {}).get('expected_return'),'rr':rc.get('rr'),'stop':rc.get('stop'),'t1':rc.get('t1'),
                'conviction':rc.get('conviction'),'kelly':rc.get('kelly'),'pros':pros,'cons':cons,'reliability':r.reliability,'core':bool(r.core),
                'why':en_list(rc.get('why')),'since':rc.get('since'),'mcap_usd':r.mcap_usd,'dilution_12m':r.get('dilution_12m'),'rating_a':rc.get('rating_a'),'score_a':r.get('score_a')}
    vt=lambda k:[{'name':i,'view':a['view'],'momentum_6m':a['mom'],'above_200d':a['above200'],'upside':a['upside'],'n':int(a['n'])} for i,a in views[k].sort_values('comp',ascending=False).iterrows()]
    pact=[]
    for p in port['positions']:
        t=p['ticker']; rc=recs.get(t); r=E.loc[t] if t in E.index else None
        if rc is None:
            pact.append({'sym':t,'name':p['name'],'rating':'Not rated','action':'Review (ETF/ETP — not covered by the stock model)','note':'Leveraged daily ETP: volatility decay makes it unsuitable as a long-term holding.' if 'Lev' in p['name'] else 'Index ETF: tracks the Nasdaq 100 (benchmark).'})
            continue
        act={'Strong Buy':'Add','Buy':'Add / Hold','Hold':'Hold','Reduce':'Do not add — trim first if cash is needed','Sell':'Sell','Short':'Sell','Not rated':'Review'}[rc['rating']]
        pact.append({'sym':t,'name':p['name'],'rating':rc['rating'],'action':act,'score':r.score if r is not None else None,'stop':rc.get('stop'),'t1':rc.get('t1'),'t2':rc.get('t2'),'rr':rc.get('rr'),'why':en_list(rc.get('why')),'rating_a':rc.get('rating_a')})
    regime=S.get('regime') or macro_regime(E)
    dist=El.rating.value_counts().to_dict()
    # Journal des recommandations (track record) : ajout des recos du jour
    tr_path=f'{OUT}/track_record.json'; TR=json.load(open(tr_path)) if os.path.exists(tr_path) else {'entries':[]}
    TR['entries']=[e for e in TR['entries'] if e['date']!=asof]  # une seule photo par date (relance possible le même jour)
    for c in [card(s) for s in list(buys.index)+list(shorts.index)]:
        TR['entries'].append({'date':asof,'sym':c['sym'],'name':c['name'],'rating':c['rating'],'price':c['price'],'target':c['target'],'stop':c['stop']})
    # Ratings des lignes du portefeuille à chaque date (pour repérer les changements)
    TR['portfolio']=[x for x in TR.get('portfolio',[]) if x['date']!=asof]+[{'date':asof,'ratings':{p['ticker']:(recs.get(p['ticker']) or {}).get('rating','Not rated') for p in port['positions']}}]
    n4=dump('track_record.json',TR)
    # Track record (portefeuilles modèles, chaque reco, performance par rating) — date = clôture des cours utilisés
    try:
        import track
        snapdf=pd.DataFrame({'rating':[recs[s]['rating'] if s in recs else 'Not rated' for s in El.index],'score':El.score.values,'price':El.price.values,'ccy':El.ccy.values},index=El.index)
        lc=[card(s) for s in buys.index]; sc_=[card(s) for s in shorts.index]
        xc=[card(s) for s in El.index[El.rating=='Strong Buy'] if s not in buys.index]
        # journal des changements de méthode (idempotent : une seule entrée par texte et par date)
        track.log_change('2026-11-28',"Short rating = the strongest avoid signal (do not buy, sell if held), no longer a short-sale idea (decision of 28 Nov 2026): "
                         "short-selling single stocks risks unlimited losses and borrowing costs, and our short baskets have not been shown to pay off. "
                         "The short basket is still tracked for information. Ratings and scores are unchanged.")
        track.log_change(model_b.SWITCH,"Model switch (decision of 3 Dec 2026): the site now publishes model 'B offensive' — score = 50% momentum + 25% intrinsic "
                         "value (without analyst targets) + 15% share count (buybacks vs issuance) + 10% cash quality; ratings reviewed weekly (Buy from 65, kept "
                         "while ≥ 58); model portfolio = 10 large liquid Buy stocks, no stop or exit target. Chart analysis, technical indicators, the other ratio "
                         "families, macro and sentiment no longer count in the score (still shown on the stock pages). From this date the model portfolio, the "
                         "recommendation records and the rating photos follow the new model; everything before was the former model, which keeps being tracked "
                         "alongside for comparison. Reason: the former model lagged in our tests and live (−20.7% vs −8.3% for the universe from 1 Oct to 27 Nov); "
                         "on survivorship-free US data 1963-2026 the new model's ingredients averaged +17.4% a year vs +12.1% for the market.")
        TRK=track.update(prices_asof,snapdf,fxu,lc,sc_,xc,names=El.longName.to_dict())
        # ancien modèle : photo hebdomadaire de ses ratings (même jour que celle du modèle publié) et bloc de comparaison
        try:
            model_b.snapshot_alt(prices_asof,{s:(track.CODE.get(r,'N'),None if not pd.notna(scores_a.get(s)) else int(round(scores_a[s]))) for s,r in ratings_a.items()})
            TRK['b']=model_b.export(RB,El.longName.to_dict(),[p['ticker'] for p in port['positions']],ratings_a,scores_a)
        except Exception as ex:
            import traceback; traceback.print_exc(); print('ATTENTION comparaison avec l\'ancien modèle non mise à jour :',ex)
        dump('track.json',TRK)
    except Exception as ex:
        import traceback; traceback.print_exc(); print('ATTENTION track record non mis à jour :',ex)  # n'empêche pas la publication des ratings
    # ---------- signal de marché (moyenne 200 jours, demande du 3/12/2026) : alerte d'exposition pour Sacha, sans effet sur le modèle ni le track record
    try:
        import market_signal
        SIG=market_signal.compute(prices_asof); dump('signal.json',SIG); print('INFO',market_signal.summary_fr(SIG))
    except Exception as ex:
        print('ATTENTION signal de marché (moyenne 200 jours) non mis à jour :',ex)
    n5=dump('reco.json',{'asof':asof,'regime':regime,'sectors':vt('sector'),'zones':vt('region_name'),'top_buys':[card(s) for s in buys.index],'top_shorts':[card(s) for s in shorts.index],
             'portfolio_actions':pact,'distribution':dist,'weights':{'blocks':model_b.W_B,'families':W_FAM,'former_blocks':W_BLOCKS},'model':model_b.NAME,'switch':model_b.SWITCH,
             'rules':{'buy_enter':model_b.ENTER,'buy_keep':model_b.EXIT,'n_long':model_b.N_LONG,'mcap_min_usd':model_b.MCAP_MIN,'adv_min_usd':model_b.ADV_MIN},'rf':S['RF'],'erp':ERP})
    # ---------- portefeuille
    import portfolio_opt
    vw={}
    for p in port['positions']:
        rc=recs.get(p['ticker'])
        if rc and rc.get('scen'): vw[p['ticker']]={'exp':rc['scen']['expected_return'],'conv':rc.get('conviction',1)}
    optim=portfolio_opt.run(port,vw,S['RF'])
    for p in port['positions']:
        t=p['ticker']; rc=recs.get(t,{}); r=E.loc[t] if t in E.index else None
        # niveaux convertis en euros (le tableau du portefeuille est en €) : facteur = cours en € / cours en devise de cotation
        fxe=(p['price_eur']/r.price) if r is not None and r.price and np.isfinite(r.price) else None
        eur=lambda v: (v*fxe) if (v is not None and fxe and np.isfinite(v)) else None
        p.update({'rating':rc.get('rating','Not rated'),'score':None if r is None else r.score,'stop':eur(rc.get('stop')),'t1':eur(rc.get('t1')),'t2':eur(rc.get('t2')),'rr':rc.get('rr'),
                  'sector':None if r is None else r.sector,'zone':None if r is None else r.zone,'country':None if r is None else r.country,'ccy_exposure':'USD' if p['yf_ccy']=='USD' else 'EUR',
                  'ret_1m':None if r is None else r.ret_1m,'ret_ytd':None if r is None else r.ret_ytd,'trend_w':None if r is None else r.trend_w,'kelly':rc.get('kelly'),'conviction':rc.get('conviction'),
                  'exit_estimate':eur(rc.get('t2') or rc.get('t1'))})
    port['optimization']=optim
    n6=dump('portfolio.json',port)
    # Top-down niveaux 1 et 2 (valorisation du marché, prime de risque, Gordon, secteurs vs historique, value / growth, révisions) — affichage seul
    try:
        import topdown
        dump('topdown.json',topdown.build(E,deep))
    except Exception as ex: print('ATTENTION top-down non mis à jour :',ex)
    n7=dump('markets.json',json.load(open(f'{D}/markets.json')))
    # indices de référence sur 13 mois (graphique « performance cumulée » des notes de recherche, 4/12/2026)
    try:
        import yfinance as yf
        bx=yf.download(['^GSPC','ACWI'],period='13mo',auto_adjust=True,progress=False)['Close'].dropna(how='all')
        dump('bench.json',{'d':[str(x.date()) for x in bx.index],'spx':[None if pd.isna(v) else round(float(v),2) for v in bx['^GSPC']],
                           'acwi':[None if pd.isna(v) else round(float(v),2) for v in bx['ACWI']],'names':{'spx':'S&P 500','acwi':'MSCI ACWI (world)'}})
    except Exception as ex: print('ATTENTION indices de référence (bench.json) non mis à jour :',ex)
    n8=dump('news.json',json.load(open(f'{D}/news.json')))
    meta={'asof':asof,'prices_asof':prices_asof,'model':model_b.NAME,'generated':dt.datetime.now().isoformat(timespec='minutes'),'counts':{'large':int(E.eligible.sum()),'core':len(fiches),'portfolio':len(port['positions'])},
          'log':S['log'],'sizes_kb':{k:round(v/1024) for k,v in zip(['universe_large','core','charts_core','track_record','reco','portfolio','markets','news'],[n1,n2,n3,n4,n5,n6,n7,n8])}}
    dump('meta.json',meta); print(json.dumps(meta['sizes_kb']),meta['counts'])
