"""Niveau 4 : construction du portefeuille — Markowitz (Sharpe max, variance min), équipondéré, Black-Litterman,
contributions au risque, corrélations, répartitions. Plafond 15 % par ligne (règle validée)."""
import numpy as np, pandas as pd, yfinance as yf, json, warnings
from scipy.optimize import minimize
warnings.filterwarnings('ignore')
CAP=0.15

def opt(mu, S, rf, kind):
    n=len(mu); w0=np.ones(n)/n; bnd=[(0,CAP)]*n; cons=[{'type':'eq','fun':lambda w:w.sum()-1}]
    if kind=='minvar': f=lambda w:w@S@w
    else: f=lambda w:-(w@mu-rf)/np.sqrt(w@S@w)
    r=minimize(f,w0,bounds=bnd,constraints=cons,method='SLSQP',options={'maxiter':500})
    return r.x if r.success else w0

def stats_(w,mu,S,rf):
    er=float(w@mu); v=float(np.sqrt(w@S@w)); return {'exp_return':er,'vol':v,'sharpe':(er-rf)/v if v else None}

def run(port, views, rf):
    """port : sortie de portfolio.run() ; views : {ticker: rendement attendu 12 mois (modèle de rating), conviction}"""
    pos=port['positions']; tk=[p['ticker'] for p in pos]
    px=yf.download(tk+['EURUSD=X'],period='2y',auto_adjust=True,progress=False)['Close']
    px.index=pd.to_datetime(px.index).tz_localize(None)
    import fxrates  # taux EUR/USD fiable (FRED, sinon horaire à midi New York) — la barre quotidienne Yahoo porte le taux de la veille
    px,_=fxrates.fill_missing_closes(px[px.index<pd.Timestamp.today().normalize()],tk)
    eu=fxrates.eurusd(start=str(px.index[0].date()))[0].reindex(px.index).ffill().bfill()
    P=pd.DataFrame({p['ticker']:(px[p['ticker']]/eu if p['yf_ccy']=='USD' else px[p['ticker']]) for p in pos}).ffill().dropna()
    P=P[P.index<pd.Timestamp.today().normalize()]  # séances closes uniquement
    # Rendements hebdomadaires : les clôtures européennes (17h30) et américaines (22h) ne sont pas simultanées ;
    # en quotidien, les corrélations Europe / États-Unis seraient sous-estimées (biais de non-synchronicité)
    R=P.resample('W-FRI').last().pct_change().dropna(); S=R.cov().values*52; mu_hist=R.mean().values*52
    w_cur=np.array([p['weight'] for p in pos]); n=len(tk)
    # Black-Litterman : a priori = rendements implicites du portefeuille actuel ; vues = rendements attendus du modèle
    delta=2.5; tau=0.05; pi=delta*S@w_cur
    Pm=[]; Q=[]; Om=[]
    for j,t in enumerate(tk):
        v=views.get(t)
        if v and v.get('exp') is not None and np.isfinite(v['exp']):
            row=np.zeros(n); row[j]=1; Pm.append(row); Q.append(v['exp'])
            conf={3:0.75,2:0.5,1:0.25}.get(v.get('conv',1),0.25)
            Om.append(tau*S[j,j]*(1-conf)/conf)
    if Pm:
        Pm=np.array(Pm); Q=np.array(Q); Om=np.diag(Om)
        A=np.linalg.inv(tau*S); B=Pm.T@np.linalg.inv(Om)@Pm
        mu_bl=np.linalg.inv(A+B)@(A@pi+Pm.T@np.linalg.inv(Om)@Q)
    else: mu_bl=pi
    out={'tickers':tk,'names':[p['name'] for p in pos],'rf':rf,'method':{
        'current':w_cur,'equal':np.ones(n)/n,'max_sharpe_hist':opt(mu_hist,S,rf,'sharpe'),'min_var':opt(mu_hist,S,rf,'minvar'),'black_litterman':opt(mu_bl,S,rf,'sharpe')}}
    res={}
    for k,w in out['method'].items():
        st=stats_(w,mu_bl,S,rf); st_h=stats_(w,mu_hist,S,rf)
        res[k]={'weights':[round(float(x),4) for x in w],'exp_return_bl':st['exp_return'],'vol':st['vol'],'sharpe_bl':st['sharpe'],'hist_return':st_h['exp_return'],'sharpe_hist':st_h['sharpe']}
    sp=np.sqrt(w_cur@S@w_cur); rc=w_cur*(S@w_cur)/sp
    corr=R.corr().values
    return {'tickers':tk,'names':out['names'],'portfolios':res,'mu_bl':[float(x) for x in mu_bl],'mu_prior':[float(x) for x in pi],
            'risk_contrib':[float(x/sp) for x in rc],'vol_portfolio':float(sp),'corr':[[round(float(x),3) for x in r] for r in corr],
            'notes':'15% cap per line. Covariances and correlations on weekly returns (2 years). Black-Litterman: prior = implied returns of the current portfolio (δ = 2.5, τ = 0.05); views = expected return from the rating engine, with confidence set by conviction (1→25%, 2→50%, 3→75%). Equal weight often beats Markowitz out of sample (as the portfolio management course points out), so both are shown.'}  # site en anglais (3/10/2026)
