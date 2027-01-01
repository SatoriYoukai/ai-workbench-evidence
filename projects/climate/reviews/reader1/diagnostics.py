"""Optional post hoc diagnostics, using only frozen summaries and verify.py output."""
from pathlib import Path
from math import asin,cos,sin,radians,sqrt
import csv
P=Path(__file__).resolve().parent
def table(k):
    with (P.parents[1]/'results'/k).open(encoding='utf8') as f:return list(csv.DictReader(f))
x=table('stations.csv')
def distance(a,b):
    lat1,lat2=radians(float(a['lat'])),radians(float(b['lat']))
    dlon=radians(float(a['lng'])-float(b['lng']))
    return 2*6371*asin(sqrt(sin((lat1-lat2)/2)**2+cos(lat1)*cos(lat2)*sin(dlon/2)**2))
nearest=sorted(min((distance(a,b),a['id'],a['state'],a['name'],b['id'],b['state'],b['name'])
                   for b in x if b['holdout']=='False') for a in x if a['holdout']=='True')
print('Closest pair by great-circle distance (km)',nearest[0])
print('Held-out stations with a development station within 50 km',sum(v[0]<50 for v in nearest))
s=[row for row in table('sampling_by_site.csv') if row['scenario']=='primary']
print('No six minute threshold days',[(p['station'],p['days']) for p in s if p['six']=='0'])
print('robust_flip_20',sum(int(p['robust_flip_20']) for p in s))
print('Equal weight across positive stations',sum(int(p['six_only'])/int(p['six']) for p in s if int(p['six']))/sum(bool(int(p['six'])) for p in s))
text=(P/'verification.txt').read_text(encoding='utf-8-sig')
assert 'Checks passed.' in text
rows=text.split('six only / six]')[1].strip().splitlines()[:12]
months=[tuple(map(int,r.split()[3:5])) for r in rows]
assert len(months)==12 and list(map(sum,zip(*months)))==[14277,2361]
for i,name in zip([-1,2,5,8],['DJF','MAM','JJA','SON']):
    q,h=map(sum,zip(*(months[j] for j in (i,i+1,i+2))))
    print(name,'six only / six',h,q,h/q,'omitting group',(2361-h)/(14277-q))
t=table('test_station_year.csv')
s={(z['id'],str(i)) for z in x if z['holdout']=='True' for i in range(2022,2026)}
print('No retained days',sorted(s-{(w['station'],w['year']) for w in t}))
print('Below 90% but nonempty',[(w['station'],w['year'],w['days']) for w in t if w['holdout']=='True' and w['eligible']=='False'])

