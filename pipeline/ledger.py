"""Historique réel du compte, importé depuis le relevé de compte du broker (décision de Sacha du 27/11/2026 : le site affiche la vraie
performance, recalculée chaque jour, à la place du pro forma et des chiffres figés du compte).

Le registre (ledger.json, sauvegardé dans state/) ne contient AUCUNE donnée personnelle : ni IBAN, ni adresse, ni libellé de
paiement par carte. Seulement : instruments (ISIN -> ticker), ordres (date, ISIN, sens, quantité, montant), flux externes par jour
(versements +, paiements carte et retraits -) et revenus (dividendes, intérêts).

  python3 ledger.py import releve.txt   -> (re)crée ledger.json et positions.json à partir du texte du relevé (pdftotext -raw)
  python3 ledger.py check               -> rejoue le registre et affiche positions, valeur et performances

Conventions :
  - argent investi net = versements - paiements carte et retraits (validé par Sacha le 27/11/2026) ;
  - performance « depuis l'origine », « 1 an », « YTD » = pondérée dans le temps (TWR, flux en début de journée), la mesure des gérants,
    insensible aux versements et aux dépenses ; TRI = rendement annuel de l'argent investi (pondéré par les capitaux) ;
  - prix de revient d'une ligne = coût moyen pondéré des titres encore détenus (une vente retire du coût au prorata).
"""
import re, json, sys, os, numpy as np, pandas as pd, warnings
warnings.filterwarnings('ignore')
L = 'ledger.json'
MOIS = {'janv.': 1, 'févr.': 2, 'mars': 3, 'avr.': 4, 'mai': 5, 'juin': 6, 'juil.': 7, 'août': 8, 'sept.': 9, 'oct.': 10, 'nov.': 11, 'déc.': 12}

# ---------------------------------------------------------------- 1. lecture du relevé (texte « pdftotext -raw »)
def parse_statement(txt):
    dre = re.compile(r'^(\d{1,2}) (' + '|'.join(re.escape(m) for m in MOIS) + r')$')
    amt = re.compile(r'(-?\d[\d ]*,\d{2}) €')
    foot = ('TRADE REPUBLIC', 'Trade Republic Bank', 'Brunnenstra', '10119 Berlin', 'Généré le', 'www.trade', 'AG Charl', 'Identifiant',
            'Directeurs', 'Andreas', 'Gernot', 'Christian', 'Thomas', 'DATE TYPE', 'ENTRÉE', 'SORTIE', "D'ARGENT", 'SOLDE')
    Ls = [l.strip() for l in txt.split('\n')]
    isdate = lambda i: dre.match(Ls[i]) and i + 1 < len(Ls) and re.match(r'^20\d\d$', Ls[i + 1])
    i, blocks = 0, []
    while i < len(Ls):
        if isdate(i):
            m = dre.match(Ls[i]); b = {'date': f'{Ls[i+1]}-{MOIS[m.group(2)]:02d}-{int(m.group(1)):02d}', 'lines': []}; i += 2
            while i < len(Ls) and not isdate(i):
                if Ls[i] and not any(Ls[i].startswith(f) for f in foot) and not re.match(r'^Page \d+ de', Ls[i]): b['lines'].append(Ls[i])
                i += 1
            blocks.append(b)
        else: i += 1
    per = re.search(r'(\d{1,2}) (' + '|'.join(re.escape(m) for m in MOIS) + r') (20\d\d) - (\d{1,2}) (' + '|'.join(re.escape(m) for m in MOIS) + r') (20\d\d)', txt)
    period = (f'{per[3]}-{MOIS[per[2]]:02d}-{int(per[1]):02d}', f'{per[6]}-{MOIS[per[5]]:02d}-{int(per[4]):02d}') if per else None
    tx, prev = [], 0.0
    for b in blocks:
        t = ' '.join(b['lines'])
        a = [float(x.replace(' ', '').replace(',', '.')) for x in amt.findall(t)]
        if not a: continue
        bal = a[-1]; delta = round(bal - prev, 2); prev = bal   # montant signé = variation du solde (indépendant des colonnes)
        typ = 'Exécution' if t.startswith('Exécution') else t.split(' ')[0]
        isin = re.search(r'\b([A-Z]{2}[A-Z0-9]{9}\d)\b', t); q = re.search(r'quantity: ([\d.]+)', t)
        side = 'buy' if re.search(r'Achat|Buy trade|Savings plan', t) else ('sell' if re.search(r'Vente|Sell trade', t) else None)
        tx.append({'date': b['date'], 'type': typ, 'amount': delta, 'balance': bal, 'isin': isin.group(1) if isin else None,
                   'qty': float(q.group(1)) if q else None, 'side': side, 'desc': t})
    if period and tx: tx[-1]['period'] = period   # période couverte par le relevé (en-tête)
    return tx

