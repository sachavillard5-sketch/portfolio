"""Robustesse du mélange momentum / valeur (étape 6 bis) : proportions voisines, ajout de la famille « qualité du cash » ou des ratios
sans solvabilité/liquidité, taille du portefeuille, règle de sortie. Un réglage n'est retenu que s'il gagne sur les DEUX périodes
et que ses voisins gagnent aussi (pas un point isolé chanceux)."""
import os, json, pandas as pd
os.environ.setdefault('US_PANEL', 'panel_us_fast.pkl')
import bt_fund as bf
R = '../data/research'
d = pd.read_pickle(f"{R}/fund_blocks_{os.environ['US_PANEL']}")
SETS = {'m60_v40': {'b_momentum': .6, 'b_value': .4}, 'm50_v50': {'b_momentum': .5, 'b_value': .5}, 'm40_v60': {'b_momentum': .4, 'b_value': .6},
        'm30_v70': {'b_momentum': .3, 'b_value': .7},
        'm45_v45_cash10': {'b_momentum': .45, 'b_value': .45, 'f_cash': .10},
        'm40_v40_r20v2': {'b_momentum': .40, 'b_value': .40, 'b_ratios_v2': .20},
        'm35_v35_r15v2_cash15': {'b_momentum': .35, 'b_value': .35, 'b_ratios_v2': .15, 'f_cash': .15}}
for k, w in SETS.items(): d = bf.composite(d, w, k)
H = {'2014-2019': ('2014-01-01', '2019-12-31'), '2020-2026': ('2020-01-01', '2026-12-31')}
out = {}
for k in SETS:
    ic = {h: bf.ic(d, k, a, b) for h, (a, b) in H.items()}
    line = f"{k:22s} IC {ic['2014-2019']['ic']:+.4f} / {ic['2020-2026']['ic']:+.4f}"
    for N, hy in [(10, 2), (15, 2), (20, 2), (20, 3)]:
        r = {h: bf.topn(d, k, N=N, hyst=hy, lo=a, hi=b) for h, (a, b) in H.items()}
        out[f'{k}_top{N}_h{hy}'] = r
        line += f" | top{N} h{hy}: {r['2014-2019']['excess_ann']*100:+5.1f} / {r['2020-2026']['excess_ann']*100:+5.1f}"
    print(line, flush=True)
json.dump(out, open(f"{R}/fund_grid.json", 'w'), indent=1); print('TERMINÉ')
