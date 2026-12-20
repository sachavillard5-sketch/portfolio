"""Onglet « Agenda » du site (ajouté le 10/12/2026) -> data/site/agenda.json.
Sources :
  - ForexFactory, export public de la semaine (nfs.faireconomy.media) : publications économiques internationales de la semaine
    en cours (dimanche à samedi), importance, consensus et chiffre précédent. Pas de chiffre publié dans l'export.
  - FRED (Réserve fédérale de St. Louis) : calendrier officiel des publications américaines (dates à venir et historique depuis 2025),
    et chiffre publié des grandes séries américaines, rattaché seulement si la période de référence est la bonne.
  - cb_calendar.json : dates officielles de décision de la Fed, de la BCE, de la BoE et de la BoJ (relues sur leurs sites).
  - Réaction des marchés les jours de publication : S&P 500 (variation clôture à clôture) et taux 10 ans US, comparés aux jours
    sans publication majeure ; test de Mann-Whitney, p corrigée par la méthode de Holm (plusieurs publications testées à la fois).
Contrôles (règle n°1) : export ForexFactory lisible et à jour (semaine en cours), dates des banques centrales de la semaine
identiques entre ForexFactory et le calendrier officiel, chiffre publié rattaché seulement après vérification de la période."""
import re, io, json, time, html, math, datetime as dt, warnings, xml.etree.ElementTree as ET
from zoneinfo import ZoneInfo
import requests, numpy as np, pandas as pd, yfinance as yf
import fredapi   # API FRED avec clé (FRED_API_KEY) ; sans clé, repli sur les pages publiques de FRED
warnings.filterwarnings('ignore')
OUT = '../data/site'
UTC = dt.timezone.utc
NOW = dt.datetime.now(UTC)
TODAY = NOW.date()
UA = {'User-Agent': 'Mozilla/5.0 (portfolio site; daily calendar update)'}
checks = []
def chk(test, ok, detail=''):
    checks.append({'test': test, 'ok': bool(ok), 'detail': detail}); return bool(ok)

def get(url, tries=3, **kw):
    # FRED refuse les identifiants de navigateur : en-tête par défaut de requests, sauf pour ForexFactory
    hdr = UA if 'faireconomy' in url else None
    for a in range(tries):
        try:
            r = requests.get(url, timeout=(10, 60), headers=hdr, **kw); r.raise_for_status(); return r
        except Exception as e:
            err = e; time.sleep(5 * (a + 1))
    raise err

# ---------- ForexFactory : semaine en cours ----------
CCY = {'USD': ('US', 'United States'), 'EUR': ('EZ', 'Euro area'), 'GBP': ('UK', 'United Kingdom'), 'JPY': ('JP', 'Japan'), 'CNY': ('CN', 'China'),
       'CHF': ('CH', 'Switzerland'), 'CAD': ('CA', 'Canada'), 'AUD': ('AU', 'Australia'), 'NZD': ('NZ', 'New Zealand'), 'ALL': ('ALL', 'All')}
RATE_EVENT = {'fed': ('USD', 'Federal Funds Rate'), 'ecb': ('EUR', 'Main Refinancing Rate'), 'boe': ('GBP', 'Official Bank Rate'), 'boj': ('JPY', 'BOJ Policy Rate')}

def ff_week():
    r = get('https://nfs.faireconomy.media/ff_calendar_thisweek.xml')
    root = ET.fromstring(r.content)
    ev = []
    for e in root.iter('event'):
        g = lambda k: (e.findtext(k) or '').strip()
        d = dt.datetime.strptime(g('date'), '%m-%d-%Y').date(); tm = g('time').lower()
        m = re.fullmatch(r'(\d{1,2}):(\d{2})(am|pm)', tm)
        if m:
            hh = int(m.group(1)) % 12 + (12 if m.group(3) == 'pm' else 0)
            t = dt.datetime(d.year, d.month, d.day, hh, int(m.group(2)), tzinfo=UTC).isoformat().replace('+00:00', 'Z')   # l'export XML est en UTC
        else: t = None
        ccy = g('country'); z = CCY.get(ccy, (ccy, ccy))
        title = html.unescape(g('title')); imp = g('impact')
        kind = 'speech' if re.search(r'\bSpeaks\b|Testifies|Press Conference', title) else ('cb' if any(title == v[1] and ccy == v[0] for v in RATE_EVENT.values()) else 'release')
        ev.append({'t': t, 'date': str(d), 'allday': t is None, 'when_txt': None if t else g('time'), 'zone': z[0], 'ccy': ccy, 'title': title,
                   'impact': imp, 'forecast': g('forecast') or None, 'previous': g('previous') or None, 'actual': None,
                   'kind': kind, 'src': 'ForexFactory', 'url': g('url') or None})
    return ev

