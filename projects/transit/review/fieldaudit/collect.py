"""Independent audit. Python 3.10+, polars 2.0, tzdata. Run with python -X utf8 collect.py."""
from pathlib import Path
import os, sys, hashlib, csv, datetime as dt
for k in ["POLARS_MAX_THREADS", "OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"]:
    os.environ[k] = "1"
import polars as pl
ROOT=Path(__file__).resolve().parent
BASE=ROOT.parents[1]
CACHE=Path(os.environ.get("AUDIT_CACHE", str(BASE/"inputs")))
G=["service_date","route_id","direction_id","trip_id"]
Z=["stop_id","parent_station","stop_timestamp","move_timestamp","travel_time_seconds","dwell_time_seconds","stop_sequence","vehicle_id","direction"]
K=["route_id","direction_id","p_stop_id","stop_id","p_parent_station","parent_station"]
T=pl.col
def count(expr, name):
    return expr.fill_null(False).cast(pl.Int32).sum().alias(name)
def adjacent(d):
    # Resolve ties with the within-file row index. Never remove missing times before shifting.
    d=d.with_row_index("pos").sort(G+["stop_sequence","pos"])
    if any(d.select(G+["stop_sequence","stop_id","parent_station"]).null_count().row(0)):
        raise ValueError("null index field")
    same=pl.all_horizontal([T(k)==T(k).shift(1) for k in G]).fill_null(False)
    tie=(same & (T("stop_sequence")==T("stop_sequence").shift(1))).fill_null(False)
    d=d.with_columns(same.alias("same"),tie.alias("tie"))
    d=d.with_columns((T("tie")|T("tie").shift(-1).fill_null(False)).alias("dup"))
    n_ties=d["dup"].sum()
    d=d.with_columns([T(x).shift(1).alias("p_"+x) for x in Z+["dup","pos"]]).filter(T("same"))
    return d.with_columns((T("stop_timestamp")-T("p_stop_timestamp")).alias("gap"),
        (T("stop_sequence")-T("p_stop_sequence")).alias("seqdiff"),
        T("move_timestamp").is_null().alias("null_move"),
        (T("vehicle_id")==T("p_vehicle_id")).fill_null(False).alias("same_vehicle"),
        (~(T("dup")|T("p_dup"))).alias("unambiguous")),n_ties

def daily(d):
    g=T("gap")
    ok=g.is_between(1,600)
    m=T("null_move")
    move,prev,arr,dwell,trav=map(T,["move_timestamp","p_stop_timestamp","stop_timestamp","p_dwell_time_seconds","travel_time_seconds"])
    v=T("same_vehicle")
    variants={"base":ok,"short":g.is_between(1,180),"positive":g>0,"vehicle":ok&v,
              "unique":ok&T("unambiguous"),"known_or_not":pl.lit(True)&T("seqdiff").is_not_null()}
    counts=[]
    for metric,sel in variants.items():
        counts+=[count(sel,"n_"+metric),count(sel&m,"miss_"+metric)]
    checks={
        "no_arrivals":g.is_null(),"nonpositive":g<=0,"over600":g>600,
        "no_dwell":ok&dwell.is_null(),"miss_with_dwell":ok&m&dwell.is_not_null(),
        "miss_with_travel":ok&m&trav.is_not_null(),
        "move_with_dwell":ok&~m&dwell.is_not_null(),
        "move_dwell_equal":ok&(move==prev+dwell),
        "move_with_travel":ok&~m&trav.is_not_null(),
        "move_travel_equal":ok&(move==arr-trav),
        "move_in_range":ok&move.is_between(prev,arr),
        "wrong_move_in_range":ok&T("p_move_timestamp").is_between(prev,arr),
        "wrong_move_available":ok&T("p_move_timestamp").is_not_null(),
        "wrong_move_with_dwell":ok&T("p_move_timestamp").is_not_null()&dwell.is_not_null(),
        "wrong_move_dwell_equal":ok&(T("p_move_timestamp")==prev+dwell),
        "same_direction_name":ok&(T("p_direction")==T("direction")),
    }
    return d.filter(T("seqdiff")==10).group_by(K).agg(counts+[count(s,n) for n,s in checks.items()]).sort(K)

