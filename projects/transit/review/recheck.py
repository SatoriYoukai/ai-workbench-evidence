"""Repeat independent scripts in a clean directory. The source tree remains unchanged."""
from __future__ import annotations
import argparse,csv,hashlib,json,os,shutil,subprocess,sys,tempfile
from pathlib import Path

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--cache",required=True,type=Path)
    p.add_argument("--out",required=True,type=Path,help="Must be a new directory")
    p.add_argument("--tableau-h2",type=Path,help="Optional directory with pinned group-*.csv files")
    a=p.parse_args()
    cache=a.cache.resolve()
    dest=a.out.resolve()
    dest.mkdir(exist_ok=False,parents=True)
    if not __debug__:raise RuntimeError("Do not disable assertions")
    env=dict(os.environ,AUDIT_CACHE=str(cache),OPENBLAS_NUM_THREADS="1",OMP_NUM_THREADS="1",
             MKL_NUM_THREADS="1",NUMEXPR_NUM_THREADS="1",POLARS_MAX_THREADS="1",
             PYTHONDONTWRITEBYTECODE="1",ARROW_NUM_THREADS="1")
    files=[*HERE.glob("*.py"),HERE/"trial_half.csv",HERE/"monitor_protocol.md"]
    for folder in ("fieldaudit","monitor_audit","validity"):files.extend((HERE/folder).glob("*.py"))
    for f in files:
        target=dest/f.relative_to(ROOT)
        target.parent.mkdir(exist_ok=True,parents=True)
        shutil.copyfile(f,target)
    shutil.copytree(ROOT/"data",dest/"data")
    shutil.copyfile(ROOT/"Park-Street.html",dest/"Park-Street.html")
    def run(name,*args):
        src=dest/"review"/name
        print("Checking",name,flush=True)
        subprocess.run([sys.executable,"-B","-X","utf8",str(src),*map(str,args)],env=env,cwd=src.parent,check=True)
    run("test_independent_routes.py")
    # This reader needs exactly the July–December file list. Hard links avoid
    # data duplication. Only fall back to copying when a link is unsupported.
    with tempfile.TemporaryDirectory(dir=dest) as staging:
        with (ROOT/"data"/"manifest.csv").open(encoding="utf-8") as f:
            for r in csv.DictReader(f):
                item=cache/r["file_url"].split("/")[-1]
                if hashlib.sha256(item.read_bytes()).hexdigest()!=r["sha256"]:raise ValueError(item)
                path=Path(staging)/item.name
                try:path.hardlink_to(item)
                except OSError:shutil.copyfile(item,path)
        run("independent_routes.py","--cache",staging,"--output",dest/"review"/"checks","--backend","pyarrow")
    run("compare.py")
    run("validity/joint_schedule.py")
    run("validity/sensitivity.py")
    run("validity/shared_crosscheck.py")
    if a.tableau_h2:
        run("validity/cohort_checks.py","--tableau-h2",a.tableau_h2.resolve())
    else:run("validity/cohort_checks.py")
    run("fieldaudit/run_audit.py")
    run("monitor_audit/run_audit.py")
    checked={}
    for rel in ("checks/routes_verification.json","validity/joint_summary.json","validity/allowance_summary.json",
                "validity/shared_crosscheck.json","validity/cohort_checks.json"):
        before=json.loads((HERE/rel).read_text(encoding="utf8"))
        after=json.loads((dest/"review"/rel).read_text(encoding="utf8"))
        checked[rel]=before==after
    m=json.loads((dest/"review"/"monitor_audit"/"comparison.json").read_text(encoding="utf8"))
    checked["monitor_audit/comparison.json"]=all(m[k] for k in ("original_order_matches","keyed_rows_match","json_object_matches"))
    for rel in ("fieldaudit/focus_windows.csv","fieldaudit/network_screen.csv"):
        with (HERE/rel).open(encoding="utf-8-sig",newline="") as f:a1=list(csv.reader(f))
        with (dest/"review"/rel).open(encoding="utf-8-sig",newline="") as f:a2=list(csv.reader(f))
        checked[rel]=a1==a2
    (dest/"independent_verification.json").write_text(json.dumps(checked,indent=2)+"\n",encoding="utf8")
    if not all(checked.values()):raise ValueError(checked)
    print("Independent outputs agree",checked)


if __name__=="__main__":main()

