"""Banc de test — fondamentaux point-in-time (sociétés américaines) : comptes officiels SEC (XBRL « companyfacts »), date de dépôt incluse,
pour recalculer les blocs ratios et valeur tels qu'ils étaient connus à chaque date (pas de regard vers l'avenir).
Contact SEC lu dans SEC_USER_AGENT (exigé par la SEC). Reprise possible : les sociétés déjà téléchargées sont sautées.
Usage : python3 sec_download.py  -> ../data/research/sec/facts.jsonl (une ligne par société, uniquement les postes utiles)"""
import os, json, time, sys, requests, pandas as pd
R = '../data/research'; OUT = f'{R}/sec'; os.makedirs(OUT, exist_ok=True)
UA = {'User-Agent': os.environ['SEC_USER_AGENT']}
TAGS = {'us-gaap': ['Revenues', 'RevenueFromContractWithCustomerExcludingAssessedTax', 'SalesRevenueNet', 'RevenueFromContractWithCustomerIncludingAssessedTax',
                    'NetIncomeLoss', 'ProfitLoss', 'NetIncomeLossAvailableToCommonStockholdersBasic', 'GrossProfit', 'CostOfRevenue', 'CostOfGoodsAndServicesSold',
                    'OperatingIncomeLoss', 'Assets', 'Liabilities', 'StockholdersEquity', 'AssetsCurrent', 'LiabilitiesCurrent', 'InventoryNet',
                    'CashAndCashEquivalentsAtCarryingValue', 'LongTermDebt', 'LongTermDebtNoncurrent', 'LongTermDebtCurrent', 'DebtCurrent', 'ShortTermBorrowings',
                    'NetCashProvidedByUsedInOperatingActivities', 'PaymentsToAcquirePropertyPlantAndEquipment', 'DepreciationDepletionAndAmortization',
                    'DepreciationAndAmortization', 'EarningsPerShareDiluted', 'PaymentsOfDividends', 'PaymentsOfDividendsCommonStock',
                    'PaymentsForRepurchaseOfCommonStock', 'InterestExpense', 'WeightedAverageNumberOfDilutedSharesOutstanding'],
        'dei': ['EntityCommonStockSharesOutstanding']}

def main():
    U = json.load(open(f'{R}/../site/universe_large.json')); df = pd.DataFrame(U['rows'], columns=U['cols'])
    us = df[df.country == 'United States'][['sym', 'sector', 'industry']]
    tick = requests.get('https://www.sec.gov/files/company_tickers.json', headers=UA, timeout=30).json()
    cik = {v['ticker'].upper(): str(v['cik_str']).zfill(10) for v in tick.values()}
    us = us.assign(cik=us.sym.str.upper().str.replace('-', '.', regex=False).map(cik).fillna(us.sym.str.upper().map(cik))).dropna(subset=['cik'])
    done = set()
    p = f'{OUT}/facts.jsonl'
    if os.path.exists(p): done = {json.loads(l)['sym'] for l in open(p)}
    todo = us[~us.sym.isin(done)]
    print(f'{len(us)} sociétés US avec CIK, {len(done)} déjà faites, {len(todo)} à télécharger', flush=True)
    f = open(p, 'a'); t0 = time.time(); n = 0
    for _, r in todo.iterrows():
        for k in range(4):
            try:
                x = requests.get(f'https://data.sec.gov/api/xbrl/companyfacts/CIK{r.cik}.json', headers=UA, timeout=60)
                if x.status_code == 404: x = None; break
                x.raise_for_status(); x = x.json(); break
            except Exception as e:
                time.sleep(2 * (k + 1)); x = None
        if x is None: continue
        facts = {}
        for ns, tags in TAGS.items():
            for t in tags:
                node = x.get('facts', {}).get(ns, {}).get(t)
                if not node: continue
                for unit, rows in node['units'].items():
                    if unit not in ('USD', 'USD/shares', 'shares'): continue
                    facts[t] = [[q.get('start'), q['end'], q['val'], q.get('form'), q.get('fp'), q.get('fy'), q.get('filed')] for q in rows
                                if q.get('form') in ('10-K', '10-Q', '10-K/A', '10-Q/A', '20-F', '40-F')]
        f.write(json.dumps({'sym': r.sym, 'cik': r.cik, 'sector': r.sector, 'industry': r.industry, 'facts': facts}) + '\n'); n += 1
        if n % 100 == 0: f.flush(); print(f'{n}/{len(todo)} — {time.time() - t0:.0f} s', flush=True)
        time.sleep(0.12)   # < 10 requêtes par seconde (règle d'accès équitable de la SEC)
    f.close(); print('TERMINÉ', n)

if __name__ == '__main__': main()
