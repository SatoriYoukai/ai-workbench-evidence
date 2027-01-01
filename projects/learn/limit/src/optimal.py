"""All starts, nine schedules. Nominal rule and its robust bounds.
The lower bound also requires the files extreme.c and critical.py.
Here only the Python standard library is required.
"""
from bisect import bisect_right
from pathlib import Path
import json,sys
from critical import S,F,GOAL,word,prop,isolate,coarse,check_trig,DECISIONS
CUTS=(-530,-490,-474,-473,-460,-447,-432,-411)
PLANS=((17,55),(15,53),(13,51),(0,38),(0,37),(0,36),(0,35),(0,34),(0,33))
CUTS_INT=tuple(j*F for j in CUTS)

def schedule(start):
    """Given an exactly observed reset, return (a,b) for the clock.
    For a real-number proof use the exact decimal cuts. This convenient
    float implementation is also covered by the separate robust result.
    """
    return PLANS[bisect_right(tuple(j/1000 for j in CUTS),start)]

def certify(T,idx,l,h):
    # Certify x_T>=.5, v_T>=0, with no clip on the continued trajectory.
    a,b=PLANS[idx]
    route=word(T,a,b)
    todo=[(l,h,0)]
    accepted=[]
    while todo:
        l,h,d=todo.pop()
        p=prop(route,(),[(l,h)],grad=True,safe=True)
        if p is not None and p[2]>=0:
            if p[0]>=GOAL:
                accepted.append((l,h,'range'))
                continue
            if p[3][0]>p[4][0]:
                q=prop(route,(),[(l,l)],safe=True)
                if q and q[0]>=GOAL:
                    accepted.append((l,h,'increasing'))
                    continue
        assert d<26 and h-l>1,(T,idx,l,h,p)
        m=(l+h)//2
        todo.extend([(m,h,d+1),(l,m,d+1)])
    return accepted

def run():
    check_trig()
    assert len(set(PLANS))==9 and len(CUTS_INT)==8
    assert all(a<b for a,b in zip(CUTS_INT,CUTS_INT[1:]))
    assert set(PLANS)==set((a,b) for a,b,_ in DECISIONS)
    assert all(word(83,a,b)!=word(83,c,d)
               for a,b in PLANS for c,d in PLANS if (a,b)!=(c,d))
    # Partition by the upper endpoints of the root brackets.
    # In the omitted tiny portion [root,upper] use isolate directly.
    pts=coarse()
    edges=[-600*F]
    for k,(a,b,m) in enumerate(DECISIONS):
        T=103-k
        lo,hi=isolate(T,word(T,a,b),m,pts[k])
        assert pts[k]<lo<hi<pts[k+1]
        i=bisect_right(CUTS_INT,lo)
        assert i==bisect_right(CUTS_INT,hi) and PLANS[i]==(a,b)
        edges.append(hi)
    edges.append(-400*F)
    out=[]
    for k,(left,right) in enumerate(zip(edges,edges[1:])):
        T=104-k
        for idx,(low,high) in enumerate(zip((-600*F,)+CUTS_INT,CUTS_INT+(-400*F,))):
            l,h=max(low,left),min(high,right)
            if h<l:continue
            cells=certify(T,idx,l,h)
            assert cells[0][0]==l and cells[-1][1]==h
            assert all(a[1]==b[0] for a,b in zip(cells,cells[1:]))
            out.append((T,idx,cells))
    assert out[0][2][0][0]==-600*F and out[-1][2][-1][1]==-400*F
    assert all(a[2][-1][1]==b[2][0][0] for a,b in zip(out,out[1:]))
    print('exact plateau coverage',len(out),'segments',sum(len(c) for _,_,c in out),'boxes')
    return out

if __name__=='__main__':
    if not __debug__:raise RuntimeError("assertions required")
    rows=run()
    if len(sys.argv)>1:Path(sys.argv[1]).write_text(json.dumps(rows,indent=1)+'\n','utf8')
