"""Cross-check the three public releases of the same rail event system.

The cohort is every Park south 70075 row in the public Tableau extract,
2026-07-01..12-30 inclusive. Source overlap, presence, reported revenue status,
ARR/DEP and clock comparisons are kept separate. Never infer ridership.
Data provided by Massachusetts Department of Transportation (MassDOT), via MBTA.
"""
from collections import Counter,defaultdict
from pathlib import Path
import csv,json,hashlib,datetime as dt
import duckdb
from park_arcgis_compare import read_lamp,secs
from read_tableau_half import OUT,ROOT,FOLDER,BEGIN,END

def csvin(file):
    with file.open(encoding='utf8',newline='') as stream:yield from csv.DictReader(stream)
def csvout(file,data):
    with file.open('w',encoding='utf8',newline='') as stream:
        if not data:return
        w=csv.DictWriter(stream,list(data[0]));w.writeheader();w.writerows(data)
def val(x):return None if x in ('',None,'NA') else int(x)
def parse_arc():
    arc=defaultdict(dict)
    for row in csvin(OUT/'park-crosscheck-all.csv'):
        if row['date']<str(BEGIN):continue
        assert row['arc_arr_rows']=='1' and row['arc_dep_rows'] in ('0','1')
        arc[row['date']][row['trip']]=(val(row['arc_arr_sec']),int(row['arc_dep_rows']),val(row['arc_dep_sec']))
    return arc
def clock_phase(date,arr):
    if date!='2026-08-13':return 'pre' if date<'2026-08-13' else 'post'
    if arr==None:return 'unknown'
    return 'post' if arr>=47009 else 'pre'
def groupkeys(x):
    date=x['date'];phase=x['phase'];arc=x['arc_month'];revenue=x['revenue'];prefix=x['prefix']
    yield 'all','all'
    yield 'date',date
    yield 'month',date[:7]
    yield 'phase',phase
    yield 'month_phase',date[:7]+'_'+phase
    yield 'flag',revenue
    yield 'prefix',prefix
    yield 'flag_prefix',revenue+'_'+prefix
    yield 'flag_phase',revenue+'_'+phase
    yield 'prefix_phase',prefix+'_'+phase
    yield 'flag_prefix_phase',revenue+'_'+prefix+'_'+phase
    yield 'dayfile',x['dayfile']
    if arc:
        yield 'arc','all'
        yield 'arc_phase',phase
        yield 'arc_flag_phase',revenue+'_'+phase
        yield 'arc_dayfile',x['dayfile']
        yield 'arc_flag_dayfile',revenue+'_'+x['dayfile']
    if x['arr'] is not None and 21600<=x['arr']<79200:
        yield 'park_window',phase
        yield 'park_window_flag',revenue+'_'+phase
        yield 'park_window_prefix_flag',prefix+'_'+revenue+'_'+phase
