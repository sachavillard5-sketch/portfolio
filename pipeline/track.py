"""Track record des recommandations (mesure en conditions réelles, hors échantillon).
Trois suivis, mis à jour à chaque calcul des ratings :
  1. Portefeuilles modèles : top 10 idées d'achat (long) et top 5 shorts, équipondérés, rebalancés à chaque calcul,
     frais de 0,10 % par aller, en dollars — comparés au marché mondial (ACWI), au S&P 500 (SPY), au Nasdaq 100 (QQQ) et à notre univers équipondéré.
  2. Chaque recommandation : entrée à la clôture du jour de la reco, objectif, stop ; clôture quand l'objectif ou le stop est
     touché (en clôture), quand le rating change, ou après 12 mois.
  3. Performance par rating sur toute la base : photo hebdomadaire de tous les ratings, rendement à 1, 3, 6 et 12 mois de chaque
     catégorie (Strong Buy, Buy, Hold, Reduce, Sell, Short) comparé à la moyenne de l'univers, taux de réussite, IC (corrélation de rang).
État conservé dans ../data/track/ (publié dans state/ du site)."""
import json, os, datetime as dt, math
import numpy as np, pandas as pd

TD = '../data/track'
# 'R' = Reduce (avant le 3/10/2026 : ancien niveau « Reduce / Sell », qui regroupait Reduce et Sell) ; 'L' = Sell (depuis le 3/10/2026)
CODE = {'Strong Buy': 'S', 'Buy': 'B', 'Hold': 'H', 'Reduce': 'R', 'Sell': 'L', 'Short': 'X', 'Not rated': 'N'}
DECODE = {v: k for k, v in CODE.items()}
COST = 0.001          # frais par aller (0,10 %)
HORIZONS = {'1M': 30, '3M': 91, '6M': 182, '12M': 365}
BENCH = {'ACWI': 'MSCI ACWI (world, USD)', 'SPY': 'S&P 500 (USD)', 'QQQ': 'Nasdaq 100 (USD)'}  # SPY ajouté le 3/10/2026 (demande de Sacha)
SWITCH = '2026-12-03'   # bascule sur le modèle B offensif : ses recommandations n'ont ni stop ni objectif de sortie (sortie = perte du rating Buy)

def _load(name, default):
    p = f'{TD}/{name}'
    return json.load(open(p)) if os.path.exists(p) else default

def _save(name, obj):
    os.makedirs(TD, exist_ok=True)
    json.dump(obj, open(f'{TD}/{name}', 'w'), separators=(',', ':'), default=lambda o: None if isinstance(o, float) and not math.isfinite(o) else str(o))

def _f(x, nd=6):
    try:
        x = float(x); return float(f'{x:.{nd}g}') if math.isfinite(x) else None
    except Exception: return None

def bench_closes(start):
    import yfinance as yf
    px = yf.download(list(BENCH), start=start, auto_adjust=True, progress=False)['Close']
    px.index = pd.to_datetime(px.index).tz_localize(None)
    return px.ffill()

def _bpx(B, date, k):
    s = B[k].dropna(); s = s[s.index <= pd.Timestamp(date)]
    return float(s.iloc[-1]) if len(s) else None

def usd(price, ccy, fx):
    r = fx.get(ccy) if ccy else None
    return price * r if (price is not None and r) else None

