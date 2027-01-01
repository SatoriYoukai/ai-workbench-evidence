"""One bounded data collection run, 2027-01-01. No scheduler or automatic restart.
Massachusetts Department of Transportation (MassDOT) is the data provider, via MBTA GTFS-RT.
Place a file named STOP in the output directory to end early. UTC times in POSIX units.
"""
import json, time, datetime as dt, hashlib, sys, csv
from pathlib import Path
URL='https://cdn.mbta.com/realtime/VehiclePositions_enhanced.json'
BASE=Path(__file__).resolve().parent/'input'
OUT=BASE/'phase2'
END=dt.datetime(2027,1,1,5,45,tzinfo=dt.timezone.utc).timestamp()
PERIOD=20.0
STOPS={
    'Orange': (1, '70011 70013 70015 70017 70019 70021 70023 70025 70027'.split()),
    'Green-D': (1,'70154 70156 70158 70200 70201 70203 70205'.split()),
    'Green-E': (1,'70154 70156 70158 70200 70201 70203 70205'.split()),
    'Blue': (0, '70041 70039'.split()),
    'Red': (1, '70078 70076 70074 70072'.split()),
    'Red-South': (0,'70075 70077 70079'.split()),
}
STATUS=('STOPPED_AT','IN_TRANSIT_TO','INCOMING_AT')
def projection(entities):
    for item in entities:
        v=item.get('vehicle') or {}
        trip=v.get('trip') or {}
        route=trip.get('route_id')
        if route not in ('Orange','Red','Blue','Green-D','Green-E'): continue
        stop,di=v.get('stop_id'),trip.get('direction_id')
        group='Red-South' if route=='Red' and stop in STOPS['Red-South'][1] else route
        wanted_dir,stoplist=STOPS[group]
        if stop not in stoplist or (di is not None and di!=wanted_dir):continue
        yield [route,di,stop,trip.get('start_date'),trip.get('trip_id'),trip.get('start_time'),
            (v.get('vehicle') or {}).get('id'),v.get('current_stop_sequence'),v.get('current_status'),
            v.get('timestamp'),trip.get('revenue',True),trip.get('schedule_relationship')]
def interruptible_wait(deadline):
    while time.monotonic()<deadline and time.time()<END-16:
        if (OUT/'STOP').exists():return
        time.sleep(min(1,max(0,deadline-time.monotonic())))
def stamp():
    return round(time.time(),6)
def main():
    import requests
    if not (BASE/'vp_end.json').is_file():sys.exit('Earlier session has not finished.')
    with (BASE/'vp_polls.csv').open(encoding='utf8',newline='') as f:
        last=list(csv.DictReader(f))[-1]
    if stamp()-float(last['start_s'])<PERIOD:sys.exit('Wait until 20 s since previous session last request.')
    if stamp()>=END-16 or (OUT/'STOP').exists():sys.exit('Outside run window or manually stopped.')
    m0=time.monotonic()
    config=dict(url=URL,provider='Massachusetts Department of Transportation (MassDOT), via MBTA GTFS Realtime',
        source_license='https://cdn.mbta.com/sites/default/files/2023-08/mbta-massdot-develop-license-agreement.pdf',
        phase=2,previous_last_start_s=float(last['start_s']),started_s=stamp(),cutoff_s=END,interval_s=PERIOD,stops=STOPS,
        sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest())
    with (OUT/'vp_run.json').open('x',encoding='utf-8') as f:json.dump(config,f,indent=2)
    total=0
    errors=0
    n=0
    reason='cutoff'
    with requests.Session() as session, (OUT/'vp_polls.csv').open('x',newline='',encoding='utf-8') as fp, (OUT/'vp_events.csv').open('x',newline='',encoding='utf-8') as fe:
        session.headers.update({'User-Agent':'TransitTimingStudy/1.0 (research, low-frequency GTFS-RT check)','Accept-Encoding':'gzip, deflate','Accept':'application/json'})
        polls=csv.writer(fp);events=csv.writer(fe)
        polls.writerow('poll start_s received_s parsed_s monotonic_elapsed_s http_status server_date age_s encoding wire_bytes feed_s relevant_count error'.split())
        events.writerow('poll received_s feed_s route_id direction_id stop_id service_date trip_id start_time vehicle_id stop_sequence status timestamp revenue relationship'.split())
        fp.flush();fe.flush()
        while stamp()<END-16 and time.monotonic()-m0<7200:
            if (OUT/'STOP').exists():reason='stop_file';break
            n+=1
            started=time.monotonic()
            start=stamp()
            received=parsed=code=server=age=enc=wire=header=error=''
            rows=[]
            try:
                with session.get(URL,timeout=(4,7),allow_redirects=False,stream=True) as r:
                    code=r.status_code
                    server=r.headers.get('Date','')
                    age=r.headers.get('Age','')
                    enc=r.headers.get('Content-Encoding','identity')
                    if code!=200:raise ValueError('http')
                    body=r.content
                    received=stamp()
                    wire=r.raw.tell()
                    data=json.loads(body)
                    header=int(data['header']['timestamp'])
                    rows=list(projection(data['entity']))
                    parsed=stamp()
                    del data,body
            except Exception as exc:
                error=type(exc).__name__
                received=received or stamp()
                errors+=1
            else:errors=0
            events.writerows([[n,received,header]+row for row in rows])
            fe.flush()
            polls.writerow([n,start,received,parsed,round(started-m0,6),code,server,age,enc,wire,header,len(rows),error])
            fp.flush()
            total+=len(rows)
            if n<=2 or error or n%30==0:print('poll',n,code,received,wire,enc,header,len(rows),error,flush=True)
            if code and (code in [401,403,429] or 300<=code<500):reason=f'http_{code}';break
            if errors>=4:reason='consecutive_errors';break
            interruptible_wait(started + (PERIOD if not errors else PERIOD*(2**errors)))
    end=dict(ended_s=stamp(),reason=reason,polls=n,events=total)
    with (OUT/'vp_end.json').open('x',encoding='utf-8') as f:json.dump(end,f,indent=2)
    print(end,flush=True)
if __name__=='__main__':raise SystemExit('Archived collection method only. For offline verification use verify.py.')
