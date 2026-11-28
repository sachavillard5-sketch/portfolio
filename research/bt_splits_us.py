"""Banc de test — cours non ajustés des dividendes (ajustés des seules divisions) et divisions d'actions des sociétés US, pour calculer
la capitalisation à chaque date : actions publiées x cours, nombre d'actions ramené sur la base actuelle par les divisions ultérieures.
Usage : python3 bt_splits_us.py -> ../data/research/us_close_splits.pkl"""
import json, time, pandas as pd, yfinance as yf
R = '../data/research'
syms = sorted(pd.read_pickle(f'{R}/prices_us.pkl').keys())
close, splits = {}, {}
for i in range(0, len(syms), 50):
    b = syms[i:i + 50]
    for k in range(3):
        try: x = yf.download(b, start='2012-01-01', auto_adjust=False, actions=True, progress=False, group_by='ticker', threads=True); break
        except Exception as e: print('retry', e, flush=True); time.sleep(10)
    for s in b:
        try:
            close[s] = x[s]['Close'].dropna(); sp = x[s]['Stock Splits']; splits[s] = sp[sp > 0]
        except Exception: pass
    print(f'{min(i + 50, len(syms))}/{len(syms)}', flush=True)
pd.to_pickle({'close': close, 'splits': splits}, f'{R}/us_close_splits.pkl'); print('TERMINÉ', len(close))
