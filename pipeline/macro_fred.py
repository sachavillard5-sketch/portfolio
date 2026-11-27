"""Séries macro officielles (FRED, Réserve fédérale de St. Louis) pour l'étape 1 du top-down (régime macro).
Téléchargement sans clé (fredgraph.csv), contrôles de fraîcheur et de plausibilité : une série douteuse est écartée, jamais affichée."""
import requests, io, time, json, datetime as dt
import pandas as pd, numpy as np

URL = 'https://fred.stlouisfed.org/graph/fredgraph.csv?id={}'
# id : (libellé, fréquence, bornes plausibles du niveau)
SERIES = {
    'UNRATE': ('Unemployment rate', 'M', (2, 15)),
    'SAHMREALTIME': ('Sahm rule recession indicator', 'M', (-1, 5)),
    'ICSA': ('Initial jobless claims', 'W', (100e3, 2e6)),
    'INDPRO': ('Industrial production', 'M', (50, 200)),
    'CPIAUCSL': ('CPI', 'M', (100, 500)),
    'PCEPILFE': ('Core PCE price index', 'M', (50, 300)),
    'T5YIE': ('5-year breakeven inflation', 'D', (-1, 6)),
    'BAMLH0A0HYM2': ('High-yield credit spread (OAS)', 'D', (1, 25)),
    'NFCI': ('Chicago Fed financial conditions (NFCI)', 'W', (-2, 6)),
    'T10Y2Y': ('Yield curve 10Y − 2Y', 'D', (-4, 5)),
    'DFF': ('Fed funds effective rate', 'D', (0, 15)),
    'M2SL': ('M2 money supply', 'M', (1e3, 1e5)),
}
MAX_AGE = {'D': 10, 'W': 21, 'M': 80}  # jours depuis la dernière observation (les séries mensuelles sortent avec ~1 mois de décalage)

def get(sid, tries=3):
    for a in range(tries):
        try:
            r = requests.get(URL.format(sid), timeout=60)
            r.raise_for_status()
            d = pd.read_csv(io.StringIO(r.text))
            d.columns = ['date', 'v']
            d['date'] = pd.to_datetime(d['date']); d['v'] = pd.to_numeric(d['v'], errors='coerce')
            return d.dropna().set_index('date')['v']
        except Exception:
            time.sleep(5 * (a + 1))
    return None

def fetch():
    """Retourne (séries valides, contrôles)."""
    S, checks = {}, []
    today = pd.Timestamp(dt.date.today())
    for sid, (name, f, (lo, hi)) in SERIES.items():
        s = get(sid)
        if s is None or len(s) < 30:
            checks.append({'test': f'FRED {sid}', 'ok': False, 'detail': 'téléchargement impossible'}); continue
        age = (today - s.index[-1]).days; last = float(s.iloc[-1])
        ok = age <= MAX_AGE[f] and lo <= last <= hi
        checks.append({'test': f'FRED {sid} ({name})', 'ok': bool(ok), 'detail': f'{last:g} au {s.index[-1].date()} ({age} j)'})
        if ok: S[sid] = s
    return S, checks

def at(s, months=0, days=0):
    """Dernière valeur publiée à la date (dernière observation − délai calendaire). Les mois manquants
    (ex. octobre 2025, shutdown fédéral) ne décalent jamais la comparaison."""
    t = s.index[-1] - pd.DateOffset(months=months, days=days)
    past = s[s.index <= t]
    if not len(past) or (t - past.index[-1]).days > 10: return np.nan  # pas d'observation à cette date
    return float(past.iloc[-1])

def yoy(s, n=None):  # variation sur 12 mois calendaires
    p = at(s, months=12) if n != 52 else at(s, days=364)
    return float(s.iloc[-1] / p - 1) if np.isfinite(p) else np.nan

def ann(s, k, n=12):  # variation annualisée sur k mois calendaires
    p = at(s, months=k)
    return float((s.iloc[-1] / p) ** (12 / k) - 1) if np.isfinite(p) else np.nan

def chg(s, days):  # variation en points sur une période calendaire
    past = s[s.index <= s.index[-1] - pd.Timedelta(days=days)]
    return float(s.iloc[-1] - past.iloc[-1]) if len(past) else np.nan

def sgn(x, dead=0.0):
    return 0 if not np.isfinite(x) or abs(x) <= dead else (1 if x > 0 else -1)

