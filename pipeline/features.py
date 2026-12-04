"""Caractéristiques de prix : momentum, risque, indicateurs techniques (signaux par famille) et analyse graphique."""
import numpy as np, pandas as pd, warnings
warnings.filterwarnings('ignore')
from indicators import compute
from chart_patterns import pivots, levels as sr_levels, trendlines, patterns, divergence

BULL={'Double creux','Tête-épaules inversée (haussier)','Triangle ascendant (haussier)','Canal haussier (sommets et creux montants)'}
BEAR={'Double sommet','Tête-épaules (baissier)','Triangle descendant (baissier)','Canal baissier'}
EN={'Double creux':'Double bottom','Double sommet':'Double top','Tête-épaules (baissier)':'Head & shoulders (bearish)','Tête-épaules inversée (haussier)':'Inverse head & shoulders (bullish)',
    'Triangle symétrique':'Symmetrical triangle','Triangle ascendant (haussier)':'Ascending triangle (bullish)','Triangle descendant (baissier)':'Descending triangle (bearish)',
    'Canal haussier (sommets et creux montants)':'Rising channel','Canal baissier':'Falling channel','Divergence baissière RSI':'Bearish RSI divergence','Divergence haussière RSI':'Bullish RSI divergence'}

def trend_state(x):
    if len(x)<55: return 'Neutral'
    m1,m2=x.rolling(20).mean().iloc[-1],x.rolling(50).mean().iloc[-1]; c=x.iloc[-1]
    return 'Bullish' if c>m1>m2 else ('Bearish' if c<m1<m2 else 'Neutral')

def sig(cond_pos, cond_neg):
    return 1 if cond_pos else (-1 if cond_neg else 0)