# ---------------------------------------------------------------- 2. instruments et cours
def despike(s, k=1.5):
    """Écarte les cours aberrants isolés de la source (ex. HSBC Hang Seng Tech le 24/10/2025 : ×7,8 puis retour le lendemain) :
    cours à plus de ×1,5 (ou moins de ÷1,5) de la médiane des 5 séances centrées -> remplacé par le cours précédent.
    Un vrai saut durable (rachat, publication) n'est pas touché : la médiane le suit dès le lendemain."""
    m = s.rolling(5, center=True, min_periods=3).median()
    bad = (np.log(s / m).abs() > np.log(k)).fillna(False)
    return s.mask(bad).ffill()

def eur_prices(instr, start, end):
    """Cours de clôture en euros de tous les instruments (ticker Yahoo), calendrier quotidien, prolongés le week-end."""
    import yfinance as yf
    tick = sorted({v['ticker'] for v in instr.values() if v.get('ticker')})
    raw = yf.download(tick + ['EURUSD=X', 'EURGBP=X', 'EURHKD=X', 'EURSEK=X', 'EURCHF=X', 'EURJPY=X'], start=start, end=end + pd.Timedelta(days=1),
                      auto_adjust=False, progress=False)['Close']
    raw.index = pd.to_datetime(raw.index).tz_localize(None)
    # filtre des cours aberrants sur les seules séances de chaque instrument (avant de prolonger les cours les jours sans cotation)
    raw = raw.apply(lambda col: despike(col.dropna()).reindex(raw.index)).ffill()
    fx = {'USD': 'EURUSD=X', 'GBP': 'EURGBP=X', 'HKD': 'EURHKD=X', 'SEK': 'EURSEK=X', 'CHF': 'EURCHF=X', 'JPY': 'EURJPY=X'}
    out = {}
    for v in instr.values():
        t, c = v.get('ticker'), v.get('ccy')
        if not t or t not in raw or not raw[t].notna().any(): continue
        s = raw[t]
        out[t] = s if c == 'EUR' else (s / 100 / raw[fx['GBP']] if c == 'GBp' else s / raw[fx[c]])
    days = pd.date_range(start, end, freq='D')
    P = pd.DataFrame(out)
    return P.reindex(P.index.union(days)).ffill().reindex(days)

def resolve(isin):
    """ISIN -> instrument (ticker Yahoo, devise, nom) pour un ISIN nouveau ; crypto : <SYMBOLE>-EUR ; produits sans cours (turbos) : ticker None."""
    import yfinance as yf
    m = re.match(r'^XF000([A-Z]+?)\d+$', isin)
    if m: return {'ticker': f'{m.group(1)}-EUR', 'ccy': 'EUR', 'type': 'Crypto'}
    try:
        q = [x for x in yf.Search(isin, max_results=8).quotes if x.get('symbol')]
    except Exception: q = []
    if not q: return {'ticker': None, 'ccy': None, 'type': 'Other'}
    us = [x for x in q if '.' not in x['symbol']] if isin.startswith('US') else []
    s = (us or q)[0]['symbol']
    try: c = yf.Ticker(s).fast_info['currency']
    except Exception: c = None
    return {'ticker': s, 'ccy': c, 'type': (q[0].get('quoteType') or 'EQUITY').title().replace('Equity', 'Stock'), 'name': q[0].get('shortname')}

