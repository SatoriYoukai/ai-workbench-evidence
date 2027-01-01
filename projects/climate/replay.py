"""Replay analysis in a fresh directory. Never writes into the reference results.

By default all commands use local snapshots and all missing responses fail closed.
The --core option omits targeted point follow-ups. The --raw path names the
directory containing stations.json.gz and folders such as hourly/, utc/ and daily/.
"""
from pathlib import Path
import sys,os,tempfile,subprocess,time,shutil,csv,json,hashlib,math,argparse
ROOT=Path(__file__).resolve().parent
CORE=[
"prepare.py","calendar_audit.py","reconstruct.py develop","reconstruct.py test",
"uncertainty.py","sampling.py","diagnostics.py","reversals.py","monthly_check.py","historical_qa.py","suspected.py"]
FOLLOW=["coverage.py","pointcheck.py","cost_audit.py","field_requests.py analyze","verify_candidates.py analyze",
        "derived.py","partial.py","periods.py","phase_offset.py","disagreement_check.py analyze"]
AUDITS=["inspector/verify.py","inspector/build.py --check","reviews/reader1/verify.py",
        "reviews/windows/windows.py","reviews/windows/cohort.py","reviews/windows/timing.py",
        "reviews/windows/robust.py","reviews/windows/free_endpoint.py","reviews/windows/selected.py",
        "reviews/product_check.py","reviews/check_claims.py","reviews/periods/check_periods.py","reviews/periods/check_claims.py",
        "code/develop.py reviews/development-all.csv.gz","reviews/gemini/shift_recheck.py",
        "reviews/gemini/geometry_verify.py","reviews/gemini/chronology_check.py --self-test",
        "reviews/gemini/chronology_check.py --cache-dir reviews/sample"]
def audits(run):
    for directory,files in {
       "inspector":['build.py','verify.py','index.html','page.html','style.css','logic.js'],
       "reviews":['product_check.py','stations.csv','check_claims.py'],
       "reviews/periods":['check_periods.py','check_claims.py'],
       "reviews/gemini":['shift_core.py','shift_recheck.py','geometry_verify.py','chronology_check.py'],
       "reviews/reader1":['verify.py'],
       "reviews/windows":['windows.py','cohort.py','timing.py','robust.py','free_endpoint.py','crossfit.py','selected.py'],
       "literature":['compare_products.py']}.items():
        (run/directory).mkdir(parents=True,exist_ok=True)
        for f in files:shutil.copyfile(ROOT/directory/f,run/directory/f)
    shutil.copytree(ROOT/'reviews'/'sample',run/'reviews'/'sample')
    shutil.copytree(ROOT/'literature'/'noaa_audit',run/'literature'/'noaa_audit',
                    ignore=shutil.ignore_patterns('summary.csv','exceptions.csv'))
    return AUDITS
