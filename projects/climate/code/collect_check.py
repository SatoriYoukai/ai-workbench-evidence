"""Independent UTC aggregates and direct records near the calendar boundary."""
import collect as c
import argparse,datetime as dt
from itertools import product
def utc(sid,i):
    return (f"utc/{sid}_{i}.json",c.query(sid,"daily_max_min","20160101","20251231","6" if i=="6" else "",zone="gmt"))
def rawmonth(sid,y,m):
    start=dt.date(y,m,1)
    end=(start+dt.timedelta(days=32)).replace(day=1)-dt.timedelta(days=1)
    return (f"water/{sid}_{y}{m:02d}.csv",c.query(sid,"water_level",start.strftime("%Y%m%d"),end.strftime("%Y%m%d"),fmt="csv"))
def check_ids():
    # One lowest station number per timezone (and three familiar continental stations).
    stations=c.plan()
    return sorted(set([min(s['id'] for s in stations if s['timezonecorr']==z) for z in set(s['timezonecorr'] for s in stations)]+["8518750","8638610","9414290"]))
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('what',choices=['utc','check','all'])
    args=p.parse_args()
    station_ids=[s["id"] for s in c.plan()]
    jobs=[]
    if args.what in ('all','check'):
        jobs.extend(rawmonth(s,y,m) for s,(y,m) in product(check_ids(),[(2025,1),(2025,12),(2024,1),(2024,12),(2026,1)]))
    if args.what in ('all','utc'):
        jobs.extend(utc(x,i) for x,i in product(station_ids,('6','h')))
    c.run_jobs(jobs,1)
