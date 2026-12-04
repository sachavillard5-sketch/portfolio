"""Modèle B offensif — MODÈLE PUBLIÉ depuis le 3/12/2026 (décision de Sacha : « on part sur la version B offensive »).
Il remplace, pour le rating affiché partout sur le site, l'ancien modèle (rating.py / scoring.py), qui reste calculé et suivi en parallèle
pour comparaison (et parce qu'il sert encore à choisir l'univers serré avec le score B, voir build.py).

Pourquoi : l'ancien modèle perd contre l'univers dans nos tests et en réel (portefeuille modèle −20,7 % du 1/10 au 27/11/2026, univers
−8,3 %). Sur la base SANS biais des survivants de Kenneth French (research/bt_french.py, bt_french_offensive.py ; actions US 1963-2026,
faillites comprises, pondérées par la capitalisation, sans frais), les ingrédients de cette version : année moyenne +17,4 % contre +12,1 %
pour le marché, bat le marché sur 12 mois dans 74 % des cas (55 % depuis 2014) ; 2020 → 09/2026 : +231 % contre +156 % ; pire année
−47 % (marché −43 %). Le backtest sur les sociétés cotées aujourd'hui (research/bt_survivorship.py) est faussé par le biais des survivants
et n'est pas utilisé pour décider.

Score B offensif = 50 % momentum + 25 % valeur intrinsèque + 15 % dilution + 10 % qualité du cash, chaque bloc comparé au secteur :
  momentum = bloc de rating.py (12 mois hors dernier mois, 6 mois, ajusté du risque, plus haut annuel, révisions et surprises quand elles
             existent) ; valeur = DCF + multiples de pairs du même secteur et de la même région, SANS l'objectif des analystes ;
  dilution = variation du nombre d'actions sur 12 mois (shares.py ; rachats en tête, gros émetteurs en queue) ;
  qualité du cash = cash-flow libre et opérationnel rapportés au bénéfice.
  Bloc manquant = 50 (moyenne) : une société sans données n'a pas d'avantage. Échelle : moyenne 50, écart-type 15.
  Pas de protection anti-krach du momentum : testée, elle n'apporte presque rien en portefeuille acheteur seul.
Rating, revu une fois par semaine (clôture du vendredi, ou 7 jours après la revue précédente) ; entre deux revues, il ne change que sur
  alerte comptable ou si le score perd 15 points :
  Strong Buy : score ≥ 80, filtres comptables au vert, données vérifiées (A) · Buy : ≥ 65, conservé tant que ≥ 58 · Hold : 45-64
  · Reduce : < 45 · Sell : filtre comptable en alerte (Altman / Piotroski) · Short : < 30, tendance baissière jour et semaine, valeur
  sous le cours, short interest < 20 % (conservé tant que < 37) — signal d'évitement, pas de vente à découvert (décision du 28/11/2026).
Portefeuille modèle (= « top 10 buy ideas » du site) : 10 lignes équipondérées parmi les Buy / Strong Buy de GRANDES sociétés liquides
  (capitalisation ≥ 2 Md$, ≥ 10 M$ échangés par jour), score décroissant ; une ligne reste tant qu'elle est Buy et dans le top 1,45 %
  de l'univers (règle « top 2N ») ; revu chaque semaine ; pas de stop ni d'objectif de sortie (testés : ils coûtent du rendement) ;
  frais 0,10 % par aller, en dollars. Liste à éviter : les 5 scores les plus bas notés Short, suivie pour information.
Ancien modèle suivi en parallèle : son top 10 du jour (même règle qu'avant : Strong Buy puis Buy par score), rebalancé chaque jour comme
  avant, et ses ratings photographiés chaque semaine (comparaison de la qualité de prédiction, cohorte par cohorte).
État : ../data/track/model_b.json, snapalt_<année>.json (publiés dans state/track_*.json)."""
import json, os, math, datetime as dt
import numpy as np, pandas as pd
from rating import row_wavg, block_value, pct_rank
import track