# ---------------------------------------------------------------- 3. construction du registre
def build(tx, instr, aliases=None):
    """tx (relevé) -> registre. Les quantités absentes des plus anciens relevés sont estimées (montant / cours du jour) puis recalées :
    facteur unique par ligne tel que la position, au plus bas, revienne exactement à zéro (ligne soldée) ; aller-retour sans aucune
    quantité connue : la vente solde l'achat."""
    aliases = aliases or {}
    T = pd.DataFrame(tx); T['date'] = pd.to_datetime(T['date'])
    ex = T[(T['type'] == 'Exécution') & T['side'].notna()].copy()
    for a, (b, k) in aliases.items():
        m = ex['isin'] == a; ex.loc[m, 'qty'] = ex.loc[m, 'qty'] * k; ex.loc[m, 'isin'] = b
    for i in ex['isin'].unique():
        if i not in instr: instr[i] = resolve(i)
    for v in instr.values():   # libellés : sans numéros d'ordre ni références internes du relevé
        if v.get('name'): v['name'] = re.sub(r'\s+', ' ', re.sub(r'\b\d{8,}\b|\bKW\b', '', v['name'])).strip(' ,')
    P = eur_prices(instr, T['date'].min() - pd.Timedelta(days=7), T['date'].max())
    ex['est'] = ex['qty'].isna()
    for k, r in ex[ex['est']].iterrows():
        t = instr.get(r['isin'], {}).get('ticker'); p = P[t].asof(r['date']) if t in P else np.nan
        ex.loc[k, 'qty'] = abs(r['amount']) / p if p and np.isfinite(p) else np.nan
    ex['sq'] = np.where(ex['side'] == 'buy', 1, -1) * ex['qty']
    for isin, g in ex.groupby('isin'):
        e = g[g['est']]
        if e.empty: continue
        if not (~g['est']).any():   # aucune quantité connue
            b, s = e[e['side'] == 'buy'].index, e[e['side'] == 'sell'].index
            if e['sq'].isna().all():
                ex.loc[b, 'qty'] = 1.0 / len(b); ex.loc[s, 'qty'] = 1.0 / max(len(s), 1)
            elif len(s) and ex.loc[s, 'sq'].sum(): ex.loc[s, 'qty'] *= -ex.loc[b, 'sq'].sum() / ex.loc[s, 'sq'].sum()
            continue
        known = np.where(g['est'], 0, g['sq']).cumsum(); est = np.where(g['est'], g['sq'].fillna(0), 0).cumsum()
        with np.errstate(divide='ignore', invalid='ignore'): f = np.where(est > 0, -known / est, np.nan)
        f = np.nanmax(f) if np.isfinite(f).any() else 1.0
        if f > 0: ex.loc[e.index, 'qty'] *= f
    ex['qty'] = ex['qty'].astype(float)
    trades = [[str(r['date'].date()), r['isin'], r['side'], round(float(r['qty']), 8), round(float(r['amount']), 2), bool(r['est'])] for _, r in ex.iterrows()]
    ext = T[T['type'].isin(['Virement', 'Parrainage', 'Avoir'])].groupby('date')['amount'].sum()
    inc = T[T['type'].isin(['Rendement', 'Intérêts'])]
    other = T[~T['type'].isin(['Virement', 'Parrainage', 'Avoir', 'Rendement', 'Intérêts']) & ~T.index.isin(ex.index)]
    if len(other): print('ATTENTION opérations non classées :', len(other), other['type'].value_counts().to_dict())
    per = next((x.get('period') for x in tx if x.get('period')), None) or (str(T['date'].min().date()), str(T['date'].max().date()))
    xf = T[T['type'].isin(['Virement', 'Parrainage', 'Avoir'])]['amount']
    return {'source': f"Account statement {per[0]} → {per[1]}", 'as_of': per[1],
            'deposits_total': round(float(xf[xf > 0].sum()), 2), 'withdrawals_total': round(float(-xf[xf < 0].sum()), 2),
            'imported': pd.Timestamp.now().strftime('%Y-%m-%d'), 'final_balance_statement': float(T['balance'].iloc[-1]),
            'instruments': instr, 'trades': trades,
            'flows': [[str(d.date()), round(float(a), 2)] for d, a in ext.items() if abs(a) > 1e-9],
            'income': [[str(r['date'].date()), round(float(r['amount']), 2), 'dividend' if r['type'] == 'Rendement' else 'interest'] for _, r in inc.iterrows()],
            'other': [[str(r['date'].date()), round(float(r['amount']), 2)] for _, r in other.iterrows()]}