# ---------------------------------------------------------------- 3. photos hebdomadaires de toute la base
def add_snapshot(date, snap, fx, force=False):
    """snap : DataFrame indexé par symbole, colonnes rating, score, price, ccy (univers noté)."""
    y = date[:4]; S = _load(f'snap_{y}.json', {'syms': [], 'ccy': [], 'dates': [], 'rating': [], 'score': [], 'price': [], 'fx': []})
    all_dates = sorted(sum((_load(f, {'dates': []})['dates'] for f in os.listdir(TD) if f.startswith('snap_')), [])) if os.path.isdir(TD) else []
    last = all_dates[-1] if all_dates else None
    d = dt.date.fromisoformat(date)
    take = force or last is None or (date not in all_dates and (d.weekday() == 4 or (d - dt.date.fromisoformat(last)).days >= 7))
    if not take: return False
    idx = {s: i for i, s in enumerate(S['syms'])}
    for s in snap.index:
        if s not in idx: idx[s] = len(S['syms']); S['syms'].append(s); S['ccy'].append(snap.at[s, 'ccy'])
    n = len(S['syms']); rt = ['.'] * n; sc = [None] * n; pr = [None] * n
    for s, r in snap.iterrows():
        i = idx[s]; rt[i] = CODE.get(r['rating'], 'N'); sc[i] = None if pd.isna(r['score']) else int(round(r['score'])); pr[i] = _f(r['price'])
    S['dates'].append(date); S['rating'].append(''.join(rt)); S['score'].append(sc); S['price'].append(pr); S['fx'].append({k: _f(v) for k, v in fx.items()})
    _save(f'snap_{y}.json', S); return True

def snapshots():
    out = []
    if not os.path.isdir(TD): return out
    for f in sorted(os.listdir(TD)):
        if not f.startswith('snap_'): continue
        S = _load(f, None)
        for k, d in enumerate(S['dates']):
            n = len(S['rating'][k])
            df = pd.DataFrame({'rating': list(S['rating'][k]), 'score': S['score'][k], 'price': S['price'][k], 'ccy': S['ccy'][:n]}, index=S['syms'][:n])
            df = df[df.rating != '.']
            df['usd'] = [usd(p, c, S['fx'][k]) for p, c in zip(df.price, df.ccy)]
            out.append((d, df))
    return sorted(out, key=lambda x: x[0])

def by_rating(snaps=None):
    """Rendement en dollars de chaque catégorie de rating vs moyenne de l'univers, pour chaque horizon (cohortes hebdomadaires).
    snaps : photos à utiliser (par défaut celles du modèle publié ; model_b.py passe celles de la version B)."""
    snaps = snapshots() if snaps is None else snaps; res = {}
    for h, days in HORIZONS.items():
        cohorts = []
        for k, (d0, a) in enumerate(snaps):
            t = dt.date.fromisoformat(d0) + dt.timedelta(days=days)
            nxt = [(d1, b) for d1, b in snaps[k + 1:] if dt.date.fromisoformat(d1) >= t and (dt.date.fromisoformat(d1) - t).days <= 10]
            if not nxt: continue
            d1, b = nxt[0]
            j = a[['rating', 'score', 'usd']].join(b[['usd']], rsuffix='_1', how='inner').dropna(subset=['usd', 'usd_1'])
            j = j[(j.usd > 0) & (j.usd_1 > 0)]
            j['ret'] = (j.usd_1 / j.usd - 1).clip(-0.95, 3)  # bornes contre une erreur de donnée isolée
            if len(j) < 200: continue
            avg, med = j.ret.mean(), j.ret.median()
            row = {'from': d0, 'to': d1, 'n': int(len(j)), 'universe': float(avg)}
            for code, name in DECODE.items():
                g = j[j.rating == code]
                if len(g): row[name] = {'n': int(len(g)), 'ret': float(g.ret.mean()), 'excess': float(g.ret.mean() - avg), 'hit': float((g.ret > med).mean())}
            sc = j.dropna(subset=['score'])
            row['ic'] = float(sc.score.rank().corr(sc.ret.rank())) if len(sc) > 50 else None
            cohorts.append(row)
        if not cohorts: res[h] = {'cohorts': 0}; continue
        agg = {'cohorts': len(cohorts), 'first': cohorts[0]['from'], 'last': cohorts[-1]['from'],
               'ic_mean': float(np.nanmean([c['ic'] for c in cohorts if c.get('ic') is not None])) if any(c.get('ic') is not None for c in cohorts) else None}
        for name in CODE:
            xs = [c[name] for c in cohorts if name in c]
            if xs: agg[name] = {'cohorts': len(xs), 'stocks_avg': float(np.mean([x['n'] for x in xs])), 'ret': float(np.mean([x['ret'] for x in xs])),
                                'excess': float(np.mean([x['excess'] for x in xs])), 'hit': float(np.mean([x['hit'] for x in xs]))}
        agg['latest'] = cohorts[-1]; res[h] = agg
    return res

