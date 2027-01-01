"""Supplementary checks specified after the first partial daily overlap.
Checks distinct source events, common eligible subsets across lags and
adjacent Red status transitions. No network requests.
Data provided by Massachusetts Department of Transportation (MassDOT), via MBTA.
"""
from __future__ import annotations
import argparse, bisect, hashlib, json, statistics
from collections import defaultdict, Counter
from pathlib import Path
from audit_vp import OUT, rows, write, fmt, stat, pct, SIGNALS, FEEDER, LAGS, DAY
ROOT=Path(__file__).resolve().parent
def info(path):
    return json.loads(path.read_text(encoding='utf8'))
def file_hash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()
def clocks(raw,receipt):
    obs=defaultdict(list); starts=[]; phase2=defaultdict(list)
    for i,(phase,folder,script) in enumerate(zip(receipt['phases'],[raw,raw/'phase2'],
        ['capture_vp.py','capture_vp_phase2.py'])):
        run=info(folder/'vp_run.json')
        assert file_hash(ROOT/script)==run['portable_script_sha256']
        pp=rows(folder/'vp_polls.csv')[:phase['polls']]
        if phase['ended']:
            end=info(folder/'vp_end.json')
            assert len(pp)==end['polls'] and end['ended_s']<=run['cutoff_s']
        pmap={int(p['poll']):p for p in pp}
        starts.extend(float(p['start_s']) for p in pp)
        evt=rows(folder/'vp_events.csv')
        seen=Counter()
        for o in evt:
            k=int(o['poll'])
            if k not in pmap:continue
            p=pmap[k]
            seen[k]+=1
            assert not p['error'] and p['http_status']=='200'
            at=float(p['parsed_s']); rec=float(p['received_s'])
            assert float(p['start_s'])<=rec<=at and o['received_s']==p['received_s']
            if (o['service_date']!=DAY or o['revenue']=='False' or not o['timestamp']
                or not o['trip_id'] or not o['vehicle_id'] or not o['stop_sequence']
                or not o['direction_id']):continue
            sid=o['stop_id'];r=o['route_id'];dr=o['direction_id']
            stamp=int(o['timestamp'])
            if stamp<=0:continue
            if i and r=='Red':
                phase2[dr,o['trip_id'],o['vehicle_id'],sid].append(
                    (k,at,rec,stamp,o['status'],int(p['feed_s']),o['stop_sequence']))
            if o['status']!='STOPPED_AT':continue
            if sid not in SIGNALS and sid not in FEEDER:continue
            if dr!=('0' if r=='Blue' else '1'):continue
            obs[r,o['trip_id'],sid].append((at,stamp,o['vehicle_id'],o['stop_sequence']))
        assert all(seen[k]==int(pmap[k]['relevant_count']) for k in pmap)
        if phase['ended']:assert sum(seen.values())==end['events']
    gaps=[y-x for x,y in zip(starts,starts[1:])]
    assert len(starts)==receipt['polls'] and min(gaps)>=19.99
    return obs,phase2,dict(poll_starts=len(starts),**stat(gaps,'start_gap_s'))
def rebuild(obs,lamp,signals,decisions):
    # Independent scalar re-evaluation using bisect and integer station times.
    times=defaultdict(list)
    for (r,trip,sid),a in lamp.items():
        if a['stop_timestamp'] and sid in SIGNALS:times[sid].append(int(a['stop_timestamp']))
    for v in times.values():v.sort()
    events=defaultdict(list)
    for o in signals:
        events[o['feeder'],o['decision_trip'],int(o['decision_t']),int(o['lag_s'])].append(o)
    assert len(events)==len(decisions)
    categories=Counter()
    for dec in decisions:
        feeder=dec['feeder'];trip=dec['decision_trip'];t=int(dec['decision_t']);lag=int(dec['lag_s'])
        sid='70041' if feeder=='Blue' else '70078'
        assert int(lamp[feeder,trip,sid]['stop_timestamp'])==t
        subset=events[feeder,trip,t,lag]
        assert len(subset)==32 and len({s['feature'] for s in subset})==32
        raw=defaultdict(list)
        for (_,_,stop),observations in obs.items():
            if stop not in SIGNALS:continue
            before=[stamp for at,stamp,_,_ in observations if at<=t]
            if before:raw[stop].append(min(before))
        for a in raw.values():a.sort()
        for o in subset:
            stop=o['stop_id'];rank=int(o['rank'])
            assert o['feature']==SIGNALS[stop]+('_age' if rank==1 else '_prior')
            for history,prefix in [(times,'source'),(raw,'raw')]:
                vector=history[stop];j=bisect.bisect_right(vector,t-lag)-rank
                stamp=vector[j] if j>=0 else None
                assert (int(o[prefix+'_stamp']) if o[prefix+'_stamp'] else None)==stamp
                assert int(o[prefix+'_age_s'])==(min(3600,t-stamp) if stamp else 3600)
            if not int(o['eligible']):continue
            source=(o['source_route'],o['source_trip'],stop)
            pos=obs[source]
            if not pos:status='not_captured'
            elif min(a[0] for a in pos)>t:status='only_after_decision'
            elif min(a[1] for a in pos if a[0]<=t)>t-lag:status='timestamp_too_new'
            elif any(a[0]<=t and a[1]==int(o['source_stamp']) for a in pos):status='exact'
            else:status='same_trip_different_time'
            assert status==o['coverage']
            categories[status]+=1
    return dict(recalculated_signal_slots=len(signals),recalculated_source_and_receive_ages=len(signals)*2,
        crosschecked_eligible_by_category=dict(categories))