# ---------- FRED : calendrier des publications américaines ----------
REL = {  # rid : (clé, libellé, importance, heure officielle de publication à New York)
    10: ('cpi', 'Consumer price index (CPI)', 'High', '08:30'), 50: ('nfp', 'Employment report (payrolls, unemployment)', 'High', '08:30'),
    53: ('gdp', 'GDP', 'High', '08:30'), 54: ('pce', 'Personal income and outlays (PCE inflation)', 'High', '08:30'),
    9: ('retail', 'Retail sales', 'High', '08:30'), 46: ('ppi', 'Producer prices (PPI)', 'Medium', '08:30'), 180: ('claims', 'Weekly jobless claims', 'Medium', '08:30'),
    192: ('jolts', 'Job openings (JOLTS)', 'Medium', '10:00'), 91: ('umich', 'University of Michigan consumer sentiment', 'Medium', '10:00'),
    13: ('ip', 'Industrial production', 'Low', '09:15')}
CT = ZoneInfo('America/Chicago'); NYZ = ZoneInfo('America/New_York')

def official_time(rid, t):
    """Le calendrier FRED donne l'heure de sa propre mise à jour (heure du centre), parfois après la publication de l'agence
    (ex. Michigan, production industrielle). On garde la date FRED et l'heure officielle de l'agence, si FRED n'est pas plus
    de 3 heures après elle (sinon on garde l'heure FRED, signalée)."""
    hh, mm = map(int, REL[rid][3].split(':'))
    d = t.astimezone(NYZ).date()
    off = dt.datetime(d.year, d.month, d.day, hh, mm, tzinfo=NYZ).astimezone(UTC)
    gap = (t - off).total_seconds() / 3600
    return off if -0.01 <= gap <= 3 else None

def fred_cal(rid, y):
    h = get(f'https://fred.stlouisfed.org/releases/calendar?rid={rid}&y={y}').text
    tb = h[h.find('<tbody'):h.find('</tbody>')]
    day, out = None, []
    for m in re.finditer(r'<span style="font-weight: bold;">[A-Za-z]+ ([A-Za-z]+ \d+, \d{4})</span>|<td nowrap[^>]*>\s*([^<]*?)\s*</td>\s*<td[^>]*>\s*<a href="/release\?rid=(\d+)">', tb):
        if m.group(1): day = dt.datetime.strptime(m.group(1), '%B %d, %Y').date()
        elif day and int(m.group(3)) == rid:
            tm = m.group(2).strip(); mm = re.fullmatch(r'(\d{1,2}):(\d{2}) (am|pm)', tm)
            if mm:   # le calendrier FRED est à l'heure de St. Louis (centre des États-Unis)
                loc = dt.datetime(day.year, day.month, day.day, int(mm.group(1)) % 12 + (12 if mm.group(3) == 'pm' else 0), int(mm.group(2)), tzinfo=CT)
                out.append(loc.astimezone(UTC))
            else: out.append(dt.datetime(day.year, day.month, day.day, tzinfo=UTC))
    return sorted(set(out))

def fred_all_api():
    """Avec la clé : dates de publication par l'API FRED (passées et prévues), à l'heure officielle de chaque agence."""
    D = {}
    for rid in REL:
        ds = fredapi.release_dates(rid, '2025-01-01', f'{TODAY.year + 1}-12-31')
        hh, mm = map(int, REL[rid][3].split(':'))
        D[rid] = sorted({dt.datetime(d.year, d.month, d.day, hh, mm, tzinfo=NYZ).astimezone(UTC) for d in ds})
    return D