# ---------------------------------------------------------------- 1. portefeuilles modèles
def update_model(date, prices_usd, long_syms, short_syms, B):
    """prices_usd : {sym: prix en dollars} pour tout l'univers à la date ; long_syms / short_syms : listes du jour."""
    M = _load('model.json', None)
    bench = {k: _bpx(B, date, k) for k in BENCH}
    if M is None:
        M = {'start': date, 'dates': [date], 'long': [100.0], 'short': [100.0], 'ls': [100.0], 'UNIV': [100.0], **{k: [100.0] for k in BENCH},
             'bench_px': {date: bench}, 'hold_long': {}, 'hold_short': {}, 'last_px': {}, 'turnover': [], 'cost': COST}
    if M is not None:
        # benchmark ajouté après le départ (SPY, 3/10/2026) : historique reconstruit sur les dates déjà enregistrées
        for k in BENCH:
            if k not in M:
                p0 = _bpx(B, M['dates'][0], k)
                M[k] = [100.0 * _bpx(B, d, k) / p0 if (p0 and _bpx(B, d, k)) else 100.0 for d in M['dates']]
                for d in M['dates']: M['bench_px'].setdefault(d, {})[k] = _bpx(B, d, k)
    if M is not None and date > M['dates'][-1]:
        P0, P1 = M['last_px'], prices_usd
        def ret(h, sign=1):
            if not h: return 0.0
            r = [(P1[s] / P0[s] - 1) for s in h if P0.get(s) and P1.get(s)]
            return sign * float(np.mean(np.clip(r, -0.95, 3))) if r else 0.0
        common = [s for s in P1 if P0.get(s) and P1.get(s)]
        ru = float(np.mean(np.clip([P1[s] / P0[s] - 1 for s in common], -0.95, 3))) if common else 0.0
        rl, rs = ret(M['hold_long']), ret(M['hold_short'], -1)
        # frais de rotation (sur la part du portefeuille qui change)
        tl = 1 - len(set(M['hold_long']) & set(long_syms)) / max(len(long_syms), 1) if M['hold_long'] else 1.0
        ts = 1 - len(set(M['hold_short']) & set(short_syms)) / max(len(short_syms), 1) if M['hold_short'] else 1.0
        rl -= 2 * COST * tl; rs -= 2 * COST * ts
        b0 = M['bench_px'].get(M['dates'][-1], {})
        M['dates'].append(date); M['long'].append(M['long'][-1] * (1 + rl)); M['short'].append(M['short'][-1] * (1 + rs))
        M['ls'].append(M['ls'][-1] * (1 + (rl + rs) / 2)); M['UNIV'].append(M['UNIV'][-1] * (1 + ru))
        for k in BENCH:
            M[k].append(M[k][-1] * (bench[k] / b0[k]) if bench.get(k) and b0.get(k) else M[k][-1])
        M['bench_px'][date] = bench; M['turnover'].append({'date': date, 'long': tl, 'short': ts})
    M['hold_long'] = {s: 1 / len(long_syms) for s in long_syms} if long_syms else {}
    M['hold_short'] = {s: 1 / len(short_syms) for s in short_syms} if short_syms else {}
    M['last_px'] = {s: _f(p) for s, p in prices_usd.items() if p}
    _save('model.json', M); return M

def model_stats(M):
    out = {}
    if len(M['dates']) < 2: return out
    days = (dt.date.fromisoformat(M['dates'][-1]) - dt.date.fromisoformat(M['dates'][0])).days
    for k in ['long', 'short', 'ls', 'UNIV'] + list(BENCH):
        v = np.array(M[k]); r = v[1:] / v[:-1] - 1
        out[k] = {'total': float(v[-1] / v[0] - 1), 'ann': float((v[-1] / v[0]) ** (365 / days) - 1) if days >= 90 else None,
                  'vol': float(r.std() * np.sqrt(252)) if len(r) > 20 else None, 'mdd': float((v / np.maximum.accumulate(v) - 1).min())}
    return out

