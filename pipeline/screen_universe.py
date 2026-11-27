"""Étape 1 de la base large : liste des actions via le screener mondial Yahoo (cotations principales)."""
import yfinance as yf, json, time, sys
from yfinance import EquityQuery as Q
# Bourse principale par pays (codes Yahoo) + devise de cotation
EXCH={'us':['NMS','NYQ','NGM','NCM','ASE'],'ca':['TOR'],'gb':['LSE'],'fr':['PAR'],'de':['GER'],'it':['MIL'],'es':['MCE'],'nl':['AMS'],
 'ch':['EBS'],'se':['STO'],'dk':['CPH'],'no':['OSL'],'fi':['HEL'],'be':['BRU'],'at':['VIE'],'pt':['LIS'],'ie':['ISE'],'pl':['WSE'],'gr':['ATH'],
 'jp':['JPX'],'hk':['HKG'],'cn':['SHH','SHZ'],'tw':['TAI','TWO'],'kr':['KSC','KOE'],'in':['NSI'],'au':['ASX'],'sg':['SES'],'nz':['NZE'],
 'br':['SAO'],'mx':['MEX'],'cl':['SGO'],'za':['JNB'],'sa':['SAU'],'il':['TLV'],'tr':['IST'],'id':['JKT'],'th':['SET'],'my':['KLS'],'ph':['PHS'],'qa':['DOH'],'ae':['DFM','ADX']}
def fx_usd():
    cur=['EUR','GBP','CHF','SEK','DKK','NOK','PLN','JPY','HKD','CNY','TWD','KRW','INR','AUD','SGD','NZD','BRL','MXN','CLP','ZAR','SAR','ILS','TRY','IDR','THB','MYR','PHP','QAR','AED','CAD']
    px=yf.download([f'{c}USD=X' for c in cur],period='5d',progress=False)['Close'].ffill().iloc[-1]
    d={c:float(px[f'{c}USD=X']) for c in cur}; d['USD']=1.0
    d['GBp']=d['GBP']/100; d['ZAc']=d['ZAR']/100; d['ILA']=d['ILS']/100
    return d
if __name__=='__main__':
    fx=fx_usd(); json.dump(fx,open('../data/fx_usd.json','w'))
    out=[]
    for reg,exs in EXCH.items():
        for ex in exs:
            off=0; n=0
            while True:
                for attempt in range(5):
                    try:
                        r=yf.screen(Q('and',[Q('eq',['exchange',ex]),Q('gt',['intradaymarketcap',1e8])]),size=250,offset=off,sortField='intradaymarketcap',sortAsc=False); break
                    except Exception as e: time.sleep(5*(attempt+1)); r=None
                if not r or not r.get('quotes'): break
                for q in r['quotes']:
                    if q.get('quoteType')!='EQUITY': continue
                    p=q.get('regularMarketPrice'); sh=q.get('sharesOutstanding'); c=q.get('currency')
                    if not p or not sh or c not in fx: continue
                    mc=p*sh*fx[c]
                    if mc<3e8: continue
                    out.append({'symbol':q['symbol'],'name':q.get('longName') or q.get('shortName'),'exchange':ex,'region':reg,'currency':c,'price':p,'mcap_usd':mc,
                                'dayvalue_usd':(q.get('regularMarketVolume') or 0)*p*fx[c]})
                    n+=1
                off+=250
                if off>=r.get('total',0) or off>=6000: break
                time.sleep(0.3)
            print(reg,ex,n,flush=True)
    json.dump(out,open('../data/screen_raw.json','w')); print('TOTAL',len(out))
