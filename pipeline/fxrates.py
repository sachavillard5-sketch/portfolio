"""Taux de change fiables pour la valorisation en euros.
Constat de l'audit du 2/10/2026 : la barre quotidienne Yahoo « EURUSD=X » datée D contient le taux de la VEILLE (écart médian 0,09 %
avec le taux officiel de la veille, contre 0,22 % avec celui du jour) -> les lignes en dollars étaient converties avec un jour de retard.
Source retenue, pour chaque date :
  1. taux officiel de la Réserve fédérale (FRED DEXUSEU, midi à New York), publié avec environ une semaine de décalage ;
  2. sinon, cotation horaire Yahoo à midi heure de New York (même définition) ;
  3. sinon, barre quotidienne Yahoo du jour ouvré SUIVANT (qui porte le taux de la veille), signalée.
"""
import io, requests, numpy as np, pandas as pd, yfinance as yf

def _fred(start):
    t = requests.get(f'https://fred.stlouisfed.org/graph/fredgraph.csv?id=DEXUSEU&cosd={start}', timeout=30).text
    f = pd.read_csv(io.StringIO(t)); f.columns = ['d', 'v']; f['d'] = pd.to_datetime(f.d); f['v'] = pd.to_numeric(f.v, errors='coerce')
    return f.dropna().set_index('d').v

def _hourly_noon_ny():
    h = yf.Ticker('EURUSD=X').history(period='60d', interval='1h')['Close'].dropna()
    h.index = h.index.tz_convert('America/New_York')
    noon = h[h.index.hour == 12]
    return pd.Series(noon.values, index=pd.to_datetime(noon.index.date))

def eurusd(start='2024-01-01', end=None):
    """Série quotidienne EUR/USD (dollars pour 1 euro) aux jours ouvrés, avec la source de chaque point."""
    end = pd.Timestamp(end or pd.Timestamp.today().normalize())
    days = pd.bdate_range(start, end - pd.Timedelta(days=1))
    out = pd.Series(np.nan, index=days); src = pd.Series('', index=days)
    try:
        f = _fred(start); f = f[f.index.isin(days)]; out[f.index] = f.values; src[f.index] = 'FRED'
    except Exception: pass
    try:
        h = _hourly_noon_ny(); h = h[h.index.isin(days)]; m = out[h.index].isna(); idx = h.index[m.values]
        out[idx] = h[idx].values; src[idx] = 'Yahoo horaire (midi New York)'
    except Exception: pass
    if out.isna().any():
        y = yf.download('EURUSD=X', start=start, auto_adjust=True, progress=False)['Close']
        y = (y.iloc[:, 0] if isinstance(y, pd.DataFrame) else y).dropna(); y.index = pd.to_datetime(y.index).tz_localize(None)
        nxt = y.shift(-1)  # la barre du jour ouvré suivant porte le taux de ce jour
        for d_ in out.index[out.isna()]:
            if d_ in nxt.index and np.isfinite(nxt.get(d_, np.nan)): out[d_] = nxt[d_]; src[d_] = 'Yahoo quotidien décalé'
    return out.ffill(), src

def check(start='2026-06-01'):
    """Contrôle : taux horaire Yahoo à midi New York vs taux officiel FRED sur les jours communs."""
    f = _fred(start); h = _hourly_noon_ny(); c = pd.concat([f, h], axis=1, keys=['fred', 'yahoo']).dropna()
    d = (c.yahoo / c.fred - 1).abs()
    return {'jours': int(len(d)), 'ecart_median_pct': round(float(d.median() * 100), 3) if len(d) else None, 'ecart_max_pct': round(float(d.max() * 100), 3) if len(d) else None}

def fill_missing_closes(px, tickers, today=None, lookback=6):
    """Barres quotidiennes manquantes chez Yahoo (constaté : SXRV.DE et 3GOL.L le 1/10/2026, alors que la séance a eu lieu) :
    on prend la dernière cotation horaire de la séance (≥ 4 barres horaires), et on le signale. Seules les séances closes sont complétées."""
    today = pd.Timestamp(today or pd.Timestamp.today().normalize())
    filled = []
    recent = px.index[px.index >= px.index.max() - pd.Timedelta(days=lookback + 3)]
    for t in tickers:
        if t not in px: continue
        miss = [d for d in recent if pd.isna(px.at[d, t]) and d < today]
        if not miss: continue
        try:
            h = yf.Ticker(t).history(start=str(min(miss).date()), end=str((max(miss) + pd.Timedelta(days=1)).date()), interval='1h')['Close'].dropna()
            if h.empty: continue
            g = h.groupby(h.index.date).agg(['last', 'count'])
            for d in miss:
                if d.date() in g.index and g.loc[d.date(), 'count'] >= 4:
                    px.at[d, t] = float(g.loc[d.date(), 'last']); filled.append((t, str(d.date())))
        except Exception: pass
    return px, filled
