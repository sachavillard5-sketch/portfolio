"""Régime macro — étape 1 du top-down (Reilly & Brown : économie → secteurs → sociétés).
Signaux de marché (Yahoo Finance) + séries officielles (FRED). Le même calcul sert :
  - au régime du jour (compute), utilisé par le rating (bloc macro) et affiché sur le site ;
  - à l'historique mensuel depuis 2003 (history), avec les délais de publication réels de chaque série,
    pour mesurer quels secteurs ont surperformé dans chaque phase (backtest -> table secteur × phase)."""
import json, os, datetime as dt
import numpy as np, pandas as pd, yfinance as yf
import macro_fred as MF

PHASES = ['Expansion (growth up, inflation easing)', 'Late expansion / overheating',
          'Slowdown with inflation pressure (stagflation risk)', 'Slowdown / disinflation']
SECTORS = ['Technology', 'Financial Services', 'Energy', 'Healthcare', 'Industrials', 'Consumer Cyclical',
           'Consumer Defensive', 'Utilities', 'Basic Materials', 'Real Estate', 'Communication Services']
SECT_ETF = {'Technology': 'XLK', 'Financial Services': 'XLF', 'Energy': 'XLE', 'Healthcare': 'XLV', 'Industrials': 'XLI',
            'Consumer Cyclical': 'XLY', 'Consumer Defensive': 'XLP', 'Utilities': 'XLU', 'Basic Materials': 'XLB',
            'Real Estate': 'XLRE', 'Communication Services': 'XLC'}
BREADTH_ETF = ['XLK', 'XLF', 'XLE', 'XLV', 'XLI', 'XLY', 'XLP', 'XLU', 'XLB']  # secteurs SPDR d'origine (historique depuis 1998)
# Rotation sectorielle théorique (horloge d'investissement) : +1 favorisé, 0 neutre, -1 défavorisé
THEORY = {
    PHASES[0]: {'Technology': 1, 'Consumer Cyclical': 1, 'Communication Services': 1, 'Industrials': 1, 'Financial Services': 0, 'Real Estate': 0,
                'Basic Materials': 0, 'Healthcare': 0, 'Energy': -1, 'Utilities': -1, 'Consumer Defensive': -1},
    PHASES[1]: {'Energy': 1, 'Basic Materials': 1, 'Industrials': 1, 'Financial Services': 1, 'Technology': 0, 'Consumer Cyclical': 0,
                'Communication Services': 0, 'Healthcare': 0, 'Real Estate': -1, 'Utilities': -1, 'Consumer Defensive': -1},
    PHASES[2]: {'Energy': 1, 'Utilities': 1, 'Consumer Defensive': 1, 'Healthcare': 1, 'Basic Materials': 0, 'Communication Services': 0,
                'Financial Services': -1, 'Industrials': -1, 'Technology': -1, 'Consumer Cyclical': -1, 'Real Estate': -1},
    PHASES[3]: {'Healthcare': 1, 'Consumer Defensive': 1, 'Utilities': 1, 'Real Estate': 1, 'Technology': 0, 'Communication Services': 0,
                'Financial Services': 0, 'Consumer Cyclical': 0, 'Industrials': -1, 'Basic Materials': -1, 'Energy': -1}}
MKT = ['^TNX', '^IRX', 'HG=F', 'GC=F', 'BZ=F', 'CL=F', '^VIX', 'DX-Y.NYB', '^GSPC'] + BREADTH_ETF
FRED_IDS = ['INDPRO', 'ICSA', 'UNRATE', 'PCEPILFE', 'T5YIE', 'BAA10Y']
# délai de publication (jours après la date de l'observation) — utilisé pour l'historique (aucune information future)
PUB_LAG = {'INDPRO': 45, 'ICSA': 5, 'UNRATE': 37, 'PCEPILFE': 60, 'T5YIE': 1, 'BAA10Y': 1}

def sgn(x, dead=0.0):
    return 0 if x is None or not np.isfinite(x) or abs(x) <= dead else (1 if x > 0 else -1)

def _upto(s, t, lag=0):
    return s[s.index <= t - pd.Timedelta(days=lag)]

def _chg(s, days):  # variation en niveau sur une période calendaire
    if len(s) < 2: return np.nan
    p = s[s.index <= s.index[-1] - pd.Timedelta(days=days)]
    return float(s.iloc[-1] - p.iloc[-1]) if len(p) else np.nan

def _ret(s, days):
    if len(s) < 2: return np.nan
    p = s[s.index <= s.index[-1] - pd.Timedelta(days=days)]
    return float(s.iloc[-1] / p.iloc[-1] - 1) if len(p) and p.iloc[-1] else np.nan

def _yoy(s, months=12):
    if len(s) < 2: return np.nan
    t = s.index[-1] - pd.DateOffset(months=months); p = s[s.index <= t]
    return float(s.iloc[-1] / p.iloc[-1] - 1) if len(p) and (t - p.index[-1]).days <= 10 else np.nan

