"""Independent SQL check of paired and triple Red south stops in Tableau.
No imputation. Per-day joins of recorded stop times only. Reconcile to daily
LAMP by exact service_date, trip_id, Red south, stop_id, vehicle_id and sequence.
Data provider: Massachusetts Department of Transportation (MassDOT), via MBTA.
"""
from read_tableau_half import ROOT,OUT,FOLDER
from park_arcgis_compare import read_lamp,secs
import csv,json,duckdb,hashlib,datetime as dt
from collections import Counter
def run():
    c=duckdb.connect(config={'threads':1,'memory_limit':'96MB','preserve_insertion_order':False})
    receipt=json.loads((ROOT/'tableau-h2-receipt.json').read_text(encoding='utf8'))
    files=[str(FOLDER/r['projection']) for r in receipt['projections']]
    assert all(hashlib.sha256((FOLDER/r['projection']).read_bytes()).hexdigest()==r['projection_sha256'] for r in receipt['projections'])
    c.execute("""create temp table stop_events as select service_date::date as day,trip_id,vehicle_id,
        stop_id,previous_stop_id,is_revenue::boolean as rev,stop_sequence::int as seq,sync_stop_sequence::int as sync,
        previous_stop_departure_sec::int as prev_dep,stop_arrival_sec::int as arr,
        stop_departure_sec::int as dep,dwell_time_seconds::int as dwell
        from read_csv(?,header=true,all_varchar=true,parallel=false)
        where route_id='Red' and direction_id='0' """,[files])
    assert c.execute("select count(*) from stop_events").fetchone()[0]==receipt['projected_rows']
    assert c.execute("select count(*) from (select day,trip_id,stop_id from stop_events group by all having count(*)>1)").fetchone()[0]==0
    c.execute("""create temp table joined as
        select p.day,p.trip_id,p.vehicle_id,p.rev,p.arr,p.dep,p.dwell,
          d.arr as d_arr,d.dep as d_dep,d.prev_dep as d_prev,
          s.arr as s_arr,s.prev_dep as s_prev,
          case when p.day<'2026-08-13'::date or (p.day='2026-08-13'::date and p.arr<47009)
               then 'pre' else 'post' end as phase,
          p.day in ('2026-07-16'::date,'2026-09-09'::date) as zero_file,
          (p.arr is not null and d.arr is not null and s.arr is not null) as timed,
          coalesce(p.arr<d.arr and d.arr<s.arr,false) as ordered,
          coalesce(p.seq=70 and d.seq=80 and p.sync=8 and d.sync=9 and d.previous_stop_id='70075' and
              d.vehicle_id=p.vehicle_id and d.rev=p.rev,false) as linked_pd,
          coalesce(s.seq=90 and s.sync=10 and s.previous_stop_id='70077' and s.vehicle_id=p.vehicle_id and
              s.rev=p.rev,false) as linked_ds,
          coalesce(d.arr-p.arr between 1 and 600,false) as pd600,
          coalesce(s.arr-d.arr between 1 and 600,false) as ds600,
          coalesce(s.arr-p.arr between 1 and 600,false) as ps600,
          p.prev_dep as before_park, d.trip_id is not null as has_dtx,
          s.trip_id is not null as has_south
        from stop_events p left join stop_events d on p.day=d.day and d.trip_id=p.trip_id and d.stop_id='70077'
        left join stop_events s on p.day=s.day and s.trip_id=p.trip_id and s.stop_id='70079'
        where p.stop_id='70075' """)
    summary=[]
    for name,where in [
        ('all_park','true'),('flag_true','rev'),('flag_true_timed','rev and timed'),
        ('flag_true_pair','rev and has_dtx'),
        ('flag_true_timed_ordered_linked','rev and ordered and linked_pd and linked_ds'),
        ('flag_true_timed_unordered','rev and timed and not ordered'),
        ('flag_true_dwell_no_dep','rev and dwell is not null and dep is null'),
        ('flag_true_dep_has_time','rev and dep is not null'),
        ('flag_true_link_pd600','rev and linked_pd and pd600'),
        ('flag_true_link_both600','rev and linked_pd and linked_ds and pd600 and ds600'),
        ('flag_true_link_both600_06_22','rev and linked_pd and linked_ds and pd600 and ds600 and arr>=21600 and arr<79200'),
        ('flag_true_link_both600_nonzero_file','rev and linked_pd and linked_ds and pd600 and ds600 and not zero_file'),
        ('flag_true_link_both600_total600','rev and linked_pd and linked_ds and pd600 and ds600 and ps600'),
        ('flag_true_06_22','rev and arr>=21600 and arr<79200'),
        ('flag_true_nonzero_file','rev and not zero_file'),
        ('flag_true_zero_file','rev and zero_file'),
        ('flag_true_zero_file_06_22','rev and zero_file and arr>=21600 and arr<79200'),
        ('flag_true_zero_file_both600','rev and zero_file and linked_pd and linked_ds and pd600 and ds600'),
        ('flag_true_zero_file_both600_06_22','rev and zero_file and linked_pd and linked_ds and pd600 and ds600 and arr>=21600 and arr<79200')]:
        q=c.execute(f"""select '{name}' as cohort,phase,count(*) as trips,count(distinct day) as days,
          countif(has_dtx) as dtx_rows,countif(has_south) as south_rows,countif(timed) as timed,
          countif(ordered) as ordered_arrivals,countif(linked_pd) as linked_pd,countif(linked_pd and linked_ds) as linked_pds,
          countif(ordered and linked_pd and linked_ds) as ordered_linked,
          countif(linked_pd and pd600) as linked_pd600,
          countif(linked_pd and linked_ds and pd600 and ds600) as linked_both600,
          countif(linked_pd and linked_ds and pd600 and ds600 and ps600) as linked_both600_total600,
          count(before_park) as pre_park_move,count(dep) as park_dep,count(d_prev) as dtx_move,
          count(d_dep) as dtx_dep,count(s_prev) as south_move,count(dwell) as park_dwell,
          countif(dwell is not null and dep is null) as dwell_no_dep,
          countif(dwell is not null and dep is null and dwell=s_prev-arr and s_prev<d_arr) as dwell_from_south,
          countif(dep is not null and dep<=arr) as park_dep_le_arr,
          countif(dep is not null and NOT has_dtx) as dep_no_dtx,
          countif(dep>arr and dep<d_arr) as park_dep_inside,
          countif(d_dep>d_arr and d_dep<s_arr) as dtx_dep_inside,
          countif(d_dep is distinct from s_prev and linked_pd and linked_ds) as contradictory_adjacent_clock,
          countif(has_dtx and (dep is distinct from d_prev)) as contradictory_park_clock
          from joined where {where} group by phase order by phase""")
        fields=[d[0] for d in q.description]
        result=[dict(zip(fields,(0 if value is None else value for value in r))) for r in q.fetchall()]
        summary.extend(result)
        if name in ('flag_true','flag_true_zero_file'):print(result,flush=True)
    with (ROOT/'tableau-triple-check.csv').open('w',encoding='utf8',newline='') as f:
        w=csv.DictWriter(f,fields);w.writeheader();w.writerows(summary)
    overview={(x['cohort'],x['phase']):x for x in summary}
    split={x['key']:x for x in csv.DictReader((ROOT/'tableau-h2-summary.csv').open(encoding='utf8')) if x['scope']=='flag_phase'}
    for phase in ('pre','post'):
        a=overview['flag_true',phase];b=split['True_'+phase]
        for fld,src in [('trips','park_rows'),('dtx_rows','dtx_rows'),('timed','timed_triplet'),('park_dep','dep_timed'),('dtx_move','pair_dtx_move_timed')]:
            assert a[fld]==int(b[src]),(phase,fld,src)
        assert a['contradictory_park_clock']==0
    rec=c.execute("""select day,trip_id,vehicle_id,arr,dep,dwell,d_arr,d_prev,d_dep,s_arr,s_prev,ordered,linked_pd,linked_ds
        from joined where rev and phase='post' and (dep is not null or dwell is not null)
        order by day,arr,trip_id""")
    with (ROOT/'tableau-post-exceptions.csv').open('w',encoding='utf8',newline='') as f:
        w=csv.writer(f);w.writerow([d[0] for d in rec.description]);w.writerows(rec.fetchall())
    copies=c.execute("""select * from joined where zero_file order by day,arr,trip_id""")
    with (ROOT/'tableau-empty-day-check.csv').open('w',encoding='utf8',newline='') as f:
        w=csv.writer(f);w.writerow([d[0] for d in copies.description]);w.writerows(copies.fetchall())
    c.close()
if __name__=='__main__':run()