# ---------------------------------------------------------------- 4. rejeu : positions, valeur, performances
def replay(G, P=None, end=None):
    end = pd.Timestamp(end or pd.Timestamp.now().normalize() - pd.Timedelta(days=1))
    instr = G['instruments']
    tr = pd.DataFrame(G['trades'], columns=['date', 'isin', 'side', 'qty', 'amount', 'est']); tr['date'] = pd.to_datetime(tr['date'])
    start = tr['date'].min()
    if P is None: P = eur_prices(instr, start - pd.Timedelta(days=7), end)
    days = pd.date_range(min(start, pd.to_datetime(G['flows'][0][0])), end, freq='D')
    P = P.reindex(P.index.union(days)).ffill().reindex(days)
    tr['sq'] = np.where(tr['side'] == 'buy', 1, -1) * tr['qty']
    H = tr.pivot_table(index='date', columns='isin', values='sq', aggfunc='sum').reindex(days).fillna(0).cumsum()
    H = H.where(H.abs() > 1e-6, 0)
    val = pd.DataFrame(index=days)
    for isin in H.columns:
        t = instr.get(isin, {}).get('ticker')
        if t and t in P: val[isin] = H[isin] * P[t]
        else:   # sans cours (turbos, mini-futures, détenus quelques jours) : dernier prix d'exécution connu
            g = tr[tr['isin'] == isin]; p = (g['amount'].abs() / g['qty']).groupby(g['date']).mean().reindex(days).ffill().bfill()
            val[isin] = H[isin] * p
    # trésorerie = cumul de tous les mouvements du compte (ordres, flux externes, revenus) : elle doit retomber sur le solde du relevé
    mv = [(x[0], x[4]) for x in G['trades']] + [(d, a) for d, a in G['flows']] + [(d, a) for d, a, _ in G['income']] + [(d, a) for d, a in (G.get('other') or [])]
    mv = pd.DataFrame(mv, columns=['d', 'a']); mv['d'] = pd.to_datetime(mv['d'])
    cash = mv.groupby('d')['a'].sum().reindex(days).fillna(0).cumsum()
    V = val.sum(axis=1) + cash
    ext = pd.DataFrame(G['flows'], columns=['d', 'a']).assign(d=lambda x: pd.to_datetime(x.d)).groupby('d')['a'].sum().reindex(days).fillna(0)
    base = V.shift(1).fillna(0) + ext
    r = (V / base - 1).where(base > 5).fillna(0)
    twr = (1 + r).cumprod()
    # positions actuelles et prix de revient (coût moyen pondéré)
    book = {}
    for _, x in tr.sort_values('date', kind='stable').iterrows():
        q, c = book.get(x['isin'], (0.0, 0.0))
        if x['side'] == 'buy': q, c = q + x['qty'], c + abs(x['amount'])
        else:
            if q > 1e-12: c *= max(0.0, 1 - x['qty'] / q)
            q -= x['qty']
        # quantité non bornée (cohérente avec les positions rejouées : une quantité estimée peut faire passer la ligne un instant sous zéro) ;
        # coût remis à zéro quand la ligne est soldée
        book[x['isin']] = (q, c if q > 1e-6 else 0.0)
    return {'days': days, 'H': H, 'value': V, 'cash': cash, 'ext': ext, 'twr': twr, 'r': r, 'book': book}

