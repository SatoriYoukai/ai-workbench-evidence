"""Independent public-feed clock audit for the night of 2026-12-31 in Boston.

The single-day projection and 20 s snapshots are inputs. Never insert an
observation received after a decision into the feature reconstruction.
Data provider: Massachusetts Department of Transportation (MassDOT), via MBTA.
"""
from __future__ import annotations
import argparse, csv, datetime as dt, hashlib, io, json, math
from collections import Counter, defaultdict
from dataclasses import dataclass
from email.utils import parsedate_to_datetime
from pathlib import Path
from zoneinfo import ZoneInfo
from capture_vp import STOPS, OUT

DAY='20261231'
LAGS=(45,90,180)
CAP=3600
BOSTON=ZoneInfo('America/New_York')
ORANGE=STOPS['Orange'][1]
GREEN=STOPS['Green-D'][1]
FEEDER={'70041':'Blue','70078':'Red'}
SIGNALS={**dict(zip(ORANGE,'orugg omass oback otuft ochin odtx ostate ohay onorth'.split())),
         **dict(zip(GREEN,'gcop garl gboy gpark ggov ghay gnorth'.split()))}
LINESTOP=[(line,sid) for line,(_,sids) in STOPS.items() for sid in sids]
STATUSES=('STOPPED_AT','IN_TRANSIT_TO','INCOMING_AT')
CATEGORIES=('exact','same_trip_different_time','timestamp_too_new',
            'only_after_decision','not_captured')
CENSORS=('archive_pending','capped_or_no_history','pre_window')

def fmt(t):
    return dt.datetime.fromtimestamp(t,BOSTON).isoformat(timespec='seconds') if t else ''

def rows(path):
    with Path(path).open(encoding='utf-8-sig',newline='') as stream:
        return list(csv.DictReader(stream))

def write(path,data):
    if not data:
        path.write_text('',encoding='utf-8')
        return
    with path.open('w',encoding='utf-8',newline='') as stream:
        w=csv.DictWriter(stream,list(data[0]));w.writeheader();w.writerows(data)

def quantile(v,p):
    data=sorted(v)
    if not data:return None
    x=(len(data)-1)*p
    i=int(x)
    return round(data[i]+(x-i)*(data[math.ceil(x)]-data[i]),3)

def stat(values,prefix):
    vals=list(values)
    return {prefix+'_'+k:quantile(vals,p) for k,p in [('min',0),('p50',.5),('p90',.9),('p95',.95),('max',1)]}

def pct(a,b):return round(a*100/b,3) if b else None

@dataclass(frozen=True,order=True)
class Key:
    date:str
    route:str
    direction:str
    trip:str
    stop:str

@dataclass(frozen=True)
class Obs:
    stamp:int
    parsed:float
    received:float
    feed:int
    poll:int
    vehicle:str
    seq:str
    status:str

def key(row):
    return Key(row['service_date'],row['route_id'],row['direction_id'],row['trip_id'],row['stop_id'])

