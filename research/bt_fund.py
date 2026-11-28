"""Banc de test — étape 6 : blocs fondamentaux (ratios, valeur intrinsèque) recalculés avec les fonctions de production (rating.py) sur
les comptes SEC point-in-time des sociétés américaines, combinés aux blocs de prix ; pouvoir prédictif et portefeuille top N.
Simplifications assumées (comme le backtest d'origine) : pas de consensus des analystes (pas d'historique gratuit), pas de sentiment ni de
macro ; bêta = 1 ; DCF simplifié identique à la production (croissance = moyenne TCAM 3 ans / 1 an du CA, bornée, actualisation au taux
long + 5 %). Rendements en dollars (toutes les sociétés sont américaines), comparés à la moyenne de l'échantillon.
Usage : python3 bt_fund.py -> ../data/research/fund.json"""
import os, sys, json, io, numpy as np, pandas as pd, requests, warnings
warnings.filterwarnings('ignore')
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'pipeline'))
from rating import block_ratios, block_value, block_momentum, block_graph, row_wavg, pct_rank, FIN_SECTORS
R = '../data/research'

def fred(series):
    p = f'{R}/fred_{series}.pkl'
    if os.path.exists(p): return pd.read_pickle(p)
    t = requests.get(f'https://fred.stlouisfed.org/graph/fredgraph.csv?id={series}', timeout=60).text
    s = pd.read_csv(io.StringIO(t), index_col=0, parse_dates=True).iloc[:, 0]
    s = pd.to_numeric(s, errors='coerce').dropna() / 100; s.to_pickle(p); return s

