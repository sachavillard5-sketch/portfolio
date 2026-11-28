"""Traduction en anglais, pour le site, des raisons de rating et des alertes de données produites en français par le pipeline."""
import re

WHY = {
    'Données insuffisantes ou incohérentes (fiabilité C ou couverture < 60 %)': 'Insufficient or inconsistent data (reliability C or coverage below 60%)',
    'Objectif central atteint (et cours au-dessus du consensus des analystes)': 'Central target reached (and price above the analyst consensus)',
    'Filtre comptable en alerte (Altman / Piotroski)': 'Accounting filter alert (Altman / Piotroski)',
    'Filtre comptable en alerte (Beneish / Altman / Piotroski)': 'Accounting filter alert (Beneish / Altman / Piotroski)',
    'Tendance baissière jour et semaine': 'Bearish daily and weekly trend',
    'Objectif central sous le cours': 'Central target below the price',
    'Short interest < 20 %': 'Short interest below 20%',
    'Ratio gain/perte ≥ 3': 'Gain/loss ratio ≥ 3',
    'Ratio gain/perte ≥ 2': 'Gain/loss ratio ≥ 2',
    'Tendance hebdo non baissière': 'Weekly trend not bearish',
    'Filtres comptables au vert': 'Accounting filters passed',
    'Données vérifiées (A)': 'Data verified by a second source (A)',
    'Filtres comptables vérifiés à l’entrée dans l’univers serré': 'Accounting filters checked when the stock enters the core universe',
    'Score < 30 sans confirmation technique du short': 'Score below 30 without technical confirmation for a short',
    'Cours au-dessus de notre valeur centrale, mais sous le consensus des analystes': 'Price above our central value but below the analyst consensus',
    'Score ≥ 65 mais ratio gain/perte < 2': 'Score ≥ 65 but gain/loss ratio below 2',
    'Score 30-44': 'Score 30-44 (below-average group: historically lags its region by about 0.3% a month)', 'Score 45-64': 'Score 45-64',
    'À surveiller : Beneish M-score en alerte (> −1,78), sans effet sur le rating — fréquent faux positif des hypercroissances':
        'Watch: Beneish M-score above −1.78 — no effect on the rating (frequent false positive for fast-growing companies)',
    'Beneish M-score non significatif (> 5 : chiffre d’affaires trop faible ou donnée aberrante), sans effet sur le rating':
        'Beneish M-score not meaningful (above 5: revenue too small or data anomaly) — no effect on the rating',
    'EV/EBITDA Yahoo incohérent (devise) — recalculé': 'Yahoo EV/EBITDA inconsistent (currency) — recalculated',
    'Capitalisation Yahoo ≠ cours × actions — recalculée': 'Yahoo market cap ≠ price × shares — recalculated',
    'Marge brute > 100 %': 'Gross margin above 100% — value dropped', 'Marge nette aberrante': 'Implausible net margin — value dropped',
    'Rendement FCF > 100 %': 'FCF yield above 100% — value dropped', 'Dette/FP > 50x': 'Debt/equity above 50x — value dropped',
    'P/E > 1000': 'P/E above 1000 — value dropped', 'EV/EBITDA > 200': 'EV/EBITDA above 200 — value dropped', 'P/S > 100': 'P/S above 100 — value dropped',
    'Cours de la fiche conservé (écart > ×2 avec la dernière clôture : split ou unité)': 'Quote price kept (more than ×2 away from the last close: split or unit)',
}
CHK = {
    'Actif = Passif + Capitaux propres': 'Assets = liabilities + equity',
    'Résultat du tableau de flux = résultat net ou avant impôt du compte de résultat': 'Cash-flow statement profit = net or pre-tax income of the income statement',
    'FCF = flux opérationnel − capex': 'FCF = operating cash flow − capex',
    'FCF = flux opérationnel − capex (12 mois glissants)': 'FCF = operating cash flow − capex (trailing 12 months)',
    'Trimestres du dernier exercice = exercice annuel (CA)': 'Quarters of the last fiscal year add up to the annual figure (revenue)',
    'Trimestres du dernier exercice = exercice annuel (flux opérationnel)': 'Quarters of the last fiscal year add up to the annual figure (operating cash flow)',
    'Taux EUR/USD': 'EUR/USD rate', 'Clôtures manquantes chez Yahoo complétées': 'Closes missing at Yahoo filled in', 'Clôtures du dernier jour': 'Latest closes',
    'Régressions Fama-French': 'Fama-French regressions', 'Somme des poids = 100 %': 'Weights add up to 100%', 'Cours disponibles pour toutes les lignes': 'Prices available for every line',
    'Variation journalière plausible': 'Plausible daily change', 'Facteurs Fama-French': 'Fama-French factors', 'Facteurs Fama-French à jour': 'Fama-French factors up to date',
    'Facteur marché FF vs S&P 500 (corrélation quotidienne)': 'FF market factor vs S&P 500 (daily correlation)',
    'Historique suffisant pour la régression (≥ 52 semaines)': 'Enough history for the regression (≥ 52 weeks)',
    'Montant investi': 'Amount invested', 'Valeur du site vs Trade Republic': 'Site value vs account', 'Chiffres Trade Republic': 'Account figures',
    '1 an : Trade Republic vs pro forma': '1 year: account vs pro forma',
}
CHK_RX = [
    (r'^Conversion EUR (\S+) vs cotation (\S+)$', lambda m: f'EUR conversion of {m[1]} vs {m[2]} quote'),
    (r'^Conversion EUR (\S+)$', lambda m: f'EUR conversion of {m[1]}'),
    (r'^(\S+) € calculé vs (\S+) € coté sur Xetra le (\S+), à la même heure \(clôture de Xetra\) \(écart (\S+) %\)$',
     lambda m: f'€{m[1]} computed vs €{m[2]} quoted on Xetra on {m[3]}, at the same time (Xetra close) (gap {m[4]}%)'),
    (r'^(\S+) € calculé vs (\S+) € coté à Francfort le (\S+) \(écart (\S+) %\)$', lambda m: f'€{m[1]} computed vs €{m[2]} quoted in Frankfurt on {m[3]} (gap {m[4]}%) — Frankfurt closes before New York'),
    (r'^(\S+) au (\S+) \(source : (.+)\) ; cotation horaire vs taux officiel FRED sur (\d+) jours : écart médian (\S+) %, max (\S+) %$',
     lambda m: f'{m[1]} on {m[2]} (source: {m[3].replace("Yahoo horaire (midi New York)","Yahoo hourly, noon New York").replace("Yahoo quotidien décalé","Yahoo daily, shifted")}); hourly quote vs official FRED rate over {m[4]} days: median gap {m[5]}%, max {m[6]}%'),
    (r'^(.+) — dernière cotation horaire de la séance$', lambda m: f'{m[1]} — last hourly quote of the session'),
    (r'^dernière clôture antérieure pour (.+) — cours précédent utilisé$', lambda m: f'older last close for {m[1]} — previous close used'),
    (r'^toutes les lignes cotées au (\S+)$', lambda m: f'every line priced at the close of {m[1]}'),
    (r'^(\S+) % sur la dernière séance$', lambda m: f'{m[1]}% on the last session'),
    (r'^dernière date (\S+) \((\d+) j ; publication mensuelle avec ~1-2 mois de décalage\)$', lambda m: f'last date {m[1]} ({m[2]} days; published monthly with a 1-2 month lag)'),
    (r'^(\S+) sur (\d+) jours$', lambda m: f'{m[1]} over {m[2]} days'),
    (r'^(\d+) semaines$', lambda m: f'{m[1]} weeks'),
    (r'^cotation de contrôle indisponible$', lambda m: 'control quote unavailable'), (r'^contrôle indisponible$', lambda m: 'check unavailable'),
    (r'^(\S+) € \(donné par Sacha\) ; plus-value (\S+) € soit (\S+) %$', lambda m: f'€{m[1]} (given by Sacha); gain {m[2][0]}€{m[2][1:]}, i.e. {m[3]}%'),
    (r'^(\S+) € \(clôture du (\S+)\) vs (\S+) € sur Trade Republic le (\S+) \(écart (\S+) %\)$', lambda m: f'€{m[1]} (close of {m[2]}) vs €{m[3]} on the account on {m[4]} (gap {m[5]}%)'),
    (r'^capture du (\S+) \((\d+) jours\) — à actualiser$', lambda m: f'screenshot of {m[1]} ({m[2]} days old) — to update'),
    (r'^(\S+) % sur Trade Republic \(réel, affiché\) vs (\S+) % pro forma du (\S+) au (\S+)$', lambda m: f'{m[1]}% on the account (actual, shown) vs {m[2]}% pro forma from {m[3]} to {m[4]}'),
    (r'^Benchmark (.+) \((\S+)\) vs indice$', lambda m: f'Benchmark {m[1]} ({m[2]}) vs index'),
    (r'^1 an au (\S+) : (\S+) % pour l\'ETF vs (\S+) % pour la référence convertie en euros \(écart (\S+) pt\)$',
     lambda m: f'1 year to {m[1]}: {m[2]}% for the ETF vs {m[3]}% for the reference converted to euros (gap {m[4]} pt)'),
    (r'^1 an au (\S+) : (\S+) % pour l\'ETF vs (\S+) % pour la référence convertie en euros ; écart médian sur les 10 dernières séances (\S+) pt \(de (\S+) à (\S+) pt selon le jour\)$',
     lambda m: f'1 year to {m[1]}: {m[2]}% for the ETF vs {m[3]}% for the reference converted to euros; median gap over the last 10 sessions {m[4]} pt (from {m[5]} to {m[6]} pt depending on the day)'),
]
def en_check(c):
    """{'test','ok','detail'} -> même dictionnaire en anglais."""
    if not isinstance(c, dict): return c
    t, d = c.get('test'), c.get('detail')
    t = CHK.get(t, t)
    for p, f in CHK_RX:
        if isinstance(t, str):
            m = re.match(p, t)
            if m: t = f(m); break
    if isinstance(d, str):
        for p, f in CHK_RX:
            m = re.match(p, d)
            if m: d = f(m); break
    return {**c, 'test': t, 'detail': d}