def read_live(folder):
    poll_rows=[];event_rows=[];phase_counts=[]
    for phase in [folder,folder/'phase2']:
        if not (phase/'vp_run.json').exists():continue
        phase_polls=rows(phase/'vp_polls.csv')
        phase_events=rows(phase/'vp_events.csv')
        offset=len(poll_rows)
        ids=[int(p['poll']) for p in phase_polls]
        assert ids==list(range(1,len(phase_polls)+1))
        if offset and phase_polls:
            gap=float(phase_polls[0]['start_s'])-float(poll_rows[-1]['start_s'])
            assert gap>=20 and float(phase_polls[0]['start_s'])>float(poll_rows[-1]['received_s'])
        for p in phase_polls:p['poll']=str(offset+int(p['poll']))
        extra=0
        for r in phase_events:
            k=int(r['poll'])
            if k>len(phase_polls):continue
            r['poll']=str(offset+k)
            if r['route_id']=='Red' and r['stop_id'] in ('70075','70077','70079','70074','70072'):
                assert phase!=folder
                extra+=1
                p=phase_polls[k-1]
                p['relevant_count']=str(int(p['relevant_count'])-1)
            else:event_rows.append(r)
        phase_counts.append(dict(name='phase1' if phase==folder else 'phase2',
            polls=len(phase_polls),extra_red_rows=extra,first_poll=offset+1,
            handoff_gap_s=round(gap,3) if offset and phase_polls else None,
            ended=(phase/'vp_end.json').exists()))
        poll_rows.extend(phase_polls)
    polls={int(p['poll']):p for p in poll_rows}
    ok={k:p for k,p in polls.items() if p['http_status']=='200' and not p['error']}
    assert sorted(polls)==list(range(1,len(polls)+1)) and len(polls)==len(poll_rows)
    assert ok
    parsed=[float(p['parsed_s']) for p in ok.values()]
    assert all(b>a for a,b in zip(parsed,parsed[1:]))
    gaps=[b-a for a,b in zip(parsed,parsed[1:])]
    rejected=Counter()
    by_poll=Counter()
    events=defaultdict(list);moves=defaultdict(list)
    for row in event_rows:
        k=int(row['poll'])
        if k>max(polls):continue  # producer flushes vp_events before vp_polls
        p=ok[k];by_poll[k]+=1
        assert p['received_s']==row['received_s'] and p['feed_s']==row['feed_s']
        q=key(row)
        assert (q.route,q.stop) in LINESTOP
        if q.date!=DAY:rejected['other_or_unknown_service_day']+=1;continue
        if q.direction!=str(STOPS[q.route][0]):rejected['direction']+=1;continue
        if row['revenue']=='False':rejected['non_revenue']+=1;continue
        if (not q.trip or not row['vehicle_id'] or not row['timestamp'] or
            int(row['timestamp'])<=0 or not row['stop_sequence'] or int(row['stop_sequence'])<0):
            rejected['invalid_identity_or_time']+=1;continue
        if row['status'] not in STATUSES:rejected['other_status']+=1;continue
        obs=Obs(int(row['timestamp']),float(p['parsed_s']),float(p['received_s']),int(p['feed_s']),
                k,row['vehicle_id'],row['stop_sequence'],row['status'])
        target=events if obs.status=='STOPPED_AT' else moves
        target[q].append(obs)
    assert all(by_poll[k]==int(p['relevant_count']) for k,p in polls.items())
    for by_key in [events,moves]:
        for values in by_key.values():values.sort(key=lambda o:(o.parsed,o.stamp))
    servers=[float(p['received_s'])-parsedate_to_datetime(p['server_date']).timestamp()
             for p in ok.values() if p['server_date']]
    run={'phases':phase_counts,'polls':len(polls),'success':len(ok),'failed':len(polls)-len(ok),
         'first_parsed_s':parsed[0],'last_parsed_s':parsed[-1],
         'first_boston':fmt(parsed[0]),'last_boston':fmt(parsed[-1]),
         'rows':sum(by_poll.values()),'excluded_rows':dict(rejected),
         'empty_successes':sum(int(p['relevant_count'])==0 for p in ok.values()),
         'gzip_responses':sum(p['encoding']=='gzip' for p in ok.values()),
         'wire_body_bytes':sum(int(p['wire_bytes'] or 0) for p in ok.values()),
         'poll_gaps_over_25s':sum(g>25 for g in gaps),
         'header_time_distinct':len({p['feed_s'] for p in ok.values()}),
         'poll_gap_s':stat(gaps,'gap'),
         'request_to_receive_s':stat([float(p['received_s'])-float(p['start_s']) for p in ok.values()],'duration'),
         'receive_minus_feed_s':stat([float(p['received_s'])-int(p['feed_s']) for p in ok.values()],'duration'),
         'receive_minus_http_date_s':stat(servers,'duration'),
         'parse_after_receive_s':stat([float(p['parsed_s'])-float(p['received_s']) for p in ok.values()],'duration')}
    return run,events,moves

