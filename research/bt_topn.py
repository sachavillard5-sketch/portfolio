"""Banc de test — étape 5 : portefeuille CONCENTRÉ (top N des idées, comme le portefeuille modèle du site), en euros, frais compris.
Teste ensemble les règles qui comptent pour de l'argent réel : rythme (quotidien / hebdo), stabilité (on entre dans le top N, on n'en
sort que si l'on tombe au-delà du rang 2N ou sous le score de sortie), stops, filtres « idées achetables » (liquidité minimale en euros,
3 lignes au plus par zone et par secteur), et le retrait des divergences RSI du bloc graphique.
Usage : python3 bt_topn.py  -> ../data/research/topn.json"""
import json, sys, numpy as np, pandas as pd, warnings
warnings.filterwarnings('ignore')
from bt_sim import S, PR, Cf, Ce, ret, atr, sup, bmom, btech, PN, score, R, C
from rating import row_wavg

COST = float(sys.argv[1]) if len(sys.argv) > 1 else 0.001
zone = pd.Series(S['zone']); sector = pd.Series(S['sector'])
V = pd.DataFrame({s: d.Volume for s, d in PR.items()}).reindex(C.index)
adv = (Ce * V).rolling(60, min_periods=20).mean()   # volume quotidien moyen en euros
# bloc graphique sans les divergences RSI (signal à l'envers dans le backtest : IC -0,011, t -2,7)
G = PN[['sym', 'date', 'g_mtf', 'g_pattern', 'g_sr', 'g_channel']].copy()
G['b'] = row_wavg(G[['g_mtf', 'g_pattern', 'g_sr', 'g_channel']].rename(columns=lambda c: c[2:]), {'mtf': .30, 'pattern': .25, 'sr': .20, 'channel': .15})[0]
Mg = G.pivot_table(index='date', columns='sym', values='b')
bgraph_nodiv = Mg.reindex(C.index.union(Mg.index)).ffill().reindex(C.index).reindex(columns=C.columns)

def score_nodiv(wm, wg, wt):
    w = bmom.notna() * wm + bgraph_nodiv.notna() * wg + btech.notna() * wt
    raw = (bmom.fillna(0) * wm + bgraph_nodiv.fillna(0) * wg + btech.fillna(0) * wt) / w.replace(0, np.nan)
    z = raw.sub(raw.mean(axis=1), axis=0).div(raw.std(axis=1), axis=0)
    return (50 + 15 * z).clip(0, 100)

def sim_top(SC, N=10, cadence='weekly', hyst=True, exit_score=58, stop='none', adv_min=0, cap=None, start='2018-07-01', end='2026-11-30', exit_rank=2):
    idx = SC.index[(SC.index >= start) & (SC.index <= end)]
    sc_np, r_np, c_np, a_np, s_np, v_np = (X.reindex(idx) for X in (SC, ret, Cf, atr, sup, adv))
    held, eq, uni, trades, holds, stops = {}, [1.0], [1.0], 0, [], 0
    for i in range(1, len(idx)):
        d = idx[i]; r = r_np.loc[d]
        eq.append(eq[-1] * (1 + (r.reindex(list(held)).fillna(0).mean() if held else 0)))
        uni.append(uni[-1] * (1 + r.dropna().mean()))
        px = c_np.loc[d]
        if stop != 'none':
            for s in list(held):
                p = px.get(s)
                if p is not None and np.isfinite(p) and p <= held[s]['stop']:
                    holds.append(i - held[s]['i']); del held[s]; trades += 1; stops += 1; eq[-1] *= 1 - COST / N
        if cadence == 'weekly' and d.weekday() != 4: continue
        sc = sc_np.loc[d].dropna()
        ok = sc.index[(v_np.loc[d].reindex(sc.index).fillna(0) >= adv_min)] if adv_min else sc.index
        rank = sc.rank(ascending=False)
        if hyst: keep = {s for s in held if s in sc.index and (exit_rank is None or rank[s] <= exit_rank * N) and sc[s] >= exit_score}
        else: keep = {s for s in held if s in sc.index and rank[s] <= N and sc[s] >= 65}
        out = set(held) - keep
        for s in out: holds.append(i - held[s]['i']); del held[s]
        cand = sc[ok][sc[ok] >= 65].sort_values(ascending=False).index
        nz = pd.Series([zone.get(s) for s in held]).value_counts().to_dict(); ns = pd.Series([sector.get(s) for s in held]).value_counts().to_dict()
        new = 0
        for s in cand:
            if len(held) >= N: break
            if s in held: continue
            if cap and (nz.get(zone.get(s), 0) >= cap or ns.get(sector.get(s), 0) >= cap): continue
            c0, a0 = px.get(s), a_np.loc[d].get(s)
            if c0 is None or not np.isfinite(c0) or a0 is None or not np.isfinite(a0): continue
            if stop == 'current':
                sp = s_np.loc[d].get(s); st = (sp - a0) if (sp is not None and np.isfinite(sp) and sp < c0 * 0.995) else c0 - 2.5 * a0
                st = max(min(st, c0 - 1.5 * a0), c0 * 0.65)
            elif stop.startswith('atr'): st = c0 - float(stop[3:]) * a0
            elif stop.startswith('pct'): st = c0 * (1 - float(stop[3:]) / 100)
            else: st = -np.inf
            held[s] = {'i': i, 'stop': st}; new += 1
            nz[zone.get(s)] = nz.get(zone.get(s), 0) + 1; ns[sector.get(s)] = ns.get(sector.get(s), 0) + 1
        n = len(out) + new; trades += n
        if n: eq[-1] *= 1 - COST * n / N
    e, u = pd.Series(eq, index=idx), pd.Series(uni, index=idx)
    yrs = (idx[-1] - idx[0]).days / 365.25; ex = (e.pct_change() - u.pct_change()).dropna()
    return {'excess_ann': round(float((e.iloc[-1] / u.iloc[-1]) ** (1 / yrs) - 1), 4), 'ir': round(float(ex.mean() / ex.std() * np.sqrt(252)), 2),
            'maxdd': round(float((e / e.cummax() - 1).min()), 4), 'maxdd_uni': round(float((u / u.cummax() - 1).min()), 4),
            'trades_per_year': round(trades / yrs), 'avg_hold_days': round(float(np.mean(holds)) if holds else 0, 1), 'stops_per_year': round(stops / yrs)}

