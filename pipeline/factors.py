"""Facteurs officiels Fama-French (Kenneth French, Dartmouth) : régressions du portefeuille (niveau 4).
Modèles : CAPM, Fama-French 3 facteurs (1993), Carhart 4 facteurs (1997), Fama-French 5 facteurs (2015), FF5 + momentum.
Rendements hebdomadaires (vendredi) pour neutraliser le décalage des clôtures Europe / États-Unis ; écarts-types de Newey-West."""
import io, zipfile, time, requests, datetime as dt
import numpy as np, pandas as pd
import statsmodels.api as sm

BASE = 'https://mba.tuck.dartmouth.edu/pages/faculty/ken.french/ftp/'
FILES = {'ff3': 'F-F_Research_Data_Factors_daily_CSV.zip', 'ff5': 'F-F_Research_Data_5_Factors_2x3_daily_CSV.zip', 'mom': 'F-F_Momentum_Factor_daily_CSV.zip'}

def _load(name, tries=3):
    for a in range(tries):
        try:
            r = requests.get(BASE + name, timeout=120); r.raise_for_status()
            z = zipfile.ZipFile(io.BytesIO(r.content)); txt = z.read(z.namelist()[0]).decode('latin-1')
            rows, cols = [], None
            for line in txt.splitlines():
                p = [x.strip() for x in line.split(',')]
                if cols is None and len(p) > 1 and p[0] == '' and any(c for c in p[1:]):
                    cols = p[1:]; continue
                if cols and len(p) == len(cols) + 1 and len(p[0]) == 8 and p[0].isdigit():
                    rows.append([p[0]] + [float(x) for x in p[1:]])
            d = pd.DataFrame(rows, columns=['date'] + cols)
            d['date'] = pd.to_datetime(d['date'], format='%Y%m%d')
            return d.set_index('date') / 100.0  # fichiers en pourcentage
        except Exception:
            time.sleep(5 * (a + 1))
    return None

def load_factors():
    """SMB et HML du modèle à 3 facteurs (fichier 3 facteurs) pour CAPM / FF3 / Carhart ; SMB5, HML5, RMW, CMA du fichier 5 facteurs
    (le SMB à 5 facteurs est construit différemment : on ne mélange pas les deux)."""
    f3, f5, mo = _load(FILES['ff3']), _load(FILES['ff5']), _load(FILES['mom'])
    if f3 is None or f5 is None or mo is None: return None
    mo.columns = ['Mom']
    f5 = f5[['SMB', 'HML', 'RMW', 'CMA']].rename(columns={'SMB': 'SMB5', 'HML': 'HML5'})
    return f3.join(f5, how='inner').join(mo, how='inner')

MODELS = {'CAPM': ['Mkt-RF'], 'Fama-French 3': ['Mkt-RF', 'SMB', 'HML'], 'Carhart 4': ['Mkt-RF', 'SMB', 'HML', 'Mom'],
          'Fama-French 5': ['Mkt-RF', 'SMB5', 'HML5', 'RMW', 'CMA'], 'FF5 + momentum': ['Mkt-RF', 'SMB5', 'HML5', 'RMW', 'CMA', 'Mom']}
LABELS = {'Mkt-RF': 'Market', 'SMB': 'Size (small − big)', 'HML': 'Value (high − low B/M)', 'RMW': 'Profitability (robust − weak)',
          'CMA': 'Investment (conservative − aggressive)', 'Mom': 'Momentum (winners − losers)'}

def run(r_usd, start=None, sp500=None):
    """r_usd : rendements quotidiens du portefeuille en dollars (index = dates). sp500 : rendements quotidiens du S&P 500 (contrôle)."""
    checks = []
    F = load_factors()
    if F is None:
        return None, [{'test': 'Facteurs Fama-French', 'ok': None, 'detail': 'fichiers Dartmouth indisponibles — section masquée'}]
    age = (pd.Timestamp(dt.date.today()) - F.index[-1]).days
    checks.append({'test': 'Facteurs Fama-French à jour', 'ok': bool(age <= 150), 'detail': f'dernière date {F.index[-1].date()} ({age} j ; publication mensuelle avec ~1-2 mois de décalage)'})
    r = r_usd.dropna(); r.index = pd.to_datetime(r.index)
    if start is not None: r = r[r.index >= pd.Timestamp(start)]
    j = pd.concat([r.rename('P'), F], axis=1, join='inner').dropna()
    # contrôle d'alignement : le facteur marché (Mkt-RF + RF) doit suivre le S&P 500 au jour le jour
    if sp500 is not None:
        s = pd.concat([(F['Mkt-RF'] + F['RF']).rename('m'), sp500.rename('s')], axis=1, join='inner').dropna()
        s = s[s.index >= j.index[0]]
        c = float(s['m'].corr(s['s'])) if len(s) > 50 else np.nan
        checks.append({'test': 'Facteur marché FF vs S&P 500 (corrélation quotidienne)', 'ok': bool(np.isfinite(c) and c > 0.97), 'detail': f'{c:.3f} sur {len(s)} jours'})
    # rendements hebdomadaires composés (semaine se terminant le vendredi)
    W = (1 + j).resample('W-FRI').prod() - 1
    n_days = j.resample('W-FRI').size(); W = W[n_days >= 3]
    checks.append({'test': 'Historique suffisant pour la régression (≥ 52 semaines)', 'ok': bool(len(W) >= 52), 'detail': f'{len(W)} semaines'})
    if any(c['ok'] is False for c in checks):
        return None, checks
    y = W['P'] - W['RF']; out = []
    for name, fs in MODELS.items():
        X = sm.add_constant(W[fs]); m = sm.OLS(y, X).fit(cov_type='HAC', cov_kwds={'maxlags': 3})
        key = lambda f: {'SMB5': 'SMB', 'HML5': 'HML'}.get(f, f)  # même colonne d'affichage (taille, valeur)
        out.append({'model': name, 'alpha_ann': float(m.params['const'] * 52), 'alpha_t': float(m.tvalues['const']), 'alpha_p': float(m.pvalues['const']),
                    'betas': {key(f): {'beta': float(m.params[f]), 't': float(m.tvalues[f])} for f in fs}, 'r2': float(m.rsquared), 'r2_adj': float(m.rsquared_adj)})
    return {'models': out, 'labels': LABELS, 'freq': 'weekly (Friday), Newey-West standard errors (3 lags)', 'n_weeks': int(len(W)),
            'start': str(W.index[0].date()), 'end': str(j.index[-1].date()), 'currency': 'USD',
            'source': 'Kenneth R. French Data Library (Dartmouth) — US research factors'}, checks

if __name__ == '__main__':
    F = load_factors(); print(F.tail(3)); print(F.index[0].date(), F.index[-1].date(), F.shape)
