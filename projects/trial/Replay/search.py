"""Search policies for evaluating the split issue. Python -IBS, local vendor only.
No access to test or reference histories in clean mode. One thread.
"""
from pathlib import Path
import os,sys,time,random,hashlib,json,csv
from functools import lru_cache
ROOT=Path(__file__).resolve().parent
for name in ('OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS','NUMEXPR_NUM_THREADS','BLIS_NUM_THREADS'):os.environ[name]='1'
sys.path.insert(0,str(ROOT/'vendor'))
import xgboost as xgb
import numpy as np
assert xgb.__version__=='1.6.1' and np.__version__=='1.22.4'
DATA=['cifar10','cifar100','ImageNet16-120']
MODES=['only_adj','only_zc','zc_and_adj']
TABLES=json.loads((ROOT/'tables.json').read_bytes())
PARAMS=dict(objective='reg:squarederror',eval_metric='rmse',booster='gbtree',max_depth=6,min_child_weight=1,
            colsample_bytree=1,learning_rate=.3,colsample_bylevel=1,nthread=1)
@lru_cache(None)
def arr(name):
    path=ROOT/'tables'/name
    assert hashlib.sha256(path.read_bytes()).hexdigest()==TABLES[name]
    return np.fromfile(path,dtype='<f4' if name.endswith('history') else '<f8')
def data(ds,mode,scores):
    features=arr(ds+'.features').reshape(15625,43)
    if mode=='only_adj':x=features[:,:30]
    elif mode=='only_zc':x=features[:,30:]
    elif mode=='zc_and_adj':x=features
    else:raise KeyError(mode)
    assert scores in ('clean','pub')
    y=arr(ds+'.'+scores)
    assert np.isfinite(x).all() and np.isfinite(y).all()
    return x,y
def random_batches(seed,nround=19):
    r=random.Random(seed)
    def draw(n):return [r.choice(range(15625)) for i in range(n)]
    return draw(10),[draw(100) for i in range(nround)]
def prediction(X,y,q,candidate,iterations=500):
    target=y[q]
    mean=np.mean(target);std=np.std(target)
    assert std>0
    tr=xgb.DMatrix(X[q],label=(target-mean)/std,nthread=1)
    model=xgb.train(PARAMS,tr,num_boost_round=iterations)
    te=xgb.DMatrix(X[candidate],nthread=1)
    raw=model.predict(te).astype(np.float64)
    return raw*std+mean
def search(ds,mode,seed,scores,nround=19,iterations=500):
    x,y=data(ds,mode,scores)
    queried,batches=random_batches(seed,nround)
    for candidate in batches:
        values=prediction(x,y,queried,candidate,iterations)
        # With exactly 1 predictor the standard deviation of ITS is zero.
        choices=np.argsort(values)[-10:][::-1]
        queried.extend(candidate[i] for i in choices)
    return queried
def check(ds,mode,seed,ids):
    hist=arr(mode+'.history').reshape(3,400,200)[DATA.index(ds),seed-9000,:len(ids)]
    y=arr(ds+'.pub')[ids]
    obs=np.maximum.accumulate(y).astype(np.float32)
    assert list(obs[:10])==list(hist[:10])
    dif=np.nonzero(hist!=obs)[0]
    return dict(dataset=ds,mode=mode,seed=seed,n=len(hist),mismatch=len(dif),first_mismatch=int(dif[0]+1) if len(dif) else 0,
                maximum_error_pp=float(np.max(abs(hist-obs))),reported_last=float(hist[-1]),replayed_last=float(obs[-1]))
def pilot(seed,nround):
    print('Calibration only',seed,nround,'boost rounds 500',flush=True)
    for mode in MODES:
        for ds in DATA:
            start=time.perf_counter();cpu=time.process_time()
            ids=search(ds,mode,seed,'pub',nround)
            row=check(ds,mode,seed,ids)
            print(json.dumps(dict(row,cpu=time.process_time()-cpu,elapsed=time.perf_counter()-start)),flush=True)
if __name__=='__main__':pilot(int(sys.argv[1]),int(sys.argv[2]))

