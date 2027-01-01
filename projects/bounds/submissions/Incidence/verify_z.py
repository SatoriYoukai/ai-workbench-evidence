"""Five-symbol construction for z(26,40), with finite consistency checks.

Python 3.10+, standard library. By default, this reads the two supplied
witness files and leaves them untouched. To print the first witness instead,
pass --show. The upper bound is proved by hand in incidence.pdf.
"""
from collections import Counter
from itertools import combinations, permutations
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
SYMBOLS = tuple(range(1, 6))
V = tuple(combinations(SYMBOLS, 2))
E = tuple((u, v) for u, v in combinations(V, 2) if set(u).isdisjoint(v))


def check(condition, label):
    if not condition:
        raise ArithmeticError(label)


def even(p):
    return sum(a > b for a, b in combinations(p, 2)) % 2 == 0


def edge(a, b, c, d):
    return tuple(sorted((tuple(sorted((a, b))), tuple(sorted((c, d))))))


def model():
    # Columns S_i, T_ij, R_ij, L_e in that order, lexicographic within types.
    lines = {("S", i): {("P", u) for u in V if i in u} for i in SYMBOLS}
    for i, j in V:
        u = i, j
        lines["T", u] = {("P", u), ("A", i), ("A", j), ("B", u)}
    for u in V:
        lines["R", u] = {("P", u)} | {
            ("B", v) for v in V if set(u).isdisjoint(v)}
    long = {}
    for p in permutations(SYMBOLS):
        if even(p):
            a, b, c, d, k = p
            e = edge(a, b, c, d)
            value = ({("A", k)} | {("P", u) for u in edge(a, c, b, d)}
                     | {("B", v) for v in edge(a, d, b, c)})
            check(long.setdefault(e, value) == value, "orientation")
    check(set(long) == set(E), "long labels")
    lines.update({("L", e): long[e] for e in E})
    points = ([("A", i) for i in SYMBOLS] + [("P", u) for u in V]
              + [("B", u) for u in V])
    return points, lines


def extension(swap=False):
    first = (1, 2), (3, 4)
    second = (1, 3), (2, 4)
    if swap:
        first, second = second, first
    return frozenset([("S", 5)] + [("T", u) for u in first] +
                     [("R", v) for v in second])


def board(points, lines, last):
    rows = ["".join("1" if p in line else "0" for line in lines.values())
            for p in points]
    rows.append("".join("1" if key in last else "0" for key in lines))
    return rows


def check_binary(rows):
    check(len(rows) == 26 and all(len(r) == 40 and set(r) <= {"0", "1"}
                                  for r in rows), "26 by 40")
    packed = [int(row, 2) for row in rows]
    check([r.bit_count() for r in packed] == [7]*25 + [5], "row weights")
    check(all((a & b).bit_count() <= 1 for a, b in combinations(packed, 2)),
          "repeated row pair")
    check(all((a & b).bit_count() == 1 for a, b in combinations(packed[:25], 2)),
          "uncovered pair in first 25 rows")


def disjoint_sets(lines):
    keys = list(lines)
    adj = {i: {j for j in keys if lines[i].isdisjoint(lines[j])} for i in keys}

    def visit(candidates, chosen):
        yield chosen
        while candidates:
            i = candidates.pop()
            yield from visit(candidates & adj[i], chosen | {i})
    yield from visit(set(keys), frozenset())


def permute(label, p):
    kind, index = label

    def perm(x):
        if isinstance(x, int):
            return p[x-1]
        return tuple(sorted(perm(i) for i in x))
    return kind, perm(index)


def orbit(labels):
    return {frozenset(permute(u, p) for u in labels)
            for p in permutations(SYMBOLS) if even(p)}


def main():
    points, lines = model()
    if sys.argv[1:] == ["--show"]:
        print(*board(points, lines, extension()), sep="\n")
        return
    check(not sys.argv[1:], "usage: verify_z.py [--show]")
    for i in (0, 1):
        rows = (HERE / f"witness_{i+1}.txt").read_text("ascii").splitlines()
        check_binary(rows)
        check(board(points, lines, extension(i)) == rows, "model mismatch")
    print("Both witnesses have 26 x 40 entries, 180 marks and no rectangle.")
    check(Counter(map(len, lines.values())) == {4: 25, 5: 15}, "line sizes")
    for p in permutations(SYMBOLS):
        ok = all({permute(x, p) for x in line} == lines[permute(index, p)]
                 for index, line in lines.items())
        check(ok == even(p), "symbol parity action")
    print("Exactly the 60 even symbol permutations respect all incidences.")
    families = list(disjoint_sets(lines))
    counts = Counter(map(len, families))
    check(counts == dict(enumerate([1, 40, 255, 430, 200, 30])), "disjoint sets")
    print("Disjoint column families of sizes 0 through 5:",
          *(counts[n] for n in range(6)))
    A, B = orbit(extension()), orbit(extension(True))
    check(len(A) == len(B) == 15 and A.isdisjoint(B) and
          A | B == {s for s in families if len(s) == 5}, "extension orbits")
    print("Every five-column family belongs to one of two 15-element orbits.")
    print("These tests check the explicit construction. See the paper for uniqueness.")


if __name__ == "__main__":
    main()
