"""Banc de test — étape 12 (03/12/2026) : réduire l'exposition du modèle B offensif quand le marché passe sous sa moyenne de 200 jours.
Données SANS biais des survivants (Kenneth French, CRSP : toutes les actions US cotées à chaque date, faillites comprises).

Règle testée : à chaque date de décision (fin de mois ; variante : chaque vendredi, comme la revue du site), si l'indice du marché
(rendement total) clôture sous sa moyenne mobile de N jours de bourse, l'exposition aux actions passe à X % jusqu'à la décision
suivante (le reste en liquidités rémunérées au taux sans risque) ; sinon 100 %. Frais : 0,10 % par unité d'exposition échangée.
Stratégie de base = B offensif tel qu'il tourne sur le site (50 % momentum décile haut, 25 % valeur décile haut, 15 % rachats,
10 % qualité des bénéfices, sans protection) ; avant 1963 et en quotidien (rachats / qualité non publiés), approximation :
50 % momentum + 25 % valeur + 25 % marché.

Critères fixés AVANT de lancer le test (règle principale : décision mensuelle, N = 200, X = 50 %) — le test est « concluant » si :
  1. la pire baisse ET la pire année (12 mois glissants) s'améliorent d'au moins 10 points, sur 1963-2026 ET sur 2007-2026
     (2007 = après la publication de la règle par Faber, donc hors échantillon) ;
  2. le rendement annuel perdu est d'au plus 1 point par an sur 1963-2026, et le rendement par unité de risque ne baisse pas ;
  3. le résultat va dans le même sens avec 150 et 250 jours (pas un réglage chanceux) ;
  4. au plus 3 changements d'exposition par an en moyenne.

Résultats (données jusqu'à 09/2026, règle principale) — TEST CONCLUANT, les 4 critères sont remplis :
  1963-2026 : B offensif +15,8 %/an, pire baisse −55,4 %, pire année −47,6 % -> filtré +15,0 %/an, pire baisse −32,9 %, pire année −26,1 % ;
             rendement par unité de risque 0,65 -> 0,70 ; 1,4 changement par an ; exposition réduite 26 % du temps.
  2007-2026 : +12,6 -> +12,3 %/an, pire baisse −55,4 -> −32,9 %, pire année −47,6 -> −26,1 % (hors échantillon de la publication).
  150 et 250 jours : même sens (pire baisse +19 à +22 points, pire année +19 à +21 points, −0,3 à −0,9 point/an).
  Variante hebdomadaire (approximation) : même sens, 3,1 changements par an. Signal sur le marché mondial (1991-2026) : même sens, un peu moins net.
Le coût : c'est une assurance. La version filtrée ne fait mieux que 23 % des années ; elle coûte surtout dans les marchés haussiers à faux
signaux (2014-2026 : +16,1 -> +13,4 %/an ; 2018-19 : −14,1 % au lieu de −4,3 %) et rate une partie des rebonds (2009 : +38 % au lieu de +53 %) ;
elle paie dans les vrais marchés baissiers (2000-02 : −19 % au lieu de −35 % ; 2007-09 : −33 % au lieu de −55 % ; 1929-32 : −63 % au lieu de −81 %).
Décision (3/12/2026) : le modèle n'est pas modifié ; la règle devient une alerte d'exposition (pipeline/market_signal.py), dans l'e-mail et sur le site.

Usage : python3 bt_regime200.py   (résultats complets dans data/research/regime200.json)"""
import os, sys, json, numpy as np, pandas as pd
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, '..', 'pipeline')); sys.path.insert(0, HERE)
import ffdata as ff
from bt_french_offensive import build

COST = 0.001

def daily(name, section=None):
    S = ff.sections(ff.fetch(name)); k = section or list(S)[0]
    d = S[k] / 100; d.index = pd.to_datetime(d.index.astype(str), format='%Y%m%d'); return d

def load():
    F = daily('F-F_Research_Data_Factors_daily_CSV.zip'); mkt, rf = F['Mkt-RF'] + F['RF'], F['RF']
    mom = daily('10_Portfolios_Prior_12_2_Daily_CSV.zip', 'Average Value Weighted Returns -- Daily')['Hi PRIOR']
    val = daily('Portfolios_Formed_on_BE-ME_Daily_CSV.zip', 'Average Value Weighted Returns -- Daily')['Hi 10']
    dev = daily('Developed_3_Factors_Daily_CSV.zip'); world = dev['Mkt-RF'] + dev['RF']
    D = pd.DataFrame({'mkt': mkt, 'rf': rf, 'mom': mom, 'val': val}).dropna()
    D['proxy'] = .50 * D.mom + .25 * D.val + .25 * D.mkt
    # mensuel : vrai B offensif depuis 1963, approximation avant
    Fm = ff.factors_monthly()
    P = ff.sections(ff.fetch('10_Portfolios_Prior_12_2_CSV.zip'))['Value Weight Returns -- Monthly'] / 100
    V = ff.sections(ff.fetch('Portfolios_Formed_on_BE-ME_CSV.zip'))['Value Weight Returns -- Monthly'] / 100
    M = pd.DataFrame({'mkt': Fm['Mkt-RF'] + Fm['RF'], 'rf': Fm['RF'], 'proxy': .50 * P['Hi PRIOR'] + .25 * V['Hi 10'] + .25 * (Fm['Mkt-RF'] + Fm['RF'])}).dropna()
    M['boff'] = build()['B offensive sans protection']
    M['strat'] = M.boff.fillna(M.proxy)
    return D, M, world

