"""Niveaux de marché pour le bandeau et le tableau « Markets snapshot » de l'onglet News (tâches news du matin et de l'après-midi).
Pour chaque instrument : dernier cours, variation du jour, depuis le 1er janvier (YTD), sur 3 ans et sur 5 ans (cumulées, cours seuls).
Taux (US 10Y, US 3M, Allemagne 10 ans et 2 ans) : variations en points de pourcentage, pas en % du taux.
Taux allemands (ajoutés le 4/12/2026) : Bundesbank, courbe des titres fédéraux cotés (méthode de Svensson), données quotidiennes —
Yahoo ne publie pas de taux allemands ; contrôle : moyenne mensuelle du 10 ans comparée à la série OCDE de FRED (IRLTLT01DEM156N).
Contrôles : date de référence à moins de 7 jours de la date visée (sinon valeur vide), variation du jour plausible."""
import yfinance as yf, pandas as pd, json, re, requests, warnings; warnings.filterwarnings('ignore')
# (nom, ticker, groupe, unité) — unité 'pts' = taux en %, variations en points
M = [('S&P 500', '^GSPC', 'Equities', '%'), ('Nasdaq 100', '^NDX', 'Equities', '%'), ('Dow Jones', '^DJI', 'Equities', '%'),
     ('MSCI World', '^990100-USD-STRD', 'Equities', '%'), ('Euro Stoxx 50', '^STOXX50E', 'Equities', '%'), ('CAC 40', '^FCHI', 'Equities', '%'),
     ('DAX', '^GDAXI', 'Equities', '%'), ('FTSE 100', '^FTSE', 'Equities', '%'), ('Nikkei 225', '^N225', 'Equities', '%'),
     ('Hang Seng', '^HSI', 'Equities', '%'), ('Shanghai', '000001.SS', 'Equities', '%'), ('Sensex', '^BSESN', 'Equities', '%'),
     ('VIX', '^VIX', 'Volatility & rates', '%'), ('US 10Y', '^TNX', 'Volatility & rates', 'pts'), ('US 3M', '^IRX', 'Volatility & rates', 'pts'),
     ('Germany 10Y', 'BBK:R10', 'Volatility & rates', 'pts'), ('Germany 2Y', 'BBK:R02', 'Volatility & rates', 'pts'),
     ('Gold', 'GC=F', 'Commodities', '%'), ('Brent', 'BZ=F', 'Commodities', '%'), ('WTI', 'CL=F', 'Commodities', '%'), ('Copper', 'HG=F', 'Commodities', '%'),
     ('EUR/USD', 'EURUSD=X', 'Currencies & crypto', '%'), ('USD/JPY', 'JPY=X', 'Currencies & crypto', '%'), ('USD/CHF', 'CHF=X', 'Currencies & crypto', '%'),
     ('USD/AED', 'AED=X', 'Currencies & crypto', '%'), ('DXY', 'DX-Y.NYB', 'Currencies & crypto', '%'), ('Bitcoin', 'BTC-USD', 'Currencies & crypto', '%')]
NOTE = {'MSCI World': 'MSCI World index in USD, price only', 'Copper': 'COMEX futures, USD per pound',
        'Germany 10Y': 'Bundesbank daily yield of listed Federal securities, 10 years', 'Germany 2Y': 'Bundesbank daily yield of listed Federal securities, 2 years',
        'USD/AED': 'pegged at 3.6725 by the UAE central bank'}
BBK = {'BBK:R10': 'BBSIS/D.I.ZST.ZI.EUR.S1311.B.A604.R10XX.R.A.A._Z._Z.A', 'BBK:R02': 'BBSIS/D.I.ZST.ZI.EUR.S1311.B.A604.R02XX.R.A.A._Z._Z.A'}

def bbk(t):
    """Série quotidienne de la Bundesbank (en %), 6 ans d'historique."""
    r = requests.get(f'https://api.statistiken.bundesbank.de/rest/data/{BBK[t]}', timeout=60,
                     params={'format': 'csv', 'lang': 'en', 'startPeriod': (pd.Timestamp.today() - pd.DateOffset(years=6)).strftime('%Y-%m-%d')})
    r.raise_for_status()
    v = {}
    for l in r.text.splitlines():
        a = l.split(',')
        if len(a) >= 2 and re.fullmatch(r'\d{4}-\d{2}-\d{2}', a[0]) and re.fullmatch(r'-?\d+(\.\d+)?', a[1].strip()): v[pd.Timestamp(a[0])] = float(a[1])
    return pd.Series(v, dtype=float).sort_index()

def _ref(s, target):
    """Dernier cours à la date visée ou avant ; None si la donnée la plus proche a plus de 7 jours d'écart (trou dans l'historique)."""
    a = s[s.index <= target]
    if not len(a) or (target - a.index[-1]).days > 7: return None
    return float(a.iloc[-1])

