"""Signal de marché — moyenne mobile de 200 jours (demande de Sacha du 3/12/2026 ; test : research/bt_regime200.py).
Règle validée sur données sans biais 1927-2026 : à la dernière clôture de chaque mois, si le S&P 500 (rendement total, ETF SPY) clôture
sous sa moyenne des 200 dernières séances, l'exposition aux actions conseillée passe à 50 % (le reste en liquidités) jusqu'à la décision
du mois suivant ; sinon 100 %. Le marché mondial (ACWI) est affiché pour information.
Le signal NE MODIFIE PAS le modèle publié ni son track record (toujours investis à 100 %) : c'est une alerte pour l'exposition réelle de Sacha.
Chaque décision mensuelle est notée une fois pour toutes dans ../data/signal_log.json (sauvegardé avec l'état) : une révision ultérieure
des cours ajustés de Yahoo ne réécrit pas une décision passée.
Usage : python3 market_signal.py [AAAA-MM-JJ]  -> affiche le signal à cette clôture (dernière clôture par défaut)."""
import json, os, sys, datetime as dt
import pandas as pd

INDEX, INDEX_NAME = 'SPY', 'S&P 500'
WORLD, WORLD_NAME = 'ACWI', 'MSCI ACWI (world)'
N, REDUCED = 200, 0.5
NEAR = 0.02                    # à moins de 2 % de la moyenne : « proche de la ligne » (information, la règle ne change pas)
LIVE = '2026-12-03'            # mise en service : seules les décisions prises après cette date déclenchent un e-mail de changement
LOG = '../data/signal_log.json'
# résumé du test (research/bt_regime200.py, décision mensuelle, 200 jours, 50 %, frais 0,10 %, liquidités au taux sans risque)
TEST = {'source': 'Kenneth R. French Data Library (CRSP, all US stocks, no survivorship bias)', 'rule': 'monthly decision, 200 days, 50% exposure below',
        'p1963': {'base_ann': 0.158, 'filt_ann': 0.150, 'base_maxdd': -0.554, 'filt_maxdd': -0.329, 'base_worst12': -0.476, 'filt_worst12': -0.261,
                  'switches_per_year': 1.4, 'time_reduced': 0.26, 'better_years': 0.23},
        'p2007': {'base_ann': 0.126, 'filt_ann': 0.123, 'base_maxdd': -0.554, 'filt_maxdd': -0.329},
        'p2014': {'base_ann': 0.161, 'filt_ann': 0.134},
        'episodes': [['Dot-com bust 2000-02', -0.353, -0.193], ['Financial crisis 2007-09', -0.554, -0.329], ['Covid crash 2020', -0.243, -0.166],
                     ['Inflation 2022', -0.116, -0.097], ['False alarms 2018-19', -0.043, -0.141], ['Rebound 2009', 0.528, 0.384]]}

def _load(p, default):
    try: return json.load(open(p))
    except Exception: return default

def closes(asof):
    import yfinance as yf
    a = pd.Timestamp(asof)
    px = yf.download([INDEX, WORLD], start=(a - pd.Timedelta(days=900)).strftime('%Y-%m-%d'), end=(a + pd.Timedelta(days=1)).strftime('%Y-%m-%d'),
                     auto_adjust=True, progress=False)['Close']
    px.index = pd.to_datetime(px.index).tz_localize(None)
    return px[px.index <= a]

def month_done(day, asof):
    """Le mois de `day` est-il terminé à la clôture `asof` ? (mois antérieur, ou asof = dernier jour ouvré de son mois)"""
    a, d = pd.Timestamp(asof), pd.Timestamp(day)
    return (d.year, d.month) < (a.year, a.month) or a >= a + pd.offsets.BMonthEnd(0)

