"""Extract directed GTFS platform rules and one example in-system path.
Data provided by Massachusetts Department of Transportation (MassDOT), via MBTA LAMP.
Pathways certify connectivity only. Do not infer pedestrian time from edge count.
"""
import itertools, os
from pathlib import Path
import duckdb, networkx as nx
ROOT=Path(__file__).resolve().parent
os.chdir(ROOT)
q=duckdb.connect()
rows=[
    ('Airport_in','70041','70023'),('Airport_in','70039','70201'),
    ('SouthStation_in','70078','70021'),('SouthStation_in','70076','70200'),
    ('Airport_out','70022','70042'),('Airport_out','70202','70040'),
    ('SouthStation_out','70020','70077'),
    *[('SouthStation_out',str(i),'70075') for i in range(70196,70200)],
]
for label,orange,green in [('NorthStation',(70026,70027),(70205,70206)),('Haymarket',(70024,70025),(70203,70204))]:
    for a,b in itertools.product(orange,green):
        rows.extend([(label,str(a),str(b)),(label,str(b),str(a))])
q.execute('CREATE TABLE pairs(scenario VARCHAR,src VARCHAR,dst VARCHAR)')
q.executemany('INSERT INTO pairs VALUES (?,?,?)',rows)
q.execute("""CREATE VIEW platforms AS SELECT * FROM 'stops-2026.parquet'
    WHERE 20261014 BETWEEN gtfs_active_date AND gtfs_end_date""")
q.execute("""CREATE VIEW xfer AS SELECT scenario,s.stop_name AS station,from_stop_id,to_stop_id,
    s.stop_desc AS source_platform,d.stop_desc AS target_platform,
    t.transfer_type,t.min_walk_time,t.suggested_buffer_time,t.min_transfer_time,
    t.wheelchair_transfer,t.min_wheelchair_time,s.level_id AS source_level,d.level_id AS target_level,
    t.gtfs_active_date AS transfer_valid_from,t.gtfs_end_date AS transfer_valid_to
    FROM pairs JOIN 'transfers-2026.parquet' AS t ON t.from_stop_id=src AND t.to_stop_id=dst
    JOIN platforms s ON s.stop_id=src JOIN platforms d ON d.stop_id=dst
    WHERE t.gtfs_active_date<=20260101 AND t.gtfs_end_date>=20261231
    AND t.from_trip_id IS NULL AND t.to_trip_id IS NULL""")
assert q.sql("""SELECT count(*)=27 AND count(distinct (from_stop_id,to_stop_id))=27 AND
    bool_and(transfer_type=2 AND min_walk_time+suggested_buffer_time=min_transfer_time) FROM xfer""").fetchone()[0]
q.execute("COPY (SELECT * FROM xfer ORDER BY scenario,from_stop_id,to_stop_id) TO 'transfer-times-2026.csv' (HEADER)")
q.execute("""CREATE VIEW edges AS SELECT * FROM 'pathways-2026.parquet'
    WHERE 20261014 BETWEEN gtfs_active_date AND gtfs_end_date
    AND pathway_mode in (1,2,4,5) AND split_part(pathway_id,'-',1) IN ('gover','state','pktrm','dwnxg','north','haecl')""")
q.execute("COPY (SELECT * FROM edges WHERE pathway_id in ('north-227','north-228') ORDER BY 1) TO 'north-direct-walks.csv' (HEADER)")
q.execute("""CREATE TABLE witness(scenario VARCHAR,src VARCHAR,dst VARCHAR,step INTEGER,pathway_id VARCHAR)""")
G=nx.DiGraph()
for a,b,k in q.sql('SELECT from_stop_id,to_stop_id,pathway_id FROM edges ORDER BY 3').fetchall():
    G.add_edge(a,b,id=k)
result=[]
for label,a,b in rows:
    try: p=nx.shortest_path(G,a,b)
    except (nx.NetworkXNoPath,nx.NodeNotFound):
        print('no evidence',label,a,b);continue
    ks=[G[u][v]['id'] for u,v in zip(p,p[1:])]
    result.extend([(label,a,b,i,k) for i,k in enumerate(ks,1)])
    print(label,a,b,ks)
q.executemany('INSERT INTO witness VALUES (?,?,?,?,?)',result)
q.execute("""COPY (SELECT scenario,src,dst,step,pathway_id,e.from_stop_id,e.to_stop_id,
    e.pathway_mode,e.pathway_name,e.facility_id,e.stair_count,e.length,e.traversal_time,
    e.gtfs_active_date,e.gtfs_end_date FROM witness JOIN edges e USING(pathway_id)
    ORDER BY scenario,src,dst,step) TO 'example-paths-20261014.csv' (HEADER)""")
