"""Banc de test — étape 9 (28/11/2026) : contrôle du biais des survivants. L'échantillon US est construit à partir des sociétés cotées
AUJOURD'HUI (universe_large) : les faillites et radiations de 2014-2026 en sont absentes. Deux symptômes :
  1. les sociétés présentes dans l'échantillon depuis moins de 12 mois rapportent +2,49 %/mois (univers +1,37 %) : des « survivants » ;
  2. une société ancienne sans bloc valeur ou qualité du cash est le plus souvent déficitaire ; les déficitaires encore cotées en 2026 sont
     celles qui ont réussi.
Un score qui IGNORE les blocs manquants (moyenne renormalisée) classe ces sociétés sur leur seul momentum et capte ce biais.
Test : sociétés présentes depuis ≥ 12 mois (portefeuilles ET univers de référence), blocs manquants ignorés vs neutres (50).
Résultats (excès/an vs univers 2014-2019 / 2020-2026, top 20, frais 0,3 %) — A actuel −6,5 / −0,8 ; B v1 ignoré −0,6 / +10,5, neutre −8,3 / +0,2 ;
B v2 (dilution 12,5 %) ignoré +2,3 / +15,9, neutre −3,7 / −0,7 ; momentum seul −6,0 / +4,8 ; valeur seule (neutre) −3,0 / −3,4.
Conclusion : les gains de la version B mesurés sur cet échantillon viennent en grande partie du biais des survivants ; aucun réglage ne bat
l'univers de façon fiable sans lui. Un test probant demande une base sans biais des survivants (sociétés radiées incluses).
Usage : US_PANEL=panel_us_fast.pkl python3 bt_survivorship.py"""
import numpy as np, pandas as pd, bt_b_signals as bs, bt_fund as bf, bt_b_variants as bv

if __name__ == '__main__':
    d = bs.d
    first = d.groupby('sym').date.transform('min'); d['age_m'] = ((d.date - first).dt.days / 30.4).round()
    g = d.dropna(subset=['fwd1'])
    for lab, m in [('dilution connue', g.s_dilution.notna()), ('dilution inconnue', g.s_dilution.isna()), ('présentes depuis < 12 mois', g.age_m < 12)]:
        print(f"{lab:28s} part {m.mean():.0%}  rendement mensuel moyen {g[m].fwd1.mean()*100:+.2f}% (univers {g.fwd1.mean()*100:+.2f}%)")
    d = d[d.age_m >= 12].copy()
    for c in ['b_value', 'f_cash', 's_dilution']: d[c + '_n'] = d[c].fillna(50.0)
    S = {'A actuel': {'b_ratios': .20, 'b_momentum': .30, 'b_graph': .10, 'b_value': .15, 'b_tech': .05},
         'B v1, manquant ignoré': {'b_momentum': .45, 'b_value': .45, 'f_cash': .10},
         'B v1, manquant neutre': {'b_momentum': .45, 'b_value_n': .45, 'f_cash_n': .10},
         'B v2, manquant ignoré': {'b_momentum': .40, 'b_value': .40, 'f_cash': .075, 's_dilution': .125},
         'B v2, manquant neutre': {'b_momentum': .40, 'b_value_n': .40, 'f_cash_n': .075, 's_dilution_n': .125},
         'momentum seul': {'b_momentum': 1.0}, 'valeur seule, neutre': {'b_value_n': 1.0}}
    for k, w in S.items(): d = bf.composite(d, w, k)
    bv.d = d
    for k in S:
        r = {h: bv.run(k, lo=a, hi=b) for h, (a, b) in bs.H.items()}
        print(f'{k:24s} ' + ' | '.join(f"{h} {x['excess_ann']*100:+5.1f}%/an IR {x['ir']:+.2f} pire baisse {x['maxdd']*100:5.1f}%" for h, x in r.items()), flush=True)