NAME = 'B offensive'
W_B = {'momentum': .50, 'value': .25, 'dilution': .15, 'cash': .10}
VERSION = 3               # 1 = 27/11/2026 (B, test) ; 2 = 28/11/2026 (B + dilution, test) ; 3 = 3/12/2026 (B offensive, publié)
RESET_MAX = 5             # changement de version pendant la phase de lancement (≤ 5 séances) : l'historique repart de zéro
N_LONG, N_SHORT = 10, 5
KEEP_PCT = 0.0145         # « top 2N » : 20 sur ~1 380 sociétés -> même règle en centile de l'univers
MCAP_MIN, ADV_MIN = 2e9, 10e6   # grandes sociétés liquides seulement pour le portefeuille modèle
SB, ENTER, EXIT, REDUCE = 80, 65, 58, 45
SHORT_IN, SHORT_OUT = 30, 37
DROP = 15                 # chute du score qui déclenche une revue immédiate de la ligne
ALERT_DAYS, ALERT_GAP = 91, 0.10   # alerte de sous-performance : retard de plus de 10 points sur le marché mondial en 3 mois (décision du 3/12/2026)
COST = track.COST
START = '2026-11-27'      # origine des dates compactes (jours écoulés)
SWITCH = '2026-12-03'     # date de bascule du site sur ce modèle
CODE, DECODE = track.CODE, track.DECODE
LABEL = {'momentum': 'Momentum', 'value': 'Intrinsic value', 'dilution': 'Share count (buybacks)', 'cash': 'Cash quality'}

def scores(E, RF):
    """Score B offensif de chaque société notée (E = univers éligible du calcul du jour)."""
    X = E[E.eligible].copy() if 'eligible' in E else E.copy()
    X['target_mean'] = np.nan   # valeur sans l'objectif des analystes
    vb, central, exp_ret = block_value(X, RF)[:3]
    import shares
    cache = shares.load(); today = str(dt.date.today())
    dil = pd.Series({s: shares.value(cache.get(s), today) for s in X.index}, dtype=float)
    sdil = pct_rank(dil, False, X['sector'].fillna('Unknown'))      # moins de nouvelles actions = mieux (rachats en tête)
    B = pd.DataFrame({'momentum': X.b_momentum, 'value': vb, 'dilution': sdil, 'cash': X.f_cash})
    cov = B.notna().mul(pd.Series(W_B)).sum(axis=1) / sum(W_B.values())   # part du score fondée sur des données réelles
    for c in ('value', 'dilution', 'cash'): B[c] = B[c].fillna(50.0)      # manquant = moyenne
    raw, _ = row_wavg(B, W_B)
    raw = raw.where(B.momentum.notna())
    z = (raw - raw.mean()) / raw.std()
    out = pd.DataFrame({'score_b': (50 + 15 * z).clip(0, 100), 'value_b': vb, 'exp_ret_b': exp_ret, 'cov_b': cov, 'dilution': dil,
                        'dilution_pct': sdil, 'b_mom': B.momentum, 'b_val': vb, 'b_dil': sdil, 'b_cash': X.f_cash})
    out['pct_b'] = out.score_b.rank(pct=True)
    return out

def _known(f):
    """Filtre comptable connu (True / False) ; None si non calculé (hors univers serré)."""
    if f is None or (isinstance(f, float) and np.isnan(f)): return None
    return bool(f)

def rule(s, r, prev):
    """Rating d'une société (s = score, r = ligne de E + scores, prev = rating précédent)."""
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

