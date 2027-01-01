"""Read one version of the 2026-12-31 LAMP daily archive. Only retain studied platforms.
Data provided by Massachusetts Department of Transportation (MassDOT), via MBTA LAMP.
"""
from __future__ import annotations
from datetime import datetime, timezone
from pathlib import Path
import csv, io, json, time, hashlib, requests
from capture_vp import STOPS, OUT
URL='https://performancedata.mbta.com/lamp/subway-on-time-performance-v1/2026-12-31-subway-on-time-performance-v1.parquet'
COLUMNS='service_date route_id direction_id trip_id stop_id vehicle_id stop_sequence stop_timestamp move_timestamp'.split()
def main():
    old=sorted(OUT.glob('archive_*.json'))
    headers={}
    if old:
        meta=json.loads(old[-1].read_text(encoding='utf8'))
        if meta.get('ETag'):headers={'If-None-Match':meta['ETag']}
    start=time.time()
    with requests.get(URL,headers=headers,timeout=(6,18),stream=True) as r:
        if r.status_code==304:
            print('unchanged',meta['last_modified'],meta['last_event_s'])
            return
        r.raise_for_status()
        if int(r.headers.get('Content-Length',0))>8000000:raise ValueError('unexpectedly large response')
        body=r.content
        receive=time.time()
        if not body.startswith(b'PAR1') or not body.endswith(b'PAR1'):raise ValueError('not a Parquet file')
        fingerprint=hashlib.sha256(body).hexdigest()
        if old and fingerprint==meta['sha256']:print('unchanged bytes');return
        tag='archive_'+datetime.fromtimestamp(receive,timezone.utc).strftime('%Y%m%dT%H%M%SZ')
        summary=dict(provider='Massachusetts Department of Transportation (MassDOT), via MBTA LAMP',
            url=URL,request_s=start,received_s=receive,last_modified=r.headers.get('Last-Modified'),ETag=r.headers.get('ETag'),
            sha256=fingerprint,bytes=len(body),server_date=r.headers.get('Date'))
    import pyarrow.parquet as pq
    parquet=pq.ParquetFile(io.BytesIO(body))
    rows=[];red_probe=[]
    for batch in parquet.iter_batches(batch_size=4096,columns=COLUMNS,use_threads=False):
        col=batch.to_pydict()
        for i,rte in enumerate(col['route_id']):
            if rte not in STOPS:continue
            dr,stops=STOPS[rte]
            sid=col['stop_id'][i];direction=col['direction_id'][i]
            primary=sid in stops and direction==dr
            probe=rte=='Red' and ((direction==0 and sid in ('70075','70077','70079')) or
                                 (direction==1 and sid in ('70076','70074','70072')))
            if not primary and not probe:continue
            if col['service_date'][i]!=20261231:raise ValueError('wrong operating date')
            row=[col[k][i] for k in COLUMNS]
            row[2]=int(direction)
            if primary:rows.append(row)
            if probe:red_probe.append(row)
    rows.sort(key=lambda x:(x[1],x[4],str(x[3]),str(x[5]),x[6] or -1))
    with (OUT/(tag+'.csv')).open('x',encoding='utf8',newline='') as f:
        w=csv.writer(f);w.writerow(COLUMNS);w.writerows(rows)
    red_file=tag.replace('archive_','probe_')+'.csv'
    with (OUT/red_file).open('x',encoding='utf8',newline='') as f:
        w=csv.writer(f);w.writerow(COLUMNS);w.writerows(red_probe)
    summary.update(red_file=red_file,red_sha256=hashlib.sha256((OUT/red_file).read_bytes()).hexdigest())
    summary.update(total_rows=parquet.metadata.num_rows,study_rows=len(rows),
                   last_event_s=max((max(row[-1] or 0,row[-2] or 0) for row in rows),default=None),
                   projection=tag+'.csv',projection_sha256=hashlib.sha256((OUT/(tag+'.csv')).read_bytes()).hexdigest())
    with (OUT/(tag+'.json')).open('x',encoding='utf8') as f:json.dump(summary,f,indent=2)
    print(json.dumps(summary))
if __name__=='__main__':raise SystemExit('Archived collection method only. For offline verification use verify.py.')
