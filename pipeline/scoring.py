"""Calcul des scores, de la valorisation et des ratings (partagé par build.py et rescore.py)."""
import numpy as np, pandas as pd, json
from rating import *

def fix_mcap(df):
    """Capitalisation : cours x actions, sauf si Yahoo indique une capitalisation nettement supérieure hors effet d'unité
    (pence / centimes) — cas des sociétés à plusieurs catégories d'actions, où le nombre d'actions ne compte qu'une catégorie."""
    yahoo=pd.to_numeric(df['marketCap'],errors='coerce'); calc=df['price']*df['shares']
    ratio=yahoo/calc
    unit=ratio.between(0.005,0.02)|ratio.between(50,200)
    multi=ratio.between(1.18,20)&~unit
    df['mcap_quote']=np.where(multi,yahoo,calc)
    df['multi_class']=multi
    df['mcap_usd']=df.mcap_quote*df.fx_usd; df['mcap_fin']=df.mcap_quote*df.fx_q2f
    df['ev_fin']=df.mcap_fin+df.total_debt.fillna(0)-df.total_cash.fillna(0)
    df['ev_ebitda']=(df.ev_fin/df.ebitda).where(df.ebitda>0)
    df['ps']=(df.mcap_fin/df.revenue).where(df.revenue>0)
    df['pe']=(df.mcap_fin/df.net_income).where(df.net_income>0)
    # fonds propres = valeur comptable par action x nombre d'actions ÉCONOMIQUE (capitalisation / cours) : sinon, pour les sociétés à
    # plusieurs catégories d'actions (453 dans la base, ex. Alphabet), seule une catégorie était comptée -> P/B surévalué (audit du 2/10/2026)
    bv=pd.to_numeric(df['bookValue'],errors='coerce')*(df.mcap_quote/df.price)
    # Devise de la valeur comptable par action : quand la cotation et les comptes sont dans des devises différentes, Yahoo la donne tantôt
    # dans la devise des comptes, tantôt dans celle de la cotation (≈ 215 sociétés : ADR, Canada, Australie, Norvège... ex. Novo Nordisk :
    # 7,60 $ et non 7,60 DKK -> P/B 43 au lieu de 4,9). On tranche avec les fonds propres implicites (dette / ratio dette-fonds propres,
    # sinon résultat / ROE, tous deux en devise des comptes) ; si on ne peut pas trancher, le P/B est laissé vide plutôt que faux.
    num=lambda c: pd.to_numeric(df[c],errors='coerce') if c in df else pd.Series(np.nan,index=df.index)
    d2e=num('debtToEquity'); roe=num('returnOnEquity')
    eq_ref=(num('totalDebt')/(d2e/100)).where(d2e>0)
    eq_ref=eq_ref.where(eq_ref>0).fillna((num('netIncomeToCommon')/roe).where((roe.abs()>0.01)&(num('netIncomeToCommon')*roe>0)))
    diff=(df['ccy']!=df['fin'])&(np.log(df.fx_q2f).abs()>np.log(1.10))
    lf=np.log(bv/eq_ref).abs(); lq=np.log(bv*df.fx_q2f/eq_ref).abs()
    in_quote=diff&eq_ref.notna()&(lq<lf); unknown=diff&(eq_ref.isna()|lf.isna())
    bv=bv.where(~in_quote,bv*df.fx_q2f).where(~unknown)
    # Plausibilité : fonds propres retenus à plus de 3x des fonds propres implicites -> valeur comptable par action inexploitable
    # (ADR dont 1 titre = plusieurs actions, ex. BP ; catégories d'actions, ex. Berkshire ; ~90 sociétés) -> P/B laissé vide.
    bad=eq_ref.notna()&bv.notna()&(np.log(bv/eq_ref).abs()>np.log(3))
    bv=bv.where(~bad)
    df['bv_ccy_check']=np.where(bad,'implausible',np.where(in_quote,'quote',np.where(unknown,'unknown',np.where(diff,'financial','same'))))
    df['pb']=(df.mcap_fin/bv).where(bv>0)
    df['fcf_yield']=df.fcf/df.mcap_fin; df['earn_yield']=df.net_income/df.mcap_fin
    return df