def why(rating, s, r, kept=False):
    """Raisons affichées (anglais, comme le site)."""
    w = {'Strong Buy': ['Score ≥ 80', 'Accounting filters green', 'Data verified (A)'],
         'Buy': ['Score ≥ 58, kept as Buy since its entry (entry needs 65)' if kept and s < ENTER else 'Score ≥ 65'],
         'Hold': ['Score 45-64'], 'Reduce': ['Score below 45 — do not add, trim first if cash is needed'],
         'Sell': ['Accounting filter alert (Altman / Piotroski)'],
         'Short': ['Score below 30', 'Downtrend on daily and weekly charts', 'Intrinsic value below the price',
                   'Strongest avoid signal: do not buy, sell if held — not a short-sale recommendation'],
         'Not rated': ['Not enough data']}.get(rating, [])
    comp = [(k, r.get(c)) for k, c in (('momentum', 'b_mom'), ('value', 'b_val'), ('dilution', 'b_dil'), ('cash', 'b_cash'))]
    comp = [(k, v) for k, v in comp if v is not None and np.isfinite(v)]
    if rating in ('Strong Buy', 'Buy', 'Hold'):
        w += [f'{LABEL[k]} {v:.0f}/100 vs sector' for k, v in sorted(comp, key=lambda x: -x[1])[:2] if v >= 70]
    elif rating in ('Reduce', 'Short'):
        w += [f'{LABEL[k]} {v:.0f}/100 vs sector' for k, v in sorted(comp, key=lambda x: x[1])[:2] if v <= 30]
    d = r.get('dilution')
    if d is not None and np.isfinite(d) and (d <= -0.02 or d >= 0.05):
        w.append(f"{'Buybacks' if d < 0 else 'Share issuance'}: {d:+.1%} shares in 12 months")
    return w

def _load(name, default): return track._load(name, default)
def _save(name, obj): track._save(name, obj)
_f = track._f

def snapshot_alt(date, R):
    """Photo hebdomadaire des ratings et scores de l'ANCIEN modèle, prise le même jour que celle du modèle publié (même cohorte)."""
    y = date[:4]
    A = _load(f'snap_{y}.json', {'dates': []})
    if date not in A['dates']: return False
    S = _load(f'snapalt_{y}.json', {'syms': [], 'dates': [], 'rating': [], 'score': []})
    if date in S['dates']: return False
    idx = {s: i for i, s in enumerate(S['syms'])}
    for s in R:
        if s not in idx: idx[s] = len(S['syms']); S['syms'].append(s)
    n = len(S['syms']); rt = ['.'] * n; sc = [None] * n
    for s, (code, score) in R.items(): rt[idx[s]] = code; sc[idx[s]] = score
    S['dates'].append(date); S['rating'].append(''.join(rt)); S['score'].append(sc)
    _save(f'snapalt_{y}.json', S); return True

def snapshots_alt():
    """Photos du modèle publié (cours, devises) dont le rating et le score sont remplacés par ceux de l'ancien modèle le même jour."""
    A = dict(track.snapshots()); out = []
    if not os.path.isdir(track.TD): return out
    for f in sorted(os.listdir(track.TD)):
        if not f.startswith('snapalt_'): continue
        S = _load(f, None)
        for k, d in enumerate(S['dates']):
            if d not in A: continue
            n = len(S['rating'][k])
            b = pd.DataFrame({'rating': list(S['rating'][k]), 'score': S['score'][k]}, index=S['syms'][:n])
            b = b[b.rating != '.']
            out.append((d, A[d].drop(columns=['rating', 'score']).join(b, how='inner')))
    return sorted(out, key=lambda x: x[0])

def _ret(hold, P0, P1, sign=1):
    r = [P1[s] / P0[s] - 1 for s in hold if P0.get(s) and P1.get(s)]
    return sign * float(np.mean(np.clip(r, -0.95, 3))) if r else 0.0

def investable(s, X):
    """Grande société liquide (portefeuille modèle)."""
    if s not in X.index: return False
    m, a = X.at[s, 'mcap_usd'], X.at[s, 'adv_usd']
    return bool(m is not None and np.isfinite(m) and m >= MCAP_MIN and a is not None and np.isfinite(a) and a >= ADV_MIN)

