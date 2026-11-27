"""Moteur de rating — version validée le 01/10/2026 (voir claude/moteur-rating.md dans le projet).
Score /100 = 30% Momentum + 20% Ratios + 15% Valeur intrinsèque + 10% Graphique + 10% Macro/secteur + 10% Sentiment + 5% Technique
(poids validés le 2/10/2026, voir W_BLOCKS ; ce commentaire indiquait encore les poids d'avant le backtest).
Chaque indicateur -> percentile dans son secteur (écrêté 1-99 %), sens respecté. Blocs incomplets (<60 % des données) -> fiabilité B."""
import numpy as np, pandas as pd, json, math, warnings
warnings.filterwarnings('ignore')
# Poids des blocs — validés par Sacha le 2/10/2026 après backtest (bt_weights.py, claude/backtest-rating.md) ;
# avant : ratios .20, momentum .20, graphique .15, valeur .15, technique .10, macro .10, sentiment .10
W_BLOCKS={'ratios':.20,'momentum':.30,'graph':.10,'value':.15,'tech':.05,'macro':.10,'sentiment':.10}
W_FAM={'growth':.20,'profitability':.20,'valuation':.15,'cash':.15,'solvency':.10,'efficiency':.075,'shareholder':.075,'liquidity':.05}
FIN_SECTORS={'Financial Services','Real Estate'}
ERP=0.05  # prime de risque actions (hypothèse affichée sur le site)

def pct_rank(s, higher_better=True, by=None):
    """Percentile 0-100 dans le groupe 'by' (secteur), écrêté 1-99 %."""
    s=s.astype(float).replace([np.inf,-np.inf],np.nan)
    def f(x):
        if x.notna().sum()<5: x=x.copy()  # petits secteurs : rang brut
        lo,hi=x.quantile(.01),x.quantile(.99); x=x.clip(lo,hi)
        r=x.rank(pct=True)*100
        return r if higher_better else 100-r+ (100/ max(x.notna().sum(),1))
    if by is None: return f(s)
    return s.groupby(by).transform(f)

def wavg(parts):
    """Moyenne pondérée en ignorant les manquants ; renvoie (score, couverture)."""
    num=sum(w*v for v,w in parts if v is not None and np.isfinite(v)); den=sum(w for v,w in parts if v is not None and np.isfinite(v))
    tot=sum(w for _,w in parts)
    return (num/den if den>0 else np.nan, den/tot if tot>0 else 0)

def row_wavg(df, cols_w):
    """Moyenne pondérée ligne à ligne de colonnes de scores, manquants ignorés."""
    num=pd.Series(0.0,index=df.index); den=pd.Series(0.0,index=df.index); tot=sum(cols_w.values())
    for c,w in cols_w.items():
        if c not in df: continue
        v=df[c]; m=v.notna()
        num[m]+=v[m]*w; den[m]+=w
    return (num/den.replace(0,np.nan)), den/tot

# ---------- Bloc 1 : ratios ----------
def block_ratios(df):
    sec=df['sector'].fillna('Unknown'); S=pd.DataFrame(index=df.index)
    fin=df['sector'].isin(FIN_SECTORS)
    # Valorisation (bas = mieux, sauf rendements)
    for c,hb in [('pe',False),('fpe',False),('peg',False),('pb',False),('ps',False),('ev_ebitda',False),('fcf_yield',True),('earn_yield',True)]:
        S['v_'+c]=pct_rank(df[c].where(df[c]>0) if not hb else df[c],hb,sec)
    S.loc[fin,['v_ev_ebitda','v_ps']]=np.nan
    for c in ['gross_m','op_m','net_m','roe','roa']: S['p_'+c]=pct_rank(df[c],True,sec)
    S.loc[fin,['p_gross_m']]=np.nan
    for c in ['rev_g','eps_g','eps_qg']: S['g_'+c]=pct_rank(df[c],True,sec)
    for c in ['fcf_ni','ocf_ni']: S['c_'+c]=pct_rank(df[c].clip(-3,3),True,sec)
    for c in ['de','nd_ebitda']: S['s_'+c]=pct_rank(df[c],False,sec)
    S.loc[fin,['s_nd_ebitda']]=np.nan
    for c in ['current','quick']: S['l_'+c]=pct_rank(df[c],True,sec)
    S.loc[fin,['l_current','l_quick']]=np.nan
    S['sh_div']=pct_rank(df['div_yield'].fillna(0),True,sec)
    fam={}
    for f,pre in [('valuation','v_'),('profitability','p_'),('growth','g_'),('cash','c_'),('solvency','s_'),('liquidity','l_'),('shareholder','sh_')]:
        cols=[c for c in S if c.startswith(pre)]
        fam[f]=S[cols].mean(axis=1,skipna=True)
    F=pd.DataFrame(fam)
    score,cov=row_wavg(F,{k:W_FAM[k] for k in F})
    return score,cov,F

