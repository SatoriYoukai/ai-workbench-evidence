"""Check the entire MBTA public LAMP alert archive for 14-19 Sep 2026 ET.
Do not require a route identifier. Include Blue stop & parent identifiers,
route-free network messages, matching text, open-ended and undated records,
withdrawal records, and explicitly show whether the id closed earlier.
Data provider: Massachusetts Department of Transportation (MassDOT), via MBTA.
"""
from park_arcgis_stream import ROOT,OUT
from read_alerts import URL
import datetime as dt,requests,hashlib,json,duckdb,csv,argparse
from zoneinfo import ZoneInfo
CACHE=OUT/'alerts-all-20270101.parquet'
META=ROOT/'blue-alerts-source.json'
ET=ZoneInfo('America/New_York')
START=int(dt.datetime(2026,9,14,tzinfo=ET).timestamp())
END=int(dt.datetime(2026,9,20,3,tzinfo=ET).timestamp())
def sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(256*1024),b''):h.update(b)
    return h.hexdigest()
def acquire(download):
    if CACHE.exists():
        meta=json.loads(META.read_text(encoding='utf8'))
        assert sha(CACHE)==meta['sha256']
        return meta
    if not download:raise ValueError('No local source, use --download to read the public alert archive')
    OUT.mkdir(parents=True,exist_ok=True)
    temp=CACHE.with_suffix('.part')
    with requests.get(URL,timeout=(6,45),stream=True) as r:
        r.raise_for_status()
        assert 0<int(r.headers['Content-Length'])<150000000
        with temp.open('wb') as f:
            for block in r.iter_content(chunk_size=262144):f.write(block)
        assert temp.stat().st_size==int(r.headers['Content-Length'])
        meta=dict(url=URL,etag=r.headers.get('ETag'),last_modified=r.headers.get('Last-Modified'),
            retrieved_utc=dt.datetime.now(dt.timezone.utc).isoformat(),
            sha256=sha(temp),bytes=temp.stat().st_size)
        temp.replace(CACHE)
        META.write_text(json.dumps(meta,indent=2),encoding='utf8')
    return meta
