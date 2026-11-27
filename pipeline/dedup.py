import json,re,unicodedata,collections
d=json.load(open('../data/screen_raw.json'))
def norm(n):
    n=unicodedata.normalize('NFKD',n or '').encode('ascii','ignore').decode().lower()
    n=re.sub(r'\b(inc|corp|corporation|co|ltd|limited|plc|sa|s\.a|ag|nv|n\.v|se|spa|s\.p\.a|ab|asa|oyj|holding|holdings|group|the|class [a-z]|cl [a-z]|adr|ads|sponsored|common stock|ordinary shares?)\b','',n)
    return re.sub(r'[^a-z0-9]','',n)
seen={}
for x in sorted(d,key=lambda x:-x['dayvalue_usd']):
    k=norm(x['name'])
    if not k: continue
    if k in seen: continue
    seen[k]=x
u=list(seen.values())
print('après dédoublonnage',len(u))
for th in (2e5,5e5,1e6,2e6): print(f'valeur échangée du jour >= {th/1e6} M$:',sum(1 for x in u if x['dayvalue_usd']>=th))
pre=[x for x in u if x['dayvalue_usd']>=5e5]
json.dump(pre,open('../data/screen_dedup.json','w'))
print(collections.Counter(x['region'] for x in pre).most_common())
