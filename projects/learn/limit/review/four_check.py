"""Independent interval replay of the four-coefficient edit, standard library only.

Run python -IBS -X utf8 four_check.py with or without --alternate.
The only external file input is the table
of root brackets and schedules. The all-controls bound and unique free
maximizer at a root are premises, not conclusions of this replay.
"""
from pathlib import Path
from math import factorial
from json import loads
import sys

S = 10**24
F = S // 1000
GOAL = S // 2
READ, PAD = S // 10**7, S // 10**6
SPEED = 22*F
BEFORE = ((-474*F, 6490*F, -133), (-849*F, 8220*F, 178))
OPTIONS = ((-847*F, 8220*F, 150), (-846*F, 8700*F, 178))
AFTER = ((-474*F, 8000*F, -250), OPTIONS[int('--alternate' in sys.argv[1:])])
TRIG = 2048


def up(a, b):
    return -(-a // b)


def geometry(z):
    # Maclaurin through degree 26 at one eighth of the argument.
    assert abs(z) <= 4*S
    t = c = S
    s = 0
    q = z // 8
    for i in range(1, 27):
        t = t*q // (i*S)
        d = t if i % 4 < 2 else -t
        if i % 2:
            s += d
        else:
            c += d
    for _ in range(3):
        c, s = (c*c-s*s)//S, (2*c*s)//S
    return c, s


def trig_bound():
    assert S < factorial(27)
    # |q|/S <= 1/2, term error < 2. Allow 1 each for argument and tail.
    e = 2*13 + 2
    for _ in range(3):
        e = 4*e + up(2*e*e, S) + 1
    assert e <= TRIG and up(TRIG, 400) + 2 <= 8


def start(l, h):
    # Scaled x = X + A*t +/- rx, scaled v = V + B*t +/- rv, |t| <= 1.
    m = (l + h)//2
    return m, 0, h-m, 0, 0, 0


def bounds(z):
    X, V, A, B, rx, rv = z
    return X-abs(A)-rx, X+abs(A)+rx, V-abs(B)-rv, V+abs(B)+rv


def step(z, sign):
    X, V, A, B, rx, rv = z
    c, s = geometry(3*X)
    # First remove the residual by Lipschitz continuity, then Taylor expand
    # only along A*t. The two remainder bounds are separate by coordinate.
    rv += (up(3*rx, 400) + up(9*A*A, 800*S) +
           up(3*TRIG*abs(A), 400*S) + 8)
    rx += rv
    V += sign*F - c//400
    X += V
    B += 3*s*A//(400*S)
    A += B
    state = X, V, A, B, rx, rv
    l, h, v, w = bounds(state)
    if l <= -1200*F or h >= 600*F or v <= -70*F or w >= 70*F:
        return None
    return state


def quadratic(poly, v, w):
    # Scaled b + m*v/S + n*v^2/S. Include the vertex if it lies inside.
    b, m, n = poly
    u, t = v*(m+n*v), w*(m+n*w)
    low = b + min(u, t)//S
    high = b + up(max(u, t), S)
    if (m+2*n*v)*(m+2*n*w) <= 0:
        low = min(low, b + (-m*m)//(4*n*S))
        high = max(high, b + up(-m*m, 4*n*S))
    return low, high


def actions(z, tick):
    l, h, v, w = bounds(z)
    l -= READ
    h += READ
    if tick:
        v -= READ
        w += READ
    # Even permit different sensor readings in the tests and the curves.
    left = right = False
    if w >= 0:
        a, b = quadratic(AFTER[0], v, w)
        left = l < 0 and v < SPEED and h >= a-PAD
        right = h >= 0 or w >= SPEED or l < b+PAD
    if v < 0:
        a, b = quadratic(AFTER[1], v, w)
        left |= h > a-PAD
        right |= l <= b+PAD
    assert left or right
    return (-1, 1) if left and right else ((-1,) if left else (1,))


def by_deadline(l, h, T):
    frontier = [start(l, h)]
    for tick in range(T):
        new = []
        for z in frontier:
            for sign in actions(z, tick):
                y = step(z, sign)
                if y is None:
                    return False
                xmin, _, vmin, _ = bounds(y)
                if xmin < GOAL or vmin < 0:
                    new.append(y)
        if not new:
            return True
        if len(new) > 32:
            return False
        frontier = new
    return False


def cover(l, h, T):
    # Use H_T directly, without assuming a schedule beyond its bracket.
    pending = [(l, h)]
    seen = l
    count = 0
    while pending:
        a, b = pending.pop()
        if by_deadline(a, b, T):
            assert a == seen and a < b
            seen = b
            count += 1
            continue
        m = (a+b)//2
        assert a < m < b, (T, a, b)
        pending.extend(((m, b), (a, m)))
    assert seen == h
    print('deadline', T, 'boxes', count, flush=True)
    return count


def root(l, h, T, a, b):
    z, left, right = start(l,h), start(l,l), start(h,h)
    # Check positive terminal derivative by a separate variational bound.
    J, K, ex, ev = S, 0, 0, 0
    for i in range(T):
        sign = -1 if a <= i < b else 1
        assert actions(z, i) == (sign,), (T, i, z, actions(z,i))
        X, _, A, _, rx, _ = z
        s = geometry(3*X)[1]
        ev += (up(3*ex,400) + 1 +
               up((3*TRIG+9*(abs(A)+rx))*abs(J),400*S))
        ex += ev
        K += 3*s*J//(400*S)
        J += K
        z, left, right = (step(p, sign) for p in (z, left, right))
        assert z and left and right
    assert J > ex and bounds(z)[2] > 0
    assert bounds(left)[1] < GOAL < bounds(right)[0]


def witness(rows, T, j, sign, extension):
    l, h, a, b = rows[T]
    assert sign == (-1 if a <= j < b else 1)
    z = start(l,h+extension)
    for i in range(j):
        z = step(z, -1 if a <= i < b else 1)
        assert z and bounds(z)[1] < GOAL
    x, X, v, V = bounds(z)
    if T in (101, 103):
        assert X < 0 and 0 < v <= V < SPEED
        low, high = quadratic(BEFORE[0], v, V)
    else:
        assert V < 0
        low, high = quadratic(BEFORE[1], v, V)
    result = min(abs(v),abs(V)), max(abs(v),abs(V)), x-high, X-low
    print('witness', T, j, sign, 'extension', extension,
          'speed and old residual in units of 1e-24', *result)
    return result


def main():
    if not __debug__:
        raise RuntimeError('assertions required')
    assert sys.argv[1:] in ([], ['--alternate'])
    print('polynomials in units of (1e-24, 1e-24, 1)', AFTER)
    trig_bound()
    for p, q in zip(BEFORE, AFTER):
        assert sum(x != y for x, y in zip(p, q)) == 2
    data = loads((Path(__file__).resolve().parents[1]/'records'/'roots.json').read_text('utf8'))
    assert [row[0] for row in data] == list(range(103,82,-1))
    rows = {}
    end, count = -600*F, 0
    for T, a, b, lo, hi, *_ in data:
        assert all(type(t) is int for t in (T, a, b, lo, hi))
        l, h = lo*(S//10**18), hi*(S//10**18)
        assert end < l < h < -400*F and 0 <= a < b < T
        rows[T] = l, h, a, b
        root(l, h, T, a, b)
        count += cover(end, h, T+1)
        end = h
    count += cover(end, -400*F, 83)
    for extra in (0, S//10**5):
        for t, i, u, j in ((101,12,103,17), (99,37,84,33)):
            A = witness(rows, t, i, +1, extra)
            B = witness(rows, u, j, -1, extra)
            assert 0 < A[0] <= A[1] < B[0] and A[2] > max(0, B[3])
    print('OK', count, 'boxes,', len(rows), 'root brackets, both obstruction pairs')


if __name__ == '__main__':
    main()
