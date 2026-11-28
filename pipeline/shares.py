"""Historique du nombre d'actions (Yahoo) -> dilution sur 12 mois, signal de la version B (décision de Sacha du 28/11/2026).
Backtest 2014-2026 sur les comptes SEC point-in-time (research/bt_b_signals.py) : les sociétés qui émettent beaucoup d'actions font moins bien
que celles qui rachètent les leurs ; ajouté au score B, le gain progresse sur les deux périodes et pour tous les poids testés (5 à 30 %).
Rafraîchi par tranche (1/5 de la base par jour, même tranche que les fiches) ; les sociétés jamais lues le sont toutes au premier passage.
Contrôles (règle n°1) : point isolé aberrant retiré ; un saut de plus de 25 % d'un point à l'autre expliqué par une division ou un
regroupement d'actions (Yahoo, ratio à 15 % près) -> série ramenée sur la base actuelle ; sinon une forte BAISSE est écartée (les rachats sont
progressifs : test du 28/11/2026, AST SpaceMobile 382 -> 296 M en avril et Maravai 368 -> 148 M = une seule classe d'actions comptée, faux
« rachats »), une forte HAUSSE est gardée (augmentation de capital, ex. Spyre +28 % en octobre 2025) sauf au-delà de x2,5 (erreur d'échelle) ;
dernier point de moins de 400 jours ; variation entre −75 % et +300 %. En cas de doute on pénalise plutôt qu'on récompense.
Cache : ../data/shares_hist.json {symbole: [date de lecture, date du dernier point, actions, date d'il y a un an, actions, variation]}
         ([date de lecture] seul si Yahoo n'a pas de série exploitable).
Usage : python3 shares.py [all]"""
import json, os, sys, time, random, datetime as dt
import numpy as np, pandas as pd, yfinance as yf
from watchdog import run_bounded

D = '../data'; P = f'{D}/shares_hist.json'
MAX_AGE = 400        # jours : au-delà, la série est jugée trop ancienne
WIN = 60             # jours autour de la date d'il y a un an
LO, HI = -0.75, 3.0  # bornes de plausibilité de la variation

JUMP = 0.25         # saut d'un point à l'autre au-delà duquel on cherche une division d'actions (split) qui l'explique

def splits_of(sym, start):
    """Divisions / regroupements d'actions depuis `start` (Yahoo) : Series date -> ratio (2.0 = une action devient deux)."""
    h = yf.Ticker(sym).history(start=start, actions=True, auto_adjust=False)
    if h is None or not len(h) or 'Stock Splits' not in h: return pd.Series(dtype=float)
    sp = h['Stock Splits']; sp = sp[sp > 0]
    idx = pd.DatetimeIndex(sp.index); sp.index = idx.tz_localize(None) if idx.tz is not None else idx
    return sp.astype(float)

