"""Certify the extrema of paired MountainCar savings and the exact band counts.

Run with Python 3.10+ and assertions, passing --bands for endpoint brackets.
The forward enclosures and guard implementation come from paired_cold.py.
The true-sign adjoint, deterministic corner evaluation, and cuts are new.
"""
import json
import sys
from decimal import Decimal, getcontext
from hashlib import sha256
from math import factorial
from pathlib import Path

import paired_cold as c

if not __debug__:
    raise RuntimeError("enable assertions")

ROOT = Path(__file__).resolve().parents[1]
S, O, ceil = c.S, c.O, c.ceil
T = 10**36
assert S == 10**24 and T % S == 0
assert factorial(31) > S and 5*(5*500+1)+1+4 <= 13000
assert 13000*4+2*400 <= 140*400 and 201**2 > 101*20**2
assert 4**61*T < factorial(61)
err, total = 0, 1
for j in range(1, 61):
    err = ceil(4*err, j) + 1
    total += err
assert total <= 2048 and 2048 + 400 <= 7*400


def check_guard(z):
    # c.replay checks no arrivals before 84 and all arrivals by 85.
    for u in (-1, 1):
        y = c.push(z, u)
        for j in range(34, 84):
            assert c.actions(y, j, c.ORIG) == {1}
            y = c.push(y, 1)
        l, h, v, _ = c.box(y)
        if u == -1:
            assert l >= S//2 and v > 0
        else:
            assert h < S//2


def sign(pair):
    a, b = pair
    assert a <= b and a*b > 0
    return 1 if a > 0 else -1


