"""Conversion en euros des cours du banc de test (taux Yahoo EURxxx=X, quotidiens). Les scores restent calculés en devise locale, comme
en production ; seuls les RENDEMENTS mesurés sont en euros (sinon les marchés à forte inflation, ex. la Turquie, gonflent les résultats)."""
import os, numpy as np, pandas as pd, yfinance as yf
R = '../data/research'
SUB = {'GBp': ('GBP', 100), 'ZAc': ('ZAR', 100), 'ILA': ('ILS', 100)}

def fx_table(ccys, start='2016-06-01'):
    p = f'{R}/fx_eur.pkl'
    if os.path.exists(p):
        F = pd.read_pickle(p)
        if all(SUB.get(c, (c, 1))[0] in F or SUB.get(c, (c, 1))[0] == 'EUR' for c in ccys): return F
    base = sorted({SUB.get(c, (c, 1))[0] for c in ccys} - {'EUR'})
    raw = yf.download([f'EUR{b}=X' for b in base], start=start, auto_adjust=False, progress=False)['Close']
    raw.columns = [c[3:6] for c in raw.columns]; raw.index = pd.to_datetime(raw.index).tz_localize(None)
    raw.to_pickle(p); return raw

def to_eur(C, ccy_of):
    """C : cours locaux (dates x symboles) ; ccy_of : {symbole: devise}. Retourne les cours en euros."""
    F = fx_table(set(ccy_of.values()))
    F = F.reindex(F.index.union(C.index)).ffill().reindex(C.index)
    out = {}
    for s in C.columns:
        c = ccy_of.get(s, 'USD'); b, k = SUB.get(c, (c, 1))
        out[s] = C[s] / k if b == 'EUR' else C[s] / k / F[b]
    return pd.DataFrame(out)