def freshness(events):
    groups=[('ALL','all'),('signals','all'),('feeders','all')]+[(line,'all') for line in STOPS]+LINESTOP
    result=[]
    for line,sid in groups:
        items={k:v for k,v in events.items()
               if (line=='ALL' or line==k.route or line=='signals' and k.stop in SIGNALS or
                   line=='feeders' and k.stop not in SIGNALS) and (sid=='all' or k.stop==sid)}
        values=[obs for obs_list in items.values() for obs in obs_list]
        first=[v[0] for v in items.values()]
        distinct=sum(len({o.stamp for o in v}) for v in items.values())
        item={'route_id':line,'stop_id':sid,'observations':len(values),'trip_stops':len(items),
              'repeat_observations':len(values)-len(items),'same_stamp_repeats':len(values)-distinct,
              'multi_observed_trip_stops':sum(len(v)>1 for v in items.values()),
              'changed_stamp_trip_stops':sum(len({o.stamp for o in v})>1 for v in items.values()),
              'vehicle_changes':sum(len({o.vehicle for o in v})>1 for v in items.values()),
              'negative_observed_age':sum(o.received<o.stamp for o in values)}
        item.update(stat([o.received-o.stamp for o in values],'all_seen_age_s'))
        item.update(stat([o.received-o.stamp for o in first],'first_seen_age_s'))
        item.update(stat([o.parsed-o.stamp for o in first],'first_parsed_age_s'))
        item.update(stat([o.feed-o.stamp for o in first],'first_feed_age_s'))
        for lag in LAGS:
            item[f'first_seen_within_{lag}s']=sum(o.received-o.stamp<=lag for o in first)
        result.append(item)
    return result

def archive_data(folder,meta_path):
    meta=json.loads(meta_path.read_text(encoding='utf-8'))
    projection=folder/meta['projection']
    assert meta['projection_sha256']==hashlib.sha256(projection.read_bytes()).hexdigest()
    lamp={}
    for r in rows(projection):
        q=key(r)
        assert q.date==DAY and q.trip and (q.route,q.stop) in LINESTOP
        assert q.direction==str(STOPS[q.route][0])
        if q in lamp:raise ValueError(f'Unexpected duplicate key in daily file: {q}')
        lamp[q]=dict(stop=int(r['stop_timestamp']) if r['stop_timestamp'] else None,
                     move=int(r['move_timestamp']) if r['move_timestamp'] else None,
                     vehicle=r['vehicle_id'],seq=r['stop_sequence'])
    return meta,lamp

def station_clocks(lamp,events):
    """Do not treat an end-of-file gap as an observed, missing sensor record."""
    latest_move=defaultdict(int);exact_stop=defaultdict(int);latest_stop=defaultdict(int)
    for q,row in lamp.items():
        where=(q.route,q.stop)
        latest_move[where]=max(latest_move[where],row['move'] or 0)
        latest_stop[where]=max(latest_stop[where],row['stop'] or 0)
        if row['stop'] and any(o.stamp==row['stop'] for o in events.get(q,())):
            exact_stop[where]=max(exact_stop[where],row['stop'])
    progress={k:max(latest_move[k],exact_stop[k]) for k in LINESTOP}
    station={sid:min(progress[(line,sid)] for line,s in LINESTOP if s==sid)
             for sid in sorted({s for _,s in LINESTOP})}
    report=[]
    for line,sid in LINESTOP:
        p=(line,sid)
        report.append(dict(route_id=line,stop_id=sid,last_lamp_stop=fmt(latest_stop[p]),
            last_lamp_move=fmt(latest_move[p]),last_exact_stop=fmt(exact_stop[p]),
            progress_s=progress[p],progress_boston=fmt(progress[p]),
            combined_station_progress_s=station[sid],combined_station_progress_boston=fmt(station[sid])))
    return progress,station,report

def visibility(records,et,t,cutoff):
    before=[o for o in records if o.parsed<=t]
    eligible=[o for o in before if o.stamp<=cutoff]
    if any(o.stamp==et for o in eligible):return 'exact'
    if eligible:return 'same_trip_different_time'
    if before:return 'timestamp_too_new'
    if records:return 'only_after_decision'
    return 'not_captured'

def live_at_decision(events,t,cutoff):
    book=defaultdict(list)
    for q,obs in events.items():
        if q.stop not in SIGNALS:continue
        legal=[o.stamp for o in obs if o.parsed<=t and o.stamp<=cutoff]
        if legal:book[q.stop].append((min(legal),q))
    for group in book.values():group.sort(reverse=True)
    return book

