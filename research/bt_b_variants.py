"""Banc de test — étape 7 (28/11/2026) : pistes d'amélioration de la version B (momentum 45 + valeur 45 + qualité du cash 10, top 20,
on garde tant qu'on reste dans le top 2,9 %), sur le panel US point-in-time (comptes SEC), frais 0,3 %, rendements mensuels.
Règle : une piste n'est retenue que si elle gagne sur les DEUX périodes.
Résultats (excès/an vs univers, pire baisse) — B : +4,6 / +10,3 % (−21,6 / −26,8 %) ; pondéré par le risque : −0,2 / +9,3 ;
filtre de marché 50 % cash : +3,7 / +6,2 ; 100 % cash : +2,5 / +1,6 (pire baisse −33,9 % en 2020-2026) ; + rentabilité : −2,4 / +2,3 ;
+ croissance : −1,2 / +14,8 ; top 25 : +2,0 / +10,6 ; top 30 : +2,6 / +13,3. Aucune ne gagne sur les deux périodes : B inchangée.
Usage : US_PANEL=panel_us_fast.pkl python3 bt_b_variants.py"""
import os, numpy as np, pandas as pd
os.environ.setdefault('US_PANEL', 'panel_us_fast.pkl')
import bt_fund as bf
R = '../data/research'
d = pd.read_pickle(f"{R}/fund_blocks_{os.environ['US_PANEL']}")
d = bf.composite(d, {'b_momentum': .45, 'b_value': .45, 'f_cash': .10}, 'B')
d = bf.composite(d, {'b_momentum': .40, 'b_value': .40, 'f_cash': .10, 'f_profitability': .10}, 'B_prof')
d = bf.composite(d, {'b_momentum': .40, 'b_value': .40, 'f_cash': .10, 'f_growth': .10}, 'B_growth')
# filtre de marché : indice équipondéré de l'univers construit avec les rendements PASSÉS uniquement, comparé à sa moyenne sur 10 mois
g = d.dropna(subset=['fwd1']).groupby('date').fwd1.mean().sort_index()
idx = (1 + g).cumprod().shift(1).fillna(1.0)
trend_ok = (idx >= idx.rolling(10, min_periods=10).mean()).reindex(g.index).fillna(True)
rfm = d.groupby('date').rf.first().reindex(g.index).fillna(0) / 12

def run(col, N=20, keep_pct=0.029, cost=0.003, weight='eq', regime=None, lo='2014-01-01', hi='2026-10-31'):
    """regime : part gardée en actions quand le marché est sous sa moyenne 10 mois (None = pas de filtre) ; le reste au taux sans risque."""
    X = d[(d.date >= lo) & (d.date <= hi)]; held = set(); eq = [1.0]; un = [1.0]
    dates = sorted(X.date.unique())
    for dt in dates[:-1]:
        G = X[X.date == dt].dropna(subset=[col, 'fwd1']).set_index('sym')
        pr = G[col].rank(pct=True)
        keep = {s for s in held if s in pr.index and pr[s] >= 1 - keep_pct}
        new = [s for s in G[G[col] >= 65].sort_values(col, ascending=False).index if s not in keep][:max(0, N - len(keep))]
        n_tr = len(held - keep) + len(new); held = keep | set(new); h = list(held)
        if not h: r = 0
        elif weight == 'eq': r = G.fwd1.reindex(h).fillna(0).mean()
        else:
            v = G.vol_1y.reindex(h); v = v.fillna(v.median()).clip(lower=0.10); w = (1 / v) / (1 / v).sum()
            r = float((G.fwd1.reindex(h).fillna(0) * w).sum())
        if regime is not None and not trend_ok.get(dt, True): r = regime * r + (1 - regime) * rfm.get(dt, 0)
        eq.append(eq[-1] * (1 + r - cost * n_tr / N)); un.append(un[-1] * (1 + G.fwd1.mean()))
    e, u = np.array(eq), np.array(un); yrs = len(dates) / 12
    ex = np.diff(e) / e[:-1] - np.diff(u) / u[:-1]
    return {'excess_ann': round(float((e[-1] / u[-1]) ** (1 / yrs) - 1), 4), 'ir': round(float(ex.mean() / ex.std() * np.sqrt(12)), 2),
            'maxdd': round(float((e / np.maximum.accumulate(e) - 1).min()), 4), 'abs_ann': round(float(e[-1] ** (1 / yrs) - 1), 4),
            'univ_ann': round(float(u[-1] ** (1 / yrs) - 1), 4)}

if __name__ == '__main__':
    H = {'2014-2019': ('2014-01-01', '2019-12-31'), '2020-2026': ('2020-01-01', '2026-12-31')}
    V = [('B (top 20, équipondéré)', 'B', {}), ('pondéré par le risque', 'B', dict(weight='invvol')),
         ('filtre de marché, 50 % cash', 'B', dict(regime=0.5)), ('filtre de marché, 100 % cash', 'B', dict(regime=0.0)),
         ('+ rentabilité 10 %', 'B_prof', {}), ('+ croissance 10 %', 'B_growth', {}),
         ('top 25', 'B', dict(N=25, keep_pct=0.029 * 1.25)), ('top 30', 'B', dict(N=30, keep_pct=0.029 * 1.5))]
    for name, col, kw in V:
        r = {h: run(col, lo=a, hi=b, **kw) for h, (a, b) in H.items()}
        print(f"{name:30s} | " + ' | '.join(f"{h} {x['excess_ann']*100:+5.1f}%/an IR {x['ir']:+.2f} pire baisse {x['maxdd']*100:5.1f}%" for h, x in r.items()), flush=True)
