"""Limited 2026-09-17/18/19 Blue Line cross-check. Read only 3 adjacent
groups from MBTA public LAMP_ALL_RT_fields. No revenue inference from trip_id.
Data provider: Massachusetts Department of Transportation (MassDOT), via MBTA.
"""
from read_rt_fields import get,metadata,Blocks,COLS,URL
from park_arcgis_stream import ROOT,OUT,CACHE
import csv,datetime as dt,hashlib,json,struct,io
import pyarrow.parquet as pq
DAYS=('2026-09-17','2026-09-18','2026-09-19')
STOPS={'0':['70053','70051','70049','70047','70045','70043'],
       '1':['70044','70046','70048','70050','70052','70054']}
def main():
    dest=OUT/'tableau-blue-three-days.csv'
    receipt=ROOT/'blue-tableau-source.json'
    if receipt.exists() and dest.exists():
        m=json.loads(receipt.read_text(encoding='utf8'))
        assert m['sha256']==hashlib.sha256(dest.read_bytes()).hexdigest()
        print('already verified');return
    footer,meta,md=metadata()
    tail,h=get('-8')
    if h['ETag']!=meta['etag']:
        n=struct.unpack('<I',tail[:4])[0]+8
        assert 8<n<8000000
        footer,h=get('-'+str(n),h['ETag'])
        meta=dict(url=URL,etag=h['ETag'],last_modified=h['Last-Modified'],bytes=h['Content-Range'].split('/')[-1])
        md=pq.read_metadata(io.BytesIO(footer))
    groups=[]
    for i in range(md.num_row_groups):
        s=md.row_group(i).column(0).statistics
        if s and s.has_min_max and any(str(s.min)<=d<=str(s.max) for d in DAYS):groups.append(i)
    assert len(groups)==3 and groups==list(range(groups[0],groups[-1]+1))
    def start(i):
        c=md.row_group(i).column(0)
        return c.dictionary_page_offset or c.data_page_offset
    lo,hi=start(groups[0]),start(groups[-1]+1)-1
    assert 0<hi-lo<10000000
    raw,rh=get(f'{lo}-{hi}',meta['etag'])
    assert len(raw)==hi-lo+1
    pf=pq.ParquetFile(Blocks(int(meta['bytes']),lo,raw,footer),metadata=md,pre_buffer=False)
    n=0
    with dest.open('w',encoding='utf8',newline='') as f:
        w=csv.writer(f);w.writerow(COLS)
        for batch in pf.iter_batches(row_groups=groups,columns=COLS,batch_size=4096,use_threads=False):
            c=batch.to_pydict()
            for j,route in enumerate(c['route_id']):
                if route!='Blue' or c['service_date'][j].isoformat() not in DAYS:continue
                dr=str(c['direction_id'][j])
                if c['stop_id'][j] not in STOPS.get(dr,()):continue
                w.writerow([c[k][j] for k in COLS]);n+=1
    m=dict(source=meta,received_utc=dt.datetime.now(dt.timezone.utc).isoformat(),days=DAYS,groups=groups,
        footer_sha256=hashlib.sha256(footer).hexdigest(),range_bytes=[lo,hi],compressed_bytes=len(raw),
        range_sha256=hashlib.sha256(raw).hexdigest(),projected_stations=STOPS,
        rows=n,projection=dest.name,sha256=hashlib.sha256(dest.read_bytes()).hexdigest())
    receipt.write_text(json.dumps(m,indent=2),encoding='utf8')
    print(n,groups,len(raw),meta['last_modified'])
if __name__=='__main__':main()
