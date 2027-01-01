"""Count exposure and compare the three clocks. Compare upstream raw station totals only after detection."""
from stop_scan import *
import json,collections
ID=["date",*K]
def save(name,seq,cols=None):
    if not seq and not cols:raise ValueError("Specify column names for empty output.")
    with (ROOT/name).open("w",encoding="utf-8",newline="") as dst:
        w=csv.DictWriter(dst,fieldnames=cols or list(seq[0].keys()))
        w.writeheader()
        w.writerows(seq)
def readcsv(name):
    f=ROOT/name
    rw=gzip.open if name.endswith(".gz") else open
    with rw(f,"rt",encoding="utf-8-sig",newline="") as src:
        yield from csv.DictReader(src)
def rollup():
    rv=collections.defaultdict(lambda:collections.Counter())
    mx=collections.defaultdict(int)
    hit_days=collections.defaultdict(set)
    hit_stations=collections.defaultdict(set)
    hits=collections.defaultdict(set)
    allrow=collections.Counter()
    groups=collections.defaultdict(lambda:collections.Counter())
    for z in readcsv("station_days.csv.gz"):
        mode=z["mode"]; day=z["date"]; key=tuple(z[c] for c in K)
        n,m,l=map(int,[z["n"],z["missing"],z["longest"]])
        period="H1" if day<"2026-07-01" else "H2"
        assert 0<=l<=m<=n and n>0
        g=groups[(mode,*key)]
        g["days"]+=1
        g["n"]+=n
        g["missing"]+=m
        g["max_streak"]=max(g["max_streak"],l)
        g["max_daily_missing"]=max(g["max_daily_missing"],m)
        allrow[(mode,"n")]+=n
        allrow[(mode,"missing")]+=m
        for t in TH:
            daily=n>=t and 20*m>=19*n
            fixed=n>=20 and 20*m>=19*n
            run=l>=t
            assert int(z[f"run_{t}"])==run and int(z[f"day_{t}"])==daily
            assert run==bool(z[f"start_{t}"])==bool(z[f"reached_{t}"])==bool(z[f"end_{t}"])
            if run:
                assert int(z[f"start_{t}"])<=int(z[f"reached_{t}"])<=int(z[f"end_{t}"])
                assert int(z[f"count_{t}"])>0
                g[f"run_{t}"]+=1
                hits[(t,day,*key)].add(mode)
            if daily:g[f"daily_{t}"]+=1
            for window in ("year",period):
                k=(window,mode,t)
                obj=rv[k]
                obj["station_days"]+=1
                obj["n"]+=n;obj["missing"]+=m
                obj["n_at_least_t"]+=int(n>=t)
                obj["missing_at_least_t"]+=int(m>=t)
                obj["daily95"]+=int(daily)
                obj["fixed_daily95"]+=int(fixed)
                obj["run"]+=int(run)
                obj["both"]+=int(run and daily)
                obj["only_run"]+=int(run and not daily)
                obj["only_daily"]+=int(daily and not run)
                obj["strict_both"]+=int(run and fixed)
                obj["distinct_runs"]+=int(z[f"count_{t}"])
                mx[k]=max(mx[k],l)
                if run:
                    hit_days[k].add(day)
                    hit_stations[k].add(key)
    rows=[dict(period=k[0],mode=k[1],threshold=k[2],**rv[k],max_length=mx[k],run_service_days=len(hit_days[k]),run_stations=len(hit_stations[k])) for k in sorted(rv)]
    save("sensitivity.csv",rows)
    save("station_totals.csv",[dict(zip(["mode",*K],key))|{c:z[c] for c in ["days","n","missing","max_streak","max_daily_missing",*[f"{kind}_{t}" for t in TH for kind in ("run","daily")]]} for key,z in sorted(groups.items())])
    save("overlap_by_station_day.csv",[dict(zip(["threshold",*ID],k))|{mode:int(mode in hits[k]) for mode in RULES} for k in sorted(hits)],["threshold",*ID,*RULES])
    counts=collections.Counter((k[0],*(int(m in v) for m in RULES)) for k,v in hits.items())
    save("overlap_counts.csv",[dict(zip(["threshold",*RULES],k))|{"station_days":v} for k,v in sorted(counts.items())],["threshold",*RULES,"station_days"])
    for row in rows:
        if row["period"]=="year":print(row,flush=True)
    cal=list(readcsv("calendar.csv"))
    for mode in RULES:
        for k,col in [("n",mode),("missing",mode+"_missing")]:
            assert allrow[(mode,k)]==sum(int(r[col]) for r in cal if r["status"]=="ok")
    alert=list(readcsv("alerts.csv"))
    for rule in RULES:
        for t in TH:
            a=[x for x in alert if int(x["threshold"])==t and x["mode"]==rule]
            b=rv[("year",rule,t)]
            assert sum(int(x["run"]) for x in a)==b["run"]
            assert sum(int(x["day"]) for x in a)==b["daily95"]
            assert len(a)==b["run"]+b["only_daily"]
    save("middle_alerts.csv",[x for x in alert if x["mode"]=="middle" and x["threshold"]=="20"],list(alert[0]))
    print("Daily and monthly denominator checks completed.")
def raw_check():
    orig=BASE/"data"/"monitor"/"raw_station_days.csv.gz"
    ours=ROOT/"raw_counts.csv.gz"
    fields=["n","null_stop","null_move","null_both","null_stop_with_move"]
    def load(path):
        q=pl.read_csv(path,columns=ID+fields,infer_schema=False,low_memory=True)
        return q.with_columns(T("direction_id").str.to_lowercase().replace({"1":"true","0":"false"}),*[T(k).cast(pl.Int64) for k in fields]).sort(ID)
    x=load(ours)
    y=load(orig)
    a=x.select(ID).unique().height
    b=y.select(ID).unique().height
    ok=x.select(*ID,*fields).equals(y.select(*ID,*fields))
    totals={"our_station_days":x.height,"other_station_days":y.height,"ours_distinct":a,"other_distinct":b,"compared_fields":fields,"complete_match":ok,"raw_totals":x.select(*[T(k).sum() for k in fields]).row(0,named=True),"days_with_20_missing":x.filter(T("null_stop")>=20).height,"source_sha256":hashlib.sha256(orig.read_bytes()).hexdigest()}
    if not ok:
        z=x.join(y,on=ID,how="full",coalesce=True,suffix="_other")
        z.filter(pl.any_horizontal([~T(k).eq_missing(T(k+"_other")) for k in fields])).write_csv(ROOT/"raw_mismatch.csv")
    (ROOT/"raw_comparison.json").write_text(json.dumps(totals,indent=2),encoding="utf-8")
    print(totals)
    assert a==x.height==b==y.height and ok
if __name__=="__main__":
    rollup()
    raw_check()
