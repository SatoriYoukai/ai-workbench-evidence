"""Integer interval checks for a two-switch MountainCar controller.
Python 3.10+, standard library only. No external files are read.
Enclosure adapted from heuristic-learning-studies v1.0, selected/clock/certify.py.
"""
from math import factorial
import json, sys

S=10**18
F=S//1000
Q=400*S
TRIG_ERR=2048
E=S//10**10     # per coordinate, each step
OBS=S//10**7    # each individual guard reading
FIRST=-414*F
SECOND=-940*F
LEFT=-600*F
RIGHT=-400*F
GOAL=500*F
HORIZON=200
WIDTH=4129*S//100000
GOOD=-44131*S//100000
DIST=111125*S//1000000

def up(a,b):
    return -((-a)//b)

def trig(z):
    assert abs(z)<=7*S
    a,b,c,d=S,0,0,0
    t=S
    for j in range(1,49,4):
        t=(t*z)//(j*S)
        b+=t
        t=(t*z)//((j+1)*S)
        c+=t
        t=(t*z)//((j+2)*S)
        d+=t
        t=(t*z)//((j+3)*S)
        a+=t
    return a-c,b-d

def init(l,h):
    x=(h+l)//2
    return (x,0,h-x,0,0)

def xb(s):
    x,v,a,b,r=s
    return x-abs(a)-r,x+abs(a)+r

def advance(s,direction,error=E):
    x,v,a,b,r=s
    w=abs(a)+r
    if w>S or abs(3*x)>7*S:
        return None
    c,t=trig(3*x)
    p=3*t
    d=abs(p)+abs(Q//10+10*p)
    assert 5*d<=Q
    r+=up(21*d*r,40*Q)+11*(up(9*w*w,800*S)+64+error)+error
    v+=direction*F-c//400
    x+=v
    b+=p*a//Q
    a+=b
    if abs(v)+abs(b)+up(r,10)>=70*F or x-abs(a)-r<=-1200*F or x+abs(a)+r>=600*F:
        return None
    return x,v,a,b,r

def velocity_min(s):
    return s[1]-abs(s[3])-up(s[4],10)

def delay(l,h):
    """Lower bound on the largest displacement reached by time 12."""
    state=init(l,h)
    for j in range(12):
        state=advance(state,1)
        if state is None or xb(state)[1]>=GOAL: return
    return xb(state)[0]-h-2*OBS

def early(l,h,steps=HORIZON):
    """Check right for <=12, then left forever. The second switch is unreachable."""
    margin=S
    for t in range(13):
        state=init(l,h)
        for j in range(steps):
            if j>=t:
                z=xb(state)[0]-OBS-SECOND
                if z<=0: return
                margin=min(margin,z)
            state=advance(state,1 if j<t else -1)
            if state is None or xb(state)[1]>=GOAL: return
    return margin

def late(l,h,steps=HORIZON):
    """Upper bound for the measured displacement if the car always pushes right."""
    state=init(l,h)
    hi=0
    for _ in range(steps):
        hi=max(hi,xb(state)[1]-l+2*OBS)
        state=advance(state,1)
        if state is None or xb(state)[1]>=GOAL: return
    return hi

def checked_policy(l,h,clock=False,limit=104,relative=False,distance=DIST):
    # Follow all possible decisions if a threshold intersects the box.
    frontier=[(init(l,h),0)]
    lower=limit+1
    for j in range(limit):
        new=[]
        for s,mode in frontier:
            lo,hi=xb(s)
            if clock: choices=[int(15<=j<53)]
            elif mode==0 and relative:
                x0=(l+h)//2
                rx=h-x0
                spread=abs(s[2]-rx)+s[4]+2*OBS
                disp=s[0]-x0
                choices=([0] if disp-spread<distance else [])+([1] if disp+spread>=distance else [])
            elif mode==0:
                choices=([0] if lo-OBS<FIRST else [])+([1] if hi+OBS>=FIRST else [])
            elif mode==1:
                choices=([1] if hi+OBS>SECOND else [])+([2] if lo-OBS<=SECOND else [])
            else: choices=[2]
            for m in choices:
                s2=advance(s,-1 if m==1 else 1)
                if s2 is None: return
                lo2,hi2=xb(s2)
                if hi2>=GOAL:
                    lower=min(lower,j+1)
                if lo2>=GOAL and velocity_min(s2)>=0:
                    continue
                new.append((s2,m))
        if not new:
            return lower,j+1
        if len(new)>64: return
        frontier=new

def cover(l,h,fn):
    stack=[(l,h,0)]
    out=[]
    while stack:
        a,b,z=stack.pop()
        res=fn(a,b)
        if res is not None: out.append([a,b,res])
        else:
            assert z<30 and a+1<b, (a,b,z,fn)
            m=(a+b)//2
            stack.extend([(m,b,z+1),(a,m,z+1)])
    assert out[0][0]==l and out[-1][1]==h
    assert all(a[1]==b[0] for a,b in zip(out,out[1:]))
    return out

def pairs(l,h):
    a=delay(LEFT+l,LEFT+h)
    b=late(RIGHT-WIDTH+l,RIGHT-WIDTH+h)
    if a is not None and b is not None and a>=b: return a-b

def check_trig():
    if not __debug__: raise RuntimeError("enable assertions")
    assert 7**49*S<factorial(49)
    err=0
    total=1
    for j in range(1,49):
        err=up(7*err,j)+1
        total+=err
    assert total<TRIG_ERR

def run():
    check_trig()
    proof={}
    def record(name,rows):
        proof[name]=rows
        vals=[r[2] for r in rows]
        print(name,len(rows),min(vals),max(vals),flush=True)
    assert 0<2*WIDTH<RIGHT-LEFT
    record('pairs',cover(0,WIDTH,pairs))
    record('early',cover(LEFT,LEFT+WIDTH,early))
    record('relative',cover(LEFT,GOOD,lambda l,h:checked_policy(l,h,limit=200,relative=True)))
    assert (GOOD-LEFT)*100000>=79345*(RIGHT-LEFT)
    assert (RIGHT-WIDTH-LEFT)*100000<=79355*(RIGHT-LEFT)
    for policy in ['absolute','clock']:
        def fine(a,b):
            if b-a>2*F: return
            return checked_policy(a,b,policy=='clock')
        runs=cover(LEFT,RIGHT,fine)
        record(policy,runs)
        assert max(r[2][1] for r in runs)<=104
        if policy=='absolute':
            assert 1000*sum((h-l)*k[1] for l,h,k in runs)<=100311*(RIGHT-LEFT)
        else:
            assert sum((h-l)*k[0] for l,h,k in runs)>=102*(RIGHT-LEFT)
        print(policy,'horizon',max(r[2][1] for r in runs),'averages',
              [sum((h-l)*k[i] for l,h,k in runs)/(RIGHT-LEFT) for i in range(2)],flush=True)
    return proof

if __name__=='__main__':
    obj=run()
    if len(sys.argv)>1:
        with open(sys.argv[1],'w',encoding='utf-8') as f:
            json.dump(obj,f,indent=1,allow_nan=False)
            f.write('\n')
