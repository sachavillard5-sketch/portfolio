"""Version B du modèle de rating — calculée EN PARALLÈLE du modèle publié, sans aucun effet sur les ratings du site.
Décision de Sacha du 28/11/2026 (« lance tout ») : comparer les deux versions en conditions réelles pendant 4 à 8 semaines, puis choisir.

Pourquoi : le score actuel perd contre l'univers dans nos backtests et en réel (portefeuille modèle −20,7 % du 1/10 au 27/11/2026, univers
−8,3 %). La version B est une alternative plus simple, fondée sur des signaux bien documentés (momentum, valeur, émissions d'actions).
ATTENTION (28/11/2026, research/bt_survivorship.py) : le backtest US, construit avec les sociétés cotées aujourd'hui, est faussé par le biais
des survivants ; ses gains apparents (+4,6 / +10,3 %/an, puis +9 / +24 %/an avec la dilution) venaient surtout de ce biais. Une fois corrigé,
aucune version ne bat l'univers de façon fiable : le choix se fera sur plusieurs mois de résultats RÉELS (décision de Sacha du 28/11/2026,
sans achat de base de données). Une donnée manquante compte comme moyenne (50) : ignorer un bloc manquant classait sur le seul momentum
les sociétés sans comptes exploitables, ce qui captait justement ce biais.

Score B = 35 % momentum + 35 % valeur intrinsèque + 12,5 % dilution + 7,5 % qualité du cash + 5 % sentiment + 5 % macro ;
  valeur = DCF + multiples de pairs, SANS l'objectif des analystes (comme dans le backtest : pas d'historique du consensus) ;
  dilution = percentile sectoriel de la variation du nombre d'actions sur 12 mois (shares.py) ; graphique, technique et autres familles
  de ratios à 0 (toujours affichés sur les fiches) ; bloc manquant (valeur, dilution, cash, sentiment) = 50. Échelle : moyenne 50, écart-type 15.
Rating B : revu une fois par semaine (clôture du vendredi, ou 7 jours après la revue précédente) ; entre deux revues, il ne change
  que sur alerte comptable ou si le score B perd 15 points.
  Strong Buy : score ≥ 80, filtres comptables au vert, données vérifiées (A) · Buy : ≥ 65, conservé tant que ≥ 58 (hystérésis)
  · Hold : 45-64 · Reduce : < 45 · Sell : filtre comptable en alerte (Altman / Piotroski)
  · Short : < 30, tendance baissière jour et semaine, valeur B sous le cours, short interest < 20 % (conservé tant que < 37) — signal
    d'évitement, pas de vente à découvert (décision du 28/11/2026).
Portefeuille modèle B : 20 lignes équipondérées parmi les Buy / Strong Buy B liquides (≥ 5,5 M$ échangés par jour), score B
  décroissant ; une ligne reste tant qu'elle est Buy B et dans le top 2,9 % de l'univers (équivalent d'un top 40 sur ~1 400 sociétés) ; rebalancement à chaque revue hebdomadaire (entre deux revues, une ligne ne sort que si son rating B change : alerte
  comptable ou chute de 15 points), frais 0,10 % par aller (comme le portefeuille modèle actuel), en dollars.
  Short B : les 5 scores B les plus bas notés Short B, mêmes règles en miroir — suivi pour information, non investi.
État : ../data/track/model_b.json et snapb_<année>.json (publiés dans state/track_*.json comme le reste du track record)."""
import json, os, math, datetime as dt
import numpy as np, pandas as pd
from rating import row_wavg, block_value, pct_rank
import track