def _ann(s, months):
    t = s.index[-1] - pd.DateOffset(months=months); p = s[s.index <= t]
    return float((s.iloc[-1] / p.iloc[-1]) ** (12 / months) - 1) if len(p) and (t - p.index[-1]).days <= 10 else np.nan

def signals_at(t, M, F, live=False):
    """Signaux de croissance (7) et d'inflation (4) à la date t. M : séries de marché quotidiennes ; F : séries FRED.
    En historique (live=False), chaque série FRED n'est utilisée qu'après son délai de publication."""
    m = {k: _upto(v.dropna(), t) for k, v in M.items()}
    f = {k: _upto(v.dropna(), t, 0 if live else PUB_LAG[k]) for k, v in F.items()}
    out = {}
    hg, gc = m.get('HG=F'), m.get('GC=F')
    if hg is not None and gc is not None and len(hg) > 70 and len(gc) > 70:
        r = (hg / gc.reindex(hg.index).ffill()).dropna(); out['g_cuau'] = (_ret(r, 91), sgn(_ret(r, 91)))
    br = [float(m[e].iloc[-1] > m[e].iloc[-200:].mean()) for e in BREADTH_ETF if e in m and len(m[e]) >= 200]
    if br: v = float(np.mean(br)); out['g_breadth'] = (v, sgn(v - 0.5, 0.01))
    if '^TNX' in m and '^IRX' in m and len(m['^TNX']) > 70:
        c = (m['^TNX'] - m['^IRX'].reindex(m['^TNX'].index).ffill()).dropna(); v = _chg(c, 91); out['g_curve'] = (v, sgn(v, 0.05))
    if 'BAA10Y' in f and len(f['BAA10Y']) > 70:
        v = _chg(f['BAA10Y'], 91); out['g_credit'] = (v, -sgn(v, 0.05))
    if 'INDPRO' in f and len(f['INDPRO']) > 13:
        v = _yoy(f['INDPRO']); out['g_indpro'] = (v, sgn(v, 0.005))
    if 'ICSA' in f and len(f['ICSA']) > 60:
        s4 = f['ICSA'].rolling(4).mean().dropna(); p = s4[s4.index <= s4.index[-1] - pd.Timedelta(days=364)]
        v = float(s4.iloc[-1] / p.iloc[-1] - 1) if len(p) else np.nan; out['g_claims'] = (v, -sgn(v, 0.03))
    if 'UNRATE' in f and len(f['UNRATE']) > 4:
        v = _chg(f['UNRATE'], 92); out['g_unrate'] = (v, -sgn(v, 0.1))
    oil = m.get('BZ=F') if m.get('BZ=F') is not None and len(m['BZ=F']) > 70 else m.get('CL=F')
    if oil is not None and len(oil) > 70:
        v = _ret(oil[oil > 0], 91); out['i_oil'] = (v, sgn(v, 0.02))
    if '^TNX' in m and len(m['^TNX']) > 70:
        v = _chg(m['^TNX'], 91); out['i_rates'] = (v, sgn(v, 0.05))
    if 'PCEPILFE' in f and len(f['PCEPILFE']) > 13:
        v = _ann(f['PCEPILFE'], 6) - _yoy(f['PCEPILFE']); out['i_pce'] = (v, sgn(v, 0.001))
    if 'T5YIE' in f and len(f['T5YIE']) > 70:
        v = _chg(f['T5YIE'], 91); out['i_bei'] = (v, sgn(v, 0.05))
    return out

def phase_of(sig):
    g = sum(s for k, (v, s) in sig.items() if k.startswith('g_')); i = sum(s for k, (v, s) in sig.items() if k.startswith('i_'))
    if g >= 1 and i >= 1: p = PHASES[1]
    elif g >= 1: p = PHASES[0]
    elif i >= 1: p = PHASES[2]
    else: p = PHASES[3]
    return p, int(g), int(i)

def load_inputs(start='2001-01-01'):
    px = yf.download(MKT, start=start, auto_adjust=True, progress=False)['Close']
    px.index = pd.to_datetime(px.index).tz_localize(None)
    M = {c: px[c].dropna() for c in px.columns}
    F = {k: MF.get(k) for k in FRED_IDS}
    return M, {k: v for k, v in F.items() if v is not None}

def history(start='2003-06-30'):
    """Phase de fin de mois, sans information future (délais de publication FRED appliqués ; séries FRED révisées = limite connue)."""
    M, F = load_inputs()
    ends = pd.date_range(start, pd.Timestamp.today().normalize() - pd.offsets.MonthEnd(1), freq='ME')
    rows = []
    for t in ends:
        sig = signals_at(t, M, F)
        p, g, i = phase_of(sig)
        rows.append({'date': t, 'phase': p, 'growth': g, 'inflation': i, 'n_signals': len(sig), **{k: s for k, (v, s) in sig.items()}})
    return pd.DataFrame(rows).set_index('date'), M