def reprice(df, PRICES):
    """Cours = dernière clôture de l'historique : les fiches fondamentales sont rafraîchies par cinquième chaque jour,
    leur cours (currentPrice) peut donc dater de quelques jours. Les ratios qui dépendent du cours sont recalés
    proportionnellement (les valeurs neutralisées par les contrôles restent neutralisées). Rapport hors 0,5-2 (split,
    unité) : on garde le cours de la fiche et on le signale."""
    last={s:float(c.iloc[-1]) for s,c in ((s,x['Close'].dropna()) for s,x in PRICES.items()) if len(c)}
    newp=df.symbol.map(last); k=(newp/df.price).where(newp.notna()&(df.price>0))
    ok=k.between(0.5,2.0); bad=newp.notna()&~ok&df.price.notna()
    k=k.where(ok,1.0).fillna(1.0)
    # fiche sans cours : cours = dernière clôture, capitalisation et multiples recalculés
    miss=df.price.isna()&newp.notna()&df.shares.notna()
    if miss.any():
        df.loc[miss,'price']=newp[miss]
        sub=fix_mcap(df.loc[miss].copy())
        for c in ['mcap_quote','multi_class','mcap_usd','mcap_fin','ev_fin','ev_ebitda','ps','pe','pb','fcf_yield','earn_yield']: df.loc[miss,c]=sub[c]
        df.loc[miss,'adv_usd']=pd.to_numeric(df.loc[miss,'averageVolume'],errors='coerce')*df.loc[miss,'price']*df.loc[miss,'fx_usd']
    df['price_info']=df.price; df['price']=df.price*k
    for c in ['mcap_quote','mcap_usd','mcap_fin','adv_usd','pe','fpe','ps','pb']:
        if c in df: df[c]=df[c]*k
    for c in ['fcf_yield','earn_yield','div_yield']:
        if c in df: df[c]=df[c]/k
    if 'marketCap' in df: df['marketCap']=pd.to_numeric(df['marketCap'],errors='coerce')*k
    nd=df.total_debt.fillna(0)-df.total_cash.fillna(0)
    df['ev_fin']=df.mcap_fin+nd
    df['ev_ebitda']=(df.ev_fin/df.ebitda).where((df.ebitda>0)&df.ev_ebitda.notna())
    df['upside_cons']=(df.target_mean/df.price-1).where(df.n_analysts>=3)
    for s in df.index[bad]:
        df.at[s,'data_flags']=list(df.at[s,'data_flags'] or [])+['Cours de la fiche conservé (écart > ×2 avec la dernière clôture : split ou unité)']
    return df,int(ok.sum()),int(bad.sum())

def revalue_deep(d, mve_new):
    """Recale les ratios de valorisation d'une analyse approfondie en cache sur la capitalisation du jour (devise des comptes)."""
    if not d or d.get('error') or not mve_new or not np.isfinite(mve_new): return d
    R=dict(d.get('ratios') or {}); vb=d.get('val_base') or {}
    mve0,ev0=vb.get('mve'),vb.get('ev')
    if not mve0:  # anciennes entrées : base reconstituée depuis P/S, EV/CA et le dernier chiffre d'affaires
        rev=[x for x in ((d.get('history') or {}).get('ca') or []) if x is not None]
        if rev and R.get('val_ps'): mve0=R['val_ps']*rev[-1]
        if rev and R.get('val_ev_sales'): ev0=R['val_ev_sales']*rev[-1]
    if not mve0 or mve0<=0: return d
    k=mve_new/mve0
    if not (0.33<k<3): return d
    for c in ['val_pe','val_ps','val_pb','val_pfcf']:
        if R.get(c) is not None: R[c]*=k
    for c in ['val_earn_yield','val_fcf_yield','sh_div_yield','sh_buyback_yield','sh_yield']:
        if R.get(c) is not None: R[c]/=k
    if ev0 and ev0>0:
        ke=(ev0+mve_new-mve0)/ev0
        if ke>0:
            for c in ['val_ev_ebitda','val_ev_ebit','val_ev_sales','val_ev_fcf']:
                if R.get(c) is not None: R[c]*=ke
    return {**d,'ratios':R}

