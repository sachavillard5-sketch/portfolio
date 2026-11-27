"""Analyse fondamentale approfondie (univers serré + portefeuille) :
états financiers complets -> ~70 ratios, historique et tendance, Piotroski / Altman / Beneish,
révisions, surprises, initiés, institutionnels, contrôles de cohérence comptable, recoupement SEC (US)."""
import yfinance as yf, pandas as pd, numpy as np, json, time, requests, warnings
warnings.filterwarnings('ignore')
import os
# La SEC exige un contact dans l'en-tête User-Agent (nom + e-mail). Il est lu dans la variable d'environnement SEC_USER_AGENT,
# réglée dans l'environnement Claude Code « portfolio » : le dépôt est public, aucune adresse n'est écrite dans le code.
UA={'User-Agent':os.environ.get('SEC_USER_AGENT') or 'SachaPortfolio research'}

def g(df, names, col=0):
    """Récupère un poste comptable (plusieurs libellés possibles) pour la colonne col (0 = plus récent)."""
    if df is None or df.empty or col >= df.shape[1]: return np.nan
    for n in names:
        if n in df.index:
            v = df.loc[n].iloc[col]
            if pd.notna(v): return float(v)
    return np.nan

def series(df, names):
    if df is None or df.empty: return pd.Series(dtype=float)
    for n in names:
        if n in df.index: return df.loc[n].astype(float).dropna().sort_index()
    return pd.Series(dtype=float)

REV=['Total Revenue','Operating Revenue']; COGS=['Cost Of Revenue','Reconciled Cost Of Revenue']; GP=['Gross Profit']
# EBIT = résultat opérationnel (le poste « EBIT » de Yahoo = résultat avant impôt + intérêts, il inclut les plus-values de cession et autres éléments
# non opérationnels — ex. Intel 2025 : +2,6 Md$ au lieu d'une perte opérationnelle) ; EBITDA normalisé (hors éléments exceptionnels) — audit du 2/10/2026
EBIT=['Operating Income','EBIT','Total Operating Income As Reported']; EBITDA=['Normalized EBITDA','EBITDA']
NI=['Net Income','Net Income Common Stockholders','Net Income From Continuing Operation Net Minority Interest']
EPS=['Diluted EPS','Basic EPS']; INT=['Interest Expense','Interest Expense Non Operating']; TAX=['Tax Rate For Calcs']
SGA=['Selling General And Administration']; DA=['Reconciled Depreciation','Depreciation And Amortization','Depreciation Amortization Depletion']
TA=['Total Assets']; TL=['Total Liabilities Net Minority Interest']; EQ=['Stockholders Equity','Common Stock Equity','Total Equity Gross Minority Interest']
CA=['Current Assets']; CL=['Current Liabilities']; CASH=['Cash Cash Equivalents And Short Term Investments','Cash And Cash Equivalents']
DEBT=['Total Debt']; LTD=['Long Term Debt','Long Term Debt And Capital Lease Obligation']; RE=['Retained Earnings']
INV=['Inventory']; AR=['Accounts Receivable','Receivables']; AP=['Accounts Payable','Payables']; PPE=['Net PPE']
SH=['Ordinary Share Number','Share Issued']; WC=['Working Capital']
OCF=['Operating Cash Flow','Cash Flow From Continuing Operating Activities']; CAPEX=['Capital Expenditure','Purchase Of PPE']
FCF=['Free Cash Flow']; DIV=['Cash Dividends Paid','Common Stock Dividend Paid']; BUY=['Repurchase Of Capital Stock','Common Stock Payments']
SBC=['Stock Based Compensation']

TEQ=['Total Equity Gross Minority Interest','Stockholders Equity']
def gtl(b,col=0):
    """Passif total : poste direct, sinon actif − capitaux propres totaux, sinon passif courant + non courant."""
    v=g(b,TL,col)
    if np.isfinite(v): return v
    v=g(b,TA,col)-g(b,TEQ,col)
    if np.isfinite(v): return v
    return g(b,CL,col)+g(b,['Total Non Current Liabilities Net Minority Interest'],col)

def sdiv(a,b):
    try:
        if b is None or a is None or not np.isfinite(a) or not np.isfinite(b) or b==0: return np.nan
        return a/b
    except Exception: return np.nan

DEEP_VERSION=3
NON_ADDITIVE={'Tax Rate For Calcs','Diluted Average Shares','Basic Average Shares','Tax Effect Of Unusual Items'}
def _cf(x, y):
    """combine_first sans nom de série (pandas 3 échoue quand les séries portent des dates comme nom)."""
    return x.rename(None).combine_first(y.rename(None))
def _dedup(df):
    """Colonnes en double chez Yahoo (même date publiée deux fois) : on garde la première."""
    return df.loc[:,~df.columns.duplicated()] if df is not None and not df.empty else df
def _qcols(q, n=4):
    """Les n derniers trimestres, régulièrement espacés (80-100 jours) — sinon None (société semestrielle, trou dans les données)."""
    if q is None or q.empty or q.shape[1]<n: return None
    cols=sorted(q.columns, reverse=True)[:n]
    if not all(80<=(cols[k]-cols[k+1]).days<=100 for k in range(n-1)): return None
    return cols