def _select(cur, held, side, sc, X):
    """Lignes du portefeuille à la revue : on garde, puis on complète par score (décroissant pour le long, croissant pour la liste à éviter)."""
    ok_r = ('Strong Buy', 'Buy') if side == 'long' else ('Short',)
    N = N_LONG if side == 'long' else N_SHORT
    pct = sc.pct_b
    inb = (lambda s: pct.get(s, 0) >= 1 - KEEP_PCT) if side == 'long' else (lambda s: pct.get(s, 1) <= KEEP_PCT * 2)
    codes = [CODE[x] for x in ok_r]
    keep = [s for s in held if cur.get(s, ('N',))[0] in codes and inb(s) and investable(s, X)]
    cand = [s for s, v in cur.items() if v[0] in codes and s not in keep and investable(s, X)]
    cand = sorted(cand, key=lambda s: sc.at[s, 'score_b'], reverse=(side == 'long'))
    return keep + cand[:max(0, N - len(keep))]

def _days(date): return (dt.date.fromisoformat(date) - dt.date.fromisoformat(START)).days
def _day(n): return str(dt.date.fromisoformat(START) + dt.timedelta(days=int(n)))

def _unpack_r(R):
    """Ratings stockés en colonnes (compact) -> {sym: [code, score à la dernière revue, depuis (jours après START)]}."""
    R = R or {'syms': [], 'code': '', 'score': [], 'since': []}
    return {s: [R['code'][i], R['score'][i], R['since'][i]] for i, s in enumerate(R['syms'])}

def _pack_r(cur):
    syms = sorted(cur)
    return {'syms': syms, 'code': ''.join(cur[s][0] for s in syms), 'score': [cur[s][1] for s in syms], 'since': [cur[s][2] for s in syms]}

def _new_state(date):
    return {'start': date, 'dates': [], 'long': [], 'short': [], 'ls': [], 'alt': [], 'r': None, 'reviews': [], 'hold_long': [],
            'hold_short': [], 'hold_alt': [], 'last_px': {}, 'turnover': [], 'events': [], 'cost': COST, 'weights': W_B}

