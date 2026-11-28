"""Banc de test — étape 11 (28/11/2026) : version B vs « B offensive » sur la base SANS biais des survivants (Kenneth French, CRSP :
toutes les actions US cotées à chaque date, faillites comprises), portefeuilles pondérés par la capitalisation (investissables), sans frais.
Approximation (la base publie des portefeuilles triés sur un critère à la fois, pas notre score combiné) :
  B          = 35 % momentum (quintile haut) + 35 % valeur BE/ME (quintile haut) + 12,5 % rachats (émission nette < 0)
               + 7,5 % qualité des bénéfices (accruals, quintile bas) — poids renormalisés (sentiment et macro non disponibles)
  B offensive = 50 % momentum (décile haut) + 25 % valeur (décile haut) + 15 % rachats + 10 % qualité (décile bas) ; la jambe momentum
               est allégée au profit du marché quand la volatilité du facteur momentum (126 derniers jours, connue à la date) dépasse
               12 %/an (protection contre les krachs du momentum, Barroso & Santa-Clara 2015).
Mesures en rendement TOTAL, avec le marché US (Mkt-RF + RF) à côté : par période, et sur toutes les fenêtres glissantes de 12 mois.
Résultats (données jusqu'à 09/2026, rendement total, annualisé entre parenthèses) — 2014-2019 : B +87 % (11,0 %/an), B offensive +94 %
(11,6 %/an), marché +93 % (11,6 %/an) ; 2020-2026 : B +205 % (18,0 %/an), B offensive +231 % (19,4 %/an), marché +156 % (15,0 %/an) ;
12 derniers mois : B +35 %, B offensive +41 %, marché +15 %. Fenêtres de 12 mois 1963-2026 : année moyenne B +16,0 %, B offensive +17,4 %,
marché +12,1 % ; pire année −44,6 / −47,0 / −42,6 % ; B bat le marché 76 % des fenêtres, B offensive 74 % (55 % pour les deux depuis 2014).
La protection anti-krach change peu (momentum gardé à 92 % en moyenne) : elle n'est pas retenue en l'état.
Limites : sans frais ; États-Unis seulement ; un décile pondéré compte des centaines d'actions — un vrai portefeuille de 10 lignes sera
beaucoup plus volatil autour de ces moyennes.
Usage : python3 bt_french_offensive.py"""
import os, sys, io, json, numpy as np, pandas as pd
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'pipeline'))
import ffdata as ff

def umd_daily():
    """Facteur momentum quotidien (fichier à en-tête d'une seule colonne, non lu par ff.sections)."""
    rows = []
    for line in ff.fetch('F-F_Momentum_Factor_daily_CSV.zip').splitlines():
        p = [x.strip() for x in line.split(',')]
        if len(p) >= 2 and len(p[0]) == 8 and p[0].isdigit():
            try: rows.append((pd.Timestamp(p[0]), float(p[1]) / 100))
            except ValueError: pass
    return pd.Series(dict(rows)).sort_index()

def build():
    F = ff.factors_monthly(); mkt = F['Mkt-RF'] + F['RF']
    P = ff.sections(ff.fetch('10_Portfolios_Prior_12_2_CSV.zip'))['Value Weight Returns -- Monthly'] / 100
    V = ff.sections(ff.fetch('Portfolios_Formed_on_BE-ME_CSV.zip'))['Value Weight Returns -- Monthly'] / 100
    N = ff.sections(ff.fetch('Portfolios_Formed_on_NI_CSV.zip'))['Value Weighted Returns -- Monthly'] / 100
    A = ff.sections(ff.fetch('Portfolios_Formed_on_AC_CSV.zip'))['Value Weighted Returns -- Monthly'] / 100
    u = umd_daily()
    vol = (u.rolling(126).std() * np.sqrt(252)).resample('ME').last().shift(1)     # connue à la fin du mois précédent
    w_mom = (0.12 / vol).clip(upper=1.0)
    d = pd.DataFrame({'mkt': mkt, 'mom_q': P[['PRIOR 9', 'Hi PRIOR']].mean(axis=1), 'mom_d': P['Hi PRIOR'], 'val_q': V['Hi 20'], 'val_d': V['Hi 10'],
                      'buy': N['< 0'], 'acc_q': A['Lo 20'], 'acc_d': A['Lo 10'], 'w_mom': w_mom}).dropna()
    wb = {'mom_q': .35, 'val_q': .35, 'buy': .125, 'acc_q': .075}; tb = sum(wb.values())
    d['B'] = sum(d[k] * v for k, v in wb.items()) / tb
    mom_leg = d.w_mom * d.mom_d + (1 - d.w_mom) * d.mkt
    d['B offensive'] = .50 * mom_leg + .25 * d.val_d + .15 * d.buy + .10 * d.acc_d
    d['B offensive sans protection'] = .50 * d.mom_d + .25 * d.val_d + .15 * d.buy + .10 * d.acc_d
    return d