# ---------- Bloc 2 : momentum ----------
def block_momentum(df):
    sec=df['sector'].fillna('Unknown'); P=pd.DataFrame(index=df.index)
    P['m12']=pct_rank(df['mom12_1'],True,sec); P['radj']=pct_rank(df['mom_riskadj'],True,sec)
    P['m6']=pct_rank(df['mom6_1'],True,sec); P['h52']=pct_rank(df['dist_52wh'],True,sec)
    P['rev']=pct_rank(df.get('rev_30d',pd.Series(np.nan,index=df.index)),True,sec) if 'rev_30d' in df else np.nan
    P['sur']=pct_rank(df.get('surprise_avg',pd.Series(np.nan,index=df.index)),True,sec) if 'surprise_avg' in df else np.nan
    return row_wavg(P,{'m12':.30,'radj':.20,'rev':.20,'sur':.15,'m6':.10,'h52':.05})

# ---------- Bloc 3 : analyse graphique ----------
def block_graph(df):
    G=pd.DataFrame(index=df.index)
    G['mtf']=df['g_mtf']; G['pat']=df['g_pattern']; G['sr']=df['g_sr']; G['chan']=df['g_channel']; G['div']=df['g_div']
    return row_wavg(G,{'mtf':.30,'pat':.25,'sr':.20,'chan':.15,'div':.10})

# ---------- Bloc 4 : valeur intrinsèque & alpha attendu ----------
PEER_MIN=10
def peer_median(v, sec, reg, min_n=PEER_MIN):
    """Médiane des pairs du même secteur DANS la même région ; repli sur la médiane mondiale du secteur s'il y a moins de min_n pairs."""
    m=v.groupby([sec,reg]).transform('median'); n=v.groupby([sec,reg]).transform('count')
    return m.where(n>=min_n, v.groupby(sec).transform('median'))

def fair_values(df):
    """Valeur par les multiples AJUSTÉS DE LA CROISSANCE : multiple médian des pairs x (1 + (croissance société - croissance médiane des pairs)),
    borné entre 0,7x et 1,4x — évite de pénaliser mécaniquement les sociétés de croissance (biais 'vendre ses gagnants trop tôt').
    Pairs = même secteur dans la même région (décision de Sacha du 2/10/2026) : la médiane mondiale faisait paraître le Japon décoté de 39 %
    et la Chine / l'Inde surcotées de 35 % — un pari pays involontaire (Japon = 30 % des Buy pour 11 % de l'univers)."""
    sec=df['sector'].fillna('Unknown'); reg=df['region_name'].fillna('Unknown') if 'region_name' in df else pd.Series('All',index=df.index)
    g=df['rev_g'].clip(-0.5,1.0); gs=peer_median(g,sec,reg)
    adj=(1+1.0*(g-gs)).clip(0.7,1.4).fillna(1.0)
    med_ev=peer_median(df['ev_ebitda'].where(df.ev_ebitda>0),sec,reg); med_pe=peer_median(df['pe'].where(df.pe>0),sec,reg)
    eq_ev=(med_ev*adj*df['ebitda']-(df['total_debt'].fillna(0)-df['total_cash'].fillna(0)))
    fv_ev=eq_ev/df['mcap_fin']*df['price']
    fv_pe=med_pe*adj*df['net_income']/df['mcap_fin']*df['price']
    fv_ev=fv_ev.where((df.ebitda>0)&(fv_ev>0)); fv_pe=fv_pe.where((df.net_income>0)&(fv_pe>0))
    fin=df['sector'].isin(FIN_SECTORS); fv_ev[fin]=np.nan
    mult=pd.concat([fv_ev,fv_pe],axis=1).mean(axis=1)
    cons=df['target_mean'].where(df['n_analysts']>=3)
    dcf=df['fv_dcf'] if 'fv_dcf' in df else pd.Series(np.nan,index=df.index)
    # Contrôle de plausibilité : une méthode qui donne moins de 1/3 ou plus de 3x le cours est jugée non significative et exclue ;
    # les autres sont bornées entre 0,5x et 2x le cours (une valeur centrale à 12 mois qui double le cours n'est pas crédible)
    ok=lambda s:s.where(((s/df['price'])>=1/3)&((s/df['price'])<=3)).clip(lower=df['price']*0.5,upper=df['price']*2.0)
    dcf,mult,cons=ok(dcf),ok(mult),ok(cons)
    num=dcf.fillna(0)*.4*dcf.notna()+mult.fillna(0)*.4*mult.notna()+cons.fillna(0)*.2*cons.notna()
    den=.4*dcf.notna()+.4*mult.notna()+.2*cons.notna()
    central=(num/den.replace(0,np.nan))
    # Ajustement d'efficience des marchés (cours, ch. 3 — EMH semi-forte) : le cours contient de l'information,
    # la valeur centrale retenue est le point médian entre le cours et notre valeur intrinsèque
    central=df['price']+0.5*(central-df['price'])
    meth=pd.concat([dcf,mult,cons],axis=1); disp=(meth.max(axis=1)/meth.min(axis=1)-1).where(meth.notna().sum(axis=1)>=2)
    return central,mult,cons,dcf,disp