def update(date, E, RF, snap, fx, alt_long=(), port_syms=()):
    """date : clôture des cours ; E : univers noté du jour (build_state) ; snap : DataFrame (price, ccy) de l'univers noté ;
    fx : {devise: dollars par unité} ; alt_long : top 10 de l'ancien modèle ce jour-là.
    Retourne {'ratings': {sym: rating}, 'why': {sym: [raisons]}, 'sc', 'X', 'ST', 'review'}.
    Une relance le même jour (après un contrôle en échec) repart de l'état de la veille : rien n'est compté deux fois."""
    sc = scores(E, RF)
    X = E.join(sc, how='inner')
    ST = _load('model_b.json', None)
    d = dt.date.fromisoformat(date)
    if ST is not None and ST.get('version', 1) != VERSION:
        if len(ST['dates']) <= RESET_MAX:   # lancement : l'historique repart de zéro avec la nouvelle définition
            print('INFO modèle B offensif : passage à la version', VERSION, '— historique de', len(ST['dates']), 'séance(s) remis à zéro')
            for f in (os.listdir(track.TD) if os.path.isdir(track.TD) else []):
                if f.startswith('snapb_') or f.startswith('snapalt_'): os.remove(os.path.join(track.TD, f))
            ST = None
        else:
            ST.setdefault('changes', []).append({'date': date, 'text': f'version {VERSION}'})
    if ST is None: ST = _new_state(date)
    for k in ('alt', 'hold_alt', 'review_log'): ST.setdefault(k, [])
    ST['version'] = VERSION; ST['weights'] = W_B
    prev = _unpack_r(ST['r'])
    if ST['dates'] and date < ST['dates'][-1]:
        print('ATTENTION modèle B offensif : cours du', date, 'plus anciens que le dernier point', ST['dates'][-1], '— état inchangé')
        return _result(prev, X, sc, ST, False)
    if ST['dates'] and date == ST['dates'][-1] and ST.get('undo'):   # relance du même jour : retour à l'état de la veille
        U = ST['undo']
        ST.update(r=U['r'], hold_long=U['hold_long'], hold_short=U['hold_short'], hold_alt=U.get('hold_alt', []), last_px=U['last_px'])
        ST['reviews'] = ST['reviews'][:U['n_reviews']]; ST['events'] = ST['events'][:U['n_events']]; ST['turnover'] = ST['turnover'][:U['n_turn']]
        ST['review_log'] = ST['review_log'][:U.get('n_rlog', len(ST['review_log']))]
        for k in ('dates', 'long', 'short', 'ls', 'alt'): ST[k] = ST[k][:-1]
        prev = _unpack_r(ST['r'])
    ST['undo'] = {'r': ST['r'], 'hold_long': ST['hold_long'], 'hold_short': ST['hold_short'], 'hold_alt': ST['hold_alt'], 'last_px': ST['last_px'],
                  'n_reviews': len(ST['reviews']), 'n_events': len(ST['events']), 'n_turn': len(ST['turnover']), 'n_rlog': len(ST['review_log'])}
    last_rev = ST['reviews'][-1] if ST['reviews'] else None
    review = last_rev is None or d.weekday() == 4 or (d - dt.date.fromisoformat(last_rev)).days >= 7
    cur = {}
    for s, r in X.iterrows():
        s_b = r.score_b; si = None if not np.isfinite(s_b) else int(round(s_b))
        p = prev.get(s); p_name = DECODE.get(p[0]) if p else None
        if review or p is None:
            code = CODE[rule(s_b, r, p_name)]; cur[s] = [code, si, p[2] if p and p[0] == code else _days(date)]
            continue
        # entre deux revues : seulement alerte comptable ou chute de 15 points
        code = p[0]; wh = None
        if _known(r.get('filters_ok')) is False and code != 'L': wh = 'accounting alert'
        elif p[1] is not None and si is not None and s_b <= p[1] - DROP: wh = f'score down {p[1] - s_b:.0f} points since the weekly review'
        if wh:
            nc = CODE[rule(s_b, r, p_name)]
            cur[s] = [nc, si, p[2] if nc == code else _days(date)]
            if nc != code: ST['events'].append({'date': date, 'sym': s, 'from': DECODE[code], 'to': DECODE[nc], 'why': wh})
        else:
            cur[s] = p
    if not review:   # ligne en portefeuille absente du calcul du jour (trou de données) : gardée telle quelle jusqu'à la revue suivante
        # … sauf si elle est sortie du périmètre noté (fonds exclu, taille, liquidité, données peu fiables) : sortie immédiate (4/12/2026, NAFTRAC)
        gone = dict.fromkeys(E.index[~E['eligible'].astype(bool)], 'ineligible') if 'eligible' in E else {}
        try: gone.update(json.load(open(os.path.join(os.path.dirname(track.TD), 'excluded.json'))))   # écrit par build.py
        except Exception: pass
        for s in set(ST['hold_long']) | set(ST['hold_short']):
            if s in cur or s not in prev: continue
            if s in gone:
                ST['events'].append({'date': date, 'sym': s, 'from': DECODE.get(prev[s][0], 'Not rated'), 'to': 'Not rated',
                                     'why': f'left the rated universe ({gone[s]})'})
            else: cur[s] = prev[s]
    ST['events'] = ST['events'][-300:]
    prices = {s: _f(track.usd(r['price'], r['ccy'], fx)) for s, r in snap.iterrows() if pd.notna(r['price'])}   # même arrondi que last_px
    rl = _ret(ST['hold_long'], ST['last_px'], prices) if ST['dates'] else 0.0
    rs = _ret(ST['hold_short'], ST['last_px'], prices, -1) if ST['dates'] else 0.0
    ra = _ret(ST['hold_alt'], ST['last_px'], prices) if ST['dates'] else 0.0
    old_l, old_s, old_a = list(ST['hold_long']), list(ST['hold_short']), list(ST['hold_alt'])
    if review:
        hl, hs = _select(cur, old_l, 'long', sc, X), _select(cur, old_s, 'short', sc, X)
        ST['reviews'].append(date)
        # journal de la revue (e-mail du samedi) : entrées, sorties avec leur raison, ratings des lignes de Sacha
        def out_why(s):
            rt = DECODE.get(cur.get(s, ('N',))[0], 'Not rated')
            if rt not in ('Strong Buy', 'Buy'): return f'lost its Buy rating (now {rt})'
            if not investable(s, X): return 'no longer a large liquid company'
            if sc.pct_b.get(s, 0) < 1 - KEEP_PCT: return f'dropped out of the top {KEEP_PCT:.2%} of the universe'
            return 'replaced by a higher score'
        ST['review_log'].append({'date': date, 'in': [s for s in hl if s not in old_l], 'out': [[s, out_why(s)] for s in old_l if s not in hl],
                                 'hold': list(hl), 'avoid': list(hs),
                                 'port': {s: DECODE.get(cur[s][0], 'Not rated') for s in port_syms if s in cur}})
        ST['review_log'] = ST['review_log'][-60:]
    else:   # sortie immédiate seulement si le rating a changé entre deux revues ; place libre jusqu'à la revue
        hl = [s for s in old_l if cur.get(s, ('N',))[0] in ('S', 'B')]; hs = [s for s in old_s if cur.get(s, ('N',))[0] == 'X']
    ha = list(alt_long)   # ancien modèle : rebalancé chaque jour sur son top 10, comme avant la bascule
    turn = lambda old, new: (1 - len(set(old) & set(new)) / max(len(new), 1)) if old else (1.0 if new else 0.0)
    tl, ts, ta = turn(old_l, hl), turn(old_s, hs), turn(old_a, ha)
    if not ST['dates']: ST['dates'] = [date]; ST['long'] = [100.0]; ST['short'] = [100.0]; ST['ls'] = [100.0]; ST['alt'] = [100.0]
    else:
        rl -= 2 * COST * tl; rs -= 2 * COST * ts; ra -= 2 * COST * ta
        ST['dates'].append(date); ST['long'].append(ST['long'][-1] * (1 + rl)); ST['short'].append(ST['short'][-1] * (1 + rs))
        ST['ls'].append(ST['ls'][-1] * (1 + (rl + rs) / 2)); ST['alt'].append(ST['alt'][-1] * (1 + ra))
    if tl or ts: ST['turnover'].append({'date': date, 'long': round(tl, 4), 'short': round(ts, 4), 'n_long': len(hl), 'n_short': len(hs)})
    ST['hold_long'], ST['hold_short'], ST['hold_alt'] = hl, hs, ha
    ST['last_px'] = {s: _f(prices.get(s)) for s in set(hl) | set(hs) | set(ha) if prices.get(s)}
    ST['r'] = _pack_r(cur)
    _save('model_b.json', ST)
    return _result(cur, X, sc, ST, review)

