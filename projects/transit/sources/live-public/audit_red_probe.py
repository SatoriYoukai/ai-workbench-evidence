"""Exploratory phase 2 Red status transitions. No schedule reconstruction.
Data provider: Massachusetts Department of Transportation (MassDOT), via MBTA.
"""
import argparse, hashlib, json
from pathlib import Path
from collections import Counter, defaultdict
from audit_vp import rows, write, fmt, stat, DAY, OUT, STATUSES

STOPS={'0':('70075','70077','70079'),'1':('70076','70074','70072')}
NAME={'0':'south','1':'north'}
def read_phase(root):
    folder=root/'phase2'
    pp=rows(folder/'vp_polls.csv')
    polls={int(p['poll']):p for p in pp if p['http_status']=='200' and not p['error']}
    assert polls and len(pp)==int(pp[-1]['poll'])
    start=float(polls[min(polls)]['parsed_s']);end=float(polls[max(polls)]['parsed_s'])
    book=defaultdict(lambda:defaultdict(list));reject=Counter()
    for r in rows(folder/'vp_events.csv'):
        if r['route_id']!='Red' or r['stop_id']=='70078':continue
        i=int(r['poll'])
        if i>len(pp):continue
        p=polls[i]
        assert p['received_s']==r['received_s'] and p['feed_s']==r['feed_s']
        if r['service_date']!=DAY:reject['service_date']+=1;continue
        if r['revenue']=='False':reject['non_revenue']+=1;continue
        if not r['trip_id'] or not r['vehicle_id'] or not r['stop_sequence'] or not r['timestamp']:
            reject['unknown_key']+=1;continue
        if r['status'] not in STATUSES or int(r['timestamp'])<=0:reject['status_time']+=1;continue
        dr,sid=r['direction_id'],r['stop_id']
        if sid not in STOPS.get(dr,()):reject['direction']+=1;continue
        o=dict(poll=i,stamp=int(r['timestamp']),status=r['status'],received=float(r['received_s']),
               parsed=float(p['parsed_s']),seq=int(r['stop_sequence']))
        book[dr,r['trip_id'],r['vehicle_id']][sid].append(o)
    return book,dict(start_s=start,end_s=end,start_boston=fmt(start),end_boston=fmt(end),
        phase2_polls=len(pp),phase2_successes=len(polls),phase2_ended=(folder/'vp_end.json').exists(),
        excluded=dict(reject),provider='Massachusetts Department of Transportation (MassDOT), via MBTA LAMP and GTFS Realtime')

def read_lamp(root):
    candidates=sorted(root.glob('archive_*.json'))
    if not candidates:return {},{}
    meta=json.loads(candidates[-1].read_text(encoding='utf8'))
    if not meta.get('red_file'):return {},meta
    p=root/meta['red_file']
    assert hashlib.sha256(p.read_bytes()).hexdigest()==meta['red_sha256']
    book={}
    for r in rows(p):
        dr=r['direction_id'];sid=r['stop_id']
        assert r['service_date']==DAY and r['route_id']=='Red' and sid in STOPS[dr]
        k=(dr,r['trip_id'],sid)
        assert k not in book
        book[k]=dict(move=int(r['move_timestamp']) if r['move_timestamp'] else None,
                     stop=int(r['stop_timestamp']) if r['stop_timestamp'] else None,
                     vehicle=r['vehicle_id'],seq=r['stop_sequence'])
    return book,meta

def arrival(obs):
    return [o for o in obs if o['status']=='STOPPED_AT']
def movement(obs):
    return [o for o in obs if o['status'] in ('INCOMING_AT','IN_TRANSIT_TO')]
def earliest(obs):
    return min((o['stamp'] for o in obs),default=None)
def ordered(series,stops,start,end):
    first=[arrival(series.get(s,[])) for s in stops]
    if not all(first):return False
    return (start<=earliest(first[0]) and earliest(first[-1])<=end and
        all(a[0]['poll']<b[0]['poll'] and earliest(a)<earliest(b) and a[0]['seq']<b[0]['seq']
            for a,b in zip(first,first[1:])))
