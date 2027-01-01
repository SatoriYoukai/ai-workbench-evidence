"""Independently verify flagged station days with raw trip maps and sequential null counters."""
from rollup import *
from statistics import median
import itertools
def pack_id(r):
    return (r["route_id"],str(r["direction_id"]).lower(),r["stop_id"],r["parent_station"])
def trip_key(r):
    return (r["route_id"],r["direction_id"],r["trip_id"])
def cclock(r):
    return r["move_timestamp"] if r["move_timestamp"] is not None else r["stop_timestamp"]
def raw_order(r):
    return (cclock(r),r["trip_id"],r["stop_sequence"],r["vehicle_id"] is None,r["vehicle_id"] or "",r["row"])
def raw_streak(rows):
    spans=[]
    i=0
    while i<len(rows):
        if rows[i]["stop_timestamp"] is not None:
            i+=1
            continue
        j=i+1
        while j<len(rows) and rows[j]["stop_timestamp"] is None:j+=1
        spans.append((i,j))
        i=j
    return spans
def truth(r,trips):
    if r["move_timestamp"] is None:return False,None,None,"no_move"
    if not r["vehicle_id"]:return False,None,None,"no_vehicle"
    seq=r["stop_sequence"]
    refs=trips[trip_key(r)]
    if len(refs.get(seq,[]))!=1:return False,None,None,"duplicate_b"
    for k,letter in [(seq-10,"a"),(seq+10,"c")]:
        if not refs.get(k):return False,None,None,"absent_"+letter
        if len(refs[k])!=1:return False,None,None,"duplicate_"+letter
    a=refs[seq-10][0]
    c=refs[seq+10][0]
    if any(t["vehicle_id"]!=r["vehicle_id"] for t in [a,c]):return False,a,c,"vehicle_mismatch"
    v=a["stop_timestamp"];w=c["stop_timestamp"];m=r["move_timestamp"]
    if v is None or w is None:return False,a,c,"missing_neighbor_arrival"
    if not 0<w-v<=1200:return False,a,c,"outside_1200"
    if not v<=m<=w:return False,a,c,"move_outside"
    return True,a,c,"kept"
def clocks(r):
    if r is None:return dict(row=None,trip_id=None,clock=None,clock_UTC="",clock_Boston="",move_timestamp=None,stop_timestamp=None)
    t=cclock(r)
    u,l=observed_time(t)
    return dict(row=r["row"],trip_id=r["trip_id"],clock=t,clock_UTC=u,clock_Boston=l,move_timestamp=r["move_timestamp"],stop_timestamp=r["stop_timestamp"])
