# A local exclusion certificate for 52 unit vectors in dimension 24

**Result.** In a neighborhood of the public 52-point configuration credited to Henry Cohn, the best possible integer score is **44,381,046**. Here a neighborhood allows each point to move by Euclidean distance at most \(1/25000\), after a common orthogonal transformation and a relabeling. The proof below also permits embedding all points into a larger ambient dimension. It excludes the next integer score in this neighborhood. It gives no global optimality result and allows improvements too small to change the integer score.

The reference configuration comes from Henry Cohn's [online entry for 24 dimensions and 52 points](https://spherical-codes.org/code/24/52), which gives a rigorous upper bound of 0.044381045526. The copy of the [Table of spherical codes at MIT DSpace](https://dspace.mit.edu/handle/1721.1/153543) checked on 1 January 2027 still lists Vahteristo's earlier value of 1/22 for this case. After running [fetch_sources.py](../../fetch_sources.py), the local file cohn-24-52-coordinates.txt contains the [displayed decimal coordinates](https://spherical-codes.org/coordinates/24/52) read on 1 January 2027. Its SHA-256 is 4926bdd91aecf89357d93984fb9394a37f4d4362d3287d427869ab4c1fd7a1c0. The configuration used as the reference has each row normalized to length one. The site's attribution dates the configuration to 2026. The exact day of posting is unconfirmed. The [earlier BeatArXiv submission](https://github.com/beatarxiv/beatarxiv/pull/216) also reports a continuous value around 0.0443810455 and records a rational certificate at 44,381,134. We make no claim about the priority or equivalence of the two configurations.

## Exact upper certificate

For unit vectors \(y_i\), write \(c(Y)=\max_{i<j}\langle y_i,y_j\rangle\). The score is \(\lceil10^9 c(Y)\rceil\). The raw decimal rows \(x_i\) are rational. Squaring nonnegative normalized inner products and comparing rational numbers shows that the maximum occurs at the zero-based pair \((5,46)\) and is between 0.044381045 and 0.044381046.

The project's verifier requires a rational Gram matrix with a common denominator. For that purpose [round_vectors.py](round_vectors.py) applies six common Householder reflections with integer normal vectors, using exact rational arithmetic. This moves the almost-axis-aligned rows into a generic orientation. It then multiplies all coordinates by \(M=33\,000\,000\,000\) and rounds them. For each resulting row \(p\), choose small integer corrections \(b\) by matching partial sums of
\[
  \sum_{j=1}^{24} (2p_j b_j+b_j^2)=M^2-\sum_{j=1}^{24}p_j^2.
\]
The first 22 corrections come from \(\{-1,0,1\}\). The final two are tested in expanding squares. No correction beyond magnitude two was needed on the pinned data. The [52 integer rows](vectors.json) each have norm \(M\). They yield [witness.json](witness.json) with maximum inner product
\[
  \frac{48\,330\,958\,707\,838\,043\,238}{1\,089\,000\,000\,000\,000\,000\,000}.
\]
[verify_witness.py](verify_witness.py) reconstructs the entire Gram matrix, checks the row lengths, compares all 1326 pairs, and bounds the Euclidean displacement from the reflected normalized source by \(3.01\cdot10^{-10}\) per point. The original unrounded configuration is strictly better before scoring. Both receive 44,381,046 ticks. The exact rounding recovers 88 ticks relative to the project record at [c16b721](https://github.com/beatarxiv/beatarxiv/tree/c16b7217db12605cf99a47e90eb01ac972947a61), as shown in [official.json](official.json). This is a literature recovery.

## A lower bound for every nearby configuration

Let \(X\) be the unnormalized rational matrix of decimal rows. Each \(|\|x_i\|^2-1|\le 10^{-12}\) by exact arithmetic, so the distance from a raw row to its unit normalization is at most \(10^{-12}\). After aligning a competing configuration to the reference, put \(z_i=y_i-x_i\). For a configuration in the stated neighborhood we have
\[
  \|z_i\|\le \rho=\frac{1}{25000}+10^{-12}.
\]
The certificate [stress.json](stress.json) supplies a symmetric matrix \(W=(w_{ij})\) with zero diagonal, 1060 positive unordered weights and the remaining weights zero. It also supplies nonnegative vectors \(\ell\) and \(u\). Their file names are "normal" and "diagonal" within the JSON object. Define
\[
 T=\sum_{i<j} w_{ij},\qquad
 R_i=\sum_j w_{ij}x_j-\ell_i x_i,\qquad S=W+\operatorname{diag}(u).
\]
All data are integers apart from the input coordinates. The key check is \(S\succ0\). The checker computes its 52 leading principal minors by fraction-free symmetric elimination and verifies strict positivity and exact divisions at every step.

For each \(i\), twice \(x_i\cdot z_i\) equals \(1-\|x_i\|^2-\|z_i\|^2\). Expanding the weighted sum over pairs therefore gives the identity
\[
\begin{split}
\sum_{i<j} w_{ij} y_i\cdot y_j
  ={}&\sum_{i<j}w_{ij}x_i\cdot x_j
  +\tfrac12\sum_i\ell_i(1-\|x_i\|^2)
  +\sum_i R_i\cdot z_i \\
  &+\tfrac12\operatorname{tr}(Z^\top S Z)
  -\tfrac12\sum_i(\ell_i+u_i)\|z_i\|^2 .
\end{split}
\]
The trace is nonnegative. The residual term is bounded below by \(-\rho\sum_i\|R_i\|_1\) since each coordinate of \(z_i\) has absolute value at most \(\rho\). The weighted mean of the left side is at most the largest pairwise inner product. This proves
\[
 c(Y)\ge A-B\rho-C\rho^2,
 \quad A=\frac{2\sum_{i<j}w_{ij}x_i\cdot x_j+\sum_i\ell_i(1-\|x_i\|^2)}{2T},
 \quad B=\frac{\sum_i\|R_i\|_1}{T},
 \quad C=\frac{\sum_i(\ell_i+u_i)}{2T}.
\]
[verify_stress.py](verify_stress.py) computes all three coefficients exactly. The rational lower bound, rounded down to 16 places, is **0.0443810450011238**, strictly greater than 0.044381045. The precise fractions and positive margin are in [checked.json](checked.json). This proves the claimed integer threshold. No inference about an exact local minimum of the real-valued objective is required.

## Finding and replaying the certificate

[find_stress.py](find_stress.py) generates numerical candidates. It forms the differential of each near-contact inner product in the tangent spaces of the spheres. On the pinned input, projecting the vector of ones onto the numerically estimated left nullspace (singular values below \(10^{-10}\)) produced positive weights. A log-barrier optimization then seeks a small diagonal with \(W+\operatorname{diag}(u)\) positive definite. The radial multipliers are rounded estimates of \(x_i\cdot\sum_j w_{ij}x_j\). The proof uses only the integer data and exact inequalities. Different numerical libraries may generate different valid candidates.

From this folder the two proof checks require Python 3.10+ and only its standard library. The last two commands use a local unmodified BeatArXiv checkout.

~~~sh
python -IBOS verify_witness.py
python -IBOS verify_stress.py
python -IBO ../../data/repo/papers/spherical-code-angle-d24-n52/verify.py --self-test
python -IBO ../../data/repo/scripts/check_witness.py spherical-code-angle-d24-n52 witness.json
~~~

To regenerate candidate data in a separate, existing directory, use NumPy and run "python -IB round_vectors.py OUTPUT_DIR" and "python -IB find_stress.py OUTPUT_DIR/stress.json". To check a new stress, pass its path to verify_stress.py. The numerical search does not certify anything on its own.