def compare_slots(t,lag,start,history,events,station):
    cutoff=t-lag
    live=live_at_decision(events,t,cutoff)
    for stop,alias in SIGNALS.items():
        source=[v for v in history.get(stop,[]) if v[0]<=cutoff]
        times=Counter(v[0] for v in source)
        for idx in [0,1]:
            et,q=source[idx] if idx<len(source) else (None,None)
            lt,lq=live[stop][idx] if idx<len(live[stop]) else (None,None)
            obs=events.get(q,[])
            known=[o for o in obs if o.parsed<=t and o.stamp<=cutoff]
            if station.get(stop,0)<cutoff:status='archive_pending'
            elif et is None or t-et>=CAP:status='capped_or_no_history'
            elif et<start:status='pre_window'
            else:status=visibility(obs,et,t,cutoff)
            valid=status in CATEGORIES
            gap=abs(min(CAP,t-lt) - (t-et)) if valid and lt is not None else None
            yield dict(signal=alias,stop_id=stop,rank=idx+1,feature=alias+('_age' if idx==0 else '_prior'),
                coverage=status,eligible=int(valid),source_route=q.route if q else '',source_trip=q.trip if q else '',
                source_stamp=et,source_age_s=min(CAP,t-et) if et else CAP,
                source_tied=int(et is not None and times[et]>1),first_parse_s=obs[0].parsed if obs else None,
                same_trip_first_eligible_stamp=min((o.stamp for o in known),default=None),
                raw_route=lq.route if lq else '',raw_trip=lq.trip if lq else '',raw_stamp=lt,
                raw_age_s=min(CAP,t-lt) if lt else CAP,absolute_age_error_s=gap,
                ranked_exact=int(valid and lt==et),ranked_within20=int(valid and gap is not None and gap<=20),
                same_rank_trip=int(valid and q==lq),same_rank_trip_time=int(valid and q==lq and et==lt))

def brief(slots):
    counts=Counter(x['coverage'] for x in slots)
    n=sum(counts[s] for s in CATEGORIES)
    same=counts['exact']+counts['same_trip_different_time']
    ranked=sum(x['ranked_exact'] for x in slots)
    approx=sum(x['ranked_within20'] for x in slots)
    row={'slots':len(slots),'eligible':n,**{s:counts[s] for s in CENSORS+CATEGORIES},
         'same_trip_eligible':same,'no_eligible_same_trip':n-same,'ranked_exact':ranked,
         'ranked_within20':approx,'same_rank_trip':sum(x['same_rank_trip'] for x in slots),
         'same_rank_trip_time':sum(x['same_rank_trip_time'] for x in slots),
         'source_ties_eligible':sum(x['source_tied']*x['eligible'] for x in slots),
         'eligible_pct':pct(n,len(slots)),'exact_pct':pct(counts['exact'],n),
         'same_trip_eligible_pct':pct(same,n),'ranked_exact_pct':pct(ranked,n),
         'ranked_within20_pct':pct(approx,n)}
    assert n+sum(counts[s] for s in CENSORS)==len(slots)
    assert row['same_rank_trip_time']<=row['ranked_exact']<=row['ranked_within20']<=n
    return row