if __name__ == '__main__':
    SCc, SCn = score(.30, .10, .05), score_nodiv(.35, .025, .025)
    V_ = [('A actuel : top10 quotidien, sans hystérésis, stop actuel', SCc, dict(cadence='daily', hyst=False, stop='current')),
          ('B top10 hebdo, hystérésis, stop actuel', SCc, dict(stop='current')),
          ('C top10 hebdo, hystérésis, stop 4 ATR', SCc, dict(stop='atr4')),
          ('D top10 hebdo, hystérésis, stop -25 %', SCc, dict(stop='pct25')),
          ('E top10 hebdo, hystérésis, sans stop', SCc, dict()),
          ('F = E + liquidité ≥ 5 M€/jour', SCc, dict(adv_min=5e6)),
          ('G = F + max 3 par zone et par secteur', SCc, dict(adv_min=5e6, cap=3)),
          ('H = G + nouveaux poids, sans divergences RSI', SCn, dict(adv_min=5e6, cap=3)),
          ('I = H + stop -25 %', SCn, dict(adv_min=5e6, cap=3, stop='pct25')),
          ('J = H en top 20', SCn, dict(N=20, adv_min=5e6, cap=4))]
    if len(sys.argv) > 2 and sys.argv[2] == 'slow':
        V_ = [('K top10 hebdo, sortie seulement si score < 58, liquide', SCn, dict(adv_min=5e6, exit_rank=None)),
              ('L top20 hebdo, sortie si score < 58, liquide', SCn, dict(N=20, adv_min=5e6, exit_rank=None)),
              ('M = L + max 4 par zone et par secteur', SCn, dict(N=20, adv_min=5e6, cap=4, exit_rank=None)),
              ('N = M + stop -30 %', SCn, dict(N=20, adv_min=5e6, cap=4, exit_rank=None, stop='pct30')),
              ('O top20 hebdo, sortie si score < 58, liquide, poids actuels', SCc, dict(N=20, adv_min=5e6, cap=4, exit_rank=None)),
              ('P top30 hebdo, sortie si score < 58, liquide', SCn, dict(N=30, adv_min=5e6, cap=5, exit_rank=None))]
    out = {}
    for name, SC, kw in V_:
        res = {p: sim_top(SC, **kw, start=a, end=b) for p, (a, b) in {'2018-2021': ('2018-07-01', '2021-12-31'), '2022-2026': ('2022-01-01', '2026-11-30')}.items()}
        out[name] = res; a, b = res['2018-2021'], res['2022-2026']
        print(f"{name:48s} | 18-21 {a['excess_ann']*100:+5.1f}%/an IR {a['ir']:+.2f} DD {a['maxdd']*100:5.1f}% (univ {a['maxdd_uni']*100:5.1f}) tr/an {a['trades_per_year']:4d} durée {a['avg_hold_days']:5.1f}j"
              f" | 22-26 {b['excess_ann']*100:+5.1f}%/an IR {b['ir']:+.2f} DD {b['maxdd']*100:5.1f}% (univ {b['maxdd_uni']*100:5.1f}) tr/an {b['trades_per_year']:4d} durée {b['avg_hold_days']:5.1f}j", flush=True)
    json.dump(out, open(f'{R}/topn{"_" + "_".join(sys.argv[1:]) if len(sys.argv) > 1 else ""}.json', 'w'), indent=1)
    print('TERMINÉ')
