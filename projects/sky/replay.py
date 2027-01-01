"""Repeat the retrospective ZTF r-band check on twelve preselected objects."""
import argparse, csv, hashlib, io, math, os, urllib.request
from pathlib import Path
os.environ['OPENBLAS_NUM_THREADS']='1'
os.environ['OMP_NUM_THREADS']='1'
import numpy as np
from scipy.fft import rfft, next_fast_len
from scipy.optimize import minimize_scalar
from scipy.signal import find_peaks

def harmonic(t,f,K=6):
 arg=(2*np.pi*f)*(t-t.mean())[:,None]*np.arange(1,K+1)
 return np.column_stack((np.ones(len(t)),np.sin(arg),np.cos(arg)))
def fit(X,y,train,K=6):
 # scale-free ridge on higher harmonics, no roughness constraint on the mean
 ridge=np.r_[0.,np.tile(.002+0.40*(np.arange(1,K+1)/K)**4,2)]
 xx=X[train]
 return np.linalg.solve(xx.T@xx+np.diag(ridge),xx.T@y[train])
def blocks(t,nblocks):
 # contiguous time blocks, ties within an observing night held together
 nights,inv=np.unique(np.floor(t+.5).astype(int),return_inverse=True)
 return (inv*nblocks)//len(nights)
def score(a,freqs,K=6,nblocks=4,return_pred=False):
 t,y,_=a.T
 if len(t)<nblocks*2 or np.ptp(t)<1:return None
 block=blocks(t,nblocks)
 if len(np.unique(block))!=nblocks:return None
 pred=np.zeros((len(t),len(freqs)+1))
 denom=np.zeros(nblocks);loss=np.zeros((nblocks,len(freqs)+1))
 xx=[harmonic(t,f,K) for f in freqs]
 for k in range(nblocks):
  train=block!=k;test=~train
  pred[test,0]=y[train].mean()
  for j,X in enumerate(xx):
   pred[test,j+1]=X[test]@fit(X,y,train,K)
  loss[k]=np.sum((y[test,None]-pred[test])**2,axis=0)
 scale=loss[:,0].sum()
 if scale<=0:return None
 explained=1-loss[:,1:].sum(axis=0)/scale
 if return_pred:return explained,loss,pred,block
 return explained,loss

def initial(t,y,npeaks=10):
 # A ~11 min grid for a first pass ONLY. All model fits use exact observation times.
 span=np.ptp(t); dt=1/128
 u=(t-t.min())/dt; low=np.floor(u).astype(int); w=u-low
 val=y-np.mean(y)
 h=np.bincount(low,val*(1-w),minlength=low.max()+2)+np.bincount(low+1,val*w,minlength=low.max()+2)
 n=next_fast_len(7*len(h),real=True)
 a=np.abs(rfft(h.astype('f4'),n=n,workers=1)[:int(12*n*dt)+1])
 peak=find_peaks(a,distance=max(1,int(n*dt/span*1.4)))[0]
 peak=peak[peak>.04*n*dt]
 ordered=peak[np.argsort(-a[peak])[:npeaks]]
 return ordered/(n*dt)

def refine(a,f,k=6,width=.14):
 # Profile out all linear harmonic coefficients for each proposed frequency.
 t,y,_=a.T
 y=y-y.mean(); span=np.ptp(t)
 def obj(drift):
  x=harmonic(t,f+drift/span,k)
  yhat=x@fit(x,y,slice(None),k)
  return float(np.sum((y-yhat)**2))
 z=minimize_scalar(obj,bounds=(-width,width),method='bounded',options={'xatol':1e-6})
 return f+z.x/span,1-z.fun/np.sum(y*y)

def search(a):
 t,y,e=a.T;span=np.ptp(t)
 fs=initial(t,y)
 grid=[]
 for f in fs:
  for j in range(1,5):
   u=f/j
   if .04<=u<=10 and (not grid or min(abs(u-x) for x in grid)>.2/span):grid.append(u)
 if not grid:return []
 e0=score(a,grid)[0]
 idx=np.argsort(-e0)[:8]
 refined=[refine(a,grid[i])[0] for i in idx]
 e1=score(a,refined)[0]
 return sorted(zip(refined,e1),key=lambda x:-x[1])


TREF=2460000.0

def design(phase,K):
 a=2*np.pi*np.asarray(phase)[:,None]*np.arange(1,K+1)
 return np.column_stack([np.ones(len(phase)),np.sin(a),np.cos(a)])