def analyze(book,lamp,receipt):
    start,end=receipt['start_s'],receipt['end_s']
    progress=defaultdict(int)
    exact=defaultdict(int)
    for (dr,trip,sid),row in lamp.items():
        progress[sid]=max(progress[sid],row['move'] or 0)
        v=book.get((dr,trip,row['vehicle']),{}).get(sid,[])
        if row['stop'] and any(o['stamp']==row['stop'] for o in arrival(v)):
            exact[sid]=max(exact[sid],row['stop'])
            progress[sid]=max(progress[sid],row['stop'])
    trip_rows=[];station_rows=[];paired=[]
    for (dr,trip,vehicle),series in sorted(book.items()):
        stops=STOPS[dr]
        full=ordered(series,stops,start,end)
        xyz=[lamp.get((dr,trip,s)) for s in stops]
        lamp_complete=all(row and row['vehicle']==vehicle and row['stop'] for row in xyz)
        if lamp_complete:
            lamp_complete=start<=xyz[0]['stop']<xyz[1]['stop']<xyz[2]['stop']<=end
        common=dict(direction=NAME[dr],trip_id=trip,vehicle_id=vehicle,full_live=int(full),full_lamp=int(lamp_complete))
        trip_row=dict(**common)
        for i,sid in enumerate(stops):
            series_here=series.get(sid,[])
            st=arrival(series_here);mv=movement(series_here)
            a=earliest(st)
            row=xyz[i]
            match=row is not None and row['vehicle']==vehicle
            if row and not match:cmp='different_vehicle'
            elif row and row['stop'] and any(o['stamp']==row['stop'] for o in st):cmp='exact_stop'
            elif a is not None and not start<=a<=end:cmp='stop_outside_window'
            elif row and row['stop'] and st:cmp='other_stop_timestamp'
            elif not series_here:cmp='no_live_status'
            elif progress[sid]<earliest(series_here):cmp='archive_pending'
            elif not row:cmp='no_matching_row_yet'
            elif not st:cmp='no_live_stop'
            else:cmp='present_null_stop'
            bounded=[];prior_last=None;gap=None;between=None
            observed_pair=i>0 and ordered(series,stops[i-1:i+1],start,end)
            if observed_pair:
                prev=arrival(series[stops[i-1]])
                prior_last=max(o['poll'] for o in prev if o['poll']<st[0]['poll'])
                bounded=[o for o in mv if prev[0]['poll']<o['poll']<st[0]['poll']
                         and earliest(prev)<=o['stamp']<=a]
                gap=st[0]['poll']-prior_last;between=st[0]['parsed']-max(o['parsed'] for o in prev if o['poll']==prior_last)
            detail=dict(**common,station_order=i+1,stop_id=sid,observations=len(series_here),
                stopped=len(st),incoming=sum(o['status']=='INCOMING_AT' for o in mv),
                in_transit=sum(o['status']=='IN_TRANSIT_TO' for o in mv),
                move_obs=len(mv),first_move_stamp=earliest(mv),first_stop_stamp=a,
                first_stop_boston=fmt(a),first_stop_poll=st[0]['poll'] if st else None,
                first_stop_age_s=round(st[0]['received']-st[0]['stamp'],3) if st else None,
                last_stop_poll=st[-1]['poll'] if st else None,prev_stop_poll=prior_last,
                polls_from_last_prev_stop=gap,seconds_from_last_prev_stop=round(between,3) if between else None,
                paired=int(observed_pair),move_between_stops=len(bounded) if observed_pair else None,
                incoming_between_stops=sum(o['status']=='INCOMING_AT' for o in bounded) if observed_pair else None,
                transit_between_stops=sum(o['status']=='IN_TRANSIT_TO' for o in bounded) if observed_pair else None,
                lamp_status=cmp,lamp_stop=row['stop'] if row else None,lamp_move=row['move'] if row else None,
                exact_stop=int(cmp=='exact_stop'),same_vehicle=int(match) if row else None,
                exact_move=int(any(o['stamp']==row['move'] for o in mv)) if match and row['move'] else None)
            station_rows.append(detail)
            for name in ['stop_id','first_stop_stamp','first_move_stamp','lamp_stop','lamp_move','lamp_status','move_between_stops','polls_from_last_prev_stop']:
                trip_row[f'station{i+1}_{name}']=detail[name]
        trip_rows.append(trip_row)
    summaries=[]
    for dr,stations in STOPS.items():
        for i,sid in enumerate(stations):
            r=[x for x in station_rows if x['stop_id']==sid and x['observations']]
            eligible=[x for x in r if x['full_live']]
            exact_live=[x for x in eligible if x['full_lamp'] and x['exact_stop']]
            sta=dict(direction=NAME[dr],stop_id=sid,trip_vehicles=len(r),
                stopped_trips=sum(x['stopped']>0 for x in r),move_trips=sum(x['move_obs']>0 for x in r),
                incoming_trips=sum(x['incoming']>0 for x in r),in_transit_trips=sum(x['in_transit']>0 for x in r),
                stopped_rows=sum(x['stopped'] for x in r),incoming_rows=sum(x['incoming'] for x in r),
                in_transit_rows=sum(x['in_transit'] for x in r),ordered_pairs=sum(x['paired'] for x in r),
                pairs_with_move=sum(bool(x['move_between_stops']) for x in r),full_trips=len(eligible),
                full_with_move=sum(x['move_obs']>0 for x in eligible),
                full_between_move=sum(bool(x['move_between_stops']) for x in eligible) if i else None,
                full_adjacent_polls=sum(x['polls_from_last_prev_stop']==1 for x in eligible) if i else None,
                full_lamp_exact_here=len(exact_live),full_lamp_exact_here_null_move=sum(x['lamp_move'] is None for x in exact_live),
                full_lamp_exact_here_same_move=sum(bool(x['exact_move']) for x in exact_live),
                full_archive_pending=sum(x['lamp_status']=='archive_pending' for x in eligible),
                matching_stops=sum(x['exact_stop'] for x in r),progress_boston=fmt(progress[sid]),latest_exact=fmt(exact[sid]))
            sta.update(stat([x['first_stop_age_s'] for x in r if x['stopped']],'age_s'))
            summaries.append(sta)
    for (dr,trip,sid),row in sorted(lamp.items()):
        if not (start<=(row['stop'] or 0)<=end or start<=(row['move'] or 0)<=end):continue
        v=book.get((dr,trip,row['vehicle']),{}).get(sid,[])
        paired.append(dict(direction=NAME[dr],trip_id=trip,vehicle_id=row['vehicle'],stop_id=sid,
            lamp_stop=row['stop'],lamp_move=row['move'],stopped=len(arrival(v)),move_rows=len(movement(v)),
            exact_stop=int(any(o['stamp']==row['stop'] for o in arrival(v))) if row['stop'] else None,
            exact_move=int(any(o['stamp']==row['move'] for o in movement(v))) if row['move'] else None))
    return dict(red_status=summaries,red_trips=trip_rows,red_trip_station=station_rows,red_lamp_to_live=paired)
def run(root,dest):
    book,receipt=read_phase(root)
    lamp,meta=read_lamp(root)
    tables=analyze(book,lamp,receipt)
    receipt.update(archive=meta.get('red_file'),last_modified=meta.get('last_modified'),
        keys=len(book),trip_vehicles_both_directions=dict(Counter(x['direction'] for x in tables['red_trips'])),
        complete_live=dict(Counter(x['direction'] for x in tables['red_trips'] if x['full_live'])),
        complete_live_and_lamp=dict(Counter(x['direction'] for x in tables['red_trips'] if x['full_live'] and x['full_lamp'])),
        lamp_to_live_in_window=len(tables['red_lamp_to_live']))
    dest.mkdir(parents=True,exist_ok=True)
    for name,data in tables.items():write(dest/(name+'.csv'),data)
    (dest/'red_receipt.json').write_text(json.dumps(receipt,indent=2),encoding='utf8')
    print(json.dumps(receipt))
    return receipt,tables
if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--input',default=OUT,type=Path)
    ap.add_argument('--output',default=OUT/'audit',type=Path)
    args=ap.parse_args()
    run(args.input,args.output)
