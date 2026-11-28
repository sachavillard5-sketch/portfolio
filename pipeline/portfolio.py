"""Portefeuille investi : parts estimées, prix de revient, performance, historique pro forma, ratios niveau 4."""
import yfinance as yf, pandas as pd, numpy as np, json, warnings, datetime as dt
warnings.filterwarnings('ignore')
from perf_ratios import perf
P=json.load(open('positions.json'))
import os
LG=json.load(open('ledger.json')) if os.path.exists('ledger.json') else None   # historique réel du compte (ledger.py), depuis le 27/11/2026
def real_figures(LG,px,eurusd,hist_index,tot,peur=None):
    """Performance réelle à partir du registre des opérations (décision de Sacha du 27/11/2026) : TWR depuis l'origine / 1 an / YTD,
    TRI, argent investi net (versements - paiements carte). Retourne (indice TWR aux dates de cotation, champs, contrôles)."""
    import ledger
    end=hist_index[-1]; chk=[]
    # cours de l'historique : ceux du pipeline pour les lignes actuelles (clôtures manquantes chez Yahoo complétées par la cotation horaire,
    # EUR/USD officiel), ceux de ledger.eur_prices pour les lignes passées (correction du 28/11/2026 : sans cela, le dernier jour manquait)
    PL=ledger.eur_prices(LG['instruments'],pd.Timestamp(LG['trades'][0][0])-pd.Timedelta(days=7),end)
    if peur is not None:
        for t in peur.columns:
            s_=peur[t].dropna(); s_=s_.reindex(PL.index.union(s_.index)).ffill().reindex(PL.index)
            PL[t]=s_.combine_first(PL[t]) if t in PL else s_
    R=ledger.replay(LG,P=PL,end=end)
    twr=R['twr']; t0=pd.Timestamp(LG['trades'][0][0]); idx=hist_index[hist_index>=t0]
    ti=twr.reindex(twr.index.union(idx)).ffill().reindex(idx)
    # point de départ = dernière séance avant le premier ordre, indice 1 : « depuis l'origine » du graphique = TWR depuis l'origine
    prev=hist_index[hist_index<t0]
    if len(prev): ti=pd.concat([pd.Series([1.0],index=[prev[-1]]),ti])
    cash=float(R['cash'].iloc[-1]); vr=float(R['value'].iloc[-1])
    dep=LG.get('deposits_total',sum(a for _,a in LG['flows'] if a>0)); wd=LG.get('withdrawals_total',-sum(a for _,a in LG['flows'] if a<0)); inv=dep-wd
    y0=pd.Timestamp(f'{end.year}-01-01'); a1=end-pd.DateOffset(years=1)
    out={'source':LG['source'],'ledger_as_of':LG['as_of'],'net_invested_eur':inv,'deposits_eur':dep,'withdrawals_eur':wd,'cash_eur':cash,
         'value_total_eur':tot+cash,'gain_eur':tot+cash-inv,'gain_on_net_invested':(tot+cash)/inv-1 if inv>0 else None,
         'twr_since_inception':ledger.period(twr,'2000-01-01',end),'twr_1y':ledger.period(twr,a1,end),'twr_ytd':ledger.period(twr,y0-pd.Timedelta(days=1),end),
         'irr_annual':ledger.irr(LG['flows'],end,tot+cash),'window_1y':{'start':str(a1.date()),'end':str(end.date())}}
    for k,t in [('spx','SXR8.DE'),('world','EUNL.DE')]:
        s=px[t].dropna(); out[k+'_1y']=float(s.asof(end)/s.asof(a1)-1); out[k+'_since_inception_real']=float(s.asof(end)/s.asof(pd.Timestamp(LG['trades'][0][0])-pd.Timedelta(days=1))-1)
    gap=vr/(tot+cash)-1
    # libellés des contrôles directement en anglais (site en anglais)
    chk.append({'test':'Value replayed from the account history vs today\'s lines','ok':bool(abs(gap)<0.01),'detail':f'€{vr:.2f} vs €{tot+cash:.2f} (gap {gap*100:+.2f}% — exchange rates from different sources)'})
    chk.append({'test':'Cash replayed vs account statement','ok':bool(abs(float(R['cash'].asof(pd.Timestamp(LG['as_of'])))-LG['final_balance_statement'])<0.01),
                'detail':f"€{float(R['cash'].asof(pd.Timestamp(LG['as_of']))):.2f} vs €{LG['final_balance_statement']:.2f} on {LG['as_of']}"})
    age=(end-pd.Timestamp(LG['as_of'])).days
    chk.append({'test':'Transaction history','ok':(None if age>35 else True),'detail':f"imported up to {LG['as_of']} ({age} days)"+(' — to update: more recent buys and sells are not included yet' if age>35 else '')})
    return ti,out,chk