def build():
    F = pd.read_pickle(f'{R}/sec_panel.pkl')
    CS = pd.read_pickle(f'{R}/us_close_splits.pkl'); PA = pd.read_pickle(f'{R}/prices_us.pkl')
    M = sorted(F.date.unique())
    close = pd.DataFrame(CS['close']); close.index = pd.to_datetime(close.index).tz_localize(None)
    adj = pd.DataFrame({s: d.Close for s, d in PA.items()})
    me = lambda X: X.reindex(X.index.union(pd.DatetimeIndex(M))).ffill(limit=7).reindex(pd.DatetimeIndex(M))
    cm, am = me(close), me(adj)
    F['price'] = [cm.at[d, s] if s in cm else np.nan for s, d in zip(F.sym, F.date)]
    F['adj'] = [am.at[d, s] if s in am else np.nan for s, d in zip(F.sym, F.date)]
    # nombre d'actions ramené sur la base actuelle : x divisions postérieures à la date du nombre d'actions
    def fac(s, sd):
        sp = CS['splits'].get(s)
        if sd is None or sp is None or not len(sp): return 1.0
        sp.index = pd.to_datetime(sp.index).tz_localize(None)
        return float(sp[sp.index > pd.Timestamp(sd)].prod())
    F['shares_now'] = F.shares * [fac(s, sd) for s, sd in zip(F.sym, F.shares_end)]
    F['mcap'] = F.price * F.shares_now
    # contrôle : écarts de capitalisation aberrants (> x5 d'un mois à l'autre) neutralisés
    F = F.sort_values(['sym', 'date'])
    jump = (F.groupby('sym').mcap.pct_change().abs() > 4)
    F.loc[jump, 'mcap'] = np.nan
    F = F[F.mcap > 3e8]   # même seuil que la base du site (300 M$)
    f = F
    ebitda = f.opi_ttm + f.da_ttm.fillna(0); fcf = f.ocf_ttm - f.capex_ttm
    d = pd.DataFrame({'sym': f.sym, 'date': f.date, 'sector': f.sector, 'region_name': 'North America', 'price': f.price, 'adj': f.adj,
                      'mcap_fin': f.mcap, 'total_debt': f.debt, 'total_cash': f.cash, 'ebitda': ebitda, 'net_income': f.ni_ttm, 'revenue': f.rev_ttm})
    d['pe'] = (f.mcap / f.ni_ttm).where(f.ni_ttm > 0); d['fpe'] = np.nan; d['peg'] = np.nan
    d['pb'] = (f.mcap / f.equity).where(f.equity > 0); d['ps'] = (f.mcap / f.rev_ttm).where(f.rev_ttm > 0)
    d['ev_ebitda'] = ((f.mcap + f.debt.fillna(0) - f.cash.fillna(0)) / ebitda).where(ebitda > 0)
    d['fcf_yield'] = fcf / f.mcap; d['earn_yield'] = f.ni_ttm / f.mcap
    d['gross_m'] = f.gp_ttm / f.rev_ttm; d['op_m'] = f.opi_ttm / f.rev_ttm; d['net_m'] = f.ni_ttm / f.rev_ttm
    d['roe'] = (f.ni_ttm / f.equity).where(f.equity > 0); d['roa'] = f.ni_ttm / f.assets
    d['rev_g'] = (f.rev_ttm / f.rev_ttm_1y - 1).where(f.rev_ttm_1y > 0); d['eps_g'] = (f.ni_ttm / f.ni_ttm_1y - 1).where(f.ni_ttm_1y > 0)
    d['eps_qg'] = (f.ni_q / f.ni_q_1y - 1).where(f.ni_q_1y > 0)
    d['fcf_ni'] = (fcf / f.ni_ttm).where(f.ni_ttm > 0); d['ocf_ni'] = (f.ocf_ttm / f.ni_ttm).where(f.ni_ttm > 0)
    d['de'] = (f.debt / f.equity).where(f.equity > 0); d['nd_ebitda'] = ((f.debt.fillna(0) - f.cash.fillna(0)) / ebitda).where(ebitda > 0)
    d['current'] = f.ca / f.cl; d['quick'] = (f.ca - f.inv.fillna(0)) / f.cl
    d['div_yield'] = (f.div_ttm.abs() / f.mcap).fillna(0)
    d['rev_cagr3'] = ((f.rev_ttm / f.rev_ttm_3y) ** (1 / 3) - 1).where(f.rev_ttm_3y > 0)
    # bornes de plausibilité de la production (build.py) : valeur neutralisée
    for c, test in [('pe', lambda x: x > 1000), ('ev_ebitda', lambda x: x > 200), ('ps', lambda x: x > 100), ('gross_m', lambda x: x.abs() > 1),
                    ('net_m', lambda x: x.abs() > 5), ('fcf_yield', lambda x: x.abs() > 1), ('de', lambda x: x > 50)]:
        d.loc[test(d[c]).fillna(False), c] = np.nan
    # DCF de production (scoring.dcf_value), vectorisé : bêta = 1 -> taux = taux long + 5 %, borné 8-14 %
    rl = fred('DGS10'); rs = fred('DTB3')
    d['rf_long'] = d.date.map(lambda x: rl.asof(x)); d['rf'] = d.date.map(lambda x: rs.asof(x))
    g0 = pd.concat([d.rev_cagr3, d.rev_g], axis=1).mean(axis=1).fillna(0.05).clip(-0.05, 0.30)
    k = (d.rf_long + 0.05).clip(0.08, 0.14); gT = 0.025
    pv = 0; fc = fcf.reindex(d.index).where(fcf > 0)
    for y in range(1, 11):
        g = g0 + (gT - g0) * (y - 1) / 9; fc = fc * (1 + g); pv = pv + fc / (1 + k) ** y
    tv = fc * (1 + gT) / (k - gT) / (1 + k) ** 10
    eq = pv + tv - d.total_debt.fillna(0) + d.total_cash.fillna(0)
    d['fv_dcf'] = (eq / (d.mcap_fin / d.price)).where((eq > 0) & ~d.sector.isin(FIN_SECTORS))
    d['target_mean'] = np.nan; d['n_analysts'] = 0; d['beta'] = np.nan
    d['eligible'] = True
    return d

