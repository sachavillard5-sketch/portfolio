"""Banc de test — panel mensuel point-in-time des fondamentaux US (comptes SEC), tels qu'ils étaient connus à chaque fin de mois :
seuls les chiffres DÉPOSÉS avant la date comptent (première version publiée ; les retraitements ultérieurs sont ignorés).
Flux (CA, résultat, cash-flows…) = somme des 4 derniers trimestres (trimestres isolés, ou déduits des cumuls depuis le début de
l'exercice : T2 = S1 - T1, etc.) ; postes de bilan = dernier arrêté publié.
Usage : python3 sec_panel.py -> ../data/research/sec_panel.pkl"""
import json, bisect, numpy as np, pandas as pd, warnings
from datetime import date
warnings.filterwarnings('ignore')
R = '../data/research'
MONTHS = pd.date_range('2013-06-30', '2026-10-31', freq='ME')
D = lambda s: date.fromisoformat(s)

FLOW = {'rev': ['Revenues', 'RevenueFromContractWithCustomerExcludingAssessedTax', 'SalesRevenueNet', 'RevenueFromContractWithCustomerIncludingAssessedTax'],
        'ni': ['NetIncomeLoss', 'ProfitLoss', 'NetIncomeLossAvailableToCommonStockholdersBasic'], 'gp': ['GrossProfit'],
        'cogs': ['CostOfRevenue', 'CostOfGoodsAndServicesSold'], 'opi': ['OperatingIncomeLoss'],
        'da': ['DepreciationDepletionAndAmortization', 'DepreciationAndAmortization'], 'ocf': ['NetCashProvidedByUsedInOperatingActivities'],
        'capex': ['PaymentsToAcquirePropertyPlantAndEquipment'], 'div': ['PaymentsOfDividends', 'PaymentsOfDividendsCommonStock'],
        'bb': ['PaymentsForRepurchaseOfCommonStock'], 'intexp': ['InterestExpense']}
INST = {'assets': ['Assets'], 'liab': ['Liabilities'], 'equity': ['StockholdersEquity'], 'ca': ['AssetsCurrent'], 'cl': ['LiabilitiesCurrent'],
        'inv': ['InventoryNet'], 'cash': ['CashAndCashEquivalentsAtCarryingValue'], 'ltd': ['LongTermDebt'], 'ltd_nc': ['LongTermDebtNoncurrent'],
        'ltd_c': ['LongTermDebtCurrent', 'DebtCurrent'], 'stb': ['ShortTermBorrowings'], 'shares': ['EntityCommonStockSharesOutstanding']}

def quarters(rows):
    """Trimestres isolés {fin: (valeur, date de dépôt)} à partir des faits (début, fin, valeur, ..., déposé)."""
    first = {}
    for st, en, v, form, fp, fy, filed in rows:
        if not st or v is None or not filed: continue
        k = (st, en)
        if k not in first or filed < first[k][1]: first[k] = (v, filed)   # première version publiée
    q = {}
    cum = []
    for (st, en), (v, filed) in first.items():
        dur = (D(en) - D(st)).days
        if 80 <= dur <= 100: q.setdefault(en, (v, filed))
        if 80 <= dur <= 380: cum.append((D(st), D(en), v, filed, dur, en))
    # cumuls depuis le début de l'exercice -> trimestres isolés ; débuts d'exercice comparés à ±7 jours (exercices de 52/53 semaines)
    cum.sort(key=lambda x: (x[1], x[4]))
    for st1, en1, v1, f1, d1, e1 in cum:
        if e1 in q or d1 < 170: continue
        prev = [c for c in cum if abs((c[0] - st1).days) <= 7 and 80 <= (en1 - c[1]).days <= 100]
        if prev:
            st0, en0, v0, f0, d0, e0 = max(prev, key=lambda c: c[1])
            q[e1] = (v1 - v0, max(f0, f1))
    return q

def merge_q(facts, tags):
    """Fusion des intitulés possibles (une société change parfois d'intitulé) : pour chaque trimestre, la PREMIÈRE valeur publiée,
    tous intitulés confondus (sinon un intitulé publié plus tard masquerait la valeur connue à la date)."""
    out = {}
    for t in tags:
        for en, vf in quarters(facts.get(t, [])).items():
            if en not in out or vf[1] < out[en][1]: out[en] = vf
    return out