def predict(phase,b):
 return design(phase,(len(b)-1)//2)@b
def objective(a,f,K=12,rep=3):
 t,y,e=a.T;ph=((t-TREF)*f)%1.
 x=design(ph,K);m=np.median(y);y=y-m
 # Equal weight per observing night, reduced influence of low-quality outliers.
 nights,ix,n=np.unique(np.floor(t+.5),return_inverse=True,return_counts=True)
 w0=1./n[ix]
 base=np.maximum(.015,np.median(e))
 w0=w0*np.minimum(1,(3*base/e)**2)
 ridge=np.r_[0.,np.tile(.002+0.5*(np.arange(1,K+1)/K)**4,2)]
 wt=w0
 for it in range(rep):
  xtw=x.T*wt
  b=np.linalg.solve(xtw@x+np.diag(ridge),xtw@y)
  res=y-x@b
  amp=3*np.maximum(base,e)
  wt=w0*np.minimum(1,amp/np.maximum(1e-12,np.abs(res)))
 loss=np.sum(w0*np.where(np.abs(res)<=amp,res*res,amp*(2*np.abs(res)-amp)))+np.sum(ridge*b**2)
 b[0]+=m
 return loss,b
def peak(b,at,radius=.1):
 q=minimize_scalar(lambda p:-predict([p],b)[0],bounds=(at-radius,at+radius),method='bounded',options={'xatol':1e-7})
 return q.x,-q.fun

def epoch(a,f0,K=12,ref_phase=None):
 span=np.ptp(a[:,0])
 q=minimize_scalar(lambda df:objective(a,f0+df/span,K)[0],bounds=(-.055,.055),method='bounded',options={'xatol':1e-6})
 f=f0+q.x/span
 b=objective(a,f,K)[1]
 phase=np.arange(2048)/2048.
 m=predict(phase,b)
 if ref_phase is None:
  ph=phase[np.argmax(m)]
  ph=(ph+.5)%1-.5
 else:ph=ref_phase
 ph,primary=peak(b,ph,.035)
 msec=predict(phase*.4+.3+ph,b)
 ph2=ph+.3+phase[msec.argmax()]*.4
 ph2,secondary=peak(b,ph2,.035)
 return np.array([1/f,TREF+ph/f,ph2-ph,primary-np.quantile(m,.05),secondary-np.quantile(m,.05)]),b

SPLIT=2459800.
def future(a,p,b):
 t,y,_=a.T
 pred=predict(((t-TREF)/p)%1,b)
 return pred


CATALOGUE = "https://www.astrouw.edu.pl/ogle/ogle4/OCVS/gd/ecl/ecl.dat"
CATALOGUE_SHA = "47cc3403de975facbdad67c79476bf30ba385321b3ad16c3db394a6720cde6e0"
HERE = Path(__file__).resolve().parent

def source(path, url, digest, fetch):
    if path.exists():
        raw = path.read_bytes()
    elif fetch:
        if not (url == CATALOGUE or url.startswith("https://irsa.ipac.caltech.edu/cgi-bin/ZTF/nph_light_curves?")):
            raise ValueError("Unexpected data source")
        with urllib.request.urlopen(url, timeout=90) as response:
            raw = response.read(50_000_000)
    else:
        raise FileNotFoundError(f"{path} is missing. See README.md or add --fetch.")
    if hashlib.sha256(raw).hexdigest() != digest:
        raise ValueError(f"Archive version differs for {path.name}. No replacement made.")
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("xb") as f:
            f.write(raw)
    return raw

def curve(raw, oid):
    measurements = {}
    for v in csv.DictReader(io.StringIO(raw.decode("utf-8"))):
        if v["filtercode"] != "zr" or v["oid"] != oid:
            continue
        try:
            t, mag, err, ra, dec = (float(v[k]) for k in ("hjd", "mag", "magerr", "ra", "dec"))
            flags = int(v["catflags"])
        except (TypeError, ValueError):
            continue
        if flags == 0 and math.isfinite(t + mag + err + ra + dec) and 0 < err < .2:
            measurements[v["expid"]] = (t, mag, err)
    return np.array(sorted(measurements.values()))

def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--data", type=Path, default=HERE/"inputs")
    ap.add_argument("--fetch", action="store_true", help="Download missing files from OGLE and IRSA")
    ap.add_argument("--star", help="Check just one six-digit OGLE suffix, e.g. 579740")
    opt = ap.parse_args()
    with (HERE/"tests.csv").open(encoding="utf-8") as f:
        tests = [r for r in csv.DictReader(f) if not opt.star or r["object"] == "OGLE-GD-ECL-"+opt.star]
    if not tests:
        raise ValueError("Unknown object")
    cat = source(opt.data/"ecl.dat", CATALOGUE, CATALOGUE_SHA, opt.fetch)
    ids = {r["object"] for r in tests}
    fixed = {}
    for row in io.BytesIO(cat):
        col = row.split()
        if col and col[0].decode("ascii") in ids:
            fixed[col[0].decode("ascii")] = float(col[3])
    total = 0
    for row in tests:
        name = row["object"]
        raw = source(opt.data/(name+".csv"), row["url"], row["sha256"], opt.fetch)
        a = curve(raw, row["oid"])
        train, test = a[a[:,0] < SPLIT], a[a[:,0] >= SPLIT]
        if (len(train), len(test)) != (int(row["r_train"]), int(row["r_test"])):
            raise ValueError(f"{name}: different observation count")
        p = epoch(train, search(train)[0][0])[0][0]
        y = test[:,1]
        scale = np.sum((y-train[:,1].mean())**2)
        def score_at(period):
            weights = objective(train, 1/period, 12)[1]
            return 1-np.sum((y-future(test, period, weights))**2)/scale
        q, old = score_at(p), score_at(fixed[name])
        expected = [float(row[k]) for k in ("p_train_r","blind_score","OGLE_score")]
        if not (np.allclose([p,q,old], expected, atol=2e-6, rtol=0) and q > old):
            raise ValueError(f"{name}: reproduction differs: {(p,q,old)} versus {expected}")
        print(f"{name}  period={p:.9f} d  Q={q:.6f}  Q_OGLE={old:.6f}  n_late={len(test)}", flush=True)
        total += len(test)
    print(f"Verified {len(tests)} stars and {total} later ZTF r observations.")

if __name__ == "__main__":
    main()