def _result(cur, X, sc, ST, review):
    ratings = {s: DECODE.get(v[0], 'Not rated') for s, v in cur.items()}
    since = {s: _day(v[2]) for s, v in cur.items()}
    reasons = {}
    for s in X.index:
        rt = ratings.get(s, 'Not rated'); r = X.loc[s]
        reasons[s] = why(rt, r.score_b, r, kept=(rt == 'Buy' and since.get(s, '9999') < str(ST['dates'][-1] if ST['dates'] else '9999')))
    return {'ratings': ratings, 'why': reasons, 'since': since, 'sc': sc, 'X': X, 'ST': ST, 'review': review}

def _stats(dates, v):
    if len(dates) < 2: return None
    v = np.array(v, dtype=float); r = v[1:] / v[:-1] - 1
    days = (dt.date.fromisoformat(dates[-1]) - dt.date.fromisoformat(dates[0])).days
    return {'total': float(v[-1] / v[0] - 1), 'ann': float((v[-1] / v[0]) ** (365 / days) - 1) if days >= 90 else None,
            'vol': float(r.std() * np.sqrt(252)) if len(r) > 20 else None, 'mdd': float((v / np.maximum.accumulate(v) - 1).min())}

def alert_3m(ST, ref):
    """Alerte de sous-performance : rendement du portefeuille modèle sur les 3 derniers mois comparé au marché mondial (MSCI ACWI) et à
    notre univers. Alerte si le modèle a plus de 10 points de retard sur le marché mondial ; « à surveiller » au-delà de 5 points.
    Inactive tant que le modèle n'a pas 3 mois d'historique (comparaison depuis le départ affichée en attendant)."""
    import bisect
    d = ST.get('dates') or []; w = ref.get('ACWI'); u = ref.get('UNIV')
    if len(d) < 2 or not w:
        return {'status': 'waiting', 'threshold': ALERT_GAP,
                'active_from': str(dt.date.fromisoformat(d[0]) + dt.timedelta(days=ALERT_DAYS)) if d else None}
    end = dt.date.fromisoformat(d[-1]); first = dt.date.fromisoformat(d[0])
    start = end - dt.timedelta(days=ALERT_DAYS)
    full = first <= start
    i0 = (bisect.bisect_right(d, str(start)) - 1) if full else 0
    m = ST['long'][-1] / ST['long'][i0] - 1; mw = w[-1] / w[i0] - 1; mu = (u[-1] / u[i0] - 1) if u else None
    gap = m - mw
    status = ('alert' if gap <= -ALERT_GAP else 'watch' if gap <= -ALERT_GAP / 2 else 'ok') if full else 'waiting'
    return {'status': status, 'from': d[i0], 'to': d[-1], 'model': round(float(m), 4), 'world': round(float(mw), 4), 'universe': None if mu is None else round(float(mu), 4),
            'gap': round(float(gap), 4), 'threshold': ALERT_GAP, 'active_from': None if full else str(first + dt.timedelta(days=ALERT_DAYS))}

