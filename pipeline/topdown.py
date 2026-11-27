"""Top-down complet (cours ch. 3) — niveaux 1 et 2, affichés sur le site (onglet Recommendations) ; branchement sur les ratings
seulement après validation de Sacha (backtest dans bt_topdown.py).
Niveau 1, marché (actions US) :
  - valorisation vs historique 1926-2026 (B/M agrégé, Kenneth French) et rendement attendu qui en découle (régression sur l'historique) ;
  - prime de risque : rendement des bénéfices (12 mois et prévisionnel) − taux réel 10 ans (FRED DFII10) ;
  - Gordon : rendement du dividende x (1 + g) + g − taux 10 ans (g = inflation anticipée FRED T10YIE + 2 % de croissance réelle) ;
  - CAPE de Shiller si le fichier est accessible (shillerdata.com, hébergé sur img1.wsimg.com).
Niveau 2, secteurs et style :
  - valorisation de chaque secteur US vs son propre historique (12 secteurs French, z-score sur 20 ans) ;
  - écart de valorisation value / growth (B/M décile 10 / décile 1) et rendement attendu de HML ;
  - diffusion des révisions de BPA par secteur (univers serré, 30 jours)."""
import io, json, requests, numpy as np, pandas as pd

IND = {'NoDur': 'Consumer staples', 'Durbl': 'Consumer durables', 'Manuf': 'Manufacturing', 'Enrgy': 'Energy', 'Chems': 'Chemicals',
       'BusEq': 'Technology (business equipment)', 'Telcm': 'Telecom', 'Utils': 'Utilities', 'Shops': 'Retail & wholesale', 'Hlth': 'Healthcare',
       'Money': 'Finance', 'Other': 'Other'}
SHILLER = 'https://img1.wsimg.com/blobby/go/e5e77e0b-59d1-44d9-ab25-4763ac982e53/downloads/70fec4f5-727f-4e53-b5f1-179af109c5fa/ie_data.xls'

def fred_last(sid):
    t = requests.get(f'https://fred.stlouisfed.org/graph/fredgraph.csv?id={sid}&cosd=2026-01-01', timeout=30).text
    f = pd.read_csv(io.StringIO(t)); f.columns = ['d', 'v']; f['v'] = pd.to_numeric(f.v, errors='coerce'); f = f.dropna()
    return float(f.v.iloc[-1]) / 100, str(f.d.iloc[-1])

def us_aggregate(E, n=500):
    """500 plus grosses sociétés US (cotées et publiant en dollars) : P/E agrégé = somme des capitalisations / somme des résultats."""
    U = E[(E.country == 'United States') & (E.ccy == 'USD') & (E.fin == 'USD')].sort_values('mcap_usd', ascending=False).head(n)
    mc = U.mcap_usd; ni = pd.to_numeric(U.net_income, errors='coerce')
    fe = pd.to_numeric(U.forwardEps, errors='coerce') * (U.mcap_quote / U.price)
    m = fe.notna()
    return {'n': int(len(U)), 'pe_trailing': float(mc.sum() / ni.sum()), 'pe_forward': float(mc[m].sum() / fe[m].sum()),
            'div_yield': float((U.div_yield.fillna(0) * mc).sum() / mc.sum()), 'forward_coverage': float(mc[m].sum() / mc.sum())}

def shiller_url():
    """Lien du fichier ie_data.xls lu sur shillerdata.com (le lien change quand le site est réorganisé) ; sinon le lien connu."""
    import re
    try:
        t = requests.get('https://shillerdata.com/', timeout=30).text
        m = re.search(r'(?:https?:)?//img1\.wsimg\.com/[^"\'\s<>]*ie_data\.xls[^"\'\s<>]*', t)
        if m: return ('https:' + m.group(0)) if m.group(0).startswith('//') else m.group(0)
    except Exception:
        pass
    return SHILLER

def shiller_cape():
    """CAPE de Shiller (prix réel / moyenne des bénéfices réels des 10 années précédentes), mensuel depuis 1881. Affichage seul.
    Contrôle : le CAPE du dernier mois est recalculé à partir des colonnes prix réel et bénéfices réels du fichier (écart < 0,5 %)."""
    try:
        import xlrd  # noqa: F401  (lecture des .xls)
    except ImportError:
        return {'error': 'xlrd missing (pip install xlrd)'}
    try:
        r = requests.get(shiller_url(), timeout=60); r.raise_for_status()
    except Exception:
        return {'error': 'Shiller data not reachable'}
    try:
        x = pd.read_excel(io.BytesIO(r.content), sheet_name='Data', skiprows=7)
        x = x[pd.to_numeric(x['Date'], errors='coerce').notna()].reset_index(drop=True)
        cape = pd.to_numeric(x['CAPE'], errors='coerce'); P = pd.to_numeric(x['Price'], errors='coerce'); E = pd.to_numeric(x['Earnings'], errors='coerce')
        s = cape.dropna(); i = s.index[-1]; last = float(s.iloc[-1])
        chk = float(P.iloc[i] / E.iloc[i - 120:i].mean())          # 120 mois de bénéfices finissant le mois précédent
        if abs(chk / last - 1) > 0.005: return {'error': f'CAPE check failed ({last:.2f} in file vs {chk:.2f} recomputed)'}
        fd = lambda k: f"{float(x['Date'].iloc[k]):.2f}"                 # format Shiller AAAA.MM (octobre = AAAA.1 -> '2026.10')
        ser = [[fd(k)[:4], round(float(v), 2)] for k, v in s.items() if fd(k).endswith('.06')]
        # dernier mois provisoire : Shiller y met le dernier cours connu à sa mise à jour (pas la moyenne du mois) et les bénéfices
        # trimestriels ne sont pas encore publiés (contrôle du 3/10 : juin-août = moyennes mensuelles exactes du S&P 500, sept. = un seul cours)
        return {'cape': last, 'month': fd(i).replace('.', '-'), 'preliminary': bool(pd.isna(E.iloc[i])), 'percentile': float((s < last).mean()), 'median': float(s.median()),
                'max': float(s.max()), 'max_month': fd(s.idxmax()).replace('.', '-'), 'n_months': int(len(s)),
                'first_month': fd(s.index[0]).replace('.', '-'), 'check_recomputed': chk, 'history_june': ser}
    except Exception as e:
        return {'error': f'Shiller file format changed ({type(e).__name__})'}

