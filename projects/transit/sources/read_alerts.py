"""Read the part of the public MBTA alert archive with finite start dates near 2026.
Not an as-of feed. A missing alert here does not demonstrate normal service.
Data provided by the Massachusetts Department of Transportation (MassDOT) via MBTA LAMP.
"""
import datetime as dt
from pathlib import Path
import json, io, struct, hashlib
import requests, pyarrow.parquet as pq, duckdb

ROOT=Path(__file__).resolve().parent
URL='https://performancedata.mbta.com/lamp/tableau/alerts/LAMP_RT_ALERTS.parquet'
t0=int(dt.datetime(2025,12,1,tzinfo=dt.timezone.utc).timestamp())
t1=int(dt.datetime(2027,1,1,8,tzinfo=dt.timezone.utc).timestamp())
def get(block, etag=None):
    h={'Range':'bytes='+block}
    if etag: h['If-Match']=etag
    with requests.get(URL,headers=h,stream=True,timeout=35) as r:
        r.raise_for_status()
        assert r.status_code==206, 'server did not return partial content'
        return r.content,r.headers
def main():
    footer,h=get('-1048576')
    assert footer[-4:]==b'PAR1' and struct.unpack('<I',footer[-8:-4])[0]+8<=len(footer)
    md=pq.read_metadata(io.BytesIO(footer))
    ix=md.schema.names.index('active_period.start_timestamp')
    selected=[i for i in range(md.num_row_groups)
      if (s:=md.row_group(i).column(ix).statistics) and s.has_min_max and s.min<t1 and s.max>=t0]
    assert selected and selected==list(range(selected[0],selected[-1]+1))
    def start(index):
        col=md.row_group(index).column(0)
        return col.dictionary_page_offset or col.data_page_offset
    lo,hi=start(selected[0]),start(selected[-1]+1)-1
    assert 0<hi-lo<30_000_000
    chunk,bh=get(f'{lo}-{hi}',h['ETag'])
    assert h['ETag']==bh['ETag'] and len(chunk)==hi-lo+1
    class Blocks(io.RawIOBase):
        def __init__(self):
            self.size=int(h['Content-Range'].split('/')[-1]);self.pos=0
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
            for base,data in [(0,b'PAR1'),(lo,chunk),(self.size-len(footer),footer)]:
                if base<=p and end<=base+len(data):
                    self.pos=end
                    return data[p-base:end-base]
            raise ValueError((p,end))
    parquet=pq.ParquetFile(Blocks(),metadata=md,pre_buffer=False)
    columns=['id','effect','effect_detail','cause','header_text.translation.text','active_period.start_timestamp','active_period.end_timestamp','created_timestamp','last_modified_timestamp','closed_timestamp','informed_entity.route_id','informed_entity.direction_id','informed_entity.stop_id','informed_entity.facility_id']
    con=duckdb.connect(config={'threads':1,'memory_limit':'96MB','preserve_insertion_order':False})
    con.execute("SET TimeZone='America/New_York'")
    for i in selected:
        block=parquet.read_row_group(i,columns=columns,use_threads=False)
        con.register('blk',block)
        con.execute("""CREATE TABLE IF NOT EXISTS subset AS SELECT * FROM blk LIMIT 0""")
        con.execute("""INSERT INTO subset SELECT * FROM blk WHERE
         "informed_entity.route_id" IN ('Blue','Red','Orange','Green','Green-B','Green-C','Green-D','Green-E') OR
         "informed_entity.stop_id" in ('place-aport','place-mvbcl','place-aqucl','place-state','place-gover','place-dwnxg','place-pktrm','place-sstat','place-north','place-haecl','70041','70039','70078','70076','70023','70021','70025','70027','70200','70201','70203','70205')""")
        con.unregister('blk')
    con.execute("""CREATE VIEW detail AS SELECT DISTINCT id,effect,effect_detail,cause, 
        "header_text.translation.text" AS header,
        "active_period.start_timestamp" AS start_s, "active_period.end_timestamp" AS end_s,
        "informed_entity.route_id" AS route, "informed_entity.direction_id" AS direction_id,
        "informed_entity.stop_id" AS stop_id, "informed_entity.facility_id" AS facility_id,
        created_timestamp,last_modified_timestamp,closed_timestamp FROM subset
        WHERE "active_period.start_timestamp" < 1798790400 AND ("active_period.end_timestamp" >= 1767225600 OR "active_period.end_timestamp" IS NULL)""")
    con.execute("COPY (SELECT * FROM detail ORDER BY start_s,id,route,stop_id,direction_id) TO 'alerts-relevant-2026.parquet' (FORMAT PARQUET,COMPRESSION ZSTD)")
    print(con.execute('SELECT effect,effect_detail,count(distinct id),count(*) FROM detail GROUP BY ALL ORDER BY 4 DESC').fetchall())
    con.execute("""COPY (SELECT id, effect, effect_detail, string_agg(distinct route,',' order by route) AS routes,
        strftime(to_timestamp(start_s),'%Y-%m-%d %H:%M:%S %z') AS start_boston,
        strftime(to_timestamp(end_s),'%Y-%m-%d %H:%M:%S %z') AS end_boston,
        header FROM detail 
        WHERE effect IN ('NO_SERVICE','DETOUR','STOP_MOVED','REDUCED_SERVICE','MODIFIED_SERVICE')
            OR effect_detail IN ('SHUTTLE','STATION_CLOSURE','SUSPENSION','STOP_CLOSURE','SERVICE_CHANGE')
        GROUP BY id,effect,effect_detail,start_s,end_s,header ORDER BY start_s,id)
        TO 'alerts-screen-2026.csv' (HEADER)""")
    print(con.execute("""SELECT DISTINCT id,effect,effect_detail,header, to_timestamp(start_s),to_timestamp(end_s) FROM detail WHERE route='Blue' AND start_s < 1797386400 AND (end_s>1797354000 or end_s is null) limit 15""").fetchall())
    meta=dict(url=URL,retrieved_utc=dt.datetime.now(dt.timezone.utc).isoformat(),last_modified=h['Last-Modified'],etag=h['ETag'],
        groups=selected, byte_range=[lo,hi], chunk_sha256=hashlib.sha256(chunk).hexdigest(), footer_last_MiB_sha256=hashlib.sha256(footer).hexdigest())
    (ROOT/'alerts-download.json').write_text(json.dumps(meta,indent=2),encoding='utf-8')
if __name__=='__main__':
    import os
    os.chdir(ROOT)
    main()