def _tiles(q, end0):
    """Colonnes trimestrielles (ou semestrielles) qui découpent exactement l'exercice clos à end0 — sinon None."""
    cols=sorted([c for c in q.columns if end0-pd.Timedelta(days=370)<c<=end0+pd.Timedelta(days=5)], reverse=True)
    if not cols or abs((cols[0]-end0).days)>5: return None
    if len(cols)==4 and all(80<=(cols[k]-cols[k+1]).days<=100 for k in range(3)): return cols
    if len(cols)==2 and 170<=(cols[0]-cols[1]).days<=195: return cols
    return None

def _row_at(a0, q, r, e, end0):
    """Poste r sur les 12 mois finissant à e : (valeur, méthode) ou (nan, None).
    A = 4 trimestres réguliers finissant à e ; B = dernier exercice + périodes publiées depuis − mêmes périodes un an plus tôt."""
    if r not in q.index: return np.nan, None
    cols=sorted([c for c in q.columns if c<=e], reverse=True)[:4]
    if len(cols)==4 and cols[0]==e and all(80<=(cols[k]-cols[k+1]).days<=100 for k in range(3)) and q.loc[r,cols].notna().all():
        return float(q.loc[r,cols].sum()), 'ttm'
    if not np.isfinite(a0.get(r,np.nan)): return np.nan, None
    newer=sorted([c for c in q.columns if end0+pd.Timedelta(days=30)<c<=e])
    if not newer or newer[-1]!=e: return np.nan, None
    cur, old=[], []
    for c in newer:
        m=[p for p in q.columns if 350<=(c-p).days<=380 and np.isfinite(q.at[r,p])]
        if not np.isfinite(q.at[r,c]) or not m: return np.nan, None
        cur.append(c); old.append(m[0])
    return float(a0[r]+q.loc[r,cur].sum()-q.loc[r,old].sum()), 'ttm_ytd'

INC_CORE=[REV, NI]; INC_OPT=[EBIT, EBITDA, GP, COGS]; CF_CORE=[OCF, CAPEX]; CF_OPT=[]
def ttm_frame(a, q, key=('Net Income','Total Revenue','Operating Cash Flow','Diluted EPS'), core=None, opt=(), check=('Total Revenue','Operating Cash Flow')):
    """Flux (compte de résultat, tableau de flux) sur 12 mois glissants, À UNE MÊME DATE DE FIN pour tous les postes principaux
    (v3, audit du 2/10/2026 : en v2 chaque poste prenait sa propre date — ex. Baidu : flux opérationnel sur 12 mois glissants mais
    capex de l'exercice annuel, car Yahoo ne donne pas le capex trimestriel ; 603588.SS : FCF au 30/6/2026 mais flux opérationnel annuel).
      1. Contrôle : les trimestres (ou semestres) du dernier exercice doivent redonner l'exercice annuel (CA, flux opérationnel) à 5 % près ;
         sinon les données trimestrielles ne sont pas fiables (cumuls, retraitements) -> exercice annuel.
      2. On prend la date de fin la plus récente à laquelle TOUS les postes principaux (core) disponibles à l'annuel se calculent sur 12 mois
         (A : 4 trimestres réguliers ; B : cumul exercice + périodes publiées depuis − mêmes périodes un an plus tôt) ;
         les postes « opt » (EBIT, EBITDA, marge brute) non calculables à cette date sont laissés vides (jamais mélangés avec l'annuel :
         le ratio reprend alors la valeur 12 mois de la fiche Yahoo) ; les postes secondaires gardent leur valeur annuelle.
      3. Sinon : dernier exercice annuel pour tout le tableau.
    Retourne (DataFrame, base, date de fin) ; DataFrame.attrs['q_check'] = résultat du contrôle 1."""
    a,q=_dedup(a),_dedup(q)
    if a is None or a.empty: return pd.DataFrame(), 'none', None
    a0=a.iloc[:,0].astype(float).rename(None); end0=a.columns[0]
    ann=pd.DataFrame({0:a0}); ann.attrs['q_check']=None
    if q is None or q.empty: return ann, 'annual', end0
    q=q.astype(float)
    core=core if core is not None else INC_CORE+CF_CORE
    # 1. cohérence trimestres / exercice
    tc=_tiles(q, end0); qc=None
    if tc is not None:
        for r in check:
            if r in q.index and np.isfinite(a0.get(r,np.nan)) and q.loc[r,tc].notna().all() and abs(a0[r])>0:
                d=abs(float(q.loc[r,tc].sum())-a0[r])/abs(a0[r]); qc={'row':r,'gap':round(d,4),'ok':bool(d<=0.05)}; break
    ann.attrs['q_check']=qc
    if qc is not None and not qc['ok']: return ann, 'annual', end0
    # 2. date de fin commune
    need=[L for L in core if any(np.isfinite(a0.get(r,np.nan)) for r in L)]
    core_rows={r for L in list(core)+list(opt) for r in L}
    for e in sorted([c for c in q.columns if c>end0+pd.Timedelta(days=30)], reverse=True):
        idx=a0.index.union(q.index); vals={}; how={}
        for r in idx:
            if r in NON_ADDITIVE: continue
            v,m=_row_at(a0,q,r,e,end0)
            if np.isfinite(v): vals[r]=v; how[r]=m
        if not all(any(r in vals for r in L) for L in need): continue
        col=pd.Series({r:(vals[r] if r in vals else (np.nan if r in core_rows else a0.get(r,np.nan))) for r in idx}, dtype=float)
        k=next((x for x in key if x in vals),None)
        f=pd.DataFrame({0:col}); f.attrs['q_check']=qc
        return f, (how.get(k) or 'ttm_ytd'), e
    return ann, 'annual', end0