def verify_records(fp):
    manifest={d:r for d,r in date_rows()}
    expected={(w["date"],pack_id(w),w["mode"],int(w["threshold"])):w for w in readcsv("alerts.csv")}
    touched=set()
    summary=[]
    details=[]
    removed=[]
    whole_without_run=[]
    evidence_writer=None
    evidence_count=0
    counts=collections.Counter()
    for day,events in itertools.groupby(readcsv("candidate_rows.csv.gz"),key=lambda x:x["date"]):
        cand=list(events)
        keys={pack_id(x) for x in cand}
        d=read(manifest[day])
        # Use original row IDs only to select candidate trip groups for this second check.
        # Check candidate station coverage against all raw rows bearing the station IDs.
        station_ids={key[2] for key in keys}
        all_stops=d.filter(T("stop_id").is_in(list(station_ids)))
        expected_rows={r["row"] for r in all_stops.iter_rows(named=True) if pack_id(r) in keys}
        assert expected_rows=={int(x["row"]) for x in cand}
        raw=d.join(all_stops.select(G).unique(),on=G,how="semi")
        trips=collections.defaultdict(lambda:collections.defaultdict(list))
        raw_rows={}
        for r in raw.iter_rows(named=True):
            trips[trip_key(r)][r["stop_sequence"]].append(r)
            raw_rows[r["row"]]=r
        results=collections.defaultdict(list)
        matches={}
        for saved in cand:
            r=raw_rows[int(saved["row"])]
            key=pack_id(r)
            assert key==pack_id(saved)
            flag,a,c,reason=truth(r,trips)
            assert flag==(saved["middle"].lower()=="true")
            assert cclock(r)==int(saved["clock"])
            if flag:
                assert (a["row"],c["row"])==(int(saved["a_row"]),int(saved["c_row"]))
            counts[reason]+=1
            results[key].append(r)
            matches[r["row"]]=(flag,a,c,reason)
        for key,rows in sorted(results.items()):
            ident={"date":day,**dict(zip(K,key))}
            assert rows==sorted(rows,key=raw_order)
            order={r["row"]:i for i,r in enumerate(rows)}
            moved=[r for r in rows if r["move_timestamp"] is not None]
            core=[r for r in moved if matches[r["row"]][0]]
            for mode,subset in [("raw",rows),("move",moved),("middle",core)]:
                runs=raw_streak(subset)
                n=len(subset); m=sum(1 for r in subset if r["stop_timestamp"] is None)
                longest=max((j-i for i,j in runs),default=0)
                for t in TH:
                    lookup=(day,key,mode,t)
                    spans=[(i,j) for i,j in runs if j-i>=t]
                    whole=n>=t and 20*m>=19*n
                    assert (lookup in expected)==bool(whole or spans)
                    if lookup not in expected:continue
                    touched.add(lookup)
                    row=expected[lookup]
                    assert [int(row[k]) for k in ["n","missing","longest","run","day","count"]]==[n,m,longest,int(bool(spans)),int(whole),len(spans)]
                    if not spans:
                        if t==20:
                            i,j=max(runs,key=lambda r:r[1]-r[0])
                            whole_without_run.append({**ident,"mode":mode,"n":n,"missing":m,"longest":longest,"longest_first_row":subset[i]["row"],"longest_last_row":subset[j-1]["row"],"first_trip":subset[i]["trip_id"],"last_trip":subset[j-1]["trip_id"],"first_Boston":observed_time(cclock(subset[i]))[1],"last_Boston":observed_time(cclock(subset[j-1]))[1]})
                        continue
                    i,j=spans[0]
                    portion=subset[i:j]
                    for p,idx in [("first",i),("reached",i+t-1),("last",j-1)]:
                        r=subset[idx]
                        assert int(row[p+"_row"])==r["row"] and row[p+"_trip"]==r["trip_id"] and int(row[p+"_time"])==cclock(r)
                    if t!=20:continue
                    lo=order[portion[0]["row"]];hi=order[portion[-1]["row"]]
                    inside=rows[lo:hi+1]
                    skipped_known=[r for r in inside if r["stop_timestamp"] is not None]
                    skipped_move_known=[r for r in skipped_known if r["move_timestamp"] is not None]
                    obj={**ident,"direction":portion[0]["direction"],"mode":mode,"n":n,"missing":m,"day95":int(whole),"longest":longest,"runs20":len(spans),"first_length":len(portion),
                        "first_Boston":row["first_Boston"],"reached_Boston":row["reached_Boston"],"last_Boston":row["last_Boston"],"first_UTC":row["first_UTC"],"reached_UTC":row["reached_UTC"],"last_UTC":row["last_UTC"],
                        "first_trip":row["first_trip"],"reached_trip":row["reached_trip"],"last_trip":row["last_trip"],"distinct_vehicles":len({r["vehicle_id"] for r in portion}),
                        "raw_span_n":len(inside),"raw_known_inside":len(skipped_known),"move_known_inside":len(skipped_move_known),"raw_day_longest":max((v-u for u,v in raw_streak(rows)),default=0),"move_day_longest":max((v-u for u,v in raw_streak(moved)),default=0)}
                    clocks_seen={cclock(r) for r in portion}
                    obj["clock_tied_to_known"]=sum(r["stop_timestamp"] is not None and cclock(r) in clocks_seen for r in subset)
                    why=collections.Counter(matches[r["row"]][3] for r in portion)
                    obj["middle_filter_reasons"]=json.dumps(dict(sorted(why.items())),ensure_ascii=False)
                    obj["kept_middle"]=why["kept"]
                    if mode!="raw":
                        for skipped in skipped_known:
                            removed.append({**ident,"mode":mode,"reason":matches[skipped["row"]][3],**clocks(skipped)})
                    if mode=="middle":
                        pieces=[matches[r["row"]][1:3] for r in portion]
                        ends=collections.Counter((a["stop_id"],a["parent_station"],c["stop_id"],c["parent_station"]) for a,c in pieces)
                        gaps=[c["stop_timestamp"]-a["stop_timestamp"] for a,c in pieces]
                        obj.update({"neighbor_pairs":json.dumps([[*pair,count] for pair,count in sorted(ends.items())],ensure_ascii=False),"min_ac":min(gaps),"median_ac":median(gaps),"max_ac":max(gaps)})
                    summary.append(obj)
                    for p,idx in [("before",i-1),("first",i),("reached",i+t-1),("last",j-1),("after",j)]:
                        r=subset[idx] if 0<=idx<n else None
                        details.append({**ident,"mode":mode,"role":p,**clocks(r)})
                    if mode=="middle":
                        for rank,r in enumerate(portion,1):
                            _,a,c,_=matches[r["row"]]
                            ac=c["stop_timestamp"]-a["stop_timestamp"]
                            am=r["move_timestamp"]-a["stop_timestamp"]
                            assert 0<=am<=ac<=1200 and r["stop_timestamp"] is None
                            item={**ident,"direction":r["direction"],"rank":rank,"vehicle_id":r["vehicle_id"],"sequence":r["stop_sequence"],**clocks(r),
                                "a_row":a["row"],"a_id":a["stop_id"],"a_station":a["parent_station"],"a_stop":a["stop_timestamp"],"a_Boston":observed_time(a["stop_timestamp"])[1],
                                "c_row":c["row"],"c_id":c["stop_id"],"c_station":c["parent_station"],"c_stop":c["stop_timestamp"],"c_Boston":observed_time(c["stop_timestamp"])[1],"ac_gap":ac,"am_gap":am}
                            if evidence_writer is None:
                                evidence_writer=csv.DictWriter(fp,fieldnames=list(item.keys()))
                                evidence_writer.writeheader()
                            evidence_writer.writerow(item)
                            evidence_count+=1
    assert touched==set(expected)
    fieldnames=list(dict.fromkeys(c for z in summary for c in z))
    save("verified_20.csv",summary,fieldnames)
    mid=[z for z in summary if z["mode"]=="middle"]
    save("middle_evidence.csv",mid,fieldnames)
    save("representatives.csv",details)
    save("filtered_valid_rows.csv",removed,[*ID,"mode","reason",*clocks(None).keys()])
    save("daily_only.csv",whole_without_run,[*ID,"mode","n","missing","longest","longest_first_row","longest_last_row","first_trip","last_trip","first_Boston","last_Boston"])

    res={"checked_alerts_all_thresholds":len(touched),"daily_only_at_20":len(whole_without_run),"streaks_at_20":len(summary),"middle_first_runs_at_20":len(mid),"middle_first_run_rows":evidence_count,"raw_rows_at_any_candidate":sum(counts.values()),"retention_reasons_for_candidate_rows":counts}
    (ROOT/"verification.json").write_text(json.dumps(res,indent=2),encoding="utf-8")
    print(res)
def verify():
    with (ROOT/"three_stops.csv").open("w",encoding="utf-8",newline="") as fp:
        verify_records(fp)
if __name__=="__main__":verify()


