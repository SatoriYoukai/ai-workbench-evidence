"""No reference counts are used here. Reconstruct tie differences in both half-years."""
from pathlib import Path
import sys
DEST=Path(__file__).resolve().parent
sys.path.insert(0,str(DEST.parent/"fieldaudit"))
from collect import CACHE,adjacent,csvblock,T,pl,G,Z,ROOT
def run():
    dates=[]
    with (DEST/"tie_changes.csv").open("w",encoding="utf-8",newline="") as fp:
        for day in pl.read_csv(DEST/"calendar.csv").filter((T("status")=="nonempty"))["date"]:
            file=CACHE/(day+"-subway-on-time-performance-v1.parquet")
            d=pl.read_parquet(file,columns=G+Z,parallel="none",low_memory=True).with_row_index("source")
            # Only trips with duplicated sequence values can be changed by the sort.
            keys=d.filter(pl.struct(G+["stop_sequence"]).is_duplicated()).select(G).unique()
            d=d.join(keys,on=G,how="semi",maintain_order="left")
            if not d.height:
                continue
            def candidate(df):
                order=df["source"]
                a,_=adjacent(df.drop("source"))
                a=a.filter((T("seqdiff")==10)&T("gap").is_between(1,600))
                return a.with_columns(order.gather(a["pos"]).alias("end_row"),order.gather(a["p_pos"]).alias("start_row"))
            left=candidate(d)
            right=candidate(d.sort(G+["stop_sequence","stop_id","source"]))
            changes=[]
            obj={"date":day,"tied_trips":keys.height}
            for name,f,s in [("source",left,right),("lexical",right,left)]:
                c=f.join(s.select(["start_row","end_row"]),on=["start_row","end_row"],how="anti").with_columns(pl.lit(name).alias("scheme"))
                assert not c["unambiguous"].sum()
                changes.append(c)
                obj["only_"+name]=c.height
                obj["miss_only_"+name]=c["null_move"].sum()
            csvblock(fp,pl.concat(changes).drop(["pos","p_pos"]),day)
            dates.append(obj)
    z=pl.from_dicts(dates)
    z.write_csv(DEST/"tie_by_day.csv")
    from inspect_runs import edge_days,getfile,ST,K
    d=getfile("2026-06-29").filter((T("route_id")=="Green-D")&(T("trip_id")=="76517117")&T("stop_sequence").is_between(540,590))
    d.write_csv(DEST/"june_tie.csv")
    c=pl.read_csv(DEST/"tie_changes.csv",schema_overrides={**ST,"trip_id":pl.String})
    changed=c.group_by(K+["date"]).agg(pl.len().alias("changes")).join(edge_days(),on=K+["date"],how="left").sort(["date",*K])
    changed.select("date",*K,"changes","n","missing","longest").write_csv(DEST/"tie_affected.csv")
    assert changed["missing"].max()==3 and not c.filter((T("scheme")=="source")&T("null_move")).height
    counts=[]
    for half in ["H1","H2"]:
        subset=z.filter((T("date")<"2026-07-01") if half=="H1" else (T("date")>="2026-07-01"))
        counts.append({"half":half,**subset.drop("date").sum().row(0,named=True)})
    pl.from_dicts(counts).write_csv(DEST/"tie_summary.csv")
    print(counts)
if __name__=="__main__":
    run()

