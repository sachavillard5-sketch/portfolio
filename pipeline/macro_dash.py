"""Onglet « Macro & rates » du site (ajouté le 10/12/2026) -> data/site/macro.json.
Sources : FRED (Réserve fédérale de St. Louis : Trésor US, TIPS, spreads de crédit, bilan de la Fed, macro US, taux 10 ans OCDE),
Bundesbank (taux allemands quotidiens), contrats à terme sur les Fed funds du CBOT et quelques cours (Yahoo).
Ce que le marché attend de la Fed : méthode des contrats Fed funds (celle de l'outil FedWatch du CME). Le contrat d'un mois vaut
100 − la moyenne du taux effectif attendue sur ce mois ; d'une réunion à l'autre on en déduit le taux attendu après chaque décision,
puis la probabilité des deux issues voisines (par pas de 25 pb). C'est une lecture des prix, pas une prévision.
Contrôles (règle n°1) : fraîcheur et bornes plausibles de chaque série, 10 ans FRED comparé au ^TNX de Yahoo, contrat de décembre
comparé au taux effectif réellement constaté, cohérence du taux de départ. Une série en échec n'est pas publiée ; si les contrôles
des contrats échouent, le bloc Fed n'est pas publié."""
import io, json, time, datetime as dt, warnings
import requests, numpy as np, pandas as pd, yfinance as yf
warnings.filterwarnings('ignore')
OUT = '../data/site'
TODAY = pd.Timestamp(dt.date.today())
checks = []
def chk(test, ok, detail=''):
    checks.append({'test': test, 'ok': bool(ok), 'detail': detail}); return bool(ok)

def fred(sid, years=4, tries=3):
    start = (TODAY - pd.DateOffset(years=years)).strftime('%Y-%m-%d')
    for a in range(tries):
        try:
            r = requests.get(f'https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}&cosd={start}', timeout=60); r.raise_for_status()
            d = pd.read_csv(io.StringIO(r.text)); d.columns = ['d', 'v']
            s = pd.Series(pd.to_numeric(d['v'], errors='coerce').values, index=pd.to_datetime(d['d'])).dropna()
            if len(s): return s
        except Exception: time.sleep(4 * (a + 1))
    return None

