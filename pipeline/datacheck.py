"""Alertes de qualité des données (règle n°1, architecture des données du 1/10/2026), ajoutées le 2/10/2026 :
  1. comptes trop anciens : dernier trimestre publié il y a plus de 200 jours (ou dernier exercice il y a plus de 550 jours) ;
  2. saut de cours : variation de plus de 40 % sur une des 5 dernières séances (hors division d'actions, déjà ajustée) ;
  3. écart anormal d'une semaine sur l'autre : un chiffre des comptes (CA, résultat, EBITDA, dette, trésorerie, nombre d'actions)
     qui varie de plus de 50 % alors qu'aucun nouveau trimestre n'a été publié ;
  4. archive trimestrielle des fondamentaux de toute la base (historique point-in-time que Yahoo ne garde pas hors États-Unis).
Les alertes sont affichées sur la fiche de l'action (⚠) et comptées dans verify.py ; elles ne modifient pas le score."""
import json, os, datetime as dt
import numpy as np, pandas as pd

# champs BRUTS de la fiche Yahoo (et non les montants recalés par l'analyse approfondie de l'univers serré, qui changent de source quand
# une société entre ou sort de l'univers serré)
FIELDS = {'totalRevenue': 'CA', 'netIncomeToCommon': 'résultat net', 'ebitda_yahoo': 'EBITDA', 'totalDebt': 'dette', 'totalCash': 'trésorerie', 'sharesOutstanding': "nombre d'actions"}
ARCHIVE_FIELDS = ['symbol', 'longName', 'currency', 'financialCurrency', 'country', 'sector', 'industry', 'currentPrice', 'marketCap', 'sharesOutstanding',
                  'totalRevenue', 'netIncomeToCommon', 'ebitda', 'grossMargins', 'operatingMargins', 'profitMargins', 'returnOnEquity', 'returnOnAssets',
                  'revenueGrowth', 'earningsGrowth', 'totalDebt', 'totalCash', 'freeCashflow', 'operatingCashflow', 'bookValue', 'trailingEps', 'forwardEps',
                  'trailingPE', 'forwardPE', 'priceToBook', 'enterpriseToEbitda', 'dividendYield', 'payoutRatio', 'beta', 'recommendationMean',
                  'targetMeanPrice', 'numberOfAnalystOpinions', 'heldPercentInsiders', 'heldPercentInstitutions', 'shortPercentOfFloat',
                  'mostRecentQuarter', 'lastFiscalYearEnd']

def _epoch_date(v):
    try:
        v = float(v)
        return dt.datetime.utcfromtimestamp(v).date() if np.isfinite(v) and v > 0 else None
    except Exception: return None

# Places où la publication trimestrielle est obligatoire (seuil 200 jours) ; ailleurs (Royaume-Uni, Europe, Hong Kong, Australie, Afrique du Sud…)
# beaucoup de sociétés ne publient que des comptes semestriels : seuil 290 jours (constat du 2/10/2026 : Tesco, ABF, Sainsbury signalés à tort à 215-245 jours)
QUARTERLY_REGIONS = {'us', 'ca', 'jp', 'kr', 'tw', 'cn', 'in', 'br', 'mx', 'il', 'sa', 'tr', 'id', 'th', 'my', 'ph', 'cl'}
def stale(df, today):
    out = {}
    for s, r in df.iterrows():
        q = _epoch_date(r.get('mostRecentQuarter')); fy = _epoch_date(r.get('lastFiscalYearEnd'))
        lim = 200 if r.get('region') in QUARTERLY_REGIONS else 290
        if q and (today - q).days > lim: out[s] = f"Derniers comptes trimestriels au {q} ({(today - q).days} jours) — données anciennes"
        elif not q and fy and (today - fy).days > 550: out[s] = f"Dernier exercice publié au {fy} ({(today - fy).days} jours) — données anciennes"
    return out

def price_jumps(prices, n=5, thr=0.40):
    out = {}
    for s, x in prices.items():
        try:
            c = x['Close'].dropna().iloc[-(n + 1):]
            r = c.pct_change().dropna()
            big = r[r.abs() > thr]
            if len(big): out[s] = 'Saut de cours de ' + ', '.join(f'{v*100:+.0f} % le {d.date()}' for d, v in big.items()) + ' — à vérifier (division, erreur de cotation ou événement)'
        except Exception: pass
    return out

def week_over_week(df, path, today, thr=0.5):
    """Compare aux valeurs d'il y a au moins 6 jours ; met à jour l'instantané une fois par semaine. Retourne (alertes, nombre comparé)."""
    prev = json.load(open(path)) if os.path.exists(path) else None
    out, n = {}, 0
    if prev and (today - dt.date.fromisoformat(prev['date'])).days >= 6:
        P = prev['rows']
        for s, r in df.iterrows():
            p = P.get(s)
            if not p or p.get('mrq') != r.get('mostRecentQuarter'): continue   # nouveau trimestre publié : variation normale
            n += 1; msgs = []
            for k, lab in FIELDS.items():
                a, b = p.get(k), r.get(k)
                try: a, b = float(a), float(b)
                except Exception: continue
                if not (np.isfinite(a) and np.isfinite(b)) or abs(a) < 1e-9: continue
                ch = b / a - 1
                if abs(ch) > thr and abs(b - a) > 0.02 * max(abs(r.get('mcap_fin') or 0), 1): msgs.append(f'{lab} {ch*100:+.0f} %')
            if msgs: out[s] = 'Chiffres modifiés sans nouvelle publication vs la semaine dernière (' + ', '.join(msgs) + ') — à vérifier'
    if not prev or (today - dt.date.fromisoformat(prev['date'])).days >= 6:
        rows = {s: {**{k: (None if pd.isna(pd.to_numeric(r.get(k), errors='coerce')) else float(r.get(k))) for k in FIELDS}, 'mrq': r.get('mostRecentQuarter')} for s, r in df.iterrows()}
        json.dump({'date': str(today), 'rows': rows}, open(path, 'w'), separators=(',', ':'), default=str)
    return out, n

def archive(D, today, deep=None):
    """Un instantané des fondamentaux de toute la base par trimestre civil (premier passage du trimestre) -> state/archive_fund_AAAAQn.json."""
    key = f'{today.year}Q{(today.month - 1) // 3 + 1}'
    mark_p = f'{D}/archive_index.json'
    idx = json.load(open(mark_p)) if os.path.exists(mark_p) else {'done': []}
    if key in idx['done']: return None
    rows = []
    for l in open(f'{D}/universe_info.jsonl'):
        x = json.loads(l)
        if x.get('error'): continue
        rows.append([x.get(k) for k in ARCHIVE_FIELDS])
    os.makedirs(f'{D}/state', exist_ok=True)
    out = {'date': str(today), 'cols': ARCHIVE_FIELDS, 'rows': rows}
    if deep: out['core_deep'] = {s: {'ratios': d.get('ratios'), 'basis': d.get('basis'), 'history': d.get('history')} for s, d in deep.items() if d and not d.get('error')}
    p = f'{D}/state/archive_fund_{key}.json'
    json.dump(out, open(p, 'w'), separators=(',', ':'), default=lambda o: None if isinstance(o, float) and not np.isfinite(o) else str(o))
    idx['done'].append(key); json.dump(idx, open(mark_p, 'w'))
    return p
