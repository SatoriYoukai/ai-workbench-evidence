"""Create all-network, per-window and focus-edge reports from collect.py and ties.py."""
from collect import *
from zoneinfo import ZoneInfo
import calendar
windows={
    "prehistory":("2026-01-01","2026-06-30"),
    "full":("2026-07-01","2026-12-30"),
    "early":("2026-07-01","2026-10-14"),
    "late":("2026-10-15","2026-12-30"),
    "before_change_days":("2026-07-01","2026-08-12"),
    "after_change_days":("2026-08-14","2026-12-30"),
}
for month in range(1,13):
    lo=f"2026-{month:02d}"
    windows[lo]=(lo+"-01",lo+f"-{min(30 if month==12 else 31,calendar.monthrange(2026,month)[1]):02d}")
edges=[("70075","70077"),("70078","70076"),("70073","70075"),("70077","70079")]
def is_edge(u,v):
    return (T("route_id")=="Red")&(T("direction_id")==((u,v)==edges[1]))&(T("p_stop_id")==u)&(T("stop_id")==v)
def between(lo,hi):
    return T("date").is_between(pl.lit(lo),pl.lit(hi))
def show_time(sec,zone):
    return dt.datetime.fromtimestamp(sec,zone).isoformat() if sec is not None else ""
def with_time(rows):
    for row in rows:
        for k in ["p_stop_timestamp","move_timestamp","stop_timestamp"]:
            for zone,tag in [(dt.timezone.utc,"UTC"),(ZoneInfo("America/New_York"),"Boston")]:
                row[k+"_"+tag]=show_time(row.get(k),zone)
    return pl.from_dicts(rows,infer_schema_length=None)
def network():
    st={"p_stop_id":pl.String,"stop_id":pl.String}
    d=pl.read_csv(ROOT/"edge_day.csv",schema_overrides=st)
    cal=pl.read_csv(ROOT/"calendar.csv")
    tie=pl.read_csv(ROOT/"tie_changes.csv",schema_overrides={**st,"trip_id":pl.String})
    ex=pl.read_parquet(next(CACHE.glob("2026-07-30*parquet")),parallel="none",low_memory=True).with_row_index("row").filter((T("route_id")=="Green-D")&(T("trip_id")=="76509555")&T("stop_sequence").is_between(530,590))
    ex.write_csv(ROOT/"tie_example.csv")
    assert not d.select(pl.struct(K+["date"]).is_duplicated().any()).item()
    mets=[k for k in d.columns if k not in K+["date"]]
    variants=["base","short","positive","vehicle","unique","known_or_not"]
    # Reconstruct lexical daily denominators directly from the symmetric difference.
    ch=tie.with_columns(pl.when(T("scheme")=="lexical").then(1).otherwise(-1).alias("sgn")).group_by(K+["date"]).agg(pl.sum("sgn").alias("dn"),(T("sgn")*T("null_move").cast(pl.Int32)).sum().alias("dm"))
    # A lexical-only edge can be absent on a date in the file-order table.
    d=d.join(ch,on=K+["date"],how="full",coalesce=True).with_columns(pl.col(mets).fill_null(0)).with_columns((T("n_base")+T("dn").fill_null(0)).alias("n_lex"),(T("miss_base")+T("dm").fill_null(0)).alias("miss_lex"))
    summaries=[]
    focused=[]
    all_edges=[]
    for name,(lo,hi) in windows.items():
        here=d.filter(between(lo,hi))
        days=cal.filter(between(lo,hi))
        variants_now=variants+(["lex"] if lo>="2026-07-01" else [])
        mm=mets+(["n_lex","miss_lex"] if lo>="2026-07-01" else [])
        r=here.group_by(K).agg(pl.sum(*mm),*[(T("n_"+v)>=20).sum().alias("days20_"+v) for v in variants_now],(T("n_base")>0).sum().alias("days_any")).with_columns(pl.lit(name).alias("window"))
        r=r.with_columns(*[(T("miss_"+v)/T("n_"+v)).fill_nan(None).alias("rate_"+v) for v in variants_now])
        r=r.sort(["days20_base","rate_base"]+K,descending=[True,True]+[False]*len(K))
        all_edges.append(r)
        focused.append(r.filter(pl.any_horizontal([is_edge(*e) for e in edges])))
        for v in variants_now:
            n,m="n_"+v,"miss_"+v
            recurring=r.filter(T("days20_"+v)>=30).sort(["rate_"+v]+K,descending=[True]+[False]*len(K))
            flags=recurring.filter(20*T(m)>=19*T(n))
            top=recurring.head(2).to_dicts()
            row=dict(window=name,variant=v,lo=lo,hi=hi,dates=days.height,usable_dates=days.filter(T("status")=="ok").height,
                     raw_rows=days["n_rows"].sum(),eligible=r[n].sum(),missing=r[m].sum(),
                     seen_pairs=r.filter(T(n)>0).height,recurring=recurring.height,flagged=flags.height,recurring_n=recurring[n].sum(),recurring_missing=recurring[m].sum())
            for i,e in enumerate(top,1):
                row["pair"+str(i)]="|".join(str(e[k]) for k in K[:4])
                row["n"+str(i)]=e[n]
                row["miss"+str(i)]=e[m]
            summaries.append(row)
    roll=pl.concat(all_edges,how="diagonal")
    roll.write_csv(ROOT/"network_pairs.csv")
    pl.concat(focused,how="diagonal").write_csv(ROOT/"red_controls.csv")
    pl.from_dicts(summaries,infer_schema_length=None).write_csv(ROOT/"network_screen.csv")
    roll.group_by("window").agg(pl.sum(*mets)).sort("window").write_csv(ROOT/"identity_tests.csv")
    print("Windows",len(windows),"pair summaries",roll.height)
    print("Full and late:")
    for z in summaries:
        if z["window"] in ["full","late"]:
            print(z)
if __name__=="__main__":
    network()

