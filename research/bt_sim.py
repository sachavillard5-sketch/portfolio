"""Banc de test — étape 4 : simulation quotidienne des règles de rating sur 2018-2026 (changements 1 et 2 + rythme quotidien / hebdo).
Score de prix recalculé chaque jour avec les poids de production du bloc momentum (percentiles dans le secteur, ramenés à moyenne 50 /
écart-type 15) ; graphique et technique repris du panel mensuel (fin de mois précédente). Les fondamentaux ne sont pas reconstituables
au quotidien : le test compare des RÈGLES (seuils, stops, rythme) à score égal, pas la qualité du score lui-même.
Portefeuille : toutes les actions « Buy » (score ≥ seuil d'entrée), équipondérées, frais 0,10 % par transaction, en devise locale ;
comparé à l'équipondéré de tout l'échantillon. Usage : python3 bt_sim.py -> ../data/research/sim.json"""
import json, sys, numpy as np, pandas as pd, warnings
warnings.filterwarnings('ignore')
R = '../data/research'; COST = 0.001
S = json.load(open(f'{R}/sample.json')); PR = pd.read_pickle(f'{R}/prices.pkl')
C = pd.DataFrame({s: d.Close for s, d in PR.items()}).sort_index()
H = pd.DataFrame({s: d.High for s, d in PR.items()}).reindex(C.index)
L = pd.DataFrame({s: d.Low for s, d in PR.items()}).reindex(C.index)
C = C[C.index >= '2017-01-01']; H = H.reindex(C.index); L = L.reindex(C.index)
Cf = C.ffill(limit=5)
# rendements mesurés en euros (scores en devise locale, comme en production)
from bt_fx import to_eur
Ce = to_eur(Cf, S['ccy'])
ret = Ce.pct_change(fill_method=None).clip(-0.5, 1.0)
# --- caractéristiques quotidiennes (mêmes définitions que features.price_features)
m12 = Cf.shift(21) / Cf.shift(252) - 1; m6 = Cf.shift(21) / Cf.shift(126) - 1
vol = ret.rolling(252, min_periods=200).std() * np.sqrt(252); radj = m12 / vol
h52 = Cf / H.ffill(limit=5).rolling(252, min_periods=200).max() - 1
tr = pd.concat([(H - L), (H - Cf.shift()).abs(), (L - Cf.shift()).abs()]).groupby(level=0).max()
atr = tr.reindex(C.index).rolling(14, min_periods=10).mean().ffill(limit=5)
sec = pd.Series(S['sector']).reindex(C.columns).fillna('Unknown')

def srank(X):
    out = pd.DataFrame(np.nan, index=X.index, columns=X.columns)
    for s, cols in sec.groupby(sec).groups.items():
        out[cols] = X[cols].rank(axis=1, pct=True) * 100
    return out
# bloc momentum de production (révisions / surprises absentes : poids renormalisés)
num = sum(srank(x).fillna(0) * w for x, w in [(m12, .30), (radj, .20), (m6, .10), (h52, .05)])
den = sum(srank(x).notna() * w for x, w in [(m12, .30), (radj, .20), (m6, .10), (h52, .05)])
bmom = (num / den.replace(0, np.nan))
# graphique / technique : panel mensuel, valeur de la fin de mois précédente
PN = pd.read_pickle(f'{R}/panel_price.pkl')
import os; sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'pipeline'))
from rating import block_graph
PN['b_graph'] = pd.concat([block_graph(g)[0] for _, g in PN.groupby('date')])
def daily(col):
    M = PN.pivot_table(index='date', columns='sym', values=col)
    return M.reindex(C.index.union(M.index)).ffill().reindex(C.index).reindex(columns=C.columns)
bgraph, btech, sup = daily('b_graph'), daily('tech_score'), daily('sup')

def score(wm, wg, wt):
    w = bmom.notna() * wm + bgraph.notna() * wg + btech.notna() * wt
    raw = (bmom.fillna(0) * wm + bgraph.fillna(0) * wg + btech.fillna(0) * wt) / w.replace(0, np.nan)
    z = raw.sub(raw.mean(axis=1), axis=0).div(raw.std(axis=1), axis=0)
    return (50 + 15 * z).clip(0, 100)

