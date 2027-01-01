"""Extract only pinned artifacts. Run with the host interpreter (requires PyMuPDF)."""
import csv,sys,struct,hashlib,json,array
from pathlib import Path
BASE=Path(__file__).resolve().parent
TRIAL=BASE.parent
sys.path.insert(0,str(TRIAL/'literature/nas'))
from audit_search import read_inert,FILES
SOURCES={'zc':(TRIAL/'nas_data/zc_nasbench201.json','9c42b5b371a20411314d57b11da2e7cfe97398163ed9fe14cbeb6b6dadbfad45'),
         'fix':(TRIAL/'SplitAudit/evidence/zc_nasbench201.validation.json','ff142d9f5dad23cab0ec1a7b9f5328acba9d20adeda57e524ea0d92b6a6f1f48')}
DATA=['cifar10','cifar100','ImageNet16-120']
names=sorted('flops params snip jacov grad_norm plain fisher grasp l2_norm nwot zen epe_nas synflow'.split())
def save(p,b):
    if p.exists():assert p.read_bytes()==b
    else:p.write_bytes(b)
def table(name):
    p,h=SOURCES[name]
    assert hashlib.sha256(p.read_bytes()).hexdigest()==h
    return json.loads(p.read_bytes())
def main():
    store=BASE/'tables';store.mkdir(exist_ok=True)
    assert sys.byteorder=='little'
    a=table('zc')
    m={ds:list(a[ds].keys()) for ds in DATA}
    assert all(15625==len(keys) for keys in m.values())
    for ds in DATA:
        keys=m[ds]
        entries=array.array('d')
        score=array.array('d')
        for k in keys:
            op=[int(x) for x in k if x.isdigit()]
            assert len(op)==6 and 0<=min(op) and max(op)<=4
            entries.extend(i==v for v in op for i in range(5))
            r=a[ds][k]
            for name in names:
                x=float(r[name]['score'])
                entries.append(-1e9 if x==float('-inf') else 1e9 if x==float('inf') else x)
            score.append(r['val_accuracy'])
        save(store/(ds+'.features'),entries.tobytes())
        save(store/(ds+'.pub'),score.tobytes())
        save(store/(ds+'.ids'),'\n'.join(keys).encode())
    del a
    b=table('fix')
    for ds in DATA:
        assert list(b[ds])==m[ds]
        save(store/(ds+'.clean'),array.array('d',(r['val_accuracy'] for r in b[ds].values())).tobytes())
    del b
    for mode,h in FILES:
        histories=read_inert(mode,h)
        values=array.array('f',(v for ds in DATA for s in range(9000,9400) for v in histories[ds][s][:200]))
        save(store/(mode+'.history'),values.tobytes())
    manifest={p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(store.glob('*'))}
    save(BASE/'tables.json',json.dumps(manifest,indent=2).encode())
    print('Pinned search tables prepared',len(manifest),flush=True)
if __name__=='__main__':main()

