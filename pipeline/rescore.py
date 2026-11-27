"""Recalcule valorisation, scores et ratings à partir de l'état du dernier calcul (sans retélécharger cours ni états financiers).
Sert quand on corrige la méthode : les données restent, seuls les calculs changent."""
import pandas as pd, numpy as np, json, yfinance as yf, datetime as dt, warnings
warnings.filterwarnings('ignore')
from scoring import score_all, finalize, dcf_value, fix_mcap
D='../data'
S=pd.read_pickle(f'{D}/build_state.pkl')
E,recs_old,deep,feats,core=S['E'],S['recs'],S['deep'],S['feats'],S['core']
RF=S['RF']
try: RF_LONG=float(yf.Ticker('^TNX').history(period='5d')['Close'].iloc[-1])/100
except Exception: RF_LONG=0.05
before=E['mcap_quote'].copy()
E=fix_mcap(E)
chg=E.index[(E.mcap_quote/before-1).abs()>0.05]
print('Capitalisations corrigées (plusieurs catégories d’actions) :',len(chg),list(chg[:12]))
# Pour l'univers serré, les ratios de valorisation issus des comptes sont recalés sur la nouvelle capitalisation
for s in chg:
    if s in core and s in deep and deep[s].get('ratios'):
        k=E.at[s,'mcap_quote']/before[s]; R=deep[s]['ratios']
        for key in ['val_pe','val_ps','val_pb','val_pfcf']:
            if R.get(key) is not None: R[key]*=k
        for key in ['val_earn_yield','val_fcf_yield','sh_div_yield','sh_buyback_yield','sh_yield']:
            if R.get(key) is not None: R[key]/=k
        for a,b in [('pe','val_pe'),('ps','val_ps'),('pb','val_pb'),('fcf_yield','val_fcf_yield'),('earn_yield','val_earn_yield')]:
            if R.get(b) is not None: E.at[s,a]=R[b]
import os
SECOND=json.load(open(f'{D}/second_source.json')) if os.path.exists(f'{D}/second_source.json') else {}
# fix_mcap recalcule les multiples depuis les champs de synthèse Yahoo : on réintègre l'analyse approfondie par-dessus,
# exactement comme build.py (sinon l'univers serré perdait ses ratios calculés sur les états financiers — constat de l'audit du 2/10/2026)
from build import integrate_deep
E=integrate_deep(E,{s:d for s,d in deep.items() if s in core},SECOND,RF_LONG)
print('Analyse approfondie réintégrée, DCF recalculés | taux long',round(RF_LONG*100,2),'%')
from scoring import apply_second_source
E=apply_second_source(E,deep,SECOND)
E['eligible']=True
E2,views=score_all(E,RF,S.get('regime'))
E2,recs=finalize(E2,lambda s: feats.get(s) or recs_old.get(s,{}))
log=S['log']+[f"{dt.datetime.now():%H:%M:%S} Recalcul sans retéléchargement (seconde source : {len(SECOND)} sociétés vérifiées ; capitalisations corrigées : {len(chg)})",
              'Répartition des ratings : '+json.dumps(E2.rating.value_counts().to_dict())]
S.update({'E':E2,'recs':recs,'views':views,'log':log})
pd.to_pickle(S,f'{D}/build_state.pkl')
print(log[-1])