def price_features(d, keep_series=False):
    """d : DataFrame OHLCV ajusté, index date, séances closes uniquement."""
    d=d.dropna(subset=['Close'])
    if len(d)<130: return None
    c=d.Close; r=c.pct_change().dropna(); f={}
    def ret(a,b):
        if len(c)>a: return float(c.iloc[-1-b]/c.iloc[-1-a]-1)
        return np.nan
    f['mom12_1']=ret(252,21) if len(c)>252 else ret(len(c)-1,21)
    f['mom6_1']=ret(126,21); f['ret_1d']=ret(1,0); f['ret_1w']=ret(5,0); f['ret_1m']=ret(21,0); f['ret_3m']=ret(63,0); y0=pd.Timestamp(f'{c.index[-1].year}-01-01'); cb=c[c.index<y0]
    # YTD = dernier cours / dernière clôture de l'année précédente − 1 (corrigé le 3/10/2026 : la base était la 1re séance de l'année) ;
    # société introduite cette année : base = 1re cotation
    f['ret_ytd']=float(c.iloc[-1]/(cb.iloc[-1] if len(cb) else c[c.index>=y0].iloc[0])-1)
    f['ret_1y']=ret(252,0) if len(c)>252 else np.nan
    vol=r.iloc[-252:].std()*np.sqrt(252); f['vol_1y']=float(vol)
    f['mom_riskadj']=f['mom12_1']/vol if vol and np.isfinite(f['mom12_1']) else np.nan
    hi=d.High.iloc[-252:].max(); f['dist_52wh']=float(c.iloc[-1]/hi-1)
    cum=(1+r.iloc[-252:]).cumprod(); f['maxdd_1y']=float((cum/cum.cummax()-1).min())
    f['cvar95']=float(r.iloc[-252:][r.iloc[-252:]<=np.percentile(r.iloc[-252:],5)].mean())
    dd=d.iloc[-300:]
    X=compute(dd); L=X.iloc[-1]; p=float(c.iloc[-1])
    f['above_sma200']=float(p>L.SMA200) if np.isfinite(L.SMA200) else np.nan
    f['atr']=float(L.ATR14); f['rsi']=float(L.RSI14)
    # --- Signaux techniques par famille (+1 / 0 / -1) ---
    tr=[sig(p>L.SMA50,p<L.SMA50), sig(L.SMA50>L.SMA200,L.SMA50<L.SMA200),
        sig(L.ADX14>25 and L['+DI']>L['-DI'], L.ADX14>25 and L['-DI']>L['+DI']),
        sig(p>max(L.Ichi_spanA,L.Ichi_spanB), p<min(L.Ichi_spanA,L.Ichi_spanB)), sig(p>L.Supertrend,p<L.Supertrend),
        sig(p>L.PSAR,p<L.PSAR), sig(L.MACD>0,L.MACD<0)]
    osc=[ (1 if 50<=L.RSI14<=70 else (-1 if (L.RSI14>80 or 30<=L.RSI14<40) else 0)), sig(L.MACD>L.MACD_signal,L.MACD<L.MACD_signal),
          sig(L.Stoch_K>L.Stoch_D and L.Stoch_K<80, L.Stoch_K<L.Stoch_D and L.Stoch_K>20), sig(L.CCI20>100,L.CCI20<-100), sig(L.ROC12>0,L.ROC12<0)]
    bw=X.BB_width.iloc[-126:]
    volf=[ (1 if 0.5<=L['BB_%B']<=1.0 else (-1 if L['BB_%B']<0.2 else 0)), sig(p>L.Keltner_up,p<L.Keltner_low),
           sig(X.ATR14.iloc[-1]>X.ATR14.iloc[-20] and c.iloc[-1]>c.iloc[-20], X.ATR14.iloc[-1]>X.ATR14.iloc[-20] and c.iloc[-1]<c.iloc[-20]),
           sig(p>L.Donchian_up*0.99, p<L.Donchian_low*1.01)]
    up=dd.Close.diff()>0; vv=dd.Volume.iloc[-20:]
    vfam=[ sig(X.OBV.iloc[-1]>X.OBV.iloc[-20],X.OBV.iloc[-1]<X.OBV.iloc[-20]), sig(L.CMF20>0.05,L.CMF20<-0.05),
           (1 if 50<=L.MFI14<=80 else (-1 if L.MFI14<40 or L.MFI14>85 else 0)),
           sig(vv[up.iloc[-20:]].mean()>vv[~up.iloc[-20:]].mean(), vv[up.iloc[-20:]].mean()<vv[~up.iloc[-20:]].mean())]
    fam={'trend':tr,'oscillators':osc,'volatility':volf,'volume':vfam}
    f['tech_fam']={k:float((np.nanmean(v)+1)*50) for k,v in fam.items()}
    f['tech_score']=float(np.mean(list(f['tech_fam'].values())))
    f['tech_signals']={k:[int(x) for x in v] for k,v in fam.items()}
    # --- Analyse graphique ---
    g=dd.iloc[-260:]
    P=pivots(g); sup,res=sr_levels(P,p); th,tl=trendlines(g,P); pats=patterns(g,P); divs=divergence(g,P,X.RSI14.iloc[-260:])
    td=trend_state(c); tw=trend_state(c.resample('W').last()); tm=trend_state(c.resample('ME').last())
    f['trend_d'],f['trend_w'],f['trend_m']=td,tw,tm
    val={'Bullish':1,'Bearish':-1,'Neutral':0}
    f['g_mtf']=(val[td]+val[tw]+val[tm]+3)/6*100
    nb=sum(1 for x in pats if x in BULL or 'haussière' in x); ns=sum(1 for x in pats if x in BEAR or 'baissière' in x)
    f['g_pattern']=float(np.clip(50+25*(nb-ns),0,100))
    s_list=[a for a,_ in sup]; r_list=[a for a,_ in res]
    if r_list and s_list:
        upr=(min(r_list)-p)/p; dnr=(p-max(s_list))/p; f['g_sr']=float(100*upr/(upr+dnr)) if upr+dnr>0 else 50
    elif not r_list: f['g_sr']=80.0  # plus de résistance : ciel dégagé
    else: f['g_sr']=30.0  # pas de support identifié sous le cours
    slopes=[t[0][0] for t in (th,tl) if t]
    f['g_channel']=80.0 if slopes and all(s>0 for s in slopes) else (20.0 if slopes and all(s<0 for s in slopes) else 50.0)
    f['g_div']=80.0 if any('haussière' in x for x in divs) else (20.0 if any('baissière' in x for x in divs) else 50.0)
    f['supports']=[round(float(a),4) for a in s_list]; f['resistances']=[round(float(a),4) for a in r_list]
    # nombre de sommets / creux qui forment chaque niveau (affiché sous le graphique, 3/10/2026)
    f['sr_touches']={'sup':[int(n) for _,n in sup],'res':[int(n) for _,n in res]}
    f['patterns']=[EN.get(x,x.replace('Cassure haussière avec volume','Bullish breakout on volume').replace('Cassure baissière avec volume','Bearish breakdown on volume')) for x in pats]+[EN.get(x,x) for x in divs]
    if keep_series:
        f['series']={'d':[str(x.date()) for x in g.index],'o':[round(float(x),4) for x in g.Open],'h':[round(float(x),4) for x in g.High],'l':[round(float(x),4) for x in g.Low],
                     'c':[round(float(x),4) for x in g.Close],'v':[int(x) if np.isfinite(x) else 0 for x in g.Volume],
                     'sma50':[None if not np.isfinite(x) else round(float(x),4) for x in X.SMA50.iloc[-260:]],'sma200':[None if not np.isfinite(x) else round(float(x),4) for x in X.SMA200.iloc[-260:]],
                     'rsi':[None if not np.isfinite(x) else round(float(x),2) for x in X.RSI14.iloc[-260:]],
                     'lines':[{'from':str(g.index[t[1]].date()),'v0':float(np.polyval(t[0],t[1])),'v1':float(np.polyval(t[0],len(g)-1)),'kind':k} for t,k in ((th,'resistance'),(tl,'support')) if t]}
    return f
