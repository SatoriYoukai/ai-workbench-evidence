"""Blue line station, clock, stop sequence and coverage audit. Caches only.
Data provided by Massachusetts Department of Transportation (MassDOT), via MBTA.
"""
from blue_three_days import *
from park_arcgis_compare import secs
from compare_tableau_half import csvin,csvout,val
from collections import Counter,defaultdict
from itertools import groupby
import duckdb
ALLDAYS=[f'2026-09-{n}' for n in range(14,21)]
def clock(d,t):
    if isinstance(t,str):t=sum(int(n)*factor for n,factor in zip(t.split(':'),(3600,60,1)))
    return (dt.datetime.fromisoformat(d)+dt.timedelta(seconds=t)).isoformat(timespec='seconds') if t is not None else ''
def timetable(c):
    for n in ('trips','calendar','calendar_dates','stop_times'):
        c.read_parquet(str(CACHE/'gtfs'/(n+'.parquet'))).create_view(n+'_src')
    c.execute("create table days(d int,dow int)")
    c.executemany("insert into days values (?,?)",[(int(day.replace('-','')),dt.date.fromisoformat(day).isoweekday()) for day in ALLDAYS])
    c.execute("""create temp table blue_trips as select trip_id,service_id,direction_id,gtfs_active_date,gtfs_end_date
              from trips_src where route_id='Blue' and gtfs_active_date<=20260920 and gtfs_end_date>=20260914""")
    c.execute("""create temp table blue_svc as with base as (
      select distinct d,service_id from days join calendar_src on d between gtfs_active_date and gtfs_end_date and d between start_date and end_date
      where case dow when 1 then monday when 2 then tuesday when 3 then wednesday when 4 then thursday when 5 then friday when 6 then saturday else sunday end=1
      and service_id in (select service_id from blue_trips)),
      changes as (select distinct d, service_id,exception_type from days join calendar_dates_src on d=date and d between gtfs_active_date and gtfs_end_date)
      select * from base anti join (select d,service_id from changes where exception_type=2) using(d,service_id)
      union select d,service_id from changes where exception_type=1""")
    c.execute("""create temp table blue_calls as select trip_id,stop_id,stop_sequence,pickup_type,drop_off_type,
        arrival_time,departure_time,gtfs_active_date,gtfs_end_date from stop_times_src
        where stop_id in ('70049','70050','70047','70048','70051','70052')
        and gtfs_active_date<=20260920 and gtfs_end_date>=20260914""")
    sched=defaultdict(dict)
    for d,trip,sid,seq,pick,drop,arr,dep in c.execute("""select distinct x.d,t.trip_id,s.stop_id,s.stop_sequence,s.pickup_type,s.drop_off_type,
        s.arrival_time,s.departure_time from blue_trips t join blue_svc x on x.service_id=t.service_id and
        x.d between t.gtfs_active_date and t.gtfs_end_date join blue_calls s on s.trip_id=t.trip_id and
        x.d between s.gtfs_active_date and s.gtfs_end_date order by 1,3,2""").fetchall():
        day=dt.datetime.strptime(str(d),'%Y%m%d').date().isoformat()
        assert (day,sid,trip) not in sched
        sched[day,sid,trip]=dict(seq=seq,pickup=pick,dropoff=drop,arr=arr,dep=dep)
    summary=[]
    for day in ALLDAYS:
        for sid in ('70049','70050','70047','70048','70051','70052'):
            q=[r for (d,s,t),r in sched.items() if d==day and s==sid]
            summary.append(dict(service_date=day,stop_id=sid,scheduled_rows=len(q),
                pickup_0=sum(x['pickup']==0 for x in q),dropoff_0=sum(x['dropoff']==0 for x in q),
                both_allowed=sum(x['pickup']==0 and x['dropoff']==0 for x in q),
                first_clock=clock(day,min((x['arr'] for x in q if x['arr'] is not None),default=None)),
                last_clock=clock(day,max((x['arr'] for x in q if x['arr'] is not None),default=None))))
    csvout(ROOT/'blue-gtfs-planned.csv',summary)
    return sched
