"""Exact checks for capped contact weights. Run after the main rigidity checks."""
import os
for key in ('OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','OMP_NUM_THREADS','VECLIB_MAXIMUM_THREADS'):
    os.environ[key]='1'
from fractions import Fraction as F
from pathlib import Path
import runpy
import numpy as np

base=Path(__file__).resolve().parents[2]/'submissions/Rigidity'
cert=runpy.run_path(str(base/'curvature.py'))
load,check,prove=[cert[k] for k in ('load','check','prove')]
T,SCALE,N,n,d,LIM=[cert[k] for k in ('T','SCALE','N','n','d','LIM')]
def forms():
    x,D,w,ell=load()
    X=np.array(x,dtype=object)
    L=np.diag(np.array(ell,dtype=object))-np.array(w,dtype=object)
    # Entries of U are the squared capped weights, on denominator T^2.
    U=np.array([[min(t-10**6,T)**2 if t else 0 for t in row] for row in w],dtype=object)
    T2=T*T
    gram=X@X.T
    diagblock=np.array([X.T@(U[i,:,None]*X)+(T2//2)*X[i,:,None]*X[i,None,:] for i in range(n)])
    I=np.eye(d,dtype=object)
    mats=[np.empty((N,N),dtype=np.int64) for _ in range(2)]
    for i in range(n):
        blocks=(gram[i]*T2)[:,None,None]*I[None,:,:]+((U[i]-T2)[:,None,None]*X[:,:,None])*X[i,None,None,:]
        blocks[i]+=diagblock[i]
        A=blocks.transpose(1,0,2).reshape(d,N)
        G=L[i,None,:,None]*I[:,None,:]
        for matrix,beta,alpha in zip(mats,[0,2000],[350,-5600]):
            H=A*10**6-beta*T*D**2*G.reshape(d,N)
            H[:,i*d:(i+1)*d]-=alpha*T2*D**2*I
            rounded=(H*SCALE)//(T2*D**2*10**6)
            check(rounded.min()>-LIM and rounded.max()<LIM,'scaled matrix range')
            matrix[i*d:(i+1)*d,:]=rounded
    return mats

def endpoints():
    for r,cut,slope in [(4000,'0.00181',19),(1800,'0.00410',12),
                        (1000,'0.00722',3),(900,'0.00802',1)]:
        A=F(cut)
        b=F(slope,10**6)
        check(F(52)*(F(1,r)+F('2e-12'))**2 < A*A,'sufficient radius')
        for s,h in [(F('1.49'),F('.000349')),(F('1.49'),F('.004')*F('1.49')-F('.005601')),
                    (F('30.5'),F('.004')*F('30.5')-F('.005601'))]:
            check(h-A*A/8 > ((s+F('.708'))*A+751*b)**2,'growth coefficient')
        print('At maximum row distance 1/'+str(r),'verified slope',b)
if __name__=='__main__':
    endpoints()
    for A in forms():
        print('Positive residual slack',prove(A),'/',SCALE)
