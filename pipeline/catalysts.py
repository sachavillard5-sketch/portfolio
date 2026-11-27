"""Catalyseurs datés (univers serré + portefeuille) : prochaine publication de résultats, détachement et paiement du dividende.
Source : calendrier Yahoo de chaque société, relu à chaque mise à jour (les dates bougent) ; seules les dates à venir sont gardées.
Une fourchette de deux dates = date estimée par la source (non confirmée par la société)."""
import datetime as dt, json
import yfinance as yf
from watchdog import run_bounded

def _d(x):
    try: return x if isinstance(x, dt.date) else dt.date.fromisoformat(str(x)[:10])
    except Exception: return None

def one(sym, today):
    """Deux lectures Yahoo de la date de résultats : le calendrier et l'horodatage de l'annonce (date locale de la place de cotation).
    Contrôle du 2/10/2026 vs Alpha Vantage : elles diffèrent parfois d'un jour (Intel : 22/10 vs 23/10 ; NVIDIA : 17/11 vs 18/11).
    Si elles diffèrent, on affiche la fourchette plutôt que de choisir au hasard."""
    t = yf.Ticker(sym)
    c = t.calendar
    c = c if isinstance(c, dict) else {}
    cal = sorted(d for d in (_d(x) for x in (c.get('Earnings Date') or [])) if d and d >= today)
    ts = []
    try:
        e = t.get_earnings_dates(limit=6)
        if e is not None and len(e): ts = sorted(set(i.date() for i in e.index if i.date() >= today))
    except Exception: pass
    out = {}
    cands = [x for x in (cal[:1] + ts[:1]) if x]
    if cands:
        lo, hi = min(cands), max(cands)
        if (hi - lo).days > 3: hi = lo          # deux annonces différentes : on garde la plus proche
        out['next_earnings'] = str(lo)
        out['earnings_estimated'] = (hi != lo) or len(c.get('Earnings Date') or []) >= 2
        if hi != lo: out['earnings_window'] = [str(lo), str(hi)]
    xd, pdv = _d(c.get('Ex-Dividend Date')), _d(c.get('Dividend Date'))
    if xd and xd >= today: out['ex_dividend'] = str(xd)
    if pdv and pdv >= today: out['dividend_payment'] = str(pdv)
    return sym, out

def fetch(symbols, today=None, workers=6, timeout=60):
    today = today or dt.date.today()
    res = {}
    for r in run_bounded(lambda s: one(s, today), list(symbols), workers=workers, timeout=timeout, on_timeout=lambda s: (s, {})):
        if r: res[r[0]] = r[1]
    return res

if __name__ == '__main__':
    import sys
    print(json.dumps(fetch(sys.argv[1].split(',')), indent=1))