def fred_all():
    if fredapi.KEY: return fred_all_api()
    from concurrent.futures import ThreadPoolExecutor
    jobs = [(rid, y) for rid in REL for y in range(2025, TODAY.year + 2)]
    with ThreadPoolExecutor(4) as ex:
        res = list(ex.map(lambda a: (a, fred_cal(*a)) if True else None, jobs))
    D, odd = {}, 0
    for (rid, y), ds in res:
        for t in ds:
            if t.hour == 0 and t.minute == 0: D.setdefault(rid, []).append(t); continue
            o = official_time(rid, t); odd += o is None
            D.setdefault(rid, []).append(o or t)
    for rid in D: D[rid] = sorted(set(D[rid]))
    chk('FRED : heures du calendrier compatibles avec les heures officielles des agences', odd <= 3, f'{odd} date(s) gardée(s) à l\'heure FRED')
    return D

# ---------- chiffre publié (États-Unis, FRED) ----------
def fred_series(sid, years=3):
    return fredapi.series(sid, (pd.Timestamp(TODAY) - pd.DateOffset(years=years)).strftime('%Y-%m-%d'))

# titre ForexFactory : (série FRED, calcul, format, tolérance sur le précédent)
ACT = {'CPI m/m': ('CPIAUCSL', 'mom', '%', 0.15), 'Core CPI m/m': ('CPILFESL', 'mom', '%', 0.15), 'CPI y/y': ('CPIAUCNS', 'yoy', '%', 0.15),
       'Core CPI y/y': ('CPILFENS', 'yoy', '%', 0.15), 'PPI m/m': ('PPIFIS', 'mom', '%', 0.25), 'Core PPI m/m': ('PPIFES', 'mom', '%', 0.25),
       'Retail Sales m/m': ('RSAFS', 'mom', '%', 0.35), 'Core Retail Sales m/m': ('RSFSXMV', 'mom', '%', 0.35),
       'Non-Farm Employment Change': ('PAYEMS', 'diff', 'K', 120), 'Unemployment Rate': ('UNRATE', 'lvl', '%', 0.15),
       'Average Hourly Earnings m/m': ('CES0500000003', 'mom', '%', 0.15), 'Unemployment Claims': ('ICSA', 'lvlk', 'K', 15),
       'Core PCE Price Index m/m': ('PCEPILFE', 'mom', '%', 0.15)}

def parse_num(x):
    if not x: return None
    m = re.fullmatch(r'(-?\d+(?:\.\d+)?)\s*([%KMB]?)', x.strip())
    return float(m.group(1)) if m else None

def fed_actual(e, cache):
    """Décision de la Fed : nouvelle borne haute = IORB + 0,10 (relation vérifiée dans macro_dash.py), dès que l'IORB du lendemain est publié."""
    tt = dt.datetime.fromisoformat(e['t'].replace('Z', '+00:00'))
    I = cache.setdefault('IORB', fred_series('IORB', 1)); U = cache.setdefault('DFEDTARU', fred_series('DFEDTARU', 1))
    after = I[I.index.date > tt.date()]
    if not len(after): return
    new = round(float(after.iloc[0]) + 0.10, 2); before = U[U.index.date <= tt.date()]
    pv = parse_num(e['previous'])
    if chk('Chiffre publié Federal Funds Rate : borne haute avant la décision = précédent annoncé', len(before) and pv is not None and abs(float(before.iloc[-1]) - pv) < 0.01,
           f'FRED {float(before.iloc[-1]):.2f} contre {e["previous"]}' if len(before) else 'pas de donnée'):
        e['actual'] = f'{new:.2f}%'; e['actual_src'] = f'FRED IORB {after.index[0].date()} + 0.10'

