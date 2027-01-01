"""Inspect all alerting pairs, including lower sensitivity thresholds and raw station sequences."""
from scan import *
import json
BOSTON=ZoneInfo("America/New_York")
ST={"p_stop_id":pl.String,"stop_id":pl.String}
def edge_days():
    counts={f"{k}_{t}":pl.Int64 for t in TH for k in ("start","reached","end","run_length")}
    return pl.read_csv(ROOT/"edge_days.csv",schema_overrides={**ST,**counts},low_memory=True)
def iso(a,keys):
    return a.with_columns(*[pl.from_epoch(T(k),time_unit="s").dt.replace_time_zone("UTC").dt.convert_time_zone(zone).dt.strftime("%Y-%m-%dT%H:%M:%S%:z").alias(k+"_"+tag) for k in keys for tag,zone in [("UTC","UTC"),("Boston","America/New_York")]])
def select_edge(e):
    return pl.all_horizontal([T(k)==e[k] for k in K])
def select_raw(e):
    return pl.all_horizontal([T(k)==e[k] for k in ["route_id","direction_id","stop_id"]])
def getfile(day):
    return pl.read_parquet(next(CACHE.glob(day+"*parquet")),columns=G+Z,low_memory=True,parallel="none").with_row_index("row")
def raw_context(d,e):
    d=d.sort(G+["stop_sequence","stop_id","row"])
    same=pl.all_horizontal([T(k)==T(k).shift(1) for k in G]).fill_null(False)
    L=Z+["row"]
    d=d.with_columns(*[pl.when(same).then(T(k).shift(1)).alias("p_"+k) for k in L],*[pl.when(same.shift(-1).fill_null(False)).then(T(k).shift(-1)).alias("next_"+k) for k in L])
    return d.filter(select_raw(e)).sort(["stop_timestamp","trip_id","row"],nulls_last=True).with_row_index("raw_index").with_columns((T("stop_timestamp")-T("p_stop_timestamp")).alias("gap"),(T("stop_sequence")-T("p_stop_sequence")).alias("delta"))
def summary():
    e=edge_days()
    cal=pl.read_csv(ROOT/"calendar.csv")
    a=e.filter((T("run_10")==1)|(T("daily_10")==1))
    assert a["duplicated_order"].sum()==e["duplicated_order"].sum()==0
    assert not e.filter((T("daily95")==1)&(T("run_20")==0)).height
    iso(a,["first_stop","last_stop"]+[f"{k}_{v}" for k in ("start","reached","end") for v in TH]).write_csv(ROOT/"all_alerts.csv")
    sens=[]
    for name,cond in [("year",pl.lit(True)),("H1",T("date")<"2026-07-01"),("H2",T("date")>="2026-07-01")]:
        x=e.filter(cond)
        p=cal.filter(cond)
        for t in TH:
            daily=T("daily95")==1
            run=T(f"run_{t}")==1
            q=x.filter(run)
            r={"period":name,"threshold":t,"listed":p.filter(T("status")!="unlisted").height,"nonempty":p.filter(T("status")=="nonempty").height,"raw_rows":p["n_rows"].sum(),"eligible":x["n"].sum(),"missing":x["missing"].sum(),"edge_days":x.height,"known_20plus":x.filter(T("n")>=20).height,"edges":x.select(K).unique().height,"n_ge_threshold":x.filter(T("n")>=t).height,"day_rule":x.filter(daily).height,"day_rule_days":x.filter(daily)["date"].n_unique(),"day_rule_variable_n":x.filter(T(f"daily_{t}")==1).height,"run_rule":q.height,"run_days":q["date"].n_unique(),"run_edges":q.select(K).unique().height,"both":x.filter(daily&run).height,"day_only":x.filter(daily&~run).height,"run_only":x.filter(~daily&run).height,"run_count":x[f"run_count_{t}"].sum()}
            sens.append(r)
            if name=="year" or t==20: print(r)
    pl.from_dicts(sens).write_csv(ROOT/"sensitivity.csv")
    # Re-derive selected runs by a second, sequential counter over source-row references.
    sel=pl.read_csv(ROOT/"selected_events.csv",schema_overrides={**ST,"trip_id":pl.String},low_memory=True)
    checks=[]
    for row in a.to_dicts():
        q=sel.filter((T("date")==row["date"])&select_edge(row)).sort("idx")
        assert q.height==row["n"] and q["move_timestamp"].null_count()==row["missing"]
        valid=[i for i,z in enumerate(q["move_timestamp"]) if z is not None]
        spans=[(i+1,j) for i,j in zip([-1]+valid,valid+[q.height]) if j>i+1]
        assert max(j-i for i,j in spans)==row["longest"]
        for t in TH:
            f=[(i,j) for i,j in spans if j-i>=t]
            assert len(f)==row[f"run_count_{t}"]
            if not f:
                continue
            i,j=f[0]
            assert q["stop_timestamp"][i]==row[f"start_{t}"] and q["stop_timestamp"][i+t-1]==row[f"reached_{t}"] and q["stop_timestamp"][j-1]==row[f"end_{t}"]
            for label,k in [("before",i-1),("start",i),("reached",i+t-1),("end",j-1),("after",j)]:
                if 0<=k<q.height:
                    checks.append({"threshold":t,"position":label,**q.row(k,named=True)})
    iso(pl.from_dicts(checks,infer_schema_length=None),["stop_timestamp","p_stop_timestamp","move_timestamp"]).write_csv(ROOT/"representatives.csv")
    print("sequential check",len(checks))
    return a