W_B = {'momentum': .35, 'value': .35, 'dilution': .125, 'cash': .075, 'sentiment': .05, 'macro': .05}
VERSION = 2               # 1 = 27/11/2026 (sans dilution, blocs manquants ignorés) ; 2 = 28/11/2026 (dilution, blocs manquants = 50)
RESET_MAX = 5             # changement de version pendant la phase de lancement (≤ 5 séances) : l'historique B repart de zéro
N_LONG, N_SHORT = 20, 5
KEEP_PCT = 0.029          # top 40 d'un univers de ~1 380 sociétés (médiane du backtest) -> même règle en centile
ADV_MIN = 5.5e6           # ~5 M€ échangés par jour
SB, ENTER, EXIT, REDUCE = 80, 65, 58, 45
SHORT_IN, SHORT_OUT = 30, 37
DROP = 15                 # chute du score B qui déclenche une revue immédiate de la ligne
COST = track.COST
START = '2026-11-27'      # première clôture prise en compte (version lancée le 28/11/2026)
CODE, DECODE = track.CODE, track.DECODE

def scores(E, RF):
    """Score B de chaque société notée (E = univers éligible du calcul du jour)."""
    X = E[E.eligible].copy() if 'eligible' in E else E.copy()
    X['target_mean'] = np.nan   # valeur sans l'objectif des analystes (comme dans le backtest)
    vb, central, exp_ret = block_value(X, RF)[:3]
    import shares
    cache = shares.load(); today = str(dt.date.today())
    dil = pd.Series({s: shares.value(cache.get(s), today) for s in X.index}, dtype=float)
    sdil = pct_rank(dil, False, X['sector'].fillna('Unknown'))      # moins de nouvelles actions = mieux (rachats en tête)
    B = pd.DataFrame({'momentum': X.b_momentum, 'value': vb, 'dilution': sdil, 'cash': X.f_cash, 'sentiment': X.b_sentiment, 'macro': X.b_macro})
    cov = B.notna().mul(pd.Series(W_B)).sum(axis=1) / sum(W_B.values())   # part du score fondée sur des données réelles
    for c in ('value', 'dilution', 'cash', 'sentiment'): B[c] = B[c].fillna(50.0)   # manquant = moyenne (pas d'avantage aux sociétés sans données)
    raw, _ = row_wavg(B, W_B)
    raw = raw.where(B.momentum.notna())
    z = (raw - raw.mean()) / raw.std()
    out = pd.DataFrame({'score_b': (50 + 15 * z).clip(0, 100), 'value_b': vb, 'exp_ret_b': exp_ret, 'cov_b': cov, 'dilution': dil, 'dilution_pct': sdil})
    out['pct_b'] = out.score_b.rank(pct=True)
    return out

def _known(f):
    """Filtre comptable connu (True / False) ; None si non calculé (hors univers serré)."""
    if f is None or (isinstance(f, float) and np.isnan(f)): return None
    return bool(f)

def rule(s, r, prev):
    """Rating B d'une société (s = score B, r = ligne de E, prev = rating B précédent)."""
    if s is None or not np.isfinite(s): return 'Not rated'
    f = _known(r.get('filters_ok'))
    if f is False: return 'Sell'
    si = r.get('short_pct'); si = 0 if si is None or not np.isfinite(si) else si
    er = r.get('exp_ret_b')
    if prev == 'Short' and s < SHORT_OUT and r.get('trend_w') == 'Bearish' and si < 0.20: return 'Short'
    if s < SHORT_IN and r.get('trend_d') == 'Bearish' and r.get('trend_w') == 'Bearish' and si < 0.20 and er is not None and np.isfinite(er) and er < 0:
        return 'Short'
    if s >= SB and f is True and r.get('reliability') == 'A': return 'Strong Buy'
    if s >= ENTER or (prev in ('Strong Buy', 'Buy') and s >= EXIT): return 'Buy'
    if s < REDUCE: return 'Reduce'
    return 'Hold'

def _load(name, default): return track._load(name, default)
def _save(name, obj): track._save(name, obj)
_f = track._f

