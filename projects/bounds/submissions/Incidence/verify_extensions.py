"""Independent-set graph and symmetric representatives of the two extensions."""
from collections import Counter
from itertools import combinations
from pathlib import Path
import runpy

HERE = Path(__file__).resolve().parent
base = runpy.run_path(str(HERE / "verify_z.py"))
check = base["check"]


def transpose(A):
    return [list(col) for col in zip(*A)]


def binary(A):
    return "\n".join("".join(map(str, row)) for row in A) + "\n"


def verify():
    points, lines = base["model"]()
    C = list(lines)
    W = {s for s in base["disjoint_sets"](lines) if len(s) == 5}
    G = {s: {t for t in W if t != s and len(t & s) > 1} for s in W}
    check(len(G) == 30 and all(len(row) == 6 for row in G.values()), "degrees")
    A, B = (base["orbit"](base["extension"](k)) for k in (False, True))
    check(A | B == W and not A & B, "partition")
    check(all(G[s] <= B if s in A else G[s] <= A for s in W), "bipartite")
    seen = {next(iter(W))}
    todo = list(seen)
    while todo:
        more = G[todo.pop()] - seen
        todo.extend(more)
        seen.update(more)
    check(seen == W, "connected")
    print("The incompatibility graph on 30 choices is connected and 6-regular.")
    print("The two classes are independent, each with 15 vertices.")
    old = [[int(p in lines[c]) for c in C] for p in points]
    D, R = [row[:25] for row in old], [row[25:] for row in old]
    check(D == transpose(D), "old symmetry")
    flip = (2, 1, 3, 4, 5)
    perm = base["permute"]
    Q = [C.index(perm(c, flip)) for c in C]
    check(sorted(Q) == list(range(40)), "label transposition")
    plus = old + [row + [0]*15 for row in transpose(R)]
    minus = old + [[plus[Q[i]][Q[j]] for j in range(40)] for i in range(25, 40)]
    sign_classes = []
    outputs = []
    for k, U in enumerate((plus, minus)):
        check(U[:25] == old, "retained rows")
        new = {frozenset(c for c, u in zip(C, row) if u) for row in U[25:]}
        check(new in (A, B), "extension class")
        sign_classes.append(new)
        T = U if k == 0 else [U[i] for i in Q]
        check(T == transpose(T) and len(T) == 40, "symmetry")
        check(Counter(map(sum, T)) == {7: 25, 5: 15}, "weights")
        check(all(sum(x*y for x, y in zip(a, b)) <= 1
                  for a, b in combinations(T, 2)), "rectangle")
        outputs.append(binary(T))
    check(sign_classes[0] != sign_classes[1], "distinct classes")
    print("Both extensions have symmetric 40 x 40 representatives with 250 marks.")
    return outputs


if __name__ == "__main__":
    for i, board in enumerate(verify(), 1):
        data = (HERE / f"square_{i}.txt").read_text(encoding="ascii")
        check(board == data, f"square {i}")
    print("The square bound here requires retention of 175 marks in 25 rows.")