def decision_audit(lamp,events,station,start,end):
    history=defaultdict(list)
    for q,row in lamp.items():
        if q.stop in SIGNALS and row['stop']:history[q.stop].append((row['stop'],q))
    for group in history.values():group.sort(reverse=True)
    choices=sorted((r['stop'],q) for q,r in lamp.items() if q.stop in FEEDER and
                   r['stop'] and start<=r['stop']<=end)
    decisions=[];slots=[];overview=[]
    for t,q in choices:
        feeder=events.get(q,[])
        for lag in LAGS:
            common={'feeder':q.route,'decision_trip':q.trip,'decision_t':t,
                    'decision_boston':fmt(t),'lag_s':lag,'after_hour':int(t-start>=CAP)}
            current=[dict(**common,**s) for s in compare_slots(t,lag,start,history,events,station)]
            assert len(current)==32
            slots.extend(current)
            decisions.append(dict(**common,feeder_observed=int(bool(feeder)),
                feeder_exact=int(any(o.stamp==t for o in feeder)),
                first_feeder_seen_minus_t_s=round(feeder[0].parsed-t,3) if feeder else None,
                first_feeder_seen_by_decision=int(any(o.parsed<=t for o in feeder)),**brief(current)))
    for stage in ('all','after_hour','complete_32'):
        for feeder in ('both','Blue','Red'):
            for lag in LAGS:
                group=[d for d in decisions if d['lag_s']==lag and
                       (feeder=='both' or d['feeder']==feeder) and
                       (stage=='all' or stage=='after_hour' and d['after_hour'] or
                        stage=='complete_32' and d['eligible']==32)]
                ids={(d['decision_t'],d['feeder'],d['decision_trip']) for d in group}
                selected=[s for s in slots if s['lag_s']==lag and
                          (s['decision_t'],s['feeder'],s['decision_trip']) in ids]
                assert len(selected)==32*len(group)
                overview.append(dict(stage=stage,feeder=feeder,lag_s=lag,decisions=len(group),
                    feeder_observed=sum(d['feeder_observed'] for d in group),
                    feeder_timestamp_exact=sum(d['feeder_exact'] for d in group),
                    complete_32=sum(d['eligible']==32 for d in group),
                    all_32_ranked_exact=sum(d['ranked_exact']==32 for d in group),
                    all_32_ranked_within20=sum(d['ranked_within20']==32 for d in group),
                    **brief(selected)))
    by_station=[]
    for sid in SIGNALS:
        for rank in (1,2):
            for lag in LAGS:
                subset=[s for s in slots if s['stop_id']==sid and s['rank']==rank and s['lag_s']==lag]
                by_station.append(dict(signal=SIGNALS[sid],stop_id=sid,rank=rank,lag_s=lag,**brief(subset)))
    return decisions,slots,overview,by_station

def raw_to_lamp(lamp,events,progress,start,end):
    report=[]
    for q,rec in sorted(events.items()):
        row=lamp.get(q)
        t=row['stop'] if row else None
        et=min(o.stamp for o in rec)
        exact=t is not None and any(o.stamp==t for o in rec)
        if et<start:state='pre_window'
        elif et>end:state='after_window'
        elif exact:state='exact'
        elif t is not None:state='same_trip_different_time'
        elif progress[(q.route,q.stop)]<et:state='archive_pending'
        elif row is not None:state='present_null_stop'
        else:state='no_matching_row_yet'
        report.append(dict(route_id=q.route,stop_id=q.stop,trip_id=q.trip,first_stamp=et,
            first_stamp_boston=fmt(et),first_parse_s=rec[0].parsed,first_received_s=rec[0].received,
            repeated=len(rec)-1,stamp_variants=len({o.stamp for o in rec}),
            lamp_stamp=t,delta_s=(et-t) if t else None,coverage=state))
    return report

def lamp_to_raw(lamp,observed,name,start,end):
    report=[]
    for q,r in lamp.items():
        t=r[name]
        if not t or t<start or t>end:continue
        rec=observed.get(q,[])
        first=rec[0] if rec else None
        exact=[o for o in rec if o.stamp==t]
        age=first.received-t if first else None
        report.append(dict(kind=name,route_id=q.route,stop_id=q.stop,trip_id=q.trip,
            lamp_stamp=t,lamp_boston=fmt(t),elapsed_at_end_s=round(end-t,3),observed=int(bool(rec)),
            repeated=max(len(rec)-1,0),exact=int(bool(exact)),
            first_seen_minus_lamp_s=round(age,3) if first else None,
            first_exact_seen_minus_lamp_s=round(exact[0].received-t,3) if exact else None,
            first_stamp_minus_lamp_s=first.stamp-t if first else None,
            same_vehicle=int(first.vehicle==r['vehicle']) if first else None,
            same_seq=int(first.seq==r['seq']) if first else None,
            **{f'visible_by_{lag}s':(int(bool(first and first.parsed<=t+lag)) if t+lag<=end else None) for lag in LAGS},
            **{f'exact_by_{lag}s':(int(bool(exact and exact[0].parsed<=t+lag)) if t+lag<=end else None) for lag in LAGS}))
    return sorted(report,key=lambda s:(s['lamp_stamp'],s['route_id'],s['stop_id'],s['trip_id']))

