"""One finite, serial scan for 2026-07-01 through 2026-12-30 inclusive.
Read only the 183 end-of-year row groups of LAMP_ALL_RT_fields and reuse
the earlier verified day extracts. Preserve Red south rows for 70075, 70077,
70079, and rows whose previous_stop_id is 70075. No full archive on disk.
Data provided by Massachusetts Department of Transportation (MassDOT), via MBTA.
"""
from read_rt_fields import OUT,ROOT,Blocks,COLS,get,metadata
import csv,json,datetime as dt,time,hashlib,struct,io
from collections import Counter
import pyarrow.parquet as pq
BEGIN=dt.date(2026,7,1);END=dt.date(2026,12,30)
FOLDER=OUT/'tableau-h2'
def ok(r):
    return r['route_id']=='Red' and r['direction_id']=='0' and (r['stop_id'] in ('70075','70077','70079') or r['previous_stop_id']=='70075')
def select(pf,i):
    for batch in pf.iter_batches(row_groups=[i],columns=COLS,batch_size=4096,use_threads=False):
        # Only materialize text for the relevant rows. Most groups contain other lines.
        import pyarrow.compute as pc
        c=batch.column
        mask=pc.and_(pc.equal(c('route_id'),'Red'),pc.equal(c('direction_id'),0))
        mask=pc.and_(mask,pc.and_(pc.greater_equal(c('service_date'),BEGIN),pc.less_equal(c('service_date'),END)))
        group=batch.filter(mask)
        if not len(group):continue
        for row in group.to_pylist():
            if row['stop_id'] in ('70075','70077','70079') or row['previous_stop_id']=='70075':
                row['service_date']=row['service_date'].isoformat()
                yield row
def digest(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def path(i):return FOLDER/f'group-{i}.csv'
def save(i,rows,meta):
    days=Counter()
    dst=path(i)
    with dst.open('w',encoding='utf8',newline='') as f:
        w=csv.DictWriter(f,COLS);w.writeheader()
        for r in rows:
            w.writerow(r);days[r['service_date']]+=1
    meta.update(row_group=i,projection=dst.name,days=dict(days),projection_sha256=digest(dst))
    dst.with_suffix('.json').write_text(json.dumps(meta,indent=2),encoding='utf8')
def reuse_old(i,rec):
    src=OUT/rec['projection']
    if not src.exists():return False
    assert digest(src)==rec['projection_sha256']
    with src.open(encoding='utf8',newline='') as stream:rows=[r for r in csv.DictReader(stream) if ok(r)]
    reference={r['trip_id'] for r in rows if r['stop_id']=='70075' and r['stop_departure_sec']}
    followers={r['trip_id'] for r in rows if r['previous_stop_id']=='70075'}
    # Re-read only when a departure is starred for a stop outside the first three.
    if reference-followers:return False
    save(i,rows,dict(etag=rec['etag'],time_utc=rec['time_utc'],from_prior=rec['projection'],
        chunk_sha256=rec['chunk_sha256'],byte_range=rec['byte_range']))
    return True
def main():
    FOLDER.mkdir(parents=True,exist_ok=True)
    footer,meta,md=metadata()
    size=int(meta['bytes'])
    def start(i):
        if i==md.num_row_groups:return size-struct.unpack('<I',footer[-8:-4])[0]-8
        c=md.row_group(i).column(0)
        return c.dictionary_page_offset or c.data_page_offset
    groups=[]
    for i in range(md.num_row_groups):
        s=md.row_group(i).column(0).statistics
        if s and s.has_min_max and s.max>=BEGIN and s.min<=END:groups.append(i)
    assert groups and len(groups)<=190 and sum(start(i+1)-start(i) for i in groups)<420000000
    prior=ROOT/'tableau-corridor-subset.json'
    history={r['row_group']:r for r in json.loads(prior.read_text(encoding='utf8'))['projections']
             if r['etag']==meta['etag']} if prior.exists() else {}
    requests=[];prev=None;reuse=0
    for i in groups:
        p=path(i)
        if p.exists() and p.with_suffix('.json').exists():
            old=json.loads(p.with_suffix('.json').read_text(encoding='utf8'))
            if old['etag']!=meta['etag'] or digest(p)!=old['projection_sha256']:raise ValueError('version mismatch')
            reuse+=1;continue
        if i in history and reuse_old(i,history[i]):reuse+=1;continue
        if prev is None or i!=prev+1 or start(i+1)-start(requests[-1][0])>10500000:requests.append([i])
        else:requests[-1].append(i)
        prev=i
    print('requests',len(requests),'reuse',reuse,'needed bytes',sum(start(v[-1]+1)-start(v[0]) for v in requests),flush=True)
    for j,ids in enumerate(requests,1):
        lo=start(ids[0]);hi=start(ids[-1]+1)-1
        raw,h=get(f'{lo}-{hi}',meta['etag'])
        assert len(raw)==hi-lo+1 and h['Content-Range']==f'bytes {lo}-{hi}/{size}'
        blocks=Blocks(size,lo,raw,footer)
        pf=pq.ParquetFile(blocks,metadata=md,pre_buffer=False)
        for i in ids:
            a,b=start(i),start(i+1)
            save(i,select(pf,i),dict(etag=meta['etag'],time_utc=dt.datetime.now(dt.timezone.utc).isoformat(),
                byte_range=[a,b-1],request_range=[lo,hi],chunk_sha256=hashlib.sha256(raw[a-lo:b-lo]).hexdigest()))
        del pf,blocks,raw
        print(j,ids,flush=True)
        if j<len(requests):time.sleep(0.8)
    docs=[];days=Counter()
    for i in groups:
        rec=json.loads(path(i).with_suffix('.json').read_text(encoding='utf8'))
        assert rec['projection_sha256']==digest(path(i))
        days.update(rec['days']);docs.append(rec)
    missing=[(BEGIN+dt.timedelta(days=d)).isoformat() for d in range((END-BEGIN).days+1)
             if not days[(BEGIN+dt.timedelta(days=d)).isoformat()]]
    summary=dict(source=meta,footer_sha256=hashlib.sha256(footer).hexdigest(),
        start=BEGIN.isoformat(),end=END.isoformat(),groups=len(groups),covered_days=len(days),missing_days=missing,
        bytes_of_source_ranges=sum(start(i+1)-start(i) for i in groups),projected_rows=sum(days.values()),
        projected_bytes=sum(path(i).stat().st_size for i in groups))
    print(json.dumps(summary),flush=True)
    (ROOT/'tableau-h2-receipt.json').write_text(json.dumps(dict(summary,projections=docs),indent=2),encoding='utf8')
if __name__=='__main__':main()