# ---------------------------------------------------------------- 2. chaque recommandation
def update_recos(date, snap, cards, fx, B):
    """cards : liste de dicts (sym, name, rating, price, ccy, target, stop, t1) — recommandations publiées du jour."""
    R = _load('recos.json', {'open': [], 'closed': []})
    bench = _bpx(B, date, 'ACWI')
    open_keys = {(o['sym'], o['side']) for o in R['open']}
    for c in cards:
        side = 'short' if c['rating'] == 'Short' else 'long'
        if (c['sym'], side) in open_keys or c.get('price') is None: continue
        R['open'].append({'id': f"{date}-{c['sym']}-{side}", 'sym': c['sym'], 'name': c['name'], 'side': side, 'rating': c['rating'], 'date': date,
                          'entry': _f(c['price']), 'ccy': c['ccy'], 'fx_entry': _f(fx.get(c['ccy'])), 'target': _f(c.get('target')),
                          'stop': _f(c.get('stop')), 't1': _f(c.get('t1')), 'bench_entry': _f(bench), 'last': _f(c['price']), 'last_date': date, 'missing': 0})
        open_keys.add((c['sym'], side))
    still = []
    for o in R['open']:
        if o['date'] == date: still.append(o); continue
        px = snap.at[o['sym'], 'price'] if o['sym'] in snap.index else None
        rating = snap.at[o['sym'], 'rating'] if o['sym'] in snap.index else None
        reason = None
        if px is None or not np.isfinite(px):
            o['missing'] += 1
            if o['missing'] >= 10: reason = 'no longer covered (data unavailable)'
        else:
            o['last'] = _f(px); o['last_date'] = date; o['missing'] = 0
            long = o['side'] == 'long'
            levels = o['date'] < SWITCH   # stop et objectif : seulement pour les recommandations de l'ancien modèle
            if levels and o.get('stop') and ((long and px <= o['stop']) or (not long and px >= o['stop'])): reason = 'stop hit'
            elif levels and o.get('target') and ((long and px >= o['target']) or (not long and px <= o['target'])): reason = 'target reached'
            elif (long and rating not in ('Strong Buy', 'Buy')) or (not long and rating != 'Short'): reason = f'rating changed to {rating}'
            elif (dt.date.fromisoformat(date) - dt.date.fromisoformat(o['date'])).days >= 365: reason = '12-month horizon reached'
        if reason:
            o.update(_perf(o, fx, bench)); o['exit_date'] = o['last_date']; o['exit'] = o['last']; o['reason'] = reason; R['closed'].append(o)
        else:
            still.append(o)
    R['open'] = still
    for o in R['open']: o.update(_perf(o, fx, bench))
    _save('recos.json', R); return R

def _perf(o, fx, bench):
    r_loc = (o['last'] / o['entry'] - 1) if o.get('entry') and o.get('last') else None
    fxr = (_f(fx.get(o['ccy'])) / o['fx_entry']) if fx.get(o['ccy']) and o.get('fx_entry') else 1.0   # même arrondi qu'à l'entrée (sinon bruit de 1e-7)
    r_usd = ((1 + r_loc) * fxr - 1) if r_loc is not None else None
    if o['side'] == 'short' and r_usd is not None: r_usd = -r_usd; r_loc = -r_loc
    b = (_f(bench) / o['bench_entry'] - 1) if bench and o.get('bench_entry') else None
    days = (dt.date.fromisoformat(o['last_date']) - dt.date.fromisoformat(o['date'])).days
    return {'ret_local': _f(r_loc), 'ret_usd': _f(r_usd), 'bench_ret': _f(b), 'excess': _f(r_usd - b) if (r_usd is not None and b is not None and o['side'] == 'long') else None, 'days': days}

