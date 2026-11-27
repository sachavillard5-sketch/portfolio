"""Backtest du top-down (niveaux 1 et 2) sur l'historique Kenneth French (actions US, 1926-2026), sans information future :
 - Niveau 1 (marché) : la valorisation du marché (B/M agrégé, fin juin) prédit-elle le rendement du marché au-delà du taux sans risque
   sur 1, 3 et 5 ans ? Régression prédictive (écarts-types de Newey-West) + R² hors échantillon (Campbell-Thompson, fenêtre croissante).
 - Niveau 2a (secteurs) : un secteur bon marché par rapport à son propre historique fait-il mieux que le marché l'année suivante ?
   (12 secteurs, valorisation relative au marché, z-score sur les 20 années précédentes) ; idem pour le momentum sectoriel (12-1 mois).
 - Niveau 2b (value / growth) : l'écart de valorisation entre actions chères et bon marché (B/M décile 10 / décile 1) prédit-il HML ?
Le B/M de l'année Y (French) = fonds propres de l'exercice clos en Y-1 / capitalisation fin décembre Y-1 : connu fin juin Y (signal à fin juin)."""
import json, sys, numpy as np, pandas as pd
import statsmodels.api as sm
import ffdata

def nw(y, X, lags):
    m = sm.OLS(y, sm.add_constant(X)).fit(cov_type='HAC', cov_kwds={'maxlags': max(lags, 1)})
    return m

def oos_r2(y, x, start_idx, h=1):
    """R² hors échantillon : prévision = régression estimée sur les seules années dont le rendement futur était déjà connu à la date t
    (horizon h ans : années s avec s + h <= t, donc y[:t-h+1]) ; référence = moyenne historique sur le même échantillon."""
    e_m, e_h = [], []
    for t in range(start_idx, len(y)):
        yt, xt = y[:t - h + 1], x[:t - h + 1]
        ok = ~(np.isnan(yt) | np.isnan(xt))
        if ok.sum() < 20 or np.isnan(y[t]) or np.isnan(x[t]): continue
        b = np.polyfit(xt[ok], yt[ok], 1); f = b[0] * x[t] + b[1]
        e_m.append((y[t] - f) ** 2); e_h.append((y[t] - yt[ok].mean()) ** 2)
    return (1 - np.sum(e_m) / np.sum(e_h)) if e_h else np.nan, len(e_m)

