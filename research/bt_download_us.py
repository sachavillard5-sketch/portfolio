"""Banc de test — cours quotidiens 2012-2026 des sociétés américaines de la base (pour le test des blocs fondamentaux SEC).
Usage : python3 bt_download_us.py -> ../data/research/prices_us.pkl"""
import json, time, pandas as pd, yfinance as yf
R = '../data/research'
U = json.load(open(f'{R}/../site/universe_large.json')); df = pd.DataFrame(U['rows'], columns=U['cols'])
syms = sorted(df[df.country == 'United States'].sym.tolist())
frames = {}
for i in range(0, len(syms), 50):
    b = syms[i:i + 50]
    for k in range(3):
        try: x = yf.download(b, start='2012-01-01', auto_adjust=True, progress=False, group_by='ticker', threads=True); break
        except Exception as e: print('retry', e, flush=True); time.sleep(10)
    for s in b:
        try:
            d = x[s][['Open', 'High', 'Low', 'Close', 'Volume']].dropna(subset=['Close'])
            if len(d) > 300: frames[s] = d
        except Exception: pass
    print(f'cours {min(i + 50, len(syms))}/{len(syms)} — obtenus {len(frames)}', flush=True)
pd.to_pickle(frames, f'{R}/prices_us.pkl'); print('TERMINÉ', len(frames))
