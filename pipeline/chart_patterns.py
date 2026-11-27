import numpy as np, pandas as pd
def pivots(df, atr_mult=2.0):
    """ZigZag basé sur l'ATR : sommets/creux significatifs."""
    h,l,c=df.High.values,df.Low.values,df.Close.values
    tr=np.maximum(h[1:]-l[1:],np.maximum(abs(h[1:]-c[:-1]),abs(l[1:]-c[:-1]))); atr=pd.Series(np.r_[tr[0],tr]).ewm(alpha=1/14).mean().values
    piv=[]; trend=0; ext_i=0
    for i in range(1,len(c)):
        th=atr_mult*atr[i]
        if trend>=0:
            if h[i]>=h[ext_i]: ext_i=i
            elif h[ext_i]-l[i]>th: piv.append((ext_i,h[ext_i],'H')); trend=-1; ext_i=i
        if trend<0:
            if l[i]<=l[ext_i]: ext_i=i
            elif h[i]-l[ext_i]>th: piv.append((ext_i,l[ext_i],'L')); trend=1; ext_i=i
    return piv
def levels(piv, price, tol=0.02):
    """Supports/résistances = grappes de pivots, force = nb de touches."""
    pts=sorted(p for _,p,_ in piv); cl=[]
    for p in pts:
        if cl and abs(p-np.mean(cl[-1]))/np.mean(cl[-1])<tol: cl[-1].append(p)
        else: cl.append([p])
    L=[(np.mean(c),len(c)) for c in cl if len(c)>=2]
    sup=sorted([x for x in L if x[0]<price],key=lambda x:-x[0])[:3]; res=sorted([x for x in L if x[0]>price],key=lambda x:x[0])[:3]
    return sup,res
def trendlines(df,piv,n=4):
    H=[(i,p) for i,p,t in piv if t=='H'][-n:]; Lo=[(i,p) for i,p,t in piv if t=='L'][-n:]
    fit=lambda P: np.polyfit([a for a,_ in P],[b for _,b in P],1) if len(P)>=2 else None
    out=[]
    for P in (H,Lo):
        f=fit(P); out.append((f,P[0][0]) if f is not None else None)
    return out
def patterns(df,piv,tol=0.03):
    out=[]; P=piv[-6:]; c=df.Close.values; v=df.Volume
    Hs=[x for x in P if x[2]=='H']; Ls=[x for x in P if x[2]=='L']
    if len(Hs)>=2 and abs(Hs[-1][1]-Hs[-2][1])/Hs[-2][1]<tol and Ls and Ls[-1][0]>Hs[-2][0]: out.append('Double sommet')
    if len(Ls)>=2 and abs(Ls[-1][1]-Ls[-2][1])/Ls[-2][1]<tol and Hs and Hs[-1][0]>Ls[-2][0]: out.append('Double creux')
    if len(Hs)>=3:
        a,b,cc=Hs[-3][1],Hs[-2][1],Hs[-1][1]
        if b>a*1.03 and b>cc*1.03 and abs(a-cc)/a<0.05: out.append('Tête-épaules (baissier)')
    if len(Ls)>=3:
        a,b,cc=Ls[-3][1],Ls[-2][1],Ls[-1][1]
        if b<a*0.97 and b<cc*0.97 and abs(a-cc)/a<0.05: out.append('Tête-épaules inversée (haussier)')
    if len(Hs)>=2 and len(Ls)>=2:
        hs=Hs[-1][1]-Hs[-2][1]; ls=Ls[-1][1]-Ls[-2][1]
        if hs<0 and ls>0: out.append('Triangle symétrique')
        elif abs(hs)/Hs[-1][1]<0.02 and ls>0: out.append('Triangle ascendant (haussier)')
        elif hs<0 and abs(ls)/Ls[-1][1]<0.02: out.append('Triangle descendant (baissier)')
        elif hs>0 and ls>0: out.append('Canal haussier (sommets et creux montants)')
        elif hs<0 and ls<0: out.append('Canal baissier')
    # Résolution des conflits : on garde la figure dont le dernier pivot est le plus récent
    if 'Double sommet' in out and 'Double creux' in out:
        out.remove('Double creux' if Hs[-1][0]>Ls[-1][0] else 'Double sommet')
    rv=v.iloc[-1]/v.rolling(20).mean().iloc[-1]
    if c[-1]>df.High.iloc[-21:-1].max() and rv>1.5: out.append(f'Cassure haussière avec volume x{rv:.1f}')
    if c[-1]<df.Low.iloc[-21:-1].min() and rv>1.5: out.append(f'Cassure baissière avec volume x{rv:.1f}')
    return out
def mtf(d):
    """Tendance multi-horizons : journalier / hebdo / mensuel."""
    r={}
    for name,rule in [('Jour',None),('Semaine','W'),('Mois','ME')]:
        x=d.Close if rule is None else d.Close.resample(rule).last()
        m1,m2=x.rolling(20).mean().iloc[-1],x.rolling(50).mean().iloc[-1]
        r[name]='Haussière' if x.iloc[-1]>m1>m2 else ('Baissière' if x.iloc[-1]<m1<m2 else 'Neutre')
    return r
def divergence(df,piv,rsi):
    Hs=[(i,p) for i,p,t in piv if t=='H'][-2:]; Ls=[(i,p) for i,p,t in piv if t=='L'][-2:]
    out=[]
    if len(Hs)==2 and Hs[1][1]>Hs[0][1] and rsi.iloc[Hs[1][0]]<rsi.iloc[Hs[0][0]]: out.append('Divergence baissière RSI')
    if len(Ls)==2 and Ls[1][1]<Ls[0][1] and rsi.iloc[Ls[1][0]]>rsi.iloc[Ls[0][0]]: out.append('Divergence haussière RSI')
    return out
