"""Banc de test — étape 8 (28/11/2026) : signaux documentés ajoutés à la version B, et validation du côté short.
  dilution   : variation sur 12 mois du nombre d'actions (bas = mieux : rachats d'actions > émissions)
  gp_assets  : marge brute / total de l'actif (Novy-Marx 2013, rentabilité « brute »)
  accruals   : (résultat net − cash-flow opérationnel) / actif (Sloan 1996 ; bas = mieux)
Chaque signal -> percentile dans le secteur (fonction de production pct_rank), ajouté à 10 % au score B (momentum 40, valeur 40, cash 10).
Short B : 5 ou 10 scores B les plus bas (< 30) en tendance baissière (momentum 6 mois < 0), gardés tant qu'ils restent dans le 2,9 % du bas.
Résultats (excès/an vs univers 2014-2019 / 2020-2026, frais 0,3 %) — B : +4,6 / +10,3 ; + dilution 5 % : +4,9 / +17,8 ; 10 % : +7,7 / +22,8 ;
15 % : +9,1 / +24,1 ; 20 % : +10,2 / +23,7 ; 30 % : +10,0 / +24,4 (tous les voisins gagnent sur les deux périodes) ; top 10 / 15 / 30 avec dilution
10 % : +18,6 / +13,7, +8,3 / +20,9, +3,9 / +15,2 ; rendements plafonnés à +50 %/mois : B +1,6 / +3,3, B + dilution +4,4 / +13,1 ; meilleure que B
9 années sur 13. + marge brute/actif : +1,3 / +10,1 (écartée) ; + qualité des bénéfices : +3,9 / +16,8 (écartée, perd sur 2014-2019).
Short B (5 lignes) : panier vs univers +1,7 / −10,8 %/an, short en absolu −28,7 / −27,0 %/an, pire baisse −90 / −95 % ; 10 lignes : −25 / −30 %/an.
Usage : US_PANEL=panel_us_fast.pkl python3 bt_b_signals.py"""
import os, sys, numpy as np, pandas as pd
os.environ.setdefault('US_PANEL', 'panel_us_fast.pkl')
import bt_fund as bf
from bt_b_variants import run as run_long
import bt_b_variants as bv
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'pipeline'))
from rating import pct_rank
R = '../data/research'
d = bv.d
F = pd.read_pickle(f'{R}/sec_panel.pkl')[['sym', 'date', 'gp_ttm', 'assets', 'ni_ttm', 'ocf_ttm']]
d = d.drop(columns=[c for c in ['gp_ttm', 'assets', 'ni_ttm', 'ocf_ttm'] if c in d]).merge(F, on=['sym', 'date'], how='left')
d = d.sort_values(['sym', 'date'])
sh = (d.mcap_fin / d.price)
prev = sh.groupby(d.sym).shift(12); same = d.groupby('sym').date.shift(12) == d.date - pd.offsets.MonthEnd(12)
iss = (sh / prev - 1).where(same)
d['dilution'] = iss.where((iss > -0.75) & (iss < 3))          # au-delà : erreur d'échelle du nombre d'actions probable
d['gp_assets'] = (d.gp_ttm / d.assets).where(d.assets > 0)
d['accruals'] = ((d.ni_ttm - d.ocf_ttm) / d.assets).where(d.assets > 0)
for c, hb in [('dilution', False), ('gp_assets', True), ('accruals', False)]:
    d['s_' + c] = d.groupby('date', group_keys=False).apply(lambda g: pct_rank(g[c], hb, g.sector.fillna('Unknown')))
print('couverture', {c: round(float(d[c].notna().mean()), 2) for c in ['dilution', 'gp_assets', 'accruals']}, flush=True)
base = {'b_momentum': .40, 'b_value': .40, 'f_cash': .10}
for c in ['dilution', 'gp_assets', 'accruals']: d = bf.composite(d, {**base, 's_' + c: .10}, 'B_' + c)
d = bf.composite(d, {**base, 's_dilution': .05, 's_gp_assets': .05}, 'B_dil_gpa')
bv.d = d   # run() de bt_b_variants lit bv.d
H = {'2014-2019': ('2014-01-01', '2019-12-31'), '2020-2026': ('2020-01-01', '2026-12-31')}

def run_short(col, N=5, keep_pct=0.029, cost=0.003, lo='2014-01-01', hi='2026-10-31'):
    """Panier short : rendement du panier vs univers (négatif = le short rapporte) et rendement du short lui-même."""
    X = d[(d.date >= lo) & (d.date <= hi)]; held = set(); bk = [1.0]; un = [1.0]; sh_ = [1.0]
    for dt in sorted(X.date.unique())[:-1]:
        G = X[X.date == dt].dropna(subset=[col, 'fwd1']).set_index('sym')
        pr = G[col].rank(pct=True)
        keep = {s for s in held if s in pr.index and pr[s] <= keep_pct}
        cand = G[(G[col] < 30) & (G.mom6_1 < 0)].sort_values(col).index
        new = [s for s in cand if s not in keep][:max(0, N - len(keep))]
        n_tr = len(held - keep) + len(new); held = keep | set(new)
        r = G.fwd1.reindex(list(held)).fillna(0).clip(-0.95, 3).mean() if held else 0
        bk.append(bk[-1] * (1 + r)); un.append(un[-1] * (1 + G.fwd1.mean())); sh_.append(sh_[-1] * (1 - r - cost * n_tr / N))
    yrs = (len(bk) - 1) / 12; b, u, s = bk[-1], un[-1], sh_[-1]
    return {'basket_vs_univ': round(((b / u) ** (1 / yrs) - 1) * 100, 1), 'short_abs': round((s ** (1 / yrs) - 1) * 100, 1),
            'short_maxdd': round(float((np.array(sh_) / np.maximum.accumulate(sh_) - 1).min()) * 100, 1)}

if __name__ == '__main__':
    for h, (a, b) in H.items():
        print(h, 'IC (corrélation de rang avec le rendement du mois suivant) :',
              {c: round(bf.ic(d, 's_' + c, a, b)['ic'], 4) for c in ['dilution', 'gp_assets', 'accruals']}, flush=True)
    for name, col in [('B', 'B'), ('B + dilution 10 %', 'B_dilution'), ('B + marge brute/actif 10 %', 'B_gp_assets'),
                      ('B + qualité des bénéfices 10 %', 'B_accruals'), ('B + dilution 5 % + marge brute/actif 5 %', 'B_dil_gpa')]:
        r = {h: run_long(col, lo=a, hi=b) for h, (a, b) in H.items()}
        print(f"{name:42s} | " + ' | '.join(f"{h} {x['excess_ann']*100:+5.1f}%/an IR {x['ir']:+.2f} pire baisse {x['maxdd']*100:5.1f}%" for h, x in r.items()), flush=True)
    for N in (5, 10):
        r = {h: run_short('B', N=N, lo=a, hi=b) for h, (a, b) in H.items()}
        print(f"Short B {N:2d} lignes | " + ' | '.join(f"{h} panier vs univers {x['basket_vs_univ']:+5.1f}%/an, short {x['short_abs']:+5.1f}%/an, pire baisse du short {x['short_maxdd']:5.1f}%" for h, x in r.items()), flush=True)
