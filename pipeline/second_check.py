"""Vérification par seconde source (ex. stockanalysis.com) des candidats Strong Buy hors États-Unis (les sociétés US sont déjà recoupées avec la SEC).
  python3 second_check.py list [n]        -> candidats à vérifier (note « second-source data check pending »), par score décroissant,
                                             avec le dernier exercice selon Yahoo (chiffre d'affaires, résultat net, devise)
  python3 second_check.py add SYM FY_END REVENUE NET_INCOME [note]
                                          -> enregistre la seconde source dans ../data/second_source.json
     FY_END = date de clôture de l'exercice lu sur la seconde source (AAAA-MM-JJ) ; montants en unités de la devise des comptes.
     Tolérance : 5 %. Écart > 25 % sur le chiffre d'affaires ou le résultat net (ou signe opposé) = conflit -> fiabilité C."""
import json, sys, os, datetime as dt
D = '../data'; P = f'{D}/second_source.json'
core = json.load(open(f'{D}/site/core.json'))['fiches']
S = json.load(open(P)) if os.path.exists(P) else {}

def last_fy(f):
    h = f.get('history') or {}
    ys = h.get('years') or []
    if not ys: return None, None, None
    return ys[-1], (h.get('ca') or [None])[-1], (h.get('resultat_net') or [None])[-1]

if sys.argv[1] == 'list':
    n = int(sys.argv[2]) if len(sys.argv) > 2 else 10
    todo = [f for s, f in core.items() if f.get('note') and 'second-source' in f['note']
            and (s not in S or (dt.date.today() - dt.date.fromisoformat(S[s]['checked'])).days > 90)]
    todo.sort(key=lambda f: -(f.get('score') or 0))
    for f in todo[:n]:
        fy, rev, ni = last_fy(f)
        print(json.dumps({'sym': f['sym'], 'name': f['name'], 'country': f.get('country'), 'score': round(f.get('score') or 0, 1),
                          'fy_end_yahoo': fy, 'revenue_yahoo': rev, 'net_income_yahoo': ni, 'ccy': f.get('fin_ccy')}, ensure_ascii=False))
    print(f'{len(todo)} candidat(s) en attente')
elif sys.argv[1] == 'add':
    sym, fy2, rev2, ni2 = sys.argv[2], sys.argv[3], float(sys.argv[4]), float(sys.argv[5])
    note = sys.argv[6] if len(sys.argv) > 6 else None
    f = core[sym]; fy, rev, ni = last_fy(f)
    same_fy = fy == fy2
    d_rev = abs(rev2 / rev - 1) if rev else None
    d_ni = abs(ni2 / ni - 1) if ni else None
    e = {'source': 'stockanalysis.com', 'checked': str(dt.date.today()), 'fiscal_year_end': fy2,
         'revenue_2nd': rev2, 'net_income_2nd': ni2,
         'revenue_ok': bool(same_fy and d_rev is not None and d_rev < 0.05),
         'net_income_ok': bool(same_fy and d_ni is not None and d_ni < 0.05 and (ni2 > 0) == (ni > 0))}
    auto = []
    if not same_fy: auto.append(f'latest fiscal year differs (Yahoo {fy}, second source {fy2})')
    else:
        if not e['revenue_ok']: auto.append(f'revenue differs by {d_rev*100:.0f}%')
        if not e['net_income_ok']: auto.append(f'net income differs by {d_ni*100:.0f}%' if d_ni is not None else 'net income unavailable')
    if same_fy and ((d_rev is not None and d_rev > 0.25) or (d_ni is not None and d_ni > 0.25) or (ni and (ni2 > 0) != (ni > 0))):
        e['conflict'] = True
    if note or auto: e['note'] = '; '.join(([note] if note else []) + auto)
    S[sym] = e
    json.dump(S, open(P, 'w'), indent=1, ensure_ascii=False)
    print(sym, json.dumps(e, ensure_ascii=False))