def block_value(df,rf):
    central,mult,cons,dcf,disp=fair_values(df)
    exp_ret=central/df['price']-1+df['div_yield'].fillna(0)
    beta=df['beta'].clip(0,3).fillna(1.0)
    req=rf+beta*ERP
    alpha=(exp_ret-req).clip(-1,3)
    sc=pct_rank(alpha,True,df['sector'].fillna('Unknown'))
    return sc,central,exp_ret,req,alpha,mult,cons,dcf,disp

# ---------- Bloc 6 : macro & secteur ----------
# 'style' (décision de Sacha du 2/10/2026) : inclinaison value / growth selon l'écart de valorisation historique (backtest Kenneth French
# 1927-2026 : seul signal top-down qui tient hors échantillon). Poids relatif 0,25 sur 1,25 -> 20 % du bloc macro = 2 % du score total.
W_MACRO={'sec':.35,'cycle':.25,'reg':.15,'apt':.25,'style':.25}
def block_macro(df, regime=None):
    """Bloc macro & secteur (top-down) : vue de marché du secteur (momentum, largeur, potentiel analystes), adéquation du secteur à la
    phase du cycle (table secteur × phase issue du backtest 2003-…), vue de la zone, sensibilités macro (APT) orientées par le régime."""
    eli=df[df.eligible]
    agg=lambda key: eli.groupby(key).agg(mom=('mom6_1','median'),above200=('above_sma200','mean'),upside=('upside_cons','median'),n=('symbol','size'))
    out={}
    for key,col in [('sector','sector'),('region_name','region_name')]:
        a=agg(col); a=a[a.n>=15]
        z=lambda s:(s-s.mean())/(s.std() or 1)
        a['comp']=z(a['mom'])*.45+z(a['above200'])*.35+z(a['upside'].fillna(a['upside'].median()))*.20
        q1,q2=a['comp'].quantile([1/3,2/3])
        a['view']=np.where(a['comp']>=q2,'Overweight',np.where(a['comp']<=q1,'Underweight','Neutral'))
        a['score']=a['view'].map({'Overweight':80,'Neutral':50,'Underweight':20})
        out[key]=a
    s_sec=df['sector'].map(out['sector']['score']); s_reg=df['region_name'].map(out['region_name']['score'])
    cyc=(regime or {}).get('sector_scores') or {}
    s_cyc=df['sector'].map(cyc) if cyc else pd.Series(np.nan,index=df.index)
    # inclinaison de style : signal de -1 (growth) à +1 (value) = 2 x percentile de l'écart value / growth - 1 ; exposition value de chaque
    # action = percentile de son B/M (1 / P/B) dans sa région ; score = 50 + signal x (exposition - 50) -> neutre (50) quand l'écart est médian
    sig=((regime or {}).get('style') or {}).get('signal')
    if sig is not None and np.isfinite(sig) and 'pb' in df:
        bmv=(1/df['pb']).where(df['pb']>0)
        v=bmv.groupby(df['region_name'].fillna('Unknown')).rank(pct=True)*100
        s_sty=50+float(sig)*(v-50)
    else: s_sty=pd.Series(np.nan,index=df.index)
    M=pd.DataFrame({'sec':s_sec,'cycle':s_cyc,'reg':s_reg,'apt':df.get('apt_fit',pd.Series(np.nan,index=df.index)),'style':s_sty})
    sc,cov=row_wavg(M,W_MACRO)
    return sc,cov,out

