"""Recompute archived monthly and Tableau checks offline in an empty directory."""
from pathlib import Path
from zipfile import ZipFile
from collections import Counter
import argparse,csv,json,hashlib,tempfile,shutil,os,sys,subprocess

ROOT=Path(__file__).resolve().parents[1]
SOURCE=ROOT/"sources"
STAGE=ROOT/"data"


def rows(path):
    with path.open(encoding="utf-8-sig",newline="") as f:yield from csv.DictReader(f)


def extract(folder):
    meta=json.loads((STAGE/"supplement.json").read_text(encoding="utf-8"))
    bundle=STAGE/"supplement.zip"
    if hashlib.sha256(bundle.read_bytes()).hexdigest()!=meta["sha256"]:raise ValueError(bundle)
    with ZipFile(bundle) as z:
        assert set(z.namelist())==set(meta["members"]) and len(z.namelist())==len(meta["members"])
        for name,h in meta["members"].items():
            target=(folder/name).resolve()
            if not target.is_relative_to(folder.resolve()):raise ValueError(name)
            part=z.read(name)
            if hashlib.sha256(part).hexdigest()!=h:raise ValueError(name)
            target.parent.mkdir(parents=True,exist_ok=True)
            with target.open("xb") as f:f.write(part)
    print("Verified",len(meta["members"]),"supplementary inputs",flush=True)


def arc_check(path):
    data=json.loads((SOURCE/"arcgis-next-stop-totals.json").read_text(encoding="utf-8"))
    observed=Counter();stations=Counter()
    for row in rows(path):
        timed=bool(row["park_dep_sec"]);present=bool(int(row["park_dep_rows"]))
        dtx=bool(int(row["arc_dtx_arr"]) or int(row["arc_dtx_dep"]))
        known=bool(int(row["arc_dtx_arr_timed"]))
        s=bool(int(row["arc_south_arr_timed"]))
        observed["park_arr"]+=1
        observed["park_dep_timed"]+=int(timed)
        observed["park_dep_present"]+=int(present)
        observed["arc_dep_timed_with_dtx"]+=int(timed and dtx)
        observed["arc_dep_timed_without_dtx"]+=int(timed and not dtx)
        observed["arc_dtx_timed_and_park_dep_na"]+=int(known and present and not timed)
        observed["all_three_arr_timed_park_dep_na"]+=int(known and s and row["park_arr_sec"]!="" and present and not timed)
        if timed:stations[row["arc_next_if_dep_timed"]]+=1
    return all(v==data["results"][k] for k,v in observed.items()) and stations==data["stations_after_park_if_dep_timed"]


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cache",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    out=a.out.resolve();cache=a.cache.resolve()
    out.mkdir(parents=True,exist_ok=False)
    work=out/"sources";work.mkdir()
    for original in list(SOURCE.glob("*.py"))+list(SOURCE.glob("*.json")):
        shutil.copyfile(original,work/original.name)
    checks={}
    with tempfile.TemporaryDirectory(dir=out) as temporary:
        tmp=Path(temporary)
        extract(tmp)
        for manifest in ("manifest.csv","prehistory.csv"):
            for r in rows(STAGE/manifest):
                origin=cache/r["file_url"].split("/")[-1]
                if hashlib.sha256(origin.read_bytes()).hexdigest()!=r["sha256"]:raise ValueError(origin.name)
                try:(tmp/origin.name).hardlink_to(origin)
                except OSError:shutil.copyfile(origin,tmp/origin.name)
        env=dict(os.environ,MBTA_TRANSIT_CACHE=str(tmp),PYTHONDONTWRITEBYTECODE="1",
                 OPENBLAS_NUM_THREADS="1",OMP_NUM_THREADS="1",POLARS_MAX_THREADS="1")
        for program in ("park_arcgis_compare","compare_tableau_half","validate_three_stops",
                        "validate_daily_keys","blue_september_check"):
            print("Running",program,flush=True)
            subprocess.run([sys.executable,"-B","-X","utf8",program+".py"],env=env,cwd=work,check=True)
        checks["arcgis-next-stop-totals.json"]=arc_check(tmp/"sources"/"arcgis-next-stop-check.csv")
        checks["tableau-vs-daily-keys-differences.csv"]=(tmp/"sources"/"tableau-vs-daily-keys-differences.csv").stat().st_size==0
    for table in sorted(work.glob("*.csv")):
        original=SOURCE/table.name
        # Ignore record order and line-endings, preserve duplicates.
        def values(path):return Counter(tuple(sorted(r.items())) for r in rows(path))
        checks[table.name]=original.exists() and values(table)==values(original)
    print("Supplementary verification",checks,flush=True)
    (out/"supplement_verification.json").write_text(json.dumps(checks,indent=2)+"\n",encoding="utf8")
    if len(checks)<14 or not all(checks.values()):raise ValueError(checks)


if __name__=="__main__":main()

