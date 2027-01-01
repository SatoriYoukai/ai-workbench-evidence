"""Exact counts, small witnesses, and geometric checks for deep lattice holes."""

import argparse
import json
import sys
from itertools import product
from math import prod
from pathlib import Path

DEFAULT_LIMIT = 250_000  # Padded bounding box, only for explicit geometry.


def parameters(d, h, r, s):
    if any(type(x) is not int or x < 1 for x in (d, h, r, s)) or d < 2:
        raise ValueError("require integers d >= 2 and h,r,s >= 1")


def block(d, h):
    """Return a,b,remaining for the largest complete block on m = ad+b labels."""
    if d == 1:
        return h, 0, 0
    low = d
    high = d << ((h.bit_length() + d - 1) // d)  # Product strictly exceeds h.
    while low + 1 < high:
        mid = (low + high) // 2
        a, b = divmod(mid, d)
        if a ** (d - b) * (a + 1) ** b <= h:
            low = mid
        else:
            high = mid
    a, b = divmod(low, d)
    return a, b, h - a ** (d - b) * (a + 1) ** b


def blocks(d, h):
    """Each successive block contributes projections using one more fixed color."""
    while h:
        a, b, h = block(d, h)
        yield d, a, b
        d -= 1


def minimum(d, h, r=1, s=1):
    """Evaluate the weighted sum directly, without listing the h points."""
    parameters(d, h, r, s)
    q = r + s
    total = 0
    for n, a, b in blocks(d, h):
        total += q ** (d - n) * (r + q*a) ** (n - b) * (r + q*(a+1)) ** b
    return total - h * s**d


def projections(d, h):
    """Coefficients P_0,...,P_d of the projection polynomial."""
    parameters(d, h, 1, 1)
    p = [0] * (d + 1)
    for n, a, b in blocks(d, h):
        coeff = [1]
        for i in range(n):
            length = a + (i < b)
            coeff.append(0)
            for k in range(i+1, 0, -1):
                coeff[k] += length * coeff[k-1]
        for k, value in enumerate(coeff):
            p[d-n+k] += value
    return p


def family(d, h):
    """Sort all rainbow sets in the smallest full block containing the prefix."""
    parameters(d, h, 1, 1)
    a, b, rem = block(d, h)
    sizes = [a + (i < b + bool(rem)) for i in range(d)]

    def colex(x):
        return sorted((1 + i + d*v for i, v in enumerate(x)), reverse=True)

    return sorted(product(*(range(v) for v in sizes)), key=colex)[:h]


def cube(low, side):
    return product(*(range(v, v+side) for v in low))


def cap(volume, limit):
    if volume > limit:
        raise ValueError(f"explicit geometry exceeds --limit {limit}")


def construct(d, h, r=1, s=1, area=None, limit=DEFAULT_LIMIT):
    """Return a normalized witness, optionally with a straight exterior tail."""
    parameters(d, h, r, s)
    q = r + s
    cap((s + 2*r + 2)**d, limit)
    cap(h, limit)
    base = minimum(d, h, r, s)
    extra = 0 if area is None else area - base
    if extra < 0:
        raise ValueError(f"area below the formula value {base}")
    points = family(d, h)
    spans = [q*(1 + max(col)) + r for col in zip(*points)]
    cap((spans[0] + extra + 2) * prod(v+2 for v in spans[1:]), limit)
    solid = set()
    for x in points:
        solid.update(cube(tuple(q*v for v in x), s + 2*r))
    for x in points:
        solid.difference_update(cube(tuple(q*v + r for v in x), s))
    if len(solid) != base:
        raise ArithmeticError("constructed size disagrees with formula")
    solid.update((v,) + (0,)*(d-1) for v in range(spans[0], spans[0]+extra))
    return {"cells": [list(x) for x in sorted(solid)]}


def neighbor(x, axis, delta):
    return x[:axis] + (x[axis]+delta,) + x[axis+1:]


def flood(seed, remaining):
    """Remove one face-connected component and return its cells."""
    remaining.remove(seed)
    found = {seed}
    todo = [seed]
    while todo:
        x = todo.pop()
        for i in range(len(x)):
            for step in (-1, 1):
                y = neighbor(x, i, step)
                if y in remaining:
                    remaining.remove(y)
                    found.add(y)
                    todo.append(y)
    return found


def bounds(cells):
    cols = list(zip(*cells))
    return tuple(map(min, cols)), tuple(map(max, cols))


def contains_box(hole, s, low, high):
    if len(hole) < s**len(low) or any(b-a+1 < s for a, b in zip(low, high)):
        return False
    return any(all(u+s-1 <= v for u, v in zip(x, high))
               and all(y in hole for y in cube(x, s)) for x in hole)


def deep(hole, solid, r):
    """Each round of successive single-axis dilations adds a Chebyshev layer."""
    d = len(next(iter(hole)))
    layer = hole.copy()
    for _ in range(r):
        for i in range(d):
            added = {neighbor(x, i, step) for x in layer for step in (-1, 1)}
            if not (added - solid) <= hole:
                return False
            layer.update(added)
    return True


def inspect_cells(doc, d, r=1, s=1, limit=DEFAULT_LIMIT):
    """Measure the JSON geometry alone. No colex order or target h is used."""
    parameters(d, 1, r, s)
    if type(doc) is not dict or set(doc) != {"cells"}:
        raise ValueError("expected an object with the single key 'cells'")
    rows = doc["cells"]
    if type(rows) is not list or not rows:
        raise ValueError("expected a nonempty list of cells")
    cap(len(rows), limit)
    if any(type(x) is not list or len(x) != d or any(type(v) is not int for v in x)
           for x in rows):
        raise ValueError("expected integer coordinate lists of length d")
    solid = set(map(tuple, rows))
    if len(solid) != len(rows):
        raise ValueError("duplicate cell")
    low, high = bounds(solid)
    cap(prod(b-a+3 for a, b in zip(low, high)), limit)
    if len(flood(min(solid), solid.copy())) != len(solid):
        raise ValueError("solid is disconnected")
    padded = product(*(range(a-1, b+2) for a, b in zip(low, high)))
    empty = set(padded) - solid
    flood(tuple(v-1 for v in low), empty)  # The entire exterior in this window.
    holes = separated = eligible = boxes = 0
    for seed in list(empty):
        if seed not in empty:
            continue
        hole = flood(seed, empty)
        holes += 1
        if deep(hole, solid, r):
            separated += 1
            if contains_box(hole, s, *bounds(hole)):
                eligible += 1
                if len(hole) == s**d:
                    boxes += 1
    return dict(area=len(solid), connected=True, holes=holes, deep=separated,
                eligible=eligible, exact_deep_boxes=boxes)


def verify(doc, d, h, r=1, s=1, area=None, limit=DEFAULT_LIMIT, boxes_only=False):
    report = inspect_cells(doc, d, r, s, limit)
    value = minimum(d, h, r, s)
    if report["area"] != (value if area is None else area):
        raise ValueError(f"unexpected area {report['area']}")
    if report["eligible"] < h:
        raise ValueError(f"only {report['eligible']} eligible holes")
    if boxes_only and (report["holes"] != h or report["exact_deep_boxes"] != h):
        raise ValueError("expected exactly h holes, all deep boxes of side s")
    return dict(report, formula=value, surplus=report["area"]-value)


def unique_object(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate JSON key")
    return obj


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="action", required=True)
    for action in ("count", "build", "check"):
        p = sub.add_parser(action)
        for name in ("d", "h", "r", "s"):
            p.add_argument(name, type=int)
        if action == "count":
            p.add_argument("--projections", action="store_true")
        else:
            p.add_argument("path", type=Path)
            p.add_argument("--area", type=int)
            p.add_argument("--limit", type=int, default=DEFAULT_LIMIT)
            if action == "check":
                p.add_argument("--boxes-only", action="store_true")
    if sys.argv[1:2] == ["count"] and hasattr(sys, "set_int_max_str_digits"):
        sys.set_int_max_str_digits(0)  # Trusted integer arguments, count mode only.
    args = parser.parse_args()
    par = (args.d, args.h, args.r, args.s)
    try:
        if args.action == "count":
            result = {"formula": minimum(*par)}
            if args.projections:
                result["P"] = projections(args.d, args.h)
        elif args.action == "build":
            doc = construct(*par, args.area, args.limit)
            result = verify(doc, *par, args.area, args.limit, boxes_only=True)
            with args.path.open("x", encoding="utf-8", newline="\n") as target:
                target.write(json.dumps(doc, separators=(",", ":")) + "\n")
        else:
            doc = json.loads(args.path.read_text("utf-8"), object_pairs_hook=unique_object)
            result = verify(doc, *par, args.area, args.limit, args.boxes_only)
    except (ValueError, OSError, ArithmeticError) as exc:
        parser.error(str(exc))
    print(json.dumps(result))


if __name__ == "__main__":
    main()
