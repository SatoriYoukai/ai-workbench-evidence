"""Condense the 20-row evidence and preserve the exact two excluded observations at the known Blue station."""
from verify_raw import *
def supplement():
    verified=list(readcsv("verified_20.csv"))
    objects={(x["date"],pack_id(x),x["mode"]):x for x in verified}
    contrast=[]
    extra=[]
    for key,w in objects.items():
        day,ident,mode=key
        if mode=="move" and (day,ident,"raw") not in objects:
            assert int(w["raw_known_inside"])>0
            extra.append(w)
        if mode!="middle":continue
        a=objects[(day,ident,"raw")]
        b=objects[(day,ident,"move")]
        obs={k:w[k] for k in ID+["direction","first_trip","reached_trip","last_trip","first_Boston","reached_Boston","last_Boston","reached_UTC","distinct_vehicles","neighbor_pairs","min_ac","max_ac"]}
        obs.update({"raw_n":a["n"],"raw_missing":a["missing"],"raw_longest":a["longest"],"move_longest":b["longest"],"middle_n":w["n"],"middle_missing":w["missing"],"middle_longest":w["longest"],"middle_day95":w["day95"],"known_in_raw_span":w["raw_known_inside"],"known_move_in_span":w["move_known_inside"],"raw_first_run_selection":a["middle_filter_reasons"]})
        assert int(w["raw_known_inside"])==0 and int(w["move_known_inside"])==0 and int(w["clock_tied_to_known"])==0
        contrast.append(obs)
    save("contrasts_20.csv",contrast)
    save("move_only_20.csv",extra)
    # Inspect explicitly nominated Wood Island on the four dates, retaining the raw neighbors.
    x=[w for w in readcsv("candidate_rows.csv.gz") if w["route_id"]=="Blue" and w["stop_id"]=="70050" and w["direction_id"].lower()=="true" and "2026-09-15"<=w["date"]<="2026-09-18"]
    x.sort(key=lambda w:(int(w["clock"]),w["trip_id"],int(w["stop_sequence"]),w["vehicle_id"],int(w["row"])))
    affected=[i for i,w in enumerate(x) if not w["stop_timestamp"]]
    assert len(affected)==693 and max(affected)-min(affected)+1==len(affected)
    raw_bad=[x[i] for i in affected if x[i]["middle"]!="true"]
    assert len(raw_bad)==2
    manifest=dict(date_rows())
    evidence=[]
    for item in raw_bad:
        d=read(manifest[item["date"]])
        t=d.filter((T("route_id")==item["route_id"])&(T("direction_id")==True)&(T("trip_id")==item["trip_id"]))
        seq=int(item["stop_sequence"])
        for r in t.filter(T("stop_sequence").is_between(seq-20,seq+20)).sort("stop_sequence").to_dicts():
            u,v=observed_time(r["move_timestamp"])
            a,b=observed_time(r["stop_timestamp"])
            evidence.append({**r,"move_UTC":u,"move_Boston":v,"stop_UTC":a,"stop_Boston":b})
    save("wood_island_exclusions.csv",evidence)
    unique=set()
    for z in readcsv("three_stops.csv"):
        assert int(z["a_stop"])<=int(z["move_timestamp"])<=int(z["c_stop"])
        assert 0<int(z["ac_gap"])<=1200 and not z["stop_timestamp"]
        unique.add((z["date"],z["row"]))
    assert len(unique)==sum(int(w["middle_longest"]) for w in contrast)
    print("Verified middle cases",len(contrast),"source rows",len(unique),"move-only cases",len(extra))
if __name__=="__main__":supplement()