def run():
    ret, me, bm = ffdata.industries12()
    F = ffdata.factors_monthly()
    dret, dbm = ffdata.bm_deciles()
    out = {'source': 'Kenneth R. French Data Library (CRSP/Compustat, US stocks)', 'built': str(pd.Timestamp.today().date())}
    # ---------------- Niveau 1 : valorisation du marché
    years = [y for y in bm.index if 1927 <= y]
    rows = []
    for y in years:
        dec, jun = pd.Timestamp(f'{y-1}-12-31'), pd.Timestamp(f'{y}-06-30')
        if dec not in me.index or jun not in me.index: continue
        be = (bm.loc[y] * me.loc[dec]).sum(min_count=6)                 # fonds propres agrégés (M$)
        bm_jun = be / me.loc[jun].sum()                                  # B/M fin juin Y (capitalisation à jour)
        rows.append({'year': y, 'bm': bm_jun})
    M = pd.DataFrame(rows).set_index('year')
    ex = F['Mkt-RF']; lg = np.log1p(ex + F['RF']) - np.log1p(F['RF'])  # rendement excédentaire logarithmique mensuel
    for h in (1, 3, 5):
        M[f'fwd{h}'] = [lg[(lg.index > pd.Timestamp(f'{y}-06-30')) & (lg.index <= pd.Timestamp(f'{y+h}-06-30'))].sum()
                        if pd.Timestamp(f'{y+h}-06-30') <= lg.index[-1] else np.nan for y in M.index]
    M['lbm'] = np.log(M.bm)
    L1 = {}
    for h in (1, 3, 5):
        d = M[['lbm', f'fwd{h}']].dropna()
        m = nw(d[f'fwd{h}'].values, d[['lbm']].values, h)
        r2o, n_o = oos_r2(M[f'fwd{h}'].values, M.lbm.values, list(M.index).index(1950), h)
        L1[f'{h}y'] = {'slope': float(m.params[1]), 't': float(m.tvalues[1]), 'r2': float(m.rsquared), 'n': int(len(d)), 'oos_r2': float(r2o), 'oos_n': n_o}
    # niveau actuel (fin du dernier mois disponible) : B/M = fonds propres de juin / capitalisation du dernier mois
    y0 = M.index[-1]; last = me.index[-1]
    be0 = (bm.loc[y0] * me.loc[pd.Timestamp(f'{y0-1}-12-31')]).sum()
    bm_now = be0 / me.loc[last].sum()
    pct = float((M.bm < bm_now).mean())                                 # part des années où le marché était MOINS cher qu'aujourd'hui
    d = M[['lbm', 'fwd1']].dropna(); b1 = np.polyfit(d.lbm, d.fwd1, 1)
    d5 = M[['lbm', 'fwd5']].dropna(); b5 = np.polyfit(d5.lbm, d5.fwd5, 1)
    L1['now'] = {'month': str(last.date()), 'bm': float(bm_now), 'pb': float(1 / bm_now), 'percentile_cheapness': pct,
                 'median_bm': float(M.bm.median()), 'pred_excess_1y': float(np.expm1(b1[0] * np.log(bm_now) + b1[1])),
                 'pred_excess_5y_ann': float(np.expm1((b5[0] * np.log(bm_now) + b5[1]) / 5)), 'avg_excess_1y': float(np.expm1(d.fwd1.mean()))}
    L1['history'] = [[int(y), round(float(v), 4)] for y, v in M.bm.items()]
    out['market'] = L1
    # ---------------- Niveau 2a : secteurs (valorisation vs propre historique ; momentum)
    mkt_bm = M.bm
    rel = np.log(bm.loc[M.index].div(mkt_bm, axis=0))                   # valorisation relative au marché (log B/M secteur / marché)
    z = (rel - rel.shift(1).rolling(20, min_periods=10).mean()) / rel.shift(1).rolling(20, min_periods=10).std()
    mret = (me.shift(1).mul(ret).sum(axis=1) / me.shift(1).sum(axis=1))  # rendement du marché (pondéré)
    cum = lambda s, a, b: float(np.prod(1 + s[(s.index > a) & (s.index <= b)]) - 1)
    recs = []
    for y in M.index:
        a, b = pd.Timestamp(f'{y}-06-30'), pd.Timestamp(f'{y+1}-06-30')
        if b > ret.index[-1]: continue
        m_ = cum(mret, a, b)
        mom = {i: cum(ret[i], a - pd.offsets.MonthEnd(12), a - pd.offsets.MonthEnd(1)) for i in ret.columns}
        for i in ret.columns:
            recs.append({'year': y, 'ind': i, 'z': z.at[y, i] if i in z.columns else np.nan, 'mom': mom[i], 'xr': cum(ret[i], a, b) - m_})
    S = pd.DataFrame(recs)
    def xs(col, sign=1, period=None):
        d = S if period is None else S[(S.year >= period[0]) & (S.year <= period[1])]
        ic, spread = [], []
        for y, g in d.groupby('year'):
            g = g.dropna(subset=[col, 'xr'])
            if len(g) < 8: continue
            ic.append(sign * g[col].rank().corr(g.xr.rank()))
            g = g.assign(s=sign * g[col]).sort_values('s')
            spread.append(g.xr.tail(3).mean() - g.xr.head(3).mean())
        T = lambda a: float(np.mean(a) / (np.std(a, ddof=1) / np.sqrt(len(a)))) if len(a) > 2 else np.nan
        return {'ic': float(np.mean(ic)), 'ic_t': T(ic), 'top3_minus_bottom3': float(np.mean(spread)), 'spread_t': T(spread), 'years': len(ic)}
    out['sectors'] = {}
    for name, col, sign in [('valuation_vs_history', 'z', 1), ('momentum_12_1', 'mom', 1)]:
        out['sectors'][name] = {'full': xs(col, sign), 'first_1947_1986': xs(col, sign, (1947, 1986)), 'second_1987_2025': xs(col, sign, (1987, 2025))}
    yN = M.index[-1]
    out['sectors']['now'] = {i: {'z': None if pd.isna(z.at[yN, i]) else round(float(z.at[yN, i]), 2), 'rel_bm': round(float(np.exp(rel.at[yN, i])), 3)} for i in ret.columns}
    # ---------------- Niveau 2b : value / growth (écart de valorisation)
    vs = np.log(dbm['Hi 10'] / dbm['Lo 10'])
    hml = F['HML']
    V = pd.DataFrame({'spread': vs})
    V['fwd1'] = [cum(hml, pd.Timestamp(f'{y}-06-30'), pd.Timestamp(f'{y+1}-06-30')) if pd.Timestamp(f'{y+1}-06-30') <= hml.index[-1] else np.nan for y in V.index]
    V['fwd3'] = [cum(hml, pd.Timestamp(f'{y}-06-30'), pd.Timestamp(f'{y+3}-06-30')) if pd.Timestamp(f'{y+3}-06-30') <= hml.index[-1] else np.nan for y in V.index]
    VG = {}
    for h in (1, 3):
        d = V[['spread', f'fwd{h}']].dropna()
        m = nw(d[f'fwd{h}'].values, d[['spread']].values, h)
        r2o, n_o = oos_r2(V[f'fwd{h}'].values, V.spread.values, list(V.index).index(1950), h)
        VG[f'{h}y'] = {'slope': float(m.params[1]), 't': float(m.tvalues[1]), 'r2': float(m.rsquared), 'n': int(len(d)), 'oos_r2': float(r2o), 'oos_n': n_o}
    VG['now'] = {'year': int(V.index[-1]), 'spread': float(np.exp(V.spread.iloc[-1])), 'percentile': float((V.spread < V.spread.iloc[-1]).mean()),
                 'median': float(np.exp(V.spread.median())), 'avg_hml_1y': float(V.fwd1.mean())}
    out['value_growth'] = VG
    return out, M, S, V

if __name__ == '__main__':
    out, M, S, V = run()
    json.dump(out, open('../data/bt/result_topdown.json', 'w'), indent=1)
    print(json.dumps({k: v for k, v in out.items() if k not in ('market',)}, indent=1)[:3000])
    print(json.dumps({k: v for k, v in out['market'].items() if k != 'history'}, indent=1))