def blocks(d):
    out = []
    PN = pd.read_pickle(f"{R}/{os.environ.get('US_PANEL', 'panel_us.pkl')}")
    d = d.merge(PN, on=['sym', 'date'], how='left', suffixes=('', '_p'))
    for dt, g in d.groupby('date'):
        g = g.copy()
        g['b_ratios'], cov, fam = block_ratios(g)
        for c in fam: g['f_' + c] = fam[c]
        g['b_value'] = block_value(g, float(g.rf.iloc[0]))[0]
        g['b_momentum'], _ = block_momentum(g)
        g['b_graph'], _ = block_graph(g)
        g['b_graph_nodiv'] = row_wavg(pd.DataFrame({'mtf': g.g_mtf, 'pat': g.g_pattern, 'sr': g.g_sr, 'chan': g.g_channel}), {'mtf': .30, 'pat': .25, 'sr': .20, 'chan': .15})[0]
        g['b_tech'] = g.tech_score
        # ratios sans les familles solvabilité / liquidité (qui deviennent des filtres)
        F2 = fam.drop(columns=[c for c in ['solvency', 'liquidity'] if c in fam])
        W2 = {'growth': .20, 'profitability': .20, 'valuation': .15, 'cash': .15, 'shareholder': .075}
        g['b_ratios_v2'] = row_wavg(F2, {k: W2[k] for k in F2})[0]
        out.append(g)
    d = pd.concat(out).sort_values(['sym', 'date'])
    d['fwd1'] = d.groupby('sym').adj.shift(-1) / d.adj - 1
    gap = (d.groupby('sym').date.shift(-1) - d.date).dt.days; d.loc[gap > 40, 'fwd1'] = np.nan
    return d

def composite(d, w, name):
    sc = []
    for dt, g in d.groupby('date'):
        raw, cov = row_wavg(g[list(w)], w); z = (raw - raw.mean()) / raw.std(); sc.append((50 + 15 * z).clip(0, 100))
    d[name] = pd.concat(sc)
    return d

def ic(d, col, lo=None, hi=None):
    X = d if lo is None else d[(d.date >= lo) & (d.date <= hi)]
    ics, sp, top = [], [], []
    for dt, g in X.groupby('date'):
        g = g[[col, 'fwd1']].dropna()
        if len(g) < 200: continue
        ex = g.fwd1 - g.fwd1.mean(); ics.append(g[col].rank().corr(ex.rank()))
        q = pd.qcut(g[col].rank(method='first'), 5, labels=False); sp.append(ex[q == 4].mean() - ex[q == 0].mean()); top.append(ex[q == 4].mean())
    a = np.array(ics); n = len(a)
    return {'ic': round(float(a.mean()), 4), 'ic_t': round(float(a.mean() / a.std() * np.sqrt(n)), 2), 'q5_q1': round(float(np.mean(sp)), 4),
            'top20': round(float(np.mean(top)), 4), 'top20_t': round(float(np.mean(top) / np.std(top) * np.sqrt(n)), 2), 'months': n}

def topn(d, col, N=10, cost=0.003, hyst=2, lo='2014-01-01', hi='2026-10-31'):
    """Portefeuille top N mensuel : on entre dans le top N (score >= 65), on reste tant qu'on est dans le top hyst*N ; frais par transaction."""
    X = d[(d.date >= lo) & (d.date <= hi)]; held = set(); eq = [1.0]; un = [1.0]; tr = 0
    dates = sorted(X.date.unique())
    for dt in dates[:-1]:
        g = X[X.date == dt].dropna(subset=[col, 'fwd1']).set_index('sym')
        rk = g[col].rank(ascending=False)
        keep = {s for s in held if s in rk.index and rk[s] <= hyst * N}
        new = [s for s in g[g[col] >= 65].sort_values(col, ascending=False).index if s not in keep][:max(0, N - len(keep))]
        n_tr = len(held - keep) + len(new); tr += n_tr; held = keep | set(new)
        r = g.fwd1.reindex(list(held)).fillna(0).mean() if held else 0
        eq.append(eq[-1] * (1 + r - cost * n_tr / N)); un.append(un[-1] * (1 + g.fwd1.mean()))
    e, u = np.array(eq), np.array(un); yrs = len(dates) / 12
    ex = np.diff(e) / e[:-1] - np.diff(u) / u[:-1]
    dd = float((e / np.maximum.accumulate(e) - 1).min())
    return {'excess_ann': round(float((e[-1] / u[-1]) ** (1 / yrs) - 1), 4), 'ir': round(float(ex.mean() / ex.std() * np.sqrt(12)), 2),
            'maxdd': round(dd, 4), 'trades_per_year': round(tr / yrs)}

