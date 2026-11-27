"""Banc de test — étape 1 : échantillon mondial stratifié par zone (comme le backtest du 2/10/2026 : ~1 500 actions)
et historique de cours quotidien 2017-2026 (yfinance, ajusté des dividendes et splits).
Usage : python3 bt_download.py [n_par_zone_max]   -> ../data/research/sample.json, ../data/research/prices.pkl"""
import json, sys, time, pandas as pd, numpy as np, yfinance as yf
D = '../data'; OUT = f'{D}/research'
U = json.load(open(f'{D}/site/universe_large.json'))
df = pd.DataFrame(U['rows'], columns=U['cols'])
cap = int(sys.argv[1]) if len(sys.argv) > 1 else 220
# Stratification : jusqu'à `cap` actions par zone, tirées au hasard (graine fixe) — biais du survivant assumé (sociétés cotées aujourd'hui)
smp = pd.concat([g.sample(min(len(g), cap), random_state=7) for _, g in df.groupby('zone')])
syms = sorted(smp.sym.tolist())
json.dump({'built': time.strftime('%Y-%m-%d'), 'syms': syms, 'zone': dict(zip(smp.sym, smp.zone)), 'sector': dict(zip(smp.sym, smp.sector)),
           'ccy': dict(zip(smp.sym, smp.ccy))}, open(f'{OUT}/sample.json', 'w'))
print('échantillon', len(syms), smp.zone.value_counts().to_dict(), flush=True)
frames = {}
for i in range(0, len(syms), 50):
    b = syms[i:i + 50]
    for k in range(3):
        try:
            x = yf.download(b, start='2016-06-01', auto_adjust=True, progress=False, group_by='ticker', threads=True); break
        except Exception as e:
            print('retry', e, flush=True); time.sleep(10)
    for s in b:
        try:
            d = x[s][['Open', 'High', 'Low', 'Close', 'Volume']].dropna(subset=['Close'])
            if len(d) > 300: frames[s] = d
        except Exception: pass
    print(f'cours {min(i + 50, len(syms))}/{len(syms)} — obtenus {len(frames)}', flush=True)
pd.to_pickle(frames, f'{OUT}/prices.pkl')
print('TERMINÉ', len(frames))