# id : (libellé, unité, fréquence, bornes plausibles de la valeur brute FRED)  — unité affichée '%' (taux), 'bn' (milliards $), 'k' (milliers), 'idx'
# (WALCL, WTREGEN, WRESBAL : millions de $ dans FRED ; RRPONTSYD : milliards)
SER = {
 'DGS1MO': ('1 month', '%', 'D', (0, 12)), 'DGS3MO': ('3 months', '%', 'D', (0, 12)), 'DGS6MO': ('6 months', '%', 'D', (0, 12)),
 'DGS1': ('1 year', '%', 'D', (0, 12)), 'DGS2': ('2 years', '%', 'D', (0, 12)), 'DGS3': ('3 years', '%', 'D', (0, 12)),
 'DGS5': ('5 years', '%', 'D', (0, 12)), 'DGS7': ('7 years', '%', 'D', (0, 12)), 'DGS10': ('10 years', '%', 'D', (0, 12)),
 'DGS20': ('20 years', '%', 'D', (0, 12)), 'DGS30': ('30 years', '%', 'D', (0, 12)),
 'DFII10': ('10-year real yield (TIPS)', '%', 'D', (-3, 6)), 'DFII5': ('5-year real yield (TIPS)', '%', 'D', (-3, 6)),
 'T10YIE': ('10-year breakeven inflation', '%', 'D', (-1, 6)), 'T5YIE': ('5-year breakeven inflation', '%', 'D', (-1, 6)),
 'BAMLH0A0HYM2': ('High-yield credit spread', '%', 'D', (1, 25)), 'BAMLC0A0CM': ('Investment-grade credit spread', '%', 'D', (0.3, 8)),
 'MORTGAGE30US': ('30-year mortgage rate', '%', 'W', (1, 15)), 'SOFR': ('SOFR', '%', 'D', (0, 12)), 'DFF': ('Effective fed funds rate', '%', 'D', (0, 12)),
 'DFEDTARU': ('Fed target range, upper bound', '%', 'D', (0, 12)), 'DFEDTARL': ('Fed target range, lower bound', '%', 'D', (0, 12)),
 'IORB': ('Interest on reserve balances (Fed)', '%', 'D', (0, 12)), 'ECBDFR': ('ECB deposit facility rate', '%', 'D', (-1, 10)),
 'ECBMRRFR': ('ECB main refinancing rate', '%', 'D', (-1, 10)), 'ECBESTRVOLWGTTRMDMNRT': ('Euro short-term rate (€STR)', '%', 'D', (-1, 10)),
 'IUDSOIA': ('Sterling overnight rate (SONIA)', '%', 'D', (-1, 12)),
 'WALCL': ('Fed balance sheet (total assets)', 'bn', 'W', (3e6, 12e6)), 'WTREGEN': ('Treasury General Account at the Fed', 'bn', 'W', (0, 2.5e6)),
 'RRPONTSYD': ('Overnight reverse repo (Fed)', 'bn', 'D', (0, 3000)), 'WRESBAL': ('Bank reserves at the Fed', 'bn', 'W', (1e6, 6e6)),
 'CPIAUCNS': ('CPI inflation, year on year', 'idx', 'M', (100, 600)), 'CPILFENS': ('Core CPI inflation, year on year', 'idx', 'M', (100, 600)),
 'PCEPI': ('PCE inflation, year on year', 'idx', 'M', (50, 300)), 'PCEPILFE': ('Core PCE inflation, year on year', 'idx', 'M', (50, 300)),
 'UNRATE': ('Unemployment rate', '%', 'M', (2, 15)), 'PAYEMS': ('Payrolls, monthly change', 'k', 'M', (100000, 250000)),
 'ICSA': ('Initial jobless claims (weekly)', 'k', 'W', (100e3, 2e6)), 'GDPNOW': ('GDPNow (Atlanta Fed, current quarter, annualised)', '%', 'Q', (-30, 30)),
 'UMCSENT': ('Michigan consumer sentiment', 'idx', 'M', (20, 120)),
 'DTWEXBGS': ('Dollar index (broad, Fed)', 'idx', 'D', (80, 160)), 'DCOILWTICO': ('WTI crude oil', 'idx', 'D', (10, 250)),
 'DCOILBRENTEU': ('Brent crude oil', 'idx', 'D', (10, 250)), 'DHHNGSP': ('Henry Hub natural gas', 'idx', 'D', (0.5, 30)),
 'SP500': ('S&P 500', 'idx', 'D', (1000, 20000)), 'VIXCLS': ('VIX', 'idx', 'D', (5, 90)),
}
OECD = {'DE': 'Germany', 'FR': 'France', 'IT': 'Italy', 'ES': 'Spain', 'GB': 'United Kingdom', 'JP': 'Japan', 'CA': 'Canada', 'AU': 'Australia', 'CH': 'Switzerland'}
for c in OECD: SER[f'IRLTLT01{c}M156N'] = (f'{OECD[c]} 10-year yield', '%', 'M', (-2, 20))
MAX_AGE = {'D': 10, 'W': 21, 'M': 80, 'Q': 120}

def fetch_all():
    from concurrent.futures import ThreadPoolExecutor
    S = {}
    with ThreadPoolExecutor(6) as ex:
        got = dict(zip(SER, ex.map(lambda k: fred(k, 8 if SER[k][2] in 'MQ' else 4), SER)))
    for k, s in got.items():
        name, u, f, (lo, hi) = SER[k]
        if s is None or len(s) < 6:
            chk(f'FRED {k}', False, 'download failed'); continue
        age = (TODAY - s.index[-1]).days; last = float(s.iloc[-1])
        if f == 'Q': age -= 92  # GDPNow : observation datée du début du trimestre en cours
        if chk(f'FRED {k} ({name})', age <= MAX_AGE[f] and lo <= last <= hi, f'{last:g} on {s.index[-1].date()} ({age} d)'): S[k] = s
    return S

def at(s, when):
    a = s[s.index <= when]
    return float(a.iloc[-1]) if len(a) and (when - a.index[-1]).days <= 10 else None

def spark(s, n=60):
    s = s.dropna()
    if len(s) > n: s = s.iloc[np.linspace(0, len(s) - 1, n).round().astype(int)]
    return [round(float(x), 4) for x in s.values]

def r2(x, k=2): return None if x is None or (isinstance(x, float) and np.isnan(x)) else round(float(x), k)

