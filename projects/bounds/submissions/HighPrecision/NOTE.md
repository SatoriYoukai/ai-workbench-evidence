# A rational 52-point realization with entrywise Gram error below \(2.314\cdot10^{-27}\)

For 52 unit vectors in \(\mathbb R^{24}\), let \(c\) denote their largest off-diagonal inner product. The [integer coordinates](vectors.json) divided by \(10^{48}\) give a [rational Gram matrix](witness.json) with denominator \(10^{96}\) and exact maximum

~~~text
0.044381045525521549466443617801238683457078596541615162836302535120878951839872539249476136383307
~~~

The maximum occurs only at the zero-based pair \((8,36)\). The matrix has rank 24 and unit diagonal. Two comparisons explain the precision of this witness.

* **Displayed coordinates.** Let \(c_{\rm dec}\) be the maximum after normalizing each row of the [decimal coordinates](https://spherical-codes.org/coordinates/24/52) displayed for [Henry Cohn's configuration](https://spherical-codes.org/code/24/52). Then \(5.427\cdot10^{-17}<c_{\rm dec}-c<5.428\cdot10^{-17}\). The comparison concerns the finite decimal rows. It establishes no improvement over Cohn's underlying configuration.
* **Invariant Gram root.** For any symmetric matrix \(G_*\) with unit diagonal in the [parameter box](../Rigidity/root.json) defined by the [symmetries](../Rigidity/symmetry.json) and the pair assignment below, write \(c_*\) for its largest off-diagonal entry. Then \(2.3136\cdot10^{-27}<c-c_*<2.3137\cdot10^{-27}\). In fact every entry of the witness differs from its counterpart in \(G_*\) by less than \(2.314\cdot10^{-27}\). In particular the comparison applies to the invariant Gram root once its existence in the box is established. No local optimality assumption enters this bound.

All three values round up to **44,381,046** nanocosine ticks. The [local verifier output](official.json) compares this score with 44,381,134 in the pinned BeatArXiv checkout at c16b7217db12605cf99a47e90eb01ac972947a61. A difference smaller than one tick earns no further credit here. No leaderboard acceptance, priority, or global optimality is claimed.

## A common-denominator rounding lemma

The purpose of this elementary argument is to give explicit finite constants and a construction at a prescribed integer scale. For comparison, [Sardari, Corollary 1.9](https://arxiv.org/abs/1510.00462v4) gives integral points in every sufficiently large cap on the sphere of radius \(M\) for \(d\ge5\). Taking cap diameter of order \(M^{1/2+\delta}\) and dividing by \(M\) yields error \(O_{d,\delta}(M^{-1/2+\delta})\) at the same prescribed denominator for any finite set of points, with no rotation and any fixed \(0<\delta<1/2\). The lemma below uses a single orthogonal change of coordinates for all rows under a capacity condition. We make no novelty claim for the existence statement or for the asymptotic rate.

**Lemma.** Suppose \(n\ge1\), \(d\ge5\), and
\[
  \sum_{j=1}^{d} \min(n,d-j)\ \ge\ 4n .
\]
For any \(n\) unit vectors \(x_i\) in \(\mathbb R^d\) and any integer \(M\ge1\), there is an orthogonal change of coordinates \(Q\) and integer rows \(p_i\) of norm \(M\) such that
\[
 \max_i\|p_i/M-Qx_i\|_2\le \eta,\qquad
 \eta=\sqrt{2\sqrt{d-4}/M}.
\]
Consequently their normalized Gram matrix has common denominator \(M^2\) and entrywise error at most \(2\eta\). If the initial minimum separation exceeds \(2\eta\), the rounded points are distinct.

**Proof.** Allocate \(4n\) slots among the axes, using at most \(\min(n,d-j)\) slots on axis \(j\) for \(1\le j\le d\). Fill the slots in axis order by cycling through \(1,\ldots,n\). Each row receives four distinct axes, because a single axis has at most \(n\) consecutive slots. Choose unit axis \(j\) perpendicular to the preceding \(j-1\) axes and to its assigned rows. These are at most \(d-1\) linear constraints. The chosen axes give \(Q\).

In each transformed row \(u=Qx_i\), reserve its four assigned zero coordinates. On the remaining coordinates truncate \(Mu_k\) toward zero to obtain integers \(p_k\). This gives \(\sum p_k^2\le M^2\). Any other rounding with the same inequality and \(|Mu_k-p_k|\le1\) works as well. By Lagrange's four-square theorem, the nonnegative integer \(M^2-\sum p_k^2\) is a sum of four integer squares. Put those four integers into the reserved coordinates, obtaining \(v=p_i/M\) of norm one. The reserved coordinates make no contribution to the following dot product, so
\[
 \|v-u\|^2=2u\cdot(u-v)\le 2\|u\|_1/M
 \le 2\sqrt{d-4}/M .
\]
For the Gram bound, change one argument of each inner product at a time and use Cauchy–Schwarz and the unit norms. Distinctness follows from the triangle inequality. \(\square\)

For \(d=24,n=52\) the first 13 axes can receive \(22,21,\ldots,10\) slots, totaling \(208=4n\). At \(M=10^{48}\) the lemma gives \(2\eta<6\cdot10^{-24}\) for exact input and exact arithmetic.

## Constructing and certifying this instance

[build.py](build.py) begins with [90-significant-digit approximations](exact_vectors.json) obtained by [Newton refinement and Cholesky factorization](../Rigidity/refine.py). It constructs the axes by repeated orthogonal projection at 125 decimal digits. For each row, it splits the 20 unreserved positions into two sets of ten and enumerates the possible squared-norm increments from rounding one unit farther from zero. A sorted search pairs the two lists to minimize the nonnegative norm deficit. The four-square search removes factors of four, samples two squares with prescribed parity, and tries Cornacchia's algorithm on the remainder. Every decomposition is checked by squaring. The search has a finite trial limit and can fail on other inputs. The lemma guarantees existence independently of this implementation.

The sharper numerical bounds above are verified directly on integers and rational numbers. [check.py](check.py) requires neither the approximated input nor the rounding algorithm. It reconstructs every inner product from the integer rows, checks every norm, and verifies full column rank modulo 1009. This factorization certifies positive semidefiniteness. For the public rows \(a_i\), it maximizes
\[
 \frac{\max(0,a_i\cdot a_j)^2}{\|a_i\|^2\|a_j\|^2}
\]
over all 1326 pairs, finding the unique maximizing pair \((5,46)\). Integer square root bounds on the positive maximum give the comparison with \(c_{\rm dec}\).

For the root comparison, the checker traverses the unordered-pair orbits in order of their least pair and groups the 1060 contacts with raw inner product above \(0.0443\) into one parameter. The remaining 21 orbits each get one parameter. It compares every entry to the corresponding center with an additional \(10^{-60}\) allowed in either direction. This verifies the error bound uniformly for the entire parameter box. The [root verifier](../Rigidity/verify_root.py) supplies the arithmetic checks for the separate contraction argument needed to prove existence in the box. The entrywise bounds compare labeled Gram matrices. They give no coordinatewise error estimate for the approximate input.

## Reproduction

Run these commands from `submissions/HighPrecision` with Python 3.10 or newer. The first two checks require only the standard library and the adjacent Sphere52 and Rigidity data. The competition commands use the pinned local checkout. The last two commands regenerate and test a fresh copy.

~~~sh
python -IBOS check.py
python -IBOS ../Rigidity/verify_root.py
python -IBOS ../../data/repo/papers/spherical-code-angle-d24-n52/verify.py --self-test
python -IBOS ../../data/repo/papers/spherical-code-angle-d24-n52/verify.py --require-improvement witness.json
python -IBO ../../data/repo/scripts/check_witness.py spherical-code-angle-d24-n52 witness.json
python -IBOS build.py rebuilt
python -IBOS check.py rebuilt
~~~

The [exact check output](checked.json) records the numerical intervals. Python 3.10.11 regenerated both JSON files byte for byte. The SHA-256 of the witness is d8426e6cc69bb8aa528d0debbf5487e0237da0c5c9c3aba0c35fd1c521a356f1.
