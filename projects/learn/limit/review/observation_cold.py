"""Independent replay of the single-reset proofs, no project imports.

Reads the exhibited partitions, not their truth values. Conditional on the
all-control staircase and uniqueness at s_100. Python 3.10+, assertions on.
"""
from decimal import Decimal
from fractions import Fraction
from math import isqrt, factorial
from pathlib import Path
import json

if not __debug__:
    raise RuntimeError("assertions required")
DIR = Path(__file__).resolve().parents[1] / 'records'
B = 10**18                       # coordinates in input records
S = 10**30                       # working scale
L, H = -6*B//10, -4*B//10
D = 400*S
N = 25
TE = 256
P = [(17,55),(15,53),(13,51),(0,38),(0,37),(0,36),(0,35),(0,34),(0,33)]


def up(n, d):
    return -(-n//d)


def trig_check():
    # Horner remainders for cos_50 and sin_51, on [-4,4].
    for j in (2*N+1, 2*N+2):
        assert 4**j*S < factorial(j)
    c = s = 0
    for j in range(2*N, 0, -2):
        c = 1 + up(16*c, j*(j-1))
        s = 1 + up(16*s, j*(j+1))
    assert max(c+1, 4*s+2) <= TE


def cs(z):
    assert abs(z) <= 4*S
    c = s = S
    zz = z*z
    for j in range(2*N, 0, -2):
        c = S - (zz*c)//(S*S*j*(j-1))
        s = S - (zz*s)//(S*S*j*(j+1))
    return c, z*s//S


def state(l, h, pair, steps, noise=0):
    # x+a*zeta, v+b*zeta, |zeta|<=1. Remainder norm ||(dx,10 dv)||_2.
    # g bounds the error of (a,10 b) as derivative wrt zeta at zero noise.
    assert L <= l <= h <= H
    x = (l+h)*(S//B)//2
    a = (h-l)*(S//B)//2
    v = b = r = g = 0
    for i in range(steps):
        c, s = cs(3*x)
        k = 3*s
        # Matrix [[1+k/D, 1/10], [10 k/D, 1]] has determinant one.
        # Difference of its two singular values is <= z/D.
        z = 1 + isqrt(k*k + (D//10 + 10*k)**2)
        num, den = (4*D+z)*z, 8*D*D
        w = abs(a) + r
        accel = (1+up(TE,400) + 1+up(3*TE*w,D)
                 + up(9*w*w,800*S) + noise)
        r += up(r*num, den) + 11*accel + noise
        if not noise:
            dg = 1 + up((9*w+3*TE)*(abs(a)+g),D)
            g += up(g*num,den) + 11*dg
        force = -1 if pair[0] <= i < pair[1] else 1
        v += force*(S//1000) + (-c)//400
        x += v
        b += k*a//D
        a += b
        w = abs(a)+r
        assert abs(v)+abs(b)+up(r,10) < 7*S//100
        assert -12*S//10 < x-w and x+w < 6*S//10
        yield x-w, x+w, v-abs(b)-up(r,10), a-g


def last(l,h,pair,T):
    return list(state(l,h,pair,T))[-1]


def root(lo,hi,pair,T,start=None,tight=False):
    a,b,v,m = last(lo if start is None else start,hi,pair,T)
    assert m>0 and v>0
    assert last(lo,lo,pair,T)[1] < S//2 < last(hi,hi,pair,T)[0]
    if tight:
        while hi-lo > 1:
            mid = (lo+hi)//2
            a,b,v,m = last(mid,mid,pair,T)
            if b < S//2:
                lo = mid
            else:
                assert a > S//2
                hi = mid
    return lo,hi


def nominal():
    doc = json.loads((DIR/'observation.json').read_text('utf8'))
    roots = json.loads((DIR/'roots.json').read_text('utf8'))
    assert [r[0] for r in roots] == list(range(103,82,-1))
    assert all(r[4]<t[3] for r,t in zip(roots,roots[1:]))
    assert roots[3][1:5] == [0,38,*doc['s100']]
    p,q = doc['p']
    s,t = doc['s100']
    low = -474922*B//10**6
    assert roots[2][4]<low<p<q<s<t<roots[4][3]
    pp = root(p,q,P[3],101,start=low,tight=True)
    ss = root(s,t,P[3],100,tight=True)
    rad = (ss[0]-pp[1], ss[1]-pp[0])
    cut = (ss[0]+pp[0], ss[1]+pp[1])
    for name, limits in [('p',pp),('s100',ss),('radius',rad),('cut',cut)]:
        print(name, *(Decimal(u)/(B if name in ('p','s100') else 2*B) for u in limits))
    d = 690*B//10**6
    assert 0 < s-q < t-p < 2*d
    d0 = t + 474*B//1000
    assert 400*B//10**6 < s+474*B//1000 < d0 < 458*B//10**6 < d
    assert -474*B//1000-d0 > q
    assert -473*B//1000+d0 < -472800*B//10**6+d
    assert -473*B//1000-d0 > -472800*B//10**6-d
    # Rational alternatives in the nominal, noisy-read-only model.
    for z,budget in [(-474232*B//10**6,689959*B//10**9),
                     (-47423199944*B//10**11,68996017*B//10**11)]:
        assert z-budget >= q and z+budget < s and 0 < budget < d
    # Bound the actual possible schedule indices at each true root strip.
    cuts = [a*B//10**6 for a in [-530000,-490000,0,-472800,-460000,-447000,-432000,-411000]]
    cuts[2] = (p+s)//2
    assert cuts[1]+d < p and t < cuts[3]-d
    assert all(a<b for a,b in zip(cuts,cuts[1:]))
    # The middle cut is exact. For index 2 exclude u >= s_true.
    # For index 3, [p_true,q] is covered by the p-root test above.
    boxes = [[L if j==0 else q if j==3 else cuts[j-1]-d,
              H if j==8 else t if j==2 else cuts[j]+d] for j in range(9)]
    assert boxes == doc['ranges']
    for T,a,b,u,v,*_ in roots:
        root(u,v,(a,b),T)
        active = [P[j] for j,(l,h) in enumerate(boxes) if l<=v and h>=u
                  and not (j==2 and T==100)]
        assert active == [(a,b)]
    # Reassemble all required rectangles independently of their record order.
    expected = {}
    for T in range(83,105):
        left = L if T==104 else roots[103-T][4]
        right = H if T==83 else roots[104-T][4]
        for j,(l,h) in enumerate(boxes):
            if j==2 and T<=100:
                continue
            u,v = max(left,l),min(right,h)
            if u<=v:
                expected[T,j] = (u,v)
    n = 0
    for T,j,cells in doc['checks']:
        assert expected.pop((T,j)) == (cells[0][0],cells[-1][1])
        assert all(r[1]==t[0] for r,t in zip(cells,cells[1:]))
        for l,h,mode in cells:
            a,b,v,m = last(l,h,P[j],T)
            assert v>=0
            if a<S//2:
                assert m>0 and last(l,l,P[j],T)[0]>=S//2
            n += 1
    assert not expected
    print("all roots and p passed, nominal pairs and cells",len(doc['checks']),n)


def robust():
    rows = json.loads((DIR/'robust.json').read_text('utf8'))
    assert rows[0][0]==L and rows[-1][1]==H
    assert all(x[1]==y[0] for x,y in zip(rows,rows[1:]))
    cuts = [k*B//1000 for k in (-530,-490,-474,-473,-460,-447,-432,-411)]
    pairs = list(zip([L]+cuts,cuts+[H]))
    # Also absorb 1e-7 of read/comparison roundoff beyond 0.0004.
    err = 4001*B//10**7
    print("total initial allowance",Decimal(err)/B)
    count = 0
    for l,h,(u,v) in rows:
        assert l<h and 83<=u<=v<=104 and v-u<=1
        active = 0
        for j,(left,right) in enumerate(pairs):
            a,b = max(l,left-err),min(h,right+err)
            if b<a:
                continue
            active += 1
            count += 1
            for i,(x0,x1,v0,_) in enumerate(state(a,b,P[j],v,S//10**10),1):
                if i<u:
                    assert x1<S//2,(l,h,j,i,'early')
                if x0>=S//2 and v0>=0:
                    assert i>=u
                    break
            else:
                raise AssertionError((l,h,j,v,'late'))
        assert active>=1
    avg = [sum(Fraction((h-l)*p[i],H-L) for l,h,p in rows) for i in range(2)]
    assert avg == [Fraction(12799945,131072),Fraction(12799977,131072)]
    print("robust leaves and subcases",len(rows),count)
    print("largest spread",max(v-u for l,h,(u,v) in rows))
    print("non-singleton leaves",sum(u<v for l,h,(u,v) in rows))
    print("fraction of ambiguous starts <=",avg[1]-avg[0])
    print("mean",*avg)


if __name__=='__main__':
    trig_check()
    nominal()
    robust()
