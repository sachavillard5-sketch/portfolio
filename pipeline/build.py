"""Pipeline complet : base large -> cours -> caractéristiques -> scores -> univers serré (analyse approfondie)
-> ratings -> portefeuille -> fichiers du site. Chaque étape écrit ses contrôles dans data/meta.json."""
import json, os, sys, time, math, datetime as dt, warnings
import numpy as np, pandas as pd, yfinance as yf
from concurrent.futures import ProcessPoolExecutor, ThreadPoolExecutor
warnings.filterwarnings('ignore')
from rating import *
from features import price_features
from scoring import score_all, finalize, dcf_value, fix_mcap, reprice, revalue_deep
D='../data'; TODAY=dt.date.today()
ZONE={'us':'North America','ca':'North America','gb':'Europe','fr':'Europe','de':'Europe','it':'Europe','es':'Europe','nl':'Europe','ch':'Europe','se':'Europe','dk':'Europe',
 'no':'Europe','fi':'Europe','be':'Europe','at':'Europe','pt':'Europe','ie':'Europe','pl':'Europe','gr':'Europe','jp':'Japan','hk':'China & Hong Kong','cn':'China & Hong Kong',
 'tw':'Taiwan & Korea','kr':'Taiwan & Korea','in':'India','au':'Australia & NZ','nz':'Australia & NZ','sg':'ASEAN','id':'ASEAN','th':'ASEAN','my':'ASEAN','ph':'ASEAN',
 'br':'Latin America','mx':'Latin America','cl':'Latin America','za':'Middle East & Africa','sa':'Middle East & Africa','il':'Middle East & Africa','tr':'Middle East & Africa',
 'qa':'Middle East & Africa','ae':'Middle East & Africa'}
LOG=[]
def log(m): print(time.strftime('%H:%M:%S'),m,flush=True); LOG.append(m)
def num(x):
    try:
        v=float(x); return v if np.isfinite(v) else np.nan
    except Exception: return np.nan

# Bornes de plausibilité (la valeur est neutralisée et signalée) — appliquées aussi aux ratios de l'analyse approfondie (audit du 2/10/2026 :
# un P/E de 1 056 calculé depuis les comptes, ex. Palo Alto, échappait à la borne appliquée à la fiche Yahoo)
BOUNDS=[('pe',lambda x:x>1000,'P/E > 1000'),('ev_ebitda',lambda x:x>200,'EV/EBITDA > 200'),('ps',lambda x:x>100,'P/S > 100'),
        ('gross_m',lambda x:x.abs()>1,'Marge brute > 100 %'),('net_m',lambda x:x.abs()>5,'Marge nette aberrante'),('fcf_yield',lambda x:x.abs()>1,'Rendement FCF > 100 %'),
        ('de',lambda x:x>50,'Dette/FP > 50x')]