def attach_actuals(ev):
    cache = {}
    for e in ev:
        if e['ccy'] == 'USD' and e['title'] == 'Federal Funds Rate' and e['t'] and e['t'] < NOW.isoformat():
            try: fed_actual(e, cache)
            except Exception as x: chk('Chiffre publié Federal Funds Rate', False, str(x)[:80])
            continue
        if e['ccy'] != 'USD' or e['title'] not in ACT or not e['t']: continue
        tt = dt.datetime.fromisoformat(e['t'].replace('Z', '+00:00'))
        if tt > NOW - dt.timedelta(minutes=30): continue
        sid, how, unit, tol = ACT[e['title']]
        try: s = cache[sid] if sid in cache else cache.setdefault(sid, fred_series(sid))
        except Exception as x: chk(f'Chiffre publié {e["title"]} (FRED {sid})', False, str(x)[:80]); continue
        # variations calculées par date (pas par position) : un mois absent (octobre 2025, shutdown) ne décale jamais la comparaison
        if how in ('mom', 'yoy', 'diff'):
            q = s.copy(); q.index = q.index.to_period('M'); lag = q.reindex(q.index - (12 if how == 'yoy' else 1)).values
            v = pd.Series((q.values - lag) / 1000 if how == 'diff' else (q.values / lag - 1) * 100, index=q.index.to_timestamp())
        elif how == 'lvlk': v = s / 1000
        else: v = s
        v = v.dropna()
        ed = tt.date()
        if how == 'lvlk':   # inscriptions hebdomadaires : semaine close le samedi précédant le jeudi de publication
            ref = pd.Timestamp(ed - dt.timedelta(days=(ed.weekday() - 5) % 7 or 7))
        else:
            ref = pd.Timestamp(ed.year, ed.month, 1) - pd.DateOffset(months=1)
        if v.index[-1] != ref:
            continue   # FRED pas encore à jour (ou autre période) : aucun chiffre affiché
        prev_ok = True
        pv = parse_num(e['previous']); pr = v.reindex([ref - (pd.Timedelta(days=7) if how == 'lvlk' else pd.DateOffset(months=1))]).iloc[0]
        if pv is not None and pd.notna(pr): prev_ok = abs(float(pr) - pv) <= tol
        if not chk(f'Chiffre publié {e["title"]} : précédent FRED proche du précédent annoncé', prev_ok,
                   f'FRED {pr:.2f} contre {e["previous"]}' if pd.notna(pr) else f'pas de mois précédent dans FRED (annoncé {e["previous"]})'): continue
        x = float(v.iloc[-1])
        e['actual'] = (f'{x:.1f}%' if unit == '%' else f'{x:.0f}K'); e['actual_src'] = f'FRED {sid}, {ref.strftime("%Y-%m-%d")}'

# ---------- banques centrales ----------
def cb_events(cal, ff):
    ev, nxt = [], {}
    ffw = {(e['ccy'], e['title'], e['date']) for e in ff}
    week = (min(e['date'] for e in ff), max(e['date'] for e in ff)) if ff else (None, None)
    for k, c in cal.items():
        if k.startswith('_'): continue
        tz = ZoneInfo(c['tz'])
        hh, mm = map(int, c['time'].split(':'))
        fut = []
        for d in c['decisions']:
            y, m, dd = map(int, d.split('-'))
            t = dt.datetime(y, m, dd, hh, mm, tzinfo=tz).astimezone(UTC)
            if TODAY - dt.timedelta(days=7) <= t.date(): fut.append(t)
        ccy, title = RATE_EVENT[k]
        for t in fut:
            ds = str(t.date())
            if t.date() > TODAY + dt.timedelta(days=120): continue
            if week[0] and week[0] <= ds <= week[1]:
                # semaine couverte par ForexFactory : la décision doit y figurer à la même date
                hit = any((ccy, title, x) in ffw for x in [ds, str(t.date() - dt.timedelta(days=1)), str(t.date() + dt.timedelta(days=1))])
                chk(f'{c["short"]} : date de décision du {ds} confirmée par ForexFactory', hit, '' if hit else 'absente de la semaine ForexFactory')
                if hit: continue
            ev.append({'t': t.isoformat().replace('+00:00', 'Z'), 'date': ds, 'allday': False, 'zone': c['zone'], 'ccy': ccy,
                       'title': f'{c["short"]} rate decision', 'impact': 'High', 'forecast': None, 'previous': None, 'actual': None,
                       'kind': 'cb', 'src': 'official calendar', 'url': c['source'], 'approx_time': bool(c.get('approx_time')),
                       'sep': ds in c.get('sep', [])})
        up = [t for t in fut if t > NOW]
        nxt[k] = {'name': c['name'], 'short': c['short'], 'zone': c['zone'], 'next': up[0].isoformat().replace('+00:00', 'Z') if up else None,
                  'approx_time': bool(c.get('approx_time')), 'source': c['source'], 'remarks': c.get('remarks'),
                  'after': [t.isoformat().replace('+00:00', 'Z') for t in up[1:4]]}
    return ev, nxt

# ---------- réaction des marchés ----------
def mw_p(a, b):
    """Test de Mann-Whitney bilatéral (approximation normale, correction des ex aequo)."""
    a, b = np.asarray(a), np.asarray(b); n1, n2 = len(a), len(b)
    allv = np.concatenate([a, b]); r = pd.Series(allv).rank().values
    U = r[:n1].sum() - n1 * (n1 + 1) / 2; mu = n1 * n2 / 2
    _, cnt = np.unique(allv, return_counts=True); N = n1 + n2
    sd = math.sqrt(n1 * n2 / 12 * ((N + 1) - (cnt ** 3 - cnt).sum() / (N * (N - 1))))
    z = (abs(U - mu) - 0.5) / sd if sd > 0 else 0
    return math.erfc(z / math.sqrt(2))