# ---------- Ce que le marché attend de la Fed ----------
MCODE = 'FGHJKMNQUVXZ'
def zq_ticker(y, m): return f'ZQ{MCODE[m - 1]}{y % 100:02d}.CBT'

def fed_path(px_row, r0, meetings):
    """px_row : {(année, mois): prix} ; r0 : taux effectif actuel ; meetings : dates de décision futures (Timestamp)."""
    rate = {k: 100 - v for k, v in px_row.items() if v and 80 < v < 101}
    mset = {(d.year, d.month) for d in meetings}
    out, before = [], r0
    for d in meetings:
        ym = (d.year, d.month); nxt = (d.year + (d.month == 12), d.month % 12 + 1)
        N = pd.Period(d, 'M').days_in_month; days_before = d.day      # décision le jour d, nouveau taux effectif le lendemain
        if ym not in rate: break
        if nxt not in mset and nxt in rate: after = rate[nxt]          # mois suivant sans réunion : son contrat donne le taux après
        elif N - days_before >= 3: after = (N * rate[ym] - days_before * before) / (N - days_before)
        else: break
        move = (after - before) * 100
        k = int(np.floor(move / 25)); p = (move - 25 * k) / 25
        outs = sorted([(25 * k, 1 - p), (25 * (k + 1), p)], key=lambda x: -x[1])
        out.append({'date': str(d.date()), 'move_bp': round(move, 1), 'after': round(after, 3), 'cum_bp': round((after - r0) * 100, 1),
                    'n25': round((after - r0) * 100 / 25, 2), 'outcomes': [[b, round(q, 3)] for b, q in outs if q >= 0.005]})
        before = after
    return out

