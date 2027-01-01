"""Integer/rational checks independent of build.py and of the competition verifier."""
import csv
from fractions import Fraction as F
from hashlib import sha256
from itertools import combinations
import json
from math import isqrt
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent / 'Rigidity'
SOURCE = HERE.parent / 'Sphere52' / 'cohn-24-52-coordinates.txt'


def require(ok, label):
    if not ok:
        raise ValueError(label)


def read_pinned(file, digest):
    raw = file.read_bytes()
    require(sha256(raw).hexdigest() == digest, f"unexpected {file.name}")
    return raw.decode('ascii')


def unique(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), 'duplicate key')
    return obj


def rank24(rows):
    # Full column rank modulo 1009 implies full real column rank.
    a = [row.copy() for row in rows]
    for j in range(24):
        k = next((i for i in range(j, 52) if a[i][j] % 1009), None)
        require(k is not None, 'rank test')
        a[k], a[j] = a[j], a[k]
        inv = pow(a[j][j], -1, 1009)
        for i in range(j+1, 52):
            mul = a[i][j]*inv
            a[i] = [(x-mul*y) % 1009 for x, y in zip(a[i], a[j])]


def check_gram(folder):
    raw = (folder / 'witness.json').read_bytes()
    require(len(raw) <= 1_500_000, 'size')
    gram = json.loads(raw, object_pairs_hook=unique)
    require(set(gram) == {'denominator', 'gram_lower'}, 'schema')
    d, g = gram['denominator'], gram['gram_lower']
    require(type(d) is int and d == 10**96 <= 10**100, 'denominator')
    y = json.loads((folder / 'vectors.json').read_bytes())
    for matrix, size in [(g, lambda i: i), (y, lambda i: 24)]:
        require(isinstance(matrix, list) and len(matrix) == 52, 'matrix')
        for i, row in enumerate(matrix):
            require(isinstance(row, list) and len(row) == size(i), 'shape')
            require(all(type(t) is int for t in row), 'noninteger entry')
    for i in range(52):
        for j in range(i+1):
            v = sum(y[i][k]*y[j][k] for k in range(24))
            require(v == (d if i == j else g[i][j]), f'Gram mismatch {i},{j}')
            require(i == j or -d <= v < d, 'invalid cosine or duplicate')
    rank24(y)
    return {(j, i): F(v, d) for i, row in enumerate(g) for j, v in enumerate(row)}


def source_data():
    text = read_pinned(SOURCE, '4926bdd91aecf89357d93984fb9394a37f4d4362d3287d427869ab4c1fd7a1c0')
    x = [list(map(F, row)) for row in csv.reader(text.splitlines())]
    require(len(x) == 52 and all(len(row) == 24 for row in x), 'source dimensions')
    norm2 = [sum(z*z for z in row) for row in x]
    require(min(norm2) > 0, 'zero source row')
    inner, normalized2 = {}, {}
    for i, j in combinations(range(52), 2):
        a = sum(u*v for u, v in zip(x[i], x[j]))
        inner[i, j] = a
        normalized2[i, j] = max(a, 0)**2 / (norm2[i]*norm2[j])
    best = max(normalized2.values())
    require([p for p in normalized2 if normalized2[p] == best] == [(5, 46)], 'source pair')
    return inner, best


def box(inner):
    # Reconstruct the parameter order by traversing unordered-pair orbits.
    gen = json.loads(read_pinned(ROOT/'symmetry.json',
                    'f968d6ce64b4a7630147d95b9087e5ceb0ff0ffd44543887099cb0d47b4a7788'))
    proof = json.loads(read_pinned(ROOT/'root.json',
                      '598ad53b0929620bfafdba0a8b28b921bdb1c1a1c2c0c6407a20e8fc5e702ad1'))
    center = [F(v, proof['scale']) for v in proof['center']]
    require(len(center) == 22 and max(center) == center[0], 'centers')
    unseen = set(inner)
    inactive, contacts = [], []
    while unseen:
        first = min(unseen)
        orbit, todo = {first}, [first]
        while todo:
            i, j = todo.pop()
            for p in gen:
                pair = tuple(sorted((p[i], p[j])))
                if pair not in orbit:
                    orbit.add(pair)
                    todo.append(pair)
        unseen.difference_update(orbit)
        cut = F(443, 10000)
        if all(inner[p] > cut for p in orbit):
            contacts.extend(orbit)
        else:
            require(all(inner[p] < cut for p in orbit), 'ambiguous orbit')
            inactive.append(orbit)
    require(len(contacts) == 1060 and len(inactive) == 21, 'orbit counts')
    return {p: t for t, mask in zip(center, [contacts]+inactive) for p in mask}


def fixed(f, digits):
    q, rem = divmod(f*10**digits, 1)
    require(rem == 0 and 0 <= f < 1, 'inexact decimal')
    return "0."+str(q).zfill(digits)


def check(folder):
    g = check_gram(folder)
    m = max(g.values())
    require(44381045 < 10**9*m <= 44381046, 'score')
    pairs = [p for p in g if g[p] == m]
    require(pairs == [(8, 36)], 'witness pair')
    inner, source2 = source_data()
    require(0 < m and m*m < source2, 'must improve on row-normalized decimals')
    lower = F(isqrt((source2*10**90).__floor__()), 10**45)
    require(lower**2 < source2 < (lower+F(1, 10**45))**2, 'source enclosure')
    require(F('5.427e-17') < lower-m < lower+F(1, 10**45)-m < F('5.428e-17'), 'source gap')
    center = box(inner)
    require(g.keys() == center.keys() and len(g) == 1326, 'pair coverage')
    radius = F(1, 10**60)
    gap = m-max(center.values())
    require(F('2.3136e-27') < gap-radius < gap+radius < F('2.3137e-27'), 'root gap')
    error = max(abs(g[p]-center[p]) for p in g) + radius
    require(error < F('2.314e-27'), 'Gram error')
    lo, hi = F(44381045, 10**9), F(44381046, 10**9)
    require(lo**2 < source2 <= hi**2, 'source score')
    require(lo < max(center.values())-radius and max(center.values())+radius <= hi, 'box score')
    return dict(pairs=1326, rank=24, score=44381046, maximum=fixed(m, 96),
                maximizing_pairs_zero_based=pairs, normalized_source_floor_45dp=fixed(lower, 45),
                source_minus_maximum_open_interval=['5.427e-17', '5.428e-17'],
                root_box_radius='1e-60',
                maximum_minus_root_value_open_interval=['2.3136e-27', '2.3137e-27'],
                max_entrywise_error_bound_for_whole_box=fixed(error, 96))


if __name__ == '__main__':
    print(json.dumps(check(Path(sys.argv[1]) if len(sys.argv) > 1 else HERE), indent=2))
