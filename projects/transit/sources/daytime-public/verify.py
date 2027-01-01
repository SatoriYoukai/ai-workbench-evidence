"""Offline cross-check of displayed ClickHouse example dataset summary and
the cached MBTA daily LAMP data. It sends no queries and reads no coordinates.
Data provided by Massachusetts Department of Transportation (MassDOT), via MBTA.
"""
import csv,datetime as dt,hashlib,json
from zoneinfo import ZoneInfo
from pathlib import Path
import os
BASE=Path(__file__).resolve().parent
CACHE=Path(os.getenv('MBTA_TRANSIT_CACHE',BASE/'input'))
ROOT=BASE/'recomputed'
STOPS={'0':('70075','70077','70079'),'1':('70076','70074','70072')}
def rows(p):
    with p.open(encoding='utf-8-sig',newline='') as f:return list(csv.DictReader(f))
def write(p,records):
    if not records:return
    with p.open('w',encoding='utf8',newline='') as f:
        w=csv.DictWriter(f,list(records[0]));w.writeheader();w.writerows(records)
def fmt(t):
    return dt.datetime.fromtimestamp(t,ET).isoformat(timespec='seconds') if t else ''
from collections import Counter,defaultdict
import pyarrow.parquet as pq
ET=ZoneInfo('America/New_York')
def daily(date):
    d=dt.date.fromisoformat(date)
    start,end=(int(dt.datetime.combine(d,dt.time(h),tzinfo=ET).timestamp()) for h in (6,22))
    file=CACHE/(date+'-subway-on-time-performance-v1.parquet')
    p=pq.ParquetFile(file)
    rows_by_trip=defaultdict(dict)
    for batch in p.iter_batches(batch_size=4096,use_threads=False,columns=['trip_id','vehicle_id','route_id',
            'direction_id','service_date','stop_id','stop_sequence','move_timestamp','stop_timestamp']):
        data=batch.to_pydict()
        for i,route in enumerate(data['route_id']):
            if route!='Red':continue
            sid=data['stop_id'][i];dr=str(int(data['direction_id'][i]))
            if sid not in STOPS[dr]:continue
            assert int(data['service_date'][i])==int(date.replace('-',''))
            trip=(dr,data['trip_id'][i],data['vehicle_id'][i])
            assert sid not in rows_by_trip[trip]
            rows_by_trip[trip][sid]=tuple(data[name][i] for name in ['stop_timestamp','move_timestamp','stop_sequence'])
    return start,end,rows_by_trip,hashlib.sha256(file.read_bytes()).hexdigest()
def single():
    start,end,events,sha=daily('2026-12-30')
    archive=rows(BASE/'daytime-red.csv');result=[]
    assert len(archive)==len({(x['stop_id'],x['current_status']) for x in archive})==12
    for dr,stations in STOPS.items():
        for sid in stations:
            stream=[r[sid] for key,r in events.items() if sid in r and key[0]==dr]
            stops=sorted(a for a,b,s in stream if start<=(a or 0)<end)
            moves=sorted(b for a,b,s in stream if start<=(b or 0)<end)
            selected={a['current_status']:a for a in archive if a['direction_id']==dr and a['stop_id']==sid}
            st=selected['STOPPED_AT']
            for x in selected.values():
                assert int(x['n'])>=int(x['runs'])>0 and start<=int(x['first_t'])<=int(x['last_t'])<end
            assert int(st['first_t'])==stops[0] and int(st['last_t'])==stops[-1]
            result.append(dict(direction=dr,stop_id=sid,public_pb_stopped_reports=int(st['n']),
                public_pb_stop_trip_vehicles=int(st['runs']),
                public_pb_incoming_reports=int(selected.get('INCOMING_AT',{}).get('n',0)),
                public_pb_in_transit_reports=int(selected.get('IN_TRANSIT_TO',{}).get('n',0)),
                lamp_nonnull_stop_rows=len(stops),lamp_nonnull_move_rows=len(moves),
                same_first_stop=fmt(stops[0]),same_last_stop=fmt(stops[-1]),daily_sha256=sha))
    write(ROOT/'daytime-red-vs-lamp.csv',result)
    return result

