"""Recover the 23 by 29 incidence graph of the 52-vector configuration.

This checks four data files using exact rational/integer comparisons.
The exact root is related to the decimal Gram matrix by the companion paper.
"""
from collections import Counter
import csv
from fractions import Fraction
from hashlib import sha256
from itertools import combinations
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
COHN = (15,34,22,33,25,28,23,24,31,16,18,26,19,17,30,27,20,29,21,32,
        35,36,41,37,40,39,38,8,0,7,5,2,1,6,9,3,13,11,4,10,14,12,
        50,46,48,42,43,45,51,49,44,47)
PR216 = (0,49,23,46,31,37,25,28,41,4,15,32,16,9,40,35,18,39,21,45,
         1,2,44,12,38,29,27,22,3,20,13,6,5,14,24,7,42,30,10,26,43,
         36,50,33,47,8,11,19,51,48,17,34)


def check(ok, msg):
    if not ok:
        raise ArithmeticError(msg)


def read(path, digest):
    raw = (ROOT / path).read_bytes()
    check(sha256(raw).hexdigest() == digest, path)
    return raw.decode("ascii")


def geometry():
    # Points first, then lines. The first coordinate 0 means infinity for a
    # point, and the first coordinate 5 means vertical for a line.
    points = [(x, y) for x in range(1, 5) for y in range(5)]
    points += [(0, m) for m in range(3)]
    lines = [(5, a) for a in range(1, 5)]
    lines += [(m, b) for m in range(5) for b in range(5)]
    edges = set()
    for i, (x, y) in enumerate(points):
        for j, (m, b) in enumerate(lines):
            hit = x == b if m == 5 else (y == m if x == 0 else (y-m*x-b) % 5 == 0)
            if hit:
                edges.add((i, 23+j))
    check(len(edges) == 135, "size")
    cols = [{i for i in range(23) if (i, j) in edges} for j in range(23, 52)]
    check(Counter(map(len, cols)) == {4: 10, 5: 19}, "degree distribution")
    check(all(len(a & b) <= 1 for a, b in combinations(cols, 2)), "rectangle")
    # For 136 marks, sum of column pair counts >= 4*136-10*29 = 254.
    check(4*136-10*29 > 23*22//2, "pair bound")
    return edges


def dot(x, y):
    return sum(a*b for a, b in zip(x, y))


def main():
    edges = geometry()
    raw = read("submissions/Sphere52/cohn-24-52-coordinates.txt",
               "4926bdd91aecf89357d93984fb9394a37f4d4362d3287d427869ab4c1fd7a1c0")
    X = [[Fraction(a) for a in row] for row in csv.reader(raw.splitlines())]
    check(len(X) == 52 and all(len(v) == 24 for v in X), "dimensions")
    check(all(sorted(order) == list(range(52)) for order in [COHN, PR216]), "order")
    for i, j in combinations(range(52), 2):
        a, b = X[COHN[i]], X[COHN[j]]
        g = dot(a, b)
        d = dot(a, a) * dot(b, b)
        if (i, j) in edges:
            check(1000*g < -431 and g < 0 and 10000*g*g > 43**2*d, "decimal edge")
        else:
            check(1000*g > -335 and (g >= 0 or 10000*g*g < 34**2*d), "decimal nonedge")
    files = [
        ("submissions/Sphere52/witness.json",
         "16cc1e1b057e2173429a2217421cb05a26ac6f2ee0857b3760947ffe6ae1d2b9", COHN),
        ("data/repo/papers/spherical-code-angle-d24-n52/submissions/queelius_44381134.json",
         "67cc223b302ff0ceb1cf7b11f2dc8d81cff1a3072cd7b55ee475b04646377662", PR216),
        ("submissions/Sphere52/witness_44381046.json",
         "e3f63dc17b0f2e3d2e1c8f660406542e78fcf68a53ce75e2c69c7835b4900c91", PR216)
    ]
    for path, digest, order in files:
        data = json.loads(read(path, digest))
        g, d = data["gram_lower"], data["denominator"]
        check(type(d) is int and d > 0, "denominator")
        for i, j in combinations(range(52), 2):
            x, y = sorted((order[i], order[j]))
            a = g[y][x]
            check(type(a) is int, "Gram entry")
            check(100*a < -43*d if (i, j) in edges else 100*a > -34*d, path)
    print("Every threshold from -0.43 through -0.34 gives the same 135 edges.")
    print("All 1326 pairs checked in four sources, with raw and normalized decimals.")
    print("The 23 x 29 incidence matrix is rectangle-free and meets the pair bound.")


if __name__ == "__main__":
    main()