LAB = {'flux opérationnel': 'operating cash flow', 'CA': 'revenue', 'résultat net': 'net income', 'EBITDA': 'EBITDA', 'dette': 'debt', 'trésorerie': 'cash', "nombre d'actions": 'share count'}
RX = [
    (r'^Derniers comptes trimestriels au (\S+) \((\d+) jours\) — données anciennes$', lambda m: f'Latest quarterly accounts dated {m[1]} ({m[2]} days old) — stale data'),
    (r'^Dernier exercice publié au (\S+) \((\d+) jours\) — données anciennes$', lambda m: f'Latest fiscal year {m[1]} ({m[2]} days old) — stale data'),
    (r'^Saut de cours de (.+) — à vérifier \(division, erreur de cotation ou événement\)$',
     lambda m: 'Price jump of ' + m[1].replace(' % le ', '% on ') + ' — to check (split, quote error or event)'),
    (r'^Chiffres modifiés sans nouvelle publication vs la semaine dernière \((.+)\) — à vérifier$',
     lambda m: 'Figures changed without a new report vs last week (' + _labs(m[1]) + ') — to check'),
    (r'^Trimestre au (\S+) annoncé mais pas encore renseigné par la source de données — ratios arrêtés au (\S+)$',
     lambda m: f'Quarter ended {m[1]} reported but not yet in the data source — ratios as of {m[2]}'),
    (r'^Trimestre au (\S+) annoncé mais pas encore renseigné par la source de données — (.+)$',
     lambda m: f'Quarter ended {m[1]} reported but not yet in the data source — ' + m[2].replace('compte de résultat arrêté au', 'income statement as of').replace('flux de trésorerie arrêtés au', 'cash flow as of').replace(' ; ', '; ')),
    (r'^Seconde source : (.+)$', lambda m: 'Second source: ' + m[1]),
    (r'^Trimestres publiés incohérents avec l’exercice annuel \((.+), écart (\S+) %\) — ratios calculés sur l’exercice annuel$',
     lambda m: f"Published quarters inconsistent with the annual accounts ({_labs(m[1]+' ').strip()}, gap {m[2]}%) — ratios based on the annual accounts"),
]

def _labs(s):
    for k, v in LAB.items(): s = s.replace(k + ' ', v + ' ')
    return s.replace(' %', '%')

def en(x):
    if not isinstance(x, str): return x
    if x in WHY: return WHY[x]
    for p, f in RX:
        m = re.match(p, x)
        if m: return f(m)
    return x

def en_list(xs):
    return [en(x) for x in (xs or [])]