def lag_note(lq, end_i, end_c):
    """Note affichée quand le dernier trimestre publié n'est pas encore renseigné pour un des deux états (compte de résultat, flux)."""
    lq=pd.Timestamp(lq); parts=[]
    if end_i is not None and lq>pd.Timestamp(end_i)+pd.Timedelta(days=30): parts.append(f"compte de résultat arrêté au {pd.Timestamp(end_i).date()}")
    if end_c is not None and lq>pd.Timestamp(end_c)+pd.Timedelta(days=30): parts.append(f"flux de trésorerie arrêtés au {pd.Timestamp(end_c).date()}")
    return f"Trimestre au {lq.date()} annoncé mais pas encore renseigné par la source de données — " + ' ; '.join(parts)

def eps_ttm_checked(a, q):
    """BPA sur 12 mois à partir des BPA trimestriels (quand le résultat net trimestriel manque). Données trimestrielles Yahoo parfois
    fausses (audit du 2/10/2026 : Lenovo, BPA dilué −0,050 et BPA de base +0,050 le même trimestre) -> contrôles :
      1. BPA dilué et de base de même signe et dilué ≤ base (+5 %) sur chaque période utilisée ;
      2. BPA 12 mois entre 0,5x et 2x le BPA du dernier exercice (au-delà : invérifiable, on garde l'exercice annuel).
    Retourne (BPA 12 mois ou nan, raison du rejet ou None)."""
    a,q=_dedup(a),_dedup(q)
    if a is None or a.empty or q is None or q.empty: return np.nan, None
    eT,b,e=ttm_frame(a,q,core=[EPS],check=())
    if b=='annual': return np.nan, None
    v=g(eT,EPS); fy=g(a.loc[:,a.columns.sort_values(ascending=False)],EPS)
    if not (np.isfinite(v) and np.isfinite(fy)) or fy<=0: return np.nan, None
    q=q.astype(float)
    if 'Diluted EPS' in q.index and 'Basic EPS' in q.index:
        cols=[c for c in q.columns if c>e-pd.Timedelta(days=740) and c<=e]
        for c in cols:
            d_,b_=q.at['Diluted EPS',c],q.at['Basic EPS',c]
            if np.isfinite(d_) and np.isfinite(b_) and (np.sign(d_)!=np.sign(b_) or abs(d_)>abs(b_)*1.05+1e-9):
                return np.nan, f'BPA trimestriels incohérents au {pd.Timestamp(c).date()} (dilué {d_:.4g} / de base {b_:.4g})'
    if not 0.5<=v/fy<=2.0: return np.nan, f'BPA 12 mois ({v:.4g}) hors de 0,5x-2x le BPA annuel ({fy:.4g})'
    return v, None

def bal_frame(a, qb):
    a,qb=_dedup(a),_dedup(qb)
    """Bilan : colonne 0 = dernier bilan publié (trimestriel s'il est plus récent), colonne 1 = bilan d'environ un an plus tôt."""
    a=a if a is not None else pd.DataFrame()
    if qb is not None and not qb.empty:
        qs=sorted(qb.columns, reverse=True); q0=qs[0]
        if a.empty or q0>a.columns[0]+pd.Timedelta(days=30):
            c0=_cf(qb[q0].astype(float),a.iloc[:,0].astype(float) if not a.empty else pd.Series(dtype=float))
            prev=[c for c in qs if 330<=(q0-c).days<=400]
            if prev: c1=qb[prev[0]].astype(float).rename(None)
            else:
                ac=[c for c in a.columns if 300<=(q0-c).days<=430]
                c1=(a[ac[0]].astype(float) if ac else (a.iloc[:,0].astype(float) if not a.empty else pd.Series(dtype=float))).rename(None)
            return pd.DataFrame({0:c0,1:c1}), q0
    if a.empty: return pd.DataFrame(), None
    return pd.DataFrame({0:a.iloc[:,0].astype(float),1:(a.iloc[:,1].astype(float) if a.shape[1]>1 else pd.Series(np.nan,index=a.index))}), a.columns[0]