def tr_figures(P,hist,sp5,wld,tot):
    """Chiffres donnés par Sacha depuis Trade Republic (décision du 3/10/2026) : montant investi, performances « 1A » et « Max »,
    affichés tels quels sur le site. Ils restent figés jusqu'à la prochaine capture ; la valeur du site, elle, est réévaluée chaque jour.
    Contrôles : valeur du site vs total Trade Republic le même jour ; 1 an Trade Republic vs 1 an pro forma (information)."""
    out={}; chk=[]; last=hist.index[-1]
    inv=P.get('invested_eur'); T=P.get('tr_reported') or {}
    if inv:
        out.update(invested_eur=float(inv),pnl_eur=float(tot-inv),gain_on_invested=float(tot/inv-1))
        chk.append({'test':'Montant investi','ok':bool(0<inv<tot*10),'detail':f'{inv:.2f} € (donné par Sacha) ; plus-value {tot-inv:+.2f} € soit {(tot/inv-1)*100:+.2f} %'})
    if T:
        a=pd.Timestamp(T['as_of']); out['tr_reported']={**T,'age_days':max(0,int((last-a).days))}
        if abs((a-last).days)<=4:
            gap=tot/T['total_eur']-1
            chk.append({'test':'Valeur du site vs Trade Republic','ok':bool(abs(gap)<0.02),
                        'detail':f"{tot:.2f} € (clôture du {last.date()}) vs {T['total_eur']:.2f} € sur Trade Republic le {T['as_of']} (écart {gap*100:+.2f} %)"})
        elif (last-a).days>45:
            chk.append({'test':'Chiffres Trade Republic','ok':None,'detail':f"capture du {T['as_of']} ({(last-a).days} jours) — à actualiser"})
        # Benchmarks sur la même fenêtre d'un an que le « 1A » de Trade Republic : dernière clôture au plus tard un an avant la capture
        base=hist.index[hist.index<=a-pd.DateOffset(years=1)]
        if len(base):
            d=base[-1]; pf=float(hist.iloc[-1]/hist.loc[d]-1)
            out.update(window_1y={'start':str(d.date()),'end':str(last.date())},perf_1y_proforma=pf,
                       spx_1y=float(sp5.iloc[-1]/sp5.loc[d]-1),world_1y=float(wld.iloc[-1]/wld.loc[d]-1))
            chk.append({'test':'1 an : Trade Republic vs pro forma','ok':None,
                        'detail':f"{T['perf_1y']*100:+.2f} % sur Trade Republic (réel, affiché) vs {pf*100:+.2f} % pro forma du {d.date()} au {last.date()}"})
    return out,chk
