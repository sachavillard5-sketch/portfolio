"""Historique du nombre d'actions (Yahoo) -> dilution sur 12 mois, signal de la version B (décision de Sacha du 28/11/2026).
Backtest 2014-2026 sur les comptes SEC point-in-time (research/bt_b_signals.py) : les sociétés qui émettent beaucoup d'actions font moins bien
que celles qui rachètent les leurs ; ajouté au score B, le gain progresse sur les deux périodes et pour tous les poids testés (5 à 30 %).
Rafraîchi par tranche (1/5 de la base par jour, même tranche que les fiches) ; les sociétés jamais lues le sont toutes au premier passage.
Contrôles (règle n°1) : nombre d'actions = médiane des points du dernier mois et de ceux d'il y a un an (± 60 jours), ce qui écarte un point
aberrant isolé ; dernier point de moins de 400 jours ; variation entre −75 % et +300 % (au-delà : erreur d'échelle probable, valeur écartée).
Cache : ../data/shares_hist.json {symbole: [date de lecture, date du dernier point, actions, date d'il y a un an, actions, variation]}
         ([date de lecture] seul si Yahoo n'a pas de série exploitable).
Usage : python3 shares.py [all]"""
import json, os, sys, time, random, datetime as dt
import pandas as pd, yfinance as yf
from watchdog import run_bounded

D = '../data'; P = f'{D}/shares_hist.json'
MAX_AGE = 400        # jours : au-delà, la série est jugée trop ancienne
WIN = 60             # jours autour de la date d'il y a un an
LO, HI = -0.75, 3.0  # bornes de plausibilité de la variation

def change(x, today):
    """x : série du nombre d'actions (index = dates). Renvoie [date dernier point, actions, date il y a un an, actions, variation] ou None."""
    if x is None or not len(x): return None
    x = pd.Series(x).astype(float)
    idx = pd.DatetimeIndex(x.index)
    x.index = idx.tz_localize(None) if idx.tz is not None else idx
    x = x[~x.index.duplicated(keep='last')].sort_index().dropna(); x = x[x > 0]
    if len(x) < 2: return None
    t1 = x.index[-1]
    if (pd.Timestamp(today) - t1).days > MAX_AGE: return None
    last = float(x[x.index >= t1 - pd.Timedelta(days=30)].median())
    target = t1 - pd.Timedelta(days=365)
    w = x[(x.index >= target - pd.Timedelta(days=WIN)) & (x.index <= target + pd.Timedelta(days=WIN))]
    if not len(w): return None
    ago = float(w.median()); t0 = w.index[len(w) // 2]
    chg = last / ago - 1
    if not (LO < chg < HI): return None
    return [str(t1.date()), last, str(t0.date()), ago, round(chg, 5)]

def value(rec, today):
    """Variation sur 12 mois d'une entrée du cache, ou None si absente ou trop ancienne."""
    if not rec or len(rec) < 6 or rec[5] is None: return None
    if (dt.date.fromisoformat(today) - dt.date.fromisoformat(rec[1])).days > MAX_AGE: return None
    return rec[5]

def load():
    try: return json.load(open(P)) if os.path.exists(P) else {}
    except Exception: return {}

if __name__ == '__main__':
    today = dt.date.today(); start = str(today - dt.timedelta(days=520))
    syms = []
    for l in open(f'{D}/universe_info.jsonl'):
        r = json.loads(l)
        if not r.get('error'): syms.append(r['symbol'])
    syms = sorted(set(syms)); cache = load()
    k = today.weekday() % 5
    every = len(sys.argv) > 1 and sys.argv[1] == 'all'
    todo = [s for s in syms if every or s not in cache or sum(map(ord, s)) % 5 == k]
    print(f'{len(syms)} sociétés, {len(cache)} déjà en cache, {len(todo)} à lire', flush=True)
    pause = [0.0]
    def one(s):
        for a in range(4):
            try:
                time.sleep(pause[0] + random.random() * 0.1)
                x = yf.Ticker(s).get_shares_full(start=start)
                pause[0] *= 0.9
                return s, change(x, today), None
            except Exception as e:
                m = str(e)
                if '429' in m or 'Too Many' in m or 'Rate' in m: pause[0] = min(pause[0] + 0.5, 3); time.sleep(20)
                else: time.sleep(1 + a)
        return s, None, 'error'
    n = ok = err = 0; t0 = time.time()
    for res in run_bounded(one, todo, workers=4, timeout=120, on_timeout=lambda s: (s, None, 'error')):
        s, v, e = res; n += 1
        if e:
            err += 1   # erreur réseau : l'ancienne valeur est conservée
            if s not in cache: cache[s] = [str(today)]
        else:
            cache[s] = [str(today)] + v if v else [str(today)]; ok += bool(v)
        if n % 1000 == 0:
            json.dump(cache, open(P, 'w'), separators=(',', ':')); print(n, f'{time.time() - t0:.0f} s', 'pause', round(pause[0], 1), flush=True)
    json.dump(cache, open(P, 'w'), separators=(',', ':'))
    vals = [value(r, str(today)) for r in cache.values()]; vals = [v for v in vals if v is not None]
    med = sorted(vals)[len(vals) // 2] if vals else None
    print(f'Nombre d\'actions : {n} lues ({ok} avec une variation sur 12 mois, {err} erreurs) en {time.time() - t0:.0f} s ; '
          f'cache {len(vals)}/{len(syms)} sociétés avec une variation valable ({len(vals) / max(len(syms), 1):.0%}), médiane {med:+.1%}' if med is not None else
          f'Nombre d\'actions : {n} lues, aucune variation valable', flush=True)
    os._exit(0)