def main():
    c=duckdb.connect(config={'threads':1,'memory_limit':'96MB','preserve_insertion_order':False})
    c.execute("set temp_directory='"+str(OUT/'blue-duck-temp').replace(chr(92),'/')+"'")
    sched=timetable(c)
    source=json.loads((ROOT/'blue-tableau-source.json').read_text(encoding='utf8'))
    tfile=OUT/source['projection']
    assert hashlib.sha256(tfile.read_bytes()).hexdigest()==source['sha256']
    tab={};daily={};hashes={}
    for r in csvin(tfile):
        key=r['service_date'],r['stop_id'],r['trip_id']
        assert key not in tab
        tab[key]=r
    for day in ALLDAYS:
        base=dt.datetime.fromisoformat(day)
        f=CACHE/(day+'-subway-on-time-performance-v1.parquet')
        hashes[day]=hashlib.sha256(f.read_bytes()).hexdigest()
        sql="""select direction_id,trip_id,stop_id,vehicle_id,stop_sequence,move_timestamp,stop_timestamp,dwell_time_seconds,travel_time_seconds
            from read_parquet(?) where route_id='Blue' and service_date=?"""
        for dr,trip,sid,veh,seq,mv,st,dwell,travel in c.execute(sql,[str(f),int(day.replace('-',''))]).fetchall():
            if sid not in STOPS[str(int(dr))]:continue
            key=(day,sid,trip)
            assert key not in daily
            daily[key]=dict(day=day,dr=int(dr),sid=sid,trip=trip,vehicle=veh,seq=seq,move=secs(mv,base),
                stop=secs(st,base),dwell=dwell,travel=travel)
    c.close()
    (ROOT/'blue-daily-fingerprints.json').write_text(json.dumps(hashes,indent=2),encoding='utf8')
    broad=[];focused=[];runs=[];examples=[];supp=[]
    for day in ALLDAYS:
        for dr,stations in STOPS.items():
            for sid in stations:
                dd=[x for k,x in daily.items() if k[:2]==(day,sid)]
                tt=[x for k,x in tab.items() if k[:2]==(day,sid)]
                both=[(x,tab[day,sid,x['trip']]) for x in dd if (day,sid,x['trip']) in tab]
                exact=[x for x,r in both if r['is_revenue']=='True' and x['vehicle']==r['vehicle_id']
                    and x['seq']==val(r['stop_sequence']) and x['move']==val(r['previous_stop_departure_sec'])
                    and x['stop']==val(r['stop_arrival_sec']) and x['dwell']==val(r['dwell_time_seconds'])]
                b=dict(service_date=day,direction=dr,stop_id=sid,day_rows=len(dd),
                    move=sum(x['move'] is not None for x in dd),arr=sum(x['stop'] is not None for x in dd),
                    dwell=sum(x['dwell'] is not None for x in dd),missing_move=sum(x['move'] is None for x in dd),
                    missing_arr=sum(x['stop'] is None for x in dd),tableau_sample=int(day in DAYS),
                    tableau_rows=len(tt) if day in DAYS else None,flag_true=sum(r['is_revenue']=='True' for r in tt) if day in DAYS else None,
                    flag_false=sum(r['is_revenue']=='False' for r in tt) if day in DAYS else None,day_overlap=len(both) if day in DAYS else None,
                    same_key_clock_flag=len(exact) if day in DAYS else None,
                    tableau_rev_dep=sum(r['is_revenue']=='True' and bool(r['stop_departure_sec']) for r in tt) if day in DAYS else None)
                broad.append(b)
                if sid not in ('70047','70049','70050'):continue
                fld,anchor=('move','stop') if sid=='70047' else ('stop','move')
                sort=[x for x in dd if x[anchor] is not None]
                sort.sort(key=lambda x:(x[anchor],x['trip']))
                off=0
                for missing,grp in groupby(sort,key=lambda x:x[fld] is None):
                    items=list(grp);a=items[0];z=items[-1]
                    if missing:
                        pre=sort[off-1] if off>0 else None
                        post=sort[off+len(items)] if off+len(items)<len(sort) else None
                        scheduled=[sched[day,sid,x['trip']] for x in items if (day,sid,x['trip']) in sched]
                        runs.append(dict(day=day,sid=sid,missing=fld,ordered_by=anchor,n=len(items),
                            first_clock=clock(day,a[anchor]),last_clock=clock(day,z[anchor]),
                            previous_clock=clock(day,pre[anchor]) if pre else None,next_clock=clock(day,post[anchor]) if post else None,
                            first_trip=a['trip'],last_trip=z['trip'],matched_schedule=len(scheduled),
                            matched_pick_drop_allowed=sum(r['pickup']==r['dropoff']==0 for r in scheduled)))
                        for r in [pre,a,z,post]:
                            if r:examples.append(r)
                    off+=len(items)
            wood='70049' if dr=='0' else '70050'
            prev='70051' if dr=='0' else '70048'
            nxt='70047' if dr=='0' else '70052'
            ww=[x for k,x in daily.items() if k[:2]==(day,wood)]
            cases=[]
            for w in ww:
                trip=w['trip'];p=daily.get((day,prev,trip));n=daily.get((day,nxt,trip))
                wt=tab.get((day,wood,trip));nt=tab.get((day,nxt,trip))
                alt=[r for (d,s,t),r in tab.items() if d==day and t==trip and r['previous_stop_id']==wood]
                dep=val(wt['stop_departure_sec']) if wt else None
                planned=sched.get((day,wood,trip))
                if len(alt)>1:raise ValueError('multiple next links')
                cases.append(dict(day=day,direction=dr,trip=trip,w_id=wood,
                    w_move=w['move'],w_arr=w['stop'],w_dep=dep,w_dwell=w['dwell'],w_flag=wt['is_revenue'] if wt else None,
                    p_id=prev,p_arr=p['stop'] if p else None,n_id=nxt,n_row=int(n is not None),
                    n_move=n['move'] if n else None,n_arr=n['stop'] if n else None,
                    n_link=int(bool(nt and nt['previous_stop_id']==wood)) if wt else None,
                    actual_next_id=alt[0]['stop_id'] if alt else None,
                    actual_next_move=val(alt[0]['previous_stop_departure_sec']) if alt else None,
                    matched_trip_schedule=int(bool(planned)),
                    schedule_pickdrop=int(planned['pickup']==planned['dropoff']==0) if planned else None,
                    same_vehicle_seq=int(bool(p and n and p['vehicle']==w['vehicle']==n['vehicle'] and p['seq']<w['seq']<n['seq'])),
                    ordered_600=int(bool(w['stop'] and n and n['stop'] and 1<=n['stop']-w['stop']<=600))))
            supp.extend(cases)
            for name,rr in [('all',cases),('no_wood_arrival',[x for x in cases if x['w_arr'] is None]),
                             ('no_next_move_in_pair',[x for x in cases if x['n_row'] and x['n_move'] is None]),
                             ('no_next_row',[x for x in cases if not x['n_row']])]:
                if not rr:continue
                paired=[x for x in rr if x['n_row']]
                focused.append(dict(service_date=day,wood_id=wood,cohort=name,trips=len(rr),
                    wood_move=sum(x['w_move'] is not None for x in rr),wood_arr=sum(x['w_arr'] is not None for x in rr),
                    prev_arr=sum(x['p_arr'] is not None for x in rr),next_arr=sum(x['n_arr'] is not None for x in rr),
                    next_rows=len(paired),next_move=sum(x['n_move'] is not None for x in paired),
                    same_vehicle_increasing_seq=sum(x['same_vehicle_seq'] for x in rr),
                    ordered_600=sum(x['ordered_600'] for x in rr),ordered_600_missing_move=sum(x['ordered_600'] and x['n_move'] is None for x in rr),
                    wood_dep_timed=sum(x['w_dep'] is not None for x in rr) if day in DAYS else None,
                    pair_equal=sum(x['w_dep']==x['n_move'] for x in paired) if day in DAYS else None,
                    linked=sum(bool(x['n_link']) for x in paired) if day in DAYS else None,
                    stops_after_skip=sum(not x['n_row'] and x['w_dep'] is not None and x['actual_next_move']==x['w_dep'] for x in rr) if day in DAYS else None,
                    schedule_trip_match=sum(x['matched_trip_schedule'] for x in rr),schedule_allowed=sum(bool(x['schedule_pickdrop']) for x in rr)))
    csvout(ROOT/'blue-station-coverage.csv',broad)
    csvout(ROOT/'blue-key-comparison.csv',focused)
    csvout(ROOT/'blue-clock-runs.csv',runs)
    csvout(OUT/'blue-wood-cases.csv',supp)
    csvout(ROOT/'blue-wood-evidence.csv',[r for r in supp if r['day']=='2026-09-18' or
        r['w_id']=='70050' and r['w_arr'] is None])
    chosen={(x['day'],x['sid'],x['trip']):x for x in examples}
    csvout(ROOT/'blue-clock-examples.csv',list(chosen.values()))
    case_trips={(d,t) for d,s,t in chosen if d in DAYS}
    filtered=[v for (d,s,t),v in tab.items() if ((d,t) in case_trips or (s=='70050' and v['is_revenue']=='False')) and s in ('70047','70049','70050','70048','70052','70045')]
    csvout(ROOT/'blue-tableau-examples.csv',sorted(filtered,key=lambda x:(x['service_date'],x['trip_id'],x['stop_sequence'])))
    print('Daily keys',len(daily),'Tableau keys',len(tab),
            'same daily identities and clocks',sum(r['same_key_clock_flag'] or 0 for r in broad),
            'expected daily keys',sum(r['day_rows'] for r in broad if r['tableau_sample']))
    print('True',sum(r['flag_true'] or 0 for r in broad),'False',sum(r['flag_false'] or 0 for r in broad))
    print('Runs',[(r['day'],r['sid'],r['n'],r['first_clock'],r['last_clock']) for r in runs if r['n']>5])
if __name__=='__main__':main()