def raw_checks(a):
    # Include each alerting pair's first flagged date. The 139-day Red target was separately checked over all raw rows.
    first=a.group_by(K).agg(pl.min("date")).join(a,on=K+["date"]).sort("date","route_id","p_stop_id")
    out=[]
    changes=[]
    samples=[]
    for e in first.to_dicts():
        key={k:e[k] for k in K+["date"]}
        d=dt.date.fromisoformat(e["date"])
        raw=raw_context(getfile(str(d)),e)
        valid=raw.filter(T("stop_timestamp").is_not_null())
        assert valid.height==raw.height
        flags=bytes(raw["move_timestamp"].is_null().cast(pl.UInt8).to_list())
        first=raw.filter(T("stop_timestamp")==e["start_10"])["raw_index"].item()
        x,y=next(z.span() for z in re.finditer(b"\x01+",flags) if z.start()<=first<z.end())
        g=raw.slice(x,y-x)
        assert g["move_timestamp"].null_count()==y-x
        def classify(f):
            if f["p_stop_id"]!=e["p_stop_id"]:return "other_origin"
            if f["delta"]!=10:return "other_sequence"
            if f["gap"] is None:return "unknown_arrival"
            if f["gap"]<=0:return "nonpositive"
            if f["gap"]>600:return "over600"
            return "eligible"
        prev_day=raw_context(getfile(str(d-dt.timedelta(days=1))),e)
        next_day=raw_context(getfile(str(d+dt.timedelta(days=1))),e)
        vg=g.filter((T("p_stop_id")==e["p_stop_id"])&(T("delta")==10)&T("gap").is_between(1,600))
        assert vg.height==e["run_length_10"]
        assert vg["stop_timestamp"].min()==e["start_10"] and vg["stop_timestamp"].max()==e["end_10"]
        def pick(w):
            return w["stop_timestamp"].item() if w.height else None
        before=raw.slice(x-1,1) if x else raw.head(0)
        after=raw.slice(y,1)
        result={**key,"n":e["n"],"missing":e["missing"],"longest":e["longest"],"raw_n":raw.height,"raw_missing":raw["move_timestamp"].null_count(),"raw_streak":g.height,"prior":pick(before),"raw_start":g["stop_timestamp"][0],"eligible_start":vg["stop_timestamp"][0],"reach10":e["reached_10"],"reach20":e["reached_20"],"raw_end":g["stop_timestamp"][-1],"following":pick(after),"next_day_first":pick(next_day.head(1)),"next_day_first_has_move":next_day["move_timestamp"][0] is not None,"prior_day_n":prev_day.height,"prior_day_missing":prev_day["move_timestamp"].null_count(),"next_day_n":next_day.height,"next_day_missing":next_day["move_timestamp"].null_count(),"raw_run_travel_available":g["travel_time_seconds"].count(),"raw_run_origin_dwell_available":g["p_dwell_time_seconds"].count(),"same_vehicle":vg.filter(T("p_vehicle_id")==T("vehicle_id")).height,"vehicle_ids":vg["vehicle_id"].n_unique(),"adjacent_moves_known":vg.filter(T("p_move_timestamp").is_not_null()&T("next_move_timestamp").is_not_null()).height,"median_gap":vg["gap"].median()}
        out.append(result)
        print(result)
        for tag,w in [("prior",before),("raw_start",g.head(1)),("eligible_start",vg.head(1)),("end",g.tail(1)),("following",after),("next_day_first",next_day.head(1))]:
            if w.height:
                samples.append({**key,"role":tag,**w.row(0,named=True)})
        for row in g.to_dicts():
            changes.append({**key,"eligibility":classify(row),**row})
    iso(pl.from_dicts(out,infer_schema_length=None),["prior","raw_start","eligible_start","reach10","reach20","raw_end","following","next_day_first"]).write_csv(ROOT/"raw_runs.csv")
    for data,name in [(changes,"raw_run_rows.csv"),(samples,"raw_boundaries.csv")]:
        iso(pl.from_dicts(data,infer_schema_length=None),["stop_timestamp","p_stop_timestamp","move_timestamp"]).write_csv(ROOT/name)
if __name__=="__main__":
    raw_checks(summary())
