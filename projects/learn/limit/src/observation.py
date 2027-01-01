"""Optimal radius of adversarial noise on a single reset observation.
The dynamics and actions here are exact reals, with no later observations.
The critical cut is the midpoint of two roots, not its decimal printout.
"""
from fractions import Fraction as R
from pathlib import Path
import json, sys
from critical import S,F,word,prop,isolate,coarse,DECISIONS,GOAL,check_trig
from optimal import PLANS,certify
M=S//10**6
D=690*M
CUT=(-530000*M,-490000*M,None,-472800*M,-460000*M,-447000*M,-432000*M,-411000*M)

def proof():
    check_trig()
    pts=coarse()
    roots={}
    for k,(a,b,m) in enumerate(DECISIONS):
        T=103-k
        roots[T]=isolate(T,word(T,a,b),m,pts[k])
    # p is the root at step 101 for the plan that is forced at s_100.
    assert DECISIONS[3][:2]==PLANS[3]==(0,38)
    start=-474922*M
    p,q=isolate(101,word(101,0,38),474921959625,start)
    s,t=roots[100]
    assert roots[101][1]<start<p<q<s<t<roots[99][0]
    # The prefix cannot hit at 101 for starts just to the left of p.
    # Its maximal last force is +1, already selected by this plan.
    dlo,dhi=R(s-q,2*S),R(t-p,2*S)
    clo,chi=R(s+p,2*S),R(t+q,2*S)
    assert 0<dlo<=dhi<R(D,S)
    print("radius bounds",dlo,dhi,float(dlo),float(dhi))
    print("cut bounds",clo,chi,float(clo),float(chi))
    ranges=[]
    for j in range(9):
        l=-600*F if j==0 else q if j==3 else CUT[j-1]-D
        h=-400*F if j==8 else t if j==2 else CUT[j]+D
        assert l<h
        ranges.append((l,h))
    for a,b in zip(ranges,ranges[1:]):assert a[1]>=b[0]
    assert CUT[1]+D<p and t<CUT[3]-D
    # Ranges above enclose each true reset set except [p_true,q) for
    # idx=3, which is covered by isolate(101). Index 2 requires y<cut,
    # hence s_true<root_100. At every root strip certify the schedule.
    for T,(lo,hi) in roots.items():
        active=[]
        for j,(l,h) in enumerate(ranges):
            if not (h<lo or l>hi):
                if j==2 and T==100:continue
                active.append(j)
        assert len(active)==1 and PLANS[active[0]]==DECISIONS[103-T][:2],(T,active)
    edges=[-600*F]+[roots[T][1] for T in range(103,82,-1)]+[-400*F]
    out=[]
    for k,(a,b) in enumerate(zip(edges,edges[1:])):
        T=104-k
        for j,(l,h) in enumerate(ranges):
            if j==2 and T<=100:continue
            lo,hi=max(a,l),min(b,h)
            if lo>hi:continue
            cells=certify(T,j,lo,hi)
            assert cells[0][0]==lo and cells[-1][1]==hi
            assert all(x[1]==y[0] for x,y in zip(cells,cells[1:]))
            out.append([T,j,cells])
    # Rational implementation: cut to the right at -.474232.
    c=-474232*M
    practical=689959*S//10**9
    assert c-practical>=q and c+practical<s and 0<practical<D
    print('exact robustness',len(out),'time/schedule pairs',
          sum(len(c) for _,_,c in out),'boxes')
    return dict(p=[p,q],s100=[s,t],ranges=ranges,checks=out)

if __name__=='__main__':
    if not __debug__:raise RuntimeError("assertions required")
    result=proof()
    if len(sys.argv)>1:Path(sys.argv[1]).write_text(json.dumps(result,indent=1)+'\n','utf8')