def compute(asof, px=None):
    px = closes(asof) if px is None else px
    s = px[INDEX].dropna()
    if len(s) < N + 25: raise ValueError(f'historique {INDEX} insuffisant ({len(s)} séances)')
    last = s.index[-1]
    if (pd.Timestamp(asof) - last).days > 5: raise ValueError(f'dernier cours {INDEX} trop ancien ({last.date()})')
    ma = s.rolling(N).mean(); gap = s / ma - 1
    w = px[WORLD].dropna(); gw = w / w.rolling(N).mean() - 1
    log = _load(LOG, {}) or {}; L = log.setdefault('decisions', {})
    decs = []
    for day in s.groupby(s.index.to_period('M')).apply(lambda x: x.index.max()):
        if not month_done(day, asof) or pd.isna(ma.loc[day]): continue
        k = str(day.date())
        if k not in L:                                            # première fois que cette décision est vue : notée pour toujours
            g = float(gap.loc[day]); L[k] = {'status': 'reduce' if g < 0 else 'normal', 'gap': round(g, 5),
                                             'world_gap': round(float(gw.loc[day]), 5) if day in gw.index and pd.notna(gw.loc[day]) else None}
        decs.append({'date': k, **L[k]})
    log['decisions'] = {k: L[k] for k in sorted(L)[-60:]}
    os.makedirs(os.path.dirname(LOG), exist_ok=True); json.dump(log, open(LOG, 'w'), indent=0)
    cur = decs[-1]; prev = decs[-2] if len(decs) > 1 else None
    i = len(decs) - 1
    while i > 0 and decs[i - 1]['status'] == cur['status']: i -= 1
    a = pd.Timestamp(asof)
    nxt = (a + pd.offsets.BMonthEnd(1)) if month_done(a, asof) else (a + pd.offsets.BMonthEnd(0))
    g_now = float(gap.iloc[-1]); below_now = g_now < 0
    return {'index': INDEX, 'index_name': INDEX_NAME, 'window': N, 'reduced': REDUCED, 'live': LIVE,
            'asof': str(last.date()), 'price': float(s.iloc[-1]), 'ma': float(ma.iloc[-1]), 'gap': g_now,
            'status': cur['status'], 'exposure': REDUCED if cur['status'] == 'reduce' else 1.0,
            'decision_date': cur['date'], 'decision_gap': cur['gap'], 'since': decs[i]['date'],
            'prev_status': prev['status'] if prev else None, 'changed': bool(prev and prev['status'] != cur['status']),
            'watch': below_now != (cur['status'] == 'reduce'), 'near': abs(g_now) < NEAR, 'next_decision': str(nxt.date()),
            'world': {'index': WORLD, 'name': WORLD_NAME, 'gap': float(gw.iloc[-1]) if len(gw) and pd.notna(gw.iloc[-1]) else None,
                      'decision_gap': cur.get('world_gap')},
            'history': decs[-24:], 'test': TEST,
            'method': (f"At the last close of each month, if the {INDEX_NAME} (total return) closes below its average of the last {N} trading days, "
                       f"the suggested stock exposure drops to {int(REDUCED * 100)}% (the rest in cash) until the next month-end decision; otherwise 100%. "
                       "The published model portfolio and its track record stay fully invested: this signal is for your own exposure.")}

def summary_fr(S):
    """Une ligne en français (vérification, e-mail, message final de la tâche)."""
    def p(x): return f'{x * 100:+.1f} %'.replace('.', ',')
    st = 'EXPOSITION RÉDUITE conseillée (50 % en actions)' if S['status'] == 'reduce' else 'exposition normale (100 %)'
    out = (f"Signal 200 jours : {st} — décision du {S['decision_date']} ({S['index_name']} {p(S['decision_gap'])} vs sa moyenne) ; "
           f"au {S['asof']} : {p(S['gap'])}, marché mondial {p(S['world']['gap']) if S['world'].get('gap') is not None else '—'} ; prochaine décision {S['next_decision']}")
    if S['watch']: out += ' — À SURVEILLER : le signal changera si cela tient jusqu\'à la prochaine décision'
    elif S.get('near'): out += ' — proche de la ligne (moins de 2 %)'
    return out

if __name__ == '__main__':
    d = sys.argv[1] if len(sys.argv) > 1 else str(dt.date.today())
    S = compute(d); print(summary_fr(S)); print(json.dumps(S['history'][-6:], indent=0))
