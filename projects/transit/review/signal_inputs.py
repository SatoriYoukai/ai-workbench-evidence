"""Project all four search phrases across the public MBTA LAMP alerts archive."""
import argparse,hashlib,json
from pathlib import Path
from stop_inputs import file_hash,ROOT,seconds,duckdb

def main(cache,dest):
    metadata=json.loads((ROOT/"sources/blue-alerts-source.json").read_text())
    alert=cache/"sources"/"alerts-all-20270101.parquet"
    if file_hash(alert)!=metadata["sha256"]:raise ValueError("Archive changed")
    c=duckdb.connect(config={"threads":1,"memory_limit":"96MB","preserve_insertion_order":True})
    c.read_parquet(str(alert)).create_view("src")
    lo=seconds("20260101",0)
    hi=seconds("20261231",4)
    query=r"""WITH extracted AS (
          SELECT id,cause,effect,effect_detail,
             "header_text.translation.text" AS title, "description_text.translation.text" AS details,
             "service_effect_text.translation.text" AS impact,created_timestamp AS created,
             last_modified_timestamp AS modified,closed_timestamp AS closed,
             "active_period.start_timestamp" AS a,"active_period.end_timestamp" AS b,
             "informed_entity.route_id" AS route,"informed_entity.direction_id" AS dir,
             "informed_entity.stop_id" AS stop,"informed_entity.route_type" AS route_type,
             concat_ws(' ',title,details,impact) AS words
          FROM src
       ), matched AS (
          SELECT * EXCLUDE(words),
             regexp_matches(words,'\bsignals?\s+maintenances?\b','i') AS maintenance,
             regexp_matches(words,'\bsignals?\s+works?\b','i') AS work,
             regexp_matches(words,'\bsignals?\s+upgrades?\b','i') AS upgrades,
             regexp_matches(words,'\bsignals?\s+repairs?\b','i') AS repairs
          FROM extracted
       )
       SELECT * FROM matched WHERE (maintenance OR work OR upgrades OR repairs)
    """+f"""AND (created IS NULL OR created<{hi}) AND (closed IS NULL OR closed>={lo})
       AND (a IS NULL OR a<{hi}) AND (b IS NULL OR b>={lo})"""
    dest.mkdir(parents=True,exist_ok=False)
    p=dest/"signal.parquet"
    c.execute("COPY ("+query+") TO ? (FORMAT PARQUET, COMPRESSION ZSTD, ROW_GROUP_SIZE 16384)",[str(p)])
    c.read_parquet(str(p)).create_view("result")
    result={"url":metadata["url"],"input_sha256":metadata["sha256"],"sql":query,
            "input_rows":c.execute("SELECT count(*) FROM src").fetchone()[0],
            "output_rows":c.execute("SELECT count(*) FROM result").fetchone()[0],
            "sha256":file_hash(p),"bytes":p.stat().st_size}
    print(result["output_rows"],result["bytes"],flush=True)
    for phrase in ("maintenance","work","upgrades","repairs"):
        print(phrase,c.execute("SELECT count(*),count(distinct id) FROM result WHERE "+phrase).fetchone())
    (dest/"signal.json").write_text(json.dumps(result,indent=2)+"\n",encoding="utf8")
    c.close()

if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cache",required=True,type=Path)
    p.add_argument("--dest",required=True,type=Path)
    a=p.parse_args()
    main(a.cache,a.dest)

