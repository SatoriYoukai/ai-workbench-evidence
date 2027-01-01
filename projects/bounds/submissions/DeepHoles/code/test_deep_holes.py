"""Deterministic comparisons with explicit small families and exhaustive finite grids."""

import json
import unittest
from itertools import combinations, product
from math import comb, isqrt, prod
from pathlib import Path

import deep_holes as dh

HERE = Path(__file__).resolve().parent


def literal_prefix(d, h):
    """Rank by binary incidence masks of label sets, with no block decomposition."""
    ranked = []
    for top in range(d, d*h+1):
        for smaller in combinations(range(1, top), d-1):
            labels = smaller + (top,)
            if len({x % d for x in labels}) == d:
                x = [0]*d
                for v in labels:
                    x[(v-1) % d] = (v-1) // d
                ranked.append((sum(1 << v for v in labels), tuple(x)))
        if len(ranked) >= h:
            return [x for _, x in sorted(ranked)[:h]]
    raise RuntimeError("prefix missing")


def literal_projections(points):
    d = len(points[0])
    return [sum(len({tuple(x[i] for i in axes) for x in points})
                for axes in combinations(range(d), k)) for k in range(d+1)]


def projection_minima(shape):
    """Minimize each projection sum over all nonempty subsets of this grid."""
    d, size = len(shape), prod(shape)
    axes = [a for k in range(d+1) for a in combinations(range(d), k)]
    # Allocate a bit for each possible projected tuple, independently per projection.
    bits = []
    for x in product(*(range(v) for v in shape)):
        row = []
        for subset in axes:
            code = 0
            for i in subset:
                code = shape[i]*code + x[i]
            row.append(1 << code)
        bits.append(row)
    best = [[size*(1 << d)]*(d+1) for _ in range(size+1)]

    def visit(start, h, masks):
        for j in range(start, size):
            new = [a | b for a, b in zip(masks, bits[j])]
            counts = [0]*(d+1)
            for subset, mask in zip(axes, new):
                counts[len(subset)] += mask.bit_count()
            best[h+1] = list(map(min, best[h+1], counts))
            visit(j+1, h+1, new)

    visit(0, 0, [0]*len(axes))
    return best


def solid_minima(width, height):
    """Exhaustive bit-board search in 2D with r = s = 1, including a one-cell moat."""
    stride = width + 2
    full = (1 << (stride*(height+2))) - 1
    left = sum(1 << (i*stride) for i in range(height+2))
    right = left << (stride-1)
    cells = [1 << ((i+1)*stride+j+1) for i in range(height) for j in range(width)]

    def horizontal(m):
        return ((m & ~left) >> 1) | ((m & ~right) << 1)

    def vertical(m):
        return (m >> stride) | (m << stride)

    def component(m):
        reached = m & -m
        while True:
            more = (horizontal(reached) | vertical(reached)) & m & ~reached
            if not more:
                return reached
            reached |= more

    minima = {}
    solid = 0
    for i in range(1, 1 << len(cells)):
        solid ^= cells[(i & -i).bit_length()-1]  # Gray-code traversal.
        if component(solid) != solid:
            continue
        void = full ^ solid
        rest = void ^ component(void)
        score = 0
        while rest:
            hole = component(rest)
            if not (horizontal(vertical(hole)) & (void ^ hole)):
                score += 1
            rest ^= hole
        for h in range(1, score+1):
            minima[h] = min(minima.get(h, len(cells)+1), solid.bit_count())
    return minima


def by_pairs(empty):
    """Partition a small set by computing its face-adjacent pairs explicitly."""
    groups = []
    for x in empty:
        touching = [g for g in groups if any(
            sum(abs(a-b) for a, b in zip(x, y)) == 1 for y in g)]
        for group in touching:
            groups.remove(group)
        groups.append({x}.union(*touching))
    return groups


