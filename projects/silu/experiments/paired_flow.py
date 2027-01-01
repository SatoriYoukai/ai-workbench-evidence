"""Small actual two-example trajectories for the orthogonal pairing theorem.

Run python -IB -X utf8 paired_flow.py. No paths depend on the NTK construction.
All parameters are trained separately. Ordinary rows start identical and
remain identical in exact flow by symmetry. The solver imposes no tying.
The clock is log(r/r0), so reaching a radius has no physical-time guarantee.
"""
import os
for key in ('OMP_NUM_THREADS','OPENBLAS_NUM_THREADS','MKL_NUM_THREADS'):
    os.environ[key]='1'
import json
import numpy as np
from scipy.optimize import brentq
from scipy.integrate import solve_ivp
from scipy.special import expit

s=brentq(lambda z:1+z+np.exp(z),-2.,-1.,xtol=1e-15)
def phi(z):
    return z*expit(z)
mu=-phi(s)
eps,alpha,v0=5e-4,.30,.40
radii=np.array([1.,1.001,1.01,1.05,1.2,2.,4.,8.])

def statistics(p):
    u,v,b=p.reshape(-1,3).T
    return np.array([np.linalg.norm(p),-b@phi(u),b@phi(v),-b@np.maximum(0,u),b@np.maximum(0,v)])

def pair(k,T):
    Z=np.array([(s,v0,T)]*k+[(eps,alpha*T,-eps)]).ravel()
    def other(t):
        st=brentq(lambda x:phi(x)+mu/t,s,0.,xtol=1e-15)
        w=(v0-eps*alpha/k)/t
        B=np.sqrt((alpha**2-k*(t*t-1))*T*T+k*(s*s+v0*v0-st*st-w*w))
        return np.array([(st,w,t*T)]*k+[(eps,-B,-eps)]).ravel()
    t=brentq(lambda t:statistics(other(t))[2]-statistics(Z)[2],
             1.,1.+.01/k,xtol=1e-15)
    P=other(t)
    err=max(abs(statistics(Z)-statistics(P)))
    assert err<1e-9 and statistics(Z)[3]>0
    return Z,P,err

def rhs(clock,p,loss):
    u,v,b=p.reshape(-1,3).T
    a=-b@phi(u)
    d=b@phi(v)
    # Normalize q+ + q- to one, retaining their relative size in the log domain.
    logp,logn=(-a,-d) if loss=='exp' else -np.logaddexp(0.,[a,d])
    qp,qn=expit(logp-logn),expit(logn-logp)
    du=-qp*b*(expit(u)+phi(u)*expit(-u))
    dv= qn*b*(expit(v)+phi(v)*expit(-v))
    db=-qp*phi(u)+qn*phi(v)
    G=np.column_stack((du,dv,db)).ravel()
    radial=p@G
    assert radial>0
    return (p@p)/radial*G

def run(p,loss,tol):
    raw=solve_ivp(rhs,(0.,np.log(radii[-1])),p,args=(loss,),method='Radau',
                  t_eval=np.log(radii),rtol=tol,atol=tol*1e-4)
    if not raw.success:
        raise RuntimeError(raw.message)
    obs=[]
    for target,w in zip(radii,raw.y.T):
        r,hp,hn,hp0,hn0=statistics(w)
        assert abs(r/(np.linalg.norm(p)*target)-1)<2e-5
        obs.append(dict(radius_ratio=r/np.linalg.norm(p),silu_over_opt=4*min(hp,hn)/r**2,
                        relu_over_opt=4*min(hp0,hn0)/r**2,
                        special_u=w[-3],special_b=w[-1]))
    return obs

def main():
    record=[]
    for k,T,loss in ((1,80.,'exp'),(7,80.,'logistic')):
        Z,P,err=pair(k,T)
        result=dict(width=k+1,T=T,loss=loss,match_abs=err,initial=statistics(Z).tolist())
        for branch,p in [('Z',Z),('P',P)]:
            coarse=run(p,loss,3e-7)
            fine=run(p,loss,3e-9)
            delta=max(abs(x[tag]-y[tag]) for x,y in zip(coarse,fine)
                      for tag in ('silu_over_opt','relu_over_opt'))
            assert delta<3e-5
            result[branch]=dict(max_margin_ratio_change=delta,observations=fine)
        record.append(result)
    print(json.dumps(record,indent=2))

if __name__=='__main__':
    main()