def export(res, names, port_syms, ratings_a, scores_a):
    """Bloc « b » de track.json (section du site) : le modèle publié depuis la bascule, comparé à l'ancien modèle et aux indices."""
    import bisect
    ST, X, sc = res['ST'], res['X'], res['sc']
    M = _load('model.json', {'dates': []})
    ref = {}
    for k in ['UNIV'] + list(track.BENCH):
        if k not in M or not ST['dates']: continue
        ix = [bisect.bisect_right(M['dates'], d) - 1 for d in ST['dates']]
        if min(ix) < 0: continue
        xs = [M[k][i] for i in ix]
        ref[k] = [round(100 * x / xs[0], 3) for x in xs]
    stats = {k: _stats(ST['dates'], ST[k]) for k in ('long', 'short', 'ls', 'alt')}
    stats.update({k: _stats(ST['dates'], v) for k, v in ref.items()})
    alert = alert_3m(ST, ref)
    cur = _unpack_r(ST['r'])
    sb = lambda s: _f(sc.score_b.get(s), 3) if _f(sc.score_b.get(s)) is not None else (cur[s][1] if s in cur else None)
    line = lambda s: {'sym': s, 'name': names.get(s, s), 'score_b': sb(s), 'rating_b': DECODE.get(cur.get(s, ('N',))[0]),
                      'rating_a': ratings_a.get(s), 'since_b': _day(cur[s][2]) if s in cur else None, 'score_a': _f(scores_a.get(s), 3),
                      'zone': X.zone.get(s) if s in X.index else None, 'sector': X.sector.get(s) if s in X.index else None,
                      'mcap_usd': _f(X.mcap_usd.get(s)) if s in X.index else None}
    dist = pd.Series([DECODE[v[0]] for v in cur.values()]).value_counts().to_dict()
    snaps = snapshots_alt()
    by_alt = track.by_rating(snaps) if snaps else {}
    pub = [x for x in track.snapshots() if x[0] >= SWITCH]      # photos du modèle publié depuis la bascule seulement
    by_pub = track.by_rating(pub) if pub else {}
    hl = sorted(ST['hold_long'], key=lambda s: -(sc.score_b.get(s) if np.isfinite(sc.score_b.get(s, np.nan)) else -1))
    same = sorted(set(ST['hold_long']) & set(ST['hold_alt']))
    last_rev = ST['reviews'][-1] if ST['reviews'] else None
    nxt = None
    if last_rev:
        t = dt.date.fromisoformat(last_rev) + dt.timedelta(days=1)
        while t.weekday() != 4: t += dt.timedelta(days=1)
        nxt = str(t)
    return {'name': NAME, 'start': ST['start'], 'switch': SWITCH, 'asof': ST['dates'][-1] if ST['dates'] else None, 'dates': ST['dates'],
            **{k: [round(x, 3) for x in ST[k]] for k in ('long', 'short', 'ls', 'alt')}, 'ref': ref, 'stats': stats,
            'holdings': {'long': [line(s) for s in hl], 'short': [line(s) for s in ST['hold_short']],
                         'alt': [{'sym': s, 'name': names.get(s, s), 'rating_a': ratings_a.get(s), 'score_a': _f(scores_a.get(s), 3)} for s in ST['hold_alt']]},
            'portfolio': [line(s) for s in port_syms if s in cur], 'distribution': dist, 'by_rating_alt': by_alt, 'by_rating_pub': by_pub,
            'events': ST['events'][-30:][::-1], 'last_review': last_rev, 'next_review': nxt, 'n_both': len(same),
            'weights': W_B, 'version': ST.get('version', VERSION),
            'coverage': {'dilution': round(float(sc.dilution.notna().mean()), 3), 'value': round(float(sc.value_b.notna().mean()), 3)},
            'dilution': {s: _f(sc.dilution.get(s), 3) for s in list(ST['hold_long']) + list(ST['hold_short']) + list(port_syms) if s in sc.index},
            'alert': alert, 'review_log': ST.get('review_log', [])[-8:],
            'rules': {'strong_buy': SB, 'buy_enter': ENTER, 'buy_keep': EXIT, 'reduce': REDUCE, 'short_enter': SHORT_IN, 'short_keep': SHORT_OUT,
                      'drop': DROP, 'n_long': N_LONG, 'n_short': N_SHORT, 'keep_pct': KEEP_PCT, 'mcap_min_usd': MCAP_MIN, 'adv_min_usd': ADV_MIN},
            'method': ('Since 3 Dec 2026 the site publishes model "B offensive". Score = 50% momentum + 25% intrinsic value (DCF and peer multiples, '
                       'without analyst targets) + 15% share count (12-month change: buybacks rank high, heavy issuers low) + 10% cash quality, each '
                       'compared with the sector; a missing block counts as average. Ratings are reviewed once a week (Friday close); in between they '
                       'change only on an accounting alert or a 15-point score drop. Strong Buy ≥ 80 (filters green, verified data) · Buy ≥ 65, kept '
                       'while ≥ 58 · Hold 45-64 · Reduce < 45 · Sell = accounting alert · Short < 30 with a daily and weekly downtrend, an avoid signal, '
                       'not a short sale. Model portfolio: 10 equal-weight Buy stocks among large liquid companies (market cap ≥ $2B, ≥ $10M traded a '
                       'day), highest score first; a line stays while it is Buy and in the top 1.45% of the universe; no stop or exit target (they '
                       'cost return in our tests); 0.10% cost per trade, in US dollars. The former model is still computed and tracked alongside '
                       '(its daily top 10, its weekly rating photos) for an honest comparison. Evidence: on survivorship-free US data 1963-2026 '
                       '(Kenneth French, failures included, no costs), the ingredients averaged +17.4% a year vs +12.1% for the market and beat it '
                       'in 74% of 12-month windows (55% since 2014), with a worst year of −47% (market −43%). Live record since ' + ST['start'] + ' (no backfill).')}
