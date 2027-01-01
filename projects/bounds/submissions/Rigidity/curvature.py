"""A posteriori integer certificates for two 1248 by 1248 forms. Python 3.10+, NumPy."""
import os
for key in ('OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','OMP_NUM_THREADS','VECLIB_MAXIMUM_THREADS'):
    os.environ[key]='1'

from fractions import Fraction as F
from pathlib import Path
from math import lcm
import csv
import hashlib
import json
import numpy as np

BASE=Path(__file__).resolve().parents[2]/'submissions/Sphere52'
XSHA='4926bdd91aecf89357d93984fb9394a37f4d4362d3287d427869ab4c1fd7a1c0'
n=52
d=24
N=n*d
T=10**14
PREC=10**8
SCALE=PREC**2
LIM=2**61
def check(p,text):
    if not p:
        raise ValueError(text)
def dot(x,y):
    return sum(i*j for i,j in zip(x,y))
def load():
    raw=(BASE/'cohn-24-52-coordinates.txt').read_bytes()
    check(hashlib.sha256(raw).hexdigest()==XSHA,'source mismatch')
    rows=[[F(z) for z in a] for a in csv.reader(raw.decode('ascii').splitlines())]
    check(len(rows)==n and all(len(a)==d for a in rows),'coordinates')
    D=lcm(*(z.denominator for row in rows for z in row))
    x=[[int(z*D) for z in row] for row in rows]
    norm=[dot(v,v) for v in x]
    check(max(abs(q-D**2) for q in norm)*10**15<D**2,'source norm')
    data=json.loads((BASE/'stress.json').read_text(encoding='ascii'))
    w=[[0]*n for i in range(n)]
    ell=data['normal']
    check(len(ell)==n and all(type(t) is int and t>=0 for t in ell),'normal')
    total=c=0
    for i,j,t in data['weights']:
        check(all(type(v) is int for v in (i,j,t)) and 0<=j<i<n and 0<t and w[i][j]==0,'weight')
        check(F(8,100)<F(t,T)<F(232,100),'weight range')
        w[i][j]=w[j][i]=t
        total+=t
        a=dot(x[i],x[j])
        check(abs(F(a,D**2)-F(4438104552552155,10**17))<F(1,10**16),'contact range')
        c+=t*a
    check(716*T<total<717*T,'weight sum')
    check(max(ell[i]+sum(w[i]) for i in range(n))<60*T,'stress norm')
    c=F(2*c+sum(v*(D**2-t) for v,t in zip(ell,norm)),2*D**2*total)
    check(F(4438104552552154946,10**20)<c<F(4438104552552154947,10**20),'constant')
    res=sum(abs(sum(w[i][j]*x[j][k] for j in range(n))-ell[i]*x[i][k]) for i in range(n) for k in range(d))
    check(F(res,D*total)<F(63,10**16),'residual')
    return x,D,w,ell
def forms():
    x,D,w,ell=load()
    X=np.array(x,dtype=object)
    U=np.array(w,dtype=object)
    L=np.diag(np.array(ell,dtype=object))-U
    gram=X@X.T
    diagblock=np.array([X.T@(U[i,:,None]*X)+10*T*X[i,:,None]*X[i,None,:] for i in range(n)])
    I=np.eye(d,dtype=object)
    mats=[np.empty((N,N),dtype=np.int64) for _ in range(2)]
    for i in range(n):
        # Row of d-by-d blocks. Gauge penalty + contact terms + row constraints.
        blocks=(gram[i]*T)[:,None,None]*I[None,:,:]+((U[i]-T)[:,None,None]*X[:,:,None])*X[i,None,None,:]
        blocks[i]+=diagblock[i]
        A=blocks.transpose(1,0,2).reshape(d,N)
        G=L[i,None,:,None]*I[:,None,:]
        for matrix,beta,alpha in zip(mats, [0,280], [900,160]):
            H=A*10**6-beta*D**2*G.reshape(d,N)
            H[:,i*d:(i+1)*d]-=alpha*T*D**2*I
            rounded=(H*SCALE)//(T*D**2*10**6)
            check(rounded.min()>-LIM and rounded.max()<LIM,'scaled matrix range')
            matrix[i*d:(i+1)*d,:]=rounded
    return mats
def prove(A):
    check(np.array_equal(A,A.T),'not symmetric')
    # Candidate generation only. No floating-point computation is trusted.
    B=np.linalg.cholesky(A.astype(np.float64)/SCALE-0.00001*np.eye(N))
    b=np.rint(B*PREC)
    check(np.all(np.abs(b)<2**31),'factor entry out of range')
    L=b.astype(np.int64)
    # The squared norms of ALL rows bound every partial dot product by Cauchy.
    bound=max(sum(t*t for t in row) for row in L.tolist())
    check(bound<LIM,'factor too large for exact products')
    # matmul on signed int64 has integer semantics. Each entry is < 2**61 in modulus.
    R=A-L@L.T
    check(np.max(np.abs(R))<2**50,'row-sum safety')
    # R represents the exact residual with each entry perturbed by less than one.
    slack=2*np.diag(R)-np.abs(R).sum(axis=1)-N
    check(np.min(slack)>0,'diagonal dominance failed')
    return int(np.min(slack))
if __name__=='__main__':
    for beta,alpha,A in zip((0,280),(900,160),forms()):
        print(f'alpha = {alpha}/10^6, beta = {beta}/10^6, positive slack = {prove(A)}/{SCALE}',flush=True)
