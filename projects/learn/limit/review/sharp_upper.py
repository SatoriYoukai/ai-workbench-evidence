"""Independent upper bound for the nominal real-arithmetic model, Python 3.10+.

Reads only the root brackets and clock indices in ../records/roots.json.
No simulator, numerical library, or code from either verifier is imported.
Use python -IBS -X utf8 sharp_upper.py.  All inequalities use integers.
"""
from json import loads
from math import factorial
from pathlib import Path

S = 10**30
M = S // 1000
Q = 400*S
G = 500*M
TRIG = 1024
I0, I1 = -600*M, -400*M
CUTS = (I0,) + tuple(-k*M for k in (530,490,474,473,460,447,432,411)) + (I1,)
MENU = ((17,55), (15,53), (13,51), (0,38), (0,37),
        (0,36), (0,35), (0,34), (0,33))


def ceildiv(x, h):
    return -((-x)//h)


def cs(z):
    # Reduce the angle to z/(4S), approximate to degree 36, double twice.
    assert abs(z) <= 4*S
    q = z//4
    c = t = S
    s = 0
    for i in range(1,37):
        t = t*q//(i*S)
        u = -t if i & 2 else t
        if i & 1:
            s += u
        else:
            c += u
    for _ in range(2):
        c, s = (c*c-s*s)//S, (2*c*s)//S
    return c, s


def follow(lo, hi, clock, horizon, deriv=False):
    # delta = x0 - X0/S in physical units. Encode the scaled solution
    # X + A*delta +/- rx, V + B*delta +/- rv. Also bound the scaled
    # derivative by A +/- dx and B +/- dv independently of rx and rv.
    assert I0 <= lo <= hi <= I1
    left, right = clock
    X, V, A, B = (lo+hi)//2, 0, S, 0
    radius = hi-X
    rx = rv = dx = dv = 0
    safe = S
    for i in range(horizon):
        c, s = cs(3*X)
        u = -M if left <= i < right else M
        w = ceildiv(abs(A)*radius,S)
        if deriv:
            dv += ceildiv(3*dx,400) + ceildiv((9*(w+rx)+3*TRIG)*abs(A),Q) + 1
            dx += dv
        rv += (ceildiv(3*rx,400) + ceildiv(3*TRIG*w,Q)
               + ceildiv(9*w*w,800*S) + 5)
        rx += rv
        V += u - c//400
        X += V
        B += (3*s*A)//Q
        A += B
        xpad = ceildiv(abs(A)*radius,S) + rx
        vpad = ceildiv(abs(B)*radius,S) + rv
        safe = min(safe, 70*M-abs(V)-vpad, X-xpad+1200*M, 600*M-X-xpad)
        if safe <= 0:
            return None
    return X-xpad, X+xpad, V-vpad, A-dx if deriv else None, safe


def overlaps(lo, hi):
    for j, clock in enumerate(MENU):
        l, h = max(lo,CUTS[j]), min(hi,CUTS[j+1])
        if l <= h:
            yield l, h, clock


def plateau(lo, hi, horizon):
    # Closed overlaps prove both choices at a cut. The selector takes the right.
    stack = list(overlaps(lo,hi))
    cells = []
    while stack:
        l, h, clock = stack.pop()
        y = follow(l,h,clock,horizon)
        if y and y[0] >= G and y[2] >= 0:
            cells.append((l,h,clock,y[0]-G,y[2],y[4]))
        else:
            m = (l+h)//2
            assert l < m < h and h-l > S//10**23, (horizon,l,h,clock,y)
            stack.extend(((l,m,clock),(m,h,clock)))
    cells.sort()
    assert cells[0][0] == lo and cells[-1][1] == hi
    assert all(j[1] == k[0] for j,k in zip(cells,cells[1:]))
    return len(cells), *(min(c[j] for c in cells) for j in (3,4,5))


def main():
    if not __debug__:
        raise RuntimeError('enable assertions')
    assert S < factorial(37)
    # q/S differs by below 1/S from z/(4S); each Taylor term has
    # error <2, then allow 1 unit for the remainder and 1 for the angle.
    error = 2*18+2
    for _ in range(2):
        error = 4*error + ceildiv(2*error**2,S) + 1
    assert error <= TRIG and TRIG+2*400 <= 5*400
    assert len(MENU)+1 == len(CUTS) and all(l < h for l,h in zip(CUTS,CUTS[1:]))
    roots = loads((Path(__file__).resolve().parents[1]/'records'/'roots.json').read_text('utf8'))
    assert [r[0] for r in roots] == list(range(103,82,-1))
    seen = set()
    end = I0
    stats = []
    print('plateau: T leaves min(X-G) min(V) min(clip margin) in units of 1e-30')
    print('root: T min(dX/dx0) left deficit right surplus in units of 1e-30')
    for t, a, b, xl, xh, *_ in roots:
        assert all(type(z) is int for z in (t,a,b,xl,xh))
        l, h = xl*(S//10**18), xh*(S//10**18)
        assert end < l < h < I1
        assert list(overlaps(l,h)) == [(l,h,(a,b))]
        seen.add((a,b))
        d = follow(l,h,(a,b),t,True)
        dl = follow(l,l,(a,b),t)
        dr = follow(h,h,(a,b),t)
        assert d and dl and dr and d[3] > 0 and d[2] > 0 and dl[1] < G < dr[0]
        print('root',t,d[3],G-dl[1],dr[0]-G,flush=True)
        stats.append(plateau(end,h,t+1))
        print('plateau',t+1,*stats[-1],flush=True)
        end = h
    stats.append(plateau(end,I1,83))
    print('plateau',83,*stats[-1])
    assert seen == set(MENU) and len(seen) == len(MENU)
    # The first 83 actions already separate all required clock prefixes.
    assert len({tuple(a <= k < b for k in range(83)) for a,b in seen}) == len(MENU)
    print('OK roots',len(roots),'plateaux',len(stats),'leaves',sum(x[0] for x in stats),
          'clocks',len(MENU))


if __name__ == '__main__':
    main()