def compare(actual,ref):
    if not ref.is_file():return 'reference missing'
    # Canonical line endings allow replay across operating systems.
    if actual.read_bytes().replace(b'\r\n',b'\n')==ref.read_bytes().replace(b'\r\n',b'\n'):return 'exact'
    if actual.suffix!='.csv':return 'content mismatch'
    from itertools import zip_longest
    with actual.open(encoding="utf8",newline='') as fa,ref.open(encoding="utf8",newline='') as fb:
        for k,(a,b) in enumerate(zip_longest(csv.reader(fa),csv.reader(fb)),1):
            if a==b:continue
            if a is None or b is None or len(a)!=len(b):return f'row structure at {k}'
            for j,(x,y) in enumerate(zip(a,b),1):
                if x==y:continue
                try:
                    if math.isclose(float(x),float(y),rel_tol=1e-10,abs_tol=1e-8):continue
                except ValueError:pass
                return f'row {k} column {j}: {x!r} != {y!r}'
    return 'numeric'
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--raw',type=Path,default=ROOT/'raw')
    p.add_argument('--work',type=Path,default=None,help='parent of a newly created working directory')
    p.add_argument('--keep',action='store_true',help='save regenerated tables, log and intermediate station grids')
    p.add_argument('--core',action='store_true')
    p.add_argument('--audits',action='store_true',help='also rerun independent implementations and rebuild the offline browser')
    args=p.parse_args()
    if args.core and args.audits:p.error('audits require the full analysis')
    raw=args.raw.resolve()
    if not (raw/'stations.json.gz').is_file():p.error('provide --raw with the extracted observation archive')
    index=ROOT/'observations.csv'
    if index.is_file():
        from archive import verify
        verify(raw,index)
    elif not args.core:p.error('missing observations.csv registry')
    parent=args.work.resolve() if args.work else None
    if parent:parent.mkdir(parents=True,exist_ok=True)
    # Keep all transient data in this run's own new directory.
    temp=None if args.keep else tempfile.TemporaryDirectory(prefix='tides-',dir=parent)
    run=Path(temp.name if temp else tempfile.mkdtemp(prefix='tides-',dir=parent))
    start=time.monotonic()
    print('Staging in',run,flush=True)
    env=dict(os.environ,TIDE_RAW=str(raw),TIDE_WORK=str(run/'prepared'),TIDE_OFFLINE='1',
        OPENBLAS_NUM_THREADS='1',MKL_NUM_THREADS='1',OMP_NUM_THREADS='1',PYTHONDONTWRITEBYTECODE='1',
        PYTHONUTF8='1')
    for d in ('code','tests','demo_cache','maintainer','annual'):
        shutil.copytree(ROOT/d,run/d,ignore=shutil.ignore_patterns('__pycache__','*.pyc'))
    out=run/'results';out.mkdir()
    lock=ROOT/'results'/'model_lock.json'
    shutil.copyfile(lock,out/lock.name)
    for name,digest in json.loads(lock.read_text(encoding='utf8'))['script_hash'].items():
        if hashlib.sha256((run/'code'/name).read_bytes()).hexdigest()!=digest:
            raise SystemExit(f'Frozen script differs: {name}. Preserve original line endings.')
    steps=['code/'+s for s in CORE+([] if args.core else FOLLOW)]
    steps.extend(['-m unittest discover -s tests','maintainer/reproduce.py','annual/verify.py'])
    if args.audits:
        env['PYTHONPATH']=str(run/'code')
        steps+=audits(run)
    def elapsed():return round(time.monotonic()-start,1)
    with (run/'replay.log').open('wb') as f:
        for cmd in steps:
            print(f'{elapsed():6.1f}s  {cmd}',flush=True)
            f.write(('\n# '+cmd+'\n').encode());f.flush()
            proc=subprocess.run([sys.executable,'-u']+cmd.split(),cwd=run,env=env,stdout=f,stderr=f)
            if proc.returncode:
                f.flush()
                print((run/'replay.log').read_bytes()[-2300:].decode('utf8',errors='replace'))
                raise SystemExit(f'Failed {cmd}')
    status={a.name:compare(a,ROOT/'results'/a.name) for a in sorted(out.iterdir()) if a.name!=lock.name}
    if not args.core:
        for a in (ROOT/'results').iterdir():
            if a.name==lock.name or a.name.startswith('pilot_') or not a.is_file():continue
            if a.suffix in ('.json','.csv') and a.name not in status:status[a.name]='not regenerated'
    if args.audits:
        for a in sorted((run/'reviews'/'windows').glob('*.csv'))+[run/'reviews'/'gemini'/'shift_stability.csv']+[
                run/'literature'/'noaa_audit'/f for f in ('summary.csv','exceptions.csv')]:
            k=a.relative_to(run)
            status[k.as_posix()]=compare(a,ROOT/k)
    print(json.dumps(status,indent=2))
    bad={k:z for k,z in status.items() if z not in ('exact','numeric')}
    print(f'{len(status)} tables, {len(bad)} errors, elapsed {elapsed()} s')
    if args.keep:(run/'comparison.json').write_text(json.dumps(status,indent=2),encoding='utf8')
    if temp:temp.cleanup()
    if bad:raise SystemExit(1)
if __name__=='__main__':main()