def tot(r): return (1 + r).prod() - 1
def ann(r): return (1 + r).prod() ** (12 / len(r)) - 1
def mdd(r): e = (1 + r).cumprod(); return (e / e.cummax() - 1).min()

if __name__ == '__main__':
    d = build(); cols = ['B', 'B offensive', 'B offensive sans protection', 'mkt']; name = {'mkt': 'Marché US'}
    out = {'end': str(d.index[-1])[:7], 'periods': {}, 'rolling12': {}}
    P = {'1963-2013': ('1963-07', '2013-12'), '2014-2019': ('2014-01', '2019-12'), '2020-2026': ('2020-01', '2026-12'),
         '12 derniers mois': (str((d.index[-1] - pd.offsets.MonthEnd(11)))[:7], str(d.index[-1])[:7]), 'Depuis jan. 2026': ('2026-01', '2026-12')}
    print(f"Données jusqu'à {out['end']} — rendement TOTAL de la période (annualisé entre parenthèses), pire baisse")
    for p, (a, b) in P.items():
        x = d.loc[a:b]; out['periods'][p] = {}
        line = f'{p:18s}'
        for c in cols:
            s = {'total': round(tot(x[c]) * 100, 1), 'ann': round(ann(x[c]) * 100, 1), 'maxdd': round(mdd(x[c]) * 100, 1)}
            out['periods'][p][name.get(c, c)] = s
            line += f" | {name.get(c, c)} {s['total']:+.0f}% ({s['ann']:+.1f}%/an, pire baisse {s['maxdd']:.0f}%)"
        print(line)
    # fenêtres glissantes de 12 mois
    for lab, (a, b) in {'1963-2026': ('1963-07', '2026-12'), '2014-2026': ('2014-01', '2026-12')}.items():
        x = d.loc[a:b]; R = (1 + x[cols]).rolling(12).apply(np.prod, raw=True).dropna() - 1
        out['rolling12'][lab] = {}
        print(f'\nFenêtres glissantes de 12 mois, {lab} ({len(R)} fenêtres) :')
        for c in cols:
            s = {'moyenne': round(R[c].mean() * 100, 1), 'mediane': round(R[c].median() * 100, 1), 'pire': round(R[c].min() * 100, 1),
                 'meilleure': round(R[c].max() * 100, 1), 'negatives': round((R[c] < 0).mean() * 100), 'bat_marche': round((R[c] > R['mkt']).mean() * 100) if c != 'mkt' else None}
            out['rolling12'][lab][name.get(c, c)] = s
            print(f"  {name.get(c, c):28s} année moyenne {s['moyenne']:+5.1f}% · médiane {s['mediane']:+5.1f}% · pire {s['pire']:+6.1f}% · meilleure {s['meilleure']:+6.1f}%"
                  f" · années négatives {s['negatives']}%" + (f" · bat le marché {s['bat_marche']}% du temps" if s['bat_marche'] is not None else ''))
    print('\nPart moyenne du momentum gardée par la protection :', round(float(d.w_mom.mean()) * 100), '% ; minimum', round(float(d.w_mom.min()) * 100), '%')
    json.dump(out, open('../data/research/french_offensive.json', 'w'), indent=1, ensure_ascii=False); print('TERMINÉ')
