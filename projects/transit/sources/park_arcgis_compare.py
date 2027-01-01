"""Audit Park St Red south ArcGIS ARR and DEP against same-source LAMP.

One day at a time. Never repair or overwrite missing timestamps. Retain all
trip keys (including single-source and ambiguous) and separate denominators.
Data provider: Massachusetts Department of Transportation (MassDOT), via MBTA.
"""
from pathlib import Path
from collections import defaultdict, Counter, namedtuple
import csv, datetime as dt, json, hashlib
from zoneinfo import ZoneInfo
import duckdb
from park_arcgis_stream import CACHE, OUT, ROOT
ET=ZoneInfo('America/New_York')
Row=namedtuple('Row','trip sid seq vehicle arr move dwell travel')
PARK='70075';DTX='70077';SOUTH='70079'
def wall(stamp):
    return None if stamp is None else dt.datetime.fromtimestamp(stamp,ET).replace(tzinfo=None)
def secs(stamp,base):
    return int((wall(stamp)-base).total_seconds()) if stamp is not None else None
def elapsed(stamp,base):
    return stamp-int(base.replace(tzinfo=ET).timestamp()) if stamp is not None else None
def stamptext(stamp):
    return wall(stamp).isoformat(timespec='seconds') if stamp is not None else ''
def arctime(rows,base):
    if len(rows)!=1:return None,None
    r=rows[0]
    val=None if r['event_time_sec'] in ('NA','') else int(r['event_time_sec'])
    time=None if r['event_time'] in ('NA','') else dt.datetime.fromisoformat(r['event_time'].rstrip('Z'))
    assert (time is None)==(val is None),r
    return val,int((time-base).total_seconds()) if time is not None else None
def read_lamp(con,date):
    file=CACHE/(date+'-subway-on-time-performance-v1.parquet')
    records=defaultdict(list)
    if not file.exists():return 'no_file',records,''
    n=con.execute("select count(*) from read_parquet(?)",[str(file)]).fetchone()[0]
    data=con.execute("""select trip_id,stop_id,stop_sequence,vehicle_id,stop_timestamp,move_timestamp,
        dwell_time_seconds,travel_time_seconds from read_parquet(?)
        where route_id='Red' and direction_id=false and service_date=?""",
        [str(file),int(date.replace('-',''))]).fetchall()
    for r in data:records[r[0]].append(Row(*r))
    return ('zero_rows' if n==0 else 'no_red_south' if not data else 'has_red_south'),records,hashlib.sha256(file.read_bytes()).hexdigest()
def label(p,d,t,s,first=False):
    if not p:return 'no_park'
    if not d:return 'no_dtx'
    if t!=d:return 'not_next_by_clock'
    if s!=d:return 'not_next_by_sequence'
    if d.seq is None or p.seq is None or d.seq-p.seq!=10:return 'irregular_seq'
    if p.vehicle!=d.vehicle:return 'different_vehicle'
    if p.arr is None:return 'park_arr_missing'
    if d.move is None:return 'no_dtx_move'
    if d.move<=p.arr:return 'move_le_park_arr'
    if first:return 'park_first_observed'
    if p.dwell is None:return 'dwell_blank_positive_move'
    if p.dwell!=d.move-p.arr:return 'dwell_differs'
    if d.arr is None:return 'dtx_arr_missing'
    if d.arr<=d.move:return 'dtx_arr_le_move'
    return 'ordinary_pair'
