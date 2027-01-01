"""Audit Park Street and Winter St Concourse in 2026 independent GTFS tables.
Data provided by Massachusetts Department of Transportation (MassDOT), via MBTA.
Service availability here means published schedules only, not operation or boarding.
"""
import calendar, csv, datetime as dt, hashlib, json, os, sys
from pathlib import Path
from collections import defaultdict
import duckdb

ROOT=Path(__file__).resolve().parent
os.chdir(ROOT)
GTFS=Path(sys.argv[1] if len(sys.argv)>1 else '../inputs/gtfs').resolve()
con=duckdb.connect(config={'threads':1,'memory_limit':'96MB','preserve_insertion_order':False})
def records(sql):
    c=con.execute(sql)
    keys=[desc[0] for desc in c.description]
    return [dict(zip(keys,r)) for r in c.fetchall()]
def store(name,data):
    with Path(name).open('w',encoding='utf-8',newline='') as f:
        w=csv.DictWriter(f,list(data[0]));w.writeheader();w.writerows(data)
def by_date(data,field,k,d):
    a=[r for r in data if r[field]==k and r['gtfs_active_date']<=d<=r['gtfs_end_date']]
    if len(a)!=1:raise ValueError((field,k,d,a))
    return a[0]
def file_sha(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for chunk in iter(lambda:f.read(524288),b''):h.update(chunk)
    return h.hexdigest()
stops=['70200','70075','70077','70079','70076','70074','70072']
platforms=records(f"""SELECT stop_id,stop_name,stop_desc,level_id,location_type,gtfs_active_date,gtfs_end_date
 FROM 'stops-2026.parquet' WHERE stop_id IN {tuple(stops)} ORDER BY 1,6""")
transfers=records("""SELECT * FROM 'transfers-2026.parquet' WHERE from_stop_id='70200' AND to_stop_id IN ('70075','70077')
 AND from_trip_id IS NULL AND to_trip_id IS NULL ORDER BY 2,11""")
spec={'70075':('pktrm-109','pktrm-085','pktrm-019'),'70077':('pktrm-101','dwnxg-385','dwnxg-018','dwnxg-354','dwnxg-177')}
expect={'70075':(43,90,133,1,122),'70077':(232,90,322,2,None)}
path_ids=tuple(k for steps in spec.values() for k in steps)
paths=records(f"""SELECT pathway_id,from_stop_id,to_stop_id,pathway_mode,pathway_name,signposted_as,stair_count,length,
             traversal_time,gtfs_active_date,gtfs_end_date FROM 'pathways-2026.parquet'
             WHERE pathway_id in {path_ids} ORDER BY 1,10""")
nodes=tuple(sorted(set([edge[k] for edge in paths for k in ['from_stop_id','to_stop_id']])))
node_data=records(f"""SELECT stop_id,stop_name,parent_station,location_type,gtfs_active_date,gtfs_end_date FROM
             'stops-2026.parquet' WHERE stop_id in {nodes} ORDER BY 1,5""")
store('park-platforms.csv',platforms)
store('park-transfers.csv',transfers)
for edge in paths:
    dst=next(d for d in spec if edge['pathway_id'] in spec[d])
    edge.update(destination=dst,step=1+spec[dst].index(edge['pathway_id']))
store('park-paths.csv',sorted(paths,key=lambda r:(r['destination'],r['step'],r['gtfs_active_date'])))
detailed=[]
days=[]
for i in range(365):
    date=dt.date(2026,1,1)+dt.timedelta(days=i)
    d=int(date.strftime('%Y%m%d'))
    days.append((d,date.isoweekday()))
    for st in stops:assert by_date(platforms,'stop_id',st,d)['location_type']==0
    for node in nodes:by_date(node_data,'stop_id',node,d)
    for target,sequence in spec.items():
        xfer=by_date(transfers,'to_stop_id',target,d)
        assert xfer['transfer_type']==2
        assert tuple(xfer[k] for k in ('min_walk_time','suggested_buffer_time','min_transfer_time','wheelchair_transfer','min_wheelchair_time'))==expect[target]
        edges=[by_date(paths,'pathway_id',step,d) for step in sequence]
        p='70200'
        for e in edges:
            assert e['pathway_mode'] in (1,2) and p==e['from_stop_id']
            p=e['to_stop_id']
        assert p==target
        detailed.append(dict(date=d,quarter=(date.month-1)//3+1,from_stop_id='70200',to_stop_id=target,
            walk_s=xfer['min_walk_time'],buffer_s=xfer['suggested_buffer_time'],transfer_s=xfer['min_transfer_time'],
            wheelchair=xfer['wheelchair_transfer'],label_from_green=edges[0]['signposted_as'],
            signed_stairs=sum(e['stair_count'] or 0 for e in edges),
            walking_segments_m=round(sum(e['length'] or 0 for e in edges if e['pathway_mode']==1),5),
            path='>'.join(sequence)))
store('park-daily-check.csv',detailed)
print('Verified paths on all days',len(detailed))
for n in ('trips','calendar','calendar_dates','stop_times'):
    file=(GTFS/(n+'.parquet')).as_posix().replace("'","''")
    con.execute(f"CREATE VIEW {n}_src AS SELECT * FROM '{file}'")
con.execute("CREATE TABLE days(d INT,dow INT)")
con.executemany("INSERT INTO days VALUES (?,?)",days)
con.execute("""CREATE TEMP TABLE red_trips AS SELECT trip_id,service_id,direction_id,gtfs_active_date,gtfs_end_date FROM trips_src WHERE route_id='Red'""")
con.execute("""CREATE TEMP TABLE red_svc AS WITH base AS (
 SELECT DISTINCT d,service_id FROM days JOIN calendar_src ON d BETWEEN gtfs_active_date AND gtfs_end_date AND d BETWEEN start_date AND end_date
 WHERE CASE dow WHEN 1 THEN monday WHEN 2 THEN tuesday WHEN 3 THEN wednesday WHEN 4 THEN thursday WHEN 5 THEN friday WHEN 6 THEN saturday ELSE sunday END=1
 AND service_id IN (SELECT service_id FROM red_trips)),
 excepts AS (SELECT DISTINCT d,service_id,exception_type FROM days JOIN calendar_dates_src ON d=date AND d BETWEEN gtfs_active_date AND gtfs_end_date)
 SELECT d,service_id FROM base EXCEPT SELECT d,service_id FROM excepts WHERE exception_type=2
 UNION SELECT d,service_id FROM excepts WHERE exception_type=1""")
con.execute(f"""CREATE TEMP TABLE red_stations AS SELECT stop_id,trip_id,stop_sequence,pickup_type,drop_off_type,gtfs_active_date,gtfs_end_date
 FROM stop_times_src WHERE stop_id in {tuple(stops[1:])}""")
daily=records("""WITH sub AS (
 SELECT d,t.trip_id,t.direction_id,s.stop_id,s.stop_sequence,s.pickup_type,s.drop_off_type
 FROM red_trips t JOIN red_svc x ON t.service_id=x.service_id AND x.d BETWEEN t.gtfs_active_date AND t.gtfs_end_date
 JOIN red_stations s ON t.trip_id=s.trip_id AND x.d BETWEEN s.gtfs_active_date AND s.gtfs_end_date),
 triple AS (
 SELECT d,trip_id,direction_id,
  MAX(CASE WHEN stop_id in ('70075','70076') AND pickup_type=0 THEN stop_sequence END) a,
  MAX(CASE WHEN stop_id in ('70077','70074') AND pickup_type=0 THEN stop_sequence END) b,
  MAX(CASE WHEN stop_id in ('70079','70072') AND drop_off_type=0 THEN stop_sequence END) c,
  bool_and((direction_id=0 AND stop_id IN ('70075','70077','70079')) OR (direction_id=1 AND stop_id IN ('70076','70074','70072'))) ordered
 FROM sub GROUP BY d,trip_id,direction_id)
 SELECT days.d AS service_date, COUNT(*) FILTER (WHERE ordered AND a<b AND b<c AND direction_id=0) AS south_through_trips,
 COUNT(*) FILTER (WHERE ordered AND a<b AND b<c AND direction_id=1) AS north_through_trips,
 MIN(trip_id) FILTER (WHERE ordered AND a<b AND b<c AND direction_id=0) AS sample_south,
 MIN(trip_id) FILTER (WHERE ordered AND a<b AND b<c AND direction_id=1) AS sample_north
 FROM days LEFT JOIN triple USING(d) GROUP BY days.d ORDER BY days.d""")
assert len(daily)==365
store('park-planned-triples.csv',daily)
for j in range(4):
    counts=[row for row in daily if ((row['service_date']//100)%100-1)//3==j]
    print(j+1,len(counts),sum(i['south_through_trips']>0 for i in counts),sum(i['north_through_trips']>0 for i in counts))
print('No complete scheduled southbound triple:',[r['service_date'] for r in daily if r['south_through_trips']==0])
print('No complete scheduled northbound triple:',[r['service_date'] for r in daily if r['north_through_trips']==0])
sources=[Path(k+'-2026.parquet') for k in ['stops','transfers','pathways']]+[GTFS/(k+'.parquet') for k in ['trips','stop_times','calendar','calendar_dates']]
store('park-inputs.csv',[dict(name=p.name,url='https://performancedata.mbta.com/lamp/gtfs_archive/2026/'+p.name.replace('-2026',''),bytes=p.stat().st_size,sha256=file_sha(p)) for p in sources])
