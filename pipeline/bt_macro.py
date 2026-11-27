"""Backtest de la rotation sectorielle par phase du cycle (2003 → aujourd'hui) avec les ETF sectoriels américains (SPDR).
Pour chaque fin de mois : phase connue à cette date (aucune information future) -> rendement du mois suivant de chaque secteur
moins la moyenne des secteurs disponibles. Produit sector_phase.json (table secteur × phase utilisée par le rating) et bt_macro.json."""
import json, numpy as np, pandas as pd, yfinance as yf
import regime as R

H, M = R.history()
etf = yf.download(list(R.SECT_ETF.values()), start='2002-12-01', auto_adjust=True, progress=False)['Close']
etf.index = pd.to_datetime(etf.index).tz_localize(None)
mret = etf.resample('ME').last().pct_change()
nxt = mret.shift(-1)                                   # rendement du mois suivant la date de décision
rel = nxt.sub(nxt.mean(axis=1), axis=0)                # relatif à la moyenne des secteurs disponibles
inv = {v: k for k, v in R.SECT_ETF.items()}
rel = rel.rename(columns=inv).reindex(H.index)
H = H[rel.notna().any(axis=1)]; rel = rel.loc[H.index]
stats = {}
for p in R.PHASES:
    idx = H.index[H.phase == p]; d = {}
    for s in R.SECTORS:
        x = rel.loc[idx, s].dropna()
        if len(x) < 6: d[s] = {'n': int(len(x)), 'mean_m': None, 't': None, 'hit': None}; continue
        d[s] = {'n': int(len(x)), 'mean_m': float(x.mean()), 't': float(x.mean() / (x.std(ddof=1) / np.sqrt(len(x)))), 'hit': float((x > 0).mean())}
    stats[p] = {'months': int(len(idx)), 'sectors': d}
# Table finale : 50 % théorie (horloge d'investissement), 50 % mesure (moyenne réduite vers 0 selon le nombre de mois)
scores = {}
for p in R.PHASES:
    scores[p] = {}
    for s in R.SECTORS:
        th = 50 + 30 * R.THEORY[p][s]
        e = stats[p]['sectors'][s]
        if e['mean_m'] is None: emp = 50.0
        else:
            shr = e['mean_m'] * e['n'] / (e['n'] + 24)        # rétrécissement : peu de mois -> proche de 0
            emp = 50 + 30 * np.tanh(shr / 0.01)              # +1 %/mois -> ~ +23 points
        scores[p][s] = round(0.5 * th + 0.5 * float(emp), 1)
# Test hors échantillon du signal combiné : chaque mois, surpondérer les 4 secteurs les mieux notés pour la phase courante
# (table estimée uniquement sur les mois précédents -> pas de biais d'anticipation)
oos = []
for k, t in enumerate(H.index):
    past = H.index[:k]
    if len(past) < 36: continue
    p = H.phase.iloc[k]; ip = past[H.loc[past, 'phase'] == p]
    sc = {}
    for s in R.SECTORS:
        x = rel.loc[ip, s].dropna(); m = x.mean() * len(x) / (len(x) + 24) if len(x) else 0.0
        sc[s] = 0.5 * (50 + 30 * R.THEORY[p][s]) + 0.5 * (50 + 30 * np.tanh(m / 0.01))
    avail = [s for s in R.SECTORS if pd.notna(rel.loc[t, s])]
    top = sorted(avail, key=lambda s: -sc[s])[:4]; bot = sorted(avail, key=lambda s: sc[s])[:4]
    th_top = sorted(avail, key=lambda s: -R.THEORY[p][s])[:4]
    # momentum sectoriel 6-1 mois (vue de marché actuelle du bloc macro) pour comparaison
    mom = (etf.resample('ME').last().pct_change(6).shift(1)).rename(columns=inv).reindex([t]).iloc[0]
    mtop = sorted([s for s in avail if pd.notna(mom.get(s))], key=lambda s: -mom[s])[:4]
    oos.append({'date': t, 'phase': p, 'top': float(rel.loc[t, top].mean()), 'bottom': float(rel.loc[t, bot].mean()),
                'theory_top': float(rel.loc[t, th_top].mean()), 'mom_top': float(rel.loc[t, mtop].mean()) if mtop else np.nan})
O = pd.DataFrame(oos).set_index('date')
def summ(x):
    x = x.dropna(); return {'months': int(len(x)), 'mean_m': float(x.mean()), 'ann': float(x.mean() * 12), 't': float(x.mean() / (x.std(ddof=1) / np.sqrt(len(x)))), 'hit': float((x > 0).mean())}
res = {'period': [str(H.index[0].date()), str(H.index[-1].date())], 'phase_months': H.phase.value_counts().to_dict(),
       'current_phase': H.phase.iloc[-1], 'per_phase': stats,
       'oos': {'cycle_top4_vs_avg': summ(O['top']), 'cycle_top_minus_bottom': summ(O['top'] - O['bottom']),
               'theory_only_top4': summ(O['theory_top']), 'momentum_top4': summ(O['mom_top'])},
       'method': 'Month-end phase from 7 growth + 4 inflation signals with FRED publication lags (revised data); next-month return of each US sector ETF minus the average of available sector ETFs. Out-of-sample test: sector table re-estimated each month from past months only.'}
json.dump({'scores': scores, 'built': str(pd.Timestamp.today().date()), 'source': 'bt_macro.py',
           'evidence': {'period': res['period'], 'oos_top4_vs_avg': res['oos']['cycle_top4_vs_avg'], 'oos_top_minus_bottom': res['oos']['cycle_top_minus_bottom'],
                        'momentum_top4': res['oos']['momentum_top4'], 'phase_months': res['phase_months']}}, open(R.TABLE_PATH, 'w'), indent=1)
json.dump(res, open('../data/bt_macro.json', 'w'), indent=1, default=str)
H.to_csv('../data/regime_history.csv')
print(json.dumps({k: res[k] for k in ['period', 'phase_months', 'current_phase', 'oos']}, indent=1, default=str))
for p in R.PHASES:
    print(p, stats[p]['months'], {s: (round(v['mean_m']*100, 2) if v['mean_m'] is not None else None, round(v['t'], 1) if v['t'] is not None else None) for s, v in stats[p]['sectors'].items()})