def fed_block(S):
    cal = json.load(open('cb_calendar.json'))['fed']
    meet = [pd.Timestamp(x) for x in cal['decisions'] if pd.Timestamp(x) > TODAY - pd.Timedelta(days=0) and pd.Timestamp(x) >= TODAY][:9]
    past = [pd.Timestamp(x) for x in cal['decisions'] if pd.Timestamp(x) < TODAY]
    if not meet or not all(k in S for k in ['DFF', 'DFEDTARU', 'DFEDTARL']): return None
    # Fourchette actuelle : FRED met à jour la cible le lendemain de la décision ; le taux des réserves (IORB = borne haute − 10 pb)
    # est souvent publié plus tôt. On prend la plus récente des deux lectures, après avoir vérifié la relation sur l'année écoulée.
    U, L, DFF = S['DFEDTARU'], S['DFEDTARL'], S['DFF']
    upper, src, asof = float(U.iloc[-1]), 'FRED target range', U.index[-1]
    if 'IORB' in S:
        I = S['IORB']; j = pd.concat([U, I], axis=1, join='inner').dropna().iloc[-250:]
        rel = (j.iloc[:, 1] - j.iloc[:, 0]).round(2)
        if chk('Fed : IORB = borne haute − 10 pb sur un an', (rel == -0.10).mean() > 0.97, f'{(rel == -0.10).mean():.0%} des jours') and I.index[-1] > U.index[-1]:
            if abs(float(I.iloc[-1]) + 0.10 - upper) > 0.001: upper, src, asof = round(float(I.iloc[-1]) + 0.10, 2), 'IORB + 0.10', I.index[-1]
    lower = round(upper - 0.25, 2)
    spread = float(DFF.iloc[-1]) - float(L[L.index <= DFF.index[-1]].iloc[-1])
    r0 = lower + spread
    # Contrats : du mois courant jusqu'à 14 mois
    months = [((TODAY + pd.DateOffset(months=i)).year, (TODAY + pd.DateOffset(months=i)).month) for i in range(0, 15)]
    tick = {zq_ticker(*m): m for m in months}
    h = yf.download(list(tick), period='1mo', progress=False)['Close']
    h.index = pd.to_datetime(h.index).tz_localize(None)
    h = h.dropna(how='all')
    if not len(h): chk('Fed funds futures téléchargés', False); return None
    last = h.iloc[-1]
    row = {tick[t]: float(last[t]) for t in tick if t in last and pd.notna(last[t])}
    chk('Fed funds futures téléchargés', len(row) >= 10, f'{len(row)} contrats au {h.index[-1].date()}')
    ok = chk('Contrats Fed funds dans des bornes plausibles (0 à 10 %)', all(0 <= 100 - v <= 10 for v in row.values()))
    # Contrôle 1 : contrat du mois courant contre le taux constaté (jours connus) + taux actuel pour le reste du mois
    cur = months[0]
    if cur in row:
        N = pd.Period(TODAY, 'M').days_in_month
        dff_m = DFF[(DFF.index.year == cur[0]) & (DFF.index.month == cur[1])]
        known = dff_m.reindex(pd.date_range(dff_m.index[0] if len(dff_m) else TODAY, DFF.index[-1])).ffill() if len(dff_m) else pd.Series(dtype=float)
        days_known = len(known); est = (float(known.sum()) + (N - days_known) * r0) / N if days_known else r0
        ok &= chk('Fed : contrat du mois courant cohérent avec le taux effectif constaté (écart < 6 pb)', abs((100 - row[cur]) - est) < 0.06,
                  f'contrat {100 - row[cur]:.3f} %, estimation {est:.3f} % ({days_known} jours constatés)')
    path = fed_path(row, r0, meet)
    ok &= chk('Fed : chemin implicite calculé (≥ 4 réunions)', len(path) >= 4, f'{len(path)} réunions')
    if path:  # Contrôle 2 : taux de départ implicite du premier mois de réunion contre r0
        d0 = pd.Timestamp(path[0]['date']); ym = (d0.year, d0.month); N = pd.Period(d0, 'M').days_in_month
        if ym in row and N - d0.day > 0:
            implied_before = (N * (100 - row[ym]) - (N - d0.day) * path[0]['after']) / d0.day
            ok &= chk('Fed : taux de départ implicite cohérent avec le taux effectif actuel (écart < 10 pb)', abs(implied_before - r0) < 0.10,
                      f'{implied_before:.3f} % contre {r0:.3f} %')
    if not ok: return None
    # Variations depuis la veille et sur 7 jours (mêmes réunions, contrats de la séance concernée)
    def path_at(i):
        if len(h) <= i: return {}
        rw = h.iloc[-1 - i]; rr = {tick[t]: float(rw[t]) for t in tick if t in rw and pd.notna(rw[t])}
        return {p['date']: p['after'] for p in fed_path(rr, r0, meet)}
    p1, p5 = path_at(1), path_at(5)
    for p in path:
        p['d1_bp'] = r2((p['after'] - p1[p['date']]) * 100, 1) if p['date'] in p1 else None
        p['d7_bp'] = r2((p['after'] - p5[p['date']]) * 100, 1) if p['date'] in p5 else None
        p['sep'] = p['date'] in cal.get('sep', [])
    return {'range': [lower, round(upper, 2)], 'range_src': src, 'range_asof': str(asof.date()), 'effr': r2(float(DFF.iloc[-1]), 2),
            'effr_asof': str(DFF.index[-1].date()), 'r0': round(r0, 3), 'last_decision': str(past[-1].date()) if past else None,
            'futures_asof': str(h.index[-1].date()), 'meetings': path,
            'contracts': [{'m': f'{y}-{m:02d}', 'px': round(v, 4), 'rate': round(100 - v, 3)} for (y, m), v in sorted(row.items())],
            'remarks': cal.get('remarks')}

# ---------- Courbe, pentes, écarts ----------
MATS = [('DGS1MO', '1m'), ('DGS3MO', '3m'), ('DGS6MO', '6m'), ('DGS1', '1y'), ('DGS2', '2y'), ('DGS3', '3y'), ('DGS5', '5y'), ('DGS7', '7y'), ('DGS10', '10y'), ('DGS20', '20y'), ('DGS30', '30y')]
def curve_block(S):
    if not all(k in S for k, _ in MATS): return None
    C = pd.concat({lab: S[k] for k, lab in MATS}, axis=1).dropna()
    last = C.index[-1]
    def row(when):
        a = C[C.index <= when]
        return {'d': str(a.index[-1].date()), 'v': [round(float(x), 2) for x in a.iloc[-1].values]} if len(a) else None
    M = C.resample('ME').last().dropna().iloc[-37:]
    return {'mats': [lab for _, lab in MATS], 'now': row(last), 'w1': row(last - pd.Timedelta(days=7)), 'm1': row(last - pd.DateOffset(months=1)),
            'y1': row(last - pd.DateOffset(years=1)),
            'heat': {'d': [x.strftime('%Y-%m') for x in M.index], 'v': [[round(float(x), 2) for x in r] for r in M.values]}}