def common_and_reuse(signals):
    groups=defaultdict(dict)
    for s in signals:
        groups[s['feeder'],s['decision_trip'],s['decision_t'],s['feature']][int(s['lag_s'])]=s
    assert all(sorted(v)==sorted(LAGS) for v in groups.values())
    common={key:v for key,v in groups.items() if all(int(a['eligible']) for a in v.values())}
    n=Counter(k[:3] for k in common)
    result=[]
    for mode in ('all_eligible','common_features','common_complete_decisions'):
        for feeder in ('both','Blue','Red'):
            for lag in LAGS:
                selected=[]
                for key,options in (groups if mode=='all_eligible' else common).items():
                    if feeder!='both' and key[0]!=feeder:continue
                    if mode=='common_complete_decisions' and n[key[:3]]!=32:continue
                    if int(options[lag]['eligible']):selected.append(options[lag])
                by_source=defaultdict(list)
                for s in selected:by_source[s['source_route'],s['source_trip'],s['stop_id'],s['source_stamp']].append(s)
                by_decision=defaultdict(list)
                for s in selected:by_decision[s['feeder'],s['decision_trip'],s['decision_t']].append(s)
                counts=Counter(s['coverage'] for s in selected)
                first=[min(v,key=lambda x:int(x['decision_t'])) for v in by_source.values()]
                exact=sum(int(s['ranked_exact']) for s in selected)
                near=sum(int(s['ranked_within20']) for s in selected)
                result.append(dict(mode=mode,feeder=feeder,lag_s=lag,decisions_with_eligible=len(by_decision),
                    complete_32=sum(len(v)==32 for v in by_decision.values()),
                    all_32_ranked_exact=sum(sum(int(s['ranked_exact']) for s in v)==32 for v in by_decision.values()),
                    all_32_within20=sum(sum(int(s['ranked_within20']) for s in v)==32 for v in by_decision.values()),
                    eligible=len(selected),exact=counts['exact'],same_trip=counts['exact']+counts['same_trip_different_time'],
                    ranked_exact=exact,ranked_within20=near,ranked_exact_pct=pct(exact,len(selected)),
                    ranked_within20_pct=pct(near,len(selected)),distinct_source_events=len(first),
                    first_use_exact=sum(s['coverage']=='exact' for s in first),
                    first_use_same_trip=sum(s['coverage'] in ['exact','same_trip_different_time'] for s in first),
                    source_event_reuse_max=max(map(len,by_source.values()),default=0),
                    source_events_used_multiple_times=sum(len(v)>1 for v in by_source.values())))
    return result
