"""Panel mensuel rapide (momentum seulement, mêmes définitions que features.price_features), pour un premier passage du test
fondamental en attendant le panel complet (graphique et techniques, beaucoup plus lent).
Usage : python3 bt_panel_fast.py prices_us.pkl panel_us_fast.pkl"""
import sys, numpy as np, pandas as pd
R = '../data/research'
P = pd.read_pickle(f'{R}/{sys.argv[1]}')
C = pd.DataFrame({s: d.Close for s, d in P.items()}).sort_index(); H = pd.DataFrame({s: d.High for s, d in P.items()}).reindex(C.index)
Cf = C.ffill(limit=5); r = Cf.pct_change(fill_method=None)
m12 = Cf.shift(21) / Cf.shift(252) - 1; m6 = Cf.shift(21) / Cf.shift(126) - 1
vol = r.rolling(252, min_periods=200).std() * np.sqrt(252); radj = m12 / vol
h52 = Cf / H.ffill(limit=5).rolling(252, min_periods=200).max() - 1
M = pd.date_range('2013-06-30', '2026-10-31', freq='ME')
def at(X): return X.reindex(X.index.union(M)).ffill(limit=7).reindex(M)
out = pd.concat({'mom12_1': at(m12).stack(), 'mom6_1': at(m6).stack(), 'mom_riskadj': at(radj).stack(), 'dist_52wh': at(h52).stack(), 'vol_1y': at(vol).stack()}, axis=1)
out.index.names = ['date', 'sym']; out = out.reset_index()
for c in ['g_mtf', 'g_pattern', 'g_sr', 'g_channel', 'g_div', 'tech_score']: out[c] = np.nan
out.to_pickle(f'{R}/{sys.argv[2]}'); print('TERMINÉ', len(out))
