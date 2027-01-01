"""Rebuild the integer coordinates and strict lower Gram triangle. Standard library only."""
from bisect import bisect_right
import csv
from decimal import Decimal as D, localcontext
import json
from math import isqrt
from pathlib import Path
import random
import sys

HERE = Path(__file__).resolve().parent
N, DIM, M = 52, 24, 10**48


def dot(x, y):
    return sum(a*b for a, b in zip(x, y, strict=True))


def unit(v):
    length = dot(v, v).sqrt()
    return [z/length for z in v]


def project(v, basis):
    # Two sweeps to remove residual components from cancellation.
    for _ in range(2):
        for u in basis:
            a = dot(u, v)
            v = [x - a*y for x, y in zip(v, u)]
    return v


def rotate(points):
    eye = [[D(int(i == j)) for j in range(DIM)] for i in range(DIM)]
    axes, zeros, cursor = [], [[] for _ in points], 0
    for j in range(DIM):
        constraints = axes.copy()
        for _ in range(22-j if j < 13 else 0):
            i = cursor % N
            cursor += 1
            zeros[i].append(j)
            v = project(points[i], constraints)
            if dot(v, v) > D('1e-130'):
                constraints.append(unit(v))
        candidates = [project(v, constraints) for v in eye]
        v = max(candidates, key=lambda w: dot(w, w))
        if dot(v, v) < D('0.01'):
            raise ArithmeticError("lost null direction")
        axes.append(unit(v))
    for row, holes in zip(points, zeros):
        coords = [dot(row, u) for u in axes]
        if (len(holes) != 4 or max(abs(coords[j]) for j in holes) > D("1e-55")
                or abs(dot(coords, coords)-1) > D("1e-100")):
            raise ArithmeticError("inaccurate orthogonalization")
        yield coords, holes


def partial_sums(deltas):
    sums = [(0, 0)]
    for k, change in enumerate(deltas):
        sums += [(s+change, mask | (1 << k)) for s, mask in sums]
    return sums


def round_inward(v):
    # Truncation is feasible. Look among all choices of the adjacent integers
    # for one with minimum remaining deficit without exceeding the target norm.
    p = [int(M*t) for t in v]
    step = [1 if t >= 0 else -1 for t in v]
    budget = M*M - dot(p, p)
    if budget < 0:
        raise ArithmeticError("increase precision")
    increments = [2*abs(a)+1 for a in p]
    mid = len(p)//2
    left = partial_sums(increments[:mid])
    right = sorted(partial_sums(increments[mid:]))
    best = (0, 0)
    for a, low in left:
        k = bisect_right(right, (budget-a, 1 << len(p))) - 1
        if k >= 0:
            b, high = right[k]
            best = max(best, (a+b, low | (high << mid)))
    return [a+step[i]*((best[1] >> i) & 1) for i, a in enumerate(p)]


def four_squares(value):
    if not value:
        return [0]*4
    n, scale = value, 1
    while n % 4 == 0:
        n //= 4
        scale *= 2
    # Leave a positive 1 mod 4 remainder and try Cornacchia's algorithm.
    # No primality assumption enters the test for success.
    rng = random.Random(n)
    pa, pb = int(n % 4 == 3), int(n % 4 != 1)
    limit = isqrt(n//2)//2
    for _ in range(20000):
        a = 2*rng.randrange(limit+1) + pa
        b = 2*rng.randrange(limit+1) + pb
        r = n-a*a-b*b
        if r == 1:
            return [a*scale, b*scale, scale, 0]
        if r <= 0 or r % 3 == 0:
            continue
        for base in (2, 3, 5, 7, 11):
            z = pow(base, (r-1)//4, r)
            if (z*z+1) % r:
                continue
            x, y = r, z
            while y*y > r:
                x, y = y, x % y
            t = isqrt(r-y*y)
            if t*t+y*y == r:
                return [w*scale for w in (a, b, y, t)]
    raise ArithmeticError("four-square search budget exhausted")


def make_row(v, holes):
    active = [i for i in range(DIM) if i not in holes]
    rounded = round_inward([v[i] for i in active])
    reserve = four_squares(M*M-dot(rounded, rounded))
    row = [0]*DIM
    for i, a in zip(active+holes, rounded+reserve, strict=True):
        row[i] = a
    if dot(row, row) != M*M:
        raise ArithmeticError("invalid row")
    return row


def build(path):
    raw = path.read_text(encoding="ascii")
    source = list(csv.reader(raw.splitlines())) if path.suffix == '.txt' else json.loads(raw)
    if len(source) != N or any(len(r) != DIM for r in source):
        raise ValueError("wrong source dimensions")
    with localcontext() as ctx:
        ctx.prec = 125
        points = [unit(list(map(D, row))) for row in source]
        rows = [make_row(v, holes) for v, holes in rotate(points)]
    lower = [[dot(v, w) for w in rows[:i]] for i, v in enumerate(rows)]
    return rows, {"denominator": M*M, "gram_lower": lower}


if __name__ == '__main__':
    if len(sys.argv) not in (2, 3):
        raise SystemExit("usage: python build.py OUTPUT_DIRECTORY [SOURCE]")
    out = Path(sys.argv[1])
    src = Path(sys.argv[2]) if len(sys.argv) == 3 else HERE/'exact_vectors.json'
    rows, gram = build(src)
    out.mkdir(parents=True, exist_ok=True)
    for name, obj in [('vectors.json', rows), ('witness.json', gram)]:
        (out/name).write_bytes((json.dumps(obj, separators=(',', ':'))+'\n').encode('ascii'))
    print("max = 0."+str(max(map(max, gram['gram_lower'][1:]))).zfill(96))