def trace_anchors(obs,lamp,decisions):
    result=[]
    for d in decisions:
        if int(d['lag_s'])!=LAGS[0]:continue
        t=int(d['decision_t']);r=d['feeder'];trip=d['decision_trip']
        sid,next_id=('70041','70039') if r=='Blue' else ('70078','70076')
        original=lamp[r,trip,sid];next_stop=lamp.get((r,trip,next_id))
        key=(r,trip,sid);rec=obs[key]
        v=min((p[0] for p in rec),default=None)
        exact=min((p[0] for p in rec if p[1]==t),default=None)
        nt=None
        if (next_stop and next_stop['vehicle_id']==original['vehicle_id'] and
            next_stop['stop_timestamp'] and int(next_stop['stop_timestamp'])>t):
            nt=int(next_stop['stop_timestamp'])
        result.append(dict(feeder=r,stop_id=sid,trip_id=trip,decision_t=t,boston=fmt(t),
            any_stop_observation=int(v is not None),exact_stop_observation=int(exact is not None),
            first_parsed_s=v,first_parsed_after_s=round(v-t,3) if v else None,
            first_exact_parsed_after_s=round(exact-t,3) if exact else None,
            observable_by_t=int(bool(v and v<=t)),next_stop_id=next_id,next_stop_t=nt,
            first_parsed_before_next_stop=int(v<nt) if v and nt else None))
    return result
def identity(obs,lamp,signals,receipt):
    """Compare primary trip keys with narrower vehicle/sequence requirements."""
    differences=[]; strict=[]
    for (line,trip,sid),stop in sorted(lamp.items()):
        if sid not in SIGNALS:continue
        stamp=stop['stop_timestamp']
        if not stamp or not receipt['first_parsed_s']<=int(stamp)<=receipt['last_parsed_s']:continue
        seen=obs[line,trip,sid]
        if not seen:continue
        ids=sorted({o[2] for o in seen})
        seq=sorted({o[3] for o in seen})
        if ids==[stop['vehicle_id']] and seq==[stop['stop_sequence']]:continue
        differences.append(dict(route_id=line,trip_id=trip,stop_id=sid,
            lamp_vehicle=stop['vehicle_id'],raw_vehicles='|'.join(ids),
            lamp_sequence=stop['stop_sequence'],raw_sequences='|'.join(seq),
            exact_timestamp=int(any(x[1]==int(stamp) for x in seen)),time_boston=fmt(int(stamp))))
    for lag in LAGS:
        for feeder in ('both','Blue','Red'):
            group=[a for a in signals if int(a['eligible']) and int(a['lag_s'])==lag and
                (feeder=='both' or a['feeder']==feeder)]
            trip=exact=vehicle=vehicle_exact=vehicle_seq=vehicle_seq_exact=0
            for a in group:
                q=(a['source_route'],a['source_trip'],a['stop_id'])
                ref=lamp[q];t=int(a['decision_t']);stamp=int(a['source_stamp'])
                seen=[o for o in obs[q] if o[0]<=t and o[1]<=t-lag]
                vv=[o for o in seen if o[2]==ref['vehicle_id']]
                ss=[o for o in vv if o[3]==ref['stop_sequence']]
                trip+=bool(seen);exact+=any(o[1]==stamp for o in seen)
                vehicle+=bool(vv);vehicle_exact+=any(o[1]==stamp for o in vv)
                vehicle_seq+=bool(ss);vehicle_seq_exact+=any(o[1]==stamp for o in ss)
            assert vehicle_seq_exact<=vehicle_exact<=exact<=trip<=len(group)
            strict.append(dict(feeder=feeder,lag_s=lag,eligible=len(group),same_trip=trip,exact_time=exact,
                same_vehicle=vehicle,same_vehicle_time=vehicle_exact,same_vehicle_and_seq=vehicle_seq,
                same_vehicle_seq_time=vehicle_seq_exact))
    return differences,strict