import math
def quantile(v,p):
    data=sorted(v)
    if not data:return None
    x=(len(data)-1)*p
    i=int(x)
    return round(data[i]+(x-i)*(data[math.ceil(x)]-data[i]),3)

def stat(values,prefix):
    vals=list(values)
    return {prefix+'_'+k:quantile(vals,p) for k,p in [('min',0),('p50',.5),('p90',.9),('p95',.95),('max',1)]}


EXPECTED='66f4756e661c065fdbf4fd2a87495664ef2ac1151fc516f2bc71d3c190776214'
DAYS=['2026-12-02','2026-12-16','2026-12-30']
def times(value):
    return [] if not value else sorted(int(t) for t in value.split('|'))
def eligible(a,b,c):
    return bool(a and b and c and 0<b-a<=600 and 0<c-b<=600)
def paired_summary(data):
    q=[e for e in data if e['both_complete']]
    out=dict(export_keys=sum(x['in_export'] for x in data),lamp_in_window_keys=sum(x['in_lamp_window'] for x in data),
        export_middle_stopped=sum(x['b'] is not None for x in data),
        export_middle_move=sum(bool(x['mid_moves']) for x in data),
        pb_complete=sum(x['pb_complete'] for x in data),lamp_complete=sum(x['lamp_complete'] for x in data),
        shared_complete=len(q),only_pb_complete=sum(x['pb_complete'] and not x['lamp_complete'] for x in data),
        only_lamp_complete=sum(x['lamp_complete'] and not x['pb_complete'] for x in data),
        shared_nonrev_prefix=sum(x['tid'].startswith('NONREV-') for x in q),
        all_stop_times_equal=sum(x['all_times_equal'] for x in q),
        lamp_seq_tens=sum(x['lamp_seq_tens'] for x in q))
    for ch in 'abc':
        out[ch+'_exact']=sum(x[ch]==x['lamp_'+ch] for x in q)
    for key in ['mid','last']:
        for label in ['pb_any','pb_between','lamp_any','lamp_between','both_absent','exact_any','after_or_equal','pb_outside']:
            out[key+'_'+label]=sum(x[key+'_'+label] for x in q)
        out.update(stat([x[key+'_first_minus_lamp_s'] for x in q if x[key+'_first_minus_lamp_s'] is not None],
                        key+'_first_minus_lamp_s'))
    return out
