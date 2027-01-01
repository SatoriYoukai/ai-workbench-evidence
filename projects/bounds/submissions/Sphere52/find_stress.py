"""Generate a local upper-bound exclusion certificate from Henry Cohn's 52-point data."""
import os
for var in ('OMP_NUM_THREADS','MKL_NUM_THREADS','OPENBLAS_NUM_THREADS','BLIS_NUM_THREADS'):
    os.environ[var]='1'
from pathlib import Path
import json
import sys
import numpy as np

ROOT=Path(__file__).resolve().parent
DATA=ROOT/'cohn-24-52-coordinates.txt'

def dual_diagonal(w):
    """Minimize sum(a) subject to W+diag(a) positive definite by a log barrier."""
    a=w.sum(1)+1
    def objective(x,t):
        try:
            l=np.linalg.cholesky(w+np.diag(x))
            return x.sum()-2*t*np.log(np.diag(l)).sum()
        except np.linalg.LinAlgError:
            return float('inf')
    for t in 10.0**np.arange(1,-7,-1):
        for _ in range(75):
            z=np.linalg.inv(w+np.diag(a))
            grad=1.-t*np.diag(z)
            step=np.linalg.solve(t*z*z,grad)
            slope=grad@step
            if slope<1e-12: break
            old=objective(a,t)
            u=1.
            while u>1e-12 and objective(a-u*step,t)>old-0.01*u*slope: u*=0.5
            if u<=1e-12: break
            a-=u*step
    return a

def build():
    x=np.loadtxt(DATA,delimiter=',')
    x/=np.linalg.norm(x,axis=1,keepdims=True)
    g=x@x.T
    a,b=np.where(np.tril(g,-1)>.0443)
    m,d=x.shape
    idx=np.arange(len(a))
    j=np.zeros((len(a),m,d),float)
    j[idx,a]=x[b]-g[a,b,None]*x[a]
    j[idx,b]=x[a]-g[a,b,None]*x[b]
    u,sv,vh=np.linalg.svd(j.reshape(len(a),m*d),full_matrices=False)
    null=u[:,sv<1e-10]
    vals=null@null.sum(0)
    if np.min(vals)<=0: raise ValueError('weights were not positive')
    w=np.zeros((m,m))
    w[a,b]=w[b,a]=vals
    lam=(w*g).sum(1)
    mu=dual_diagonal(w)
    print('weights',vals.min(),vals.max(),'rows',w.sum(1).min(),w.sum(1).max())
    print('min dual eigenvalue',np.linalg.eigvalsh(w+np.diag(mu))[0])
    print('max error coefficient',(lam+mu).sum()/(2*vals.sum()))
    print('estimated threshold radius', np.sqrt((g[a,b].min()-0.044381045)*2*vals.sum()/(lam+mu).sum()))
    scale=10**14
    return dict(weights=[[int(i),int(k),round(float(v)*scale)] for i,k,v in zip(a,b,vals)],
                normal=[round(float(v)*scale) for v in lam],
                diagonal=[round(float(v+1e-7)*scale) for v in mu])

if __name__=='__main__':
    out=Path(sys.argv[1]) if len(sys.argv)==2 else ROOT/'stress.json'
    out.write_text(json.dumps(build(),separators=(',',':'))+'\n',encoding='ascii')
