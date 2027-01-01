"""Audit records/paired.json without importing any project implementation.

Run from limit with python -BS -X utf8 review/paired_cold.py
The optional argument witness skips the global replay.
"""
import json
import sys
from fractions import Fraction
from math import factorial, isqrt
from pathlib import Path

if not __debug__:
    raise RuntimeError("assertions must be enabled")

S = 10**24
F, E, O, G = S // 1000, S // 10**10, S // 10**7, S // 10**6
HALF = S // 2
ORIG = ((-474, 6490, -133), (-849, 8220, 178))
EDIT = ((-474, 8000, -250), (-847, 8220, 150))
ALT = (EDIT[0], (-846, 8700, 178))
LAWS = (ORIG, EDIT, ALT)
ALL = frozenset(range(3))


def ceil(a, b):
    return -((-a) // b)


def trig(x):
    # Taylor at one quarter of the angle, followed by two doublings.
    z = (3 * x) // 4
    assert abs(z) <= S
    t, c, s = S, S, 0
    for j in range(1, 31):
        t = (t * z) // (j * S)
        if j % 2:
            s += t if j % 4 == 1 else -t
        else:
            c += t if j % 4 == 0 else -t
    for _ in range(2):
        c, s = (2 * c * c) // S - S, (2 * s * c) // S
    return c, s


def start(l, h):
    mid = (l + h) // 2
    return mid, 0, h - mid, 0, 0


def box(z):
    x, v, a, b, r = z
    wx, wv = abs(a) + r, abs(b) + ceil(r, 10)
    return x - wx, x + wx, v - wv, v + wv


def push(z, u, noise=E, kick=0):
    x, v, a, b, r = z
    c, s = trig(x)
    p, q = 3 * s, 400 * S
    # For the (x,10v) metric, compute the larger singular value directly.
    disc = p*p + (q // 10 + 10*p)**2
    num = isqrt(disc) + isqrt(4*q*q + disc) + 2
    w = abs(a) + r
    assert w <= S
    local = ceil(9*w*w, 800*S) + 140 + noise
    r = ceil(num*r, 2*q) + ceil(201*local, 20) + noise
    b = b + (p*a) // q
    v = v + u*F - c // 400
    nxt = x + v + kick, v, a + b, b, r
    l, h, m, n = box(nxt)
    assert -1200*F < l <= h < 600*F and -70*F < m <= n < 70*F
    return nxt


def quad(curve, v, w):
    # Exact extrema at endpoints and (if inside) the vertex.
    base, linear, n = curve
    m = linear * F
    b = base * F
    a, d = sorted((v*(m+n*v), w*(m+n*w)))
    lo, hi = a // S, ceil(d, S)
    if min(2*n*v, 2*n*w) <= -m <= max(2*n*v, 2*n*w):
        if n > 0:
            lo = (-m*m) // (4*n*S)
        else:
            hi = ceil(m*m, -4*n*S)
    return b + lo - G, b + hi + G


def actions(z, j, law):
    x, y, v, w = box(z)
    x, y = x - O, y + O
    if j:
        v, w = v - O, w + O
    left = right = False
    if v < 0:
        low, high = quad(law[1], v, min(0, w))
        left = y > low
        right = x <= high
    if w >= 0:
        right |= y >= 0 or w >= 22*F
        if x < 0 and v < 22*F:
            low, high = quad(law[0], max(0, v), min(22*F, w))
            left |= y >= low
            right |= x < high
    assert left or right
    return ({-1} if left else set()) | ({1} if right else set())


def witness():
    # A nonzero-width interval. All guard errors remain allowed independently.
    c, d = -473542039254 * (S // 10**12), S // 10**12
    z = start(c-d, c+d)
    for j in range(100):
        u = -1 if j < 38 else 1
        for law in LAWS:
            assert actions(z, j, law) == {u}
        z = push(z, u, noise=0)
        if j < 99:
            assert box(z)[1] < HALF
    x, y, v, _ = box(z)
    assert v > 0 and y - E < HALF <= x + E
    assert -1181*(S//10**14) <= x-HALF <= y-HALF <= 7866*(S//10**15)
    assert v > 138*S//10000
    print("nominal x100 minus 0.5 (units 1e-24)", x - HALF, y - HALF)
    print("v100 lower", v)
    minus = (z[0] - E, *z[1:])
    for law in LAWS:
        assert actions(minus, 100, law) == {1}
    x101, _, v101, _ = box(push(minus, 1, noise=0))
    assert x101 >= HALF and v101 > 0
    assert x101 > 5147*S//10000 and v101 > 147*S//10000
    print("x101 lower, v101 lower after negative kick", x101, v101)


def replay(l, h, spec):
    a, b, c, tag = spec
    needs = {"all_identical": ALL, "edits_identical": {1, 2}, "tied": set()}[tag]
    pending = [(start(l, h), ALL)]
    for j in range(104):
        new = []
        for z, live in pending:
            allowed = {i: actions(z, j, LAWS[i]) for i in live}
            if live & needs:
                assert live >= needs
                assert len(set.union(*(allowed[i] for i in needs))) == 1
            for u in (-1, 1):
                members = {i for i in live if u in allowed[i]}
                if not members:
                    continue
                # One enclosure for a shared action prefix contains all
                # independent transition histories for this prefix as well.
                q = push(z, u)
                x, y, v, _ = box(q)
                for i in members:
                    lo, hi = spec[i]
                    if j+1 < lo:
                        assert y < HALF
                    if j+1 >= hi:
                        assert x >= HALF and v >= 0
                if x < HALF or v < 0:
                    new.append((q, members))
        pending = new
        if not pending:
            break
    assert not pending
    assert all(83 <= lo <= hi <= 104 and hi-lo <= 1 for lo, hi in (a, b, c))
    if not needs:
        assert b[0] == b[1] == c[0] == c[1]
    if needs != ALL:
        assert a[0] >= max(b[1], c[1])
    assert max(hi for lo, hi in (a, b, c)) - min(lo for lo, hi in (a, b, c)) <= 1


def adjoint(steps, hx=1, hv=0, a=0, rem=0):
    # h_x/d and h_v/d are the adjoint coordinates at a given tick.
    # a/d is the exact support radius due to independently bounded errors
    # in the linearized displacement. rem/d covers all remainders.
    q, d = 400*S, 1
    for p, local in reversed(steps):
        k = hx + hv
        a = q*(a + E*(abs(hx)+abs(k)))
        rem = q*(rem + local*abs(k))
        hx, hv, d = q*hx + p*k, q*k, q*d
    return hx, d, a, rem


def guard_strip(l, h, z, steps):
    """At tick 33 the original guard controls the 84 vs 85 outcome."""
    assert len(steps) == 33
    assert box(z)[3] + O < 0
    for u in (-1, 1):
        run = push(z, u)
        for j in range(34, 84):
            assert box(run)[1] < HALF
            assert actions(run, j, ORIG) == {1}
            run = push(run, 1)
        if u == -1:
            assert box(run)[0] >= HALF and box(run)[2] >= 0
        else:
            assert box(run)[1] < HALF
    # G*S^2, G = observed_x - Q(observed_v) - guard_error.
    x, v, _, b, r = z
    base, m, n = ORIG[1]
    f = S*(x-base*F) - v*(m*F+n*v)
    g = -m*F - 2*n*v
    a0 = O*(S+abs(g)) + G*S
    rem0 = abs(n)*(abs(b)+ceil(r, 10)+O)**2
    hx, d, a, rem = adjoint(steps, S, g, a0, rem0)
    assert hx < 0
    width = a+rem
    mid = (l+h)//2
    # Left thrust iff G > 0. A single endpoint has zero length.
    def clip(z):
        return min(h, max(l, mid+z)) - l
    minimum = clip((d*f-width)//(-hx))
    maximum = clip(ceil(d*f+width, -hx))
    inner = max(0, clip((d*f+a-rem)//(-hx)) - clip(ceil(d*f-a+rem, -hx)))
    assert 0 <= minimum <= maximum <= h-l
    assert 0 <= inner <= maximum - minimum
    return inner, maximum-minimum, minimum, maximum, True


def terminal_strip(l, h, t, agents):
    """Enclose the set where independent errors can change the time t vs t+1.
    Also bound how much length is assigned to t for any error selection.
    """
    z = start(l, h)
    mid = z[0]
    steps = []
    for j in range(t):
        us = set.union(*(actions(z, j, LAWS[i]) for i in agents))
        if len(us) != 1:
            assert agents == {0} and t == 84 and j == 33
            return guard_strip(l, h, z, steps)
        x, _, a, _, r = z
        p = 3*trig(x)[1]
        local = ceil(9*(abs(a)+r)**2, 800*S) + 140
        steps.append((p, local))
        z = push(z, us.pop())
    assert box(z)[2] > 0

    hx, d, a, rem = adjoint(steps)
    assert hx > 0
    root = (HALF-z[0])*d + hx*mid

    def clamp(x):
        return min(h, max(l, x))

    width = a + rem
    slow = clamp((root-width)//hx)
    fast = clamp(ceil(root+width, hx))
    outer = fast - slow
    inner = max(0, clamp((root+a-rem)//hx) - clamp(ceil(root-a+rem, hx)))
    assert 0 <= inner <= outer <= h-l
    return inner, outer, h-fast, h-slow, False


def audit():
    rows = json.loads((Path(__file__).resolve().parents[1]/"records"/"paired.json").read_text("utf8"))
    scale = 10**6
    end = -600*F
    stats = {}
    mean = [[0, 0] for _ in LAWS]
    gain = [0, 0]
    refined = [[0, 0] for _ in LAWS]
    coupled = [0, 0]
    reversal = [0, 0]
    unequal = [0, 0]
    guard_rows = 0
    loss = 0
    for l, h, spec in rows:
        l *= scale
        h *= scale
        assert l == end and l < h
        end = h
        replay(l, h, spec)
        a, b, c, tag = spec
        assert b == c
        label = (tag, a[1]-a[0], b[1]-b[0], a[0]-b[0])
        count, mass = stats.get(label, (0, 0))
        stats[label] = (count+1, mass+h-l)
        result = [[(h-l)*p[1]]*2 for p in (a, b, c)]
        if b[0] < b[1]:
            agents = ALL if tag == "all_identical" else {1, 2}
            strip = terminal_strip(l, h, b[0], agents)
            assert strip is not None
            if agents != ALL:
                loss += strip[1]-strip[0]
            for j in (0, 1):
                unequal[j] += strip[j]
                if agents == ALL:
                    reversal[j] += strip[j]
                for i in agents:
                    result[i][j] -= strip[3-j]
        elif a[0] < a[1]:
            strip = terminal_strip(l, h, a[0], {0})
            guard_rows += int(strip[4])
            loss += strip[1]-strip[0]
            for j in (0, 1):
                result[0][j] -= strip[3-j]
        for j in (0, 1):
            for i in ALL:
                mean[i][j] += (h-l)*spec[i][j]
                refined[i][j] += result[i][j]
            if tag != "all_identical":
                gain[j] += (h-l)*(a[j]-b[1-j])
                coupled[j] += result[0][j] - result[1][1-j]
    assert end == -400*F
    assert len(rows) == 446 and guard_rows == 6
    assert {label: n for label, (n, _) in stats.items()} == {
        ("tied", 0, 0, 0): 345, ("tied", 0, 0, 1): 22,
        ("tied", 1, 0, 0): 15, ("edits_identical", 0, 1, 1): 5,
        ("all_identical", 1, 1, 0): 59,
    }

    def report(label, *vals):
        qs = [Fraction(v, 200*F) for v in vals]
        print(label, *qs, [float(q) for q in qs])

    def within(vals, lo, hi):
        assert Fraction(lo) <= Fraction(vals[0], 200*F) <= Fraction(vals[1], 200*F) <= Fraction(hi)

    for label, (n, weight) in stats.items():
        report((label, n), weight)
    for i in ALL:
        report(("mean", i), *mean[i])
    report("coupled improvement", *gain)
    report("uncoupled mean improvement", mean[0][0] - mean[1][1], mean[0][1] - mean[1][0])
    print("old ambiguous rows checked at decision 33", guard_rows)
    for i in ALL:
        report(("refined mean", i), *refined[i])
    report("refined coupled improvement", *coupled)
    uncoupled = [refined[0][0]-refined[1][1], refined[0][1]-refined[1][0]]
    report("refined uncoupled mean improvement", *uncoupled)
    report("mass admitting a reversal", *reversal)
    report("mass admitting unequal edit times", *unequal)
    assert uncoupled == [coupled[0]-reversal[1], coupled[1]+reversal[1]]
    within(reversal, "0.00002318367", "0.00002318491")
    within(unequal, "0.00002556232", "0.00002556366")
    within(refined[0], "97.65697855", "97.65702421")
    assert refined[1] == refined[2]
    within(refined[1], "97.65594303", "97.65596860")
    for label, bounds, gap in (("coupled", coupled, loss),
                               ("uncoupled", uncoupled, loss+reversal[1]-reversal[0])):
        report(label+" inf", bounds[0], bounds[0]+gap)
        report(label+" sup", bounds[1]-gap, bounds[1])
        if label == "coupled":
            within([bounds[0], bounds[0]+gap], "0.00103314833", "0.00103314865")
            within([bounds[1]-gap, bounds[1]], "0.00105799088", "0.00105799120")
        else:
            within([bounds[0], bounds[0]+gap], "0.00100996343", "0.00100996498")
            within([bounds[1]-gap, bounds[1]], "0.00108117456", "0.00108117610")


if __name__ == "__main__":
    assert factorial(31) > S
    assert 5*(5*500+1)+1+4 <= 13000
    assert 13000*4 // 400 + 2 <= 140
    assert 201**2 > 101*20**2
    witness()
    if sys.argv[1:] != ["witness"]:
        audit()