def style_signal():
    """Signal de style pour le rating : écart de valorisation value / growth (B/M décile 10 / décile 1, French, fin juin) comparé à son
    historique depuis 1927 ; signal = 2 x percentile - 1 (de -1 = growth à +1 = value)."""
    import ffdata
    _, bm = ffdata.bm_deciles()
    sp = np.log(bm['Hi 10'] / bm['Lo 10']).dropna()
    p = float((sp < sp.iloc[-1]).mean())
    return {'year': int(sp.index[-1]), 'spread': float(np.exp(sp.iloc[-1])), 'percentile': p, 'signal': float(np.clip(2 * p - 1, -1, 1)),
            'weight_in_score': 0.02}

def build(E, deep=None):
    import bt_topdown
    out = {}
    bt, M, S, V = bt_topdown.run()
    out['backtest'] = {k: bt[k] for k in ('market', 'sectors', 'value_growth')}
    out['backtest']['market'] = {k: v for k, v in bt['market'].items() if k != 'history'}
    out['market_history'] = bt['market']['history']
    out['source'] = bt['source']
    # niveau 1 : prime de risque et Gordon
    agg = us_aggregate(E)
    y10, d10 = fred_last('DGS10'); r10, dr = fred_last('DFII10'); be, db = fred_last('T10YIE')
    g = be + 0.02
    ey, fey = 1 / agg['pe_trailing'], 1 / agg['pe_forward']
    gordon = agg['div_yield'] * (1 + g) + g
    out['market'] = {**agg, 'earn_yield': ey, 'fwd_earn_yield': fey, 'ust10': y10, 'ust10_date': d10, 'real10': r10, 'real10_date': dr,
                     'breakeven10': be, 'g_long_run': g, 'erp_trailing': ey - r10, 'erp_forward': fey - r10,
                     'gordon_return': gordon, 'erp_gordon': gordon - y10, 'erp_model': 0.05,
                     'valuation': bt['market']['now'], 'cape': shiller_cape()}
    # niveau 2 : secteurs (vs propre historique) et style
    now = bt['sectors']['now']
    out['sectors_us'] = sorted([{'code': k, 'name': IND.get(k, k), 'z': v['z'], 'rel_bm': v['rel_bm']} for k, v in now.items()], key=lambda r: -(r['z'] or -9))
    vg = bt['value_growth']; vs = V.dropna(subset=['fwd1'])
    b = np.polyfit(vs.spread, vs.fwd1, 1)
    out['value_growth'] = {**vg['now'], 'pred_hml_1y': float(b[0] * np.log(vg['now']['spread']) + b[1])}
    # révisions de BPA par secteur (univers serré)
    if deep:
        rows = []
        for s, d in deep.items():
            if not d or d.get('error') or s not in E.index: continue
            u, dn = d.get('rev_up30'), d.get('rev_down30')
            if u is None and dn is None: continue
            rows.append({'sector': E.at[s, 'sector'], 'up': u or 0, 'down': dn or 0})
        R = pd.DataFrame(rows)
        if len(R):
            G = R.groupby('sector').agg(up=('up', 'sum'), down=('down', 'sum'), n=('up', 'size'))
            G['diffusion'] = (G.up - G.down) / (G.up + G.down).replace(0, np.nan)
            out['revisions'] = [{'sector': k, 'diffusion': None if pd.isna(r.diffusion) else float(r.diffusion), 'up': int(r.up), 'down': int(r.down), 'n': int(r.n)}
                                for k, r in G.sort_values('diffusion', ascending=False).iterrows()]
    return out

if __name__ == '__main__':
    S = pd.read_pickle('../data/build_state.pkl')
    T = build(S['E'], S['deep'])
    json.dump(T, open('../data/site/topdown.json', 'w'), default=float)
    print(json.dumps({k: v for k, v in T['market'].items()}, indent=1, default=float))
    print(T['value_growth']); print(T.get('revisions', [])[:5])
