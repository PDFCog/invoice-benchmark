import json,sys
rows=[json.loads(l) for l in open(sys.argv[1])]
amt=lambda v: v.get('amount') if isinstance(v,dict) else None
out=[];within_n=0
for r in rows:
    T,o=r['T'],r['out']; e=T['error']
    if not e or (o.get('checks') or {}).get('passed') is not True: continue
    k=e['kind']; d=abs(e.get('delta') or 0)
    if k=='row': ref=T['items'][e['row']]['amount']-e.get('delta',0) if 'row' in e else min(i['amount'] for i in T['items'])
    elif k=='sub': ref=T['subtotal']
    else: ref=T['total']
    within = k!='qty' and d <= max(0.011, abs(ref)*0.005)+1e-9
    within_n+=within
    if not within: out.append((r['seed'],T['family'],T['extras'],e,round(d/abs(ref)*100,3) if ref else None,o['checks'], {n:amt(o['fields'].get(n)) for n in ('subtotal','tax','total','shipping','discount')}, (T['subtotal'],T['tax'],T['total'])))
print('within tolerance',within_n,'beyond',len(out))
for x in out: print(x)
