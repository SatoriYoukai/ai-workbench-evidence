"""Count raw timestamp coverage without conditioning on arrival presence or trip pairs."""
from __future__ import annotations
import argparse,csv,gzip
from pathlib import Path
from collections import Counter,defaultdict
from replay import ROOT,reader
from results import write

QUERY="""
SELECT route_id,direction_id,stop_id,parent_station,
       count(*) AS n,
       count(*) FILTER (WHERE stop_timestamp IS NULL) AS null_stop,
       count(*) FILTER (WHERE move_timestamp IS NULL) AS null_move,
       count(*) FILTER (WHERE stop_timestamp IS NULL AND move_timestamp IS NULL) AS null_both,
       count(*) FILTER (WHERE stop_timestamp IS NULL AND scheduled_arrival_time IS NOT NULL) AS null_stop_with_schedule,
       count(*) FILTER (WHERE stop_timestamp IS NULL AND move_timestamp IS NOT NULL) AS null_stop_with_move,
       count(*) FILTER (WHERE stop_sequence = 1) AS first_rows,
       count(*) FILTER (WHERE stop_sequence = 1 AND move_timestamp IS NULL) AS first_null_move
FROM read_parquet(?)
GROUP BY ALL ORDER BY 1,2,3,4
"""


def run(cache,out):
    out.mkdir(parents=True,exist_ok=True)
    c=reader()
    summary=defaultdict(Counter)
    by_period=defaultdict(Counter)
    focus=[];header=None
    with gzip.open(out/"raw_station_days.csv.gz","wt",encoding="utf-8",newline="",compresslevel=2) as f:
        for tag,file in (("2026_H1","prehistory.csv"),("2026_H2","manifest.csv")):
            with (ROOT/"data"/file).open(encoding="utf-8",newline="") as g:
                for day in csv.DictReader(g):
                    date=day["service_date"]
                    path=cache/day["file_url"].split("/")[-1]
                    q=c.execute(QUERY,[str(path)])
                    if not header:
                        header=[x[0] for x in q.description]
                        columns=header[4:]
                        w=csv.writer(f,lineterminator="\n");w.writerow(["date",*header])
                    for values in q.fetchall():
                        w.writerow([date,*values])
                        count=dict(zip(columns,values[4:]))
                        count["days"]=1
                        count["days20"]=int(count["n"]>=20)
                        for field in ("null_stop","null_move"):
                            count[field+"_days50"]=int(count["n"]>=20 and count[field]*2>=count["n"])
                            count[field+"_days95"]=int(count["n"]>=20 and count[field]*100>=95*count["n"])
                        summary[(tag,*values[:4])].update(count)
                        by_period[tag].update(count)
                        if (values[0]=="Blue" and values[2] in ("70045","70047","70049","70051","70046","70048","70050","70052")) or (values[0]=="Red" and values[2] in ("70075","70077","70079")):
                            focus.append({"date":date,**dict(zip(header,values))})
    c.close()
    write(out/"raw_focus.csv",focus)
    write(out/"raw_coverage.csv",({"period":tag,**row} for tag,row in by_period.items()))
    write(out/"raw_stations.csv",({"period":key[0],**dict(zip(header[:4],key[1:])),**row}
                                  for key,row in summary.items()))
    print({k:dict(v) for k,v in by_period.items()})


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cache",required=True,type=Path)
    p.add_argument("--output",required=True,type=Path)
    a=p.parse_args()
    run(a.cache,a.output)

