"""Independent daily arrival-null monitoring. No primary monitor results enter detection."""
import os
for k in ["POLARS_MAX_THREADS","POLARS_ASYNC_THREAD_COUNT","OMP_NUM_THREADS","OPENBLAS_NUM_THREADS","MKL_NUM_THREADS","RAYON_NUM_THREADS"]:
    os.environ[k]="1"
import sys,re,csv,hashlib,gzip,datetime as dt
from pathlib import Path
from zoneinfo import ZoneInfo
import polars as pl

ROOT=Path(__file__).resolve().parent
BASE=ROOT.parents[1]
CACHE=Path(os.environ.get("AUDIT_CACHE",str(BASE/"data"/"raw")))
G=["route_id","direction_id","trip_id"]
K=["route_id","direction_id","stop_id","parent_station"]
IDENT=G+["stop_sequence"]
COLS=["service_date",*IDENT,"stop_id","parent_station","direction","vehicle_id","move_timestamp","stop_timestamp"]
CLOCK_ZONE=ZoneInfo("America/New_York")
TH=[10,20,30,50]
RULES=["raw","move","middle"]
T=pl.col
def date_rows():
    entries={}
    for name in ["prehistory.csv","manifest.csv"]:
        with (BASE/"data"/name).open("r",encoding="utf-8-sig",newline="") as src:
            for r in csv.DictReader(src):
                assert r["service_date"] not in entries
                entries[r["service_date"]]=r
    for i in range(364):
        d=(dt.date(2026,1,1)+dt.timedelta(days=i)).isoformat()
        yield d,entries.get(d)
def read(row):
    path=CACHE/row["file_url"].split("/")[-1]
    day=row["service_date"]
    assert path.parent==CACHE and path.name.startswith(day)
    assert path.stat().st_size==int(row["size_bytes"])
    assert hashlib.sha256(path.read_bytes()).hexdigest()==row["sha256"]
    d=pl.read_parquet(path,columns=COLS,parallel="none",low_memory=True).with_row_index("row")
    if d.height:
        assert d["service_date"].unique().to_list()==[int(day.replace("-",""))]
        assert not any(d.select(IDENT+["stop_id","parent_station"]).null_count().row(0))
    return d

def trip_context(d):
    """Find unique exact sequence +/-10 within a trip before testing the three clocks."""
    x=d.sort(IDENT+["row"]).with_row_index("ord").with_columns(pl.struct(IDENT).is_duplicated().alias("dup"))
    # Counts defining a duplicate use every original record, independent of clocks and vehicle availability.
    peers=x.filter(~T("dup")&T("vehicle_id").is_not_null()&(T("vehicle_id")!=""))
    good=peers.filter(T("move_timestamp").is_not_null()).select(["row","ord",*IDENT,"vehicle_id","move_timestamp"])
    for end,step in [("a",10),("c",-10)]:
        nb=peers.select(*G,T("vehicle_id"),(T("stop_sequence")+step).alias("stop_sequence"),
            *[T(k).alias(end+"_"+k) for k in ["row","ord","stop_id","parent_station","stop_timestamp"]])
        good=good.join(nb,on=IDENT+["vehicle_id"],how="inner")
    good=good.with_columns((T("c_stop_timestamp")-T("a_stop_timestamp")).alias("ac_gap"),
        ((T("ord")==T("a_ord")+1)&(T("c_ord")==T("ord")+1)).alias("nearest"))
    good=good.select("row","a_row","a_stop_id","a_parent_station","a_stop_timestamp","c_row","c_stop_id","c_parent_station","c_stop_timestamp","ac_gap","nearest",
        (T("ac_gap").is_between(1,1200)&T("move_timestamp").is_between(T("a_stop_timestamp"),T("c_stop_timestamp"))).fill_null(False).alias("middle"))
    z=x.drop("ord").join(good,on="row",how="left").with_columns(
        T("middle").fill_null(False),
        pl.coalesce("move_timestamp","stop_timestamp").alias("clock"),
        T("stop_timestamp").is_null().alias("null_stop"),
        T("move_timestamp").is_null().alias("null_move"))
    if z.height!=d.height or z["clock"].null_count():
        raise ValueError("A clock is absent or an endpoint is ambiguous. Refusing to sort.")
    # The raw order restricts to precisely the two move-only orders on retained rows.
    return z.sort(K+["clock","trip_id","stop_sequence","vehicle_id","row"],nulls_last=True)

def observed_time(t):
    if t is None:return ("","")
    utc=dt.datetime.fromtimestamp(t,dt.timezone.utc)
    return utc.isoformat(),utc.astimezone(CLOCK_ZONE).isoformat()