def analysis():
    csvfile=BASE/'input'/'daytime-red-grouped.csv'
    if hashlib.sha256(csvfile.read_bytes()).hexdigest()!=EXPECTED:print('Export bytes changed. Checking the grouped values against the recorded summary.')
    export=rows(csvfile);assert len(export)==1138
    assert {r['d'] for r in export}==set(DAYS)
    assert all(r['dr'] in STOPS and r['tid'] and r['vid'] for r in export)
    overview={(r['d'],r['dr']):r for r in rows(BASE/'daytime-red-triples-summary.csv')}
    evidence=[];summary=[];annotation=[];exceptions=[]
    for date in DAYS:
        start,end,day,sha=daily(date)
        for dr,sids in STOPS.items():
            subset=[r for r in export if r['d']==date and r['dr']==dr]
            pub={(dr,r['tid'],r['vid']):r for r in subset}
            assert len(pub)==len(subset)
            valid_lamp={k:r for k,r in day.items() if k[0]==dr and
                any(start<=(v or 0)<end for s in r.values() for v in s[:2])}
            group=[]
            for k in sorted(pub.keys()|valid_lamp.keys()):
                x=pub.get(k,{});l=day.get(k,{})
                a,b,c=[int(x.get(ch,0)) or None for ch in 'abc']
                la,lb,lc=[l.get(s,(None,None,None))[0] for s in sids]
                seq=[l.get(s,(None,None,None))[2] for s in sids]
                p_ok=eligible(a,b,c)
                l_ok=bool(eligible(la,lb,lc) and start<=la and lc<end)
                both=p_ok and l_ok
                assert all(start<=v<end for v in (a,b,c) if v is not None)
                xline=dict(d=date,dr=dr,tid=k[1],vid=k[2],in_export=int(k in pub),in_lamp_window=int(k in valid_lamp),
                    a=a,b=b,c=c,lamp_a=la,lamp_b=lb,lamp_c=lc,
                    lamp_seq='|'.join(str(z) if z is not None else '' for z in seq),
                    pb_complete=int(p_ok),lamp_complete=int(l_ok),both_complete=int(both),
                    all_times_equal=int(both and (a,b,c)==(la,lb,lc)),
                    lamp_seq_tens=int(l_ok and seq[1]==seq[0]+10 and seq[2]==seq[1]+10))
                for j,(key,p1,p2,l1,l2) in enumerate([('mid',a,b,la,lb),('last',b,c,lb,lc)],start=1):
                    seen=times(x.get(key+'_moves',''))
                    assert all(start<=v<end for v in seen)
                    stamp=l.get(sids[j],(None,None,None))[1]
                    pv=[t for t in seen if p1 and p2 and p1<=t<=p2]
                    delta=min(seen)-stamp if stamp and seen else None
                    f=key+'_'
                    xline.update({f+'moves':'|'.join(map(str,seen)),f+'lamp_move':stamp,
                        f+'pb_any':int(bool(seen)),f+'pb_between':int(bool(pv)),
                        f+'lamp_any':int(bool(stamp)),f+'lamp_between':int(bool(l1 and l2 and stamp and l1<=stamp<=l2)),
                        f+'both_absent':int(not seen and not stamp),
                        f+'exact_any':int(bool(stamp and stamp in seen)),
                        f+'after_or_equal':int(delta is not None and delta>=0),
                        f+'pb_outside':int(bool(p1 and p2 and len(pv)<len(seen))),
                        f+'first_minus_lamp_s':delta})
                group.append(xline)
                if p_ok!=l_ok or (both and not xline['all_times_equal']):exceptions.append(xline)
            evidence.extend(group)
            paired=paired_summary(group)
            summary.append(dict(d=date,dr=dr,**paired))
            ok=[x for x in group if x['pb_complete']]
            first=min(ok,key=lambda x:(x['a'],x['tid']))
            check=dict(d=date,dr=dr,any_status=len(pub),mid_stop=sum(x['b'] is not None for x in group),
                mid_move=sum(x['mid_pb_any'] for x in group),triples=len(ok),
                first_move=sum(x['mid_pb_between'] for x in ok),second_move=sum(x['last_pb_between'] for x in ok),
                earliest='/'.join(str(first[col]) for col in ['tid','vid','a','b','c']))
            assert {k:str(v) for k,v in check.items() if k!='earliest'}==overview[date,dr]
            annotation.append(dict(**check,display_reproduced=1,lamp_sha256=sha))
    for dr in STOPS:
        summary.append(dict(d='three_days',dr=dr,**paired_summary([r for r in evidence if r['dr']==dr])))
    assert len(overview)==6 and len(annotation)==6
    for key,data in [('daytime-red-paired',evidence),('daytime-red-paired-summary',summary),
        ('daytime-red-paired-exceptions',exceptions),('daytime-red-aggregate-recheck',annotation)]:
        write(ROOT/(key+'.csv'),data)
    return summary

if __name__=='__main__':
    if not __debug__:raise SystemExit('Use Python without -O. Checks require assertions.')
    ROOT.mkdir(exist_ok=True)
    single()
    analysis()
    for file in ['daytime-red-vs-lamp.csv','daytime-red-paired-summary.csv']:
        if rows(ROOT/file)!=rows(BASE/file):raise ValueError('Data or aggregate changed: '+file)
    print('Checked 12 source status rows, six grouped totals, six local LAMP station summaries and the matched-run summary.')