# ------------------------------------------------------------------ 1. Base large
def load_base(fx):
    rows=[]
    for l in open(f'{D}/universe_info.jsonl'):
        x=json.loads(l)
        if x.get('error'): continue
        rows.append(x)
    df=pd.DataFrame(rows).drop_duplicates('symbol',keep='last')
    df['ccy']=df['currency']; df['fin']=df['financialCurrency'].fillna(df['currency'])
    df=df[df.ccy.isin(fx.keys())&df.fin.isin(fx.keys())].copy()
    df['fx_usd']=df.ccy.map(fx); df['fx_q2f']=df.ccy.map(fx)/df.fin.map(fx)
    df['price']=df['currentPrice'].map(num); df['shares']=df['sharesOutstanding'].map(num)
    df['mcap_quote']=df.price*df.shares
    # contrôle : capitalisation Yahoo vs cours x actions (détecte les pence/centimes)
    ratio=df['marketCap'].map(num)/df['mcap_quote']
    df['flag_mcap']=~ratio.between(0.85,1.18)&ratio.notna()
    df['mcap_usd']=df.mcap_quote*df.fx_usd; df['mcap_fin']=df.mcap_quote*df.fx_q2f
    df['adv_usd']=df['averageVolume'].map(num)*df.price*df.fx_usd
    df['ebitda_yahoo']=df['ebitda'].map(num)  # valeur brute de la fiche (la colonne ebitda est remplacée par l'analyse approfondie dans l'univers serré)
    for a,b in [('total_debt','totalDebt'),('total_cash','totalCash'),('ebitda','ebitda'),('revenue','totalRevenue'),('net_income','netIncomeToCommon'),
                ('fcf','freeCashflow'),('ocf','operatingCashflow')]: df[a]=df[b].map(num)
    df['ev_fin']=df.mcap_fin+df.total_debt.fillna(0)-df.total_cash.fillna(0)
    df['ev_ebitda']=(df.ev_fin/df.ebitda).where(df.ebitda>0)
    df['ps']=(df.mcap_fin/df.revenue).where(df.revenue>0)
    df['pe']=(df.mcap_fin/df.net_income).where(df.net_income>0)
    te,fe=df['trailingEps'].map(num),df['forwardEps'].map(num)
    df['fpe']=(df.pe*te/fe).where((te>0)&(fe>0)&df.pe.notna())
    df['peg']=df['trailingPegRatio'].map(num).where(lambda s:(s>0)&(s<10))
    bv=df['bookValue'].map(num)*df.shares  # recalculé par fix_mcap avec le nombre d'actions économique
    df['pb']=(df.mcap_fin/bv).where(bv>0)
    df['fcf_yield']=df.fcf/df.mcap_fin; df['earn_yield']=df.net_income/df.mcap_fin
    # Marges : Yahoo met 0 exactement quand la donnée manque (marge brute des banques, 915 cas ; marge nette 492 ; opérationnelle 239)
    # -> 0 = manquant. Marge nette = résultat / CA (mêmes montants que le P/E et le P/S) ; « profitMargins » de Yahoo est incohérent avec ses
    # propres montants dans 340 cas (> 5 points, ex. Sony −1,7 % au lieu de 8,8 %) — audit du 2/10/2026.
    df['gross_m']=df['grossMargins'].map(num).replace(0,np.nan); df['op_m']=df['operatingMargins'].map(num).replace(0,np.nan)
    df['net_m']=(df.net_income/df.revenue).where(df.revenue>0).fillna(df['profitMargins'].map(num).replace(0,np.nan))
    df['roe']=df['returnOnEquity'].map(num); df['roa']=df['returnOnAssets'].map(num)
    df['rev_g']=df['revenueGrowth'].map(num); df['eps_g']=df['earningsGrowth'].map(num); df['eps_qg']=df['earningsQuarterlyGrowth'].map(num)
    df['fcf_ni']=(df.fcf/df.net_income).where(df.net_income>0); df['ocf_ni']=(df.ocf/df.net_income).where(df.net_income>0)
    df['de']=df['debtToEquity'].map(num)/100; df['nd_ebitda']=((df.total_debt.fillna(0)-df.total_cash.fillna(0))/df.ebitda).where(df.ebitda>0)
    df['current']=df['currentRatio'].map(num); df['quick']=df['quickRatio'].map(num)
    dy=df['dividendYield'].map(num); df['div_yield']=(dy/100).where(dy.notna(),0)  # Yahoo publie le rendement en %
    df['payout']=df['payoutRatio'].map(num); df['beta']=df['beta'].map(num)
    df['target_mean']=df['targetMeanPrice'].map(num); df['target_low']=df['targetLowPrice'].map(num); df['target_high']=df['targetHighPrice'].map(num)
    df['n_analysts']=df['numberOfAnalystOpinions'].map(num).fillna(0); df['reco_mean']=df['recommendationMean'].map(num)
    df['upside_cons']=(df.target_mean/df.price-1).where(df.n_analysts>=3)
    df['short_pct']=df['shortPercentOfFloat'].map(num); df['insiders']=df['heldPercentInsiders'].map(num); df['institutions']=df['heldPercentInstitutions'].map(num)
    df['zone']=df.region.map(ZONE).fillna('Other'); df['region_name']=df['zone']
    df=fix_mcap(df)
    # Contrôles de plausibilité (la donnée aberrante est neutralisée et signalée)
    flags={}
    yev=df['enterpriseToEbitda'].map(num)
    disc=((yev/df.ev_ebitda-1).abs()>0.25)&yev.notna()&df.ev_ebitda.notna()
    for col,f,msg in BOUNDS:
        cond=f(df[col])
        for s in df.index[cond.fillna(False)]: flags.setdefault(s,[]).append(msg)
        df.loc[cond.fillna(False),col]=np.nan
    for s in df.index[disc]: flags.setdefault(s,[]).append('EV/EBITDA Yahoo incohérent (devise) — recalculé')
    for s in df.index[df.flag_mcap]: flags.setdefault(s,[]).append('Capitalisation Yahoo ≠ cours × actions — recalculée')
    df['data_flags']=[flags.get(i,[]) for i in df.index]
    sev=df.price.isna()|df.shares.isna()|(df.revenue.isna()&df.net_income.isna()&df.ebitda.isna())
    df['reliability']=np.where(sev|(df['data_flags'].map(len)>=3),'C','B')
    # Fonds hors univers noté (3/12/2026) : un modèle de sélection d'actions ne note que des sociétés.
    #  - ni secteur ni industrie : ETF (ex. iShares NAFTRAC, entré dans le top 10) ou doublon de cotation à Londres « 0xxx.L »
    #    d'une action déjà présente par sa cotation principale (BELIMO, Siemens Healthineers, Knorr-Bremse) ;
    #  - fonds fermés : « Asset Management » avec « Fund » ou « Muni… » dans le nom (sauf « Fund Management » : Jupiter est une société).
    sec_=df['sector'].fillna('').astype(str).str.strip(); ind_=df['industry'].fillna('').astype(str).str.strip(); nm_=df['longName'].fillna('').astype(str)
    fund=((sec_=='')&(ind_==''))|((ind_=='Asset Management')&nm_.str.contains(r'\bFund\b|\bMuni',case=False,regex=True)
                                   &~nm_.str.contains(r'Funds? Management',case=False,regex=True))
    df['eligible']=(df.mcap_usd>=3e8)&(df.adv_usd>=2e6)&(df.reliability!='C')&~fund
    # raison d'exclusion (4/12/2026) : le modèle B fait sortir aussitôt une ligne détenue qui quitte l'univers pour l'une d'elles
    df['excl']=np.select([fund,df.reliability=='C',~(df.mcap_usd>=3e8),~(df.adv_usd>=2e6)],['fund','data quality','size','liquidity'],'')
    log(f'Base large : {len(df)} sociétés lues, {int(df.eligible.sum())} éligibles (≥300 M$ et ≥2 M$/jour, hors {int(fund.sum())} fonds et lignes sans secteur), {int((df["data_flags"].map(len)>0).sum())} avec au moins une correction')
    return df.set_index('symbol',drop=False)