def csvblock(fp,df,date):
    if df.height:
        fp.write(df.with_columns(pl.lit(date).alias("date")).write_csv(include_header=fp.tell()==0))
def _gather(tmp):
    print("Python",sys.version,"Polars",pl.__version__,"threads",pl.thread_pool_size(),flush=True)
    manifest={}
    for filename in ["manifest.csv","prehistory.csv"]:
        with (BASE/"data"/filename).open(encoding="utf-8-sig",newline="") as fp:
            for row in csv.DictReader(fp):
                assert row["service_date"] not in manifest
                manifest[row["service_date"]]=row
    days=[]
    dt0=dt.date(2026,1,1)
    with (ROOT/"edge_day.csv").open("w",encoding="utf-8",newline="") as ed, (tmp/"focus_rows.csv").open("w",encoding="utf-8",newline="") as fr, (tmp/"focus_raw.csv").open("w",encoding="utf-8",newline="") as raw:
        for daynum in range(364):
            day=(dt0+dt.timedelta(days=daynum)).isoformat()
            if day not in manifest:
                days.append({"date":day,"status":"not_listed"})
                continue
            row=manifest[day]
            f=CACHE/row["file_url"].split("/")[-1]
            assert f.parent==CACHE and f.name.startswith(day)
            assert f.stat().st_size==int(row["size_bytes"])
            assert hashlib.sha256(f.read_bytes()).hexdigest()==row["sha256"]
            d=pl.read_parquet(f,columns=G+Z,parallel="none",low_memory=True)
            if not d.height:
                days.append({"date":day,"status":"empty","n_rows":0})
                continue
            assert d["service_date"].unique().to_list()==[int(day.replace("-",""))]
            record={"date":day,"status":"ok","n_rows":d.height}
            r=d.with_row_index("pos").filter((T("route_id")=="Red")&(~T("direction_id"))&(T("stop_id")=="70077")).sort(["stop_timestamp","pos"])
            csvblock(raw,r,day)
            a,record["tied_rows"]=adjacent(d)
            record["same_trip_next"]=a.height
            q=daily(a)
            record["delta10"]=q["n_known_or_not"].sum()
            record["eligible"]=q["n_base"].sum()
            record["missing"]=q["miss_base"].sum()
            record["eligible_any_sequence"]=a.filter(T("gap").is_between(1,600)).height
            assert record["delta10"]==sum(q[k].sum() for k in ["n_base","no_arrivals","nonpositive","over600"])
            days.append(record)
            csvblock(ed,q,day)
            focus=(T("route_id")=="Red")&(((T("p_stop_id")=="70075")&(T("stop_id")=="70077")) |
               ((T("p_stop_id")=="70073")&(T("stop_id")=="70075")) |
               ((T("p_stop_id")=="70077")&(T("stop_id")=="70079")) |
               ((T("p_stop_id")=="70078")&(T("stop_id")=="70076")))
            csvblock(fr,a.filter(focus).sort(["stop_timestamp","pos"]),day)
            if daynum%30==0:
                print(day,record,flush=True)
    pl.from_dicts(days,infer_schema_length=None).write_csv(ROOT/"calendar.csv")
    print("Verified",len(manifest),"files.",flush=True)
def gather():
    from tempfile import TemporaryDirectory
    with TemporaryDirectory(dir=ROOT) as temp:
        tmp=Path(temp)
        _gather(tmp)
        for name in ["focus_raw","focus_rows"]:
            types={"stop_id":pl.String,"trip_id":pl.String}
            if name=="focus_rows":
                types["p_stop_id"]=pl.String
            pl.scan_csv(tmp/(name+".csv"),schema_overrides=types,low_memory=True).sink_parquet(ROOT/(name+".parquet"),compression="zstd",compression_level=6)
if __name__=="__main__":
    gather()