def bp_card(key, label, s, sub=None):
    s = s.dropna(); last = s.index[-1]
    w = at(s, last - pd.Timedelta(days=7)); m = at(s, last - pd.DateOffset(months=1))
    v = float(s.iloc[-1])
    return {'k': key, 'label': label, 'v': round(v * 100, 1), 'd1w': r2((v - w) * 100, 1) if w is not None else None,
            'd1m': r2((v - m) * 100, 1) if m is not None else None, 'd': str(last.date()), 'spark': spark(s.iloc[-130:] * 100, 70), 'sub': sub}

def slopes(S):
    out = []
    for k, lab, a, b in [('2s10s', '2-year / 10-year slope', 'DGS10', 'DGS2'), ('3m10y', '3-month / 10-year slope', 'DGS10', 'DGS3MO'), ('5s30s', '5-year / 30-year slope', 'DGS30', 'DGS5')]:
        if a in S and b in S: out.append(bp_card(k, lab, (S[a] - S[b]).dropna()))
    return out

def spreads(S):
    out = []
    try:
        from market_snapshot import bbk
        for k, lab, us, t in [('us_de10', 'US − Germany, 10 years', 'DGS10', 'BBK:R10'), ('us_de2', 'US − Germany, 2 years', 'DGS2', 'BBK:R02')]:
            de = bbk(t)
            okk = chk(f'Bundesbank {t} récent', len(de) > 100 and (TODAY - de.index[-1]).days <= 7 and -2 < de.iloc[-1] < 12, f'{de.iloc[-1]:.2f} % au {de.index[-1].date()}' if len(de) else 'vide')
            if okk and us in S: out.append(bp_card(k, lab, (S[us] - de).dropna(), 'daily; Germany: Bundesbank (Svensson zero-coupon curve)'))
    except Exception as e: chk('Bundesbank (écarts US − Allemagne)', False, str(e)[:120])
    for c, lab in [('JP', 'US − Japan, 10 years'), ('GB', 'US − United Kingdom, 10 years')]:
        k = f'IRLTLT01{c}M156N'
        if k in S and 'DGS10' in S:
            us = S['DGS10'].resample('MS').mean()
            out.append(dict(bp_card(f'us_{c.lower()}10', lab, (us - S[k]).dropna()), sub='monthly averages; OECD via FRED'))
    return out

# ---------- Synthèse ----------
def zscore(s, n=60):
    s = s.dropna().iloc[-n:]; return r2((s.iloc[-1] - s.mean()) / s.std(), 2) if len(s) >= 20 and s.std() > 0 else None

def chg(s, sess): s = s.dropna(); return float(s.iloc[-1] - s.iloc[-1 - sess]) if len(s) > sess else None

