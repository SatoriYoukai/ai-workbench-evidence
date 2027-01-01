from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from edit import *
f0=[[-.474,6.49,-133],[-.849,8.22,178]]
f1=[[-.4764,8.765,-305],[-.84645,8.56,164.5]]
f2=[[-.476,8.8,-305],[-.8465,8.55,165.]]
def eval_batch(xs,rule,verbose=True):
    x=xs.copy()
    v=np.zeros_like(x)
    t=np.full_like(x,200,dtype=np.int16)
    rend=np.full_like(x,-1,dtype=np.int16)
    lend=rend.copy()
    for j in range(104):
        def curve(co):return co[0]+v*(co[1]+co[2]*v)
        left=np.where(v<0,x>curve(rule[1]),(x<0)&(v<.022)&(x>=curve(rule[0])))
        rend[(rend<0)&left]=j
        lend[(rend>=0)&(lend<0)&~left]=j
        v+=np.where(left,-.001,.001)-.0025*np.cos(3*x)
        x+=v
        t[(x>=.5)&(v>=0)&(t>104)]=j+1
    tt=104-np.searchsorted([-m/1e12 for a,b,m in DECISIONS],xs,side='right')
    fail=np.flatnonzero(t>tt)
    if verbose:
        print(rule,len(fail),np.mean(t-tt))
        if len(fail):
            r=fail[(np.r_[True,np.diff(fail)>1])]
            h=fail[(np.r_[np.diff(fail)>1,True])]
            for i,k in zip(r,h):
                print(f'{xs[i]:.8f} {xs[k]:.8f}',tt[i],t[i],rend[i],lend[i])
    return t,tt,rend,lend
if __name__=='__main__':
    X=np.linspace(-.6,-.4,20001)
    for f in (f0,f1,f2):eval_batch(X,f)
    for c in [[-.474,8.4,-300],[-.474,8.2,-272],[-.474,8,-250],[-.474,7.7,-220],[-.4742,8.4,-300],[-.474,7.5,-200],[-.474,7,-140]]:
        eval_batch(X,[c,[-.8465,8.55,165.]])