def run(today=None):
    pos=P['positions']; tk=[p['ticker'] for p in pos]
    # Benchmarks du graphique (décision du 3/10/2026) : S&P 500 et MSCI World en euros, dividendes réinvestis, via les ETF iShares
    # capitalisants cotés sur Xetra (SXR8.DE, EUNL.DE) ; le S&P 500 (SXR8.DE) est aussi la référence des ratios relatifs
    # (beta, alpha, R², IR, TE, M², Treynor, captures) depuis le 3/10/2026 — avant : Nasdaq 100 (SXRV.DE), gardé pour la synthèse hebdo.
    # ^SP500TR et URTH servent seulement au contrôle de cohérence des deux ETF.
    px=yf.download(tk+['QQQ','SXRV.DE','SXR8.DE','EUNL.DE','^SP500TR','URTH','EURUSD=X','^IRX','^GSPC'],start='2024-02-01',auto_adjust=True,progress=False)['Close']
    px.index=pd.to_datetime(px.index).tz_localize(None)
    px=px[px.index<pd.Timestamp(dt.date.today())]  # séances closes uniquement (pas de cotation en cours de journée)
    # Barres quotidiennes manquantes chez Yahoo (séance pourtant tenue) : dernière cotation horaire de la séance (audit du 2/10/2026)
    import fxrates
    px,filled=fxrates.fill_missing_closes(px,tk+['SXRV.DE','QQQ','SXR8.DE','EUNL.DE'])
    # EUR/USD : taux officiel FRED (midi New York), sinon cotation horaire Yahoo à midi New York — la barre quotidienne Yahoo
    # « EURUSD=X » datée D porte le taux de la veille (audit du 2/10/2026), elle n'est plus utilisée qu'en dernier recours
    fxs,fxsrc=fxrates.eurusd(start='2024-01-01')
    eurusd=fxs.reindex(px.index).ffill().bfill()
    peur=pd.DataFrame(index=px.index)
    for p in pos:
        s=px[p['ticker']]
        peur[p['ticker']]= s/eurusd if p['yf_ccy']=='USD' else s
    peur=peur.ffill(); last=peur.iloc[-1]
    checks=[]; rows=[]
    for p in pos:
        # Parts figées au jour de la capture (positions.json) -> valeur = parts x cours du jour
        t=p['ticker']; sh=p.get('shares') or p['value_eur']/last[t]; v=sh*float(last[t])
        cost=p.get('cost_eur') or p['value_eur']/(1+p['perf_since_buy'])
        rows.append({**p,'value_eur':v,'perf_since_buy':v/cost-1,'shares_est':sh,'price_eur':float(last[t]),'cost_eur':cost,'pnl_eur':v-cost})
    # cost = prix de revient des lignes actuelles (somme par ligne) ; le montant réellement investi est P['invested_eur'] (voir tr_figures)
    tot=sum(r['value_eur'] for r in rows); cost=sum(r['cost_eur'] for r in rows)
    for r in rows: r['weight']=r['value_eur']/tot
    # Historique pro forma : parts actuelles appliquées au passé (à remplacer par les vraies transactions)
    hist=sum(peur[r['ticker']]*r['shares_est'] for r in rows).dropna()
    hist=hist[hist.index>=pd.Timestamp(P['inception'])]
    real=None
    if LG:
        # Historique réel : indice de performance pondérée dans le temps (TWR), ramené à la valeur du jour ; ratios et YTD calculés dessus
        ti,real,realchk=real_figures(LG,px,eurusd,peur.index,tot,peur)
        hist=(ti/ti.iloc[-1]*tot).dropna()
    def rebased(t):
        s=px[t].ffill().reindex(hist.index).ffill(); return s/s.iloc[0]*hist.iloc[0]
    ndx=rebased('SXRV.DE'); sp5=rebased('SXR8.DE'); wld=rebased('EUNL.DE')
    y0=pd.Timestamp(f'{hist.index[-1].year}-01-01')
    # YTD = dernière valeur / dernière clôture de l'année précédente − 1 (corrigé le 3/10/2026 : la base était la 1re séance de l'année)
    ytd_of=lambda s: float(s.iloc[-1]/s[s.index<y0].iloc[-1]-1)
    ytd0=hist[hist.index<y0].iloc[-1]
    # Contrôle des benchmarks : ETF en euros vs indice dividendes réinvestis converti au taux du jour, sur un an, jusqu'à la veille
    # (deux clôtures complètes) ; écart attendu < 0,5 pt (frais, retenue à la source sur dividendes, Xetra clôture à 17h30 vs 22h à New York)
    bench_chk=[]
    for etf,ref,nm in [('SXR8.DE',px['^SP500TR']/eurusd,'S&P 500'),('EUNL.DE',px['URTH']/eurusd,'MSCI World')]:
        try:
            # Écart médian sur les 10 dernières fenêtres d'un an (corrigé le 28/11/2026) : sur une seule fenêtre, le décalage des clôtures
            # (Xetra 17h30, New York 22h) fait varier l'écart de -2 à +2 pt d'un jour à l'autre, en même temps sur les deux ETF (bruit) ;
            # une vraie erreur (mauvais ETF, dividendes manquants) donne un écart durable, que la médiane garde
            a=px[etf].dropna(); b_=ref.dropna(); common=a.index.intersection(b_.index); ends=common[-11:-1]   # jusqu'à la veille
            gaps=[]
            for d1_ in ends:
                d0_=d1_-pd.DateOffset(years=1)
                ra=float(a[a.index<=d1_].iloc[-1]/a[a.index>=d0_].iloc[0]-1); rb=float(b_[b_.index<=d1_].iloc[-1]/b_[b_.index>=d0_].iloc[0]-1)
                gaps.append(ra-rb)
            med=float(np.median(gaps))
            bench_chk.append({'test':f'Benchmark {nm} ({etf}) vs indice','ok':bool(abs(med)<0.02),
                              'detail':f"1 an au {ends[-1].date()} : {ra*100:+.2f} % pour l'ETF vs {rb*100:+.2f} % pour la référence convertie en euros ; écart médian sur les 10 dernières séances {med*100:+.2f} pt (de {min(gaps)*100:+.2f} à {max(gaps)*100:+.2f} pt selon le jour)"})
        except Exception as e: bench_chk.append({'test':f'Benchmark {nm}','ok':None,'detail':'contrôle indisponible'})
    rf=float(px['^IRX'].dropna().iloc[-1])/100
    r=hist.pct_change().dropna(); b=px['SXR8.DE'].ffill().reindex(hist.index).pct_change().dropna()
    ratios=perf(r,b,rf)
    # Mesures relatives au benchmark sur rendements hebdomadaires : le portefeuille mêle clôtures américaines (22h) et européennes (17h30),
    # le benchmark SXR8.DE clôture à Francfort ; en quotidien, beta et R² seraient biaisés à la baisse (non-synchronicité)
    hw=hist.resample('W-FRI').last(); bw=px['SXR8.DE'].ffill().reindex(hist.index).resample('W-FRI').last()
    rel=perf(hw.pct_change().dropna(),bw.pct_change().dropna(),rf,periods=52)
    for k in ['Treynor','Alpha Jensen (an.)','Alpha p-value','Beta','R²','Information ratio','Tracking error','M² (Modigliani)','Up capture','Down capture']: ratios[k]=rel[k]
    # contrôle : la somme des valeurs reconstruites = total des captures
    # Contrôle de la conversion USD->EUR : prix calculé vs cotation réelle en EUR à Francfort/Xetra
    # Comparaison SYNCHRONE (corrigé le 3/10) : dernière barre horaire de Xetra (clôture 17h30 Francfort) vs barre horaire de New York
    # finissant à la même heure, convertie au taux EUR/USD du jour. Avant : clôture quotidienne de Francfort ; quand Yahoo n'avait pas encore
    # la barre du jour, le contrôle comparait à la veille en affichant la date du jour (écarts de 1,6-2,4 % au lieu de 0,04-0,11 %).
    d0=peur.index[-1]; ds=str(d0.date()); fx0=float(eurusd.loc[d0])
    for us,de in [('NVDA','NVD.DE'),('INTC','INL.DE'),('PANW','5AP.DE')]:
        try:
            # 24/11 : barres de 5 min avec volume > 0 (les barres horaires de Xetra commencent à l'heure pile, celles de New York à la demie : décalage de 30 min ; et 5AP.DE est peu liquide)
            fh=yf.Ticker(de).history(period='5d',interval='5m'); f=fh['Close'][fh['Volume']>0].dropna(); u=yf.Ticker(us).history(period='5d',interval='5m')['Close'].dropna()
            f.index=f.index.tz_convert('America/New_York'); u.index=u.index.tz_convert('America/New_York')
            f=f[f.index.strftime('%Y-%m-%d')==ds]; u=u[u.index.strftime('%Y-%m-%d')==ds]
            if not len(f) or not (u.index<=f.index[-1]).any(): raise ValueError('pas de cotation synchrone')
            pf=float(f.iloc[-1]); pu=float(u[u.index<=f.index[-1]].iloc[-1])/fx0; diff=abs(pu/pf-1)
            checks.append({'test':f'Conversion EUR {us} vs cotation {de}','ok':bool(diff<0.01),
                           'detail':f'{pu:.2f} € calculé vs {pf:.2f} € coté sur Xetra le {ds}, à la même heure (clôture de Xetra) (écart {diff*100:.2f} %)'})
        except Exception as e: checks.append({'test':f'Conversion EUR {us}','ok':None,'detail':'cotation de contrôle indisponible'})
    try:
        fc=fxrates.check(); lastsrc=fxsrc.reindex(px.index).ffill().iloc[-1]
        checks.append({'test':'Taux EUR/USD','ok':bool(fc['ecart_max_pct'] is not None and fc['ecart_max_pct']<0.5),
                       'detail':f"{float(eurusd.iloc[-1]):.5f} au {px.index[-1].date()} (source : {lastsrc}) ; cotation horaire vs taux officiel FRED sur {fc['jours']} jours : écart médian {fc['ecart_median_pct']} %, max {fc['ecart_max_pct']} %"})
    except Exception as e: checks.append({'test':'Taux EUR/USD','ok':None,'detail':'contrôle indisponible'})
    if filled: checks.append({'test':'Clôtures manquantes chez Yahoo complétées','ok':None,'detail':', '.join(f'{t} ({d})' for t,d in filled)+' — dernière cotation horaire de la séance'})
    # Fraîcheur des cours : date de la dernière clôture disponible pour chaque ligne (un jour férié local ou un retard Yahoo décale une ligne)
    lastd={p_['ticker']:px[p_['ticker']].dropna().index[-1] for p_ in pos}
    lag={t:(hist.index[-1]-d).days for t,d in lastd.items()}
    late={t:str(lastd[t].date()) for t,l in lag.items() if l>0}
    if late:
        checks.append({'test':'Clôtures du dernier jour','ok':(False if max(lag.values())>5 else None),
                       'detail':'dernière clôture antérieure pour '+', '.join(f'{t} ({d})' for t,d in late.items())+' — cours précédent utilisé'})
    else:
        checks.append({'test':'Clôtures du dernier jour','ok':True,'detail':'toutes les lignes cotées au '+str(hist.index[-1].date())})
    # Régressions factorielles Fama-French / Carhart (rendements du portefeuille convertis en dollars, comme les facteurs)
    factors=None
    try:
        import factors as ff
        usd=(hist*eurusd.reindex(hist.index).ffill()).pct_change().dropna()
        spx=px['^GSPC'].dropna().pct_change().dropna()
        factors,fchecks=ff.run(usd,start=P['inception'],sp500=spx)
        checks+=[{**c,'ok':(None if c['ok'] is False else c['ok']),'detail':c['detail']+(' — régressions masquées' if c['ok'] is False else '')} for c in fchecks]
    except Exception as e:
        checks.append({'test':'Régressions Fama-French','ok':None,'detail':'non calculées : '+str(e)[:80]})
    checks+=bench_chk
    checks.append({'test':'Somme des poids = 100 %','ok':abs(sum(r['weight'] for r in rows)-1)<1e-9,'detail':''})
    # Contrôle : aucune ligne sans cours, et variation de la valeur totale sur un jour plausible (< 15 %)
    checks.append({'test':'Cours disponibles pour toutes les lignes','ok':all(np.isfinite(r['price_eur']) and r['price_eur']>0 for r in rows),'detail':''})
    d1=float(hist.iloc[-1]/hist.iloc[-2]-1) if len(hist)>1 else 0
    checks.append({'test':'Variation journalière plausible','ok':abs(d1)<0.15,'detail':f'{d1*100:+.2f} % sur la dernière séance'})
    if real: trf,trchk={'invested_eur':real['net_invested_eur'],'pnl_eur':real['gain_eur'],'gain_on_invested':real['gain_on_net_invested'],'real':real},realchk
    else: trf,trchk=tr_figures(P,hist,sp5,wld,tot)
    checks+=trchk
    from i18n import en_check
    checks=[en_check(c) for c in checks]  # site en anglais
    assert len(ndx)==len(sp5)==len(wld)==len(hist), 'séries de benchmark désalignées'
    out={'as_of':str(hist.index[-1].date()),'snapshot_date':P.get('as_of'),'source':P['source'],'inception':P['inception'],'total_value_eur':tot,'total_cost_eur':cost,
         'perf_since_inception_cost':tot/cost-1,**trf,'perf_ytd_proforma':float(hist.iloc[-1]/ytd0-1),
         'ndx_ytd':ytd_of(ndx),'spx_ytd':ytd_of(sp5),'world_ytd':ytd_of(wld),
         'perf_proforma_since_inception':float(hist.iloc[-1]/hist.iloc[0]-1),'ndx_since_inception':float(ndx.iloc[-1]/ndx.iloc[0]-1),
         'spx_since_inception':float(sp5.iloc[-1]/sp5.iloc[0]-1),'world_since_inception':float(wld.iloc[-1]/wld.iloc[0]-1),
         'benchmarks':{'ndx':'Nasdaq 100 — iShares SXRV.DE, EUR','spx':'S&P 500 — iShares Core SXR8.DE, EUR, dividends reinvested','world':'MSCI World — iShares Core EUNL.DE, EUR, dividends reinvested'},
         'rf':rf,'ratios':{k:(None if (isinstance(v,float) and not np.isfinite(v)) else float(v)) for k,v in ratios.items()},
         # lignes : [date, portefeuille, Nasdaq 100, S&P 500, MSCI World] — benchmarks rebasés sur la valeur du portefeuille au départ
         'positions':rows,'history':[[str(d.date()),round(float(v),2),round(float(n),2),round(float(s),2),round(float(w),2)] for d,v,n,s,w in zip(hist.index,hist.values,ndx.values,sp5.values,wld.values)],
         'factors':factors,'ratios_basis':'absolute measures on daily returns; benchmark-relative measures (beta, alpha, R², information ratio, tracking error, M², Treynor, capture ratios) on weekly returns, because European and US closes are 4½ hours apart','checks':checks,'proforma_note':(None if real else "Historique pro forma : positions actuelles appliquées au passé, en attendant l'historique réel des transactions du compte.")}
    return out
if __name__=='__main__':
    o=run(); json.dump(o,open('../data/portfolio.json','w'),ensure_ascii=False,default=float)
    print('Total',round(o['total_value_eur'],2),'coût',round(o['total_cost_eur'],2),'perf',round(o['perf_since_inception_cost']*100,1),'% | YTD pro forma',round(o['perf_ytd_proforma']*100,1),'% vs NDX',round(o['ndx_ytd']*100,1),'%')
    print(('Historique réel (TWR)' if o.get('real') else 'Pro forma')+' depuis origine',round(o['perf_proforma_since_inception']*100,1),'% vs NDX',round(o['ndx_since_inception']*100,1),'%'); print(o['checks'])
    print({k:round(v,3) for k,v in o['ratios'].items() if v is not None and k in ['Sharpe','Sortino','Calmar','Information ratio','Alpha Jensen (an.)','Alpha p-value','Beta','Drawdown max']})