def directions(l, h, t, ids):
    """Return the forced action prefix and the signs of all update derivatives."""
    z, seq = c.start(l, h), []
    for j in range(t):
        us = set.union(*(c.actions(z, j, c.LAWS[i]) for i in ids))
        if len(us) > 1:
            assert ids == {0} and j == 33 and t == 84
            break
        u, = us
        x, v, a, b, r = z
        p = 3*c.trig(x)[1]
        e = 9*(abs(a)+r) + 39000
        seq.append((u, p-e, p+e))
        z = c.push(z, u)
    guard = len(seq) < t
    H, K = (S, S), (0, 0)
    if guard:
        check_guard(z)
        v, w = c.box(z)[2:]
        H = (-S, -S)
        K = (8220*c.F + 356*(v-O), 8220*c.F + 356*(w+O))
        assert K[0] > 0 and w+O < 0
    else:
        assert c.box(z)[2] > 0
    path = []
    # H,K enclose derivatives scaled by S. Each acceleration affects x and v.
    for u, lo, hi in reversed(seq):
        K = (H[0]+K[0], H[1]+K[1])
        path.append((u, sign(H), sign(K)))
        prod = [p*k for p in (lo, hi) for k in K]
        H = (H[0]+min(prod)//(400*S), H[1]+ceil(max(prod), 400*S))
    assert 187*S//1000 < H[0] <= H[1]
    return guard, path[::-1], H


def point(x, way, guard, path):
    """Enclose T*F at a fixed corner. way = +1 maximizes F, -1 minimizes."""
    v = rx = rv = 0
    for u, sx, sv in path:
        z, a, co = 3*x, T, T
        assert abs(z) <= 4*T
        for j in range(1, 61):
            a = a*z//(j*T)
            if j % 2 == 0:
                co += a if j % 4 == 0 else -a
        v += u*(T//1000) - co//400 + way*sv*(T//10**10)
        x += v + way*sx*(T//10**10)
        rv += ceil(3*rx, 400) + 7
        rx += rv
    if not guard:
        return x-T//2-rx, x-T//2+rx
    # F = Q(observed_v) + evaluation_error - observed_x.
    v += way*(T//10**7)
    x -= way*(T//10**7)
    f = (-849*(T//1000)-x+way*(T//10**6))*T + v*(8220*(T//1000)+178*v)
    r = rx*T+rv*(abs(8220*(T//1000)+356*v)+178*rv)
    return (f-r)//T, ceil(f+r, T)


def threshold(l, h, way, guard, path, H):
    """Enclose the absolute coordinate of the clipped cut for F < 0."""
    left = sign(point(l, way, guard, path))
    right = sign(point(h, way, guard, path))
    assert left <= right
    if left > 0:
        return l, l
    if right < 0:
        return h, h
    # The unique root is interior. Apply the mean value theorem repeatedly.
    a, b = l, h
    for _ in range(12):
        m = (a+b)//2
        val = point(m, way, guard, path)
        lower = min(m-ceil(f*S, d) for f in val for d in H)
        upper = max(m-f*S//d for f in val for d in H)
        a, b = max(a, lower), min(b, upper)
        assert a <= b
        if b-a <= 10**9:
            break
    assert l < a <= b < h and b-a <= 10**9
    return a, b


def sub(a, b):
    return a[0]-b[1], a[1]-b[0]


def add(a, b):
    return a[0]+b[0], a[1]+b[1]


def extend(parts, a, b):
    """Append [a,b), with each endpoint represented by a certified bracket."""
    if a == b and a[0] == a[1]:
        return
    assert a[1] < b[0]
    if parts:
        prev = parts[-1][1]
        if prev == a and a[0] == a[1]:
            parts[-1] = (parts[-1][0], b)
            return
        assert prev[1] < a[0]
    parts.append((a, b))


def length(parts):
    total = (0, 0)
    for a, b in parts:
        total = add(total, sub(b, a))
    return total


def show(label, pair, factor=5):
    assert pair[0] <= pair[1]
    print(label, *(Decimal(factor*x)/T for x in pair))


def audit(bands=False):
    script = ROOT/'records'/'paired.json'
    # Compare with the archived Windows digest regardless of checkout EOL.
    raw = script.read_bytes().replace(b'\r\n',b'\n').replace(b'\n',b'\r\n')
    assert sha256(raw).hexdigest() == '9ec72b38d75a8da3b9531bd55e89bd5dd89d515078e70eb9fcd29132d4c0329a'
    rows = json.loads(raw)
    assert len(rows) == 446
    forced, possible, flip, unequal, old = [], [], [], [], []
    low, high = [(0, 0)]*2, [(0, 0)]*2
    n = ng = 0
    end = -6*T//10
    for i, j, spec in rows:
        l, h = i*(T//10**18), j*(T//10**18)
        assert end == l < h
        end = h
        L, R = (l, l), (h, h)
        w = h-l
        a, b, e, tag = spec
        assert b == e
        p, q = i*(S//10**18), j*(S//10**18)
        c.replay(p, q, spec)
        for k, pair in enumerate((a, b)):
            base = (w*pair[0],)*2
            low[k], high[k] = add(low[k], base), add(high[k], base)
        if a[0] == a[1] and b[0] == b[1]:
            assert a[0]-b[0] in (0, 1)
            if a[0] > b[0]:
                extend(forced, L, R)
                extend(possible, L, R)
            continue

        n += 1
        ids = c.ALL if tag == 'all_identical' else ({0} if a[0]<a[1] else {1, 2})
        t = min(a[0], b[0])
        if ids == c.ALL:
            assert a == b == [t, t+1]
        elif ids == {0}:
            assert a == [t, t+1] and b == [t, t]
        else:
            assert a == [t+1, t+1] and b == [t, t+1]
        guard, path, H = directions(p, q, t, ids)
        ng += int(guard)
        rm, rp = (threshold(l, h, way, guard, path, H) for way in (-1, 1))
        # The late set is a prefix for a terminal check, a suffix for the guard.
        small, large = ((sub(R,rm), sub(R,rp)) if guard else (sub(rp,L), sub(rm,L)))
        for k in (0, 1):
            if k in ids:
                low[k], high[k] = add(low[k], small), add(high[k], large)
        if 0 in ids:
            extend(old, rp, rm)
        if 1 in ids:
            extend(unequal, rp, rm)
        if ids == c.ALL:
            extend(flip, rp, rm)
        elif guard or ids == {1, 2}:
            extend(forced, rm, R)
            extend(possible, rp, R)
        else:
            extend(forced, L, rp)
            extend(possible, L, rm)
    assert end == -4*T//10 and n == 79 and ng == 6
    assert rows[-1][2][0] == rows[-1][2][1] == [83, 83]
    # Equal time everywhere at the final endpoint, omitted from the half-open bands.
    getcontext().prec = 55
    for label, parts in (('shared_forced', forced), ('shared_possible', possible),
                         ('reversal', flip), ('edit_variation', unequal), ('old_variation', old)):
        print(label, 'bands', len(parts))
        if bands:
            for idx, (left, right) in enumerate(parts, 1):
                show(f'  {idx} left ', left, 1)
                show(f'  {idx} right', right, 1)
    lo, hi, mass = length(forced), length(possible), length(flip)
    results = [('shared_min', lo), ('shared_max', hi), ('separate_min', sub(lo,mass)),
               ('separate_max', add(hi,mass)), ('reversal', mass), ('unequal', length(unequal)),
               ('old_variation', length(old)), ('old_min', low[0]), ('old_max', high[0]),
               ('edit_min', low[1]), ('edit_max', high[1])]
    assert tuple(map(len, (forced, possible, flip, unequal, old))) == (3, 3, 19, 21, 23)
    lower_18 = (1033148424774260, 1057991129418197, 1009964130815413, 1081175423377044,
                23184293958847, 25562989817601, 45648302744030)
    for k, (label, pair) in enumerate(results):
        if k < len(lower_18):
            assert lower_18[k]*T < 5*pair[0]*10**18 <= 5*pair[1]*10**18 < (lower_18[k]+1)*T
        show(label, pair)
    # Cross-check against direct sums of minimum and maximum hitting times.
    for x, y in ((sub(low[0],high[1]), sub(lo,mass)),
                 (sub(high[0],low[1]), add(hi,mass)),
                 (sub(high[0],low[0]), length(old)),
                 (sub(high[1],low[1]), length(unequal))):
        assert max(x[0], y[0]) <= min(x[1], y[1])


if __name__ == '__main__':
    audit('--bands' in sys.argv[1:])