def synth(S, Y):
    out = {}
    if all(k in S for k in ['WALCL', 'WTREGEN', 'RRPONTSYD']):
        w = S['WALCL'] / 1000; t = S['WTREGEN'].reindex(w.index).ffill() / 1000; r = S['RRPONTSYD'].reindex(w.index, method='ffill')
        net = (w - t - r).dropna()
        out['liquidity'] = {'v': round(float(net.iloc[-1]), 0), 'd13w': r2(chg(net, 13), 0), 'd': str(net.index[-1].date()), 'spark': spark(net.iloc[-53:], 53),
                            'parts': {'walcl': r2(w.iloc[-1], 0), 'tga': r2(t.iloc[-1], 0), 'rrp': r2(r.iloc[-1], 1)}}
    if 'DGS2' in S and 'DGS10' in S:
        C = pd.concat([S['DGS2'], S['DGS10']], axis=1).dropna(); C.columns = ['y2', 'y10']
        def regime(n):
            if len(C) <= n: return None
            dl = (C.iloc[-1] - C.iloc[-1 - n]) * 100; ds = dl.y10 - dl.y2; lvl = (dl.y10 + dl.y2) / 2
            name = 'stable' if abs(ds) < 5 else ('bear ' if lvl > 0 else 'bull ') + ('steepener' if ds > 0 else 'flattener')
            return {'n': n, 'regime': name, 'dslope_bp': round(ds, 1), 'dlevel_bp': round(lvl, 1)}
        out['curve'] = {'r5': regime(5), 'r20': regime(20), 'slope_bp': round(float(C.y10.iloc[-1] - C.y2.iloc[-1]) * 100, 1),
                        'y2': r2(C.y2.iloc[-1]), 'y2_d20': r2(chg(C.y2, 20) * 100, 1), 'y10': r2(C.y10.iloc[-1]), 'y10_d20': r2(chg(C.y10, 20) * 100, 1),
                        'd': str(C.index[-1].date()), 'spark2': spark(C.y2.iloc[-130:]), 'spark10': spark(C.y10.iloc[-130:])}
    en = []
    for k, lab, unit in [('DCOILWTICO', 'WTI crude oil', '$ per barrel'), ('DCOILBRENTEU', 'Brent crude oil', '$ per barrel'), ('DHHNGSP', 'Henry Hub natural gas', '$ per MMBtu')]:
        if k in S: s = S[k]; en.append({'label': lab, 'unit': unit, 'v': r2(s.iloc[-1]), 'z60': zscore(s), 'd20_pct': r2((s.iloc[-1] / s.iloc[-21] - 1) * 100, 1), 'd': str(s.index[-1].date()), 'spark': spark(s.iloc[-130:])})
    out['energy'] = en
    me = []
    if 'DFII10' in S: s = S['DFII10']; me.append({'label': '10-year real yield (TIPS)', 'kind': 'rate', 'v': r2(s.iloc[-1]), 'd20_bp': r2(chg(s, 20) * 100, 1), 'd': str(s.index[-1].date()), 'spark': spark(s.iloc[-130:])})
    if Y is not None:
        for lab, a, b, mult in [('Gold / silver ratio', 'GC=F', 'SI=F', 1), ('Copper / gold ratio (×1000)', 'HG=F', 'GC=F', 1000)]:
            if a in Y and b in Y:
                s = (Y[a] / Y[b] * mult).dropna()
                if len(s) > 60: me.append({'label': lab, 'kind': 'ratio', 'v': r2(s.iloc[-1], 3), 'z60': zscore(s), 'd': str(s.index[-1].date()), 'spark': spark(s.iloc[-130:])})
    out['metals'] = me
    eq = []
    if Y is not None and '^RUT' in Y and '^GSPC' in Y:
        s = (Y['^RUT'] / Y['^GSPC']).dropna(); eq.append({'label': 'Russell 2000 / S&P 500', 'kind': 'ratio', 'v': r2(s.iloc[-1], 4), 'z60': zscore(s), 'd': str(s.index[-1].date()), 'spark': spark(s.iloc[-130:])})
    if 'SP500' in S and 'DGS10' in S:
        C = pd.concat([S['SP500'].pct_change(fill_method=None), -S['DGS10'].diff()], axis=1).dropna().iloc[-60:]
        if len(C) >= 40: eq.append({'label': 'S&P 500 vs 10-year Treasury prices, correlation over 60 sessions', 'kind': 'corr', 'v': r2(C.corr().iloc[0, 1]), 'd': str(C.index[-1].date())})
    if 'VIXCLS' in S:
        s = S['VIXCLS']; y1 = s.iloc[-252:]
        eq.append({'label': 'VIX (S&P 500 implied volatility)', 'kind': 'level', 'v': r2(s.iloc[-1]), 'pct1y': r2((y1 <= s.iloc[-1]).mean() * 100, 0), 'd': str(s.index[-1].date()), 'spark': spark(s.iloc[-130:])})
    out['equities'] = eq
    return out

# ---------- Détail des séries ----------
def yoy(s):
    """Variation sur 12 mois calculée par date : un mois absent (octobre 2025, shutdown) donne une valeur vide, jamais un décalage."""
    q = s.copy(); q.index = q.index.to_period('M')
    y = pd.Series((q.values / q.reindex(q.index - 12).values - 1) * 100, index=q.index.to_timestamp())
    return y.dropna()

def mdiff(s):
    q = s.copy(); q.index = q.index.to_period('M')
    return pd.Series(q.values - q.reindex(q.index - 1).values, index=q.index.to_timestamp()).dropna()

