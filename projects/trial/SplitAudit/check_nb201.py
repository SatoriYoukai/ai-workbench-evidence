"""Offline NAS-Bench-201 split check and non-destructive overlay. Python >=3.10.
No NASLib, GPU, torch, model calls or network. Never use pickle.load on arbitrary data.
The restricted reader only opens three byte-for-byte pinned, numerical curve releases.
"""
import argparse, csv, hashlib, json, math, os, pickle, re, statistics, struct, sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent
HASH={'c10':'49f02bf89ccfe085c7f7aa0f90262d6e030adfedb1ec97fa3053a6c54886114f','c100':'3aa14de7bef8056d9dc10cc989434d62083ca70e2943ffccaec8c437e8a0f820','im':'8795cad8ba9b0095497ceed7468a49cb7a250d6504e75c79bf12b72b317996ce'}
ZC_SHA='9c42b5b371a20411314d57b11da2e7cfe97398163ed9fe14cbeb6b6dadbfad45'
# tuple: NASLib dataset name, key inside full training curve, validation array index,
# test array index, validation size, test size, original NASLib filename
SPLITS={'c10':('cifar10','cifar10-valid',199,200,25000,10000,'nb201_cifar10_full_training.pickle'),
        'c100':('cifar100','cifar100',200,201,5000,5000,'nb201_cifar100_full_training.pickle'),
        'im':('ImageNet16-120','ImageNet16-120',200,201,3000,3000,'nb201_ImageNet16_full_training.pickle')}
SYMBOL={'skip_connect':'S','none':'Z','nor_conv_3x3':'C','nor_conv_1x1':'B','avg_pool_3x3':'P'}
def require(condition,msg):
    if not condition:raise ValueError(msg)
