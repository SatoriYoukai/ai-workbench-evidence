"""Independent tabulation for preprint review. Read-only relative to Climate archives.
Run from Climate with python -IB -X utf8 reviews/check_claims.py.
"""
import csv,io,json,gzip,math,collections,hashlib,statistics,datetime as dt
from pathlib import Path
import os
RAW=Path(os.environ.get('TIDE_RAW','raw'))
from decimal import Decimal
def rows(name):
    with Path(name if '/' in name else 'results/'+name+'.csv').open(encoding='utf8') as f: return list(csv.DictReader(f))
def t(a,k):return sum(int(r[k] or 0) for r in a)
def ct(a,*k): return collections.Counter(tuple(r[x] for x in k) for r in a)
def display(k,q,w):
    print(k,q)
    if q!=w: raise ValueError((k,q,w))
def mm(value):return int(Decimal(str(value))*1000)
def rawfile(name):
    p=RAW/name
    b=gzip.decompress(p.read_bytes())
    j=json.loads(p.with_suffix('.meta.json').read_text(encoding='utf8'))
    if len(b)!=j['bytes'] or hashlib.sha256(b).hexdigest()!=j['sha256']:raise RuntimeError(p)
    return b
stations=json.loads(rawfile('stations.json.gz'))['stations']
panel={str(r['id']):r for r in stations if r['tidal'] and r['HTFhistorical'] and (r.get('floodlevels') or {}).get('nos_minor') is not None}
display('stations',(len(stations),len(panel)),(302,133))
table=rows('stations')
assert len(table)==len(panel) and set(panel)=={r['id'] for r in table}
for r in table:
 s=panel[r['id']]
 assert mm(s['floodlevels']['nos_minor'])==int(r['nos_minor']) and int(r['offset'])==s['timezonecorr']
a=rows('boundary_6min')
B=[r for r in a if r['group']=='LST_2025' and r['full']=='1']
display('2025 six-minute [full, above, summary above, complete field, above among complete fields, stressed, high differs, low differs, either]',(len(B),t(B,'true_event'),t(B,'summary_event'),sum(r['max_pc']=='100' for r in B),sum(r['max_pc']=='100' and r['true_event']=='1' for r in B),sum(int(r['threshold'])-int(r['max_reported'])>20 and int(r['max_actual'])-int(r['threshold'])>=20 for r in B),sum(r['max_error']!='0' for r in B),sum(r['min_error']!='0' for r in B),sum(r['max_error']!='0' or r['min_error']!='0' for r in B)),(1579,47,13,24,0,28,1185,1132,1505))
print('clean / earlier verdict for positives',ct([r for r in B if r['true_event']=='1'],'clean','summary_event'))
for year in ('UTC_newyear_2020','LST_Dec2024'):
 b=[r for r in a if (r['group']==year or (year=='LST_Dec2024' and r['day']=='2025-01-01')) and r['full']=='1']
 print(year,len(b),ct(b,'max_late_match','min_late_match','max_early_match','min_early_match','summary_event','true_event'))
q=rows('hourly_coverage');h=rows('hourly_exceptions')
for mode,yr,g in [('GMT',None,False),('LST',None,False),('LST',None,True),('LST','2025',False)]:
 w=[r for r in q if r['calendar']==mode and (not yr or r['year']==yr) and r['full']=='True' and (not g or r['clean']=='True')]
 print(mode,yr,g, {k:t(w,k) for k in ('n_days','any_partial','reported_pair','wrong_value','false_low','false_high','true_event','screened_event','wrong_time','anomaly')},'edges',t([r for r in w if r['edge']=='True'],'true_event'))
display('hourly max abs',max((abs(int(r['max'])-int(r['raw_high'])),r['station'],r['date']) for r in h),(4101,'8410140','2025-06-30'))
print('overlap',ct([r for r in h if r['year']=='2025' and r['true_event']=='True'],'screened_event','false_low'))
a=rows('derived_extrema')
for m in (a,[r for r in a if int(r['max_difference_mm']) or int(r['min_difference_mm'])],[r for r in a if r['changes_threshold_result']=='1']):
 print('derived',len(m),len({(r['station'],r['lst_date']) for r in m}),len({r['station'] for r in m}),ct(m,'spacing_min','piece'))
a=rows('sentinel_months'); b=[r for r in a if r['full']=='1'];print('controls',ct([r for r in b if r['crossing']=='0'],'max_error','min_error'));print('Jan26',ct([r for r in b if r['year']=='2026' and r['crossing']=='1'],'max_pc','min_pc'))
a=rows('signature_inventory');print('screen inventory',{k:t(a,k) for k in ('available','calendar_days','partial','early','late')})
for flag in ('0','1'):
 b=[r for r in a if r['crossing']==flag];print(flag,{k:t(b,k) for k in ('available','calendar_days','partial','early','late')})