def counts(x):
    arc=x['arc_key'];dep=x['dep'] is not None
    day=x['day_key'];dtx=x['dtx_row'];triple=x['timed_triplet'];prefix=x['prefix']=='NONREV'
    return Counter(dict(park_rows=1,flag_true=int(x['revenue']=='True'),flag_false=int(x['revenue']=='False'),
        prefix_nonrev=int(prefix),prefix_true=int(prefix and x['revenue']=='True'),prefix_false=int(prefix and x['revenue']=='False'),
        other_false=int(not prefix and x['revenue']=='False'),arr_timed=int(x['arr'] is not None),dep_timed=int(dep),
        dep_na=int(not dep),dep_le_arr=int(dep and x['arr'] is not None and x['dep']<=x['arr']),
        dtx_rows=dtx,dtx_arr_timed=int(x['dtx_arr'] is not None),dtx_prev_park=x['dtx_prev_park'],
        pair_dtx_move_timed=int(dtx and x['dtx_move'] is not None),
        pair_dep_timed=int(dtx and dep),pair_dep_na=int(dtx and not dep),
        pair_dep_same_nullsafe=int(dtx and x['dtx_move']==x['dep']),
        pair_vehicle_same=int(dtx and x['dtx_vehicle_same']==1),
        timed_triplet=triple,triplet_dep_na=int(triple and not dep),triplet_dep_timed=int(triple and dep),
        dep_timed_without_dtx=int(dep and not dtx),
        same_next_move_if_timed=int(dep and x['next_move']==x['dep']),
        next_visible=int(bool(x['next_stop'])),next_ambiguous=int(x['n_followers']>1),
        park_dwell_timed=int(x['dwell'] is not None),park_dwell_present_dep_na=int(x['dwell'] is not None and not dep),
        park_dwell_blank_dep_timed=int(x['dwell'] is None and dep),
        arc_keys=arc,arc_dep_rows=x['arc_dep_row'] or 0,
        arc_dep_timed=int(arc and x['arc_dep'] is not None),
        arc_arr_same_nullsafe=int(arc and x['arc_arr']==x['arr']),
        arc_dep_same_nullsafe=int(x['arc_dep_row']==1 and x['arc_dep']==x['dep']),
        arc_missing_dep_timed_tableau=int(arc and not x['arc_dep_row'] and dep),
        day_keys=day,day_arr_same_nullsafe=int(day and x['day_arr']==x['arr']),
        day_pairs=x['day_pair'],day_dep_same_nullsafe=int(x['day_pair'] and x['day_dtx_move']==x['dep']),
        day_key_false=int(day and x['revenue']=='False'),
        only_tableau_nonempty_day=int(x['dayfile']=='has_red_south' and not day),
        only_tableau_nonempty_day_true=int(x['dayfile']=='has_red_south' and not day and x['revenue']=='True')))
