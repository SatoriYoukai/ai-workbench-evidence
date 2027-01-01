"""Only this step reads the main analysis outputs. Compare all alert cells and all JSON fields."""
from inspect_runs import *
def compare():
    def rows(path):
        with path.open(encoding="utf-8-sig",newline="") as inp:
            return list(csv.DictReader(inp))
    def key(row):
        return tuple(row[k] for k in ["date",*K])
    reps=rows(ROOT/"representatives.csv")
    pos={(key(w),w["position"]):w for w in reps if w["threshold"]=="20"}
    independently=[]
    for w in rows(ROOT/"all_alerts.csv"):
        if w["daily95"]!="1" and w["run_20"]!="1":
            continue
        first=pos.get((key(w),"start"),{})
        target=pos.get((key(w),"reached"),{})
        independently.append(dict(service_date=w["date"],route_id=w["route_id"],direction_id=w["direction_id"].title(),prev_id=w["p_stop_id"],stop_id=w["stop_id"],prev_station=w["p_parent_station"],parent_station=w["parent_station"],eligible=w["n"],missing=w["missing"],longest=w["longest"],day95=w["daily95"],streak=w["run_20"],first_trip=first.get("trip_id",""),first_b_stop_boston=first.get("stop_timestamp_Boston",""),threshold_trip=target.get("trip_id",""),threshold_b_stop_boston=target.get("stop_timestamp_Boston","")))
    def k(r):
        return tuple(r[x] for x in ("service_date","route_id","direction_id","prev_id","stop_id","prev_station","parent_station"))
    independently.sort(key=k)
    with (ROOT/"alerts_rebuilt.csv").open("w",encoding="utf-8",newline="") as out:
        writer=csv.DictWriter(out,fieldnames=independently[0].keys())
        writer.writeheader()
        writer.writerows(independently)
    cal=rows(ROOT/"calendar.csv")
    sensitivity=rows(ROOT/"sensitivity.csv")
    reference={"files":sum(d["status"]!="unlisted" for d in cal),"threshold":20,"empty_files":[d["date"] for d in cal if d["status"]=="empty"],"totals":{},"sensitivity":[],"flagged_pair_days":len(independently)}
    for w in sensitivity:
        if w["period"]=="year": continue
        half="2026_"+w["period"]
        if w["threshold"]=="20":
            reference["totals"][half]=dict(days=int(w["listed"]),raw_rows=int(w["raw_rows"]),empty_files=int(w["listed"])-int(w["nonempty"]),eligible=int(w["eligible"]),missing=int(w["missing"]))
        reference["sensitivity"].append(dict(period=half,min_rows=int(w["threshold"]),days_and_pairs=int(w["edge_days"]),qualified=int(w["n_ge_threshold"]),streak=int(w["run_rule"]),day95=int(w["day_rule_variable_n"]),both=int(w["both"])))
    (ROOT/"monitor_rebuilt.json").write_text(json.dumps(reference,indent=2),encoding="utf-8")
    # No upstream alert or summary read happens before the independent files are saved.
    given=BASE/"data"/"monitor"
    actual=rows(given/"alerts.csv")
    actual_summary=json.loads((given/"monitor.json").read_text(encoding="utf-8-sig"))
    z={k(w):w for w in actual}
    q={k(w):w for w in independently}
    summary={"row_count":len(independently),"column_count":len(independently[0]),"distinct_keys_independent":len(q),"distinct_keys_given":len(z),"original_order_matches":actual==independently,"keyed_rows_match":q==z,"json_object_matches":actual_summary==reference,"only_independent":sorted(q.keys()-z.keys()),"only_given":sorted(z.keys()-q.keys()),"cell_differences":[]}
    for name in sorted(q.keys()&z.keys()):
        for c in q[name].keys()|z[name].keys():
            if q[name].get(c)!=z[name].get(c):
                summary["cell_differences"].append([name,c,q[name].get(c),z[name].get(c)])
    summary["input_sha256"]={f.name:hashlib.sha256(f.read_bytes()).hexdigest() for f in [given/"alerts.csv",given/"monitor.json",BASE/"review"/"monitor_protocol.md",BASE/"data"/"manifest.csv",BASE/"data"/"prehistory.csv"]}
    (ROOT/"comparison.json").write_text(json.dumps(summary,indent=2),encoding="utf-8")
    print(summary)
    assert len(actual)==len(z)==len(independently)==len(q) and q==z and actual_summary==reference
if __name__=="__main__":
    compare()
