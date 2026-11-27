import numpy as np, pandas as pd
def sma(s,n): return s.rolling(n).mean()
def ema(s,n): return s.ewm(span=n,adjust=False).mean()
def wma(s,n): w=np.arange(1,n+1); return s.rolling(n).apply(lambda x:(x*w).sum()/w.sum(),raw=True)
def rma(s,n): return s.ewm(alpha=1/n,adjust=False).mean()
def compute(df, bench=None):
    o,h,l,c,v=df.Open,df.High,df.Low,df.Close,df.Volume; X=pd.DataFrame(index=df.index)
    # Tendance
    for n in (20,50,100,200): X[f'SMA{n}']=sma(c,n)
    for n in (9,21,50,200): X[f'EMA{n}']=ema(c,n)
    X['WMA20']=wma(c,20); X['HMA20']=wma(2*wma(c,10)-wma(c,20),int(np.sqrt(20)))
    e=ema(c,20); X['DEMA20']=2*e-ema(e,20); e2=ema(e,20); X['TEMA20']=3*e-3*e2+ema(e2,20)
    X['MACD']=ema(c,12)-ema(c,26); X['MACD_signal']=ema(X.MACD,9); X['MACD_hist']=X.MACD-X.MACD_signal
    tr=pd.concat([h-l,(h-c.shift()).abs(),(l-c.shift()).abs()],axis=1).max(axis=1); X['ATR14']=rma(tr,14)
    up,dn=h.diff(),-l.diff(); pdm=np.where((up>dn)&(up>0),up,0.); mdm=np.where((dn>up)&(dn>0),dn,0.)
    pdi=100*rma(pd.Series(pdm,index=c.index),14)/X.ATR14; mdi=100*rma(pd.Series(mdm,index=c.index),14)/X.ATR14
    X['+DI'],X['-DI']=pdi,mdi; X['ADX14']=rma(100*(pdi-mdi).abs()/(pdi+mdi),14)
    X['Aroon_up']=h.rolling(26).apply(lambda x:100*np.argmax(x)/25,raw=True); X['Aroon_down']=l.rolling(26).apply(lambda x:100*np.argmin(x)/25,raw=True)
    X['Ichi_tenkan']=(h.rolling(9).max()+l.rolling(9).min())/2; X['Ichi_kijun']=(h.rolling(26).max()+l.rolling(26).min())/2
    X['Ichi_spanA']=((X.Ichi_tenkan+X.Ichi_kijun)/2).shift(26); X['Ichi_spanB']=((h.rolling(52).max()+l.rolling(52).min())/2).shift(26); X['Ichi_chikou']=c.shift(-26)
    # Supertrend (10,3)
    hl2=(h+l)/2; ub=hl2+3*rma(tr,10); lb=hl2-3*rma(tr,10); st=pd.Series(np.nan,index=c.index); d=1
    fu,fl=ub.copy(),lb.copy()
    for i in range(1,len(c)):
        fu.iloc[i]=ub.iloc[i] if (ub.iloc[i]<fu.iloc[i-1] or c.iloc[i-1]>fu.iloc[i-1]) else fu.iloc[i-1]
        fl.iloc[i]=lb.iloc[i] if (lb.iloc[i]>fl.iloc[i-1] or c.iloc[i-1]<fl.iloc[i-1]) else fl.iloc[i-1]
        d= 1 if c.iloc[i]>fu.iloc[i-1] else (-1 if c.iloc[i]<fl.iloc[i-1] else d); st.iloc[i]=fl.iloc[i] if d==1 else fu.iloc[i]
    X['Supertrend']=st
    # Parabolic SAR
    sar=np.zeros(len(c)); bull=True; af=.02; ep=h.iloc[0]; sar[0]=l.iloc[0]
    for i in range(1,len(c)):
        sar[i]=sar[i-1]+af*(ep-sar[i-1])
        if bull:
            sar[i]=min(sar[i],l.iloc[i-1],l.iloc[i-2] if i>1 else l.iloc[i-1])
            if l.iloc[i]<sar[i]: bull=False; sar[i]=ep; ep=l.iloc[i]; af=.02
            elif h.iloc[i]>ep: ep=h.iloc[i]; af=min(af+.02,.2)
        else:
            sar[i]=max(sar[i],h.iloc[i-1],h.iloc[i-2] if i>1 else h.iloc[i-1])
            if h.iloc[i]>sar[i]: bull=True; sar[i]=ep; ep=h.iloc[i]; af=.02
            elif l.iloc[i]<ep: ep=l.iloc[i]; af=min(af+.02,.2)
    X['PSAR']=sar
    # Momentum
    dlt=c.diff(); X['RSI14']=100-100/(1+rma(dlt.clip(lower=0),14)/rma(-dlt.clip(upper=0),14))
    ll,hh=l.rolling(14).min(),h.rolling(14).max(); X['Stoch_K']=sma(100*(c-ll)/(hh-ll),3); X['Stoch_D']=sma(X.Stoch_K,3)
    r=X.RSI14; X['StochRSI']=100*(r-r.rolling(14).min())/(r.rolling(14).max()-r.rolling(14).min())
    X['Williams_R']=-100*(hh-c)/(hh-ll)
    tp=(h+l+c)/3; X['CCI20']=(tp-sma(tp,20))/(0.015*tp.rolling(20).apply(lambda x:np.abs(x-x.mean()).mean(),raw=True))
    X['ROC12']=100*c.pct_change(12); X['MOM10']=c.diff(10); X['TRIX15']=100*ema(ema(ema(c,15),15),15).pct_change()
    X['PPO']=100*(ema(c,12)-ema(c,26))/ema(c,26); X['AO']=sma(hl2,5)-sma(hl2,34)
    bp=c-pd.concat([l,c.shift()],axis=1).min(axis=1); trr=pd.concat([h,c.shift()],axis=1).max(axis=1)-pd.concat([l,c.shift()],axis=1).min(axis=1)
    X['UltOsc']=100*(4*bp.rolling(7).sum()/trr.rolling(7).sum()+2*bp.rolling(14).sum()/trr.rolling(14).sum()+bp.rolling(28).sum()/trr.rolling(28).sum())/7
    # Volatilité
    m,sd=sma(c,20),c.rolling(20).std(ddof=0); X['BB_mid'],X['BB_up'],X['BB_low']=m,m+2*sd,m-2*sd
    X['BB_%B']=(c-X.BB_low)/(X.BB_up-X.BB_low); X['BB_width']=(X.BB_up-X.BB_low)/m
    X['Keltner_up']=ema(c,20)+2*X.ATR14; X['Keltner_low']=ema(c,20)-2*X.ATR14
    X['Donchian_up']=h.rolling(20).max(); X['Donchian_low']=l.rolling(20).min()
    lr=np.log(c).diff()
    for n in (20,60,252): X[f'VolHist{n}']=lr.rolling(n).std()*np.sqrt(252)
    X['Chandelier_long']=h.rolling(22).max()-3*X.ATR14
    # Volume
    X['OBV']=(np.sign(c.diff()).fillna(0)*v).cumsum()
    mfm=((c-l)-(h-c))/(h-l).replace(0,np.nan); X['AD_line']=(mfm*v).cumsum(); X['CMF20']=(mfm*v).rolling(20).sum()/v.rolling(20).sum()
    rmf=tp*v; pos=rmf.where(tp>tp.shift(),0).rolling(14).sum(); neg=rmf.where(tp<tp.shift(),0).rolling(14).sum(); X['MFI14']=100-100/(1+pos/neg)
    X['VolMA20']=sma(v,20); X['RelVolume']=v/X.VolMA20; X['ForceIdx13']=ema(c.diff()*v,13)
    X['VWAP_roll20']=(tp*v).rolling(20).sum()/v.rolling(20).sum()
    # Structure
    X['High52w']=h.rolling(252).max(); X['Low52w']=l.rolling(252).min(); X['Dist_ATH_%']=100*(c/h.cummax()-1)
    X['GoldenCross']=(X.SMA50>X.SMA200)&(X.SMA50.shift()<=X.SMA200.shift()); X['DeathCross']=(X.SMA50<X.SMA200)&(X.SMA50.shift()>=X.SMA200.shift())
    P=(h.shift()+l.shift()+c.shift())/3; X['Pivot']=P; X['R1']=2*P-l.shift(); X['S1']=2*P-h.shift(); X['R2']=P+(h.shift()-l.shift()); X['S2']=P-(h.shift()-l.shift())
    hi,lo=h.rolling(252).max(),l.rolling(252).min()
    for f in (.236,.382,.5,.618,.786): X[f'Fib{f}']=hi-(hi-lo)*f
    body=(c-o).abs(); rng=(h-l)
    X['Doji']=body<=0.1*rng; X['Hammer']=((pd.concat([o,c],axis=1).min(axis=1)-l)>=2*body)&((h-pd.concat([o,c],axis=1).max(axis=1))<=body)
    X['Engulf_bull']=(c>o)&(c.shift()<o.shift())&(c>=o.shift())&(o<=c.shift()); X['Engulf_bear']=(c<o)&(c.shift()>o.shift())&(o>=c.shift())&(c<=o.shift())
    if bench is not None:
        rs=c/bench.reindex(c.index).ffill(); X['RS_vs_bench']=rs; X['RS_Mansfield']=100*(rs/sma(rs,252)-1)
    X['Mom_12_1']=c.shift(21)/c.shift(252)-1
    return X