def step_exposure(phase2,red_rows):
    details=[]
    for row in red_rows:
        if row['full_live']!='1':continue
        dr='0' if row['direction']=='south' else '1'
        k=(dr,row['trip_id'],row['vehicle_id'])
        ids=[row[f'station{i}_stop_id'] for i in (1,2,3)]
        exact=int(all(row[f'station{i}_lamp_status']=='exact_stop' for i in (1,2,3)) and row['full_lamp']=='1')
        for i,(p,q) in enumerate(zip(ids,ids[1:]),start=2):
            adj=phase2[k+(q,)]
            st=[v for v in adj if v[4]=='STOPPED_AT']
            after=st[0]
            prev=[v for v in phase2[k+(p,)] if v[4]=='STOPPED_AT' and v[0]<after[0]]
            last=prev[-1]
            assert last[0]<after[0] and int(last[-1])<int(after[-1])
            mv=[v for v in adj if v[4] in ('INCOMING_AT','IN_TRANSIT_TO') and last[0]<v[0]<after[0]]
            gap=after[0]-last[0];seconds=after[1]-last[1]
            assert gap==int(row[f'station{i}_polls_from_last_prev_stop'])
            details.append(dict(direction=row['direction'],trip_id=k[1],vehicle_id=k[2],from_stop=p,to_stop=q,
                full_live_and_lamp_exact_all_3=exact,prior_first_stamp=min(v[3] for v in prev),
                prior_last_stamp=last[3],prior_last_stamp_changed=int(len({v[3] for v in prev})>1),
                prior_stopped_polls=len(prev),prior_last_poll=last[0],prior_last_parsed=last[1],
                prior_last_parsed_age_s=round(last[1]-last[3],3),next_first_poll=after[0],
                next_first_stamp=after[3],next_first_parsed=after[1],next_first_parsed_age_s=round(after[1]-after[3],3),
                next_first_stamp_minus_prior_min_s=after[3]-min(v[3] for v in prev),
                poll_difference=gap,parsed_interval_s=round(seconds,3),
                incoming_strictly_between=sum(v[4]=='INCOMING_AT' for v in mv),
                in_transit_strictly_between=sum(v[4]=='IN_TRANSIT_TO' for v in mv),
                any_movement_between=int(bool(mv)),next_lamp_move=row[f'station{i}_lamp_move']))
    summary=[]
    for p,q in [('70075','70077'),('70077','70079'),('70076','70074'),('70074','70072')]:
        for exact in (False,True):
            group=[s for s in details if s['from_stop']==p and s['to_stop']==q and
                   (not exact or s['full_live_and_lamp_exact_all_3'])]
            summary.append(dict(from_stop=p,to_stop=q,cohort='exact_all_3' if exact else 'full_live',
                n=len(group),adjacent=sum(s['poll_difference']==1 for s in group),
                movement_between=sum(s['any_movement_between'] for s in group),
                move_null=sum(not bool(s['next_lamp_move']) for s in group) if exact else None,
                prior_unchanged=sum(not s['prior_last_stamp_changed'] for s in group),
                **stat([s['prior_last_parsed_age_s'] for s in group],'prior_last_age_s'),
                **stat([s['next_first_stamp_minus_prior_min_s'] for s in group],'next_minus_prior_s'),
                **stat([s['parsed_interval_s'] for s in group],'parsed_interval_s')))
    return details,summary
def main(raw,dest):
    summary=info(dest/'receipt.json');red=info(dest/'red_receipt.json')
    signal=rows(dest/'signal_slots.csv');dec=rows(dest/'decision_coverage.csv')
    obs,phase2,time_checks=clocks(raw,summary)
    assert summary['phases'][-1]['polls']==red['phase2_polls'],'Re-run both audits after capture ends.'
    keys=rows(raw/summary['archive_file'])
    lamp={(e['route_id'],e['trip_id'],e['stop_id']):e for e in keys}
    assert len(keys)==len(lamp)
    rebuilt=rebuild(obs,lamp,signal,dec)
    write(dest/'common_and_reuse.csv',common_and_reuse(signal))
    write(dest/'feeder_anchors.csv',trace_anchors(obs,lamp,dec))
    differences,strict=identity(obs,lamp,signal,summary)
    write(dest/'identity_differences.csv',differences)
    write(dest/'identity_coverage.csv',strict)
    det,profile=step_exposure(phase2,rows(dest/'red_trips.csv'))
    write(dest/'red_transitions.csv',det);write(dest/'red_transition_summary.csv',profile)
    manifest=dict(**time_checks,**rebuilt,all_phases_ended=summary['observations_complete'],
        script_hashes={n:file_hash(ROOT/n) for n in ('capture_vp.py','capture_vp_phase2.py',
                    'snapshot_day.py','audit_vp.py','audit_red_probe.py','audit_checks.py')})
    if summary['observations_complete']:
        files=[p for d in (raw,raw/'phase2') for p in d.glob('vp_*') if p.name!='vp_pilot.json']
        files+=list(raw.glob('archive_*.*'))+list(raw.glob('probe_*.csv'))
        manifest['inputs']={p.relative_to(raw).as_posix():file_hash(p) for p in sorted(files)}
    (dest/'crosschecks.json').write_text(json.dumps(manifest,indent=2),encoding='utf8')
    print(json.dumps(dict(**time_checks,**rebuilt)))
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--input',type=Path,default=OUT)
    p.add_argument('--output',type=Path,default=OUT/'audit')
    a=p.parse_args();main(a.input,a.output)
