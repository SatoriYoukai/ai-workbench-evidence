"""Four short tests force the support of every exact coefficient repair.
Run after the C checkers and critical.py. Uses nominal state and guards.
A record is [deadline, tick, thrust, x_min, x_max, v_min, v_max,
 min(x-old_curve), max(x-old_curve), lower_ratio, upper_ratio].
All intervals use units 1e-18. The ratio is (x-Q(v))/(-v) for v<0.
"""
from pathlib import Path
from fractions import Fraction as R
import sys,json,csv
from edited import S,F,P0,Q0,SPEED,curve,init,xb,advance,velocity_min,check_trig
HERE=Path(__file__).resolve().parent.parent/'records'
M=S//10**6
C=S//10**15
def counted(T,k):
    return sum(1+sum(1+max(0,T-36-(i+36)) for i in range(e+1,T-36))
               for e in range(k+1))
def load():
    w=[tuple(map(int,r.split())) for r in (HERE/'cases.txt').read_text('ascii').splitlines()]
    roots={r[0]:r for r in json.loads((HERE/'roots.json').read_text())}
    bands=list(csv.reader((HERE/'verified.csv').read_text().splitlines()))
    assert len(bands)==91 and all(r[-1]=='OK' and int(r[6])<int(r[5]) for r in bands)
    assert [r[:4] for r in w]==[(103,17,55,55),(101,13,51,12),(99,0,37,37),(84,0,34,33)]
    rows=list(csv.reader((HERE/'necessary.csv').read_text().splitlines()))
    for (T,a,b,k,l,h),r in zip(w,rows,strict=True):
        assert tuple(map(int,r[:6]))==(T,a,b,k,l,h) and h-l==10**10
        assert r[-1]=='OK' and int(r[6])==counted(T,k) and int(r[7])<500*10**12
        assert roots[T][4]<l*C<h*C<roots[T-1][3] and roots[T][1:3]==[a,b]
        n=4*(104-T)
        assert all(int(u[0])<=l<h<=int(u[1]) for u in bands[n:n+4])
        assert [(int(u[2]),u[3],int(u[4])) for u in bands[n:n+4]]==[
            (T-1,'x',1),(T-1,'v',1),(T-1,'v',-1),(T-37,'x',-1)]
    return w
def test(T,a,b,k,l,h,j):
    assert 0<=j<=k
    l*=C;h*=C
    vals=[]
    for i in range(32):
        z=init(l+(h-l)*i//32,l+(h-l)*(i+1)//32)
        for t in range(j):
            z=advance(z,-1 if a<=t<b else 1,0)
            assert z is not None and xb(z)[1]<500*F
        x,X=xb(z)
        v,V=velocity_min(z),2*z[1]-velocity_min(z)
        assert X<0 and (0<=v<=V<SPEED or V<0)
        m,n=curve(v,V,*(P0 if v>=0 else Q0),0)
        y,Y=x-n,X-m
        q,Q=None,None
        if V<0:
            ratios=[R(p*S,-w) for p in (y,Y) for w in (v,V)]
            q=min(ratios)//1;Q=-((-max(ratios))//1)
        vals.append((x,X,v,V,y,Y,q,Q))
    bound=[(min if i%2==0 else max)(vs) if vs[0] is not None else None
           for i,vs in enumerate(zip(*vals))]
    return [T,j,-1 if a<=j<b else 1]+bound

def run():
    check_trig()
    w=load()
    data=[test(*w[i],j) for i,j in [(2,0),(1,12),(0,17),(2,37),(3,33),(0,55)]]
    assert [v[2] for v in data]==[-1,1,-1,1,-1,1]
    a,b,c,d,e,f=data
    assert a[5]==a[6]==0 and a[8]<=1960*M
    assert 6900*M<b[5]<=b[6]<6910*M and 2200*M<b[7]
    assert 17230*M<c[5]<=c[6]<17240*M and c[8]<360*M
    assert 2326*M<-d[6]<=-d[5]<2327*M and d[9]>400000*M
    assert 9368*M<-e[6]<=-e[5]<9370*M and e[10]<-2000*M
    assert 17812*M<-f[6]<=-f[5]<17814*M and f[9]>-481000*M
    assert R(9370-2326,17812-2326)<R(455,1000)
    assert 400000-881*455>-2000
    for row in data:print(row)
    return data
if __name__=='__main__':
    if not __debug__:raise RuntimeError('assertions required')
    rows=run()
    if len(sys.argv)>1:Path(sys.argv[1]).write_text(json.dumps(rows,indent=1)+'\n','utf8')
