"""Offline context checks. The station mapping follows the audit, not vice versa."""
import csv,datetime as dt,sys,json,gzip,argparse
from collections import Counter,defaultdict
from pathlib import Path
from stop_inputs import file_hash,ROOT,ET
sys.path.insert(0,str(ROOT/"src"))
from stop_monitor import daily,reader
DATA=ROOT/"data"
STOPS=DATA/"stops"
# Station names in public notices, both directions. Back Bay is between Mass Ave and Tufts.
CASES={
    703506:("Blue",20260323,1,"70043 70044 70045 70046"),
    1007735:("Blue",20260430,1,"70049 70050"),
    1014066:("Blue",20260604,1,"70053 70054 70055 70056"),
    1015583:("Blue",20260611,1,"70045 70046 70047 70048"),
    1021059:("Blue",20260709,1,"70059 70060"),
    1025500:("Blue",20260802,1,"70059 70060"),
    1034018:("Orange",20260921,1,"70026 70027"),
    1037687:("Orange",20261010,3,"70032 70033"),
    1038140:("Orange",20261010,3,"70032 70033"),
    1040306:("Orange",20261031,2,"70028 70029"),
    1040920:("Red",20261024,2,"70103 70104"),
    1050680:("Orange",20261213,1,"70012 70013 70014 70015 70016 70017"),
}

def rows(p):
    opener=gzip.open if p.suffix==".gz" else open
    with opener(p,"rt",encoding="utf-8-sig",newline="") as f:yield from csv.DictReader(f)

def write(path,records):
    records=list(records)
    with path.open("x",encoding="utf8",newline="") as f:
        w=csv.DictWriter(f,fieldnames=records[0].keys(),lineterminator="\n")
        w.writeheader();w.writerows(records)

def iso(t):
    return dt.datetime.fromtimestamp(t,ET).isoformat() if t is not None else ""

def date(day):
    return dt.datetime.strptime(str(day),"%Y%m%d").date()


def load(c):
    folder=DATA/"stop_inputs"
    metadata=json.loads((folder/"manifest.json").read_text(encoding="utf8"))
    for key,rec in metadata.items():
        if key=="alerts":continue  # Exploratory context subset is unnecessary for the planned-stop check.
        path=folder/(key+".parquet")
        if file_hash(path)!=rec["sha256"]:raise ValueError(key)
        c.read_parquet(str(path)).create_view(key)
    path=DATA/"signal_inputs"/"signal.parquet"
    if file_hash(path)!=json.loads(path.with_suffix(".json").read_text())["sha256"]:raise ValueError(path)
    c.read_parquet(str(path)).create_view("sig")

def plans(c,days):
    d={}
    for current in sorted(days):
        stamp=int(current.replace("-",""))
        weekday=("monday","tuesday","wednesday","thursday","friday","saturday","sunday")[date(stamp).weekday()]
        q=f"""WITH service AS (
          SELECT DISTINCT service_id FROM calendar WHERE
            {stamp} BETWEEN gtfs_active_date AND gtfs_end_date AND
            {stamp} BETWEEN start_date AND end_date AND {weekday}=1
        ), altered AS (
          SELECT DISTINCT service_id,exception_type FROM calendar_dates
          WHERE {stamp}=date AND {stamp} BETWEEN gtfs_active_date AND gtfs_end_date
        ), valid AS (
          SELECT * FROM service WHERE service_id NOT IN (SELECT service_id FROM altered WHERE exception_type=2)
          UNION SELECT service_id FROM altered WHERE exception_type=1
        )
        SELECT DISTINCT t.route_id,t.direction_id,t.trip_id,s.stop_id,s.stop_sequence,s.pickup_type,s.drop_off_type
        FROM valid JOIN trips t USING (service_id) JOIN stop_times s USING(trip_id)
        WHERE {stamp} BETWEEN t.gtfs_active_date AND t.gtfs_end_date AND
              {stamp} BETWEEN s.gtfs_active_date AND s.gtfs_end_date"""
        for line,dr,trip,sid,seq,pick,drop in c.execute(q).fetchall():
            key=(current,line,dr,trip,sid)
            if key in d:raise ValueError("Repeated plan",key)
            d[key]=(seq,pick,drop)
    return d