def reactions(D, fomc):
    spx = yf.download('^GSPC', period='7y', progress=False)['Close']
    spx = (spx.iloc[:, 0] if hasattr(spx, 'columns') else spx); spx.index = pd.to_datetime(spx.index).tz_localize(None)
    ret = spx.pct_change(fill_method=None).dropna() * 100
    ny_now = NOW.astimezone(NYZ)   # séance du jour encore ouverte (barre partielle de Yahoo) : exclue jusqu'à la clôture
    if ny_now.hour * 60 + ny_now.minute < 16 * 60 + 15: ret = ret[ret.index < pd.Timestamp(ny_now.date())]
    # contrôle croisé : variations du S&P 500 de Yahoo contre la série officielle FRED (SP500) sur les 60 dernières séances communes
    sp = fred_series('SP500', 1); fr = (sp.pct_change(fill_method=None) * 100).dropna()
    j = pd.concat([ret, fr], axis=1, join='inner').dropna().iloc[-60:]
    gap = float((j.iloc[:, 0] - j.iloc[:, 1]).abs().max()) if len(j) else 9
    if not chk('Réaction des marchés : S&P 500 Yahoo contre FRED (écart max < 0,10 pt sur 60 séances)', len(j) >= 40 and gap < 0.10, f'{len(j)} séances, écart max {gap:.3f} pt'):
        raise ValueError('S&P 500 Yahoo / FRED incohérents')
    try:
        y10 = fred_series('DGS10', 7); dy = (y10.diff() * 100).dropna()
    except Exception: dy = pd.Series(dtype=float)
    types = {REL[r][0]: (REL[r][1], [pd.Timestamp(t.astimezone(ZoneInfo('America/New_York')).date()) for t in D.get(r, []) if t < NOW]) for r in [10, 50, 53, 54, 9, 46, 192, 91]}
    types['fomc'] = ('FOMC decision', [pd.Timestamp(x) for x in fomc if pd.Timestamp(x) < pd.Timestamp(TODAY)])
    major = set().union(*[set(v[1]) for k, v in types.items() if k in ('cpi', 'nfp', 'gdp', 'pce', 'retail', 'ppi', 'fomc')])
    out = []
    for k, (name, days) in types.items():
        days = sorted(d for d in set(days) if d in ret.index)
        if len(days) < 8: continue
        start = days[0]
        ordd = ret[(ret.index >= start) & (~ret.index.isin(list(major)))]
        a = ret.loc[days].abs(); b = ordd.abs()
        med_e, med_o = float(a.median()), float(b.median())
        r = {'k': k, 'name': name, 'n': len(days), 'n_ord': len(b), 'from': str(start.date()), 'med_ev': round(med_e, 2), 'med_ord': round(med_o, 2),
             'ratio': round(med_e / med_o, 2) if med_o else None, 'p': mw_p(a.values, b.values),
             'up': int((ret.loc[days] > 0).sum()), 'down': int((ret.loc[days] < 0).sum())}
        if len(dy):
            dd = [d for d in days if d in dy.index]; oy = dy[(dy.index >= start) & (~dy.index.isin(list(major)))].abs()
            if len(dd) >= 8:
                ay = dy.loc[dd].abs()
                r.update({'y_med_ev': round(float(ay.median()), 1), 'y_med_ord': round(float(oy.median()), 1),
                          'y_ratio': round(float(ay.median()) / float(oy.median()), 2) if float(oy.median()) else None, 'y_p': mw_p(ay.values, oy.values)})
        r['events'] = [[str(d.date()), round(float(ret.loc[d]), 2), round(float(dy.loc[d]), 1) if d in dy.index else None] for d in days]
        out.append(r)
    for key in ['p', 'y_p']:   # correction de Holm sur l'ensemble des publications testées
        ps = sorted([(r[key], i) for i, r in enumerate(out) if r.get(key) is not None])
        m, run = len(ps), 0
        for j, (p, i) in enumerate(ps):
            run = max(run, min(1, (m - j) * p)); out[i][key + '_holm'] = round(run, 3)
        for r in out:
            if r.get(key) is not None: r[key] = round(r[key], 4)
    return out, {'spx_last': str(ret.index[-1].date()), 'y10_last': str(dy.index[-1].date()) if len(dy) else None}

