# Deep holes in finite lattice solids

This package evaluates the proposed minimum, builds small examples, and checks
their geometry from the occupied cells alone. The finite checks do not establish
a general lower bound. For the planar case with unit parameters, see Jin Xu,
[Minimum Area and Extremal Configurations of Polyominoes with Deep Holes, v3](https://doi.org/10.5281/zenodo.25653154),
Theorem 1.1. Both benchmark examples below tie the published baseline.

## Run locally

Use Python 3.10 or later with the standard library. From this directory run

~~~sh
python -IBS deep_holes.py count 3 13 2 3 --projections
python -IBS deep_holes.py build 3 13 2 3 fresh.json
python -IBS deep_holes.py check 3 13 2 3 fresh.json --boxes-only
python -BS test_deep_holes.py
~~~

The four arguments are dimension d, requested hole count h, separation parameter
r and box side s, in that order. All are integers with d at least 2 and h, r, s
positive. The first command returns the value 2342 and the projection sums
[1, 8, 18, 13]. The next two commands each report 2342 occupied cells and
13 deep holes, each an exact 3 by 3 by 3 cube.

* **count** uses arbitrary-precision integer arithmetic. Requesting the optional
  coefficients costs more than evaluating the weighted sum directly.
* **build** creates a new JSON file. It refuses to overwrite an existing file.
  The only key is "cells", an array of distinct length-d integer arrays.
  A larger target supplied with --area adds a straight tail along the first axis.
  The program checks the geometry before writing the file.
* **check** expects exactly the formula value in occupied cells unless --area
  supplies a different target. It requires at least h qualifying holes. The
  stronger --boxes-only check requires exactly h holes in all, every one a
  qualifying box of side s.
* Explicit geometry is intended for small examples. The default --limit allows
  250000 lattice cells in the bounding box including a one-cell moat. The
  counting command is independent of this limit. Use trusted local inputs.
* **test_deep_holes.py** compares the recurrence with explicit projections,
  searches finite grids exhaustively, checks geometry, and exercises malformed
  examples. The tests also regenerate the four bundled witnesses in memory.

## Counting recurrence

Label the coordinates of a nonnegative lattice point x by i + d x_i for
i = 1,...,d. Each point gives a rainbow d-set. Order the sets by colex, so the
one containing the largest differing label comes later. Let F be the first h
points. For every k, add the number of distinct projected tuples over all
k-coordinate subsets to get P_k. Thus P_0 = 1 for a nonempty family and
P_d = h. Put q = r + s and define

~~~text
W(d,h) = sum_{k=0}^d r^(d-k) q^k P_k
N(d,h,r,s) = W(d,h) - h s^d.
~~~

Among the first m = ad+b labels, where 0 <= b < d, the complete rainbow
block has b coordinates of length a+1 and d-b of length a. Binary search
finds the largest m with B = a^(d-b) (a+1)^b <= h. All remaining h-B sets
contain the new label m+1. Erasing that label and deleting its color from
the ordered list leaves the same cyclic coloring in one lower dimension.
Every projection omitting the new color already occurs in the complete
block. A projection using the new label contributes q times the corresponding
weight after deletion.

~~~text
W(d,h) = (r + q a)^(d-b) (r + q (a+1))^b + q W(d-1,h-B).
~~~

The zero remainder contributes zero. In dimension one the full block has
length h. This evaluates at most d complete blocks. For fixed d the number
of comparisons grows logarithmically in h. The optional coefficient vector
uses the same recursion with r = 1 and q a formal variable.

## Construction and independent geometry checks

The generator sorts the smallest complete block containing the prefix by
descending label tuples in lexicographic order and retains h points. It
unites the boxes qx + [0,s+2r-1]^d and removes qx + [r,r+s-1]^d for x in F.
These are integer intervals. The shift by r on every axis gives nonnegative
coordinates. A straight tail extends from the extreme cell on the first
coordinate axis.

The checker uses face adjacency for occupied and empty cells. It first
requires one occupied component. The empty boundary of the padded box is
face-connected for d >= 2. Flooding from one corner therefore identifies
the exterior, and the remaining components are the holes. For each hole H
the checker expands H by one cell along each axis successively, repeating
this for r rounds. A point outside the union of H and the occupied cells
detects another empty component at Chebyshev distance at most r, including
the exterior. This step checks all holes against all empty components.
An eligible hole is deep and contains an axis-aligned lattice cube of side s.
The checker searches the hole itself for possible lower corners.
No hole coordinates, projected counts, or colex ranks are read from the file.

## Examples and original benchmark replay

| File under examples/ | d | h | r | s | Formula | Occupied | Eligible |
|---|---:|---:|---:|---:|---:|---:|---:|
| one.json | 2 | 1 | 1 | 1 | 8 | 8 | 1 |
| d3-h13-r2-s3.json | 3 | 13 | 2 | 3 | 2342 | 2342 | 13 |
| n44.json | 2 | 9 | 1 | 1 | 40 | 44 | 9 |
| n100.json | 2 | 25 | 1 | 1 | 96 | 100 | 25 |

In the last two rows the generator adds four cells in a straight line
beyond the original square. Recreate them with new filenames using

~~~sh
python -IBS deep_holes.py build 2 9 1 1 fresh44.json --area 44
python -IBS deep_holes.py build 2 25 1 1 fresh100.json --area 100
python -IBS deep_holes.py check 2 9 1 1 examples/n44.json --area 44 --boxes-only
python -IBS deep_holes.py check 2 25 1 1 examples/n100.json --area 100 --boxes-only
~~~

The optional replay requires a trusted checkout of
[beatarxiv at c16b7217](https://github.com/beatarxiv/beatarxiv/tree/c16b7217db12605cf99a47e90eb01ac972947a61).
Supply its root as the argument. The local project layout uses

~~~sh
python -IBS replay.py ../../../data/repo
~~~

The replay runs both original checkers, including their self-tests and
strict improvement modes. See [the run record](RUN.md) for measured
outcomes and exact scope.