def below(ret, n, band=0.0):
    """True les jours où l'indice (rendement total) clôture sous sa moyenne de n jours (moins la bande)."""
    i = (1 + ret).cumprod(); return (i < i.rolling(n).mean() * (1 - band)).where(i.rolling(n).count() == n)

def run_monthly(M, sig_daily, x):
    """Décision au dernier jour de bourse du mois -> exposition du mois suivant."""
    s = sig_daily.dropna().resample('ME').last().shift(1)
    d = M.join(s.rename('low'), how='inner').dropna(subset=['low'])
    w = np.where(d.low.astype(bool), x, 1.0); dw = np.abs(np.diff(np.r_[w[0], w]))
    d = d.assign(w=w, filt=w * d.strat + (1 - w) * d.rf - COST * dw, sw=(dw > 0).astype(int))
    return d

def run_weekly(D, sig_daily, x):
    """Décision le dernier jour de bourse de chaque semaine -> exposition de la semaine suivante (rendements quotidiens, approximation)."""
    s = sig_daily.dropna()
    wk = s.groupby(s.index.to_period('W-FRI')).transform('last')            # signal du vendredi, connu à la clôture
    last = s.index.to_series().groupby(s.index.to_period('W-FRI')).transform('max') == s.index.to_series()
    dec = s[last].astype(float)                                              # décisions
    w = pd.Series(np.where(dec.astype(bool), x, 1.0), index=dec.index).reindex(D.index).ffill().shift(1)
    d = D.assign(w=w).dropna(subset=['w'])
    dw = d.w.diff().abs().fillna(0)
    d = d.assign(strat=d.proxy, filt=d.w * d.proxy + (1 - d.w) * d.rf - COST * dw, sw=(dw > 0).astype(int))
    return d

def stats(d, per):
    """per = 12 (mensuel) ou 252 (quotidien) ; mesures pour la stratégie de base et la version filtrée."""
    out = {}
    yrs = len(d) / per
    for c in ('strat', 'filt'):
        r = d[c]; e = (1 + r).cumprod()
        ann = e.iloc[-1] ** (1 / yrs) - 1; vol = r.std() * np.sqrt(per)
        ex = r - d.rf; sharpe = ex.mean() / ex.std() * np.sqrt(per)
        roll = (1 + r).rolling(per).apply(np.prod, raw=True) - 1
        out[c] = {'total': e.iloc[-1] - 1, 'ann': ann, 'vol': vol, 'sharpe': sharpe, 'maxdd': (e / e.cummax() - 1).min(), 'worst12': roll.min()}
    rs = (1 + d.strat).rolling(per).apply(np.prod, raw=True); rf_ = (1 + d.filt).rolling(per).apply(np.prod, raw=True)
    out['beats12'] = float((rf_ > rs).mean()); out['switch_per_year'] = d.sw.sum() / yrs; out['time_reduced'] = float((d.w < 1).mean())
    return out

PERIODS = {'1927-1962': ('1927-01', '1962-12'), '1963-2006': ('1963-07', '2006-12'), '2007-2026': ('2007-01', '2026-12'),
           '2014-2026': ('2014-01', '2026-12'), '2020-2026': ('2020-01', '2026-12'), '1963-2026': ('1963-07', '2026-12'), '1927-2026': ('1927-01', '2026-12')}
CRISES = {'Krach 1929-32': ('1929-09', '1932-06'), 'Rebond 1932-33 (krach du momentum)': ('1932-07', '1933-07'), 'Choc pétrolier 1973-74': ('1973-01', '1974-09'),
          'Krach 1987': ('1987-08', '1987-12'), 'Bulle internet 2000-02': ('2000-09', '2002-09'), 'Crise financière 2007-09': ('2007-11', '2009-02'),
          'Rebond 2009 (krach du momentum)': ('2009-03', '2009-12'), 'Covid 2020': ('2020-02', '2020-03'), 'Rebond 2020': ('2020-04', '2020-12'),
          'Inflation 2022': ('2022-01', '2022-12'), 'Fausses alertes 2015-16': ('2015-08', '2016-06'), 'Fausses alertes 2018-19': ('2018-10', '2019-06')}

def pct(x): return f'{x * 100:+.1f} %'

