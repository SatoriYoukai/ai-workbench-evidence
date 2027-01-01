"""Extract only the versions of two named MBTA notices.
Data provider: Massachusetts Department of Transportation (MassDOT), via MBTA.
Use the full alert cache previously downloaded by blue_alerts.py.
"""
from blue_alerts import ROOT,OUT,CACHE,sha,acquire
import duckdb,datetime as dt,json,argparse,requests
ARTICLES=['2026-09-18/mbta-continues','2026-10-16/mbta-continues','2026-10-18/mbta-orange-line','2026-10-30/red-line-reaches']
def main(fetch):
    meta=acquire(False)
    receipt={k:meta[k] for k in ('url','last_modified','sha256','bytes','retrieved_utc')}
    top=ROOT/'skip-notice-receipt.json'
    if top.exists():
        receipt['press']=json.loads(top.read_text(encoding='utf8')).get('press',[])
    c=duckdb.connect(config={'threads':1,'memory_limit':'96MB','preserve_insertion_order':False})
    c.execute("set timezone='America/New_York'")
    c.read_parquet(str(CACHE)).create_view('notices')
    def disp(field):return "strftime(to_timestamp("+field+"),'%Y-%m-%d %H:%M:%S')"
    sql=f"""with src as (
        select id,effect,effect_detail,cause,created_timestamp as created,
            last_modified_timestamp as edited,closed_timestamp as closed,
            "active_period.start_timestamp" as a,"active_period.end_timestamp" as b,
            "informed_entity.route_id" as route,"informed_entity.stop_id" as sid,
            "informed_entity.direction_id" as dr,
            "header_text.translation.text" as header,
            "description_text.translation.text" as details,
            "service_effect_text.translation.text" as impact
        from notices where id in ('1040306','1040920'))
        select id,effect,effect_detail,cause,{disp('created')} as created_et,
            {disp('edited')} as modified_et,{disp('closed')} as closed_et,{disp('a')} as start_et,{disp('b')} as end_et,
            string_agg(distinct route,',' order by route) as routes,
            string_agg(distinct sid,',' order by sid) as stops,
            string_agg(distinct cast(dr as varchar),',' order by cast(dr as varchar)) as directions,
            count(*) as raw_rows, header,details,impact
        from src group by all order by id,modified_et,closed_et,start_et,end_et,header"""
    p=ROOT/'skip-notice-versions.csv'
    c.execute(f"copy ({sql}) to '{p.as_posix()}' (format csv, header)")
    receipt['notice_versions_sha256']=sha(p)
    print(c.execute(f"select id,created_et,modified_et,closed_et,start_et,end_et,effect_detail,cause,routes,directions,raw_rows from ({sql})").fetchall())
    if fetch:
        links=json.loads((ROOT/'skip-press-list.json').read_text(encoding='utf8'))
        receipt['press']=[]
        for alias in ARTICLES:
            url=next(x for x in links if alias in x)
            path=ROOT/('skip-press-'+alias[:10]+'.html')
            if not path.exists():
                r=requests.get(url,timeout=(7,18))
                r.raise_for_status()
                assert len(r.content)<250000 and b'MBTA' in r.content
                with path.open('xb') as f:f.write(r.content)
            receipt['press'].append(dict(url=url,path=path.name,sha256=sha(path),bytes=path.stat().st_size))
    top.write_text(json.dumps(receipt,indent=2),encoding='utf8')
if __name__=='__main__':
    ap=argparse.ArgumentParser()
    ap.add_argument('--download-press',action='store_true')
    main(ap.parse_args().download_press)