def day_rows(con,date,arc):
    base=dt.datetime.fromisoformat(date)
    file_status,lamp,sha=read_lamp(con,date)
    ok=file_status=='has_red_south'
    keys=set(arc)|{trip for trip,rows in lamp.items() if any(r.sid==PARK for r in rows)}
    for trip in sorted(keys):
        rows=lamp.get(trip,[])
        rp=[r for r in rows if r.sid==PARK];rd=[r for r in rows if r.sid==DTX]
        rs=[r for r in rows if r.sid==SOUTH]
        p=rp[0] if len(rp)==1 else None
        d=rd[0] if len(rd)==1 else None
        ss=rs[0] if len(rs)==1 else None
        def tm(r):return r.move if r.move is not None else r.arr if r.arr is not None else 10**13
        byclock=sorted(rows,key=lambda r:(tm(r),r.seq or 0))
        byseq=sorted(rows,key=lambda r:(r.seq if r.seq is not None else 10000,tm(r)))
        def nextrow(ordered):
            if not p:return None
            i=ordered.index(p)
            return ordered[i+1] if i+1<len(ordered) else None
        t,s=nextrow(byclock),nextrow(byseq)
        first=p is not None and p==byseq[0]
        arr,dep=arc.get(trip,([],[]))
        aa,aa_wall=arctime(arr,base);ad,ad_wall=arctime(dep,base)
        park=secs(p.arr,base) if p else None
        move=secs(d.move,base) if d else None
        tm_move=secs(t.move,base) if t else None
        seq_move=secs(s.move,base) if s else None
        lp=p is not None
        both=lp and d is not None
        regular=both and p.vehicle==d.vehicle and t==s==d and p.seq!=None and d.seq!=None and d.seq-p.seq==10
        unique_trip=bool(len(rp)<=1 and len(rd)<=1 and len(arr)<=1 and len(dep)<=1)
        why=label(p,d,t,s,first) if unique_trip else 'duplicate_key'
        if not ok:why='lamp_'+file_status
        elif not lp and not rp:why='only_arcgis'
        dotted=p is not None and p.arr is not None and date=='2026-08-13' and park>=47009
        phase='pre' if date<'2026-08-13' or date=='2026-08-13' and park is not None and park<47009 else 'post' if date>'2026-08-13' or dotted else 'boundary_unknown'
        x=dict(date=date,trip=trip,phase=phase,lamp_file=int(file_status!='no_file'),file_status=file_status,arc_arr_rows=len(arr),arc_dep_rows=len(dep),
            arc_arr_timed=sum(r['event_time_sec'] not in ('NA','') for r in arr),
            arc_dep_timed=sum(r['event_time_sec'] not in ('NA','') for r in dep),
            arc_arr_sec=aa,arc_dep_sec=ad,arc_arr_wall=aa_wall,arc_dep_wall=ad_wall,
            lamp_park_rows=len(rp),lamp_dtx_rows=len(rd),lamp_south_rows=len(rs),
            lamp_park_arr_sec=park,lamp_dtx_move_sec=move,
            lamp_dtx_arr_sec=secs(d.arr,base) if d else None,lamp_south_arr_sec=secs(ss.arr,base) if ss else None,
            lamp_park_dwell=p.dwell if p else None,lamp_dtx_travel=d.travel if d else None,
            park_first_observed=int(first),park_seq=p.seq if p else None,dtx_seq=d.seq if d else None,
            clock_next=t.sid if t else '',clock_next_move_sec=tm_move,seq_next=s.sid if s else '',seq_next_move_sec=seq_move,
            same_vehicle=int(p.vehicle==d.vehicle) if both else None,regular_pair=int(regular),reason=why,
            unique_key=int(unique_trip),arr_comparable=int(lp and len(arr)==1),
            arr_same_nullsafe=int(aa==park) if lp and len(arr)==1 else None,
            arr_wall_same_nullsafe=int(aa_wall==park) if lp and len(arr)==1 else None,
            arr_elapsed_same_nullsafe=int(aa==elapsed(p.arr,base)) if lp and len(arr)==1 else None,
            dep_comparable=int(both and len(dep)==1),
            dep_same_nullsafe=int(ad==move) if both and len(dep)==1 else None,
            dep_wall_same_nullsafe=int(ad_wall==move) if both and len(dep)==1 else None,
            dep_elapsed_same_nullsafe=int(ad==elapsed(d.move,base)) if both and len(dep)==1 else None,
            clock_comparable=int(lp and len(dep)==1 and t is not None),
            dep_clock_same_nullsafe=int(ad==tm_move) if lp and len(dep)==1 and t is not None else None,
            seq_comparable=int(lp and len(dep)==1 and s is not None),
            dep_seq_same_nullsafe=int(ad==seq_move) if lp and len(dep)==1 and s is not None else None,
            arc_dep_nonpositive_vs_arr=int(ad<=aa) if aa is not None and ad is not None else None,
            lamp_all_station_count=len(rows),lamp_station_sequence=' '.join(r.sid for r in byseq))
        yield x,sha
