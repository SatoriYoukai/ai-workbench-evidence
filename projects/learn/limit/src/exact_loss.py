"""The nominal difference set is exactly three half-open intervals.
Assumes successful independent recomputation of the all-control and upper
certificates. Uses no sampled starts or simulator.
"""
from pathlib import Path
from fractions import Fraction as R
import json,sys
from critical import S,F,GOAL,word,prop,isolate,check_trig
from optimal import CUTS_INT,PLANS
from comparison import load,profile
from continuous import init,advance,xb,velocity_min
from envpool_guard import choices,curve
from bisect import bisect_right

def follow(l,h,T,a,b,branch=False):
    """Verify a word up to T except for the special guard at tick 33."""
    state=init(l,h)
    for i,u in enumerate(word(T,a,b)):
        if not (branch and i==33):
            assert choices(state,i,0,0)==[u//F],(l,h,T,i,state)
        state=advance(state,u//F,0)
        assert state
    return state

def swing_point(l,h):
    route=word(33,0,33)
    y=follow(l,h,33,0,33)
    lo,hi=velocity_min(y),2*y[1]-velocity_min(y)
    assert hi<0
    # G = x_33 + .849 - v_33(8.22+178 v_33).  Use v_33=x_33-x_32.
    # Both derivatives use the same normalized interval parameter.
    end=prop(route,(),[(l,h)],grad=True,safe=True)
    before=prop(route[:-1],(),[(l,h)],grad=True,safe=True)
    dx=end[3][0];ex=end[4][0]
    dv=dx-before[3][0];ev=ex+before[4][0]
    assert (dx+ex)*S<min(k*b for k in (8220*F+356*lo,8220*F+356*hi)
                                     for b in (dv-ev,dv+ev))
    m=-415385455004*10**6
    a,b=m-10**7,m+10**7
    assert l<a<b<h
    for s in (a,b):
        z=follow(s,s,33,0,33)
        l1,h1=xb(z)
        lo=velocity_min(z);hi=2*z[1]-lo
        p,q=curve(lo,hi,-849*F,8220*F,178,0)
        assert (l1>q if s==a else h1<p)
    return a,b

def solve():
    check_trig()
    rows=load('nominal_envpool')
    roots=load('roots')
    components=profile(rows,roots)
    assert len(components)==22
    gaps=[]
    replacements={
        2:(12,50,482247736350),
        4:(0,38,472010596696),
        20:(0,33,415279606208)
    }
    for j,(l,h) in enumerate(components):
        i=19 if j==20 else 20 if j==21 else j
        T,a,b,lo,hi=roots[i][:5]
        # On this band optimum is T+1 until root_T, then T.
        if i>0:assert roots[i-1][4]<l
        if i+1<len(roots):assert h<roots[i+1][3]
        assert l<=lo or j==20
        assert all(k[1]<=T+1 for u,v,k in rows if l<=v and h>=u)
        q=bisect_right(CUTS_INT,l)
        assert q==bisect_right(CUTS_INT,h) and PLANS[q]==(a,b)
        if j not in replacements:
            follow(l,h,T,a,b)
            continue
        if j==20:
            assert T==84 and hi<l
            start=swing_point(l,h)
            follow(l,h,T,a,b,branch=True)
        else:
            assert hi<h
            start=(lo,hi)
        u,v,m=replacements[j]
        follow(l,h,T,u,v,branch=(j==20))
        route=word(T,u,v)
        end=isolate(T,route,m,l)
        z=prop(route,(),[(l,h)],grad=True,safe=True)
        assert z and z[2]>0 and z[3][0]>z[4][0]
        assert l<=start[0]<start[1]<end[0]<end[1]<=h
        gaps.append((T,start,end,(a,b),(u,v)))
    print('exact difference set')
    for gap in gaps:print(gap)
    lower=sum(R(g[2][0]-g[1][1],200*F) for g in gaps)
    upper=sum(R(g[2][1]-g[1][0],200*F) for g in gaps)
    print('expected excess steps',lower,upper,float(lower),float(upper))
    print('pointwise optimal percentage',float(100*(1-upper)),float(100*(1-lower)))
    return gaps

if __name__=='__main__':
    if not __debug__:raise RuntimeError("assertions required")
    z=solve()
    if len(sys.argv)>1:Path(sys.argv[1]).write_text(json.dumps(z,indent=1)+'\n','utf8')
