"""Pack only the agency fields needed to retest the additional product comparisons."""
from pathlib import Path
from zipfile import ZipFile,ZIP_DEFLATED
import argparse,tempfile,hashlib,json,csv
ROOT=Path(__file__).resolve().parents[1]
BUNDLE=ROOT/"data"/"supplement.zip"
SOURCES=ROOT/"sources"


def digest(path):
    h=hashlib.sha256()
    with path.open("rb") as f:
        for b in iter(lambda:f.read(2**20),b""):h.update(b)
    return h.hexdigest()


def read(name):
    return json.loads((SOURCES/name).read_text(encoding="utf8"))


def project(cache,folder):
    import duckdb
    base=json.loads((ROOT/"data"/"gtfs.json").read_text(encoding="utf8"))
    c=duckdb.connect(config={"threads":1,"memory_limit":"64MB"})
    common="gtfs_active_date<=20260920 and gtfs_end_date>=20260914"
    where={"trips":common+" and route_id='Blue'",
           "calendar":common,"calendar_dates":common+" and date between 20260914 and 20260920",
           "stop_times":common+" and stop_id in ('70049','70050','70047','70048','70051','70052')"}
    manifest={}
    for name,cond in where.items():
        src=cache/"gtfs"/(name+".parquet")
        target=folder/(name+".parquet")
        if digest(src)!=base[name]["sha256"]:raise ValueError(src)
        c.read_parquet(str(src)).filter(cond).write_parquet(str(target),compression="zstd")
        manifest[name]={"input":base[name],"where":cond,"sha256":digest(target),
                        "rows":c.read_parquet(str(target)).count("*").fetchone()[0]}
    c.close()
    return manifest


def build(cache,dest):
    source=cache/"sources"
    hashes={}
    def required(z,key,sha):
        path=source/key
        if digest(path)!=sha:raise ValueError(path)
        z.write(path,"sources/"+key)
        hashes["sources/"+key]=sha
    with tempfile.TemporaryDirectory() as tmp:
        folder=Path(tmp)
        db=project(cache,folder)
        with ZipFile(dest,"x",ZIP_DEFLATED,compresslevel=4) as z:
            for name,entry in db.items():
                key="gtfs/"+name+".parquet"
                z.write(folder/(name+".parquet"),key)
                hashes[key]=entry["sha256"]
            for row in read("tableau-h2-receipt.json")["projections"]:
                required(z,"tableau-h2/"+row["projection"],row["projection_sha256"])
            for row in read("tableau-corridor-subset.json")["projections"]:
                if "2026-12-30" in row["days"]:required(z,row["projection"],row["projection_sha256"])
            row=read("blue-tableau-source.json")
            required(z,row["projection"],row["sha256"])
            for key,row in read("arcgis-member-receipts.json").items():
                if key!="arcgis-directory.json":
                    required(z,key.replace(".json",".csv"),row["projection_sha256"])
                meta=json.dumps(row,indent=2).encode()
                z.writestr("sources/"+key,meta)
                hashes["sources/"+key]=hashlib.sha256(meta).hexdigest()
            required(z,"arcgis-next-stop-check.csv",read("arcgis-next-stop-totals.json")["projection_sha256"])
    manifest={"members":hashes,"gtfs_filters":db,"bytes":dest.stat().st_size,"sha256":digest(dest)}
    dest.with_suffix(".json").write_text(json.dumps(manifest,indent=2)+"\n",encoding="utf-8")
    print("Packed",len(hashes),"files and",dest.stat().st_size,"bytes")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cache",type=Path,required=True)
    p.add_argument("--dest",type=Path,default=BUNDLE)
    a=p.parse_args()
    build(a.cache,a.dest)