def piotroski(i,b,c):
    s=0; n=0; det={}
    ta0,ta1=g(b,TA,0),g(b,TA,1)
    roa0,roa1=sdiv(g(i,NI,0),ta0),sdiv(g(i,NI,1),ta1); cfo=g(c,OCF,0)
    tests={'ROA>0':roa0>0,'CFO>0':cfo>0,'ΔROA>0':roa0>roa1,'CFO>Résultat net':cfo>g(i,NI,0),
      'Levier en baisse':sdiv(g(b,LTD,0),ta0)<=sdiv(g(b,LTD,1),ta1) if np.isfinite(g(b,LTD,1)) else None,
      'Liquidité en hausse':sdiv(g(b,CA,0),g(b,CL,0))>sdiv(g(b,CA,1),g(b,CL,1)),
      'Pas de dilution':g(b,SH,0)<=g(b,SH,1)*1.01 if np.isfinite(g(b,SH,1)) else None,
      'Marge brute en hausse':sdiv(g(i,GP,0),g(i,REV,0))>sdiv(g(i,GP,1),g(i,REV,1)),
      'Rotation des actifs en hausse':sdiv(g(i,REV,0),ta0)>sdiv(g(i,REV,1),ta1)}
    for k,v in tests.items():
        if v is None or (isinstance(v,float) and np.isnan(v)): continue
        n+=1; s+=int(bool(v)); det[k]=bool(v)
    return (s if n>=7 else None), det

def altman(i,b,mve):
    ta=g(b,TA,0); tl=gtl(b,0)
    wc=g(b,WC,0) if np.isfinite(g(b,WC,0)) else g(b,CA,0)-g(b,CL,0)
    z=1.2*sdiv(wc,ta)+1.4*sdiv(g(b,RE,0),ta)+3.3*sdiv(g(i,EBIT,0),ta)+0.6*sdiv(mve,tl)+1.0*sdiv(g(i,REV,0),ta)
    return z if np.isfinite(z) else None

def beneish(i,b,c):
    rev0,rev1=g(i,REV,0),g(i,REV,1)
    try:
        dsri=sdiv(sdiv(g(b,AR,0),rev0),sdiv(g(b,AR,1),rev1))
        gm0,gm1=sdiv(g(i,GP,0),rev0),sdiv(g(i,GP,1),rev1); gmi=sdiv(gm1,gm0)
        aq=lambda k: 1-sdiv(g(b,CA,k)+g(b,PPE,k),g(b,TA,k)); aqi=sdiv(aq(0),aq(1))
        sgi=sdiv(rev0,rev1)
        dep=lambda k: sdiv(g(i,DA,k),g(i,DA,k)+g(b,PPE,k)); depi=sdiv(dep(1),dep(0))
        sgai=sdiv(sdiv(g(i,SGA,0),rev0),sdiv(g(i,SGA,1),rev1))
        lev=lambda k: sdiv(gtl(b,k),g(b,TA,k)); lvgi=sdiv(lev(0),lev(1))
        tata=sdiv(g(i,NI,0)-g(c,OCF,0),g(b,TA,0))
        if not np.isfinite(sgai): sgai=1.0
        if not np.isfinite(depi): depi=1.0
        if not np.isfinite(dsri): dsri=1.0
        m=-4.84+0.92*dsri+0.528*gmi+0.404*aqi+0.892*sgi+0.115*depi-0.172*sgai+4.679*tata-0.327*lvgi
        return m if np.isfinite(m) else None
    except Exception: return None

def cagr(s,years):
    s=s.dropna()
    if len(s)<2: return np.nan
    a,bv=s.iloc[0],s.iloc[-1]; n=min(years,len(s)-1)
    a=s.iloc[-1-n]
    if a<=0 or bv<=0: return np.nan
    return (bv/a)**(1/n)-1

def trend(s):
    s=s.dropna()
    if len(s)<3: return 0
    x=np.arange(len(s)); sl=np.polyfit(x,s.values,1)[0]
    scale=np.nanmean(np.abs(s.values)) or 1
    return float(np.clip(sl/scale*3,-1,1))

_SEC=None
def sec_check(ticker, rev_yahoo, ni_yahoo, fy_end):
    """Recoupe le CA et le résultat net annuels Yahoo avec les comptes officiels SEC (10-K)."""
    global _SEC
    try:
        if _SEC is None:
            j=requests.get('https://www.sec.gov/files/company_tickers.json',headers=UA,timeout=20).json()
            _SEC={v['ticker'].upper():str(v['cik_str']).zfill(10) for v in j.values()}
        cik=_SEC.get(ticker.upper().replace('-','.')) or _SEC.get(ticker.upper())
        if not cik: return None
        f=requests.get(f'https://data.sec.gov/api/xbrl/companyfacts/CIK{cik}.json',headers=UA,timeout=30).json()['facts'].get('us-gaap',{})
        def latest(keys):
            best=None
            for k in keys:
                if k in f:
                    for u in f[k]['units'].get('USD',[]):
                        if u.get('form') in ('10-K','20-F','40-F') and u.get('fp')=='FY' and u.get('end','')[:7]==fy_end[:7]:
                            d=(pd.Timestamp(u['end'])-pd.Timestamp(u['start'])).days if u.get('start') else 365
                            if 340<d<390: best=u['val']
            return best
        rs=latest(['Revenues','RevenueFromContractWithCustomerExcludingAssessedTax','SalesRevenueNet','RevenueFromContractWithCustomerIncludingAssessedTax'])
        ns=latest(['NetIncomeLoss','ProfitLoss'])
        out={'revenue_sec':rs,'net_income_sec':ns}
        out['revenue_ok']= None if rs is None or not np.isfinite(rev_yahoo) else abs(rs/rev_yahoo-1)<0.02
        out['net_income_ok']= None if ns is None or not np.isfinite(ni_yahoo) else abs(ns/ni_yahoo-1)<0.03
        return out
    except Exception as e:
        return None