def dcf_value(r, d, rf_long):
    """DCF 2 étapes sur le FCF des comptes. Non calculé pour les banques, assurances et foncières (FCF non pertinent).
    Croissance initiale = moyenne (TCAM du CA 3 ans, croissance 1 an), bornée -5 % / +30 %, convergence vers 2,5 % en 10 ans.
    Actualisation : taux long US 10 ans + beta ajusté de Blume (plancher 0,7) x prime de risque 5 %, borné 8-14 %."""
    if r.sector in FIN_SECTORS: return np.nan
    H=d.get('history',{}) or {}
    fl=[x for x in (H.get('fcf') or []) if x is not None]
    fcf=d.get('fcf_base') if d.get('fcf_base') is not None else (fl[-1] if fl else r.fcf)  # FCF sur 12 mois glissants (deep v2), sinon dernier exercice
    if fcf is None or not np.isfinite(fcf) or fcf<=0: return np.nan
    R=d.get('ratios',{}) or {}
    gs=[x for x in (R.get('gr_rev_cagr3'),R.get('gr_rev_yoy')) if x is not None and np.isfinite(x)]
    g0=float(np.mean(gs)) if gs else 0.05; g0=min(max(g0,-0.05),0.30)
    beta=r.beta if np.isfinite(r.beta) else 1.0; beta=max(0.7,0.67*min(max(beta,0),3)+0.33)
    k=min(max(rf_long+beta*ERP,0.08),0.14); gT=0.025
    pv=0; f=fcf
    for y in range(1,11):
        g=g0+(gT-g0)*(y-1)/9; f*=1+g; pv+=f/(1+k)**y
    tv=f*(1+gT)/(k-gT)/(1+k)**10
    eq=pv+tv-(r.total_debt if np.isfinite(r.total_debt) else 0)+(r.total_cash if np.isfinite(r.total_cash) else 0)
    sh_eq=r.mcap_quote/r.price if r.price else r.shares  # nombre d'actions économique (toutes catégories)
    if eq<=0 or not sh_eq: return np.nan
    return eq/sh_eq/r.fx_q2f

def score_all(df, RF, regime=None):
    E=df[df.eligible].copy()
    b={}
    b['ratios'],cov_r,fam=block_ratios(E)
    if 'hist_score' in E:  # univers serré : 50 % secteur / 25 % historique / 25 % tendance
        m=E.hist_score.notna()
        b['ratios'][m]=b['ratios'][m]*.5+E.hist_score[m]*.25+E.trend_score[m]*.25
    b['momentum'],cov_m=block_momentum(E)
    b['graph'],_=block_graph(E)
    b['value'],central,exp_ret,req,alpha,mult,cons,dcf,disp=block_value(E,RF)
    b['tech']=E.tech_score
    b['macro'],cov_mac,views=block_macro(E,regime)
    b['sentiment'],cov_s=block_sentiment(E)
    B=pd.DataFrame(b)
    raw,cov=row_wavg(B,W_BLOCKS)
    # Échelle du score : moyenne 50, écart-type 15 sur l'univers (65 = +1 écart-type, 80 = +2 écarts-types)
    z=(raw-raw.mean())/raw.std()
    E['score']=(50+15*z).clip(0,100); E['score_raw']=raw
    for k in B: E['b_'+k]=B[k]
    for k in fam: E['f_'+k]=fam[k]
    E['coverage']=cov; E['target_central']=central; E['exp_ret']=exp_ret; E['req_ret']=req; E['alpha_exp']=alpha
    E['fv_mult']=mult; E['fv_cons']=cons; E['fv_dcf_used']=dcf; E['method_disp']=disp
    return E,views