a=rows('certificate_coverage')
for s in ('6','60'):
 b=[r for r in a if r['step']==s];print(s, {k:t(b,k) for k in ('days','bounds_decide','max_only','added_by_minimum','lost_due_to_pair_gate','any_decision','bounds_wrong','max_wrong','bounds_unverified','max_unverified')})
a=rows('reviews/windows/timing_days.csv')
for era in ('all','historical'):
 for off in [None]+sorted({r['offset'] for r in a},key=int):
    w=[r for r in a if (not off or r['offset']==off) and (era=='all' or r['group']!='2025')]
    h=collections.Counter(x for r in w for x in map(int,r['values'].split()))
    print('phase',era,off,len(w),max((h[d],d) for d in range(-120,120) if d),'number of compatible shifts',sum(n==len(w) for n in h.values()))
for y in [2000,2005,2010,2015,2020,2025,2026]:
 z=[r for r in rows('new_year_signatures') if int(r['utc_year'])==y]
 print('new year',y,len(z),t(z,'available'),t(z,'early_signature'),t(z,'late_signature'))
a=rows('request_cost')
print('cost',ct(a,'decision','peak_rule','truth'))
display('body bytes [direct,paired]',(t(a,'direct_bytes'),t(a,'utc_bytes')+t([r for r in a if r['fallback']=='1'],'direct_bytes')),(14876821,9326380))
print('locked code',[(p,v==hashlib.sha256(Path('code',p).read_bytes()).hexdigest()) for p,v in json.loads(Path('results/model_lock.json').read_text())['script_hash'].items()])
a=rows('annual_counts')
display('paired GMT [days,six,hour,six_only,hour_only,stress20]',tuple(t(a,k) for k in ('days','six','hour','six_only','hour_only','robust_flip_20')),(478834,14277,11916,2361,0,445))
a=[r for r in rows('test_station_year') if r['holdout']=='True' and r['eligible']=='True']
display('heldout [station-years,stations,days,positive days]',(len(a),len({r['station'] for r in a}),t(a,'days'),t(a,'actual')),(151,39,54029,1378))
for q in rows('test_scores'):
 if q['fold']!='heldout' or q['subset']!='primary':continue
 k=q['method']; err=[float(r[k])-float(r['actual']) for r in a]
 assert abs(float(q['MAE'])-statistics.mean(map(abs,err)))<1e-8
 assert abs(float(q['RMSE'])-math.sqrt(statistics.mean(e*e for e in err)))<1e-8
 assert abs(float(q['bias'])-statistics.mean(err))<1e-8
 assert (t(a,k+'_fn'),t(a,k+'_fp'))==(int(q['FN']),int(q['FP']))
 print(k,'MAE',round(statistics.mean(map(abs,err)),6),'total',round(sum(float(r[k]) for r in a),3))
def partial(r):
 content=rawfile(r.get('source') or r['file']).decode('utf8')
 rec=[x for x in csv.reader(io.StringIO(content),skipinitialspace=True) if len(x)==8 and x[0].startswith(r['day']+' ') and x[1].strip() not in ('','-')]
 assert len(set(x[0] for x in rec))==len(rec)
 v=[x for x in rec if x[-1].strip()=='v']
 assert int(r.get('n') or r.get('nv'))==len(v)
 hits=[x for x in v if mm(x[1])>=int(r['threshold'])]
 if hits: print('positive witness',r['station'],r['day'],r['threshold'],hits[0])
 return len(rec),len(v),len(hits)
for label,rr in [('candidates',rows('candidate_checks')),('2025',[x for x in rows('boundary_6min') if x['group']=='LST_2025'])]:
 incomplete=[partial(r) for r in rr if r['full']=='0']
 print('insufficient verified grids',label,len(incomplete),'all slots present',sum(x[0]==240 for x in incomplete),'some preliminary',sum(x[0]!=x[1] for x in incomplete),'any verified hit',sum(bool(x[2]) for x in incomplete))

