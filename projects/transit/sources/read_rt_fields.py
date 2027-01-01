"""Use Parquet row-group metadata to read only selected days of the public
LAMP_ALL_RT_fields product. Keep the southbound Red Park corridor and a small
set of explicitly listed audit trips. Never read the whole 4+ GB dataset.
Data provider: Massachusetts Department of Transportation (MassDOT), via MBTA.
"""
import csv,io,hashlib,json,datetime as dt,struct,requests
import pyarrow.parquet as pq
from park_arcgis_stream import OUT,ROOT
URL='https://performancedata.mbta.com/lamp/tableau/rail/LAMP_ALL_RT_fields.parquet'
DAYS={'2026-'+x for x in ('07-16','07-21','08-12','08-13','08-14','08-28','09-09','09-17','10-23','11-15','12-30')}
GREEN={'80071904','80071914','80072356','80072366','80072599','ADDED-1585210637'}
COLS='service_date route_id direction_id trip_id vehicle_id stop_id stop_sequence canonical_stop_sequence sync_stop_sequence previous_stop_id previous_stop_departure_sec stop_arrival_sec stop_departure_sec is_revenue stop_count static_trip_id_guess exact_static_trip_match travel_time_seconds dwell_time_seconds'.split()
class Blocks(io.RawIOBase):
    def __init__(self,size,lo,chunk,footer):
        self.size=size;self.pos=0
        self.buffers=[(0,b'PAR1'),(lo,chunk),(size-len(footer),footer)]
    def readable(self):return True
    def seekable(self):return True
    def tell(self):return self.pos
    def seek(self,p,w=0):
        self.pos=[0,self.pos,self.size][w]+p
        return self.pos
    def read(self,n=-1):
        p=self.pos
        if n<0:n=self.size-p
        end=min(self.size,p+n)
        for base,data in self.buffers:
            if base<=p and end<=base+len(data):
                self.pos=end
                return data[p-base:end-base]
        raise ValueError((p,end))
def get(block,etag=None):
    h={'Range':'bytes='+block,'Accept-Encoding':'identity'}
    if etag:h['If-Match']=etag
    with requests.get(URL,headers=h,stream=True,timeout=(8,30)) as r:
        if r.status_code!=206:raise ValueError('No public partial response for this version',r.status_code)
        if etag and r.headers['ETag']!=etag:raise ValueError('changed version')
        if int(r.headers.get('Content-Length',0))>11000000:raise ValueError('oversize')
        return r.content,r.headers
def metadata():
    p=OUT/'tableau-corridor-footer.bin';m=OUT/'tableau-corridor-meta.json'
    if p.exists() and m.exists():
        footer=p.read_bytes();meta=json.loads(m.read_text(encoding='utf8'))
    else:
        tail,h=get('-8')
        assert tail[-4:]==b'PAR1'
        n=struct.unpack('<I',tail[:4])[0]+8
        if n>8000000:raise ValueError('Check updated format')
        footer,h=get('-'+str(n),h['ETag'])
        meta=dict(url=URL,etag=h['ETag'],last_modified=h['Last-Modified'],bytes=h['Content-Range'].split('/')[-1])
        p.write_bytes(footer)
        m.write_text(json.dumps(meta,indent=2),encoding='utf8')
    assert footer[-4:]==b'PAR1' and struct.unpack('<I',footer[-8:-4])[0]+8<=len(footer)
    return footer,meta,pq.read_metadata(io.BytesIO(footer))
def main():
    OUT.mkdir(parents=True,exist_ok=True)
    footer,meta,md=metadata()
    size=int(meta['bytes'])
    ix=md.schema.names.index('service_date')
    groups=[]
    for i in range(md.num_row_groups):
        g=md.row_group(i)
        s=g.column(ix).statistics
        if s and s.has_min_max and any(str(s.min)<=d<=str(s.max) for d in DAYS):
            groups.append(i)
    def start(i):
        if i==md.num_row_groups:return size-struct.unpack('<I',footer[-8:-4])[0]-8
        c=md.row_group(i).column(0)
        return c.dictionary_page_offset or c.data_page_offset
    assert 0<len(groups)<=15 and 0<sum(start(i+1)-start(i) for i in groups)<40000000
    receipt=dict(source=meta,footer_sha256=hashlib.sha256(footer).hexdigest(),requested_days=sorted(DAYS),projections=[])
    for i in groups:
        g=md.row_group(i)
        lo=start(i);hi=start(i+1)-1
        dest=OUT/f'tableau-corridor-{i}.csv'
        if dest.exists() and dest.with_suffix('.json').exists():
            rec=json.loads(dest.with_suffix('.json').read_text(encoding='utf8'))
            assert rec['etag']==meta['etag'] and rec['projection_sha256']==hashlib.sha256(dest.read_bytes()).hexdigest()
            receipt['projections'].append(rec);continue
        raw,h=get(f'{lo}-{hi}',meta['etag'])
        assert h['Content-Range']==f'bytes {lo}-{hi}/{size}' and len(raw)==hi-lo+1
        blocks=Blocks(size,lo,raw,footer)
        pf=pq.ParquetFile(blocks,metadata=md,pre_buffer=False)
        selected=0;days=set()
        with dest.open('w',encoding='utf8',newline='') as f:
            w=csv.writer(f);w.writerow(COLS)
            for batch in pf.iter_batches(row_groups=[i],columns=COLS,batch_size=4096,use_threads=False):
                c=batch.to_pydict()
                for j,day in enumerate(c['service_date']):
                    day=day.isoformat()
                    if day not in DAYS:continue
                    trip=c['trip_id'][j];route=c['route_id'][j]
                    green=day=='2026-12-30' and route.startswith('Green-') and trip in GREEN
                    red=route=='Red' and c['direction_id'][j]==0 and (
                        c['stop_id'][j] in ('70075','70077','70079') or
                        day=='2026-12-30' and trip=='NONREV-1580854682' or
                        day=='2026-09-09' and trip=='ADDED-1584922777')
                    if not green and not red:continue
                    days.add(day)
                    w.writerow([c[k][j] for k in COLS]);selected+=1
        del pf,blocks
        rec=dict(etag=meta['etag'],time_utc=dt.datetime.now(dt.timezone.utc).isoformat(),
            days=sorted(days),row_group=i,group_rows=g.num_rows,byte_range=[lo,hi],
            chunk_sha256=hashlib.sha256(raw).hexdigest(),projection=dest.name,selected=selected,
            projection_sha256=hashlib.sha256(dest.read_bytes()).hexdigest())
        dest.with_suffix('.json').write_text(json.dumps(rec,indent=2),encoding='utf8')
        receipt['projections'].append(rec)
        print(i,days,selected,flush=True)
    (ROOT/'tableau-corridor-subset.json').write_text(json.dumps(receipt,indent=2),encoding='utf8')
if __name__=='__main__':main()
