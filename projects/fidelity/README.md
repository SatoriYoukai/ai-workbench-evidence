# A 2,478-vertex counterexample to Farr's conditional inequality

[Four-page note](main.pdf) · [TeX](main.tex) · [Lean theorem](kernel7/Public.lean) · [Growth theorem](kernel7/Growth.lean) · [Exact count](exact.py)

The [supplement on null symbols](threshold/) gives a sharp threshold for the 2,478-vertex example. Two integer computations check all 4,957 coefficient signs. The uniqueness proof applies to the original graph. The supplement uses a paper proof and computation, outside the Lean theorem.

Colour every vertex of a graph independently and uniformly with one of seven colours. Suppose the first five colour classes are each independent sets. Does knowing the sixth class is independent make it any less likely that the seventh is independent? **On this graph the conditional probability goes up by a factor of 1.141634569756545…**

Let $Z_i$ count colourings in which each of the first $i$ classes is independent. The ratio of the conditional joint probability to the product of the conditional probabilities is

$$R=\frac{Z_5 Z_7}{Z_6^2}.$$

The conjectured inequality is $R\leq 1$. Both examples have $R>1$.

| Uniform colours | Part sizes $(w,x,y)$ | Vertices | Edges | $R$ at scale 1, truncated |
|---|---|---:|---:|---:|
| 7 | 45, 17, 86 | 2,478 | 316,092 | 1.141634569756545149609407 |
| 12 | 2,727, 3,967, 7,028 | 249,984 | 2,682,484,602 | 94331.022888091339376504389956 |

The twelve-colour graph violates the log-concavity conjecture for the symmetric sequence $a_i=f_i f_{12-i}$ with $f_i=Z_i/12^{|V|}$ and no null symbol. In fact $a_5=a_7>94000\,a_6>0$.

## How to build the graphs

Take seven independent selector parts of size $w$ and join every two of them completely. For each pair of selector labels, add two independent parts of sizes $x,y$ and join them completely. Join the first part to the five selectors outside the pair and the second part to the two selectors inside it. Add no other edges. At scale $t$ multiply all part sizes by $t$.

For an upper bound on $Z_6$, each restricted colour can appear in at most one selector. The $8^6$ possibilities for their locations, including absence, reduce to 30 sorted occupancy patterns. A colour absent from the selectors may occur on at most one side of any pair. The choices of sides may overcount. The exact recount uses inclusion-exclusion within each pair and requires every assigned colour to occur in its selector.

## Reproduce

Use Python 3.8 or newer with the standard library. From this directory run

~~~sh
python -IBS -X utf8 verify.py
~~~

The command checks hashes, matches the printed Python certificate in the TeX source, executes it with assertions enabled, computes both ratios using [exact.py](exact.py) and checks recorded Lean diagnostics and axioms. It does not recompile Lean. Each printed interval has width $10^{-24}$ and comes from integer division.

To rebuild the proofs use Lean 4.33.1 and the pinned Mathlib revision. The cache download needs network access unless the dependencies are already present.

~~~sh
cd kernel7
lake exe cache get
lake build Farr7
lake env lean -j1 Audit.lean
lake env lean -j1 Growth.lean
~~~

The [proof map](kernel7/README.md) explains each module and how to replay from scratch. Recorded checks used direct Lean invocations with the pinned dependencies. The seven-colour theorem proves positive denominators and

$$R_t>\max\left\{\frac{1141}{1000},\frac{19}{20}\cdot2{,}000{,}000^{t-1}\right\}\qquad(t\geq1).$$

The formal proof uses zero-based colour labels. The twelve-colour bound $R_t>5039\,(18.716)^t$, the null-symbol perturbation, the exact decimal intervals and the consequences for related conjectures are outside the Lean claim.

## Scope and attribution

The question is [Kahn and Neiman, Conjecture 18, page 17](https://arxiv.org/pdf/1001.0610v1#page=17). The selector construction builds on [Li's earlier counterexample](https://hexagonmath.org/2612.04646v1), which used one million colours and three conditioning colours. Here the graph, palette and number of conditioning colours all change. The earlier result already implies failures of the three related unrestricted conjectures in [McKay's thesis](https://uwspace.uwaterloo.ca/items/cb91e13a-8147-48ef-8c53-a4bbe420d9d0). Section 5 of the note explains that implication and the additional no-null-symbol case.

Siyuan Li organized the research project. AI agents developed the parameter choices, proofs, implementation and internal cross-checks. No independent human review, priority or minimality is claimed.

