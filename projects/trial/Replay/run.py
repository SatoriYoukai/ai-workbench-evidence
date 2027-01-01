"""One process per label source. Parent process never imports numerical libraries."""
from pathlib import Path
import time,json,sys,subprocess,os
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from plan import plan
def main():
    frozen=json.loads((ROOT/'frozen.json').read_bytes())
    assert frozen==plan()
    if len(sys.argv)==1:
        for cohort in ('gate','holdout','extension','calibration'):
            for role in ('clean','pub'):
                subprocess.run([sys.executable,'-IBS','-X','utf8',str(__file__),cohort,role],check=True)
        return
    cohort,role=sys.argv[1:]
    assert cohort in ('gate','holdout','extension','calibration') and role in ('pub','clean')
    import search
    loc=ROOT/'runs'/cohort/role;loc.mkdir(exist_ok=True,parents=True)
    for k,seed in enumerate(frozen[cohort]):
        path=loc/f'{seed}.json'
        if path.exists():
            existing=json.loads(path.read_bytes())
            assert existing['role']==role and existing['seed']==seed and len(existing['series'])==9
            continue
        rows=[]
        then=time.time()
        for mode in search.MODES:
            for ds in search.DATA:
                start=time.time();cpu=time.process_time()
                ids=search.search(ds,mode,seed,role)
                assert len(ids)==200 and all(type(t)==int and 0<=t<15625 for t in ids)
                rows.append(dict(dataset=ds,mode=mode,cpu=time.process_time()-cpu,elapsed=time.time()-start,ids=ids))
        assert accessed and all(fname.endswith(('.features','.'+role)) for fname in accessed)
        output=dict(cohort=cohort,role=role,seed=seed,started=then,finished=time.time(),read=sorted(accessed),series=rows)
        tmp=path.with_suffix('.pending')
        tmp.write_text(json.dumps(output,separators=(',',':')),encoding='utf8')
        tmp.rename(path)
        print(cohort,role,k+1,seed,round(time.time()-then,1),flush=True)
accessed=set()
def audit(event,args):
    if event!='open' or not isinstance(args[0],(str,bytes,os.PathLike)):return
    name=str(args[0]).replace('\\','/').lower()
    if '/tables/' in name:accessed.add(Path(os.fsdecode(args[0])).name)
    if len(sys.argv)>1 and sys.argv[-1]=='clean' and name.endswith(('.pub','.history','held_out.csv','zc_nasbench201.json')):raise RuntimeError('Input reserved for scoring')
if __name__=='__main__':
    sys.addaudithook(audit)
    main()