# ---------- Bloc 7 : sentiment ----------
def block_sentiment(df):
    sec=df['sector'].fillna('Unknown'); X=pd.DataFrame(index=df.index)
    ins=df['insider_net_pct'] if 'insider_net_pct' in df else pd.Series(np.nan,index=df.index)
    X['ins']=pct_rank(ins,True,sec)
    # short interest : élevé + momentum positif = squeeze potentiel ; élevé + momentum négatif = baissier
    si=df['short_pct'].fillna(0); mom=df['mom6_1'].fillna(0)
    X['si']=np.where(si>0.10, np.where(mom>0,75,20), np.where(si>0.05, np.where(mom>0,60,35), 50))
    X.loc[df['short_pct'].isna(),'si']=np.nan
    inst=df['inst_change'] if 'inst_change' in df else pd.Series(np.nan,index=df.index)
    X['inst']=pct_rank(inst,True,sec)
    X['reco']=pct_rank(-df['reco_mean'],True,sec)  # 1 = achat fort ... 5 = vente
    if 'reco_trend' in df: X['reco']=X['reco'].where(df['reco_trend'].isna(), (X['reco']*.5+pct_rank(df['reco_trend'],True,sec)*.5))
    return row_wavg(X,{'ins':.35,'si':.25,'inst':.20,'reco':.20})

# ---------- Filtres comptables ----------
BENEISH_ALERT=-1.78
def accounting_filters(piotroski, altman, beneish, fin):
    """Filtres comptables de l'univers serré. Piotroski (F-score ≤ 3) et Altman (Z < 1,8, hors financières) bloquent l'achat.
    Beneish (M-score > −1,78) : simple alerte « à surveiller », SANS effet sur le rating — décision de Sacha du 2/10/2026
    (faux positifs fréquents sur les hypercroissances : la croissance des ventes pèse 0,892 × SGI ; ex. NVDA −1,14, recalculé
    sur les comptes SEC : −1,16). Retourne (filtres_ok ou None si inconnu, alerte_beneish)."""
    ok=lambda v: v is not None and np.isfinite(v)
    tests=[]
    if ok(piotroski): tests.append(piotroski>3)
    if ok(altman) and not fin: tests.append(altman>=1.8)
    alert=bool(ok(beneish) and not fin and beneish>BENEISH_ALERT)
    return (all(tests) if tests else None), alert
BENEISH_NOTE='À surveiller : Beneish M-score en alerte (> −1,78), sans effet sur le rating — fréquent faux positif des hypercroissances'
BENEISH_NOTE_NA='Beneish M-score non significatif (> 5 : chiffre d’affaires trop faible ou donnée aberrante), sans effet sur le rating'

# ---------- Règles de rating ----------
RATING_ORDER=['Strong Buy','Buy','Hold','Reduce','Sell','Short','Not rated']
def apply_rules(r):
    """r = dict d'une action. Retourne (rating, raisons). L'alerte Beneish est ajoutée aux raisons sans changer le rating."""
    rating,why=_rules(r)
    if r.get('beneish_alert'): why=list(why)+[BENEISH_NOTE_NA if (r.get('beneish') or 0)>5 else BENEISH_NOTE]
    return rating,why

def _rules(r):
    why=[]; s=r.get('score'); rr=r.get('rr')
    if r.get('reliability')=='C' or s is None or not np.isfinite(s) or r.get('coverage',0)<0.6:
        return 'Not rated',['Données insuffisantes ou incohérentes (fiabilité C ou couverture < 60 %)']
    filters_known=r.get('filters_ok') is not None
    filters_ok=bool(r.get('filters_ok')) if filters_known else None
    weekly_bear=r.get('trend_w')=='Bearish'; daily_bear=r.get('trend_d')=='Bearish'
    # Vente / allègement prioritaires
    if r.get('price') and r.get('target_central') and r['price']>=r['target_central'] and s<80:
        cons=r.get('consensus')
        if cons is None or not np.isfinite(cons) or r['price']>=cons:
            why.append('Objectif central atteint (et cours au-dessus du consensus des analystes)')
        else:
            r['above_central']=True
    if filters_known and not filters_ok: why.append('Filtre comptable en alerte (Altman / Piotroski)')
    # Short
    if s<30 and daily_bear and weekly_bear and (r.get('rev_30d') is None or not np.isfinite(r.get('rev_30d') or np.nan) or r.get('rev_30d')<0) \
       and r.get('exp_ret') is not None and r['exp_ret']<0 and (r.get('short_pct') or 0)<0.20:
        return 'Short',['Score < 30','Tendance baissière jour et semaine','Objectif central sous le cours','Short interest < 20 %']+why
    if s>=80 and rr is not None and rr>=3 and not weekly_bear and filters_ok and r.get('reliability')=='A':
        return 'Strong Buy',['Score ≥ 80','Ratio gain/perte ≥ 3','Tendance hebdo non baissière','Filtres comptables au vert','Données vérifiées (A)']
    if s>=65 and rr is not None and rr>=2 and filters_ok is not False and not why:
        tag=[] if filters_ok else ['Filtres comptables vérifiés à l’entrée dans l’univers serré']
        return 'Buy',['Score ≥ 65','Ratio gain/perte ≥ 2']+tag
    # Décision de Sacha (2/10/2026) : « Reduce / Sell » séparé en deux niveaux proportionnés au signal.
    #  - Sell : cours au-dessus de notre valeur centrale ET du consensus, ou filtre comptable en alerte ;
    #  - Reduce : score < 45 (backtest 2018-2026 : la tranche 30-44 sous-performe sa zone d'environ 0,3 %/mois) -> ne pas renforcer,
    #    alléger en premier si besoin de liquidités.
    if why:
        if s<30: why.append('Score < 30 sans confirmation technique du short')
        elif s<45: why.append('Score 30-44')
        return 'Sell',why
    if s<45:
        return 'Reduce',['Score < 30 sans confirmation technique du short' if s<30 else 'Score 30-44']
    if r.get('above_central'): return 'Hold',['Cours au-dessus de notre valeur centrale, mais sous le consensus des analystes']
    if s>=65: return 'Hold',['Score ≥ 65 mais ratio gain/perte < 2']
    return 'Hold',['Score 45-64']