def digest(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        while b:=f.read(1048576):h.update(b)
    return h.hexdigest()
class Float64:
    def __init__(self,name,x=0,y=1):
        require(name=='f8' and x==0 and y==1,'unexpected descriptor')
    def __setstate__(self,state):
        require(state[1]=='<','unexpected float format')
def decode_scalar(t,x):
    require(type(t)==Float64 and type(x)==bytes and len(x)==8,'unexpected scalar')
    return struct.unpack('<d',x)[0]
class Restricted(pickle.Unpickler):
    def find_class(self,module,name):
        if (module,name)==('numpy','dtype'):return Float64
        if (module,name)==('numpy.core.multiarray','scalar'):return decode_scalar
        raise ValueError('unsupported external type')
    def persistent_load(self,pid):raise ValueError('external reference')
def curve(p,key):
    with p.open('rb') as f:
        h=hashlib.sha256()
        while b:=f.read(1048576):h.update(b)
        require(h.hexdigest()==HASH[key],'unrecognized training curve release. Aborting before decode.')
        f.seek(0)
        return Restricted(f).load()
def arch_from_str(label):
    parts=re.findall(r'([a-z_0-9]+)~([0-9])',label)
    require(''.join(k for op,k in parts)=='001012','unexpected NAS-Bench-201 order')
    return ''.join(SYMBOL[op] for op,k in parts)
def arch_from_zc(key):
    require(re.fullmatch(r'\(\s*[0-4](?:,\s*[0-4]){5}\s*\)',key) is not None,'bad NASLib tuple')
    src=[int(c) for c in key if c.isdigit()]
    return ''.join('SZCBP'[src[i]] for i in (0,1,3,2,4,5))
def correct(p,n):
    require(type(p) in (int,float) and math.isfinite(p) and 0<=p<=100,'invalid percent')
    x=p*n/100
    require(abs(x-round(x))<0.002,'expected accuracy on declared integer grid')
    return round(x)
def read_json(p):
    def no_dupes(kv):
        d=dict(kv)
        require(len(d)==len(kv),'duplicate JSON keys')
        return d
    return json.loads(p.read_bytes(),object_pairs_hook=no_dupes)
def clean_proxy(obj):
    try:
        x=float(obj['score']);t=float(obj['time'])
        return [x if math.isfinite(x) else '',t if math.isfinite(t) else '']
    except (TypeError,ValueError,KeyError):return ['','']
def analyze(key,data,zc,search,hidden,rewrite):
    ds,inner,vi,ti,vd,td,native=SPLITS[key]
    path=data/native
    if not path.exists():path=data/(key+'.pickle')
    y=curve(path,key)
    index={arch_from_str(arch):points[inner] for arch,points in y.items()}
    keys={arch_from_zc(k):k for k in zc[ds]}
    require(len(keys)==len(index)==len(y)==len(zc[ds])==15625 and set(keys)==set(index),'not all 5^6 encodings aligned')
    a=[];b=[];c=[];d=[];delta=[];grid=[];extra=[];eq_mix=0
    for code in sorted(keys):
        enc=keys[code]
        z=zc[ds][enc];v=index[code]
        ev=v['eval_acc1es']
        require(len(v['train_acc1es'])==200 and len(ev)==ti+1,'curve length changed')
        val=ev[vi];test=ev[ti];published=z['val_accuracy']
        nv=correct(val,vd);nt=correct(test,td)
        require(math.isfinite(published) and 0<=published<=100,'invalid field')
        a.append(published==test);b.append(published==val)
        c.append(abs(published-test)<1e-5);d.append(abs(published-val)<1e-5)
        delta.append(100*(nt/td-nv/vd))
        grid.append(abs(ev[199]*vd/100-round(ev[199]*vd/100))<.002)
        if key!='c10':
            extra.append(abs(ev[199]-(val+test)/2))
            eq_mix+=int(extra[-1]<1e-5)
        # Only search-safe columns are written here. Test labels NEVER enter this CSV.
        if search is not None:
            lin=[ds,code,enc,nv,vd,nv*100/vd,v['cost_info']['train_time']*200]
            for proxy in ('nwot','synflow','jacov','zen'):lin.extend(clean_proxy(z.get(proxy,{})))
            search.writerow(lin)
        if hidden is not None:hidden.writerow([ds,code,nt,td,nt*100/td])
        if rewrite:z['val_accuracy']=val
    label='last_test' if all(a) and not all(b) else 'validation' if all(b) and not all(a) else 'unknown'
    return dict(dataset=ds,curve_file=path.name,source_hash=HASH[key],architectures=len(index),metric=label,
        validation_index=vi,test_index=ti,validation_n=vd,test_n=td,
        exact_field_test=sum(a),exact_field_validation=sum(b),tol_1e5_field_test=sum(c),tol_1e5_field_validation=sum(d),
        entry199_on_validation_grid=sum(grid),avg_pair_equals_199=eq_mix if extra else None,
        avg_pair_max_difference=max(extra) if extra else None,
        test_minus_validation_pp=statistics.mean(delta),mean_abs_gap_pp=statistics.mean(map(abs,delta)),
        max_abs_gap_pp=max(map(abs,delta)),different=sum(abs(x)>1e-7 for x in delta))
def run(data,zc_path,out=None,repair=False):
    if repair and out is None:raise ValueError('repair requires --out')
    zc=read_json(zc_path)
    tasks=[];search=hidden=None
    import contextlib
    with contextlib.ExitStack() as stack:
        if out:
            out.mkdir(parents=True,exist_ok=False)
            def writer(name):
                return csv.writer(stack.enter_context((out/name).open('x',encoding='utf8',newline='')))
            search=writer('search.csv');hidden=writer('held_out.csv')
            search.writerow('dataset arch zc_key val_hits val_n val_accuracy train_proxy_s nwot nwot_s synflow synflow_s jacov jacov_s zen zen_s'.split())
            hidden.writerow('dataset arch test_hits test_n test_accuracy'.split())
        for k in SPLITS:tasks.append(analyze(k,data,zc,search,hidden,repair))
    audit=dict(zc_sha256=digest(zc_path),matches_pinned_zc=digest(zc_path)==ZC_SHA,rows=tasks)
    if out:
        if repair:
            require(audit['matches_pinned_zc'] and all(z['metric']=='last_test' for z in tasks),'repair accepts only the pinned original')
            # Match the original Python JSON conventions for any nonfinite proxy scores.
            fixed=out/'zc_nasbench201.validation.json'
            with fixed.open('x',encoding='utf8') as f:json.dump(zc,f,separators=(',',':'))
            audit['repaired_sha256']=digest(fixed)
        for fname in ['search.csv','held_out.csv']:audit[fname]=digest(out/fname)
        with (out/'audit.json').open('x',encoding='utf8') as f:json.dump(audit,f,indent=2)
    return audit
if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--data',type=Path,default=ROOT.parent/'nas_data')
    ap.add_argument('--zc',type=Path)
    ap.add_argument('--out',type=Path,help='fresh output directory only')
    ap.add_argument('--repair',action='store_true',help='create separate local copy using validation labels')
    ap.add_argument('--require-valid',action='store_true',help='exit 2 if any validation label is not the authentic validation split')
    args=ap.parse_args()
    result=run(args.data,args.zc or args.data/'zc_nasbench201.json',args.out,args.repair)
    print(json.dumps(result,indent=2))
    if args.require_valid and not all(r['metric']=='validation' for r in result['rows']):sys.exit(2)