if __name__ == '__main__':
    p = f"{R}/fund_blocks_{os.environ.get('US_PANEL', 'panel_us.pkl')}"
    if os.path.exists(p) and 'rebuild' not in sys.argv: d = pd.read_pickle(p)
    else:
        d = blocks(build()); d.to_pickle(p)
    print('lignes', len(d), 'sociétés', d.sym.nunique(), 'mois', d.date.nunique(), flush=True)
    SETS = {'s_current': {'b_ratios': .20, 'b_momentum': .30, 'b_graph': .10, 'b_value': .15, 'b_tech': .05},
            's_candidate': {'b_ratios_v2': .15, 'b_momentum': .35, 'b_graph_nodiv': .025, 'b_value': .20, 'b_tech': .025},
            's_value_heavy': {'b_ratios_v2': .15, 'b_momentum': .30, 'b_graph_nodiv': .025, 'b_value': .30, 'b_tech': .025},
            's_mom_value': {'b_momentum': .50, 'b_value': .50},
            's_momentum_only': {'b_momentum': 1.0}}
    for k, w in SETS.items(): d = composite(d, w, k)
    halves = {'2014-2019': ('2014-01-01', '2019-12-31'), '2020-2026': ('2020-01-01', '2026-12-31')}
    res = {}
    cols = ['b_ratios', 'b_ratios_v2', 'f_valuation', 'f_profitability', 'f_growth', 'f_cash', 'f_solvency', 'f_liquidity', 'f_shareholder',
            'b_value', 'b_momentum', 'b_graph', 'b_graph_nodiv', 'b_tech'] + list(SETS)
    for c in cols:
        res[c] = {'all': ic(d, c), **{h: ic(d, c, a, b) for h, (a, b) in halves.items()}}
        a = res[c]
        print(f"{c:18s} IC {a['all']['ic']:+.4f} (t {a['all']['ic_t']:+.2f}) top20 {a['all']['top20']*100:+.2f}%/m (t {a['all']['top20_t']:+.2f}) | 2014-19 IC {a['2014-2019']['ic']:+.4f} | 2020-26 IC {a['2020-2026']['ic']:+.4f}", flush=True)
    print('\nTop 10 / top 20 mensuels, frais 0,3 %, on reste tant qu\'on est dans le top 2N :')
    for k in SETS:
        for N in (10, 20):
            r = {h: topn(d, k, N=N, lo=a, hi=b) for h, (a, b) in halves.items()}; res[f'{k}_top{N}'] = r
            print(f"{k:16s} top{N:2d} | 2014-19 {r['2014-2019']['excess_ann']*100:+5.1f}%/an IR {r['2014-2019']['ir']:+.2f} DD {r['2014-2019']['maxdd']*100:5.1f}% | 2020-26 {r['2020-2026']['excess_ann']*100:+5.1f}%/an IR {r['2020-2026']['ir']:+.2f} DD {r['2020-2026']['maxdd']*100:5.1f}%", flush=True)
    json.dump(res, open(f"{R}/fund_{os.environ.get('US_PANEL', 'panel_us.pkl').replace('.pkl', '')}.json", 'w'), indent=1); print('TERMINÉ')