def row_rate(k, S, lab=None):
    s = S[k]; last = s.index[-1]; v = float(s.iloc[-1]); m = at(s, last - pd.DateOffset(months=1)); y1 = s[s.index > last - pd.DateOffset(years=1)]
    return {'id': k, 'label': lab or SER[k][0], 'unit': '%', 'v': round(v, 2), 'd1m_bp': r2((v - m) * 100, 0) if m is not None else None,
            'lo1y': r2(y1.min()), 'hi1y': r2(y1.max()), 'd': str(last.date()), 'spark': spark(y1)}

def series_detail(S):
    G = []
    G.append({'k': 'rates', 'title': 'Rate and credit benchmarks', 'kind': 'rate',
              'rows': [row_rate(k, S) for k in ['DFII10', 'DFII5', 'T10YIE', 'T5YIE', 'BAMLH0A0HYM2', 'BAMLC0A0CM', 'MORTGAGE30US', 'SOFR', 'DFF'] if k in S]})
    G.append({'k': 'cb', 'title': 'Central banks', 'kind': 'rate',
              'rows': [row_rate(k, S) for k in ['DFEDTARU', 'DFEDTARL', 'IORB', 'ECBDFR', 'ECBMRRFR', 'ECBESTRVOLWGTTRMDMNRT', 'IUDSOIA'] if k in S]})
    liq = []
    for k in ['WALCL', 'WTREGEN', 'RRPONTSYD', 'WRESBAL']:
        if k not in S: continue
        s = S[k] / (1 if k == 'RRPONTSYD' else 1000); last = s.index[-1]; p = at(s, last - pd.DateOffset(weeks=13)); y1 = s[s.index > last - pd.DateOffset(years=1)]
        liq.append({'id': k, 'label': SER[k][0], 'unit': 'bn', 'v': round(float(s.iloc[-1]), 1), 'd13w': r2(float(s.iloc[-1]) - p, 1) if p is not None else None,
                    'lo1y': r2(y1.min(), 1), 'hi1y': r2(y1.max(), 1), 'd': str(last.date()), 'spark': spark(y1)})
    G.append({'k': 'liq', 'title': 'Dollar liquidity', 'kind': 'bn', 'rows': liq})
    mac = []
    for k, f in [('CPIAUCNS', yoy), ('CPILFENS', yoy), ('PCEPI', yoy), ('PCEPILFE', yoy), ('UNRATE', None), ('PAYEMS', 'diff'), ('ICSA', 'k'), ('GDPNOW', None), ('UMCSENT', None)]:
        if k not in S: continue
        s = S[k]
        if f is yoy: s = yoy(s)
        elif f == 'diff': s = mdiff(s)
        elif f == 'k': s = s / 1000
        unit = 'k' if f in ('diff', 'k') else ('idx' if k == 'UMCSENT' else '%')
        f0 = SER[k][2]; pd_ = s.index[-1] - (pd.Timedelta(days=7) if f0 == 'W' else pd.DateOffset(months=3 if f0 == 'Q' else 1))
        prev = s[s.index == pd_]   # valeur de la période précédente exactement (vide si le mois manque, ex. octobre 2025)
        mac.append({'id': k, 'label': SER[k][0], 'unit': unit, 'v': r2(s.iloc[-1], 2), 'prev': r2(prev.iloc[0], 2) if len(prev) else None,
                    'd': str(s.index[-1].date()), 'freq': SER[k][2], 'spark': spark(s.iloc[-24:] if SER[k][2] != 'W' else s.iloc[-52:], 52)})
    G.append({'k': 'macro', 'title': 'US macro', 'kind': 'macro', 'rows': mac})
    fx = []
    us = S['DGS10'].resample('MS').mean() if 'DGS10' in S else None
    for c, n in OECD.items():
        k = f'IRLTLT01{c}M156N'
        if k not in S: continue
        s = S[k]; d = s.index[-1]; u = float(us[us.index == d].iloc[0]) if us is not None and (us.index == d).any() else None
        fx.append({'id': k, 'label': n, 'unit': '%', 'v': r2(s.iloc[-1]), 'prev': r2(s.iloc[-2]), 'vs_us_bp': r2((float(s.iloc[-1]) - u) * 100, 0) if u is not None else None,
                   'd': str(d.date()), 'spark': spark(s.iloc[-36:], 36)})
    G.append({'k': 'fx10', 'title': 'Foreign 10-year yields', 'kind': 'fx10', 'rows': fx, 'sub': 'monthly averages, OECD via FRED'})
    return G

