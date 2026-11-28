"""Banc de test — étape 2 : panel mensuel des caractéristiques de prix, calculées avec le code de production (features.price_features)
à chaque fin de mois, sur l'historique disponible à cette date uniquement (pas de regard vers l'avenir).
Usage : python3 bt_panel.py  -> ../data/research/panel_price.pkl (une ligne par action et par fin de mois)"""
import sys, os, time, numpy as np, pandas as pd, warnings
from concurrent.futures import ProcessPoolExecutor
warnings.filterwarnings('ignore')
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'pipeline'))
from features import price_features

OUT = '../data/research'
KEEP = ['mom12_1', 'mom6_1', 'mom_riskadj', 'dist_52wh', 'ret_1m', 'vol_1y', 'cvar95', 'atr', 'rsi', 'above_sma200',
        'g_mtf', 'g_pattern', 'g_sr', 'g_channel', 'g_div', 'tech_score', 'trend_d', 'trend_w', 'trend_m']
DATES = pd.date_range(os.environ.get('PANEL_START', '2018-01-31'), '2026-10-31', freq='ME')

def one(args):
    sym, d = args
    rows = []
    for dt in DATES:
        x = d[d.index <= dt]
        if len(x) < 260 or (dt - x.index[-1]).days > 7: continue   # au moins ~1 an d'historique et une cotation récente
        try: f = price_features(x)
        except Exception: f = None
        if not f: continue
        c = float(x.Close.iloc[-1])
        sup = [s for s in (f.get('supports') or []) if s < c * 0.995]; res = [r for r in (f.get('resistances') or []) if r > c * 1.005]
        row = {'sym': sym, 'date': dt, 'close': c, 'sup': max(sup) if sup else np.nan, 'res': min(res) if res else np.nan,
               'adv': float((x.Close * x.Volume).iloc[-60:].mean())}
        row.update({k: f.get(k) for k in KEEP})
        rows.append(row)
    return rows

if __name__ == '__main__':
    src = sys.argv[1] if len(sys.argv) > 1 else 'prices.pkl'; dst = sys.argv[2] if len(sys.argv) > 2 else 'panel_price.pkl'
    P = pd.read_pickle(f'{OUT}/{src}')
    t = time.time(); rows = []
    with ProcessPoolExecutor(4) as ex:
        for i, r in enumerate(ex.map(one, P.items(), chunksize=4)):
            rows += r
            if i % 100 == 0: print(f'{i}/{len(P)} actions — {len(rows)} lignes — {time.time() - t:.0f} s', flush=True)
    pd.DataFrame(rows).to_pickle(f'{OUT}/{dst}')
    print('TERMINÉ', len(rows), f'{time.time() - t:.0f} s')