def indicators(S):
    """Indicateurs, signaux de croissance / d'inflation et ajustement de la jauge de risque."""
    ind, g, inf, risk = [], [], [], 0
    dd = lambda sid: {'date': str(S[sid].index[-1].date()), 'freq': SERIES[sid][1]}
    if 'INDPRO' in S:
        v = yoy(S['INDPRO'], 12); ind.append({'name': 'Industrial production (YoY)', 'value': v, 'unit': '%', 'type': 'Growth · FRED', **dd('INDPRO')}); g.append(sgn(v, 0.005))
    if 'ICSA' in S:
        s = S['ICSA'].rolling(4).mean().dropna(); v = yoy(s, 52)
        ind.append({'name': 'Initial jobless claims, 4-week avg', 'value': float(s.iloc[-1]) / 1e3, 'unit': 'k', 'type': 'Growth · FRED', **dd('ICSA'), 'extra': f'{v*100:+.1f}% YoY'})
        g.append(-sgn(v, 0.03))
    if 'UNRATE' in S:
        c = chg(S['UNRATE'], 92); ind.append({'name': 'Unemployment rate', 'value': float(S['UNRATE'].iloc[-1]), 'unit': 'lvl', 'type': 'Growth · FRED', **dd('UNRATE'), 'extra': f'{c:+.1f} pt over 3M'})
        g.append(-sgn(c, 0.1))
    if 'SAHMREALTIME' in S:
        v = float(S['SAHMREALTIME'].iloc[-1]); ind.append({'name': 'Sahm rule (≥ 0.50 = recession signal)', 'value': v, 'unit': 'num', 'type': 'Growth · FRED', **dd('SAHMREALTIME')})
        if v >= 0.5: risk -= 15
    if 'BAMLH0A0HYM2' in S:
        s = S['BAMLH0A0HYM2']; c = chg(s, 92); v = float(s.iloc[-1])
        ind.append({'name': 'High-yield credit spread (OAS)', 'value': v, 'unit': 'lvl', 'type': 'Financial · FRED', **dd('BAMLH0A0HYM2'), 'extra': f'{c:+.2f} pt over 3M'})
        g.append(-sgn(c, 0.15)); risk += 5 if v < 3.5 else (-10 if v > 5 else 0)
    if 'NFCI' in S:
        v = float(S['NFCI'].iloc[-1]); ind.append({'name': 'Financial conditions (NFCI, < 0 = loose)', 'value': v, 'unit': 'num', 'type': 'Financial · FRED', **dd('NFCI')})
        risk += 5 if v < -0.3 else (-5 if v > 0 else 0)
    if 'T10Y2Y' in S:
        ind.append({'name': 'Yield curve 10Y − 2Y', 'value': float(S['T10Y2Y'].iloc[-1]), 'unit': 'pts', 'type': 'Financial · FRED', **dd('T10Y2Y')})
    if 'DFF' in S:
        ind.append({'name': 'Fed funds effective rate', 'value': float(S['DFF'].iloc[-1]), 'unit': 'lvl', 'type': 'Policy · FRED', **dd('DFF')})
    if 'CPIAUCSL' in S:
        s = S['CPIAUCSL']; v = yoy(s, 12); a3 = ann(s, 3, 12)
        ind.append({'name': 'CPI inflation (YoY)', 'value': v, 'unit': '%', 'type': 'Inflation · FRED', **dd('CPIAUCSL'), 'extra': f'{a3*100:.1f}% annualised over 3M'})
    if 'PCEPILFE' in S:
        s = S['PCEPILFE']; v = yoy(s, 12); a6 = ann(s, 6, 12)
        ind.append({'name': 'Core PCE inflation (YoY, Fed target 2%)', 'value': v, 'unit': '%', 'type': 'Inflation · FRED', **dd('PCEPILFE'), 'extra': f'{a6*100:.1f}% annualised over 6M'})
        inf.append(sgn(a6 - v, 0.001))
    if 'T5YIE' in S:
        s = S['T5YIE']; c = chg(s, 92)
        ind.append({'name': '5-year breakeven inflation', 'value': float(s.iloc[-1]), 'unit': 'lvl', 'type': 'Inflation · FRED', **dd('T5YIE'), 'extra': f'{c:+.2f} pt over 3M'})
        inf.append(sgn(c, 0.05))
    if 'M2SL' in S:
        ind.append({'name': 'M2 money supply (YoY)', 'value': yoy(S['M2SL'], 12), 'unit': '%', 'type': 'Liquidity · FRED', **dd('M2SL')})
    return ind, g, inf, risk

if __name__ == '__main__':
    S, checks = fetch()
    for c in checks: print('OK   ' if c['ok'] else 'ÉCHEC', c['test'], '—', c['detail'])
    ind, g, inf, risk = indicators(S)
    for i in ind: print(f"{i['name']:<45} {i['value']:.4f} {i['unit']:<4} {i['date']} {i.get('extra','')}")
    print('signaux croissance', g, 'inflation', inf, 'ajustement risque', risk)