def reco_stats(R):
    def st(xs):
        r = [x['ret_usd'] for x in xs if x.get('ret_usd') is not None]
        if not r: return {'n': 0}
        w = [x for x in r if x > 0]; l = [x for x in r if x <= 0]
        ex = [x['excess'] for x in xs if x.get('excess') is not None]
        return {'n': len(r), 'hit': len(w) / len(r), 'avg': float(np.mean(r)), 'avg_win': float(np.mean(w)) if w else None, 'avg_loss': float(np.mean(l)) if l else None,
                'win_loss': float(np.mean(w) / abs(np.mean(l))) if w and l and np.mean(l) != 0 else None, 'excess': float(np.mean(ex)) if ex else None,
                'days': float(np.mean([x['days'] for x in xs]))}
    return {'closed': st(R['closed']), 'open': st(R['open']), 'closed_long': st([x for x in R['closed'] if x['side'] == 'long']),
            'closed_short': st([x for x in R['closed'] if x['side'] == 'short']),
            'reasons': pd.Series([x['reason'] for x in R['closed']]).value_counts().to_dict() if R['closed'] else {}}

def log_change(date, text):
    """Journal des changements du modèle de rating (affiché sur le site) : un track record honnête dit quand la méthode a changé."""
    M = _load('model.json', None)
    if M is None: return False
    M.setdefault('changes', [])
    if not any(c['date'] == date and c['text'] == text for c in M['changes']): M['changes'].append({'date': date, 'text': text})
    _save('model.json', M); return True

# ---------------------------------------------------------------- point d'entrée
def update(date, snap, fx, long_cards, short_cards, extra_cards=(), names=None):
    """date : date de clôture des cours ; snap : DataFrame (rating, score, price, ccy) de l'univers noté ; fx : {devise: dollars par unité}."""
    B = bench_closes(start='2026-09-01')
    add_snapshot(date, snap, fx)
    prices_usd = {s: usd(r['price'], r['ccy'], fx) for s, r in snap.iterrows() if pd.notna(r['price'])}
    M = update_model(date, prices_usd, [c['sym'] for c in long_cards], [c['sym'] for c in short_cards], B)
    seen = set(); cards = []
    for c in list(long_cards) + list(short_cards) + list(extra_cards):
        if c['sym'] not in seen: seen.add(c['sym']); cards.append(c)
    R = update_recos(date, snap, cards, fx, B)
    names = names or {}
    hold = lambda h: [{'sym': s, 'name': names.get(s, s), 'weight': w} for s, w in h.items()]
    rebase = lambda v: [round(x, 3) for x in v]
    return {'asof': date, 'start': M['start'], 'model': {'dates': M['dates'], **{k: rebase(M[k]) for k in ['long', 'short', 'ls', 'UNIV'] + list(BENCH)}},
            'model_stats': model_stats(M), 'holdings': {'long': hold(M['hold_long']), 'short': hold(M['hold_short'])},
            'recos': {'open': sorted(R['open'], key=lambda x: x['date'], reverse=True), 'closed': sorted(R['closed'], key=lambda x: x.get('exit_date', ''), reverse=True)[:500]},
            'reco_stats': reco_stats(R), 'by_rating': by_rating(), 'bench_names': BENCH, 'cost': COST, 'model_changes': M.get('changes', []),
            'method': ('Model portfolios: equal-weight top 10 buy ideas (long) and the 5 stocks to avoid (tracked as if shorted, not traded), at the closing '
                       'price, 0.10% cost per trade, in US dollars — since 3 Dec 2026 they follow model B offensive (10 large liquid Buy stocks, reviewed weekly); '
                       'before, the former model (rebalanced at every update). Recommendations: entry at the close of the recommendation day; since 3 Dec 2026 '
                       'closed when the stock loses its Buy rating or after 12 months (no stop or target); earlier ones also closed at their target or stop. Ratings: weekly photo of every rating in the universe; USD return of each rating '
                       'group vs the universe average over 1, 3, 6 and 12 months; hit rate = share of stocks beating the universe median; IC = rank correlation '
                       'between the score and the next return. Live record since ' + M['start'] + ' (no backfill).')}
