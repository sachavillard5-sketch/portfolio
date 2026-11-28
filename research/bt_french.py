"""Banc de test — étape 10 (28/11/2026) : les ingrédients de la version B sur une base SANS biais des survivants.
Bibliothèque de Kenneth French (Dartmouth, données CRSP/Compustat) : toutes les actions US cotées à chaque date, sociétés radiées ou en
faillite comprises, depuis 1963. Portefeuilles triés sur un seul critère, rebalancés chaque année (valeur, émissions d'actions) ou chaque
mois (momentum) ; pondérés par la capitalisation (VW, investissable) ou équipondérés (EW, plus de petites valeurs).
  Momentum : rendement des 12 derniers mois hors dernier mois — quintile haut (déciles 9 et 10).
  Valeur : BE/ME (valeur comptable / capitalisation) — quintile haut.
  Rachats : émission nette d'actions négative sur l'année (la société rachète ses actions).
  Mélange B : moyenne mensuelle des trois (approximation prudente : la version B combine les critères en un seul score).
Mesure : rendement annualisé et écart annualisé avec le marché US complet (Mkt-RF + RF), années gagnantes, pire baisse.
Ce n'est pas la version B à l'identique (pas de liquidité minimale, pas de top 20, États-Unis seulement) : c'est un test honnête de ses ingrédients.
Résultats (données jusqu'à 09/2026, écart annualisé avec le marché US ; VW) — mélange B : +3,9 %/an en 1963-2013 (45 années gagnantes
sur 51), −0,6 % en 2014-2019, +2,3 % en 2020-2026 ; momentum + valeur : +4,5 / −1,2 / +3,1 ; gros émetteurs d'actions : −4,3 / −3,5 / −4,6
(le signal le plus régulier : les éviter). En équipondéré (petites valeurs), même image sur 1963-2013 mais plus faible depuis 2014.
Conclusion : les ingrédients de la version B ont un avantage réel sur le long terme, modeste (quelques % par an) et irrégulier
(la valeur a perdu en 2014-2019) ; rien à voir avec les +10 à +24 %/an du backtest biaisé.
Usage : python3 bt_french.py"""
import os, sys, json, numpy as np, pandas as pd
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'pipeline'))
import ffdata as ff

def load():
    F = ff.factors_monthly(); mkt = (F['Mkt-RF'] + F['RF']).rename('Marché US')
    P = ff.sections(ff.fetch('10_Portfolios_Prior_12_2_CSV.zip'))
    N = ff.sections(ff.fetch('Portfolios_Formed_on_NI_CSV.zip'))
    V = ff.sections(ff.fetch('Portfolios_Formed_on_BE-ME_CSV.zip'))
    O = ff.sections(ff.fetch('Portfolios_Formed_on_OP_CSV.zip'))
    out = {}
    for w, kp, kn, kv, ko in [('VW', 'Value Weight Returns -- Monthly', 'Value Weighted Returns -- Monthly', 'Value Weight Returns -- Monthly', 'Average Value Weight Returns -- Monthly'),
                              ('EW', 'Average Equal Weighted Returns -- Monthly', 'Equal Weighted Returns -- Monthly', 'Equal Weight Returns -- Monthly', 'Average Equal Weighted Returns -- Monthly')]:
        p, n, v, o = P[kp] / 100, N[kn] / 100, V[kv] / 100, O[ko] / 100
        d = pd.DataFrame({'Momentum (quintile haut)': p[['PRIOR 9', 'Hi PRIOR']].mean(axis=1), 'Valeur (quintile haut)': v['Hi 20'],
                          'Rachats (émission nette < 0)': n['< 0'], 'Émetteurs (quintile haut)': n['Hi 20'], 'Rentabilité (quintile haut)': o['Hi 20']})
        d['Mélange B (momentum + valeur + rachats)'] = d[['Momentum (quintile haut)', 'Valeur (quintile haut)', 'Rachats (émission nette < 0)']].mean(axis=1)
        d['Mélange momentum + valeur'] = d[['Momentum (quintile haut)', 'Valeur (quintile haut)']].mean(axis=1)
        out[w] = d.join(mkt, how='inner').dropna()
    return out

def stats(r, m):
    yrs = len(r) / 12; tot, totm = (1 + r).prod(), (1 + m).prod()
    eq = (1 + r).cumprod(); ann = tot ** (1 / yrs) - 1
    yr = pd.DataFrame({'r': r, 'm': m}).groupby(r.index.year).apply(lambda g: (1 + g.r).prod() - (1 + g.m).prod())
    return {'ann': round(ann * 100, 1), 'excess': round(((tot / totm) ** (1 / yrs) - 1) * 100, 1), 'win_years': f'{int((yr > 0).sum())}/{len(yr)}',
            'maxdd': round(float((eq / eq.cummax() - 1).min()) * 100, 1)}

if __name__ == '__main__':
    D = load(); res = {}
    P = {'1963-2013': ('1963-07', '2013-12'), '2014-2019': ('2014-01', '2019-12'), '2020-2026': ('2020-01', '2026-12')}
    for w, d in D.items():
        print(f"\n=== {w} ({'pondéré par la capitalisation' if w == 'VW' else 'équipondéré'}) — données jusqu'à {str(d.index[-1])[:7]} ===")
        print(f"{'':42s}" + ''.join(f'{p:>34s}' for p in P))
        for c in d.columns:
            if c == 'Marché US': continue
            row = {}
            for p, (a, b) in P.items():
                x = d.loc[a:b]; row[p] = stats(x[c], x['Marché US'])
            res[f'{w} | {c}'] = row
            print(f'{c:42s}' + ''.join(f"{row[p]['excess']:+6.1f}%/an vs marché, {row[p]['win_years']:>5s} ans".rjust(34) for p in P), flush=True)
        for p, (a, b) in P.items():
            x = d.loc[a:b]; print(f"   marché US {p} : {stats(x['Marché US'], x['Marché US'])['ann']:+.1f}%/an", end='')
        print()
    json.dump(res, open('../data/research/french.json', 'w'), indent=1, ensure_ascii=False); print('TERMINÉ')
