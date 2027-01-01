# A spherical code, rectangle-free boards and deep holes

Three lines of research with proofs, executable checks and examples. The first two started from the same 52-point configuration. Looking at its most negative inner products reveals a finite incidence geometry. [A short account in Chinese](submissions/Incidence/bridge.md) follows that connection.

| Question | Result | Read first |
| --- | --- | --- |
| How far can 52 points in dimension 24 move without improving the maximum inner product? | The exact code is the unique minimizer, up to isometries and labeling, within a maximum pointwise distance of **1/900** from the normalized reference data. | [Main paper](submissions/Rigidity/rigidity.pdf) · [Stronger estimate](submissions/Stronger/stronger.pdf) · [Radius 1/900](submissions/Capped/capped.pdf) |
| How many marks fit on a 26 by 40 board without forming a rectangle? | **180**. This implies at most **264** on a 40 by 40 board. | [Proof](submissions/Incidence/incidence.pdf) · [Extensions](submissions/Incidence/extensions.pdf) |
| If the specified 25 by 40 board with 175 marks must stay in place, how many marks fit after appending up to 31 rows? | The exact values include **305** at 55 rows and **307** at 56 rows. These bounds require the fixed block. | [Four-page proof](submissions/Incidence/fixed-core/fixed-core.pdf) · [Seven explicit boards](submissions/Incidence/fixed-core/) |
| How much solid material is needed to enclose deep cavities? | An exact minimum and a criterion for uniqueness in every dimension at least two, for arbitrary positive integral wall thickness and prescribed inner cube size. | [Proof](submissions/DeepHoles/deep_holes.pdf) · [Construction](submissions/DeepHoles/code/README.md) |

Open [the contact matrix and deep-hole explorer](submissions/Explore.html) or [the rectangle-free board explorer](submissions/Incidence/explore.html) locally in a browser. Both work offline and have Chinese labels. The papers are in English. Each PDF has a LaTeX source next to it.

## Run the checks

Use Python 3.10 or newer. Start in the directory containing this file. The board and cavity checks use only the standard library and need no downloads.

~~~sh
python verify.py --discrete
~~~

For all the checks, install NumPy in the active Python environment. Fetch the two numerical inputs once. The verification itself runs offline.

~~~sh
python -m pip install numpy
python fetch_sources.py
python verify.py
~~~

For the spherical code alone, use `python fetch_sources.py --cohn-only` followed by `python verify.py --sphere`. The second input is used only for the comparison with the earlier rational matrix and the four-way incidence check. The scripts verify finite calculations. The proofs explain how those calculations imply the theorems.

The [fetch script](fetch_sources.py) accepts existing copies with the expected SHA-256 digests. It checks newly downloaded data before writing and never overwrites an existing file. To prepare an offline copy on another computer, transfer this directory after running the fetch script, including these two files.

