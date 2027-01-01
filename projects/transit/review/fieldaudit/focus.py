"""Inspect matched trips, raw rows and timing around the observed transition."""
from network_rollup import *
def focus():
    q=pl.read_parquet(ROOT/"focus_rows.parquet",parallel="none",low_memory=True)
    raw=pl.read_parquet(ROOT/"focus_raw.parquet",parallel="none",low_memory=True)
    elig=q.filter((T("seqdiff")==10)&T("gap").is_between(1,600))
    red=elig.filter(is_edge(*edges[0])).sort(["stop_timestamp","pos"])
    last=red.filter(~T("null_move")).tail(1).row(0,named=True)
    first=red.filter(T("stop_timestamp")>last["stop_timestamp"]).head(1).row(0,named=True)
    assert last["date"]==first["date"]
    assert last["pos"]==raw.filter(T("move_timestamp").is_not_null()).sort("stop_timestamp",nulls_last=False).tail(1)["pos"][0]
    assert first["pos"]==raw.filter(T("stop_timestamp")>last["stop_timestamp"]).sort("stop_timestamp").head(1)["pos"][0]
    with_time([last.copy(),first.copy()]).write_csv(ROOT/"transition.csv")
    from_ts=first["stop_timestamp"]
    cutoff=last["date"]
    # Test both adjacent edges on exactly the same source rows, not merely on the same route.
    u=elig.filter(is_edge(*edges[2])).select("date",T("pos").alias("p_pos"),T("null_move").alias("up_missing"))
    v=elig.filter(is_edge(*edges[3])).select("date",T("p_pos").alias("pos"),T("null_move").alias("down_missing"))
    red=red.join(u,on=["date","p_pos"],how="left",validate="m:1").join(v,on=["date","pos"],how="left",validate="m:1")
    both=T("up_missing").is_not_null()&T("down_missing").is_not_null()
    match=both&(~T("up_missing"))&(~T("down_missing"))
    h2=T("date")>="2026-07-01"
    after=(T("date")>cutoff)|((T("date")==cutoff)&(T("stop_timestamp")>=from_ts))
    cases=red.filter(h2&T("null_move")&T("p_dwell_time_seconds").is_not_null()).with_columns(T("p_dwell_time_seconds").is_between(0,T("gap")).alias("dwell_in_gap"),(T("p_stop_timestamp")+T("p_dwell_time_seconds")).alias("implied_move")).sort("stop_timestamp")
    with_time(cases.to_dicts()).write_csv(ROOT/"dwell_exceptions.csv")
    slices={"H2_before":h2&(~after),"after":after,"cutoff_before":(T("date")==cutoff)&(~after),"cutoff_after":(T("date")==cutoff)&after,**{k:between(*dates) for k,dates in windows.items()}}
    rows=[]
    for label,s in slices.items():
        d=red.filter(s)
        a=raw.filter(s)
        rr=d.select(pl.len().alias("n"),pl.sum("null_move","same_vehicle","unambiguous"),T("date").n_unique().alias("days"),
            count(T("null_move")&T("p_dwell_time_seconds").is_not_null(),"missing_with_dwell"),
            count(T("null_move")&T("travel_time_seconds").is_not_null(),"missing_with_travel"),
            count(T("null_move")&T("p_move_timestamp").is_not_null(),"missing_with_wrong_move"),
            count(T("p_move_timestamp").is_between(T("p_stop_timestamp"),T("stop_timestamp")),"wrong_move_in_range"),
            count(T("move_timestamp").is_between(T("p_stop_timestamp"),T("stop_timestamp")),"move_in_range"),
            count(both,"two_eligible_neighbors"),
            count(match,"both_neighbors_present"),
            count(match&T("null_move"),"missing_with_both_neighbors_present"),
            count(T("trip_id").str.contains("^[0-9]+$"),"numeric_trip"),
            count(T("null_move")&T("trip_id").str.contains("^[0-9]+$"),"numeric_trip_missing"),
            T("vehicle_id").n_unique().alias("vehicles"),
            T("gap").median().alias("median_gap"),T("gap").min().alias("min_gap"),T("gap").max().alias("max_gap"),
        ).row(0,named=True)
        rr.update({"window":label,"raw_rows":a.height,"raw_days":a["date"].n_unique(),"raw_missing":a["move_timestamp"].null_count(),"raw_stop_missing":a["stop_timestamp"].null_count(),"raw_travel_missing":a["travel_time_seconds"].null_count()})
        rows.append(rr)
        if label in ["H2_before","after","late","full","cutoff_after","cutoff_before"]:
            print(rr)
    raw_all=raw.filter(after)
    assert raw_all["move_timestamp"].count()==0
    assert raw_all["stop_timestamp"].null_count()==0
    assert raw_all["travel_time_seconds"].count()==0
    print("Onset day raw without stop",raw.filter((T("date")==cutoff)&T("stop_timestamp").is_null()).height)
    print("Last raw",raw_all.sort("stop_timestamp").tail(1).row(0,named=True))
    print("Nonstandard raw direction/station",raw.filter((T("direction")!="South")|(T("parent_station")!="place-dwnxg")).height)
    pl.from_dicts(rows).select("window",pl.exclude("window")).write_csv(ROOT/"focus_windows.csv")
    with_time(raw_all.sort("stop_timestamp").tail(1).to_dicts()).write_csv(ROOT/"last_raw.csv")
if __name__=="__main__":
    focus()
