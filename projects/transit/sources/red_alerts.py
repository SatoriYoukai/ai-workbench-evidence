"""Re-screen the existing local all-route public MBTA archive for 13 Aug.
The complete file also covers alerts without a declared route. No network.
Data provider: Massachusetts Department of Transportation (MassDOT), via MBTA.
"""
from blue_alerts import ROOT,OUT,ET,CACHE,sha,acquire
from park_arcgis_stream import CACHE as DAILY
import duckdb,datetime as dt,json
FROM=dt.datetime(2026,8,13,tzinfo=ET)
TO=dt.datetime(2026,8,14,3,tzinfo=ET)
def main():
    meta=acquire(False)
    receipt={k:meta[k] for k in ('url','sha256','last_modified','bytes','rows_scanned','without_route')}
    receipt.update(start_boston=FROM.isoformat(),end_boston=TO.isoformat())
    c=duckdb.connect(config={'threads':1,'memory_limit':'96MB','preserve_insertion_order':False})
    c.execute("set timezone='America/New_York'")
    c.execute("set temp_directory='"+str(OUT/'alerts-duck-temp').replace(chr(92),'/')+"'")
    c.read_parquet(str(CACHE)).create_view('alerts')
    c.read_parquet(str(ROOT/'stops-2026.parquet')).create_view('gtfs')
    c.execute("""create temp table red_ids as with parents as (
        select distinct parent_station from gtfs where stop_id in ('70075','70076','70077','70078','70079','70080'))
        select parent_station as sid from parents union select distinct stop_id from gtfs
        where parent_station in (select * from parents)""")
    c.execute("""create temp table ends as select id, max(closed_timestamp) as last_closed,
        max(last_modified_timestamp) as last_update from alerts group by id""")
    c.execute(f"""create temp table windows as select id,effect,effect_detail,cause,
        "header_text.translation.text" as title,"description_text.translation.text" as details,
        "service_effect_text.translation.text" impact, created_timestamp created,
        last_modified_timestamp edited,closed_timestamp closed,"active_period.start_timestamp" a,
        "active_period.end_timestamp" b,"informed_entity.route_id" route,
        "informed_entity.route_type" rtype,"informed_entity.stop_id" sid,
        "informed_entity.direction_id" dr,"informed_entity.facility_id" facility
        from alerts where ("active_period.start_timestamp" is null or "active_period.start_timestamp"<{int(TO.timestamp())})
        and ("active_period.end_timestamp" is null or "active_period.end_timestamp">{int(FROM.timestamp())})
        and (created_timestamp is null or created_timestamp<{int(TO.timestamp())})
        and (closed_timestamp is null or closed_timestamp>={int(FROM.timestamp())})""")
    c.execute(f"""create temp table candidate as with v as (
        select w.*, e.last_closed,e.last_update,coalesce(w.sid in (select sid from red_ids),false) as station,
        coalesce(regexp_matches(concat_ws(' ',w.title,w.details,w.impact),
        'Red Line|Park Street|Park St[. ]|Downtown Crossing|South Station|Winter Street|Winter St[. ]','i'),false) as text_match
        from windows w inner join ends e using(id)
        where last_closed is null or last_closed>={int(FROM.timestamp())} or last_update>last_closed)
        select * from v where route='Red' or station or text_match or
          (route is null and sid is null and (rtype is null or rtype=1))""")
    receipt['date_candidates']=c.execute('select count(*) from windows').fetchone()[0]
    receipt['selected'],receipt['ids'],receipt['selected_no_route'],receipt['selected_no_route_station']=c.execute(
        "select count(*),count(distinct id),count(*) filter(where route is null),count(*) filter(where route is null and station) from candidate").fetchone()
    def display(col):return f"strftime(to_timestamp({col}),'%Y-%m-%d %H:%M:%S')"
    base=f"""select id,effect,effect_detail,cause,{display('created')} as created_et,
        {display('edited')} as edited_et,{display('a')} as start_et,{display('b')} as end_et,
        {display('last_closed')} as last_closed_et, bool_or(station) as target_station,
        bool_or(route is null) as includes_no_route,
        string_agg(distinct route,',' order by route) as routes,
        string_agg(distinct sid,',' order by sid) as stops, title from candidate
        group by all order by id, edited_et,start_et, end_et, title"""
    def dump(query,path):
        c.execute("copy ("+query+") to '"+path.as_posix()+"' (format csv,header)")
        return sha(path)
    receipt['all_candidates_sha256']=dump(base,OUT/'red-alerts-all-candidates.csv')
    receipt['red_and_station_sha256']=dump(f"select * from ({base}) where target_station or includes_no_route or regexp_matches(routes,'(^|,)Red(,|$)') or regexp_matches(title,'Red Line|Park Street|Downtown Crossing|Winter Street','i') order by id,edited_et,start_et,end_et,title",ROOT/'red-alerts-selected.csv')
    receipt['timed_versions_sha256']=dump(f"""with v as (
        select id,effect_detail,created_timestamp created,last_modified_timestamp edited,
         "active_period.start_timestamp" a,"active_period.end_timestamp" b,
         "header_text.translation.text" as title from alerts
         where id in ('1026036','1024448','1027439','1027463','1039320','1039322','1045514'))
        select distinct id,effect_detail,{display('created')} created_et,{display('edited')} edited_et,
            {display('a')} start_et,{display('b')} end_et,title from v
            where a is not null order by id,edited_et,start_et,end_et,title""",ROOT/'red-alerts-timed-versions.csv')
    daily_files=[DAILY/f'2026-08-{d:02d}-subway-on-time-performance-v1.parquet' for d in range(7,18)]
    if all(p.exists() for p in daily_files):
        c.read_parquet([str(p) for p in daily_files]).create_view('days')
        receipt['august_park_service_sha256']=dump("""select service_date,count(*) as total_rows,
            count(*) filter(where stop_id='70200' and direction_id=1 and starts_with(route_id,'Green-')) as green_east_records,
            count(stop_timestamp) filter(where stop_id='70200' and direction_id=1 and starts_with(route_id,'Green-')) as green_east_arrivals,
            count(*) filter(where stop_id='70075' and direction_id=0 and route_id='Red') as red_south_records,
            count(stop_timestamp) filter(where stop_id='70075' and direction_id=0 and route_id='Red') as red_south_arrivals
            from days group by 1 order by 1""",ROOT/'red-august-service.csv')
    (ROOT/'red-alerts-source.json').write_text(json.dumps(receipt,indent=2),encoding='utf8')
    print(json.dumps(receipt))
if __name__=='__main__':main()