def run():
    px = yf.download([t for _, t, _, _ in M if t not in BBK], period='6y', progress=False)['Close']
    px.index = pd.to_datetime(px.index).tz_localize(None)
    out = []
    for n, t, g, u in M:
        if t in BBK:
            try: s = bbk(t)
            except Exception as e: print('ATTENTION', n, ': Bundesbank indisponible —', str(e)[:120]); continue
        else: s = px[t].dropna()
        # barre de week-end parasite (ex. MSCI World daté du samedi = copie du vendredi, constaté le 3/10/2026) : hors crypto, on l'écarte
        if t != 'BTC-USD': s = s[s.index.dayofweek < 5]
        if len(s) < 2: continue
        last = float(s.iloc[-1]); d = s.index[-1]
        chg = (lambda ref: None if ref is None else (last - ref if u == 'pts' else last / ref - 1))
        y0 = s[s.index < pd.Timestamp(f'{d.year}-01-01')]
        x = {'name': n, 'ticker': t, 'group': g, 'unit': u, 'last': last, 'date': str(d.date()),
             'd1': chg(float(s.iloc[-2])), 'ytd': chg(float(y0.iloc[-1])) if len(y0) else None,
             'r3y': chg(_ref(s, d - pd.DateOffset(years=3))), 'r5y': chg(_ref(s, d - pd.DateOffset(years=5)))}
        if n in NOTE: x['note'] = NOTE[n]
        # contrôle : variation du jour plausible (sauf crypto et VIX, naturellement plus volatils)
        if u == '%' and n not in ('Bitcoin', 'VIX') and abs(x['d1']) > 0.15: x['flag'] = 'day change above 15% — to check'
        if u == 'pts' and x['d1'] is not None and abs(x['d1']) > 0.5: x['flag'] = 'rate moved more than 0.5 pt in a day — to check'
        if t in BBK: x['ticker'] = 'Bundesbank ' + BBK[t].split('.')[7]
        out.append(x)
    fred_check(px, out)
    bund_check(out)
    fx_check(px, out)
    fx_refs(out)
    return out

def fx_refs(out):
    """EUR/USD : la barre quotidienne Yahoo datée D porte le taux de la veille (audit du 2/10/2026). Les bases du YTD, du 3 ans et du 5 ans
    sont donc prises sur le taux officiel FRED (DEXUSEU, midi à New York) ; le dernier cours et la variation du jour restent ceux de Yahoo."""
    import fxrates
    for x in out:
        if x['ticker'] != 'EURUSD=X': continue
        # Dernier cours et variation du jour (corrigé le 3/10/2026) : la barre quotidienne Yahoo datée D porte le taux de la fin de D-1,
        # sauf la dernière (cours en direct) -> la variation du jour couvrait deux séances (−0,62 % affiché le 2/10 au lieu de +0,02 %).
        # On prend le taux de 17h New York (clôture du marché des changes) dans les cotations horaires, à la date de la dernière séance
        # du S&P 500, et celui de la séance précédente.
        try:
            h = yf.download('EURUSD=X', period='10d', interval='60m', auto_adjust=True, progress=False)['Close']
            h = (h.iloc[:, 0] if hasattr(h, 'columns') else h).dropna(); h.index = h.index.tz_convert('America/New_York')
            spx = next((y for y in out if y['ticker'] == '^GSPC'), None); D = pd.Timestamp(spx['date'] if spx else x['date'])
            cl = h[h.index.hour < 17]; cl = cl.groupby(cl.index.date).last(); cl.index = pd.to_datetime(cl.index)
            cl = cl[cl.index.dayofweek < 5]
            if D in cl.index and (cl.index < D).any():
                prev_d = cl.index[cl.index < D][-1]
                x['yahoo_daily'] = {'last': x['last'], 'd1': x['d1'], 'date': x['date']}
                x['last'] = float(cl[D]); x['date'] = str(D.date()); x['d1'] = float(cl[D] / cl[prev_d] - 1)
                x['check_d1'] = f"5pm New York rate from hourly quotes: {cl[D]:.4f} on {D.date()} vs {cl[prev_d]:.4f} on {prev_d.date()}"
        except Exception as e:
            x['check_d1'] = 'hourly quotes unavailable — Yahoo daily bar used for the day change'
        try:
            f = fxrates._fred('2020-01-01'); d = pd.Timestamp(x['date']); last = x['last']
            y0 = f[f.index < pd.Timestamp(f'{d.year}-01-01')]
            r3, r5 = _ref(f, d - pd.DateOffset(years=3)), _ref(f, d - pd.DateOffset(years=5))
            old = x['ytd']
            x['ytd'] = last / float(y0.iloc[-1]) - 1 if len(y0) else x['ytd']
            if r3: x['r3y'] = last / r3 - 1
            if r5: x['r5y'] = last / r5 - 1
            x['check'] = f"YTD/3Y/5Y bases: official FRED rate ({y0.index[-1].date()}: {float(y0.iloc[-1]):.4f}); Yahoo daily bar gave YTD {old*100:+.2f}%" + (f"; {x['check_d1']}" if x.get('check_d1') else '')
        except Exception as e:
            x['check'] = 'FRED base unavailable — Yahoo daily bars used'