def main(download):
    meta=acquire(download)
    c=duckdb.connect(config={'threads':1,'memory_limit':'96MB','preserve_insertion_order':False})
    c.execute("set timezone='America/New_York'")
    c.execute("set temp_directory='"+str(OUT/'alerts-duck-temp').replace(chr(92),'/')+"'")
    c.read_parquet(str(CACHE)).create_view('src')
    c.read_parquet(str(ROOT/'stops-2026.parquet')).create_view('gtfs')
    c.execute("""create temp table blue_ids as
      with blue as (select distinct stop_id,parent_station from gtfs where stop_id in
        ('70038','70039','70040','70041','70042','70043','70044','70045','70046',
         '70047','70048','70049','70050','70051','70052','70053','70054','70055','70056',
         '70057','70058','70059','70060','70838'))
      select stop_id from blue union select parent_station from blue
      union select stop_id from gtfs where parent_station in (select parent_station from blue)""")
    meta['rows_scanned'],meta['without_route'],meta['without_start'],meta['without_end']=c.execute("""
       select count(*),count(*) filter(where "informed_entity.route_id" is null),
          count(*) filter(where "active_period.start_timestamp" is null),count(*) filter(where "active_period.end_timestamp" is null)
       from src""").fetchone()
    c.execute("""create temp table ends as
       select id,max(closed_timestamp) as final_close,max(last_modified_timestamp) as last_update
       from src group by id""")
    c.execute(f"""create temp table candidates as select id,effect,effect_detail,cause,severity,
        "header_text.translation.text" as title,"description_text.translation.text" as details,
        "service_effect_text.translation.text" as impact,created_timestamp as created,
        last_modified_timestamp as edited,closed_timestamp as closed,
        "active_period.start_timestamp" as a,"active_period.end_timestamp" as b,
        "informed_entity.route_id" as route,"informed_entity.route_type" as rtype,
        "informed_entity.stop_id" as sid,"informed_entity.direction_id" as dr,
        "informed_entity.facility_id" as facility from src where
        ("active_period.start_timestamp" is null or "active_period.start_timestamp"<{END}) and
        ("active_period.end_timestamp" is null or "active_period.end_timestamp">{START}) and
        (created_timestamp is null or created_timestamp<{END})
        and (closed_timestamp is null or closed_timestamp>={START})""")
    meta['all_date_candidate_rows']=c.execute('select count(*) from candidates').fetchone()[0]
    c.execute(f"""create temp table selected as
      with open_ids as (
        select c.*,e.final_close,e.last_update,
          coalesce(regexp_matches(concat_ws(' ',c.title,c.details,c.impact),
          'Blue Line|Wood Island|Airport|Orient Heights|Wonderland|Maverick|Suffolk Downs|Beachmont','i'),false) as text_match,
          coalesce(c.sid in (select stop_id from blue_ids),false) as station_match,
          coalesce(c.sid in ('70047','70048','70049','70050','place-wimnl','place-aport'),false) as direct_station,
          coalesce(regexp_matches(concat_ws(' ',c.title,c.details,c.impact),'Wood Island|Airport','i'),false) as direct_text
        from candidates c join ends e using(id)
        where (e.final_close is null or e.final_close>={START} or e.last_update>e.final_close)
      )
      select * from open_ids where route='Blue' or text_match or station_match
        or (route is null and sid is null and (rtype is null or rtype=1))
      """)
    meta['date_bounds_boston']=['2026-09-14 00:00:00','2026-09-20 03:00:00']
    meta['candidates'],meta['candidate_ids'],meta['without_route_candidates'],meta['station_only_candidates'],meta['direct_stop_no_route']=c.execute("""
        select count(*),count(distinct id),count(*) filter(where route is null),
            count(*) filter(where route is null and station_match),
            count(*) filter(where route is null and direct_station) from selected""").fetchone()
    def display(t):return f"strftime(to_timestamp({t}), '%Y-%m-%d %H:%M:%S')"
    joined=f"""select id,effect,effect_detail,cause,
        {display('created')} as created_et,{display('edited')} as edited_et,
        {display('a')} as starts_et,{display('b')} as ends_et,
        {display('final_close')} as last_close_et,
        string_agg(distinct route,',' order by route) as routes,
        string_agg(distinct sid,',' order by sid) as stop_ids,
        count(*) filter(where route is null) as no_route_rows,
        bool_or(direct_station) as direct_station,bool_or(direct_text) as direct_text,
        bool_or(text_match) as text_match,any_value(title) as title,any_value(details) as details,
        any_value(impact) as impact
        from selected group by id,effect,effect_detail,cause,created,edited,a,b,final_close
        order by edited, id"""
    def save(q,path):
        res=c.execute(q)
        with path.open('w',encoding='utf8',newline='') as f:
            w=csv.writer(f);w.writerow([x[0] for x in res.description])
            while rows:=res.fetchmany(1024):w.writerows(rows)
    save(joined,OUT/'blue-alerts-all-candidates.csv')
    save(f"""select * exclude(details,impact) from ({joined}) where
       direct_station or direct_text or (contains(routes,'Blue') and effect!='ACCESSIBILITY_ISSUE')""",ROOT/'blue-alerts-selected.csv')
    save(f"""select id, effect_detail,min({display('created_timestamp')}) as created_et,
        max({display('closed_timestamp')}) as closed_et,min({display('"active_period.start_timestamp"')}) as first_start,
        max({display('"active_period.end_timestamp"')}) as last_end,
        count(*) filter(where "informed_entity.route_id" is null) as route_missing,
        any_value("header_text.translation.text") as title
        from src where (regexp_matches(concat_ws(' ',"header_text.translation.text","description_text.translation.text",
            "service_effect_text.translation.text"),'Wood Island','i') or
            "informed_entity.stop_id" in ('70049','70050','place-wimnl') or
            "informed_entity.stop_id" in (select stop_id from gtfs where parent_station='place-wimnl'))
            and created_timestamp>=epoch(timestamp '2026-08-20 04:00:00') and created_timestamp<=epoch(timestamp '2026-09-22 04:00:00')
            group by 1,2 order by 1""", ROOT/'blue-alerts-wood-context.csv')
    meta['wood_context_sha256']=sha(ROOT/'blue-alerts-wood-context.csv')
    meta['all_candidates_sha256']=sha(OUT/'blue-alerts-all-candidates.csv')
    meta['selected_sha256']=sha(ROOT/'blue-alerts-selected.csv')
    META.write_text(json.dumps(meta,indent=2),encoding='utf8')
    print(json.dumps(meta),flush=True)
    c.close()
if __name__=='__main__':
    ap=argparse.ArgumentParser();ap.add_argument('--download',action='store_true')
    main(ap.parse_args().download)