def main():
    cal = json.load(open('cb_calendar.json'))
    try:
        ff = ff_week()   # semaine du dimanche au samedi (dernier événement souvent le vendredi) : l'export reste valable jusqu'au lundi
        dates = sorted(e['date'] for e in ff)
        chk('ForexFactory : semaine en cours', len(ff) >= 30 and dates[0] <= str(TODAY) <= str(dt.date.fromisoformat(dates[-1]) + dt.timedelta(days=3)),
            f'{len(ff)} événements du {dates[0]} au {dates[-1]}')
        if not checks[-1]['ok']: ff = []
    except Exception as e:
        ff = []; chk('ForexFactory : export de la semaine', False, str(e)[:120])
    try: attach_actuals(ff)
    except Exception as e: chk('Chiffres publiés (FRED)', False, str(e)[:120])
    try:
        D = fred_all()
        chk('FRED : calendrier des publications', sum(len(v) for v in D.values()) > 100, f'{sum(len(v) for v in D.values())} dates')
    except Exception as e:
        D = {}; chk('FRED : calendrier des publications', False, str(e)[:120])
    # publications américaines au-delà de la semaine ForexFactory (ou toutes si l'export manque)
    wk_end = max((e['date'] for e in ff), default=str(TODAY - dt.timedelta(days=1)))
    us = []
    for rid, ds in D.items():
        k, name, imp, _ = REL[rid]
        for t in ds:
            if t.date() > dt.date.fromisoformat(wk_end) and t.date() <= TODAY + dt.timedelta(days=120):
                allday = t.hour == 0 and t.minute == 0
                us.append({'t': None if allday else t.isoformat().replace('+00:00', 'Z'), 'date': str(t.date()), 'allday': allday, 'zone': 'US', 'ccy': 'USD',
                           'title': name, 'impact': imp, 'forecast': None, 'previous': None, 'actual': None, 'kind': 'release', 'src': 'FRED release calendar',
                           'url': f'https://fred.stlouisfed.org/releases/calendar?rid={rid}', 'rel': k})
    cbev, cbnext = cb_events(cal, ff)
    try: reac, reac_meta = reactions(D, cal['fed']['decisions'])
    except Exception as e: reac, reac_meta = [], {}; chk('Réaction des marchés (S&P 500, 10 ans)', False, f'{type(e).__name__}: {str(e)[:120]}')
    # prochaines dates de chaque publication suivie
    nxt = {}
    for rid, ds in D.items():
        fut = [t for t in ds if t > NOW]
        if fut: nxt[REL[rid][0]] = {'t': fut[0].isoformat().replace('+00:00', 'Z'), 'name': REL[rid][1], 'after': [t.isoformat().replace('+00:00', 'Z') for t in fut[1:3]]}
    fed_next = cbnext.get('fed', {}).get('next')
    if fed_next: nxt['fomc'] = {'t': fed_next, 'name': 'FOMC decision', 'after': cbnext['fed'].get('after', [])[:2]}
    ev = sorted(ff + us + cbev, key=lambda e: (e['t'] or e['date'] + 'T23:59Z'))
    out = {'generated': NOW.isoformat(timespec='minutes').replace('+00:00', 'Z'), 'week': {'from': min((e['date'] for e in ff), default=None), 'to': max((e['date'] for e in ff), default=None)},
           'events': ev, 'cb': cbnext, 'next': nxt, 'reactions': reac, 'reactions_meta': reac_meta, 'checks': checks,
           'sources': {'ff': 'https://www.forexfactory.com/calendar', 'fred': 'https://fred.stlouisfed.org/releases/calendar'}}
    json.dump(out, open(f'{OUT}/agenda.json', 'w'), separators=(',', ':'), allow_nan=False)
    for c in checks: print(('OK   ' if c['ok'] else 'ATTENTION'), c['test'], '—', c['detail'])
    print(f'agenda.json : {len(ev)} événements ({len(ff)} ForexFactory, {len(us)} FRED, {len(cbev)} banques centrales), {len(reac)} réactions')

if __name__ == '__main__':
    import os; os.makedirs(OUT, exist_ok=True); main()
