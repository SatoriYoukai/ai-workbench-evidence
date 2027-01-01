"""Read the manifest files and the original daily parquets without reading any prior monitor output."""
from pathlib import Path
import os,sys,csv,hashlib,datetime as dt,re
from zoneinfo import ZoneInfo
for k in ["POLARS_MAX_THREADS","OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS"]:
    os.environ[k]="1"
import polars as pl
ROOT=Path(__file__).resolve().parent
BASE=ROOT.parents[1]
CACHE=Path(os.environ.get("AUDIT_CACHE",str(BASE/"inputs")))
G=["service_date","route_id","direction_id","trip_id"]
Z=["stop_sequence","stop_id","parent_station","stop_timestamp","move_timestamp","travel_time_seconds","dwell_time_seconds","direction","vehicle_id"]
K=["route_id","direction_id","p_stop_id","stop_id","p_parent_station","parent_station"]
T=pl.col
TH=(10,20,30,50)
def read_day(row):
    day=row["service_date"]
    path=CACHE/row["file_url"].split("/")[-1]
    assert path.parent==CACHE and path.name.startswith(day)
    assert path.stat().st_size==int(row["size_bytes"]) and hashlib.sha256(path.read_bytes()).hexdigest()==row["sha256"]
    x=pl.read_parquet(path,columns=G+Z,parallel="none",low_memory=True)
    if x.height:
        assert x["service_date"].unique().to_list()==[int(day.replace("-",""))]
        assert not any(x.select(G+["stop_sequence","stop_id","parent_station"]).null_count().row(0))
    return x.with_row_index("row")
def pair(d,lex=True):
    s=G+["stop_sequence"]+(["stop_id"] if lex else [])+["row"]
    a=d.sort(s)
    keep=pl.all_horizontal([T(k)==T(k).shift(1) for k in G])
    a=a.with_columns(keep.alias("same"))
    a=a.with_columns((T("same")&(T("stop_sequence")==T("stop_sequence").shift(1))).fill_null(False).alias("tie"))
    a=a.with_columns((T("tie")|T("tie").shift(-1).fill_null(False)).alias("duplicated_seq"))
    a=a.with_columns([T(k).shift(1).alias("p_"+k) for k in Z+["row","duplicated_seq"]])
    a=a.filter(T("same")).with_columns((T("stop_timestamp")-T("p_stop_timestamp")).alias("gap"),(T("stop_sequence")-T("p_stop_sequence")).alias("delta"))
    return a.filter((T("delta")==10)&T("gap").is_between(1,600)).sort(K+["stop_timestamp","trip_id","row"])
def dates():
    rows={}
    for f in ["prehistory.csv","manifest.csv"]:
        with (BASE/"data"/f).open("r",encoding="utf-8-sig",newline="") as inp:
            for row in csv.DictReader(inp):
                assert row["service_date"] not in rows
                rows[row["service_date"]]=row
    for j in range(364):
        day=(dt.date(2026,1,1)+dt.timedelta(days=j)).isoformat()
        yield day,rows.get(day)
def block(fp,x):
    if x.height:
        fp.write(x.write_csv(include_header=fp.tell()==0))
def time_str(n,zone):
    return dt.datetime.fromtimestamp(n,zone).isoformat() if n is not None else None
def summarize():
    print(sys.version,pl.__version__,pl.thread_pool_size(),flush=True)
    days=[]
    fields=["date",*K,"n","missing","daily95","longest","first_stop","last_stop","duplicated_order"]+[f"{m}_{x}" for x in TH for m in ("run","daily","start","reached","end","run_length","run_count")]
    num=0
    with (ROOT/"edge_days.csv").open("w",encoding="utf-8",newline="") as out, (ROOT/"selected_events.csv").open("w",encoding="utf-8",newline="") as sf:
        writer=csv.DictWriter(out,fieldnames=fields)
        writer.writeheader()
        for day,row in dates():
            if row is None:
                days.append({"date":day,"status":"unlisted"})
                continue
            x=read_day(row)
            if not x.height:
                days.append({"date":day,"status":"empty","n_rows":0})
                continue
            y=pair(x)
            # Contiguous groups keyed by the full directed edge. Extract missing runs by byte positions.
            groups=y.group_by(K,maintain_order=True).agg(pl.len().alias("n"),pl.struct(["stop_timestamp","trip_id"]).is_duplicated().sum().alias("duplicated_order"))
            flags=bytes(y["move_timestamp"].is_null().cast(pl.UInt8).to_list())
            stop=y["stop_timestamp"].to_list()
            idx=0
            rec={"date":day,"status":"nonempty","n_rows":x.height,"eligible":y.height,"missing":y["move_timestamp"].null_count(),"pairs":groups.height,"daily95":0,"duplicated_order":groups["duplicated_order"].sum(),**{str(i):0 for i in TH}}
            for key in groups.iter_rows(named=True):
                n=key["n"]
                seg=flags[idx:idx+n]
                m=seg.count(1)
                spans=[s.span() for s in re.finditer(b"\x01+",seg)]
                longest=max((b-a for a,b in spans),default=0)
                whole=n>=20 and 20*m>=19*n
                entry={**key,"date":day,"missing":m,"daily95":int(whole),"longest":longest,"first_stop":stop[idx],"last_stop":stop[idx+n-1]}
                rec["daily95"]+=int(whole)
                for t in TH:
                    passing=[(a,b) for a,b in spans if b-a>=t]
                    rec[str(t)]+=int(bool(passing))
                    entry[f"run_{t}"]=int(bool(passing))
                    entry[f"daily_{t}"]=int(n>=t and 20*m>=19*n)
                    entry[f"run_count_{t}"]=len(passing)
                    if passing:
                        a,b=passing[0]
                        entry[f"start_{t}"]=stop[idx+a]
                        entry[f"reached_{t}"]=stop[idx+a+t-1]
                        entry[f"end_{t}"]=stop[idx+b-1]
                        entry[f"run_length_{t}"]=b-a
                writer.writerow(entry)
                if longest>=10 or whole or (n>=10 and 20*m>=19*n):
                    z=y.slice(idx,n)
                    assert z.select(K).unique().height==1
                    assert z["move_timestamp"].null_count()==m
                    block(sf,z.with_row_index("idx").with_columns(pl.lit(day).alias("date")))
                idx+=n
                num+=1
            assert idx==y.height
            days.append(rec)
            if len(days)%60==0:
                print(day,num,rec,flush=True)
    pl.from_dicts(days,infer_schema_length=None).write_csv(ROOT/"calendar.csv")
    print("pairs with dates",num,flush=True)
if __name__=="__main__":
    summarize()