# ------------------------------------------------------------------ 2. Cours
def download_prices(symbols, period='2y', chunk=60):
    out={}
    for k in range(0,len(symbols),chunk):
        part=symbols[k:k+chunk]
        for attempt in range(6):
            try:
                d=yf.download(part,period=period,auto_adjust=True,progress=False,group_by='ticker',threads=True)
                break
            except Exception as e:
                time.sleep(30*(attempt+1)); d=None
        if d is None: continue
        for s in part:
            try:
                x=d[s] if len(part)>1 else d
                x=x.dropna(subset=['Close'])  # jours fériés locaux (ex. Golden Week en Chine) : lignes sans cours retirées
                if len(x)>=130:
                    x.index=pd.to_datetime(x.index).tz_localize(None)
                    out[s]=x[['Open','High','Low','Close','Volume']]
            except Exception: pass
        if k//chunk%10==0: log(f'  cours : {min(k+chunk,len(symbols))}/{len(symbols)}')
        time.sleep(1.0)
    return out

# Clôtures absentes chez Yahoo au moment de la mise à jour (4h40 à Dubaï) : le 2/10/2026, 36 des 37 actions européennes de l'univers
# serré n'avaient pas encore la barre quotidienne de la veille et étaient notées sur l'avant-veille. On reconstitue la séance manquante
# à partir des barres horaires (≥ 4 barres : ouverture, plus haut, plus bas, dernier cours, volume cumulé), comme pour le portefeuille.
APAC=('.T','.HK','.SS','.SZ','.KS','.KQ','.TW','.TWO','.AX','.NZ','.SI','.BO','.NS','.JK','.BK','.KL')
def fill_stale(P, today=None, chunk=60):
    today=pd.Timestamp(today or TODAY)
    exp=pd.bdate_range(end=today-pd.Timedelta(days=1),periods=1)[0]   # dernière séance attendue : jour ouvré précédent
    stale=[s for s,x in P.items() if len(x) and x.index[-1]<exp and (exp-x.index[-1]).days<=6]
    filled=[]
    for k in range(0,len(stale),chunk):
        part=stale[k:k+chunk]; h=None
        for attempt in range(3):
            try: h=yf.download(part,period='5d',interval='60m',auto_adjust=True,progress=False,group_by='ticker',threads=True); break
            except Exception: time.sleep(20*(attempt+1))
        if h is None or h.empty: continue
        for s in part:
            try:
                x=(h[s] if len(part)>1 else h).dropna(subset=['Close'])
                if x.empty: continue
                idx=x.index.tz_convert('UTC').tz_localize(None) if x.index.tz is not None else x.index
                if s.endswith(APAC): idx=idx+pd.Timedelta(hours=9)   # séances asiatiques à cheval sur minuit UTC (Sydney, Wellington)
                day=pd.DatetimeIndex(idx.normalize()); last=P[s].index[-1]; c0=float(P[s].Close.iloc[-1]); rows=[]
                # Volume : les barres horaires n'incluent pas les enchères de clôture (test du 3/10/2026 : ≈ 65 % du volume quotidien
                # en Europe). On recale avec le rapport horaire / quotidien des séances précédentes du même titre (médiane).
                vr=[float(g.Volume.sum())/float(P[s].at[d,'Volume']) for d,g in x.groupby(day)
                    if d<=last and d in P[s].index and len(g)>=4 and float(P[s].at[d,'Volume'])>0]
                kv=float(np.median(vr)) if vr else 1.0
                if not (0.2<=kv<=1.5): kv=1.0
                for d,g in x.groupby(day):
                    if d<=last or d>exp or len(g)<4: continue
                    c=float(g.Close.iloc[-1])
                    if not (0.6<c/c0<1.67): continue   # saut anormal : on garde la clôture précédente (contrôle des sauts > 40 % ailleurs)
                    rows.append((d,[float(g.Open.iloc[0]),float(g.High.max()),float(g.Low.min()),c,float(g.Volume.sum())/kv])); c0=c
                if rows:
                    add=pd.DataFrame([r for _,r in rows],index=pd.DatetimeIndex([d for d,_ in rows]),columns=['Open','High','Low','Close','Volume'])
                    P[s]=pd.concat([P[s],add]); filled.append(s)
            except Exception: pass
        time.sleep(1.0)
    return P,filled,stale,exp