# Direct stress checks on the eight historical rows behind the two nonunique offsets.
timing=rows('reviews/windows/timing_days.csv')
assert {(r['station'],r['date']) for r in timing}<={(r['station'],r['day']) for r in rows('candidate_checks')}
for r in timing:
    if r['group']=='2025' or r['offset'] not in ('-11','-4'): continue
    tag=r['date'].replace('-','')
    fn='boundary/'+r['station']+'_'+tag+'.csv.gz'
    if not (RAW/fn).exists():fn='water/'+r['station']+'_'+tag[:6]+'.csv.gz'
    y=[x for x in csv.reader(io.StringIO(rawfile(fn).decode('utf8')),skipinitialspace=True) if x and x[0].startswith(r['date']+' ')]
    assert len(y)==240 and all(z[3:]==['0','0','0','0','v'] for z in y)
    x=[mm(z[1]) for z in y]
    h,l=int(r['high_mm']),int(r['low_mm'])
    cuts={((i-int(r['offset'])*10+120)%240)-120 for i in range(1,240) if any((max(z),min(z))==(h,l) for z in [x[:i],x[i:]])}
    assert cuts==set(map(int,r['values'].split()))
    print('historical raw cut test',r['station'],r['date'],len(cuts))
for name,n,when in [('1630000_20250401',1372,'10:00'),('8594900_20251031',2981,'02:18'),('1630000_20000101',1195,'16:24')]:
    sid,tag=name.split('_');d=dt.datetime.strptime(tag,'%Y%m%d').date().isoformat()
    fn='boundary/'+name+'.csv.gz'
    if not (RAW/fn).exists():fn='water/'+name[:-2]+'.csv.gz'
    y=[x for x in csv.reader(io.StringIO(rawfile(fn).decode('utf8')),skipinitialspace=True) if x and x[0].startswith(d+' ')]
    assert len(y)==240 and all(z[3:]==['0','0','0','0','v'] for z in y)
    x={z[0].split()[1]:mm(z[1]) for z in y}
    assert x[when]==n
    if when=='10:00':assert list(x.values()).count(n)==1 and x['09:54']==1392 and max(list(x.values())[100:])==n
    else:assert max(x.values())==n
    print('six-minute example',name,when,n)
for name,date in [('8518750','2025-01-31'),('8410140','2025-06-30')]:
    y=[x for x in csv.reader(io.StringIO(rawfile('hourly/'+name+'_2025.csv.gz').decode('utf8')),skipinitialspace=True) if x and x[0].startswith(date+' ')]
    assert len(y)==24
    x=[mm(z[1]) for z in y]
    r=next(r for r in rows('hourly_exceptions') if r['station']==name and r['date']==date)
    if name=='8518750':assert (max(x),min(x),min(x[-5:]),int(r['min']))==(2757,778,2024,2024)
    else: assert max(x)-int(r['max'])==4101
    print('hourly raw test',name,date,max(x),min(x),r['max'],r['min'])
a=rows('literature/noaa_audit/summary.csv')
display('DPAPI paired records [included,GMT mismatches,LST mismatches,eqFlag,ge_err]',tuple(t(a,k) for k in ('included','gmt_diff','lst_diff','eq_flag','ge_err')),(21729,0,7428,1,0))
# One date that changes only in the hourly audit, despite exact agreement on all shared slots.
v=collections.defaultdict(set)
for r in rows('changed_thresholds'):v[r['station'],r['lst_date']].add(r['spacing_min'])
display('changed LST station-days [both,6 only,60 only]',tuple(sum(w==k for w in v.values()) for k in ({'6','60'},{'6'},{'60'})),(26,12,1))
assert [k for k,z in v.items() if z=={'60'}]==[('8410140','2025-03-31')]
for path,n in [('boundary/8410140_20250331.csv.gz',8),('hourly/8410140_2025.csv.gz',5)]:
 a=[r for r in csv.reader(io.StringIO(rawfile(path).decode('utf8')),skipinitialspace=True) if len(r)==n and r[0].startswith('2025-03-31')]
 x=[mm(r[1]) for r in a]
 if n==8:
    assert all(r[3:]==['0','0','0','0','v'] for r in a) and len(x)==240 and x[-1]==max(x)==8244
    six=x
 else: assert all(r[3:]==['0','0'] for r in a) and len(x)==24 and x[0]==max(x)==8156 and max(x[19:])==7427 and x==six[::10]
 print('Eastport 2025-03-31',len(x),max(x),max(x[len(x)*19//24:]))
for token,suffix,expected in [('h','Hourly',7427),('6','6Min',8244)]:
 obj=json.loads(rawfile('daily/8410140_'+token+'.json.gz'))
 a=[r for p in obj['data'] for r in p.get('dailyMax'+suffix,[]) if r['date'+suffix]=='2025-03-31']
 assert len(a)==1 and a[0]['pcComplete'+suffix]==20 and mm(a[0]['value'+suffix])==expected
print('All assertions passed.')
