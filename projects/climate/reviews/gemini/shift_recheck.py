"""Small adapter for independent constant-shift functions on the full 93-site extract.

Reviewer's original convenience report is specific to an early 31-site extract.
Here we invoke only its parsing, MAE optimization and evaluation functions.
No geography is inferred from station prefixes.
"""
from pathlib import Path
import csv,sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
import shift_core as robust
stations=robust.load_stations(HERE.parent/'stations.csv')
a,z=robust.load_development(HERE.parent/'development-all.csv.gz',stations)
assert len(z['stations_seen'])==93 and z['total_rows']==192030
fit=[r for r in a if r['year']<2020]
dev=[r for r in a if r['year']>=2020]
assert robust.fit_shift(a)[0]==14
k,err,curve=robust.fit_shift(fit)
ev=robust.eval_shift(dev,k)
assert k==14 and ev['n']==168 and ev['estimated']==1746 and ev['observed']==1805 and ev['FN']==161 and ev['FP']==102
print('2016-2019 fitting',k,err,'full development',robust.fit_shift(a)[0],'validation',ev)
rows=[]
for name in ('year','state'):
    for value in sorted({r[name] for r in fit}):
        train=[r for r in fit if r[name]!=value]
        kg,err,curve=robust.fit_shift(train)
        group=dev if name=='year' else [r for r in dev if r[name]==value]
        per=robust.eval_shift(group,kg)
        raw=robust.eval_shift(group,0)
        rows.append(dict(omitted=name,level=value,shift_mm=kg,fit_MAE=err,validation_n=per['n'],
                         validation_MAE=per.get('MAE'),validation_hour_MAE=raw.get('MAE'),all_validation_MAE=robust.eval_shift(dev,kg)['MAE']))
    print(name,[(r['level'],r['shift_mm']) for r in rows if r['omitted']==name])
with (HERE/'shift_stability.csv').open('w',encoding='utf8',newline='') as f:
    w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