def _snapshot(date, R):
    """Photo hebdomadaire des ratings et scores B, prise le même jour que celle du modèle actuel (pour comparer les deux, cohorte par cohorte)."""
    y = date[:4]
    A = _load(f'snap_{y}.json', {'dates': []})
    if date not in A['dates']: return False
    S = _load(f'snapb_{y}.json', {'syms': [], 'dates': [], 'rating': [], 'score': []})
    if date in S['dates']: return False
    idx = {s: i for i, s in enumerate(S['syms'])}
    for s in R:
        if s not in idx: idx[s] = len(S['syms']); S['syms'].append(s)
    n = len(S['syms']); rt = ['.'] * n; sc = [None] * n
    for s, (code, score) in R.items(): rt[idx[s]] = code; sc[idx[s]] = score
    S['dates'].append(date); S['rating'].append(''.join(rt)); S['score'].append(sc)
    _save(f'snapb_{y}.json', S); return True

def snapshots_b():
    """Photos du modèle actuel (cours, devises) dont le rating et le score sont remplacés par ceux de la version B du même jour."""
    A = dict(track.snapshots()); out = []
    if not os.path.isdir(track.TD): return out
    for f in sorted(os.listdir(track.TD)):
        if not f.startswith('snapb_'): continue
        S = _load(f, None)
        for k, d in enumerate(S['dates']):
            if d not in A: continue
            n = len(S['rating'][k])
            b = pd.DataFrame({'rating': list(S['rating'][k]), 'score': S['score'][k]}, index=S['syms'][:n])
            b = b[b.rating != '.']
            a = A[d].drop(columns=['rating', 'score']).join(b, how='inner')
            out.append((d, a))
    return sorted(out, key=lambda x: x[0])

def _ret(hold, P0, P1, sign=1):
    r = [P1[s] / P0[s] - 1 for s in hold if P0.get(s) and P1.get(s)]
    return sign * float(np.mean(np.clip(r, -0.95, 3))) if r else 0.0

def _select(cur, held, side, sc, E):
    """Lignes du portefeuille B à la revue : on garde, puis on complète par score B (décroissant pour le long, croissant pour le short)."""
    ok_r = ('Strong Buy', 'Buy') if side == 'long' else ('Short',)
    N = N_LONG if side == 'long' else N_SHORT
    pct = sc.pct_b
    inb = (lambda s: pct.get(s, 0) >= 1 - KEEP_PCT) if side == 'long' else (lambda s: pct.get(s, 1) <= KEEP_PCT)
    keep = [s for s in held if cur.get(s, ('N',))[0] in [CODE[x] for x in ok_r] and inb(s)]
    cand = [s for s, v in cur.items() if v[0] in [CODE[x] for x in ok_r] and s not in keep and s in E.index and (E.at[s, 'adv_usd'] or 0) >= ADV_MIN]
    cand = sorted(cand, key=lambda s: sc.at[s, 'score_b'], reverse=(side == 'long'))
    return keep + cand[:max(0, N - len(keep))]

def _days(date): return (dt.date.fromisoformat(date) - dt.date.fromisoformat(START)).days
def _day(n): return str(dt.date.fromisoformat(START) + dt.timedelta(days=int(n)))

def _unpack_r(R):
    """Ratings B stockés en colonnes (compact) -> {sym: [code, score B à la dernière revue, depuis (jours après START)]}."""
    R = R or {'syms': [], 'code': '', 'score': [], 'since': []}
    return {s: [R['code'][i], R['score'][i], R['since'][i]] for i, s in enumerate(R['syms'])}

def _pack_r(cur):
    syms = sorted(cur)
    return {'syms': syms, 'code': ''.join(cur[s][0] for s in syms), 'score': [cur[s][1] for s in syms], 'since': [cur[s][2] for s in syms]}