class Checks(unittest.TestCase):
    def test_colex_and_projection_formula(self):
        for d in range(2, 7):
            points = literal_prefix(d, 80)
            for h in range(1, 81):
                prefix = points[:h]
                self.assertEqual(dh.family(d, h), prefix)
                p = literal_projections(prefix)
                self.assertEqual(dh.projections(d, h), p)
                for r, s in ((1, 1), (2, 3), (4, 1)):
                    total = sum(v*r**(d-k)*(s+r)**k for k, v in enumerate(p))
                    self.assertEqual(dh.minimum(d, h, r, s), total - h*s**d)

    def test_all_projected_subsets(self):
        for shape in ((4, 3), (3, 2, 2), (2, 2, 2, 2)):
            for h, p in enumerate(projection_minima(shape)[1:], 1):
                self.assertEqual(p, dh.projections(len(shape), h), (shape, h))

    def test_all_planar_solids(self):
        for shape, expected in (((5, 3), {1: 8, 2: 13}), ((4, 4), {1: 8})):
            best = solid_minima(*shape)
            self.assertEqual(best, expected)
            for h, value in best.items():
                self.assertEqual(dh.minimum(2, h), value)

    def test_large_values_and_boundaries(self):
        for h in [*range(1, 101), 10**1000-1, 10**1000, 10**1000+1]:
            p1 = isqrt(4*h-1)+1
            self.assertEqual(dh.projections(2, h), [1, p1, h])
            self.assertEqual(dh.minimum(2, h), 1+2*p1+3*h)
        for d in (2, 3, 6, 12):
            a, r, s = 10**45+1, 3, 5
            self.assertEqual(dh.projections(d, a**d),
                             [comb(d, k)*a**k for k in range(d+1)])
            self.assertEqual(dh.minimum(d, a**d, r, s), (r+(r+s)*a)**d-(a*s)**d)
        self.assertEqual(dh.minimum(6, 123456789012345678901234567890, 7, 11),
                         3980467580059913891113542356179298245)

    def test_geometry(self):
        for d, bound, pairs in [(2, 30, [(1, 1), (2, 1), (1, 3), (3, 2)]),
                                (3, 16, [(1, 1), (2, 1), (1, 2)]),
                                (4, 9, [(1, 1)]), (5, 3, [(1, 1)])]:
            for h in range(1, bound+1):
                for r, s in pairs:
                    doc = dh.construct(d, h, r, s)
                    report = dh.verify(doc, d, h, r, s, boxes_only=True)
                    self.assertEqual(report["surplus"], 0)

    def test_framed_grids(self):
        # A complete outer frame of thickness r excludes any closer exterior cell.
        for d, r, side in ((2, 2, 3), (3, 1, 2)):
            grid = set(product(range(side+2*r), repeat=d))
            core = list(product(range(r, r+side), repeat=d))
            for mask in range(1, 1 << len(core)):
                empty = {v for i, v in enumerate(core) if mask & (1 << i)}
                doc = {"cells": list(map(list, grid - empty))}
                # In a 3x3 square only the core center can be isolated by the holes.
                if d == 2 and (3, 3) not in empty and {(2, 3), (4, 3), (3, 2), (3, 4)} <= empty:
                    with self.assertRaises(ValueError):
                        dh.inspect_cells(doc, d, r)
                    continue
                groups = by_pairs(empty)
                score = sum(all(max(abs(a-b) for a, b in zip(x, y)) > r
                                for x in hole for y in empty-hole) for hole in groups)
                report = dh.inspect_cells(doc, d, r)
                self.assertEqual((report["holes"], report["deep"]), (len(groups), score))
                if score:
                    self.assertGreaterEqual(report["area"], dh.minimum(d, score, r))

    def test_examples(self):
        for name, d, h, r, s, area, value in [
            ("one", 2, 1, 1, 1, 8, 8), ("d3-h13-r2-s3", 3, 13, 2, 3, 2342, 2342),
            ("n44", 2, 9, 1, 1, 44, 40), ("n100", 2, 25, 1, 1, 100, 96)]:
            doc = json.loads((HERE / "examples" / (name+".json")).read_text("utf-8"))
            self.assertEqual(doc, dh.construct(d, h, r, s, area))
            report = dh.verify(doc, d, h, r, s, area, boxes_only=True)
            self.assertEqual(report["formula"], value)

    def test_other_components_and_irregular_holes(self):
        # One L-shaped hole containing a 2x2 box plus a second unit hole.
        holes = {(1, 1), (1, 2), (2, 1), (2, 2), (3, 2), (5, 2)}
        doc = {"cells": [list(x) for x in product(range(7), range(4)) if x not in holes]}
        result = dh.verify(doc, 2, 1, 1, 2, area=22)
        self.assertEqual((result["holes"], result["deep"], result["eligible"]), (2, 2, 1))
        with self.assertRaises(ValueError):
            dh.verify(doc, 2, 1, 1, 2, area=22, boxes_only=True)
        # A diagonal pair of unit holes and an isolated third hole.
        holes = {(1, 1), (2, 2), (4, 1)}
        doc = {"cells": [list(x) for x in product(range(6), range(4)) if x not in holes]}
        self.assertEqual(dh.inspect_cells(doc, 2)["eligible"], 1)
        # No 2x2 box in this five-cell cross.
        holes = {(2, 2), (1, 2), (3, 2), (2, 1), (2, 3)}
        doc = {"cells": [list(x) for x in product(range(5), repeat=2) if x not in holes]}
        self.assertEqual(dh.inspect_cells(doc, 2, 1, 2)["eligible"], 0)

    def test_negative_controls(self):
        for bad in [(1, 1, 1, 1), (2, 0, 1, 1), (2, 1, -1, 2), (2, 1, 1, True)]:
            with self.assertRaises(ValueError):
                dh.minimum(*bad)
        for rows in [[], [[0, 0], [0, 0]], [[0, 0], [1, 1]], [[False, 0]], [[0, 1, 2]]]:
            with self.assertRaises(ValueError):
                dh.inspect_cells({"cells": rows}, 2)
        with self.assertRaises(ValueError):
            dh.construct(2, 10, area=44)
        with self.assertRaises(ValueError):
            dh.construct(2, 26, area=100)
        with self.assertRaises(ValueError):
            dh.construct(3, 100000000)
        doc = dh.construct(2, 1)
        self.assertEqual(dh.inspect_cells(doc, 2, 2, 1)["deep"], 0)
        doc["cells"].remove([0, 0])
        doc["cells"].append([3, 0])
        shallow = dh.inspect_cells(doc, 2)
        self.assertEqual((shallow["holes"], shallow["deep"]), (1, 0))
        with self.assertRaises(ValueError):
            dh.verify(doc, 2, 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
