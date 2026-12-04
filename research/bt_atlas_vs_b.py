"""Banc de test — étape 13 (04/12/2026) : notre modèle « B offensif » contre l'« Atlas Score » d'EquityFinder (site d'un ami de Sacha),
sur la base SANS biais des survivants (Kenneth French, CRSP : toutes les actions US cotées à chaque date, faillites comprises),
portefeuilles pondérés par la capitalisation, sans frais — même méthode que bt_french_offensive.py.

Atlas Score (méthode publiée sur leur page) = valorisation 30 % + qualité 25 % + croissance 20 % + consensus des analystes 15 % + momentum 10 %.
Approximation avec les portefeuilles publiés (un critère à la fois, décile le plus favorable) :
  valorisation = moyenne des déciles « bon marché » BE/ME, E/P et CF/P ; qualité = décile haut de rentabilité opérationnelle (OP) ;
  croissance  = décile haut de croissance de l'actif (INV) — seul indicateur de croissance disponible, imparfait (variante : croissance neutre) ;
  consensus   = PAS de données historiques gratuites des analystes : compté comme neutre (= le marché), comme nos données manquantes ;
  momentum    = décile haut des 12 derniers mois hors le dernier.
B offensif (tel qu'il tourne sur le site) = 50 % momentum + 25 % valeur (BE/ME) + 15 % rachats d'actions + 10 % qualité des bénéfices.
Limites : sans frais ; États-Unis seulement ; un décile compte des centaines d'actions (un vrai portefeuille de 10 lignes est bien plus
volatil) ; l'Atlas réel utilise aussi le DCF, les objectifs des analystes et la croissance du chiffre d'affaires, absents de ces données.
Résultats (07/1963 -> 09/2026, rendement annualisé, pire baisse) — B offensif +15,8 %/an (−55 %) ; Atlas +12,5 %/an (−50 %) ;
Atlas croissance neutre +13,0 %/an (−49 %) ; marché +10,9 %/an (−50 %). Par période — 1963-1999 : B 19,4 / Atlas 14,3 ; 2000-2013 : 6,8 / 6,4 ;
2014-2019 : 11,5 / 9,9 (marché 11,6) ; 2020-2026 : 20,3 / 17,8 (marché 15,0) ; 12 derniers mois : +47 % / +22 % (marché +15 %).
Fenêtres de 12 mois 1963-2026 : année moyenne B +17,4 %, Atlas +13,9 %, marché +12,1 % ; B bat le marché 74 % du temps, Atlas 62 % ;
B fait mieux que l'Atlas sur 72 % des fenêtres de 12 mois et 78 % des fenêtres de 3 ans (depuis 2014 : 59 % et 55 %).
Conclusion : B offensif plus rentable, Atlas un peu moins risqué (pire baisse −50 % contre −55 %) ; pas de changement de modèle.

Usage : python3 bt_atlas_vs_b.py   (résultats dans data/research/atlas_vs_b.json)"""
import os, sys, json, numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'pipeline')); sys.path.insert(0, HERE)
import ffdata as ff
from bt_french_offensive import build, tot, ann, mdd

def vw(name, key='Value Weight Returns -- Monthly'):
    S = ff.sections(ff.fetch(name)); k = [x for x in S if key in x][0]; return S[k] / 100

def load():
    d = build()                                    # mkt, mom_d, val_d, buy, acc_d … et « B offensive sans protection »
    EP, CF = vw('Portfolios_Formed_on_E-P_CSV.zip'), vw('Portfolios_Formed_on_CF-P_CSV.zip')
    OP, INV = vw('Portfolios_Formed_on_OP_CSV.zip'), vw('Portfolios_Formed_on_INV_CSV.zip')
    d = d.join(pd.DataFrame({'ep_d': EP['Hi 10'], 'cf_d': CF['Hi 10'], 'op_d': OP['Hi 10'], 'inv_d': INV['Hi 10']})).dropna()
    d['val_atlas'] = d[['val_d', 'ep_d', 'cf_d']].mean(axis=1)
    d['B offensif'] = d['B offensive sans protection']
    d['Atlas'] = .30 * d.val_atlas + .25 * d.op_d + .20 * d.inv_d + .15 * d.mkt + .10 * d.mom_d
    d['Atlas, croissance neutre'] = .30 * d.val_atlas + .25 * d.op_d + .20 * d.mkt + .15 * d.mkt + .10 * d.mom_d
    return d

