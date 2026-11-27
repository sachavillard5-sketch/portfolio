import numpy as np, pandas as pd
from scipy import stats
def perf(r, b, rf_annual, periods=252):
    """r, b : rendements journaliers action et benchmark ; rf : taux sans risque annuel."""
    d=pd.concat([r,b],axis=1).dropna(); r,b=d.iloc[:,0],d.iloc[:,1]; rf=rf_annual/periods
    ex=r-rf; exb=b-rf; n=len(r); ann=periods
    cum=(1+r).cumprod(); dd=cum/cum.cummax()-1; mdd=dd.min()
    cagr=cum.iloc[-1]**(ann/n)-1; vol=r.std()*np.sqrt(ann)
    down=r[r<rf]-rf; dvol=np.sqrt((down**2).sum()/n)*np.sqrt(ann)
    lr=stats.linregress(exb,ex); beta,alpha_d,rval=lr.slope,lr.intercept,lr.rvalue
    pval=2*stats.t.sf(abs(alpha_d/lr.intercept_stderr),n-2)  # test de l'alpha (intercept), pas du beta
    te=(r-b).std()*np.sqrt(ann)
    ulcer=np.sqrt((dd**2).mean()); var95=np.percentile(r,5); cvar95=r[r<=var95].mean()
    z=stats.norm.ppf(.05); s,k=stats.skew(r),stats.kurtosis(r); zcf=z+(z**2-1)*s/6+(z**3-3*z)*k/24-(2*z**3-5*z)*s**2/36
    up=b>0; dn=b<0
    dd_dur=(dd<0).astype(int).groupby((dd==0).cumsum()).sum().max()
    gains=r[r>0].sum(); losses=-r[r<0].sum(); thr=0
    return {
     'Rendement annualisé':cagr,'Volatilité':vol,'Sharpe':ex.mean()/r.std()*np.sqrt(ann),'Sortino':(r.mean()-rf)*ann/dvol,
     'Treynor':(cagr-rf_annual)/beta,'Alpha Jensen (an.)':alpha_d*ann,'Alpha p-value':pval,'Beta':beta,'R²':rval**2,
     'Information ratio':(r-b).mean()*ann/te,'Tracking error':te,'M² (Modigliani)':(ex.mean()/r.std())*b.std()*np.sqrt(ann)+rf_annual,
     'Calmar':cagr/abs(mdd),'Sterling':cagr/abs(dd.nsmallest(int(n*.05)).mean()),'Ulcer index':ulcer,'Martin (UPI)':(cagr-rf_annual)/ulcer,
     'Omega (0%)':gains/losses,'Drawdown max':mdd,'Durée max DD (jours)':int(dd_dur),'VaR 95% hist (1j)':var95,'CVaR 95% (1j)':cvar95,
     'VaR 95% Cornish-Fisher':r.mean()+zcf*r.std(),'Skewness':s,'Kurtosis':k,'Up capture':r[up].mean()/b[up].mean(),'Down capture':r[dn].mean()/b[dn].mean(),
     'Taux de jours gagnants':(r>0).mean(),'Gain/perte moyen':r[r>0].mean()/abs(r[r<0].mean()),'Tail ratio':abs(np.percentile(r,95)/np.percentile(r,5)),
    }