def change(x, today, get_splits=None):
    """x : série du nombre d'actions (index = dates). Renvoie ([date dernier point, actions, date il y a un an, actions, variation], motif)
    ou (None, motif). Un saut brusque (> 25 %) doit être expliqué par une division d'actions (série alors corrigée) ; sinon la valeur est
    écartée (changement de définition chez Yahoo — ex. une seule classe d'actions comptée au lieu de toutes — ou donnée douteuse)."""
    if x is None or not len(x): return None, 'empty'
    x = pd.Series(x).astype(float)
    idx = pd.DatetimeIndex(x.index)
    x.index = idx.tz_localize(None) if idx.tz is not None else idx
    x = x[~x.index.duplicated(keep='last')].sort_index().dropna(); x = x[x > 0]
    if len(x) < 2: return None, 'empty'
    t1 = x.index[-1]
    if (pd.Timestamp(today) - t1).days > MAX_AGE: return None, 'stale'
    target = t1 - pd.Timedelta(days=365)
    x = x[x.index >= target - pd.Timedelta(days=WIN + 30)]
    # point isolé aberrant (s'écarte puis revient à moins de 10 % du niveau d'avant) : retiré
    v = x.values; keep = [True] * len(v)
    for i in range(1, len(v) - 1):
        a_, b_ = v[i] / v[i - 1], v[i + 1] / v[i]
        if (abs(np.log(a_)) > np.log(1 + JUMP)) and (np.sign(np.log(a_)) != np.sign(np.log(b_))) and abs(v[i + 1] / v[i - 1] - 1) < 0.10: keep[i] = False
    xm = x[keep].copy()
    r = xm / xm.shift(1)
    steps = r[(r > 1 + JUMP) | (r < 1 / (1 + JUMP))]
    adjusted = False
    if len(steps):
        sp = get_splits() if get_splits else pd.Series(dtype=float)
        for t, ratio in steps.items():
            near = sp[(sp.index >= t - pd.Timedelta(days=90)) & (sp.index <= t + pd.Timedelta(days=30))]
            q = float(near.prod()) if len(near) else None
            if q and abs(ratio / q - 1) < 0.15: xm[xm.index < t] *= q; adjusted = True   # division d'actions : passé ramené sur la base actuelle
            elif ratio < 1: return None, 'break'      # forte baisse inexpliquée : changement de définition probable (faux rachat)
            elif ratio > 2.5: return None, 'break'    # hausse invraisemblable d'un coup : erreur d'échelle probable
            # sinon : hausse brutale = augmentation de capital (gardée, donc pénalisée)
    last = float(xm[xm.index >= t1 - pd.Timedelta(days=30)].median())
    w = xm[(xm.index >= target - pd.Timedelta(days=WIN)) & (xm.index <= target + pd.Timedelta(days=WIN))]
    if not len(w): return None, 'short'
    ago = float(w.median()); t0 = w.index[len(w) // 2]
    chg = last / ago - 1
    if not (LO < chg < HI): return None, 'implausible'
    return [str(t1.date()), last, str(t0.date()), ago, round(chg, 5)], ('split-adjusted' if adjusted else ('jump' if len(steps) else 'ok'))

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
                v, why = change(x, today, lambda: splits_of(s, start))
                pause[0] *= 0.9
                return s, v, why
            except Exception as e:
                m = str(e)
                if '429' in m or 'Too Many' in m or 'Rate' in m: pause[0] = min(pause[0] + 0.5, 3); time.sleep(20)
                else: time.sleep(1 + a)
        return s, None, 'error'
    n = ok = err = 0; t0 = time.time(); why_n = {}
    for res in run_bounded(one, todo, workers=4, timeout=120, on_timeout=lambda s: (s, None, 'error')):
        s, v, why = res; n += 1; why_n[why] = why_n.get(why, 0) + 1
        if why == 'error':
            err += 1   # erreur réseau : l'ancienne valeur est conservée
            if s not in cache: cache[s] = [str(today)]
        else:
            cache[s] = [str(today)] + v if v else [str(today), why]; ok += bool(v)
        if n % 1000 == 0:
            json.dump(cache, open(P, 'w'), separators=(',', ':')); print(n, f'{time.time() - t0:.0f} s', 'pause', round(pause[0], 1), flush=True)
    json.dump(cache, open(P, 'w'), separators=(',', ':'))
    vals = [value(r, str(today)) for r in cache.values()]; vals = [v for v in vals if v is not None]
    med = sorted(vals)[len(vals) // 2] if vals else None
    print('Motifs :', why_n, '(ok = série continue ; jump = augmentation de capital brutale, gardée ; split-adjusted = corrigée d\'une division d\'actions ; break = baisse brutale inexpliquée ou saut > x2,5, valeur écartée)', flush=True)
    print(f'Nombre d\'actions : {n} lues ({ok} avec une variation sur 12 mois, {err} erreurs) en {time.time() - t0:.0f} s ; '
          f'cache {len(vals)}/{len(syms)} sociétés avec une variation valable ({len(vals) / max(len(syms), 1):.0%}), médiane {med:+.1%}' if med is not None else
          f'Nombre d\'actions : {n} lues, aucune variation valable', flush=True)
    os._exit(0)
