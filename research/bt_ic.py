"""Banc de test — étape 3 : pouvoir prédictif (IC) des blocs de prix, calculés avec les fonctions de production (rating.py),
comparé au backtest d'origine du 2/10/2026 (contrôle que le banc reconstruit mesure la même chose), puis jeux de poids candidats.
IC = corrélation de Spearman, chaque fin de mois, entre le score et le rendement du mois suivant moins la moyenne de sa zone.
Usage : python3 bt_ic.py  -> affiche les résultats et écrit ../data/research/ic_price.json"""
import sys, os, json, numpy as np, pandas as pd, warnings
warnings.filterwarnings('ignore')
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'pipeline'))
from rating import block_momentum, block_graph, pct_rank, row_wavg

R = '../data/research'
S = json.load(open(f'{R}/sample.json'))
P = pd.read_pickle(f'{R}/panel_price.pkl')
P['sector'] = P.sym.map(S['sector']).fillna('Unknown'); P['zone'] = P.sym.map(S['zone']).fillna('Other')
P = P.sort_values(['sym', 'date'])
# rendements futurs en euros (les scores restent en devise locale, comme en production)
from bt_fx import to_eur
_C = P.pivot_table(index='date', columns='sym', values='close'); _E = to_eur(_C, S['ccy'])
P['close'] = P.set_index(['date', 'sym']).index.map(_E.stack().to_dict())
P['fwd1'] = P.groupby('sym').close.shift(-1) / P.close - 1
P['fwd3'] = P.groupby('sym').close.shift(-3) / P.close - 1
gap = (P.groupby('sym').date.shift(-1) - P.date).dt.days
P.loc[gap > 40, 'fwd1'] = np.nan   # trou de cotation : pas de rendement « mensuel »
P = P[(P.date >= '2018-07-31')]

def blocks(g):
    g = g.copy()
    g['b_momentum'], _ = block_momentum(g)
    g['b_graph'], _ = block_graph(g)
    g['b_tech'] = g['tech_score']
    for c in ['mom12_1', 'mom6_1', 'mom_riskadj', 'dist_52wh']: g['p_' + c] = pct_rank(g[c], True, g['sector'].fillna('Unknown'))
    return g
P = pd.concat([blocks(g) for _, g in P.groupby('date')])

def composite(g, w):
    sc, _ = row_wavg(g[[c for c in w]], w)
    return sc

SETS = {'current (30/10/5)': {'b_momentum': .30, 'b_graph': .10, 'b_tech': .05},
        'candidate (35/2.5/2.5)': {'b_momentum': .35, 'b_graph': .025, 'b_tech': .025},
        'momentum only': {'b_momentum': 1.0}}
for name, w in SETS.items():
    P['c_' + name] = pd.concat([composite(g, w) for _, g in P.groupby('date')])

def ic_stats(col, ret='fwd1', lo=None, hi=None):
    X = P if lo is None else P[(P.date >= lo) & (P.date <= hi)]
    ics, spreads = [], []
    for d, g in X.groupby('date'):
        g = g[[col, ret, 'zone']].dropna()
        if len(g) < 100: continue
        ex = g[ret] - g.groupby('zone')[ret].transform('mean')
        ics.append(g[col].rank().corr(ex.rank()))
        q = pd.qcut(g[col].rank(method='first'), 5, labels=False)
        spreads.append(ex[q == 4].mean() - ex[q == 0].mean())
    ics, spreads = np.array(ics), np.array(spreads)
    n = len(ics)
    return {'ic': round(float(ics.mean()), 4), 'ic_t': round(float(ics.mean() / ics.std() * np.sqrt(n)), 2),
            'q5_q1': round(float(spreads.mean()), 4), 'q5_q1_t': round(float(spreads.mean() / spreads.std() * np.sqrt(n)), 2), 'months': n}

cols = ['mom12_1', 'mom6_1', 'mom_riskadj', 'dist_52wh', 'b_momentum', 'g_mtf', 'g_pattern', 'g_sr', 'g_channel', 'g_div', 'b_graph', 'b_tech'] + ['c_' + k for k in SETS]
out = {}
for c in cols:
    out[c] = {'all': ic_stats(c), 'first_2018_2021': ic_stats(c, lo='2018-07-31', hi='2021-12-31'), 'second_2022_2026': ic_stats(c, lo='2022-01-01', hi='2026-12-31')}
    a, f, s = out[c]['all'], out[c]['first_2018_2021'], out[c]['second_2022_2026']
    print(f"{c:28s} IC {a['ic']:+.4f} (t {a['ic_t']:+.2f})  Q5-Q1 {a['q5_q1']*100:+.2f}%/m (t {a['q5_q1_t']:+.2f})  | 2018-21 IC {f['ic']:+.4f} | 2022-26 IC {s['ic']:+.4f}")
json.dump(out, open(f'{R}/ic_price.json', 'w'), indent=1)
orig = json.load(open('../data/research/backtest_orig.json')) if os.path.exists('../data/research/backtest_orig.json') else None
if orig:
    print('\nContrôle vs backtest d’origine (IC à 1 mois) :')
    for c in ['mom12_1', 'mom6_1', 'mom_riskadj', 'dist_52wh', 'b_momentum', 'b_graph', 'b_tech', 'g_pattern', 'g_div']:
        o = orig['price']['r1'].get(c, {}).get('ic')
        print(f"  {c:14s} origine {o:+.4f}  reconstruit {out[c]['all']['ic']:+.4f}")