def counts(x):
    c=Counter({k:x[k] or 0 for k in ('arc_arr_rows','arc_dep_rows','arc_arr_timed','arc_dep_timed','lamp_park_rows',
        'arr_comparable','arr_same_nullsafe','arr_wall_same_nullsafe','arr_elapsed_same_nullsafe',
        'dep_comparable','dep_same_nullsafe','dep_wall_same_nullsafe','dep_elapsed_same_nullsafe','clock_comparable',
        'dep_clock_same_nullsafe','seq_comparable','dep_seq_same_nullsafe','arc_dep_nonpositive_vs_arr','regular_pair')})
    lp=x['lamp_park_rows']==1;dep=x['arc_dep_rows']==1;arr=x['arc_arr_rows']==1
    c.update(dict(union_keys=1,ambiguous_keys=1-x['unique_key'],arc_dep_na=x['arc_dep_rows']-x['arc_dep_timed'],
        arc_arr_na=x['arc_arr_rows']-x['arc_arr_timed'],arc_dep_timed_missing_lamp_file=int(dep and not x['lamp_file'] and x['arc_dep_timed']),
        arc_only_no_park=int(x['file_status']=='has_red_south' and not x['lamp_park_rows']),
        arc_arr_empty_day=int(x['file_status']=='zero_rows' and arr),arc_dep_empty_day=int(x['file_status']=='zero_rows' and dep),
        arc_arr_no_file=int(x['file_status']=='no_file' and arr),arc_dep_no_file=int(x['file_status']=='no_file' and dep),
        park_only_no_arr=int(lp and not x['arc_arr_rows']),
        park_only_no_dep=int(lp and not x['arc_dep_rows']),park_no_dtx=int(lp and not x['lamp_dtx_rows']),
        park_dtx_pair=int(lp and x['lamp_dtx_rows']==1),park_dwell_blank=int(lp and x['lamp_park_dwell'] is None),
        park_arr_timed=int(lp and x['lamp_park_arr_sec'] is not None),
        park_dtx_move_timed=int(lp and x['lamp_dtx_move_sec'] is not None),
        park_dtx_move_blank=int(lp and x['lamp_dtx_rows']==1 and x['lamp_dtx_move_sec'] is None),
        dep_clock_mismatch=int(x['dep_clock_same_nullsafe']==0),dep_seq_mismatch=int(x['dep_seq_same_nullsafe']==0),
        dep_dtx_both_blank=int(x['dep_comparable'] and x['lamp_dtx_move_sec'] is None and x['arc_dep_sec'] is None),
        dep_dtx_both_timed=int(x['dep_comparable'] and x['lamp_dtx_move_sec'] is not None and x['arc_dep_sec'] is not None),
        dep_dtx_timed_exact=int(x['dep_same_nullsafe']==1 and x['arc_dep_sec'] is not None),
        dep_dtx_one_blank=int(x['dep_comparable'] and ((x['lamp_dtx_move_sec'] is None)!=(x['arc_dep_sec'] is None))),
        dep_timed_without_dtx=int(lp and x['lamp_dtx_rows']==0 and x['arc_dep_sec'] is not None),
        dep_timed_park_dwell_blank=int(lp and x['lamp_park_dwell'] is None and x['arc_dep_sec'] is not None),
        dep_blank_park_dwell_timed=int(lp and dep and x['arc_dep_sec'] is None and x['lamp_park_dwell'] is not None),
        move_timed_park_dwell_blank=int(lp and x['lamp_park_dwell'] is None and x['lamp_dtx_move_sec'] is not None),
        move_blank_park_dwell_timed=int(lp and x['lamp_dtx_rows']==1 and x['lamp_dtx_move_sec'] is None and x['lamp_park_dwell'] is not None),
        counted_as_timed_if_na_nonempty=x['arc_dep_rows']-x['arc_dep_timed']))
    return c