def transmission(S, Y):
    cols = {}
    if 'SP500' in S: cols['S&P 500'] = S['SP500'].pct_change(fill_method=None)
    if 'DGS2' in S: cols['US 2Y'] = S['DGS2'].diff()
    if 'DGS10' in S: cols['US 10Y'] = S['DGS10'].diff()
    if 'DTWEXBGS' in S: cols['Dollar'] = S['DTWEXBGS'].pct_change(fill_method=None)
    if Y is not None and 'GC=F' in Y: cols['Gold'] = Y['GC=F'].pct_change(fill_method=None)
    if 'DCOILWTICO' in S: cols['WTI'] = S['DCOILWTICO'].pct_change(fill_method=None)
    if 'BAMLH0A0HYM2' in S: cols['HY spread'] = S['BAMLH0A0HYM2'].diff()
    if 'VIXCLS' in S: cols['VIX'] = S['VIXCLS'].diff()
    C = pd.concat(cols, axis=1).dropna().iloc[-60:]
    if len(C) < 40: return None
    return {'names': list(C.columns), 'm': [[round(float(x), 2) for x in r] for r in C.corr().values], 'n': len(C), 'd': str(C.index[-1].date())}

def main():
    S = fetch_all()
    try:
        Y = yf.download(['GC=F', 'SI=F', 'HG=F', '^RUT', '^GSPC', '^TNX'], period='2y', progress=False)['Close']
        Y.index = pd.to_datetime(Y.index).tz_localize(None)
    except Exception as e: Y = None; chk('Cours Yahoo (or, argent, cuivre, indices)', False, str(e)[:100])
    # Contrôle croisé : 10 ans FRED contre ^TNX Yahoo à la même date
    if Y is not None and 'DGS10' in S and '^TNX' in Y:
        j = pd.concat([S['DGS10'], Y['^TNX']], axis=1).dropna()
        if len(j):
            diff = abs(j.iloc[-1, 0] - j.iloc[-1, 1])
            if not chk('Taux 10 ans : FRED contre Yahoo ^TNX (écart < 8 pb)', diff < 0.08, f'{j.iloc[-1, 0]:.2f} contre {j.iloc[-1, 1]:.2f} au {j.index[-1].date()}'):
                for k, _ in MATS: S.pop(k, None)
    try: fed = fed_block(S)
    except Exception as e: fed = None; chk('Fed : chemin implicite', False, f'{type(e).__name__}: {str(e)[:120]}')
    groups = series_detail(S)
    if fed and fed['range_src'] != 'FRED target range':   # décision déjà connue par l'IORB, pas encore reportée par FRED dans la fourchette
        for g in groups:
            for r in g['rows']:
                if r['id'] in ('DFEDTARU', 'DFEDTARL'):
                    nv = fed['range'][1 if r['id'] == 'DFEDTARU' else 0]; dlt = round((nv - r['v']) * 100)
                    r.update(v=nv, d=fed['range_asof'], d1m_bp=(r['d1m_bp'] or 0) + dlt, hi1y=max(r['hi1y'], nv), lo1y=min(r['lo1y'], nv),
                             spark=r['spark'] + [nv], note='from IORB + 0.10; FRED target series not yet updated')
    out = {'generated': dt.datetime.now(dt.timezone.utc).isoformat(timespec='minutes'), 'fed': fed, 'curve': curve_block(S), 'slopes': slopes(S),
           'spreads': spreads(S), 'synth': synth(S, Y), 'groups': groups, 'transmission': transmission(S, Y),
           'checks': checks, 'sources': {'fred': 'https://fred.stlouisfed.org', 'bundesbank': 'https://www.bundesbank.de/en/statistics/money-and-capital-markets/interest-rates-and-yields',
                                         'futures': 'CBOT 30-day Federal Funds futures (Yahoo Finance)'}}
    json.dump(out, open(f'{OUT}/macro.json', 'w'), separators=(',', ':'), allow_nan=False)
    bad = [c for c in checks if not c['ok']]
    for c in checks: print(('OK   ' if c['ok'] else 'ATTENTION'), c['test'], '—', c['detail'])
    print(f"macro.json : Fed {'oui' if fed else 'NON'}, {len(checks) - len(bad)}/{len(checks)} contrôles OK")

if __name__ == '__main__':
    import os; os.makedirs(OUT, exist_ok=True); main()
