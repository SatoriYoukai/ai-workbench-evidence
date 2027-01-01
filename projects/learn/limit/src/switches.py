"""Three tiny bands missed by a uniform grid. The guard is the observed reset.
Usual model in the note. Nominal and allowed perturbations must both pass.
Uses the interval kernel in cover/study.
"""
from pathlib import Path
import json, sys
sys.path.insert(0, str(Path(__file__).resolve().parents[2]/'cover'/'study'))
from continuous import S, OBS, init, advance, xb, velocity_min, GOAL, check_trig
from envpool_guard import bounds
U=S//10**6
BANDS=(
    (-482292,-482251,13,51,101),
    (-472058,-472014,0,37,99),
    (-415376,-415300,0,34,84),
)

def clock(l,h,a,b):
    s=init(l,h)
    first=105
    for i in range(104):
        s=advance(s,-1 if a<=i<b else 1)
        if s is None:return
        x,y=xb(s)
        if y>=GOAL:first=min(first,i+1)
        if x>=GOAL and velocity_min(s)>=0:return first,i+1

def inspect(a,b,u,v,t):
    lo=a*U-OBS
    hi=b*U+OBS
    stack=[(lo,hi)]
    rows=[]
    while stack:
        l,h=stack.pop()
        c=clock(l,h,u,v)
        d=bounds(l,h)
        if c==(t,t) and d==(t+1,t+1):
            rows.append([l,h,d,c])
        else:
            if h-l<U//1000:raise ValueError((l,h,d,c))
            m=(l+h)//2
            stack.extend([(m,h),(l,m)])
    assert rows[0][0]==lo and rows[-1][1]==hi and all(x[1]==y[0] for x,y in zip(rows,rows[1:]))
    return rows

def verify():
    check_trig()
    proof=[]
    gain=0
    for a,b,u,v,t in BANDS:
        z=inspect(a,b,u,v,t)
        assert -600000<a<b<-400000
        assert all((k-a)*(k-b)>0 for k in range(-600000,-399999,400))
        print(a,b,u,v,t,'subintervals',len(z))
        proof.append(z)
        gain+=(b-a)*U-2*OBS
    assert all(k[1]*U+OBS<j[0]*U-OBS for k,j in zip(BANDS,BANDS[1:]))
    print("mean advance at least",gain/(200000*U))
    return proof

if __name__=='__main__':
    if not __debug__:raise RuntimeError("assertions required")
    rows=verify()
    if len(sys.argv)>1:
        with open(sys.argv[1],'w',encoding='utf8') as f:json.dump(rows,f,indent=1)