def main():
    docs=json.loads((ROOT/'tableau-h2-receipt.json').read_text(encoding='utf8'))
    coverage=defaultdict(list)
    for rec in docs['projections']:
        f=FOLDER/rec['projection']
        assert hashlib.sha256(f.read_bytes()).hexdigest()==rec['projection_sha256']
        for day in rec['days']:coverage[day].append(f)
    arc=parse_arc();groups=defaultdict(Counter);days=defaultdict(set)
    select_examples={('2026-08-13','76734386'),('2026-08-13','76734694'),('2026-08-28','76755255'),
        ('2026-09-09','ADDED-1584922777'),('2026-09-17','77871098'),('2026-10-23','77885752'),
        ('2026-12-30','NONREV-1580854682')}
    examples=[];false_added=False;leftovers=[];hashes={}
    con=duckdb.connect(config={'threads':1,'memory_limit':'64MB','preserve_insertion_order':False})
    with (OUT/'tableau-h2-park-cases.csv').open('w',encoding='utf8',newline='') as stream:
        w=None
        for delta in range((END-BEGIN).days+1):
            date=(BEGIN+dt.timedelta(days=delta)).isoformat()
            base=dt.datetime.fromisoformat(date)
            status,lamp,sha=read_lamp(con,date)
            hashes[date]=sha
            rt=defaultdict(dict)
            for f in coverage[date]:
                for r in csvin(f):
                    if r['service_date']!=date:continue
                    assert r['route_id']=='Red' and r['direction_id']=='0'
                    tid=r['trip_id'];sid=r['stop_id']
                    assert sid not in rt[tid],(date,tid,sid)
                    rt[tid][sid]=r
            park={tid for tid,stops in rt.items() if '70075' in stops}
            lamp_park={t for t,records in lamp.items() if any(s.sid=='70075' for s in records)}
            for name,other in [('arc',set(arc[date])),('daily',lamp_park)]:
                for t in sorted(other-park):leftovers.append(dict(date=date,trip=t,source=name))
            for trip in sorted(park):
                stops=rt[trip];p=stops['70075'];d=stops.get('70077',{});s=stops.get('70079',{})
                followers=[r for r in stops.values() if r['previous_stop_id']=='70075']
                n=followers[0] if len(followers)==1 else {}
                arr=val(p['stop_arrival_sec']);dep=val(p['stop_departure_sec'])
                dtx_arr=val(d.get('stop_arrival_sec'));ss_arr=val(s.get('stop_arrival_sec'))
                arc_key=trip in arc[date]
                aa,ar,ad=arc[date].get(trip,(None,None,None))
                daily=lamp.get(trip,[])
                dp=[x for x in daily if x.sid=='70075'];dd=[x for x in daily if x.sid=='70077']
                assert len(dp)<=1 and len(dd)<=1
                x=dict(date=date,trip=trip,phase=clock_phase(date,arr),revenue=p['is_revenue'],
                    prefix='NONREV' if trip.startswith('NONREV-') else 'other',
                    arr=arr,dep=dep,dwell=val(p['dwell_time_seconds']),dtx_row=int(bool(d)),
                    dtx_arr=dtx_arr,dtx_move=val(d.get('previous_stop_departure_sec')),
                    dtx_prev_park=int(d.get('previous_stop_id')=='70075'),
                    dtx_vehicle_same=int(p['vehicle_id']==d.get('vehicle_id')) if d else None,
                    south_arr=ss_arr,timed_triplet=int(None not in (arr,dtx_arr,ss_arr)),
                    n_followers=len(followers),next_stop=n.get('stop_id'),next_move=val(n.get('previous_stop_departure_sec')),
                    dayfile=status,day_key=int(bool(dp)),day_pair=int(bool(dp and dd)),
                    day_arr=secs(dp[0].arr,base) if dp else None,day_dtx_move=secs(dd[0].move,base) if dd else None,
                    arc_month=int(date<'2026-12-01'),arc_key=int(arc_key),arc_arr=aa,arc_dep_row=ar,arc_dep=ad)
                assert not arc_key or x['arc_month']
                if w is None:w=csv.DictWriter(stream,list(x));w.writeheader()
                w.writerow(x)
                c=counts(x)
                for key in groupkeys(x):
                    groups[key].update(c);days[key].add(date)
                if not false_added and p['is_revenue']=='False' and trip.startswith('NONREV-') and date=='2026-07-21':
                    select_examples.add((date,trip));false_added=True
                if (date,trip) in select_examples:
                    examples.extend(r for sid,r in sorted(stops.items()) if sid in ('70075','70077','70079') or r['previous_stop_id']=='70075')
    con.close()
    csvout(ROOT/'tableau-example-rows.csv',examples)
    prior=ROOT/'tableau-corridor-subset.json'
    if prior.exists():
        collected=[]
        for r in json.loads(prior.read_text(encoding='utf8'))['projections']:
            if '2026-12-30' not in r['days']:continue
            src=OUT/r['projection']
            if not src.exists():continue
            assert hashlib.sha256(src.read_bytes()).hexdigest()==r['projection_sha256']
            collected.extend(row for row in csvin(src) if row['route_id'].startswith('Green-') and
                row['stop_id'] in ('70152','70154','70156','70158','70200','71199','70201','70203'))
        if collected:csvout(ROOT/'tableau-green-examples.csv',collected)
    csvout(OUT/'tableau-h2-leftovers.csv',leftovers)
    summary=[dict(scope=k,key=v,n_days=len(days[k,v]),**counts_) for (k,v),counts_ in sorted(groups.items())]
    csvout(ROOT/'tableau-h2-summary.csv',summary)
    (OUT/'tableau-h2-lamp-hashes.json').write_text(json.dumps(hashes,indent=2),encoding='utf8')
    print(dict(groups['all','all']),flush=True)
    print('unmatched source Park keys',len(leftovers),Counter(x['source'] for x in leftovers))
    print('examples',len(examples))
if __name__=='__main__':main()