def main():
    con=duckdb.connect(config={'threads':1,'memory_limit':'64MB','preserve_insertion_order':False})
    summary=defaultdict(Counter);hashes={};days=defaultdict(set);causes=Counter()
    path=OUT/'park-crosscheck-all.csv'
    with path.open('w',encoding='utf8',newline='') as f,(OUT/'park-crosscheck-exceptions.csv').open('w',encoding='utf8',newline='') as exc:
        w=ew=None
        for filename in sorted(OUT.glob('2026-??-ArcGIS-Park.csv')):
            if not filename.with_suffix('.json').exists():continue
            meta=json.loads(filename.with_suffix('.json').read_text(encoding='utf8'))
            assert hashlib.sha256(filename.read_bytes()).hexdigest()==meta['projection_sha256']
            month=filename.name[:7]
            arc=defaultdict(lambda:defaultdict(lambda:([],[])))
            with filename.open('r',encoding='utf8',newline='') as stream:
                for row in csv.DictReader(stream):
                    assert row['direction_id']=='0' and row['stop_id']=='70075' and row['service_date'][:7]==month
                    assert row['event_type'] in ('ARR','DEP')
                    arc[row['service_date']][row['trip_id']][int(row['event_type']=='DEP')].append(row)
            day=dt.date.fromisoformat(month+'-01')
            while day.isoformat().startswith(month):
                date=day.isoformat();day+=dt.timedelta(days=1)
                hashes[date]=None
                for x,sha in day_rows(con,date,arc[date]):
                    if w is None:
                        w=csv.DictWriter(f,list(x));w.writeheader()
                        ew=csv.DictWriter(exc,list(x));ew.writeheader()
                    w.writerow(x)
                    hashes[date]=sha
                    phase=x['phase']
                    if x['reason'] not in ('ordinary_pair','no_dtx_move') or x['dep_same_nullsafe']==0 or x['arr_same_nullsafe']==0 or x['arc_dep_rows']!=1 or (phase=='post' and x['arc_dep_timed']):ew.writerow(x)
                    c=counts(x)
                    groups=[('all','all'),('month',month),('day',date),('phase',phase),('phase_month',phase+'_'+month)]
                    groups.append(('file_status',x['file_status']))
                    if x['file_status']=='has_red_south':groups.append(('available',phase))
                    if x['regular_pair']:groups.append(('regular',phase))
                    if x['lamp_park_arr_sec'] is not None and 21600<=x['lamp_park_arr_sec']<79200:groups.append(('park_06_22',phase))
                    for key in groups:
                        summary[key].update(c);days[key].add(date)
                    causes[(phase,x['reason'],int(x['arc_dep_rows']>0),int(x['arc_dep_timed']>0),int(x['lamp_park_dwell'] is not None))]+=1
            print(month,summary['month',month]['arc_dep_rows'],summary['month',month]['arc_dep_timed'],flush=True)
    con.close()
    (OUT/'lamp-daily-checksums.json').write_text(json.dumps(hashes,indent=2),encoding='utf8')
    with (ROOT/'park-arcgis-aggregation.csv').open('w',encoding='utf8',newline='') as stream:
        w=csv.writer(stream);w.writerow(['scope','key','n_days',*summary['all','all'],'na_share_pct','row_over_timed_factor'])
        for key,c in sorted(summary.items()):
            den=c['arc_dep_rows'];timed=c['arc_dep_timed']
            w.writerow([*key,len(days[key]),*[c[k] for k in summary['all','all']],round(c['arc_dep_na']*100/den,5) if den else '',round(den/timed,5) if timed else ''])
    with (ROOT/'park-arcgis-exception-counts.csv').open('w',encoding='utf8',newline='') as stream:
        w=csv.writer(stream);w.writerow(['phase','reason','dep_row','dep_timed','dwell_timed','keys'])
        for key,count in sorted(causes.items()):w.writerow([*key,count])
if __name__=='__main__':main()
