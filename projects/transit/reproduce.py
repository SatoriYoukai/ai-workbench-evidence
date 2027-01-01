"""Rebuild the archival audit in a NEW output directory without changing saved results.

Leave --download off for a strictly offline run using a populated cache.
All MBTA queries are public and unauthenticated. Hash drift stops reproduction.
"""
from __future__ import annotations
import argparse,csv,gzip,hashlib,json,os,subprocess,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parent
SOURCE=ROOT/"src"
DATA=ROOT/"data"
ENV=dict(os.environ,OPENBLAS_NUM_THREADS="1",OMP_NUM_THREADS="1",MKL_NUM_THREADS="1",
         NUMEXPR_NUM_THREADS="1",POLARS_MAX_THREADS="1",PYTHONDONTWRITEBYTECODE="1")


def run(*args):
    print(">",*args,flush=True)
    subprocess.run([sys.executable,"-X","utf8",*map(str,args)],check=True,cwd=ROOT,env=ENV)


def ensure_local(cache):
    missing=[]
    for name in ("manifest.csv","prehistory.csv"):
        with (DATA/name).open(encoding="utf-8",newline="") as f:
            for row in csv.DictReader(f):
                key=row["file_url"].split("/")[-1]
                if not (cache/key).is_file():missing.append(key)
    if not (cache/"gtfs"/"transfers.parquet").is_file():missing.append("gtfs/transfers.parquet")
    if missing:raise FileNotFoundError(f"{len(missing)} missing inputs, e.g. {missing[0]}. Use --download for the public files.")


def digest(path):
    h=hashlib.sha256()
    if path.suffix==".gz":
        stream=gzip.open(path,"rt",encoding="utf-8",newline=None)
    else:
        stream=path.open("rt",encoding="utf-8",newline=None)
    with stream as f:
        for chunk in iter(lambda:f.read(1_048_576),""):h.update(chunk.encode("utf-8"))
    return h.hexdigest()


def verify(out):
    # Compare uncompressed content so gzip mtime never affects the result.
    hashes={}
    for rel in ("network","interval","shared","monitor"):
        for p in sorted((DATA/rel).glob("*")):
            if not p.is_file() or p.suffix not in (".gz",".json",".csv"):continue
            key=p.relative_to(DATA).as_posix()
            expected=digest(p);reproduced=digest(out/key)
            hashes[key]={"reference_sha256":expected,"output_sha256":reproduced,"match":expected==reproduced}
    for key in ("Park-Street.html","Network-audit.html"):
        a=digest(ROOT/key);b=digest(out/key)
        hashes[key]={"reference_sha256":a,"output_sha256":b,"match":a==b}
    (out/"verification.json").write_text(json.dumps(hashes,indent=2)+"\n",encoding="utf-8")
    fail=[key for key,row in hashes.items() if not row["match"]]
    if fail:raise ValueError(f"Rebuilt files differ: {fail}. See {out/'verification.json'}")
    print(f"Confirmed {len(hashes)} outputs (uncompressed UTF-8 text with LF line endings).")


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cache",type=Path,required=True,help="Raw LAMP files and gtfs/transfers.parquet")
    p.add_argument("--out",type=Path,help="New directory. Defaults to a new folder beside the cache.")
    p.add_argument("--download",action="store_true",help="Download missing official inputs and verify them")
    p.add_argument("--check-viewer",action="store_true",help="Also run the JavaScript cross-check, requires Node.js")
    a=p.parse_args()
    cache=a.cache.resolve()
    if not a.download:ensure_local(cache)
    cache.mkdir(exist_ok=True,parents=True)
    if a.out:
        out=a.out.resolve()
        out.mkdir(exist_ok=False,parents=True)
    else:
        out=Path(tempfile.mkdtemp(prefix="park-replay-",dir=cache.parent))
    print("New outputs:",out)
    run("-m","unittest","discover","-s",SOURCE,"-p","test_*.py")
    for manifest in ("manifest.csv","prehistory.csv"):
        run(SOURCE/"fetch.py","--cache",cache,"--manifest",DATA/manifest,"--workers","2")
    run(SOURCE/"fetch_gtfs.py","--cache",cache,"--transfer-only")
    run(SOURCE/"network_audit.py","--cache",cache,"--output",out/"network")
    run(SOURCE/"breakpoint.py","--cache",cache,"--output",out/"network","--manifest",DATA/"prehistory.csv",DATA/"manifest.csv")
    run(SOURCE/"intervals.py","--cache",cache,"--output",out/"interval")
    run(SOURCE/"results.py","--output",out/"interval")
    run(SOURCE/"imputation.py","--cache",cache,"--output",out/"interval")
    run(SOURCE/"shared.py","--cache",cache,"--output",out/"shared")
    run(SOURCE/"monitor.py","--cache",cache,"--output",out/"monitor")
    run(SOURCE/"raw_coverage.py","--cache",cache,"--output",out/"monitor")
    run(SOURCE/"viewer.py","--cache",cache,"--data-dir",out,"--output",out/"Park-Street.html")
    run(SOURCE/"network_viewer.py","--folder",out/"monitor","--output",out/"Network-audit.html")
    verify(out)
    if a.check_viewer:
        sys.path.insert(0,str(SOURCE))
        from check_viewer import check
        check(out/"Park-Street.html",out/"interval")
        subprocess.run(["node",str(SOURCE/"check_network.js"),str(out/"Network-audit.html"),str(out/"monitor")],check=True,env=ENV)
    print("Finished:",out)


if __name__=="__main__":main()