def closed_only(x):
    """Exclut la bougie du jour tant que la séance n'est pas close (règle validée)."""
    if len(x) and x.index[-1].date()>=TODAY: return x.iloc[:-1]
    return x

def _feat(args):
    s,x,keep=args
    try: return s,price_features(x,keep_series=keep)
    except Exception as e: return s,None

# ------------------------------------------------------------------ 3. Univers serré : analyse approfondie
def deep_all(df, syms):
    from deep import analyse
    res={}
    def one(s):
        r=df.loc[s]
        base={'marketCap':r.mcap_quote,'fx_quote_to_fin':r.fx_q2f,'country':r.country,'financialCurrency':r.fin}
        for a in range(4):
            try:
                ph=PRICES.get(s); ph=None if ph is None else ph['Close']
                o=analyse(s,base,ph)
                if o.get('error') and a<3: time.sleep(20*(a+1)); continue  # réponse vide = souvent une limite Yahoo : on réessaie
                return s,o
            except Exception as e:
                time.sleep(15*(a+1))
        return s,{'symbol':s,'error':'échec'}
    from watchdog import run_bounded
    # au plus 3 analyses simultanées ; une analyse bloquée plus de 8 min est abandonnée (notée en échec)
    for k,(s,o) in enumerate(run_bounded(one,syms,workers=3,timeout=480,on_timeout=lambda s:(s,{'symbol':s,'error':'délai dépassé'}))):
        res[s]=o
        if k%50==0: log(f'  analyse approfondie : {k}/{len(syms)}')
    return res

# ------------------------------------------------------------------ 3b. Intégration de l'analyse approfondie (réutilisée par les contrôles)
# Ratios de l'analyse approfondie qui remplacent ceux de la fiche Yahoo pour l'univers serré — uniquement quand la DÉFINITION est la même
# (sinon le classement par percentile mélangerait deux définitions entre univers serré et base large). Audit du 2/10/2026 : retirés
#  - fcf_yield, fcf_ni : FCF des comptes (flux opérationnel − capex) ≠ « freeCashflow » de la fiche Yahoo (FCF « levered » S&P, médiane 0,73x) ;
#  - rev_g : croissance annuelle des comptes ≠ « revenueGrowth » Yahoo (dernier trimestre sur un an).
# Le FCF des comptes reste utilisé pour le DCF et affiché sur la fiche (ratios détaillés).
DEEP_MAP={'pe':'val_pe','ps':'val_ps','pb':'val_pb','ev_ebitda':'val_ev_ebitda','earn_yield':'val_earn_yield','gross_m':'prof_gross_m',
          'op_m':'prof_op_m','net_m':'prof_net_m','roe':'prof_roe','roa':'prof_roa','de':'solv_de','nd_ebitda':'solv_netdebt_ebitda','current':'liq_current','quick':'liq_quick',
          'ocf_ni':'cash_ocf_ni'}
