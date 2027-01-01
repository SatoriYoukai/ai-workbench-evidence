"""Read two supplied output files only after independent scan and reconstruction."""
from rollup import *
def compare():
    labels={"raw":"all","move":"move","middle":"interior"}
    rows=list(readcsv("calendar.csv"))
    summary={"files":sum(r["status"]!="not_listed" for r in rows),"empty_files":[r["date"] for r in rows if r["status"]=="empty"],"threshold":20,"counts":{},"sensitivity":[]}
    for w in readcsv("sensitivity.csv"):
        if w["period"]!="year":continue
        name=labels[w["mode"]]
        summary["counts"][name]={"rows":int(w["n"]),"missing":int(w["missing"]),"station_days":int(w["station_days"])}
        summary["sensitivity"].append(dict(scope=name,level=int(w["threshold"]),qualified=int(w["n_at_least_t"]),day95=int(w["daily95"]),streak=int(w["run"]),both=int(w["both"])))
    summary["sensitivity"].sort(key=lambda r:(r["scope"],r["level"]))
    independent=[]
    for w in readcsv("alerts.csv"):
        if w["threshold"]!="20":continue
        independent.append(dict(service_date=w["date"],scope=labels[w["mode"]],**{k:w[k] for k in K},n=w["n"],null_stop=w["missing"],longest=w["longest"],day95=w["day"],streak=w["run"],first_trip=w["first_trip"],first_proxy_boston=w["first_Boston"],threshold_trip=w["reached_trip"],threshold_proxy_boston=w["reached_Boston"]))
    save("alerts_rebuilt.csv",independent)
    (ROOT/"monitor_rebuilt.json").write_text(json.dumps(summary,indent=2),encoding="utf-8")
    other=BASE/"data"/"stops"
    with (other/"stop_alerts.csv").open("r",encoding="utf-8-sig",newline="") as fp:target=list(csv.DictReader(fp))
    tsummary=json.loads((other/"stop_monitor.json").read_text(encoding="utf-8-sig"))
    def index(a):
        return {tuple(r[k] for k in ["service_date","scope",*K]):r for r in a}
    left=index(independent)
    right=index(target)
    diff=[]
    for label in sorted(set(left)&set(right)):
        for k in sorted(set(left[label])|set(right[label])):
            if left[label].get(k)!=right[label].get(k):diff.append([label,k,left[label].get(k),right[label].get(k)])
    checks={"alert_count":len(independent),"target_count":len(target),"columns":len(independent[0]),"matches_by_station_day":left==right,"raw_order_equal":independent==target,"json_match":tsummary==summary,"only_independent":sorted(set(left)-set(right)),"only_target":sorted(set(right)-set(left)),"differences":diff,"sha256":{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in [other/"stop_alerts.csv",other/"stop_monitor.json",BASE/"review"/"stop_monitor_protocol.md",BASE/"data"/"manifest.csv",BASE/"data"/"prehistory.csv"]}}
    (ROOT/"comparison.json").write_text(json.dumps(checks,indent=2),encoding="utf-8")
    print(checks)
    assert len(independent)==len(left)==len(right)==len(target) and left==right and tsummary==summary
if __name__=="__main__":compare()