def implementation():
    print(sys.version,"polars",pl.__version__,"threads",pl.thread_pool_size(),flush=True)
    assert pl.thread_pool_size()==1
    days=[]
    variants=[]
    outputs={
      "station_days":["date",*K,"mode","n","missing","longest",*[f"{k}_{t}" for t in TH for k in ["run","day","count","start","reached","end","length"]]],
      "alerts":["date",*K,"mode","threshold","n","missing","longest","run","day","count","first_length","first_1based","first_row","reached_row","last_row","first_trip","reached_trip","last_trip","first_time","reached_time","last_time","first_UTC","first_Boston","reached_UTC","reached_Boston","last_UTC","last_Boston"],
      "raw_counts":["date",*K,"n","null_stop","null_move","null_both","null_stop_with_move","middle_n","middle_missing","not_nearest_n","not_nearest_missing"]
    }
    with gzip.open(ROOT/"station_days.csv.gz","wt",encoding="utf-8",newline="",compresslevel=1) as out, (ROOT/"alerts.csv").open("w",encoding="utf-8",newline="") as al, gzip.open(ROOT/"raw_counts.csv.gz","wt",encoding="utf-8",newline="",compresslevel=1) as rc, gzip.open(ROOT/"candidate_rows.csv.gz","wt",encoding="utf-8",newline="",compresslevel=1) as ev:
        files={"station_days":out,"alerts":al,"raw_counts":rc}
        writers={k:csv.writer(f) for k,f in files.items()}
        for name in outputs:writers[name].writerow(outputs[name])
        first_out=True
        for day,row in date_rows():
            if row is None:
                days.append({"date":day,"status":"not_listed"})
                continue
            d=read(row)
            if not d.height:
                days.append({"date":day,"status":"empty","raw":0})
                continue
            z=trip_context(d)
            grp=z.group_by(K,maintain_order=True).agg(pl.len().alias("n"),
                T("null_stop").sum().alias("miss"),T("null_move").sum().alias("no_move"),
                T("middle").sum().alias("mid"),(T("middle")&T("null_stop")).sum().alias("midmiss"),
                (T("middle")&(~T("nearest"))).sum().alias("far"),
                (T("middle")&(~T("nearest"))&T("null_stop")).sum().alias("farmiss"))
            rec={"date":day,"status":"ok","raw":z.height,"raw_missing":z["null_stop"].sum(),"null_both":z["clock"].null_count(),
                 "move":z.height-z["null_move"].sum(),"move_missing":z["null_stop"].sum(),
                 "middle":z["middle"].sum(),"middle_missing":grp["midmiss"].sum(),"station_days":grp.height,
                 "not_nearest_n":grp["far"].sum(),"not_nearest_missing":grp["farmiss"].sum()}
            days.append(rec)
            flags=z.select(T("null_stop").cast(pl.UInt8).alias("raw"),
                pl.when(T("null_move")).then(2).otherwise(T("null_stop").cast(pl.UInt8)).alias("move"),
                pl.when(~T("middle")).then(2).otherwise(T("null_stop").cast(pl.UInt8)).alias("middle"))
            b={k:bytes(flags[k].to_list()) for k in RULES}
            offsets=[]
            base=0
            for record in grp.iter_rows(named=False):
                *key,n,m,nomove,mid,midmiss,far,farmiss=record
                ident=[day,*key]
                writers["raw_counts"].writerow([*ident,n,m,nomove,0,m,mid,midmiss,far,farmiss])
                if far:
                    positions=[k for k in range(base,base+n) if z["middle"][k] and z["nearest"][k]]
                    known=bytes([int(z["null_stop"][k]) for k in positions])
                    longest_near=max((w.end()-w.start() for w in re.finditer(b"\x01+",known)),default=0)
                    variants.append({"date":day,**dict(zip(K,key)),"mid_n":mid,"mid_missing":midmiss,"mid_longest":max((w.end()-w.start() for w in re.finditer(b"\x01+",b["middle"][base:base+n].replace(b"\x02",b""))),default=0),"near_n":len(known),"near_missing":known.count(1),"near_longest":longest_near})
                triggered=False
                for mode,den,miss in [("raw",n,m),("move",n-nomove,m),("middle",mid,midmiss)]:
                    if den==0:continue
                    flags=b[mode][base:base+n]
                    keep=flags.replace(b"\x02",b"")
                    assert len(keep)==den and keep.count(1)==miss
                    runs=[s.span() for s in re.finditer(b"\x01+",keep)] if miss else []
                    longest=max((j-i for i,j in runs),default=0)
                    vals=[*ident,mode,den,miss,longest]
                    if longest<10 and not (den>=10 and 20*miss>=19*den):
                        vals.extend([0,0,0,"","","",""]*len(TH))
                    else:
                        triggered=True
                        indices=[base+i for i,x in enumerate(flags) if x!=2]
                        for t in TH:
                            found=[(i,j) for i,j in runs if j-i>=t]
                            whole=int(den>=t and 20*miss>=19*den)
                            if found:
                                i,j=found[0]
                                ids=[indices[i],indices[i+t-1],indices[j-1]]
                                times=[z["clock"][k] for k in ids]
                                length=j-i
                                pos=i+1
                                rawids=[z["row"][k] for k in ids]
                                trips=[z["trip_id"][k] for k in ids]
                            else:
                                times=[None]*3
                                length=None
                                pos=None
                                rawids=[None]*3
                                trips=[None]*3
                            vals.extend([int(bool(found)),whole,len(found),*times,length])
                            if found or whole:
                                writers["alerts"].writerow([*ident,mode,t,den,miss,longest,int(bool(found)),whole,len(found),length,pos,*rawids,*trips,*times,*[s for k in times for s in observed_time(k)]])
                    writers["station_days"].writerow(vals)
                if triggered:offsets.extend(range(base,base+n))
                base+=n
            assert base==z.height
            if offsets:
                subset=z[offsets].with_columns(pl.lit(day).alias("date"))
                ev.write(subset.write_csv(include_header=first_out))
                first_out=False
            if len(days)%50==0:print(day,rec,flush=True)
    pl.from_dicts(days,infer_schema_length=None).write_csv(ROOT/"calendar.csv")
    if variants:pl.from_dicts(variants).write_csv(ROOT/"nearest_changes.csv")
    print("Day scan complete",flush=True)
if __name__=="__main__":implementation()