FXF = {'JPY=X': 'DEXJPUS', 'CHF=X': 'DEXSZUS'}
def fx_check(px, out):
    """Seconde source pour USD/JPY et USD/CHF : taux officiel FRED (midi à New York) à la même date que la clôture Yahoo (écart < 1 %)."""
    for x in out:
        sid = FXF.get(x['ticker'])
        if not sid: continue
        try:
            f = pd.read_csv(f'https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}', index_col=0, parse_dates=True).iloc[:, 0]
            f = pd.to_numeric(f, errors='coerce').dropna(); y = px[x['ticker']].dropna(); y.index = pd.to_datetime(y.index).tz_localize(None)
            d = max(set(f.index) & set(y.index)); gap = abs(float(y[d]) / float(f[d]) - 1)
            x['check'] = f'FRED {d.date()}: {float(f[d]):.4f} vs Yahoo {float(y[d]):.4f} ({"ok" if gap < 0.01 else "MISMATCH"})'
            if gap >= 0.01: x['flag'] = 'differs from the FRED rate — to check'
        except Exception: x['check'] = 'FRED check unavailable'

def bund_check(out):
    """Seconde source pour le 10 ans allemand : moyenne mensuelle Bundesbank vs série mensuelle OCDE sur FRED (écart attendu < 0,25 pt)."""
    x = next((o for o in out if o['name'] == 'Germany 10Y'), None)
    if not x: return
    try:
        f = pd.read_csv('https://fred.stlouisfed.org/graph/fredgraph.csv?id=IRLTLT01DEM156N', index_col=0, parse_dates=True).iloc[:, 0].dropna()
        b = bbk('BBK:R10'); m = f.index[-1]; avg = b[(b.index.year == m.year) & (b.index.month == m.month)].mean(); gap = abs(avg - float(f.iloc[-1]))
        x['check'] = f'OECD/FRED {m:%Y-%m} monthly {float(f.iloc[-1]):.2f}% vs Bundesbank average {avg:.2f}% ({"ok" if gap < 0.25 else "MISMATCH"})'
        if gap >= 0.25: x['flag'] = 'differs from the OECD monthly rate — to check'
    except Exception as e: x['check'] = 'OECD/FRED cross-check unavailable'

FRED = {'^GSPC': 'SP500', '^NDX': 'NASDAQ100', '^DJI': 'DJIA'}
def fred_check(px, out):
    """Seconde source (règle n°1) : S&P 500, Nasdaq 100 et Dow Jones comparés aux séries officielles FRED à la même date (écart < 0,1 %)."""
    import requests, io
    for x in out:
        sid = FRED.get(x['ticker'])
        if not sid: continue
        try:
            t = requests.get(f'https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}&cosd={(pd.Timestamp.today() - pd.Timedelta(days=20)).date()}', timeout=30).text
            f = pd.read_csv(io.StringIO(t)); f.columns = ['d', 'v']; f['v'] = pd.to_numeric(f.v, errors='coerce'); f = f.dropna()
            d, v = pd.Timestamp(f.d.iloc[-1]), float(f.v.iloc[-1]); y = px[x['ticker']].dropna()
            if d not in y.index: x['check'] = f'FRED {d.date()} not in Yahoo data'; continue
            gap = abs(float(y.loc[d]) / v - 1)
            x['check'] = f'FRED {d.date()}: {v:,.2f} ({"ok" if gap < 0.001 else "MISMATCH"}, gap {gap*100:.3f}%)'
            if gap >= 0.001: x['flag'] = 'level differs from FRED — to check'
        except Exception as e:
            x['check'] = 'FRED check unavailable'

if __name__ == '__main__':
    o = run(); json.dump(o, open('../data/markets.json', 'w'))
    f = lambda v, u: '   n/a' if v is None else (f'{v:+.2f}pt' if u == 'pts' else f'{v*100:+.1f}%')
    for x in o:
        print(f"{x['name']:14} {x['last']:>12.2f} {x['date']}  J {f(x['d1'],x['unit']):>8}  YTD {f(x['ytd'],x['unit']):>8}  3A {f(x['r3y'],x['unit']):>8}  5A {f(x['r5y'],x['unit']):>8} {x.get('flag','')} {x.get('check','')}")