TABLE_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'sector_phase.json')

def sector_table():
    """Score 0-100 de chaque secteur dans chaque phase (backtest 2003-… + théorie), produit par bt_macro.py."""
    if os.path.exists(TABLE_PATH):
        return json.load(open(TABLE_PATH))['scores']
    return {p: {s: 50 + 30 * v for s, v in d.items()} for p, d in THEORY.items()}

def compute(universe_diffusion=None):
    """Régime du jour : phase, signaux, jauge de risque, indicateurs affichés, secteurs favorisés (table secteur × phase)."""
    M, F = load_inputs(start=str(dt.date.today() - dt.timedelta(days=500)))
    t = pd.Timestamp(dt.date.today())
    sig = signals_at(t, M, F, live=True)
    phase, g, i = phase_of(sig)
    # indicateurs FRED affichés (séries contrôlées : fraîcheur et plausibilité)
    fred_ind, fred_checks, fred_risk = [], [], 0
    try:
        FS, fred_checks = MF.fetch(); fred_ind, _, _, fred_risk = MF.indicators(FS)
        fred_ind = [x for x in fred_ind if not x['name'].startswith(('Industrial production', 'Initial jobless'))]  # déjà dans les signaux
    except Exception as e:
        fred_checks = [{'test': 'FRED', 'ok': False, 'detail': str(e)[:100]}]
    vix = float(M['^VIX'].iloc[-1]) if '^VIX' in M else np.nan
    gv = lambda k: sig.get(k, (np.nan, 0))
    risk = 50 + 10 * gv('g_credit')[1] + 10 * gv('g_breadth')[1] + (10 if vix < 16 else (-15 if vix > 25 else 0)) + 5 * gv('g_cuau')[1] + fred_risk
    tab = sector_table()[phase]
    favored = [s for s, v in sorted(tab.items(), key=lambda x: -x[1])[:4]]
    usd = _ret(M['DX-Y.NYB'], 91) if 'DX-Y.NYB' in M else np.nan
    names = {'g_cuau': ('Copper / gold ratio (3M)', '%', 'Growth'), 'g_breadth': ('Sector breadth: share of US sectors above 200-day MA', 'share', 'Growth'),
             'g_curve': ('Yield curve 10Y − 3M, change over 3M', 'pts', 'Growth'), 'g_credit': ('Corporate spread (Baa − 10Y), change over 3M', 'pts', 'Growth'),
             'g_indpro': ('Industrial production (YoY)', '%', 'Growth'), 'g_claims': ('Initial jobless claims, 4-week avg (YoY)', '%', 'Growth'),
             'g_unrate': ('Unemployment rate, change over 3M', 'pts', 'Growth'), 'i_oil': ('Brent (3M)', '%', 'Inflation'),
             'i_rates': ('US 10Y yield, change over 3M', 'pts', 'Inflation'), 'i_pce': ('Core PCE: 6M annualised minus YoY', 'pts_pct', 'Inflation'),
             'i_bei': ('5-year breakeven inflation, change over 3M', 'pts', 'Inflation')}
    ind = []
    for k, (v, s) in sig.items():
        n, u, ty = names[k]
        ind.append({'name': n, 'value': v, 'unit': u, 'type': ty + ' signal', 'signal': s})
    extra = [{'name': 'VIX', 'value': vix, 'unit': '', 'type': 'Risk · market'},
             {'name': 'US dollar index (3M)', 'value': usd, 'unit': '%', 'type': 'Selected · market'}]
    if universe_diffusion is not None:
        extra.append({'name': 'Diffusion: share of our universe above 200-day MA', 'value': float(universe_diffusion), 'unit': 'share', 'type': 'Breadth · market'})
    note = (f'Phase = majority of 7 growth signals (sum {g:+d}) × 4 inflation signals (sum {i:+d}); each signal is +1, 0 or −1. '
            'Market data: Yahoo Finance (daily). Official series: FRED (monthly series are published with a lag of about one month). '
            'Sector preferences per phase are measured on US sector ETFs since 2003 (see backtest) and blended with the investment-clock theory.')
    ev = json.load(open(TABLE_PATH)).get('evidence') if os.path.exists(TABLE_PATH) else None
    return {'phase': phase, 'risk_gauge': float(np.clip(risk, 0, 100)), 'favored_sectors': favored, 'sector_scores': tab, 'evidence': ev,
            'signals': {'growth': g, 'inflation': i}, 'signal_detail': {k: s for k, (v, s) in sig.items()},
            'indicators': ind + extra + fred_ind, 'checks': fred_checks, 'note': note,
            'dirs': {'rate': int(np.sign(i)) if abs(i) >= 2 else int(sgn(gv('i_rates')[0])), 'oil': int(gv('i_oil')[1]), 'usd': int(sgn(usd, 0.01)),
                     'mkt': 1 if risk >= 60 else (-1 if risk <= 40 else 0)}}
