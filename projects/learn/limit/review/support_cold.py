"""Independent check of the four support tests. Standard library, no imports
from the proof programs and no saved certificates used as premises.
Run with assertions enabled. A unit of state is 10^-15.
"""
from pathlib import Path
from math import factorial
from fractions import Fraction as R
from functools import lru_cache
from itertools import product
from csv import reader

S = 10**15
U = S // 1000
K = 400*S
root = Path(__file__).resolve().parents[1] / "records"
cases = [tuple(map(int, x.split())) for x in (root / "cases.txt").read_text().splitlines()]
assert [c[:4] for c in cases] == [(103,17,55,55), (101,13,51,12), (99,0,37,37), (84,0,34,33)]
assert all(-600*U <= l < h <= -400*U and h-l == S//100000 for *_, l,h in cases)

# Exact Taylor polynomials on the nearest thousandth, common denominator.
# The tail and final floor together cost under two units for each function.
D = factorial(48)*1000**48
assert 7**49*S < factorial(49)
poly = [(-1 if j%4 >= 2 else 1)*(D//(factorial(j)*1000**j)) for j in range(49)]
@lru_cache(maxsize=7001)
def mesh(j):
    assert 0 <= j <= 7000
    c = s = 0
    for a,b in zip(poly[48:0:-2],poly[47::-2]):
        c = c*j*j+a
        s = s*j*j+b
    return (c*j*j+poly[0])*S//D, s*j*S//D

def trig(z):
    j,q = divmod(abs(z)+U//2, U)
    q -= U//2
    c,s = mesh(j)
    a = S-q*q//(2*S)
    b = q-q*q*q//(6*S*S)
    return (c*a-s*b)//S, ((s*a+c*b)//S)*(1 if z>=0 else -1)

def init(l,h):
    c = (l+h)//2
    return c,0,0,(h-c,),(0,)

def step(z,u,rad=0):
    # Norm ||(dx,12 dv)||_2.  The position radius before the step is w.
    x,v,r,a,b = z
    w = r+sum(map(abs,a))
    if w>S or abs(3*x)>7*S:
        return None
    c,s = trig(3*x)
    p = 3*s
    d = abs(12*p)+abs(K+144*p)
    assert 5*d <= 12*K and len(a)<=4
    r += -((-21*d*r)//(480*K))+13*(8-((-9*w*w)//(800*S)))
    v += u-c//400
    x += v
    b = tuple(y+p*t//K for t,y in zip(a,b))
    a = tuple(t+y for t,y in zip(a,b))
    if rad:
        a += (rad,)
        b += (rad,)
    return x,v,r,a,b

def radii(z):
    return z[2]+sum(map(abs,z[3])), (z[2]+11)//12+sum(map(abs,z[4]))

def marks(T,start,tail,rev=()):
    # r = T - index in reverse time. A mark may be the first suffix control.
    yield tuple(sorted(T-r for r in rev))
    for r in range(rev[-1]+36 if rev else tail+1,T-start+1):
        yield from marks(T,start,tail,rev+(r,))

def bound(T,l,h,sign,speed=False,prefix=()):
    tail = 18 if speed else 36
    goal = 70*U if speed else (500*U if sign>0 else 1200*U)
    count = 0
    final = -10*S
    for slots in marks(T,len(prefix),tail):
        count += 1
        first = T if prefix else (slots[-1]+1+tail if slots else 1)
        u = list(prefix)+[sign*U]*(T-len(prefix))
        for j in slots:
            for i in range(len(prefix),j):
                u[i] *= -1
        todo = [((l,h),)+((-U,U),)*len(slots)]
        while todo:
            box = todo.pop()
            z = init(*box[0])
            rad = {}
            for j,(a,b) in zip(slots,box[1:]):
                u[j] = (a+b)//2
                rad[j] = b-u[j]
            worst = -10*S
            for i,f in enumerate(u):
                z = step(z,f,rad.get(i,0))
                if z is None:
                    break
                if i+1 >= first:
                    hi = sign*z[int(speed)] + radii(z)[int(speed)]
                    worst = max(worst,hi)
                    if worst >= goal:
                        break
            else:
                final = max(final,worst)
                continue
            j = max(range(len(box)), key=lambda i: (box[i][1]-box[i][0])*(20 if i else 1))
            a,b = box[j]
            m = (a+b)//2
            assert a<m<b,(T,l,h,slots,prefix,box)
            todo += [box[:j]+(cell,)+box[j+1:] for cell in ((a,m),(m,b))]
    assert final<goal
    return count,final

def actions(T,a,b,k,l,h):
    route = tuple(-U if a <= i < b else U for i in range(T))
    allv = [bound(T,l,h,1,False,route[:e]+(-route[e],)) for e in range(k+1)]
    return sum(n for n,v in allv), max(v for n,v in allv)

def lower(T,a,b,k,l,h):
    # A free trajectory cannot hit, clip velocity or contact the right
    # wall before T. It cannot contact the left wall through T-37.
    return [bound(n,l,h,s,v)[1] for n,s,v in ((T-1,1,False),(T-1,1,True),
                                               (T-1,-1,True),(T-37,-1,False))]

def observed(T,a,b,k,l,h):
    # Directly verify attainment by a fixed clock. No root data needed.
    targets = {103:(17,55),101:(12,),99:(0,37),84:(33,)}[T]
    data = {i:[] for i in targets}
    for n in range(128):
        z = init(l+(h-l)*n//128,l+(h-l)*(n+1)//128)
        for i in range(T+1):
            x,v = z[:2]
            X,V = radii(z)
            assert x-X > -1200*U and x+X < 600*U and abs(v)+V < 70*U
            if i==T:
                assert x-X>=500*U and v>=V
                break
            assert x+X < 500*U
            if i in targets:
                assert i<=k and x+X<0 and (0<=v-V<=v+V<22*U or v+V<0)
                f,m,c = (-474*U,6490*U,-133) if v>=0 else (-849*U,8220*U,178)
                W = (v-V,v+V)
                terms = [w*(m+c*y) for w,y in product(W,repeat=2)]
                gap = (x-X-f+(-max(terms))//S,x+X-f-min(terms)//S)
                vals = [R(p,S) if v>=0 else R(p,-w) for p,w in product(gap,W)]
                data[i].append((R(W[0],S),R(W[1],S),min(vals),max(vals)))
            z = step(z,-U if a<=i<b else U)
    return {i:tuple((min if j%2==0 else max)(t) for j,t in enumerate(zip(*rows)))
            for i,rows in data.items()}

def constraints(rows):
    a,b,c,d,e,f = [rows[i] for i in (0,12,17,37,33,55)]
    M = R(1,10**6)
    assert a[0]==a[1]==0 and a[3]<=1960*M
    assert 6900*M<b[0]<=b[1]<6910*M and b[2]>2200*M
    assert 17230*M<c[0]<=c[1]<17240*M and c[3]<360*M
    assert 2326*M<-d[1]<=-d[0]<2327*M and d[2]>400000*M
    assert 9368*M<-e[1]<=-e[0]<9370*M and e[3]<-2000*M
    assert 17812*M<-f[1]<=-f[0]<17814*M and f[2]>-481000*M
    s1 = (b[2]-a[3])/b[1]
    s2 = (c[3]-b[2])/(c[1]-b[0])
    C = (s2-s1)/c[1]
    B = s1-b[0]*C
    w1,w2,w3 = (-d[1],-d[0]),(-e[1],-e[0]),(-f[1],-f[0])
    theta = (w2[1]-w1[0])/(w3[0]-w1[0])
    hurdle = (1-theta)*d[2]+theta*f[2]-e[3]
    denom = (w2[1]-w1[0])*(w3[1]-w2[0])/(w1[0]*w2[0]*w3[0])
    A = hurdle/denom
    assert B>R(1229,10000) and C<-R(251,20)
    assert theta<R(455,1000) and hurdle>0
    assert A>R(188,10**7) and A/w2[1]-e[3]>R(46,10000)
    print("P1 lower, P2 upper, Q0 lower, Q1-w2*Q2 lower",
          *map(float,(B,C,A,A/w2[1]-e[3])),flush=True)

def main():
    assert __debug__
    rows = {}
    for c in cases:
        rows.update(observed(*c))
    constraints(rows)
    # At wall contact the nominal velocity is zero. Even 36 remaining steps
    # cannot suffice, as seen from the first 35 and the 0.07 final cap.
    wall = [bound(35,-1200*U,-1200*U,1)[1],
            bound(35,-1200*U,-1200*U,1,True)[1],
            bound(35,-1200*U,-1200*U,-1,True)[1]]
    assert wall[0]+70*U<500*U and wall[2]<0
    print("wall",wall,flush=True)
    saved = list(reader((root / "necessary.csv").read_text().splitlines()))
    for c,r in zip(cases,saved,strict=True):
        early = lower(*c)
        n,y = actions(*c)
        assert list(map(int,r[:7]))==[*c,n]
        print(c[0],early,"families",n,"wrong prefix upper",y,flush=True)

if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    main()