def calendar_check(c,cache,out):
    alarms=[r for r in rows(STOPS/"stop_alerts.csv") if r["scope"]=="interior"]
    dates={r["service_date"] for r in alarms}
    plan=plans(c,dates)
    manifests={r["service_date"]:r for r in rows(DATA/"manifest.csv")}
    table=[];events=[]
    for current in sorted(dates):
        src=manifests[current]
        path=cache/src["file_url"].split("/")[-1]
        if file_hash(path)!=src["sha256"]:raise ValueError(path.name)
        day,_,records=daily(c,path)
        if day!=current:raise ValueError(day)
        raw={}
        q=c.execute("""SELECT route_id,direction_id,trip_id,stop_id,stop_sequence,vehicle_id,stop_timestamp
             FROM read_parquet(?) WHERE stop_id IN ('70050','70103','70028','70029')""",[str(path)])
        for route,dr,trip,sid,seq,vehicle,a in q.fetchall():
            key=(route,int(dr),trip,sid)
            if key in raw:raise ValueError("Repeated actual",key)
            raw[key]=(seq,vehicle,a)

        for alert in [r for r in alarms if r["service_date"]==day]:
            route=alert["route_id"];stop=alert["stop_id"];direction=int(alert["direction_id"]=="True")
            active=[v for (d,line,dr,trip,sid),v in plan.items() if (d,line,dr,sid)==(day,route,direction,stop)]
            counts=Counter()
            for line,dr,sid,parent,m,t,missing,has,interior in records:
                if not interior or (line,dr,sid)!=(route,direction,stop):continue
                seq,v,a=raw[line,int(dr),t,sid]
                ps,pick,drop=plan.get((day,line,int(dr),t,sid),(None,None,None))
                if ps is None:label="not_matched"
                elif pick==0 and drop==0:label="both"
                elif pick==0 or drop==0:label="one"
                else:label="neither_regular"
                counts["n"]+=1
                if missing:
                    counts["missing"]+=1
                    counts[label]+=1
                    counts["seq_equal"]+=int(ps==seq)
                    counts["added"]+=int(t.startswith("ADDED-"))
                    counts["nonrev_prefix"]+=int(t.startswith("NONREV-"))
                events.append(dict(service_date=day,route_id=line,direction_id=int(dr),stop_id=sid,trip_id=t,
                           vehicle=v,move_boston=iso(m),stop_boston=iso(a),stop_missing=int(missing),
                           plan_match=label,actual_sequence=seq,plan_sequence=ps,pickup=pick,dropoff=drop))
            assert counts["n"]==int(alert["n"]) and counts["missing"]==int(alert["null_stop"])
            table.append(dict(service_date=day,route_id=route,direction_id=direction,stop_id=stop,
                      plan_rows=len(active),plan_both=sum(p==0 and d==0 for _,p,d in active),
                      interior=counts["n"],missing=counts["missing"],longest=int(alert["longest"]),
                      **{"missing_"+k:counts[k] for k in ("both","one","neither_regular","not_matched","seq_equal","added","nonrev_prefix")}))
    write(out/"plan_days.csv",table)
    write(out/"plan_events.csv",events)
    print("Interior alarm days",len(table),"rows",len(events),"missing",sum(r["missing"] for r in table))

def texts(c,out):
    words=[]
    for name in ("maintenance","work","upgrades","repairs"):
        n,ids=c.execute("SELECT count(*),count(distinct id) FROM sig WHERE "+name).fetchone()
        words.append(dict(label=name,rows=n,ids=ids))
    write(out/"phrase_counts.csv",words)
    statements=c.execute("""SELECT id,route,cause,effect_detail,created,modified,closed,a,b,title,count(*)
         FROM sig WHERE maintenance GROUP BY ALL ORDER BY 1,2,3,4,5,6,7,8,9,10""").fetchall()
    assert set(CASES)=={r[0] for r in statements}
    events=[]
    for code,line,cause,effect,created,changed,closed,a,b,title,n in statements:
        route,begin,length,sids=CASES[code]
        assert route==line
        events.append(dict(id=code,line=line,cause=cause,effect_detail=effect,
                      created=iso(created),modified=iso(changed),closed=iso(closed),
                      start=iso(a),end=iso(b),title=title,affected_rows=n,selected_stops=sids,
                      audit_first_service_date=begin,audit_duration_days=length))
    write(out/"signal_versions.csv",events)


def controls(out):
    lookup=defaultdict(set)
    names={r["stop_id"]:r["name"] for r in rows(DATA/"station_names.csv")}
    for code,(line,begin,length,sids) in CASES.items():
        for k in range(length):
            day=(date(begin)+dt.timedelta(days=k)).isoformat()
            for sid in sids.split():lookup[day,line,sid].add(str(code))
    for r in rows(STOPS/"stop_alerts.csv"):
        if r["scope"]=="interior":
            lookup[r["service_date"],r["route_id"],r["stop_id"]].add("observed")
    requests={}
    for (day,line,sid),codes in sorted(lookup.items()):
        observations=int("observed" in codes)
        for offset in ([-14,-7,0,7,14] if observations else [0]):
            target=(dt.date.fromisoformat(day)+dt.timedelta(days=offset)).isoformat()
            key=(target,line,sid)
            if key in requests:raise ValueError(key)
            requests[key]=dict(day=target,line=line,stop=sid,name=names[sid],base_day=day,
                alert_id="|".join(sorted(codes-{"observed"})),within_section=int(sid in ("70014","70015")),
                offset_days=offset,alarm_on_base_day=observations)

    empty=json.loads((STOPS/"stop_monitor.json").read_text())["empty_files"]
    calendar={r["service_date"] for p in ("manifest.csv","prehistory.csv") for r in rows(DATA/p)}
    for r in rows(STOPS/"stop_days.csv.gz"):
        key=(r["service_date"],r["route_id"],r["stop_id"])
        if key not in requests:continue
        item=requests[key]
        prefix=r["scope"]
        if prefix+"_n" in item:raise ValueError("Repeated key",key)
        for field in ("n","null_stop","longest"):item[prefix+"_"+field]=int(r[field])
    for (day,line,sid),item in requests.items():
        item["source_status"]=("not_listed" if day not in calendar else "empty_file" if day in empty else
            "no_rows" if "all_n" not in item else "present")
        for prefix in ("all","move","interior"):
            for field in ("n","null_stop","longest"):item.setdefault(prefix+"_"+field,None)
        if not item["offset_days"]:
            assert item["alarm_on_base_day"]==int((item["interior_longest"] or 0)>=20)
    write(out/"signal_days.csv",requests.values())
    print("Station days including controls",len(requests))

def main(cache,out,compare):
    out.mkdir(parents=True,exist_ok=False)
    c=reader();load(c)
    calendar_check(c,cache,out)
    texts(c,out)
    controls(out)
    c.close()
    if compare:
        expected=DATA/"stop_context"
        if {p.name:file_hash(p) for p in expected.iterdir()}!={p.name:file_hash(p) for p in out.iterdir()}:
            raise ValueError("Context files differ")
        print("All context outputs agree.")

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cache",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--compare",action="store_true")
    a=p.parse_args()
    main(a.cache,a.out,a.compare)