def update(date, E, RF, snap, fx, names=None, port_syms=(), ratings_a=None):
    """date : clôture des cours ; E : univers noté du jour (build_state) ; snap : DataFrame (rating, score, price, ccy) du modèle actuel ;
    fx : {devise: dollars par unité}. Retourne le bloc « b » de track.json.
    Une relance le même jour (après un contrôle en échec) repart de l'état de la veille : rien n'est compté deux fois."""
    names = names or {}
    sc = scores(E, RF)
    X = E.join(sc, how='inner')
    ST = _load('model_b.json', None)
    d = dt.date.fromisoformat(date)
    if ST is not None and ST.get('version', 1) != VERSION:
        if len(ST['dates']) <= RESET_MAX:   # lancement : l'historique repart de zéro avec la nouvelle définition (photos B comprises)
            print('INFO version B : passage à la version', VERSION, '— historique de', len(ST['dates']), 'séance(s) remis à zéro')
            for f in (os.listdir(track.TD) if os.path.isdir(track.TD) else []):
                if f.startswith('snapb_'): os.remove(os.path.join(track.TD, f))
            ST = None
        else:
            ST.setdefault('changes', []).append({'date': date, 'text': f'version {VERSION}'})
    if ST is None:
        ST = {'start': date, 'dates': [], 'long': [], 'short': [], 'ls': [], 'r': None, 'reviews': [], 'hold_long': [], 'hold_short': [],
              'last_px': {}, 'turnover': [], 'events': [], 'cost': COST, 'weights': W_B}
    ST['version'] = VERSION; ST['weights'] = W_B
    if ST['dates'] and date < ST['dates'][-1]:
        print('ATTENTION version B : cours du', date, 'plus anciens que le dernier point', ST['dates'][-1], '— état inchangé')
        return export(ST, X, sc, names, port_syms, ratings_a or {})
    if ST['dates'] and date == ST['dates'][-1] and ST.get('undo'):   # relance du même jour : retour à l'état de la veille
        U = ST['undo']
        ST.update(r=U['r'], hold_long=U['hold_long'], hold_short=U['hold_short'], last_px=U['last_px'])
        ST['reviews'] = ST['reviews'][:U['n_reviews']]; ST['events'] = ST['events'][:U['n_events']]; ST['turnover'] = ST['turnover'][:U['n_turn']]
        for k in ('dates', 'long', 'short', 'ls'): ST[k] = ST[k][:-1]
    ST['undo'] = {'r': ST['r'], 'hold_long': ST['hold_long'], 'hold_short': ST['hold_short'], 'last_px': ST['last_px'],
                  'n_reviews': len(ST['reviews']), 'n_events': len(ST['events']), 'n_turn': len(ST['turnover'])}
    last_rev = ST['reviews'][-1] if ST['reviews'] else None
    review = last_rev is None or d.weekday() == 4 or (d - dt.date.fromisoformat(last_rev)).days >= 7
    prev = _unpack_r(ST['r'])
    cur = {}
    for s, r in X.iterrows():
        s_b = r.score_b; si = None if not np.isfinite(s_b) else int(round(s_b))
        p = prev.get(s); p_name = DECODE.get(p[0]) if p else None
        if review or p is None:
            code = CODE[rule(s_b, r, p_name)]; cur[s] = [code, si, p[2] if p and p[0] == code else _days(date)]
            continue
        # entre deux revues : seulement alerte comptable ou chute de 15 points
        code = p[0]; why = None
        if _known(r.get('filters_ok')) is False and code != 'L': why = 'accounting alert'
        elif p[1] is not None and si is not None and s_b <= p[1] - DROP: why = f'score B down {p[1] - s_b:.0f} points since the weekly review'
        if why:
            nc = CODE[rule(s_b, r, p_name)]
            cur[s] = [nc, si, p[2] if nc == code else _days(date)]
            if nc != code: ST['events'].append({'date': date, 'sym': s, 'from': DECODE[code], 'to': DECODE[nc], 'why': why})
        else:
            cur[s] = p
    if not review:   # ligne en portefeuille absente du calcul du jour (trou de données) : gardée telle quelle jusqu'à la revue suivante
        for s in set(ST['hold_long']) | set(ST['hold_short']):
            if s not in cur and s in prev: cur[s] = prev[s]
    ST['events'] = ST['events'][-300:]
    prices = {s: _f(track.usd(r['price'], r['ccy'], fx)) for s, r in snap.iterrows() if pd.notna(r['price'])}   # même arrondi que last_px
    rl = _ret(ST['hold_long'], ST['last_px'], prices) if ST['dates'] else 0.0
    rs = _ret(ST['hold_short'], ST['last_px'], prices, -1) if ST['dates'] else 0.0
    old_l, old_s = list(ST['hold_long']), list(ST['hold_short'])
    if review:
        hl, hs = _select(cur, old_l, 'long', sc, X), _select(cur, old_s, 'short', sc, X)
        ST['reviews'].append(date)
    else:   # sortie immédiate seulement si le rating B a changé entre deux revues (alerte comptable, chute de 15 points) ; place libre jusqu'à la revue
        hl = [s for s in old_l if cur.get(s, ('N',))[0] in ('S', 'B')]; hs = [s for s in old_s if cur.get(s, ('N',))[0] == 'X']
    tl = (1 - len(set(old_l) & set(hl)) / max(len(hl), 1)) if old_l else (1.0 if hl else 0.0)
    ts = (1 - len(set(old_s) & set(hs)) / max(len(hs), 1)) if old_s else (1.0 if hs else 0.0)
    if not ST['dates']: ST['dates'] = [date]; ST['long'] = [100.0]; ST['short'] = [100.0]; ST['ls'] = [100.0]
    else:
        rl -= 2 * COST * tl; rs -= 2 * COST * ts
        ST['dates'].append(date); ST['long'].append(ST['long'][-1] * (1 + rl)); ST['short'].append(ST['short'][-1] * (1 + rs))
        ST['ls'].append(ST['ls'][-1] * (1 + (rl + rs) / 2))
    if tl or ts: ST['turnover'].append({'date': date, 'long': round(tl, 4), 'short': round(ts, 4), 'n_long': len(hl), 'n_short': len(hs)})
    ST['hold_long'], ST['hold_short'] = hl, hs
    ST['last_px'] = {s: _f(prices.get(s)) for s in set(hl) | set(hs) if prices.get(s)}
    ST['r'] = _pack_r(cur)
    _save('model_b.json', ST)
    _snapshot(date, {s: (v[0], v[1]) for s, v in cur.items()})
    return export(ST, X, sc, names, port_syms, ratings_a or {})