def analyse(sym, base, price_hist=None):
    """base = ligne de la base large (dict). Retourne un dict de données approfondies."""
    t=yf.Ticker(sym); out={'symbol':sym}
    try:
        i,b,c=t.income_stmt,t.balance_sheet,t.cashflow
        qi,qb,qc=t.quarterly_income_stmt,t.quarterly_balance_sheet,t.quarterly_cashflow
    except Exception as e:
        return {'symbol':sym,'error':str(e)[:80]}
    if i is None or i.empty: return {'symbol':sym,'error':'pas d’états financiers'}
    i=i.loc[:,i.columns.sort_values(ascending=False)]; b=b.loc[:,b.columns.sort_values(ascending=False)]; c=c.loc[:,c.columns.sort_values(ascending=False)]
    fx=base.get('fx_quote_to_fin',1.0) or 1.0
    mve=(base.get('marketCap') or np.nan)*fx  # capitalisation en devise des comptes
    # Base des ratios (audit du 2/10/2026) : flux sur 12 mois glissants (4 derniers trimestres) quand ils sont plus récents que l'exercice
    # annuel — un exercice clos il y a 8 mois surévaluait le P/E des sociétés en croissance (NVDA : 46 au lieu de 29) ; bilan le plus récent.
    iT,bas_i,end_i=ttm_frame(i,qi,core=INC_CORE,opt=INC_OPT,check=('Total Revenue',)); cT,bas_c,end_c=ttm_frame(c,qc,core=CF_CORE,opt=CF_OPT,check=('Operating Cash Flow',)); bT,end_b=bal_frame(b,qb)
    out['basis']={'income':bas_i,'income_end':str(pd.Timestamp(end_i).date()) if end_i is not None else None,'cashflow':bas_c,
                  'cashflow_end':str(pd.Timestamp(end_c).date()) if end_c is not None else None,'balance_end':str(pd.Timestamp(end_b).date()) if end_b is not None else None}
    for nm,fr in (('income',iT),('cashflow',cT)):
        if fr.attrs.get('q_check'): out['basis'][nm+'_q_check']=fr.attrs['q_check']
    try:
        lq=max(_dedup(qi).columns) if qi is not None and not qi.empty else None
        ends=[pd.Timestamp(x) for x in (end_i,end_c) if x is not None]
        if lq is not None and ends and pd.Timestamp(lq)>min(ends)+pd.Timedelta(days=30):
            out['basis']['lag_note']=lag_note(lq,end_i,end_c)
    except Exception: pass
    rev,ni,ebit,ebitda=g(iT,REV),g(iT,NI),g(iT,EBIT),g(iT,EBITDA)
    ta,eq,debt,cash=g(bT,TA),g(bT,EQ),g(bT,DEBT),g(bT,CASH)
    ocf,capex=g(cT,OCF),g(cT,CAPEX)
    # FCF = flux opérationnel − capex, calculé sur la même période (v3 : le poste « Free Cash Flow » trimestriel de Yahoo est parfois
    # incohérent, ex. Baidu T2 2026). Normes IFRS : les intérêts payés peuvent être classés en financement et les intérêts / dividendes reçus
    # en investissement (83 sociétés sur 518 de l'univers serré) ; on les ramène dans le FCF comme en normes US (où ils sont dans le flux
    # opérationnel), sinon le FCF de ces sociétés est surévalué (Prysmian : 1 167 M€ avant intérêts ; 863 M€ après ; FCF publié par la
    # société, hors éléments non courants : 978 M€).
    fcf=ocf+capex if np.isfinite(ocf) and np.isfinite(capex) else g(cT,FCF)
    adj={k:g(cT,[r]) for k,r in (('interest_paid_cff','Interest Paid Cff'),('interest_received_cfi','Interest Received Cfi'),('dividends_received_cfi','Dividends Received Cfi'))}
    adj={k:(-abs(v) if k=='interest_paid_cff' else abs(v)) for k,v in adj.items() if np.isfinite(v) and v!=0}
    if np.isfinite(fcf) and adj: fcf+=sum(adj.values()); out['fcf_adj']={k:float(v) for k,v in adj.items()}
    taxr=g(i,TAX); taxr=0.21 if not np.isfinite(taxr) or taxr<0 or taxr>0.5 else taxr
    ev=mve+(debt if np.isfinite(debt) else 0)-(cash if np.isfinite(cash) else 0)
    cogs=g(iT,COGS)
    R={}
    # Valorisation
    R['val_pe']=sdiv(mve,ni) if ni>0 else np.nan
    eps_fy,eps_tt=g(i,EPS),g(iT,EPS)
    if bas_i=='annual':  # résultat net trimestriel absent (ex. Japon) : BPA sur 12 mois calculé seul, à sa propre date de fin, s'il est cohérent
        eps_tt,why=eps_ttm_checked(i,qi)
        if why: out['eps_ttm_rejected']=why
    if bas_i=='annual' and np.isfinite(R['val_pe']) and eps_fy>0 and eps_tt>0 and abs(eps_tt/eps_fy-1)>1e-9:
        # le résultat net trimestriel manque mais le BPA trimestriel est publié : P/E recalé sur le BPA des 12 derniers mois
        R['val_pe']=R['val_pe']*eps_fy/eps_tt; out['pe_basis']='eps_ttm' 
    R['val_ps']=sdiv(mve,rev); R['val_pb']=sdiv(mve,eq) if eq>0 else np.nan
    R['val_pfcf']=sdiv(mve,fcf) if fcf>0 else np.nan
    R['val_ev_ebitda']=sdiv(ev,ebitda) if ebitda>0 else np.nan
    R['val_ev_ebit']=sdiv(ev,ebit) if ebit>0 else np.nan
    R['val_ev_sales']=sdiv(ev,rev); R['val_ev_fcf']=sdiv(ev,fcf) if fcf>0 else np.nan
    R['val_earn_yield']=(1/R['val_pe'] if np.isfinite(R['val_pe']) and R['val_pe']>0 else sdiv(ni,mve)); R['val_fcf_yield']=sdiv(fcf,mve)
    eps=eps_tt if np.isfinite(eps_tt) else g(iT,EPS); bvps=sdiv(eq,g(bT,SH))
    R['val_graham']=np.sqrt(22.5*eps*bvps) if eps>0 and bvps>0 else np.nan  # en devise des comptes
    # Rentabilité
    gp=g(iT,GP); gp=rev-cogs if not np.isfinite(gp) and np.isfinite(cogs) and cogs>0 else gp
    R['prof_gross_m']=sdiv(gp,rev); R['prof_ebitda_m']=sdiv(ebitda,rev); R['prof_op_m']=sdiv(ebit,rev)
    R['prof_net_m']=sdiv(ni,rev); R['prof_fcf_m']=sdiv(fcf,rev)
    R['prof_roe']=sdiv(ni,(eq+g(bT,EQ,1))/2 if np.isfinite(g(bT,EQ,1)) else eq) if eq>0 else np.nan
    R['prof_roa']=sdiv(ni,ta)
    ic=(eq if np.isfinite(eq) else 0)+(debt if np.isfinite(debt) else 0)-(cash if np.isfinite(cash) else 0)
    R['prof_roic']=sdiv(ebit*(1-taxr),ic) if ic>0 else np.nan
    R['prof_roce']=sdiv(ebit,ta-g(bT,CL))
    R['dupont_margin'],R['dupont_turnover'],R['dupont_leverage']=sdiv(ni,rev),sdiv(rev,ta),sdiv(ta,eq)
    # Croissance (annuelle, trimestrielle, TCAM, accélération)
    for k,names,src in [('rev',REV,i),('ebitda',EBITDA,i),('ebit',EBIT,i),('eps',EPS,i)]:
        s=series(src,names); R[f'gr_{k}_yoy']=sdiv(s.iloc[-1]-s.iloc[-2],abs(s.iloc[-2])) if len(s)>=2 else np.nan
        R[f'gr_{k}_cagr3']=cagr(s,3)
    sf=series(c,FCF); R['gr_fcf_yoy']=sdiv(sf.iloc[-1]-sf.iloc[-2],abs(sf.iloc[-2])) if len(sf)>=2 else np.nan
    qr=series(qi,REV)
    R['gr_rev_qoq']=sdiv(qr.iloc[-1]-qr.iloc[-2],qr.iloc[-2]) if len(qr)>=2 else np.nan
    R['gr_rev_q_yoy']=sdiv(qr.iloc[-1]-qr.iloc[-5],qr.iloc[-5]) if len(qr)>=5 else np.nan
    R['gr_accel']=(R['gr_rev_q_yoy']-R['gr_rev_yoy']) if np.isfinite(R['gr_rev_q_yoy']) and np.isfinite(R['gr_rev_yoy']) else np.nan
    sd=series(c,DIV); R['gr_div_yoy']=sdiv(abs(sd.iloc[-1])-abs(sd.iloc[-2]),abs(sd.iloc[-2])) if len(sd)>=2 and sd.iloc[-2]!=0 else np.nan
    # Liquidité
    R['liq_current']=sdiv(g(bT,CA),g(bT,CL)); R['liq_quick']=sdiv(g(bT,CA)-(g(bT,INV) if np.isfinite(g(bT,INV)) else 0),g(bT,CL))
    R['liq_cash']=sdiv(cash,g(bT,CL)); R['liq_wc_sales']=sdiv(g(bT,CA)-g(bT,CL),rev)
    # Solvabilité
    R['solv_de']=sdiv(debt,eq) if eq>0 else np.nan; R['solv_netdebt_ebitda']=sdiv(debt-cash,ebitda) if ebitda>0 else np.nan
    R['solv_gearing']=sdiv(debt-cash,eq) if eq>0 else np.nan; R['solv_int_cov']=sdiv(ebit,abs(g(iT,INT))) if np.isfinite(g(iT,INT)) and g(iT,INT)!=0 else np.nan
    R['solv_debt_assets']=sdiv(debt,ta); R['solv_equity_ratio']=sdiv(eq,ta)
    # Efficacité
    R['eff_asset_turn']=sdiv(rev,ta)
    R['eff_dio']=sdiv(g(bT,INV),cogs)*365 if np.isfinite(g(bT,INV)) else np.nan
    R['eff_dso']=sdiv(g(bT,AR),rev)*365; R['eff_dpo']=sdiv(g(bT,AP),cogs)*365
    R['eff_ccc']=np.nansum([R['eff_dio'],R['eff_dso']])-(R['eff_dpo'] if np.isfinite(R['eff_dpo']) else 0) if np.isfinite(R['eff_dso']) else np.nan
    # Qualité du cash
    R['cash_fcf_ni']=sdiv(fcf,ni) if ni>0 else np.nan; R['cash_ocf_ni']=sdiv(ocf,ni) if ni>0 else np.nan
    R['cash_capex_sales']=sdiv(abs(capex),rev); R['cash_capex_da']=sdiv(abs(capex),g(iT,DA))
    R['cash_sbc_sales']=sdiv(g(cT,SBC),rev); R['cash_accruals']=sdiv(ni-ocf,ta)
    # Rendement actionnaire
    dv,bb=abs(g(cT,DIV)) if np.isfinite(g(cT,DIV)) else 0,abs(g(cT,BUY)) if np.isfinite(g(cT,BUY)) else 0
    R['sh_payout']=sdiv(dv,ni) if ni>0 else np.nan; R['sh_div_yield']=sdiv(dv,mve); R['sh_buyback_yield']=sdiv(bb,mve)
    R['sh_yield']=sdiv(dv+bb,mve); R['sh_dilution']=sdiv(g(bT,SH,0)-g(bT,SH,1),g(bT,SH,1))
    out['ratios']={k:(None if not np.isfinite(v) else float(v)) for k,v in R.items()}
    out['val_base']={'mve':float(mve) if np.isfinite(mve) else None,'ev':float(ev) if np.isfinite(ev) else None}
    fl=lambda v: float(v) if v is not None and np.isfinite(v) else None
    out['ttm']={'revenue':fl(rev),'net_income':fl(ni),'net_income_pe':fl(sdiv(mve,R['val_pe'])) if np.isfinite(R['val_pe']) else None,
                'ebitda':fl(ebitda),'ebit':fl(ebit),'ocf':fl(ocf),'capex':fl(capex),'fcf':fl(fcf),'total_debt':fl(debt),'total_cash':fl(cash),'equity':fl(eq)}
    out['fcf_base']=float(fcf) if np.isfinite(fcf) else None; out['version']=DEEP_VERSION  # base des ratios de valorisation (recalage quotidien)
    # Historique des ratios clés + tendance (4-5 ans)
    hist={}
    years=list(i.columns)[::-1]
    for k,fn in {'marge_brute':lambda j:sdiv(g(i,GP,j),g(i,REV,j)),'marge_op':lambda j:sdiv(g(i,EBIT,j),g(i,REV,j)),
                 'marge_nette':lambda j:sdiv(g(i,NI,j),g(i,REV,j)),'roe':lambda j:sdiv(g(i,NI,j),g(b,EQ,j)),
                 'rotation_actifs':lambda j:sdiv(g(i,REV,j),g(b,TA,j)),'dette_fp':lambda j:sdiv(g(b,DEBT,j),g(b,EQ,j)),
                 'ca':lambda j:g(i,REV,j),'resultat_net':lambda j:g(i,NI,j),'fcf':lambda j:g(c,FCF,j)}.items():
        vals=[fn(j) for j in range(len(years)-1,-1,-1)]
        hist[k]=[None if not np.isfinite(v) else float(v) for v in vals]
    # P/E historique : cours à la clôture de l'exercice / BPA
    if price_hist is not None:
        pe=[]
        for j in range(len(years)-1,-1,-1):
            d=pd.Timestamp(i.columns[j]); e=g(i,EPS,j)
            p=price_hist[price_hist.index<=d]
            pe.append(float(p.iloc[-1]*fx/e) if len(p) and e and e>0 else None)
        hist['pe']=pe
    out['history']={'years':[str(pd.Timestamp(y).date()) for y in years],**hist}
    out['trend']={k:trend(pd.Series([x for x in v if x is not None])) for k,v in hist.items() if k in ('marge_brute','marge_op','marge_nette','roe','rotation_actifs')}
    out['trend']['dette_fp']=-trend(pd.Series([x for x in hist['dette_fp'] if x is not None]))
    # Filtres comptables
    out['piotroski'],out['piotroski_detail']=piotroski(i,b,c)
    out['altman']=altman(i,b,mve); out['beneish']=beneish(i,b,c)
    # Contrôles de cohérence internes
    chk=[]
    # contrôles sur l'exercice annuel publié (bases homogènes : actif, passif et flux du même exercice)
    ta,ocf,capex=g(b,TA),g(c,OCF),g(c,CAPEX)
    tl=g(b,TL);
    if np.isfinite(ta) and np.isfinite(tl) and np.isfinite(g(b,['Total Equity Gross Minority Interest'])):
        chk.append({'test':'Actif = Passif + Capitaux propres','ok':abs(ta-(tl+g(b,['Total Equity Gross Minority Interest'])))/ta<0.02})
    cfni=g(c,['Net Income From Continuing Operations'])
    if np.isfinite(cfni) and np.isfinite(g(i,['Net Income From Continuing Operation Net Minority Interest','Net Income'])):
        x=g(i,['Net Income Continuous Operations','Net Income Including Noncontrolling Interests','Net Income From Continuing Operation Net Minority Interest','Net Income'])
        pt=g(i,['Pretax Income'])  # en IFRS / normes japonaises, le tableau de flux part souvent du résultat avant impôt
        ok=abs(cfni-x)/max(abs(x),1)<0.05 or (np.isfinite(pt) and abs(cfni-pt)/max(abs(pt),1)<0.05)
        chk.append({'test':'Résultat du tableau de flux = résultat net ou avant impôt du compte de résultat','ok':bool(ok)})
    if np.isfinite(g(c,FCF)) and np.isfinite(ocf) and np.isfinite(capex):
        chk.append({'test':'FCF = flux opérationnel − capex','ok':abs(g(c,FCF)-(ocf+capex))/max(abs(ocf),1)<0.03})
    # v3 : le FCF sur 12 mois est calculé (flux opérationnel − capex à la même date) ; contrôle à la place : les trimestres du dernier
    # exercice redonnent l'exercice annuel. En cas d'écart, les ratios sont calculés sur l'exercice annuel (signalé, pas compté comme erreur).
    LBL={'Total Revenue':'CA','Operating Cash Flow':'flux opérationnel'}
    for nm,fr in (('income',iT),('cashflow',cT)):
        qc=fr.attrs.get('q_check')
        if not qc: continue
        if qc['ok']: chk.append({'test':f"Trimestres du dernier exercice = exercice annuel ({LBL.get(qc['row'],qc['row'])})",'ok':True})
        else: out['basis']['q_note']=f"Trimestres publiés incohérents avec l’exercice annuel ({LBL.get(qc['row'],qc['row'])}, écart {qc['gap']*100:.0f} %) — ratios calculés sur l’exercice annuel"
    out['checks']=chk
    # Recoupement externe SEC (sociétés US)
    if base.get('country')=='United States' and base.get('financialCurrency')=='USD':
        out['sec']=sec_check(sym,g(i,REV),g(i,NI),str(pd.Timestamp(i.columns[0]).date()))  # exercice annuel publié (comparable au 10-K)
    # Révisions, surprises, initiés, institutionnels, recommandations
    try:
        et=t.eps_trend
        if et is not None and not et.empty and '0y' in et.index:
            r=et.loc['0y']; out['rev_30d']=sdiv(r['current']-r['30daysAgo'],abs(r['30daysAgo'])); out['rev_90d']=sdiv(r['current']-r['90daysAgo'],abs(r['90daysAgo']))
    except Exception: pass
    try:
        er=t.eps_revisions
        if er is not None and not er.empty and '0y' in er.index:
            r=er.loc['0y']; out['rev_up30']=float(r.get('upLast30days',0) or 0); out['rev_down30']=float(r.get('downLast30days',0) or 0)
    except Exception: pass
    try:
        ed=t.get_earnings_dates(limit=12)
        if ed is not None and not ed.empty:
            ed=ed.dropna(subset=['Reported EPS']).head(4); out['surprises']=[float(x) for x in ed['Surprise(%)'].dropna().values]
    except Exception: pass
    try:
        ip=t.insider_purchases
        if ip is not None and not ip.empty:
            row=ip[ip.iloc[:,0].astype(str).str.contains('Net Shares Purchased',case=False)]
            if len(row): out['insider_net_shares_6m']=float(row.iloc[0,1]); out['insider_net_pct']=float(ip[ip.iloc[:,0].astype(str).str.contains('% Net Shares',case=False)].iloc[0,1]) if (ip.iloc[:,0].astype(str).str.contains('% Net Shares',case=False)).any() else None
    except Exception: pass
    try:
        ih=t.institutional_holders
        if ih is not None and not ih.empty and 'pctChange' in ih.columns: out['inst_change']=float(ih['pctChange'].astype(float).mean())
    except Exception: pass
    try:
        rc=t.recommendations
        if rc is not None and len(rc)>=2:
            sc=lambda r:(2*r['strongBuy']+r['buy']-r['sell']-2*r['strongSell'])/max(r[['strongBuy','buy','hold','sell','strongSell']].sum(),1)
            out['reco_trend']=float(sc(rc.iloc[0])-sc(rc.iloc[-1])); out['reco_now']=float(sc(rc.iloc[0]))
    except Exception: pass
    out['fiscal_year_end']=str(pd.Timestamp(i.columns[0]).date())
    out['semiannual']=bool(qi is None or qi.empty)
    return out