def finalize(E, getf):
    """getf(sym) -> dict(supports, resistances, patterns, tech_fam, tech_signals)."""
    recs={}
    # filtres comptables recalculés depuis les scores (même règle que build.py : Beneish = alerte seule)
    if {'piotroski','altman','beneish'}<=set(E.columns):
        FF=[accounting_filters(r.piotroski,r.altman,r.beneish,r.sector in FIN_SECTORS) if r.get('core') else (r.get('filters_ok'),False) for _,r in E.iterrows()]
        E['filters_ok']=[x[0] for x in FF]; E['beneish_alert']=[x[1] for x in FF]
    for s,r in E.iterrows():
        f=getf(s) or {}
        stop,t1,t2=levels(r.price,r.atr,f.get('supports',[]),f.get('resistances',[]),r.target_central,r.cvar95)
        rr=((r.target_central-r.price)/(r.price-stop)) if stop and np.isfinite(r.target_central) and r.price>stop else None
        sc=scenarios(r.price,r.target_central,r.score if np.isfinite(r.score) else 50,r.target_low if np.isfinite(r.target_low) else None,r.target_high if np.isfinite(r.target_high) else None,r.vol_1y)
        d=dict(score=r.score,coverage=r.coverage,reliability=r.reliability,rr=rr,price=r.price,target_central=r.target_central,exp_ret=r.exp_ret,
               trend_w=r.trend_w,trend_d=r.trend_d,filters_ok=r.get('filters_ok'),beneish_alert=bool(r.get('beneish_alert') or False),beneish=r.get('beneish'),rev_30d=r.get('rev_30d'),short_pct=r.short_pct,consensus=r.fv_cons)
        rating,why=apply_rules(d)
        if rating=='Short':  # niveaux d'une position vendeuse : stop au-dessus du cours, objectifs en dessous
            stop,t1,t2=levels_short(r.price,r.atr,f.get('supports',[]),f.get('resistances',[]),r.target_central,r.cvar95)
            rr=((r.price-t2)/(stop-r.price)) if (stop and t2 and stop>r.price) else None
        note=None
        if rating=='Buy' and r.reliability=='B' and r.score>=80 and rr and rr>=3 and r.get('filters_ok') and not r.get('second_checked')==True:
            note='Strong Buy candidate — second-source data check pending'
        blocks={k:r['b_'+k] for k in W_BLOCKS}
        recs[s]=dict(rating=rating,why=why,note=note,stop=stop,t1=t1,t2=t2,rr=rr,scen=sc,kelly=kelly(sc,rr) if rating in ('Strong Buy','Buy') else 0.0,
                     conviction=conviction(r.score if np.isfinite(r.score) else 0,blocks,r.reliability),patterns=f.get('patterns',[]),
                     supports=f.get('supports',[]),resistances=f.get('resistances',[]),sr_touches=f.get('sr_touches'),tech_fam=f.get('tech_fam',{}),tech_signals=f.get('tech_signals',{}))
    E['rating']=E.symbol.map(lambda s:recs[s]['rating'])
    return E,recs

def apply_second_source(E, deep, SECOND):
    """Seconde source (vérification manuelle, ex. stockanalysis.com) : confirmée sur le même exercice -> A ; conflit avéré -> C."""
    for s_,v in SECOND.items():
        if s_ not in E.index: continue
        d=deep.get(s_) or {}
        # si la seconde source confirme le résultat net, l'écart résultat net / tableau de flux est un effet de présentation (IFRS, normes japonaises)
        bad=sum(1 for c in d.get('checks',[]) if c.get('ok') is False and not ('flux' in c.get('test','') and 'net' in c.get('test','') and v.get('net_income_ok')))
        E.at[s_,'second_checked']=True
        if v.get('note') and not v.get('conflict'):
            E.at[s_,'data_flags']=list(E.at[s_,'data_flags'] or [])+['Seconde source : '+v['note']]
        if v.get('conflict'):
            E.at[s_,'reliability']='C'
            E.at[s_,'data_flags']=list(E.at[s_,'data_flags'] or [])+['Seconde source : '+v.get('note','incohérence')]
        elif v.get('revenue_ok') and v.get('net_income_ok') and v.get('fiscal_year_end')==d.get('fiscal_year_end') and bad==0:
            E.at[s_,'reliability']='A'
    return E