def _stats(dates, v):
    if len(dates) < 2: return None
    v = np.array(v, dtype=float); r = v[1:] / v[:-1] - 1
    days = (dt.date.fromisoformat(dates[-1]) - dt.date.fromisoformat(dates[0])).days
    return {'total': float(v[-1] / v[0] - 1), 'ann': float((v[-1] / v[0]) ** (365 / days) - 1) if days >= 90 else None,
            'vol': float(r.std() * np.sqrt(252)) if len(r) > 20 else None, 'mdd': float((v / np.maximum.accumulate(v) - 1).min())}

def export(ST, X, sc, names, port_syms, ratings_a):
    """Bloc affiché sur le site : courbes rebasées à 100 au départ de la version B (modèle actuel et indices sur les mêmes dates)."""
    import bisect
    M = _load('model.json', {'dates': []})
    ref = {}
    for k in ['long', 'UNIV'] + list(track.BENCH):
        if k not in M or not ST['dates']: continue
        ix = [bisect.bisect_right(M['dates'], d) - 1 for d in ST['dates']]   # dernier point du modèle actuel à la date (ou avant)
        if min(ix) < 0: continue
        xs = [M[k][i] for i in ix]
        ref['A' if k == 'long' else k] = [round(100 * x / xs[0], 3) for x in xs]
    stats = {k: _stats(ST['dates'], ST[k]) for k in ('long', 'short', 'ls')}
    stats.update({k: _stats(ST['dates'], v) for k, v in ref.items()})
    cur = _unpack_r(ST['r'])
    sb = lambda s: _f(sc.score_b.get(s), 3) if _f(sc.score_b.get(s)) is not None else (cur[s][1] if s in cur else None)   # repli : score de la revue
    line = lambda s: {'sym': s, 'name': names.get(s, s), 'score_b': sb(s), 'rating_b': DECODE.get(cur.get(s, ('N',))[0]),
                      'rating_a': ratings_a.get(s), 'since_b': _day(cur[s][2]) if s in cur else None, 'score_a': _f(X.score.get(s), 3) if s in X.index else None,
                      'zone': X.zone.get(s) if s in X.index else None, 'sector': X.sector.get(s) if s in X.index else None}
    dist = pd.Series([DECODE[v[0]] for v in cur.values()]).value_counts().to_dict()
    snaps = snapshots_b()
    by_b = track.by_rating(snaps) if snaps else {}
    hl = sorted(ST['hold_long'], key=lambda s: -(sc.score_b.get(s) if np.isfinite(sc.score_b.get(s, np.nan)) else -1))
    same = sorted(set(ST['hold_long']) & {s for s, r in ratings_a.items() if r in ('Strong Buy', 'Buy')})
    last_rev = ST['reviews'][-1] if ST['reviews'] else None
    nxt = None
    if last_rev:
        t = dt.date.fromisoformat(last_rev) + dt.timedelta(days=1)
        while t.weekday() != 4: t += dt.timedelta(days=1)
        nxt = str(t)
    return {'start': ST['start'], 'asof': ST['dates'][-1] if ST['dates'] else None, 'dates': ST['dates'],
            **{k: [round(x, 3) for x in ST[k]] for k in ('long', 'short', 'ls')}, 'ref': ref, 'stats': stats,
            'holdings': {'long': [line(s) for s in hl], 'short': [line(s) for s in ST['hold_short']]},
            'portfolio': [line(s) for s in port_syms if s in cur], 'distribution': dist, 'by_rating': by_b,
            'events': ST['events'][-30:][::-1], 'last_review': last_rev, 'next_review': nxt, 'n_both': len(same),
            'weights': W_B, 'version': ST.get('version', VERSION),
            'coverage': {'dilution': round(float(sc.dilution.notna().mean()), 3), 'value': round(float(sc.value_b.notna().mean()), 3)},
            'dilution': {s: _f(sc.dilution.get(s), 3) for s in list(ST['hold_long']) + list(ST['hold_short']) + list(port_syms) if s in sc.index},
            'rules': {'strong_buy': SB, 'buy_enter': ENTER, 'buy_keep': EXIT, 'reduce': REDUCE, 'short_enter': SHORT_IN,
                                       'short_keep': SHORT_OUT, 'drop': DROP, 'n_long': N_LONG, 'n_short': N_SHORT, 'keep_pct': KEEP_PCT, 'adv_min_usd': ADV_MIN},
            'method': ('Version B runs alongside the published model and changes nothing on the site until Sacha chooses. Score B = 35% momentum + '
                       '35% intrinsic value (DCF and peer multiples only, without analyst targets) + 12.5% share dilution (12-month change in the number '
                       'of shares: buybacks rank high, heavy issuers low) + 7.5% cash quality + 5% sentiment + 5% macro; chart, technical and the other '
                       'ratio families weigh 0. Ratings B are reviewed once a week (Friday close); in between they change only on an accounting alert or '
                       'a 15-point score drop. Strong Buy ≥ 80 (filters green, verified data) · Buy ≥ 65, kept while ≥ 58 · Hold 45-64 · Reduce < 45 · '
                       'Sell = accounting alert · Short < 30 with a daily and weekly downtrend (kept while < 37), an avoid signal, not a short sale. '
                       'Model portfolio B: 20 equal-weight Buy B stocks trading at least $5.5M a day, highest score first; a line stays while it is '
                       'Buy B and in the top 2.9% of the universe; rebalanced weekly (in between, a line leaves only if its rating B changes), 0.10% '
                       'cost per trade, in US dollars. Short B: the 5 lowest Short B scores, same rules mirrored, tracked for information only. '
                       'A missing block (no usable accounts, no share history) counts as average (50), so stocks without data get no edge. '
                       'Why a live test: our US backtest uses the companies listed today, so the failures of 2014-2026 are missing (survivorship bias); '
                       'it flattered version B and cannot decide. The choice will be made on several months of live results. Version 2 since 28 Nov 2026. '
                       'Live record since ' + ST['start'] + ' (no backfill).')}