COLS = ['B offensif', 'Atlas', 'Atlas, croissance neutre', 'mkt']
NAME = {'mkt': 'Marché US'}

if __name__ == '__main__':
    d = load(); end = str(d.index[-1])[:7]
    out = {'end': end, 'start': str(d.index[0])[:7], 'periods': {}, 'rolling12': {}, 'head_to_head': {}, 'years': {}}
    P = {'1963-2026': ('1963-07', '2026-12'), '1963-1999': ('1963-07', '1999-12'), '2000-2013': ('2000-01', '2013-12'), '2014-2019': ('2014-01', '2019-12'),
         '2020-2026': ('2020-01', '2026-12'), '12 derniers mois': (str(d.index[-1] - pd.offsets.MonthEnd(11))[:7], end)}
    print(f"Données {out['start']} -> {end} — rendement TOTAL de la période (annualisé), pire baisse")
    for p, (a, b) in P.items():
        x = d.loc[a:b]; out['periods'][p] = {}
        line = f'{p:16s}'
        for c in COLS:
            s = {'total': round(tot(x[c]) * 100, 1), 'ann': round(ann(x[c]) * 100, 1), 'maxdd': round(mdd(x[c]) * 100, 1)}
            out['periods'][p][NAME.get(c, c)] = s; line += f" | {NAME.get(c, c)} {s['total']:+.0f}% ({s['ann']:+.1f}%/an, baisse max {s['maxdd']:.0f}%)"
        print(line)
    for lab, (a, b) in {'1963-2026': ('1963-07', '2026-12'), '2014-2026': ('2014-01', '2026-12')}.items():
        x = d.loc[a:b]; R = (1 + x[COLS]).rolling(12).apply(np.prod, raw=True).dropna() - 1
        out['rolling12'][lab] = {}
        print(f'\nFenêtres glissantes de 12 mois, {lab} ({len(R)} fenêtres) :')
        for c in COLS:
            s = {'moyenne': round(R[c].mean() * 100, 1), 'mediane': round(R[c].median() * 100, 1), 'pire': round(R[c].min() * 100, 1),
                 'negatives': round((R[c] < 0).mean() * 100), 'bat_marche': round((R[c] > R['mkt']).mean() * 100) if c != 'mkt' else None}
            out['rolling12'][lab][NAME.get(c, c)] = s
            print(f"  {NAME.get(c, c):26s} année moyenne {s['moyenne']:+5.1f}% · médiane {s['mediane']:+5.1f}% · pire {s['pire']:+6.1f}% · années négatives {s['negatives']}%"
                  + (f" · bat le marché {s['bat_marche']}% du temps" if s['bat_marche'] is not None else ''))
        h = round(float((R['B offensif'] > R['Atlas']).mean()) * 100); h3 = None
        R3 = (1 + x[['B offensif', 'Atlas']]).rolling(36).apply(np.prod, raw=True).dropna()
        h3 = round(float((R3['B offensif'] > R3['Atlas']).mean()) * 100)
        out['head_to_head'][lab] = {'b_beats_atlas_12m': h, 'b_beats_atlas_36m': h3}
        print(f"  -> B offensif fait mieux que l'Atlas sur {h} % des fenêtres de 12 mois et {h3} % des fenêtres de 3 ans")
    Y = (1 + d[COLS]).groupby(d.index.year).prod() - 1
    out['years'] = {int(k): {NAME.get(c, c): round(float(v[c]) * 100, 1) for c in COLS} for k, v in Y.loc[2014:].iterrows()}
    print('\nAnnée par année depuis 2014 (B offensif / Atlas / marché) :', ', '.join(f"{k} {v['B offensif']:+.0f}/{v['Atlas']:+.0f}/{v['Marché US']:+.0f}" for k, v in out['years'].items()))
    os.makedirs(os.path.join(HERE, '..', 'data', 'research'), exist_ok=True)
    json.dump(out, open(os.path.join(HERE, '..', 'data', 'research', 'atlas_vs_b.json'), 'w'), indent=1, ensure_ascii=False); print('TERMINÉ')
