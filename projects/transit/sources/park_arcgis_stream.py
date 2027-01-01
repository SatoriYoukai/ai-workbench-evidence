"""Finite single-threaded read of public ArcGIS MBTA Rapid Transit Events 2026.

Download only ZIP directory + 2026 heavy-rail members by byte range. Keep
Red south at 70075, with event times including NA. Reuse the validated August
subset from check_arcgis.py when available. Data provided by Massachusetts
Department of Transportation (MassDOT) via MBTA, ArcGIS item marked CC0.
"""
from pathlib import Path
import argparse, csv, datetime as dt, hashlib, io, json, os, re, struct, zipfile, zlib
import requests
ROOT=Path(__file__).resolve().parent
CACHE=Path(os.environ.get('MBTA_TRANSIT_CACHE',ROOT.parent/'inputs'))
OUT=CACHE/'sources'
URL='https://www.arcgis.com/sharing/rest/content/items/a6d2a50d28fc43d8a4f86f73085d17b0/data'
FIELDS=['service_date','stop_id','trip_id','direction_id','event_type','event_time','event_time_sec']
def fetch(block,etag=None):
    headers={'Range':'bytes='+block,'Accept-Encoding':'identity'}
    if etag:headers['If-Match']=etag
    r=requests.get(URL,headers=headers,stream=True,timeout=(8,60))
    if r.status_code!=206 or etag and etag!=r.headers.get('ETag'):
        r.close()
        raise RuntimeError('Public ZIP version changed or byte-range reads not available')
    return r

def member_lines(r,info,fingerprint):
    d=zlib.decompressobj(-zlib.MAX_WBITS)
    crc=n=0
    def take(n):
        b=r.raw.read(n)
        if len(b)!=n:raise EOFError('Truncated HTTP range')
        fingerprint.update(b)
        return b
    hdr=take(30)
    if hdr[:4]!=b'PK\x03\x04' or info.compress_type!=zipfile.ZIP_DEFLATED:raise ValueError('Unsupported format')
    nname,nextra=struct.unpack_from('<HH',hdr,26)
    if take(nname).decode('utf8')!=info.filename:raise ValueError('Unexpected member')
    take(nextra)
    tail=b''
    remaining=info.compress_size
    while remaining:
        blk=take(min(65536,remaining));remaining-=len(blk)
        raw=d.decompress(blk)
        n+=len(raw);crc=zlib.crc32(raw,crc)
        parts=(tail+raw).split(b'\n')
        tail=parts.pop()
        for part in parts:yield part.decode('utf-8-sig')+'\n'
    if tail:yield tail.decode('utf8')
    if not d.eof or crc!=info.CRC or n!=info.file_size:raise ValueError('Unverified ZIP member')
    trailer=r.raw.read()
    if len(trailer)>2048:raise ValueError('Unexpected trailing file')
    fingerprint.update(trailer)

def run(months):
    OUT.mkdir(parents=True,exist_ok=True)
    with fetch('-65536') as r:
        end=r.content
        size=int(r.headers['Content-Range'].split('/')[-1])
        etag=r.headers['ETag']
        modified=r.headers.get('Last-Modified')
    z=zipfile.ZipFile(io.BytesIO(end))
    names=[i.filename for i in z.infolist() if re.fullmatch('Events_2026/2026-.._HREvents.csv',i.filename)]
    records={'url':URL,'etag':etag,'modified':modified,'heavy_members':names,'archive_bytes':size}
    (OUT/'arcgis-directory.json').write_text(json.dumps(records,indent=2),encoding='utf8')
    for month in months:
        prefix=f'2026-{month:02d}'
        name='Events_2026/'+prefix+'_HREvents.csv'
        if name not in names:print('No published member:',name,flush=True);continue
        info=z.getinfo(name)
        offset=info.header_offset+size-len(end)
        limit=min([other.header_offset+size-len(end) for other in z.infolist() if other.header_offset>info.header_offset] + [z.start_dir+size-len(end)])
        if not 0<limit-offset<26000000:raise ValueError('oversize')
        dest=OUT/(prefix+'-ArcGIS-Park.csv')
        receipt=dest.with_suffix('.json')
        if receipt.exists() and dest.exists():
            old=json.loads(receipt.read_text(encoding='utf8'))
            if old['etag']==etag and hashlib.sha256(dest.read_bytes()).hexdigest()==old['projection_sha256']:
                print('Already checked',prefix,flush=True);continue
            raise ValueError('Local cache differs, preserve current files')
        if month==8 and (ROOT/'aug-arcgis-subset.json').exists() and (ROOT/'aug-arcgis-park.csv').exists():
            meta=json.loads((ROOT/'aug-arcgis-subset.json').read_text(encoding='utf8'))
            if meta['etag']!=etag or meta['crc32']!=f'{info.CRC:08X}':raise ValueError('August version changed')
            dest.write_bytes((ROOT/'aug-arcgis-park.csv').read_bytes())
            meta['row_count']=sum(1 for row in dest.open('r',encoding='utf8'))-1
            meta.pop('examples',None)
            meta['reused']='aug-arcgis-park.csv'
        else:
            sha=hashlib.sha256()
            total_rows=kept=0
            temp=dest.with_suffix('.part')
            with fetch(f'{offset}-{limit-1}',etag) as r,temp.open('w',encoding='utf8',newline='') as stream:
                if r.headers.get('Content-Range')!=f'bytes {offset}-{limit-1}/{size}':raise ValueError('Bad HTTP range')
                reader=csv.reader(member_lines(r,info,sha))
                columns=next(reader); indexes=[columns.index(k) for k in FIELDS]
                route=columns.index('route_id');stop=columns.index('stop_id')
                w=csv.writer(stream);w.writerow(FIELDS)
                for row in reader:
                    if not row:continue
                    total_rows+=1
                    if row[stop]!='70075' or row[route]!='Red':continue
                    if row[columns.index('direction_id')]!='0':raise ValueError('Check platform and direction')
                    w.writerow([row[i] for i in indexes])
                    kept+=1
            if not kept:raise ValueError('No rows')
            temp.replace(dest)
            meta=dict(source=URL,entry=name,time_utc=dt.datetime.now(dt.timezone.utc).isoformat(),
                 compressed_bytes=info.compress_size,file_bytes=info.file_size,crc32=f'{info.CRC:08X}',
                 byte_range=[offset,limit-1],compressed_block_sha256=sha.hexdigest(),last_modified=modified,
                 etag=etag,row_count=kept,heavy_rail_rows=total_rows)
        meta['projection_sha256']=hashlib.sha256(dest.read_bytes()).hexdigest()
        receipt.write_text(json.dumps(meta,indent=2),encoding='utf8')
        print('Verified',name,meta['row_count'],'rows',flush=True)
if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('months',type=int,nargs='*',default=[8,7,9,10,11,1,2,3,4,5,6])
    run(ap.parse_args().months)
