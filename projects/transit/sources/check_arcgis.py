"""Read only the August heavy-rail member of the public MBTA ArcGIS ZIP.
The ArcGIS documentation states it is also based on LAMP, NOT an independent source.
Data provided by Massachusetts Department of Transportation (MassDOT), via MBTA.
"""
import csv,io,zipfile,requests,hashlib,datetime as dt,json
from pathlib import Path
from collections import Counter
URL='https://www.arcgis.com/sharing/rest/content/items/a6d2a50d28fc43d8a4f86f73085d17b0/data'
NAME='Events_2026/2026-08_HREvents.csv'
ROOT=Path(__file__).resolve().parent
def get(block):
    with requests.get(URL,headers={'Range':'bytes='+block},stream=True,timeout=(6,35)) as r:
        if r.status_code!=206:raise ValueError('Range access unavailable')
        return r.content,r.headers
def main():
    end,h=get('-65536')
    size=int(h['Content-Range'].split('/')[-1])
    z=zipfile.ZipFile(io.BytesIO(end))
    info=z.getinfo(NAME)
    offset=info.header_offset+size-len(end)
    limit=min(other.header_offset+size-len(end) for other in z.infolist() if other.header_offset>info.header_offset)
    if not 0<limit-offset<26000000:raise ValueError('oversize')
    blk,bh=get(f'{offset}-{limit-1}')
    assert len(blk)==limit-offset and bh.get('ETag')==h.get('ETag')
    info.header_offset=0
    if hasattr(info,'_end_offset'):info._end_offset=len(blk)
    z.fp=io.BytesIO(blk)
    counts=Counter();nonnull=Counter();example=[];park=[]
    with z.open(info) as f:
        reader=csv.DictReader(io.TextIOWrapper(f,encoding='utf-8-sig',newline=''))
        print(reader.fieldnames,flush=True)
        for row in reader:
            if row['route_id']!='Red' or row['stop_id'] not in {'70075','70077','70079','70076','70074','70072'}:continue
            k=(row['service_date'],row['stop_id'],row['event_type'])
            counts[k]+=1
            usable=row['event_time'] not in ('NA','') and row['event_time_sec'] not in ('NA','')
            if usable:nonnull[k]+=1
            if row['stop_id']=='70075':
                park.append([row[k] for k in ('service_date','stop_id','trip_id','direction_id','event_type','event_time','event_time_sec')])
            if row['trip_id'] in ('76734386','76734694','76734392') and ('08-13' in row['service_date'] or '8/13' in row['service_date']):
                example.append({k:row[k] for k in ['service_date','route_id','direction_id','trip_id','stop_id','event_type','event_time','event_time_sec']})
    with (ROOT/'aug-arcgis-counts.csv').open('w',newline='',encoding='utf8') as f:
        w=csv.writer(f);w.writerow(['service_date','stop_id','arr_rows','dep_rows','timed_arr','timed_dep'])
        for date,stop in sorted({(x,y) for x,y,z in counts}):
            w.writerow([date,stop,counts[(date,stop,'ARR')],counts[(date,stop,'DEP')],nonnull[(date,stop,'ARR')],nonnull[(date,stop,'DEP')]])
    with (ROOT/'aug-arcgis-park.csv').open('w',newline='',encoding='utf8') as f:
        w=csv.writer(f);w.writerow(['service_date','stop_id','trip_id','direction_id','event_type','event_time','event_time_sec'])
        w.writerows(sorted(park))
    print(len(park),'Park Street rows',flush=True)
    metadata=dict(source=URL,entry=NAME,time_utc=dt.datetime.now(dt.timezone.utc).isoformat(),
                  compressed_bytes=info.compress_size,file_bytes=info.file_size,crc32=f'{info.CRC:08X}',
                  byte_range=[offset,limit-1],compressed_block_sha256=hashlib.sha256(blk).hexdigest(),
                  last_modified=bh.get('Last-Modified'),etag=bh.get('ETag'),examples=example)
    (ROOT/'aug-arcgis-subset.json').write_text(json.dumps(metadata,ensure_ascii=False,indent=2),encoding='utf8')
if __name__=='__main__':main()