if __name__ == '__main__':
    D, M, world = load()
    out = {'end': str(M.index[-1])[:7], 'main': {}, 'grid': {}, 'weekly': {}, 'world_signal': {}, 'crises': {}}
    # --- règle principale : mensuel, 200 j, 50 %
    base = run_monthly(M, below(D.mkt, 200), 0.5)
    print(f"Données jusqu'à {out['end']}. Règle principale : décision mensuelle, moyenne 200 jours, exposition 50 % sous la moyenne.\n")
    for p, (a, b) in PERIODS.items():
        s = stats(base.loc[a:b], 12); out['main'][p] = s
        print(f"{p:10s} B offensif {pct(s['strat']['ann'])}/an, pire baisse {pct(s['strat']['maxdd'])}, pire année {pct(s['strat']['worst12'])}, sharpe {s['strat']['sharpe']:.2f}"
              f"  ->  filtré {pct(s['filt']['ann'])}/an, pire baisse {pct(s['filt']['maxdd'])}, pire année {pct(s['filt']['worst12'])}, sharpe {s['filt']['sharpe']:.2f}"
              f"  | {s['switch_per_year']:.1f} changements/an, réduit {s['time_reduced'] * 100:.0f} % du temps, filtré meilleur {s['beats12'] * 100:.0f} % des années")
    # --- épisodes
    print('\nÉpisodes (rendement total sur la période) :')
    for k, (a, b) in CRISES.items():
        x = base.loc[a:b]
        if len(x) == 0: continue
        r0, r1 = (1 + x.strat).prod() - 1, (1 + x.filt).prod() - 1; out['crises'][k] = {'base': r0, 'filt': r1, 'w_avg': float(x.w.mean())}
        print(f"  {k:38s} B offensif {pct(r0):>9s}  filtré {pct(r1):>9s}  (exposition moyenne {x.w.mean() * 100:.0f} %)")
    # --- robustesse : durée de la moyenne et niveau d'exposition
    print('\nRobustesse 1963-2026 et 2007-2026 (perte de rendement/an ; gain sur la pire baisse ; gain sur la pire année ; changements/an) :')
    for n in (150, 200, 250):
        for x in (0.5, 0.0):
            for band in (0.0, 0.02):
                g = run_monthly(M, below(D.mkt, n, band), x); key = f'{n}j_{int(x * 100)}%_bande{int(band * 100)}%'; out['grid'][key] = {}
                line = f'  {n} j, expo {int(x * 100):3d} %, bande {int(band * 100)} % :'
                for p in ('1963-2026', '2007-2026'):
                    s = stats(g.loc[slice(*PERIODS[p])], 12); out['grid'][key][p] = s
                    line += (f"  [{p}] {(s['filt']['ann'] - s['strat']['ann']) * 100:+.2f} pt/an, baisse {(s['filt']['maxdd'] - s['strat']['maxdd']) * 100:+.0f} pts,"
                             f" année {(s['filt']['worst12'] - s['strat']['worst12']) * 100:+.0f} pts, sharpe {s['strat']['sharpe']:.2f}->{s['filt']['sharpe']:.2f}, {s['switch_per_year']:.1f}/an")
                print(line)
    # --- variante hebdomadaire (comme la revue du vendredi), rendements quotidiens approchés
    print('\nVariante : décision chaque vendredi (rendements quotidiens, approximation 50 % momentum + 25 % valeur + 25 % marché) :')
    for x in (0.5, 0.0):
        g = run_weekly(D, below(D.mkt, 200), x); out['weekly'][f'{int(x * 100)}%'] = {}
        for p in ('1927-2026', '1963-2026', '2007-2026', '2020-2026'):
            s = stats(g.loc[slice(*PERIODS[p])], 252); out['weekly'][f'{int(x * 100)}%'][p] = s
            print(f"  expo {int(x * 100):3d} % [{p}] base {pct(s['strat']['ann'])}/an pire baisse {pct(s['strat']['maxdd'])} -> filtré {pct(s['filt']['ann'])}/an pire baisse {pct(s['filt']['maxdd'])},"
                  f" pire année {pct(s['strat']['worst12'])} -> {pct(s['filt']['worst12'])}, sharpe {s['strat']['sharpe']:.2f}->{s['filt']['sharpe']:.2f}, {s['switch_per_year']:.1f} changements/an")
    # --- signal sur le marché mondial développé (plus proche de l'indice de référence du site) depuis 1990
    print('\nSignal calculé sur le marché mondial développé (depuis 1990) au lieu du marché US, décision mensuelle, 50 % :')
    for lab, sig in (('signal US', below(D.mkt, 200)), ('signal mondial', below(world, 200))):
        g = run_monthly(M, sig, 0.5); s = stats(g.loc['1991-07':'2026-12'], 12); out['world_signal'][lab] = s
        print(f"  {lab:15s} 1991-2026 : base {pct(s['strat']['ann'])}/an, pire baisse {pct(s['strat']['maxdd'])} -> filtré {pct(s['filt']['ann'])}/an, pire baisse {pct(s['filt']['maxdd'])},"
              f" pire année {pct(s['strat']['worst12'])} -> {pct(s['filt']['worst12'])}, {s['switch_per_year']:.1f} changements/an")
    os.makedirs(os.path.join(HERE, '..', 'data', 'research'), exist_ok=True)
    conv = lambda o: {k: conv(v) for k, v in o.items()} if isinstance(o, dict) else o if isinstance(o, str) else round(float(o), 4)
    json.dump(conv(out), open(os.path.join(HERE, '..', 'data', 'research', 'regime200.json'), 'w'), indent=1, ensure_ascii=False)
    print('TERMINÉ')
