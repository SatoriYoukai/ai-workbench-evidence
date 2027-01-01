"""Compare file order and lexical order on tied sequences, preserving source row numbers."""
from collect import *
def run():
    dates=[]
    with (ROOT/"tie_changes.csv").open("w",encoding="utf-8",newline="") as fp:
        for day in pl.read_csv(ROOT/"calendar.csv").filter((T("date")>="2026-07-01")&(T("status")=="ok"))["date"]:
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
    z.write_csv(ROOT/"tie_by_day.csv")
    print(z.drop("date").sum().rows())
    print(pl.read_csv(ROOT/"tie_changes.csv",schema_overrides={"trip_id":pl.String,"stop_id":pl.String,"p_stop_id":pl.String}).filter(T("null_move")).select(["scheme","date","route_id","trip_id","p_stop_id","stop_id","p_stop_sequence","stop_sequence","start_row","end_row"]).rows())
if __name__=="__main__":
    run()