def levels(price, atr, supports, resistances, target_central, cvar=None):
    """Stop sous le support significatif le plus proche moins 1 ATR, borné ; objectifs 1 et 2."""
    if not price or not atr or not np.isfinite(atr): return None,None,None
    sup=[s for s in supports if s<price*0.995]
    stop=(max(sup)-atr) if sup else price-2.5*atr
    stop=min(stop,price-1.5*atr); stop=max(stop,price*0.65)
    if cvar is not None and np.isfinite(cvar) and cvar<-0.06: stop=min(stop,price-3*atr)  # titres violents : stop élargi
    res=[x for x in resistances if x>price*1.005]
    t1=min(res) if res else (price+2*atr)
    t2=target_central if target_central and np.isfinite(target_central) and target_central>price else None
    return float(stop),float(t1),(None if t2 is None else float(t2))

def levels_short(price, atr, supports, resistances, target_central, cvar=None):
    """Position vendeuse : stop au-dessus de la résistance significative la plus proche plus 1 ATR, borné ;
    objectif 1 = support le plus proche sous le cours ; objectif 2 = valeur centrale si elle est sous le cours."""
    if not price or not atr or not np.isfinite(atr): return None,None,None
    res=[x for x in resistances if x>price*1.005]
    stop=(min(res)+atr) if res else price+2.5*atr
    stop=max(stop,price+1.5*atr); stop=min(stop,price*1.35)
    if cvar is not None and np.isfinite(cvar) and cvar<-0.06: stop=max(stop,price+3*atr)
    sup=[x for x in supports if x<price*0.995]
    t1=max(sup) if sup else (price-2*atr)
    t2=target_central if target_central and np.isfinite(target_central) and target_central<price else None
    return float(stop),float(t1),(None if t2 is None else float(t2))

def scenarios(price, central, score, tgt_low, tgt_high, vol):
    if not central or not np.isfinite(central): return None
    spread=max(0.15, min(0.6, (vol or 0.35)*0.8))
    opt=central*(1+spread); pes=central*(1-spread)  # cohérent avec notre valeur centrale (pas les extrêmes des analystes)
    po=0.25+(score-50)/200; pp=0.25-(score-50)/200; po=min(max(po,.1),.4); pp=min(max(pp,.1),.4); pc=1-po-pp
    er=po*(opt/price-1)+pc*(central/price-1)+pp*(pes/price-1)
    return {'pessimistic':float(pes),'central':float(central),'optimistic':float(opt),'p':[float(pp),float(pc),float(po)],'expected_return':float(er)}

def kelly(sc, rr):
    """Demi-Kelly plafonné à 15 %. p = probabilité d'atteindre au moins l'objectif central."""
    if not sc or not rr or rr<=0: return 0.0
    p=sc['p'][1]+sc['p'][2]; q=1-p; f=(p*rr-q)/rr
    return float(max(0,min(0.15,f/2)))

def conviction(score, blocks, reliability):
    strong=sum(1 for v in blocks.values() if v is not None and np.isfinite(v) and v>=60)
    c=1
    if score>=75 and strong>=5: c=3
    elif score>=65 and strong>=4: c=2
    if reliability!='A': c=min(c,2)
    return c