def integrate_deep(df, deep, SECOND, RF_LONG):
    for s,d in deep.items():
        if not d or d.get('error'): continue
        R=d['ratios']; r=df.loc[s]
        for a,bk in DEEP_MAP.items():
            v=R.get(bk)
            if v is not None and np.isfinite(v):
                bd=next((x for x in BOUNDS if x[0]==a),None)
                if bd is not None and bool(bd[1](pd.Series([v])).iloc[0]):
                    df.at[s,a]=np.nan
                    if bd[2] not in (df.at[s,'data_flags'] or []): df.at[s,'data_flags']=list(df.at[s,'data_flags'] or [])+[bd[2]]
                else:
                    df.at[s,a]=v
                    if bd is not None and bd[2] in (df.at[s,'data_flags'] or []):  # valeur de la fiche Yahoo écartée, remplacée par celle des comptes
                        df.at[s,'data_flags']=[m for m in df.at[s,'data_flags'] if m!=bd[2]]
        # montants 12 mois des comptes (même base que les ratios ci-dessus) pour la valeur par multiples (rating.fair_values)
        T=d.get('ttm') or {}
        for a,bk in (('revenue','revenue'),('net_income','net_income_pe'),('ebitda','ebitda')):
            v=T.get(bk)
            if v is not None and np.isfinite(v): df.at[s,a]=v
        df.at[s,'rev_30d']=d.get('rev_30d',np.nan) if d.get('rev_30d') is not None else np.nan
        su=d.get('surprises') or []; df.at[s,'surprise_avg']=float(np.mean(su)) if su else np.nan
        for k in ['insider_net_pct','inst_change','reco_trend']:
            v=d.get(k); df.at[s,k]=float(v) if v is not None and np.isfinite(v) else np.nan
        # historique propre : percentile de la dernière valeur dans son historique ; tendance
        H=d.get('history',{}); hs=[]
        for k,hb in [('marge_brute',True),('marge_op',True),('marge_nette',True),('roe',True),('rotation_actifs',True),('pe',False)]:
            v=[x for x in H.get(k,[]) if x is not None]
            if len(v)>=3:
                last=v[-1]; p=sum(1 for x in v if x<=last)/len(v)*100
                hs.append(p if hb else 100-p+100/len(v))
        df.at[s,'hist_score']=float(np.mean(hs)) if hs else np.nan
        tr=d.get('trend',{}); df.at[s,'trend_score']=float(np.mean([(v+1)*50 for v in tr.values()])) if tr else np.nan
        fin=r.sector in FIN_SECTORS
        p_,a_,b_=d.get('piotroski'),d.get('altman'),d.get('beneish')
        df.at[s,'piotroski']=p_ if p_ is not None else np.nan; df.at[s,'altman']=a_ if a_ is not None else np.nan; df.at[s,'beneish']=b_ if b_ is not None else np.nan
        fok,balert=accounting_filters(p_,a_,b_,fin)  # Beneish = alerte seule (rating.accounting_filters)
        df.at[s,'filters_ok']=fok; df.at[s,'beneish_alert']=balert
        ch=d.get('checks',[]); bad=sum(1 for c in ch if c.get('ok') is False)
        sec=d.get('sec') or {}
        ss=SECOND.get(s,{})  # vérification manuelle par une seconde source (stockanalysis.com) pour les sociétés hors US
        ss_ok=ss.get('revenue_ok') and ss.get('net_income_ok') and ss.get('fiscal_year_end')==d.get('fiscal_year_end')
        if ((sec.get('revenue_ok') and sec.get('net_income_ok')) or ss_ok) and bad==0: rel='A'
        elif bad>=2: rel='C'
        else: rel='B'
        df.at[s,'reliability']=rel
        df.at[s,'fv_dcf']=dcf_value(df.loc[s],d,RF_LONG)
        # notes de l'analyse approfondie : remplacées (pas empilées) quand on réintègre, ex. rescore.py
        fl=[m for m in (df.at[s,'data_flags'] or []) if not (isinstance(m,str) and (m.startswith('Trimestre au ') or m.startswith('Trimestres publiés incohérents')))]
        for nk in ('lag_note','q_note'):
            ln=(d.get('basis') or {}).get(nk)
            if ln and ln not in fl: fl.append(ln)
        df.at[s,'data_flags']=fl
    return df