def event_rollup(event_data):
    result=[]
    for kind in ('stop','move'):
        for line,sid in [('ALL','all'),('signals','all'),('feeders','all')]+[(l,'all') for l in STOPS]+LINESTOP:
            sample=[r for r in event_data if r['kind']==kind and
                    (line=='ALL' or line==r['route_id'] or line=='signals' and r['stop_id'] in SIGNALS or
                     line=='feeders' and r['stop_id'] not in SIGNALS) and (sid=='all' or r['stop_id']==sid)]
            item=dict(kind=kind,route_id=line,stop_id=sid,lamp_events=len(sample),
                      any_observation=sum(r['observed'] for r in sample),exact=sum(r['exact'] for r in sample),
                      different_vehicle=sum(r['same_vehicle']==0 for r in sample),
                      different_seq=sum(r['same_seq']==0 for r in sample))
            for lag in LAGS:
                possible=[r for r in sample if r[f'visible_by_{lag}s'] is not None]
                item[f'eligible_{lag}s']=len(possible)
                item[f'visible_by_{lag}s']=sum(r[f'visible_by_{lag}s'] for r in possible)
                item[f'exact_by_{lag}s']=sum(r[f'exact_by_{lag}s'] for r in possible)
            item.update(stat([r['first_seen_minus_lamp_s'] for r in sample if r['observed']],'first_seen_minus_lamp_s'))
            result.append(item)
    return result

def run(folder:Path,dest:Path):
    receipt,events,moves=read_live(folder)
    start=receipt['first_parsed_s'];end=receipt['last_parsed_s']
    dest.mkdir(exist_ok=True,parents=True)
    versions=sorted(folder.glob('archive_*.json'))
    if not versions:raise RuntimeError('No archive projection found.')
    changes=[]
    last=None
    for m in versions:
        meta,lamp=archive_data(folder,m)
        s={k:(v['stop'],v['move'],v['vehicle'],v['seq']) for k,v in lamp.items()
           if any(t and start<=t<=end for t in (v['stop'],v['move']))}
        changes.append(dict(projection=meta['projection'],sha256=meta['sha256'],last_modified=meta['last_modified'],
            total_rows=meta['total_rows'],study_rows=meta['study_rows'],last_event_boston=fmt(meta['last_event_s']),
            rows_in_window=len(s),removed_from_prior=len(last.keys()-s.keys()) if last is not None else None,
            added_since_prior=len(s.keys()-last.keys()) if last is not None else None,
            revised_vs_prior=sum(s[k]!=last[k] for k in s.keys() & last.keys()) if last is not None else None))
        last=s
    progress,station,progress_table=station_clocks(lamp,events)
    decisions,slots,overview,by_station=decision_audit(lamp,events,station,start,end)
    matched=lamp_to_raw(lamp,events,'stop',start,end)+lamp_to_raw(lamp,moves,'move',start,end)
    freshness_table=freshness(events)
    report=raw_to_lamp(lamp,events,progress,start,end)
    receipt.update(archive_file=meta['projection'],archive_updated=meta['last_modified'],
                   earliest_station_progress=fmt(min(station.values())),latest_station_progress=fmt(max(station.values())),
                   captured_trip_stops=len(events),live_to_lamp=dict(Counter(v['coverage'] for v in report)),
                   decisions_total=len(decisions)//len(LAGS),
                   decision_clock_end=fmt(max((d['decision_t'] for d in decisions),default=0)),
                   observations_complete=all(ph['ended'] for ph in receipt['phases']),
                   provider='Massachusetts Department of Transportation (MassDOT), via MBTA LAMP and GTFS Realtime')
    files={'archive_versions':changes,'archive_progress':progress_table,'stopped_freshness':freshness_table,
           'stopped_to_lamp':report,'lamp_to_vp':matched,'lamp_to_vp_summary':event_rollup(matched),
           'decision_coverage':decisions,'signal_slots':slots,'coverage_overview':overview,'station_coverage':by_station}
    for k,table in files.items():write(dest/(k+'.csv'),table)
    (dest/'receipt.json').write_text(json.dumps(receipt,indent=2,ensure_ascii=False),encoding='utf-8')
    print(json.dumps(receipt,ensure_ascii=False))
    for r in overview[:3]:
        print({k:r[k] for k in ('lag_s','decisions','slots','eligible','pre_window','archive_pending',
                                 'exact','same_trip_eligible','ranked_exact','ranked_within20')})
    return receipt,files

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--input',type=Path,default=OUT)
    parser.add_argument('--output',type=Path,default=OUT/'audit')
    args=parser.parse_args()
    run(args.input,args.output)
