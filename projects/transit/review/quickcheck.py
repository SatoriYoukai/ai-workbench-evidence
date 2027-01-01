"""Reproduce three visible claims offline from pinned daily MBTA Parquet files.
Data provided by Massachusetts Department of Transportation (MassDOT), via MBTA.
Requires Python, DuckDB and IANA time zone data. Does not download anything.
"""
import csv,hashlib,json,sys,datetime as dt
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"src"))
from replay import reader,TZ
from intervals import query_day,route_entries,indexes,PLANNING
import monitor,stop_monitor

def verify(path,expected):
    if hashlib.sha256(path.read_bytes()).hexdigest()!=expected:raise ValueError("Input mismatch: "+path.name)

def clock(t):
    return dt.datetime.fromtimestamp(t,TZ).strftime("%H:%M:%S")

def main():
    if not __debug__:raise RuntimeError("Do not disable assertions.")
    manifest={}
    with (ROOT/"data/manifest.csv").open(encoding="utf8") as f:
        for row in csv.DictReader(f):manifest[row["service_date"]]=row
    daily=[]
    for d in ("2026-08-13","2026-09-18","2026-10-15"):
        row=manifest[d]
        p=ROOT/"data/examples"/row["file_url"].split("/")[-1]
        verify(p,row["sha256"]);daily.append(p)
    a,b,r=daily
    transfer=ROOT/"sources/transfers-2026.parquet"
    verify(transfer,json.loads((ROOT/"data/gtfs.json").read_text())["transfers"]["sha256"])
    c=reader()
    sql=(ROOT/"review/minimal.sql").read_text(encoding="utf8")
    q=c.execute(sql.replace(a.name,a.as_posix().replace("'","''"))).fetchall()
    assert q==[(False,88,88,0),(True,123,0,123)],q
    print("Aug 13 | Park Street to Downtown Crossing | before the boundary 88/88 present, from it 123/123 null")
    _,flags=monitor.run([a,b])
    red,=[v for v in flags if v["service_date"]=="2026-08-13" and v["stop_id"]=="70077"]
    blue,=[v for v in flags if v["service_date"]=="2026-09-18" and v["stop_id"]=="70047"]
    assert (red["eligible"],red["missing"],red["longest"],red["first_trip"])==(211,123,123,"76734694")
    assert (blue["eligible"],blue["missing"],blue["longest"])==(185,83,81)
    _,report=stop_monitor.run([b])
    other,=[x for x in report if x["scope"]=="interior" and x["stop_id"]=="70050"]
    assert (other["n"],other["null_stop"],other["longest"])==(203,168,168)
    print("Sep 18 | Wood Island to Airport | 83/185 movements missing, longest run 81")
    print("Sep 18 | Opposite Wood Island platform | 168/203 interior stop times missing, longest run 168")
    _,greens,reds,*_=query_day(c,r)
    t,=[v[0] for v in greens if v[1:3]==("Green-E","77745156")]
    assert clock(t)=="06:52:41"
    for mode,sid,target,trip in [("park","70075","06:58:17","77871378"),("dt","70077","07:01:25","77871058")]:
        q=c.execute("""SELECT min_transfer_time,min_walk_time,suggested_buffer_time
            FROM read_parquet(?) WHERE from_stop_id='70200' AND to_stop_id=? AND transfer_type=2
            AND 20261015 BETWEEN gtfs_active_date AND gtfs_end_date""",[str(transfer),sid]).fetchall()
        (seconds,walk,extra),=q
        assert seconds==PLANNING[mode]==walk+extra
        records,_=route_entries(reds,mode)
        book=indexes(records)
        answer=book["interval"].board(t,t+seconds)
        assert answer.lower==answer.upper and clock(t+answer.lower)==target
        assert [z.trip for z in answer.candidates]==[trip]
        if mode=="park":assert not book["recorded"].board(t,t+seconds).candidates
        print(f"Oct 15 | Green-E 77745156 at {clock(t)} | ready at {sid} at {clock(t+seconds)} | Red {trip} to South Station at {target}")
    c.close()
    print("All checks passed. Times are historical model inputs or outputs, not live predictions.")

if __name__=="__main__":main()