| Source | Local file |
| --- | --- |
| Henry Cohn, [Table of spherical codes](https://dspace.mit.edu/handle/1721.1/153543), [online coordinates for dimension 24 and 52 points](https://spherical-codes.org/coordinates/24/52), retrieved 1 January 2027 | `submissions/Sphere52/cohn-24-52-coordinates.txt` |
| queelius, [BeatArXiv PR 216](https://github.com/beatarxiv/beatarxiv/pull/216), [pinned rational Gram matrix](https://github.com/beatarxiv/beatarxiv/blob/c16b7217db12605cf99a47e90eb01ac972947a61/papers/spherical-code-angle-d24-n52/submissions/queelius_44381134.json) | `data/repo/papers/spherical-code-angle-d24-n52/submissions/queelius_44381134.json` |

Keep original file bytes when copying the inputs and certificates. Both online sources are external to this distribution. The coordinate endpoint can change. The SHA-256 checks reject a different version.

## The exact code and its neighborhood

The [main proof](submissions/Rigidity/rigidity.pdf) reconstructs a rank-24 Gram matrix by certifying a root of 22 equations. Exactly 1,060 pairs share its largest off-diagonal entry, about 0.04438104552552154947. The [symmetry calculation](submissions/Symmetry/NOTE.md) identifies the full group of order 40. Competitors can have any symmetry or contact pattern.

Let *t* be that maximum and *d* the least Frobenius distance to the exact configuration over all orthogonal transformations and relabelings. The [final supplement](submissions/Capped/capped.pdf) bounds a competitor’s maximum from below by *t* + *b d*. Each radius in the table is a sufficient bound on the maximum Euclidean displacement of any point from the normalized [Cohn coordinates](https://spherical-codes.org/code/24/52), after a common alignment and relabeling.

| Radius | Proven coefficient *b* |
| --- | --- |
| 1/4000 | 0.000019 |
| 1/1800 | 0.000012 |
| 1/1000 | 0.000003 |
| 1/900 | 0.000001 |

The [integer checks](submissions/Rigidity/curvature.py) use floating point to suggest factors. Integer residual bounds certify positivity. The large matrices need NumPy. The [root check](submissions/Rigidity/verify_root.py) uses only the standard library. Regenerating candidate data with [refine.py](submissions/Rigidity/refine.py) optionally uses mpmath.

[Two rational constructions](submissions/Sphere52/NOTE.md) and [a higher-precision construction](submissions/HighPrecision/NOTE.md) share the integer score **44,381,046** with Cohn’s public configuration. The higher-precision Gram entries differ from the certified root by less than 2.314 × 10⁻²⁷. The score improves on 44,381,134 in the [pinned BeatArXiv repository](https://github.com/beatarxiv/beatarxiv/tree/c16b7217db12605cf99a47e90eb01ac972947a61). It makes no improvement at this scoring precision over Cohn’s published coordinates. Global optimality remains open.

## The 40 by 40 corollary

A rectangle consists of the four corners in any two distinct rows and columns. Sort the 40 rows by decreasing weight. By [Theorem 1](submissions/Incidence/incidence.pdf), the first 26 have at most 180 marks in total. The 26th row therefore has at most ⌊180/26⌋ = 6. Each of the last 14 rows has at most six as well. The board has at most **180 + 14 × 6 = 264** marks. For comparison, [the earlier formal bound](https://github.com/daniel-munro/leaps-in-bounds/blob/7c96bcf6f46e820d05b8f51c9a97bb727fdd3ba6/formal/LeapsInBounds/Proofs/ZarankiewiczUpper.lean#L622-L623) is 265. This corollary is a deduction on paper. No Lean certificate or leaderboard acceptance is claimed.

The [extension theorem](submissions/Incidence/extensions.pdf) imposes an extra condition. If 25 of the rows retain a 175-mark core, the largest 40 by 40 board has **250** marks, with two inequivalent symmetric representatives. The 26 by 40 classification also concerns extensions of that core. Other 180-mark boards could exist.

## Deep holes of arbitrary shape

A counted cavity must contain a grid cube of the prescribed side. Its distance in the maximum norm to every other empty component, including the exterior, must be at least one more than the wall thickness. Extra cavities are allowed. The minimum includes irregular cavities in the comparison. A minimizer can always be built from cubical cavities.

For example, five unit cavities with one layer of wall in three dimensions require exactly **88** occupied cells and admit different minimizing shapes. Eight require **117**, with a unique minimizer up to translation, axis permutation and reflection. The paper also treats finite packings of parallel cubes enlarged about their centers.

[Sample runs](submissions/DeepHoles/code/RUN.md) include the planar 44-cell and 100-cell cases. They match the earlier scores of 9 and 25. The statements for all dimensions rely on the proof.

## Provenance and optional benchmark replay

Gemini 4 Neon identified the finite geometry and symmetries behind the earlier rational matrix and produced [a rational witness](submissions/Sphere52/witness_44381046.json). Codex developed the exact-root and local-optimality arguments, the subsequent combinatorial proofs and the checks. These AI-assisted notes have undergone independent AI checks. Human peer review and priority are unconfirmed.

For optional comparisons, the commands in the individual notes that mention `data/repo` assume a separate trusted BeatArXiv checkout at commit `c16b7217db12605cf99a47e90eb01ac972947a61`. Prepare it at that path before fetching the numerical inputs, or give the benchmark scripts paths to your own checkout. The standalone checks above require no external verifier code.