def simulate(SC, enter=65, exit_=65, cadence='daily', stop='none', start='2018-07-01', end='2026-11-30'):
    idx = SC.index[(SC.index >= start) & (SC.index <= end)]
    fri = set(d for d in idx if d.weekday() == 4)
    held = {}; eq = [1.0]; uni = [1.0]; trades = 0; holds = []; stops = 0; nn = []
    sc_np = SC.reindex(idx); r_np = ret.reindex(idx); c_np = Cf.reindex(idx); a_np = atr.reindex(idx); s_np = sup.reindex(idx)
    for i in range(1, len(idx)):
        d, p = idx[i], idx[i - 1]
        r = r_np.loc[d]
        # rendement du jour des positions tenues depuis la veille
        if held:
            rr = r.reindex(list(held)).fillna(0)
            eq.append(eq[-1] * (1 + rr.mean()))
        else: eq.append(eq[-1])
        uni.append(uni[-1] * (1 + r.dropna().mean())); nn.append(len(held))
        px = c_np.loc[d]
        # stops (vérifiés chaque jour, comme un ordre posé chez le broker)
        if stop != 'none':
            for s in list(held):
                if px.get(s) is not None and np.isfinite(px[s]) and px[s] <= held[s]['stop']:
                    holds.append(i - held[s]['i']); del held[s]; trades += 1; stops += 1; eq[-1] *= (1 - COST / max(len(held) + 1, 1))
        if cadence == 'weekly' and d not in fri: continue
        sc = sc_np.loc[d]
        keep = {s for s in held if np.isfinite(sc.get(s, np.nan)) and sc[s] >= exit_}
        new = set(sc.index[(sc >= enter).values]) - set(held)
        out = set(held) - keep
        for s in out: holds.append(i - held[s]['i']); del held[s]
        for s in new:
            c0, a0 = px.get(s), a_np.loc[d].get(s)
            if c0 is None or not np.isfinite(c0) or not np.isfinite(a0 if a0 is not None else np.nan): continue
            if stop == 'current':
                sp = s_np.loc[d].get(s); st = (sp - a0) if (sp is not None and np.isfinite(sp) and sp < c0 * 0.995) else c0 - 2.5 * a0
                st = max(min(st, c0 - 1.5 * a0), c0 * 0.65)
            elif stop == 'atr2.5': st = c0 - 2.5 * a0
            elif stop == 'atr3': st = c0 - 3 * a0
            elif stop == 'atr4': st = c0 - 4 * a0
            else: st = -np.inf
            held[s] = {'i': i, 'stop': st}
        n = len(out) + len(new); trades += n
        if n: eq[-1] *= (1 - COST * n / max(len(held), 1))
    e, u = pd.Series(eq, index=idx), pd.Series(uni, index=idx)
    yrs = (idx[-1] - idx[0]).days / 365.25
    ex = (e.pct_change() - u.pct_change()).dropna()
    dd = float((e / e.cummax() - 1).min()); du = float((u / u.cummax() - 1).min())
    return {'excess_ann': round(float((e.iloc[-1] / u.iloc[-1]) ** (1 / yrs) - 1), 4), 'ir': round(float(ex.mean() / ex.std() * np.sqrt(252)), 2),
            'ret_ann': round(float(e.iloc[-1] ** (1 / yrs) - 1), 4), 'maxdd': round(dd, 4), 'maxdd_universe': round(du, 4),
            'trades_per_year': round(trades / yrs), 'avg_hold_days': round(float(np.mean(holds)) if holds else 0, 1), 'stops_per_year': round(stops / yrs),
            'avg_names': round(float(np.mean(nn)), 1)}

if __name__ == '__main__':
    out = {}
    SC = {'current': score(.30, .10, .05), 'candidate': score(.35, .025, .025)}
    variants = [('A actuel : quotidien, 65/65, stop actuel', dict(enter=65, exit_=65, cadence='daily', stop='current')),
                ('B quotidien, 65/58, stop actuel', dict(enter=65, exit_=58, cadence='daily', stop='current')),
                ('C hebdo, 65/65, stop actuel', dict(enter=65, exit_=65, cadence='weekly', stop='current')),
                ('D hebdo, 65/58, stop actuel', dict(enter=65, exit_=58, cadence='weekly', stop='current')),
                ('E hebdo, 65/58, stop 2,5 ATR', dict(enter=65, exit_=58, cadence='weekly', stop='atr2.5')),
                ('F hebdo, 65/58, stop 3 ATR', dict(enter=65, exit_=58, cadence='weekly', stop='atr3')),
                ('G hebdo, 65/58, stop 4 ATR', dict(enter=65, exit_=58, cadence='weekly', stop='atr4')),
                ('H hebdo, 65/58, sans stop', dict(enter=65, exit_=58, cadence='weekly', stop='none')),
                ('I quotidien, 65/58, stop 3 ATR', dict(enter=65, exit_=58, cadence='daily', stop='atr3'))]
    if len(sys.argv) > 1 and sys.argv[1] == 'dd':
        SC = {'current': SC['current']}; variants = [v for v in variants if v[0][0] in 'ACDGH']
    for sname, sc in SC.items():
        for vname, kw in variants:
            res = {p: simulate(sc, **kw, start=a, end=b) for p, (a, b) in {'2018-2021': ('2018-07-01', '2021-12-31'), '2022-2026': ('2022-01-01', '2026-11-30')}.items()}
            out[f'{sname} | {vname}'] = res
            a, b = res['2018-2021'], res['2022-2026']
            print(f"{sname:9s} {vname:38s} | 18-21 excès {a['excess_ann']*100:+5.1f}%/an IR {a['ir']:+.2f} trades/an {a['trades_per_year']:5d} durée {a['avg_hold_days']:5.1f} j stops/an {a['stops_per_year']:4d}"
                  f" | 22-26 excès {b['excess_ann']*100:+5.1f}%/an IR {b['ir']:+.2f} trades/an {b['trades_per_year']:5d} durée {b['avg_hold_days']:5.1f} j stops/an {b['stops_per_year']:4d}", flush=True)
    if len(sys.argv) > 1 and sys.argv[1] == 'dd':
        for k, v in out.items():
            print(k, {p: (f"{x['ret_ann']*100:+.1f}%/an, perte max {x['maxdd']*100:.1f}% (univers {x['maxdd_universe']*100:.1f}%)") for p, x in v.items()})
    json.dump(out, open(f'{R}/sim' + ('_dd' if len(sys.argv) > 1 else '') + '.json', 'w'), indent=1)
    print('TERMINÉ')