# ------------------------------------------------------------------ main
if __name__=='__main__':
    T0=time.time()
    fx=json.load(open(f'{D}/fx_usd.json'))
    df=load_base(fx)
    POS=json.load(open('positions.json'))['positions']
    port_syms=[p['ticker'] for p in POS if p['type']=='Stock']
    missing=[s for s in port_syms if s not in df.index]
    if missing: log(f'Lignes du portefeuille absentes de la base (cotation non principale) ajoutées : {missing}')
    # Les lignes absentes sont ajoutées à partir de leur fiche Yahoo
    if missing:
        sys.argv=['x']; import subprocess
        json.dump([{'symbol':s,'region':'us' if '.' not in s else ('it' if s.endswith('.MI') else 'nl'),'exchange':'','mcap_usd':0} for s in missing],open(f'{D}/port_missing.json','w'))
        subprocess.run(['python3','collect_info.py',f'{D}/port_missing.json',f'{D}/universe_info.jsonl'],capture_output=True)
        df=load_base(fx)
    df.loc[df.symbol.isin(port_syms),'eligible']=True
    # Évite les doublons : si la ligne détenue n'est pas la cotation principale, l'autre cotation de la même société sort de la base
    import re,unicodedata
    def nrm(n):
        n=unicodedata.normalize('NFKD',str(n or '')).encode('ascii','ignore').decode().lower()
        n=re.sub(r'\b(inc|corp|corporation|co|ltd|limited|plc|sa|ag|nv|se|spa|ab|holding|holdings|group|the|company|manufacturing)\b','',n)
        return re.sub(r'[^a-z0-9]','',n)
    key=df['longName'].map(nrm)
    for s in port_syms:
        if s in df.index:
            mc=df['mcap_usd']; dup=(key==key[s])&(df.index!=s)&((mc/mc[s]).between(0.5,2.0))  # même nom ET même taille (évite les homonymes)
            if dup.any(): log(f'Doublon retiré pour {s} : {list(df.index[dup])}'); df.loc[dup,'eligible']=False; df.loc[dup,'excl']='duplicate listing'
    if os.environ.get('TEST'):
        df=df[df.index.isin(list(df.index[:int(os.environ['TEST'])])+port_syms)]; log(f'MODE TEST : {len(df)} sociétés')
    elig=df.index[df.eligible].tolist()
    # Cours (2 ans) + facteurs macro
    global PRICES
    PRICES=download_prices(elig)
    miss=[s for s in port_syms if s in elig and s not in PRICES]
    if miss:
        time.sleep(20); PRICES.update(download_prices(miss,chunk=5)); log(f'Relance des cours pour {miss}')
    PRICES={s:closed_only(x) for s,x in PRICES.items()}
    log(f'Cours obtenus pour {len(PRICES)}/{len(elig)} sociétés')
    try:
        PRICES,fl,st,exp=fill_stale(PRICES)
        json.dump({'date':str(TODAY),'expected_session':str(exp.date()),'stale':len(st),'filled':len(fl),'examples':fl[:20]},open(f'{D}/filled_closes.json','w'))
        log(f'Clôtures du {exp.date()} absentes chez Yahoo : {len(st)} sociétés, {len(fl)} complétées par la cotation horaire (les autres : pas de séance ou pas d\'échange)')
    except Exception as e: log(f'Clôtures manquantes non complétées : {e}')
    df,nr,nk=reprice(df,PRICES); log(f'Cours recalés sur la dernière clôture : {nr} sociétés ({nk} écarts > ×2 conservés et signalés)')
    # Alertes de qualité des données (règle n°1) : comptes anciens, sauts de cours, écarts d'une semaine sur l'autre — affichées, sans effet sur le score
    import datacheck as DC
    try:
        el=df.loc[df.eligible]; A1=DC.stale(el,TODAY); A2=DC.price_jumps(PRICES); A3,nw=DC.week_over_week(el,f'{D}/fund_prev.json',TODAY)
        for A in (A1,A2,A3):
            for s,m in A.items():
                if s in df.index: df.at[s,'data_flags']=list(df.at[s,'data_flags'] or [])+[m]
        json.dump({'date':str(TODAY),'stale':len(A1),'price_jumps':len(A2),'week_over_week':len(A3),'week_compared':nw,
                   'examples':{'stale':list(A1)[:10],'price_jumps':list(A2)[:10],'week_over_week':list(A3)[:10]}},open(f'{D}/data_alerts.json','w'))
        log(f'Alertes de données : {len(A1)} comptes anciens, {len(A2)} sauts de cours > 40 %, {len(A3)} écarts anormaux sur une semaine ({nw} sociétés comparées)')
    except Exception as e: log(f'Alertes de données non calculées : {e}')
    keep=set(port_syms)
    with ProcessPoolExecutor(4) as ex:
        feats=dict(ex.map(_feat,[(s,x,s in keep) for s,x in PRICES.items()],chunksize=20))
    feats={s:f for s,f in feats.items() if f}
    log(f'Caractéristiques de prix calculées pour {len(feats)} sociétés')
    for col in ['mom12_1','mom6_1','mom_riskadj','dist_52wh','above_sma200','ret_ytd','ret_1y','ret_1d','ret_1w','ret_1m','ret_3m','vol_1y','maxdd_1y','cvar95','atr','rsi',
                'g_mtf','g_pattern','g_sr','g_channel','g_div','tech_score','trend_d','trend_w','trend_m']:
        df[col]=df.symbol.map(lambda s:feats.get(s,{}).get(col,np.nan))
    df['eligible']=df.eligible&df.symbol.isin(feats.keys())
    json.dump({s:r for s,r in df.loc[~df.eligible,'excl'].items() if r},open(f'{D}/excluded.json','w'))   # sans cours = trou de données, non listé
    RF=0.04
    try: RF=float(yf.Ticker('^IRX').history(period='5d')['Close'].iloc[-1])/100
    except Exception: pass
    globals()['RF']=RF
    RF_LONG=0.045
    try: RF_LONG=float(yf.Ticker('^TNX').history(period='5d')['Close'].iloc[-1])/100
    except Exception: pass
    # Étape 1 du top-down : régime macro (marché + FRED) -> table secteur × phase et orientation des sensibilités macro
    import regime as RG
    try:
        REGIME=RG.compute(universe_diffusion=float(df.loc[df.eligible,'above_sma200'].mean()))
        log(f"Régime macro : {REGIME['phase']} (croissance {REGIME['signals']['growth']:+d}, inflation {REGIME['signals']['inflation']:+d}, jauge de risque {REGIME['risk_gauge']:.0f})")
    except Exception as e:
        REGIME=None; log(f'Régime macro non calculé : {e}')
    # top-down niveau 2 : inclinaison value / growth (2 % du score, décision du 2/10/2026) ; en cas d'échec de la source, inclinaison neutre
    if REGIME is not None:
        try:
            import topdown
            REGIME['style']=topdown.style_signal()
            log(f"Style : écart value / growth {REGIME['style']['spread']:.1f}x ({REGIME['style']['percentile']*100:.0f}e percentile depuis 1927) -> signal {REGIME['style']['signal']:+.2f} (+1 = value)")
        except Exception as e: log(f'Style value / growth non calculé (inclinaison neutre) : {e}')
    E,views=score_all(df,RF,REGIME)
    log(f'Scores préliminaires : {E.score.notna().sum()} sociétés')
    # Univers serré = top 5 % des scores de l'ancien modèle + 150 meilleurs scores du modèle publié (B offensif, 3/12/2026) parmi les grandes
    # sociétés liquides (le vivier de son portefeuille modèle : fiche complète, filtres comptables, seconde source) + portefeuille
    thr=E.score.quantile(0.95)
    core_b=set()
    try:
        import model_b
        sb=model_b.scores(E,RF).score_b
        inv=[s for s in sb.index if model_b.investable(s,E)]
        core_b=set(sb.reindex(inv).dropna().nlargest(150).index)
    except Exception as e: log(f'ATTENTION univers serré : scores B offensif non calculés ({e}) — ancien critère seul')
    core=sorted(set(E.index[(E.score>=thr)&(E.coverage>=0.6)])|core_b|set(s for s in port_syms if s in E.index))
    log(f'Univers serré : {len(core)} sociétés (seuil score {thr:.1f} ; {len(core_b)} meilleurs scores B offensif parmi les grandes sociétés liquides)')
    MODE=os.environ.get('MODE','full')
    SECOND=json.load(open(f'{D}/second_source.json')) if os.path.exists(f'{D}/second_source.json') else {}
    cache_p=f'{D}/deep_cache.json'; cache=json.load(open(cache_p)) if os.path.exists(cache_p) else {}
    from deep import DEEP_VERSION  # une analyse calculée avec une ancienne méthode est recalculée (v2 du 2/10/2026 : 12 mois glissants, EBIT opérationnel)
    fresh={s:c['data'] for s,c in cache.items() if s in core and MODE=='daily' and (TODAY-dt.date.fromisoformat(c['date'])).days<7 and not c['data'].get('error') and c['data'].get('version')==DEEP_VERSION}
    fresh={s:revalue_deep(d,df.at[s,'mcap_fin']) for s,d in fresh.items()}  # ratios de valorisation recalés sur le cours du jour
    todo=[s for s in core if s not in fresh]
    log(f'Analyse approfondie : {len(todo)} à calculer, {len(fresh)} réutilisées du cache (< 7 jours)')
    deep={**fresh,**deep_all(df,todo)}
    for s in todo:
        if deep.get(s) and not deep[s].get('error'): cache[s]={'date':str(TODAY),'data':deep[s]}
    json.dump(cache,open(cache_p,'w'),default=lambda o: None if isinstance(o,float) and not np.isfinite(o) else str(o))
    json.dump(deep,open(f'{D}/deep_raw.json','w'),default=lambda o: None if isinstance(o,float) and not np.isfinite(o) else str(o))
    # Intégration des données approfondies
    df['core']=df.symbol.isin(core)
    for c in ['rev_30d','surprise_avg','insider_net_pct','inst_change','reco_trend','hist_score','trend_score','fv_dcf','apt_fit']: df[c]=np.nan
    df['apt_betas']=None
    df['filters_ok']=None; df['beneish_alert']=False; df['piotroski']=np.nan; df['altman']=np.nan; df['beneish']=np.nan
    df=integrate_deep(df,deep,SECOND,RF_LONG)
    # APT : sensibilités aux taux, au pétrole et au dollar (rendements hebdo sur 2 ans)
    try:
        fac=yf.download(['^TNX','BZ=F','DX-Y.NYB','^GSPC'],period='2y',progress=False)['Close'].ffill().resample('W').last()
        fr=pd.DataFrame({'rate':fac['^TNX'].diff(),'oil':fac['BZ=F'].pct_change(),'usd':fac['DX-Y.NYB'].pct_change(),'mkt':fac['^GSPC'].pct_change()}).dropna()
        dirs={'rate':np.sign(fac['^TNX'].iloc[-1]-fac['^TNX'].iloc[-14]),'oil':np.sign(fac['BZ=F'].iloc[-1]-fac['BZ=F'].iloc[-14]),'usd':np.sign(fac['DX-Y.NYB'].iloc[-1]-fac['DX-Y.NYB'].iloc[-14]),'mkt':0}
        if REGIME: dirs.update(REGIME['dirs'])  # orientation donnée par le régime (inflation -> taux, appétit pour le risque -> bêta marché)
        betas={}
        for s in core:
            x=PRICES.get(s)
            if x is None: continue
            y=x['Close'].resample('W').last().pct_change().reindex(fr.index).dropna()
            if len(y)<60: continue
            Xm=np.column_stack([np.ones(len(y)),fr.loc[y.index,['mkt','rate','oil','usd']].values]); bt=np.linalg.lstsq(Xm,y.values,rcond=None)[0]
            betas[s]=dict(zip(['mkt','rate','oil','usd'],bt[1:]))
        Bt=pd.DataFrame(betas).T; Z=(Bt-Bt.mean())/Bt.std()
        fit=50+15*(Z['rate']*dirs['rate']+Z['oil']*dirs['oil']+Z['usd']*dirs['usd']+Z['mkt']*dirs['mkt'])
        for s,v in fit.clip(0,100).items(): df.at[s,'apt_fit']=v
        for s,bb in betas.items(): df.at[s,'apt_betas']=json.dumps({k:round(float(v),4) for k,v in bb.items()})
        APT_DIRS={k:int(v) for k,v in dirs.items()}
    except Exception as e:
        APT_DIRS={}; log(f'APT non calculé : {e}')
    from scoring import apply_second_source
    df=apply_second_source(df,deep,SECOND)
    E,views=score_all(df,RF,REGIME)
    log('Scores finaux calculés')
    # Ratings, niveaux, scénarios, taille
    E,recs=finalize(E,lambda s:feats.get(s,{}))
    log('Répartition des ratings : '+json.dumps(E.rating.value_counts().to_dict()))
    for s in core:
        if s in PRICES and 'series' not in feats.get(s,{}):
            try: feats[s]['series']=price_features(PRICES[s],keep_series=True)['series']
            except Exception: pass
    try:
        p=DC.archive(D,TODAY,deep)
        if p: log(f'Archive trimestrielle des fondamentaux écrite : {p}')
    except Exception as e: log(f'Archive trimestrielle non écrite : {e}')
    pd.to_pickle({'E':E,'recs':recs,'views':views,'feats':{s:feats[s] for s in core if s in feats},'deep':deep,'core':core,'RF':RF,'APT_DIRS':APT_DIRS,'regime':REGIME,'log':LOG},f'{D}/build_state.pkl')
    log(f'Terminé en {(time.time()-T0)/60:.1f} min')
