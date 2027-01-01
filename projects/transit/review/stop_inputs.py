"""Freeze input from four annual GTFS files and the MBTA public alert archive.
This optional version-specific projection makes no downloads. The extracted
files are already bundled for offline analysis of ten observed station-days.
"""
import argparse,hashlib,json,datetime as dt
from zoneinfo import ZoneInfo
from pathlib import Path
import duckdb
ROOT=Path(__file__).resolve().parents[1]
ET=ZoneInfo("America/New_York")
PERIODS=[("20260915","20260919"),("20261024","20261026"),("20261031","20261102")]


def file_hash(p):
    h=hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda:f.read(1024*1024),b""):h.update(b)
    return h.hexdigest()


def seconds(day,hour):
    return int(dt.datetime.strptime(day,"%Y%m%d").replace(hour=hour,tzinfo=ET).timestamp())


def sql():
    active="("+" OR ".join(f"(gtfs_active_date<{b} AND gtfs_end_date>={a})" for a,b in PERIODS)+")"
    dates="("+" OR ".join(f"(date>={a} AND date<{b})" for a,b in PERIODS)+")"
    alerts="("+" OR ".join(f"""(
      (created_timestamp IS NULL OR created_timestamp < {seconds(b,4)}) AND
      (closed_timestamp IS NULL OR closed_timestamp >= {seconds(a,0)}) AND
      ("active_period.start_timestamp" IS NULL OR "active_period.start_timestamp" < {seconds(b,4)}) AND
      ("active_period.end_timestamp" IS NULL OR "active_period.end_timestamp" >= {seconds(a,0)}))"""
         for a,b in PERIODS)+")"
    return {
        "trips":f"""SELECT route_id,direction_id,service_id,trip_id,gtfs_active_date,gtfs_end_date
                    FROM src WHERE route_id IN ('Blue','Orange','Red') AND {active}""",
        "calendar":f"SELECT * FROM src WHERE {active}",
        "calendar_dates":f"SELECT * FROM src WHERE {active} AND {dates}",
        "stop_times":f"""SELECT trip_id,stop_id,stop_sequence,pickup_type,drop_off_type,gtfs_active_date,gtfs_end_date
                    FROM src WHERE stop_id IN ('70050','70103','70028','70029') AND {active}""",
        "alerts":f"""SELECT id,cause,effect,effect_detail,
             "header_text.translation.text" AS title, "description_text.translation.text" AS details,
             "service_effect_text.translation.text" AS impact,created_timestamp AS created,
             last_modified_timestamp AS modified,closed_timestamp AS closed,
             "active_period.start_timestamp" AS a,"active_period.end_timestamp" AS b,
             "informed_entity.route_id" AS route,"informed_entity.direction_id" AS dir,
             "informed_entity.stop_id" AS stop,"informed_entity.route_type" AS route_type,
             "informed_entity.facility_id" AS facility
           FROM src WHERE {alerts} AND (
             "informed_entity.route_id" IS NULL OR "informed_entity.route_id" IN ('Blue','Orange','Red') OR
             "informed_entity.stop_id" IN ('70049','70050','70103','70104','70028','70029','place-qamnl','place-ccmnl','place-wimnl')
             OR regexp_matches(concat_ws(' ',"header_text.translation.text","description_text.translation.text",
              "service_effect_text.translation.text"),'community college|quincy adams|wood island','i'))"""}


def main(cache,dest):
    dest.mkdir(parents=True,exist_ok=False)
    metadata=json.loads((ROOT/"data/gtfs.json").read_text())
    metadata["alerts"]=json.loads((ROOT/"sources/blue-alerts-source.json").read_text())
    c=duckdb.connect(config={"threads":1,"memory_limit":"80MB","preserve_insertion_order":True})
    result={}
    for k,q in sql().items():
        source=(cache/"gtfs"/(k+".parquet") if k!="alerts" else cache/"sources"/"alerts-all-20270101.parquet")
        if file_hash(source)!=metadata[k]["sha256"]:raise ValueError("Different release of "+k)
        path=dest/(k+".parquet")
        c.read_parquet(str(source)).create_view("src",replace=True)
        c.execute("COPY ("+q+") TO ? (FORMAT PARQUET,COMPRESSION ZSTD,ROW_GROUP_SIZE 16384)",[str(path)])
        n=c.read_parquet(str(path)).count("*").fetchone()[0]
        result[k]={"url":metadata[k]["url"],"input_sha256":metadata[k]["sha256"],"sql":q,
                   "input_rows":c.execute("SELECT count(*) FROM src").fetchone()[0],"output_rows":n,
                   "sha256":file_hash(path),"bytes":path.stat().st_size}
        print(k,n,path.stat().st_size,flush=True)
    c.close()
    (dest/"manifest.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf8")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cache",required=True,type=Path)
    p.add_argument("--dest",required=True,type=Path)
    a=p.parse_args()
    main(a.cache,a.dest)