def instants(facts, tags):
    out = {}
    for t in tags:
        for st, en, v, form, fp, fy, filed in facts.get(t, []):
            if v is None or not filed: continue
            if en not in out or filed < out[en][1]: out[en] = (v, filed)
    return out

def ttm_at(q, t, back=0):
    """Somme des 4 trimestres connus à la date t ; back=1 : les 4 trimestres d'un an plus tôt ; back=3 : trois ans plus tôt."""
    known = sorted((en, v) for en, (v, f) in q.items() if f <= t)
    if len(known) < 4 + 4 * back: return np.nan, None
    last = D(known[-1][0])
    if (D(t) - last).days > 200: return np.nan, None   # dernier trimestre connu trop ancien (intitulé abandonné, société en retard)
    tgt = date.fromordinal(last.toordinal() - 365 * back)
    sel = [(en, v) for en, v in known if -20 <= (tgt - D(en)).days <= 300]
    if len(sel) < 4: return np.nan, None
    sel = sel[-4:]
    if (D(sel[-1][0]) - D(sel[0][0])).days > 300: return np.nan, None
    return float(sum(v for _, v in sel)), sel[-1][0]

def last_q(q, t, back=0):
    known = sorted((en, v) for en, (v, f) in q.items() if f <= t)
    if not known: return np.nan
    if back == 0: return float(known[-1][1])
    tgt = date.fromordinal(D(known[-1][0]).toordinal() - 365)
    c = [v for en, v in known if abs((D(en) - tgt).days) <= 20]
    return float(c[-1]) if c else np.nan

def inst_at(x, t):
    k = [(en, v) for en, (v, f) in x.items() if f <= t]
    if not k: return np.nan, None
    en, v = max(k)
    if (D(t) - D(en)).days > 400: return np.nan, None   # bilan trop ancien
    return float(v), en

def company(rec):
    F = rec['facts']; Q = {k: merge_q(F, tags) for k, tags in FLOW.items()}; I = {k: instants(F, tags) for k, tags in INST.items()}
    if not Q['rev'] and not Q['ni']: return []
    rows = []
    for m in MONTHS:
        t = m.strftime('%Y-%m-%d'); r = {'sym': rec['sym'], 'date': m, 'sector': rec['sector'], 'industry': rec['industry']}
        for k in FLOW:
            r[k + '_ttm'], e_ = ttm_at(Q[k], t)
            if k == 'rev': end = e_
        if np.isnan(r['rev_ttm']) and np.isnan(r['ni_ttm']): continue
        r['rev_ttm_1y'], _ = ttm_at(Q['rev'], t, 1); r['rev_ttm_3y'], _ = ttm_at(Q['rev'], t, 3); r['ni_ttm_1y'], _ = ttm_at(Q['ni'], t, 1)
        r['ni_q'] = last_q(Q['ni'], t); r['ni_q_1y'] = last_q(Q['ni'], t, 1)
        for k in INST:
            r[k], e = inst_at(I[k], t)
            if k == 'shares': r['shares_end'] = e   # date du nombre d'actions (pour l'ajuster des divisions d'actions ultérieures)
        r['last_end'] = end
        rows.append(r)
    return rows

if __name__ == '__main__':
    out = []; n = 0
    with open(f'{R}/sec/facts.jsonl') as f:
        for line in f:
            out += company(json.loads(line)); n += 1
            if n % 250 == 0: print(n, 'sociétés —', len(out), 'lignes', flush=True)
    P = pd.DataFrame(out)
    P['debt'] = P['ltd'].fillna(P['ltd_nc'].fillna(0) + P['ltd_c'].fillna(0)) + P['stb'].fillna(0)
    P['gp_ttm'] = P['gp_ttm'].fillna(P['rev_ttm'] - P['cogs_ttm'])
    P.to_pickle(f'{R}/sec_panel.pkl'); print('TERMINÉ', n, 'sociétés,', len(P), 'lignes')