def irr(flows, final_date, final_value):
    cf = [(pd.Timestamp(d), -a) for d, a in flows] + [(pd.Timestamp(final_date), final_value)]
    t0 = cf[0][0]; npv = lambda rate: sum(v / (1 + rate) ** ((d - t0).days / 365.25) for d, v in cf)
    lo, hi = -0.99, 10.0
    if npv(lo) * npv(hi) > 0: return None
    for _ in range(200):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if npv(mid) > 0 else (lo, mid)
    return mid

def period(twr, a, b):
    s = twr[twr.index <= pd.Timestamp(b)]; s0 = twr[twr.index <= pd.Timestamp(a)]
    return float(s.iloc[-1] / (s0.iloc[-1] if len(s0) else 1.0) - 1)

def positions_json(G, R, old=None):
    """positions.json (format du pipeline) à partir du registre : parts exactes, prix de revient réel ; noms repris de l'ancien fichier si possible."""
    names = {p['ticker']: p for p in ((old or {}).get('positions') or [])}
    pos = []
    for isin, (q, c) in sorted(R['book'].items(), key=lambda kv: -kv[1][1]):
        if q <= 1e-6: continue
        ins = G['instruments'][isin]; t = ins['ticker']; prev = names.get(t, {})
        pos.append({'name': prev.get('name') or ins.get('name') or isin, 'ticker': t, 'isin': isin, 'yf_ccy': 'EUR' if ins['ccy'] == 'EUR' else ins['ccy'],
                    'type': prev.get('type') or ins.get('type') or 'Stock', 'shares': round(q, 6), 'cost_eur': round(c, 2)})
    dep = sum(a for _, a in G['flows'] if a > 0); out = -sum(a for _, a in G['flows'] if a < 0)
    return {'as_of': G['as_of'], 'source': f"Account transaction history ({G['source']}), imported {G['imported']}", 'inception': G['trades'][0][0],
            'cash_eur': round(float(R['cash'].iloc[-1]), 2), 'positions': pos, 'invested_eur': round(dep - out, 2),
            'invested_note': "Net invested = deposits minus card payments and withdrawals (validated by Sacha on 27/11/2026).", 'ledger': True}

if __name__ == '__main__':
    if sys.argv[1] == 'import':
        old = json.load(open('positions.json')) if os.path.exists('positions.json') else None
        prevG = json.load(open(L)) if os.path.exists(L) else {}
        instr = dict(prevG.get('instruments') or {})
        if len(sys.argv) > 3: instr.update(json.load(open(sys.argv[3])))   # table d'instruments vérifiée (premier import)
        tx = parse_statement(open(sys.argv[2]).read())
        aliases = {k: tuple(v) for k, v in (prevG.get('aliases') or {}).items()}
        if len(sys.argv) > 4: aliases.update({k: tuple(v) for k, v in json.load(open(sys.argv[4])).items()})
        G = build(tx, instr, aliases); G['aliases'] = {k: list(v) for k, v in aliases.items()}
        R = replay(G, end=G['as_of'])
        gap = float(R['cash'].iloc[-1]) - G['final_balance_statement']
        print(f"{len(tx)} opérations ; solde rejoué {R['cash'].iloc[-1]:.2f} € vs relevé {G['final_balance_statement']:.2f} € (écart {gap:+.2f})")
        assert abs(gap) < 0.01, 'le solde rejoué ne correspond pas au relevé'
        json.dump(G, open(L, 'w'), ensure_ascii=False)
        PJ = positions_json(G, R, old); json.dump(PJ, open('positions.json', 'w'), ensure_ascii=False, indent=1)
        print(len(PJ['positions']), 'lignes ; investi net', PJ['invested_eur'], '€')
    elif sys.argv[1] == 'check':
        G = json.load(open(L)); R = replay(G)
        d = R['days'][-1]; V = float(R['value'].iloc[-1])
        print('valeur', round(V, 2), '€ au', d.date(), '| TWR origine', round(period(R['twr'], '2000-01-01', d) * 100, 2), '% | 1 an',
              round(period(R['twr'], d - pd.DateOffset(years=1), d) * 100, 2), '% | TRI', round((irr(G['flows'], d, V) or np.nan) * 100, 2), '%/an')
