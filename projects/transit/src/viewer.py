"""Build a self-contained offline HTML report from verified local data."""
from __future__ import annotations
import csv,gzip,json,argparse,datetime as dt
from pathlib import Path
from intervals import query_day,route_entries
from replay import ROOT,reader


def day_number(date):
    return date.replace("-","")


def get_rows(path):
    with path.open(encoding="utf-8-sig",newline="") as f:return list(csv.DictReader(f))


def pack(cache, data_dir=ROOT/"data"):
    c=reader()
    days={}
    network=data_dir/"network"
    with gzip.open(network/"platform_day.csv.gz","rt",encoding="utf-8",newline="") as f:
        for r in csv.DictReader(f):
            key=(r["route_id"],r["prev_id"],r["stop_id"])
            if key not in [("Red","70075","70077"),("Red","70078","70076")]:continue
            date=r["date"]
            days.setdefault(date,{})["s" if key[1]=="70075" else "n"]=[int(r["eligible"]),int(r["missing"])]
    examples={}
    event_count=0
    for r in get_rows(ROOT/"data"/"manifest.csv"):
        d=day_number(r["service_date"])
        path=cache/r["file_url"].split("/")[-1]
        anchor,green,red,counts,previous=query_day(c,path)
        data=days.setdefault(d,{})
        data["src"]=int(r["size_bytes"])
        data["base"]=anchor
        data["g"]=[[t-anchor,line[-1],tid] for t,line,tid,_,_ in green]
        event_count+=len(green)
        for route,k in (("park","p"),("dt","d")):
            entries,_=route_entries(red,route)
            data[k]=[[z.start-anchor,z.next-anchor,z.dest-anchor,
                      z.move-anchor if z.move is not None else None,z.trip]
                     for z in sorted(entries,key=lambda x:(x.start,x.trip))]
    c.close()
    with gzip.open(data_dir/"interval"/"transfer_bounds.csv.gz","rt",encoding="utf-8",newline="") as f:
        for row in csv.DictReader(f):
            if not ("20261015"<=row["service_date"]<="20261215"):continue
            if row["incomplete_nearby"]!="0" or row["strong_feeder"]!="1":continue
            p,q,s,t=[int(row[k]) for k in ["park_interval_lo","park_interval_hi","dt_interval_lo","dt_interval_hi"]]
            if max(p,q,s,t)>=1500 or min(p,q,s,t)<=100:continue
            if s==t and p==q and 120<=s-q<=360: kind="park"
            elif p==q==s==t:kind="equal"
            elif p<q and s==t and p<s==q and 150<=q-p<=600:kind="uncertain"
            elif p<t and q>s and row["simultaneous_vehicle_rows"]=="1" and row["same_trip_rows"]=="1" and "NONREV-" not in row["park_trains"]:kind="flip"
            elif p==q and s==t and 30<=p-s<=500: kind="walk"
            else:continue
            examples.setdefault(kind,[row["service_date"],int(row["clock"]),row["feeder_line"][-1],row["feeder_trip"]])
    return {"days":dict(sorted(days.items())),"examples":examples,"total":event_count}


def safe(value):
    return json.dumps(value,separators=(",",":"),ensure_ascii=False).replace("<",r"\u003c")


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cache",type=Path,required=True)
    p.add_argument("--output",type=Path,default=ROOT/"Park-Street.html")
    p.add_argument("--data-out",type=Path)
    p.add_argument("--data-dir",type=Path,default=ROOT/"data")
    args=p.parse_args()
    src=ROOT/"src"
    dataset=pack(args.cache,args.data_dir)
    if args.data_out:args.data_out.write_text(safe(dataset),encoding="utf-8")
    html=(src/"viewer.html").read_text(encoding="utf-8-sig")
    html=html.replace("/*__SOLVER__*/",(src/"solver.js").read_text(encoding="utf-8-sig"))
    html=html.replace("/*__UI__*/",(src/"viewer.js").read_text(encoding="utf-8-sig"))
    html=html.replace("/*__DATA__*/",safe(dataset))
    args.output.write_text(html,encoding="utf-8")
    print(dataset["total"],dataset["examples"],args.output.stat().st_size)

if __name__=="__main__":main()

