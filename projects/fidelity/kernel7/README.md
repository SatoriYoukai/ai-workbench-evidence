# A seven-colour violation of Farr’s conditional inequality

[Public.lean](Public.lean) proves `Kernel7.graph_counterexample` for **every positive integer t**. Its explicit simple graph has 2478 t vertices. All vertex colours are independent and uniform on seven colours. Write A(S) for the event that each colour class in S is an independent set. With K = {0,1,2,3,4}, I = {5} and J = {6}, the ratio

$$
R_t = \frac{\Pr(A(I)\cap A(J)\mid A(K))}
{\Pr(A(I)\mid A(K))\Pr(A(J)\mid A(K))}
$$

is strictly larger than 1141/1000. All three conditioning and marginal probabilities that must be positive are proved positive. The theorem `Kernel7.graph_gap` permits any pairwise disjoint sets of sizes 1, 1 and 5. [Growth.lean](Growth.lean) further proves `Kernel7.ratio_lower`, which gives

$$
R_t > \max\{1141/1000, (19/20)\,2000000^{t-1}\}.
$$

The estimates give sufficient bounds. They do not assert that the graph is smallest or that the estimates are exact.

## Proof map

* [Model.lean](Model.lean) gives seven selector parts of size 45 and 21 pairs of parts of sizes 17 and 86 before scaling. Distinct selector parts are completely joined. For each two-element index set, the left part meets the five outside selectors, the right part meets the two inside selectors, and the left and right parts are completely joined. Adjacency ignores copy indices. The trial encoding is a bijection to ordinary vertex colourings. [Public.lean](Public.lean) transfers the events and proves the uniform product law.
* [Five.lean](Five.lean) and [Seven.lean](Seven.lean) give lower bounds by disjoint families of colourings. At t = 1 the five-colour witness allows one restricted colour on each left part if it occurs there and is excluded on the right. At larger t a simpler subfamily suffices. The seven-colour witness uses one common permutation at the selectors across all copies.
* [Bounds.lean](Bounds.lean) checks three exact integer inequalities with 30 sorted occupancy profiles. [Ordered.lean](Ordered.lean) and [Assignments.lean](Assignments.lean) connect the sum to actual disjoint assignments by choosing subsets of remaining colours in order. The proof checks equality of the resulting number U with the grouped expression by kernel reduction. It requires no unverified orbit-counting premise.
* [Upper.lean](Upper.lean) shares selector assignments across copies, giving the six-colour upper bound U W^(t−1) used in [Farr7.lean](Farr7.lean). [PeakUpper.lean](PeakUpper.lean) shares the free-colour side choices at each pair as well. It gives U V^(t−1), with V the maximum size of one complete box. [PeakOrdered.lean](PeakOrdered.lean) certifies V and the geometric bound. [Lift.lean](Lift.lean) proves the numerical induction for all factors.

## Verification

Use Lean 4.33.1 and the supplied lock file. Mathlib is pinned to `0df444a360eaa60ab8c11dca51a86af692955474`. Inside a clean copy of this directory with Elan available, run

```sh
python -IBS -X utf8 verify.py
lake exe cache get
lake build Farr7
lake env lean -j1 Audit.lean
lake env lean -j1 Growth.lean
```

The first command checks file hashes and matches recorded invocations to their sources. It does not recompile the proofs. The dependency-cache step may be skipped when the pinned packages are available. With dependencies ready, `lake env python -IBS -X utf8 verify.py --build` replays all local modules in a fresh temporary directory. With only the Lean toolchain, `python -IBS -X utf8 verify.py --core` replays the pure numerical modules.

The [main audit](Audit.log) shows definitions, theorem types and axiom dependencies. [The growth audit](Growth.log) checks the stronger statement. The integer calculations in Bounds, Ordered and the check of V use Lean kernel reduction. The main and growth theorems use only `propext`, `Classical.choice` and `Quot.sound`. The [fresh replay](fresh-replay.log) covers the eleven modules of the original 1.141 bound, before the three growth modules were added. The remaining three modules have individual build logs. Recorded runs used direct single-threaded Lean invocations with the pinned dependencies on LEAN_PATH.

AI tools developed and checked this formalization. No independent human review is claimed. The distribution contains no third-party library sources or binaries.
