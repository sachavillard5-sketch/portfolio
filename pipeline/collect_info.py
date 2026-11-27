"""Collecte des fiches fondamentales Yahoo pour la base large, avec reprise et gestion des limites (429)."""
import yfinance as yf, json, time, os, sys, random
F=['longName','sector','industry','country','longBusinessSummary','website','fullTimeEmployees','marketCap','enterpriseValue','currency','financialCurrency',
 'averageVolume','beta','trailingPE','forwardPE','trailingPegRatio','priceToBook','priceToSalesTrailing12Months','enterpriseToEbitda','enterpriseToRevenue',
 'grossMargins','operatingMargins','ebitdaMargins','profitMargins','returnOnEquity','returnOnAssets','revenueGrowth','earningsGrowth','earningsQuarterlyGrowth',
 'debtToEquity','currentRatio','quickRatio','totalCash','totalDebt','ebitda','totalRevenue','netIncomeToCommon','freeCashflow','operatingCashflow','grossProfits',
 'dividendYield','payoutRatio','fiftyTwoWeekHigh','fiftyTwoWeekLow','fiftyDayAverage','twoHundredDayAverage','52WeekChange','targetMeanPrice','targetHighPrice','targetLowPrice',
 'recommendationMean','recommendationKey','numberOfAnalystOpinions','heldPercentInsiders','heldPercentInstitutions','shortPercentOfFloat','overallRisk','auditRisk',
 'trailingEps','forwardEps','bookValue','sharesOutstanding','currentPrice','mostRecentQuarter','earningsTimestamp','exchange']
src=json.load(open(sys.argv[1])); out=sys.argv[2]
done=set()
if os.path.exists(out):
    for l in open(out): done.add(json.loads(l)['symbol'])
todo=[x for x in src if x['symbol'] not in done]
print('à faire',len(todo),'déjà',len(done),flush=True)
pause=[0.0]
def one(x):
    for a in range(6):
        try:
            time.sleep(pause[0]+random.random()*0.2)
            i=yf.Ticker(x['symbol']).info
            if not i or len(i)<5: raise ValueError('vide')
            r={'symbol':x['symbol'],'region':x['region'],'exchange_code':x['exchange'],'mcap_usd_screen':x['mcap_usd']}
            for k in F:
                v=i.get(k)
                if k=='longBusinessSummary' and v: v=v[:400]
                r[k]=v
            pause[0]=pause[0]*0.9; return r
        except Exception as e:
            if '429' in str(e) or 'Too Many' in str(e) or 'Rate' in str(e): pause[0]=min(pause[0]+0.5,3); time.sleep(20)
            else: time.sleep(1+a)
    return {'symbol':x['symbol'],'region':x['region'],'error':True}
from watchdog import run_bounded
with open(out,'a') as f:
    # au plus 4 requêtes simultanées ; une fiche bloquée plus de 6 min est notée en erreur (reprise au prochain passage)
    for k,r in enumerate(run_bounded(one,todo,workers=4,timeout=360,on_timeout=lambda x:{'symbol':x['symbol'],'region':x['region'],'error':True})):
        f.write(json.dumps(r,default=str)+'\n')
        if k%250==0: f.flush(); print(k,time.strftime('%H:%M:%S'),'pause',round(pause[0],1),flush=True)
print('FINI',flush=True)
os._exit(0)
