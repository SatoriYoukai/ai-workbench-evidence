# SiLU training across widths

Can training start with the same scores and local rates of change, yet end with different margins? For two oppositely labelled unit inputs at a fixed acute angle, the [matched-kernel note](matched.pdf) constructs such pairs at sufficiently large finite width. At initialization both networks agree on the training scores, input gradients and layerwise neural tangent kernels, for SiLU and for the same weights evaluated with ReLU. Under SiLU training both losses vanish. One normalized margin tends to zero and the other reaches the unit-norm ReLU optimum.

The results concern fully trained, bias-free classifiers with a linear readout. The training rules are gradient flow and full-batch gradient descent with positive bounded steps of divergent sum, for mean exponential or logistic loss. The normalization divides the smallest signed training score by the parameter norm raised to the network depth, including the readout.

[中文导读](先读我.md) · [主稿导读](主稿导读.md) · [复算](复算.md)

## Where to start

| Question | Research draft |
|---|---|
| How many limits can arise as widths change? | [Main paper](paper.pdf), §§2–5. With fixed samples and depth, one finite set of candidate margins works for all finite widths. Compression keeps forward and backward Gram matrices. For two opposite labels with at least two hidden layers, every positive limiting margin at diverging norm is globally optimal. |
| How can a positive branch persist after widening? | [Main paper](paper.pdf), §6. A prescribed four-input family has an open optimal basin even under asymmetric perturbations. |
| Can small networks show both outcomes? | [Orthogonal inputs](boundary.pdf). At every width from two onward, the norm and both signed scores under each activation can agree at initialization. |
| What if the minimum initial ReLU score grows linearly in the norm? | [Two inputs at 60 degrees](linear.pdf) and [matching kernels at any fixed acute angle](matched.pdf). Read the first note for the estimates used by the second. |

The five numerical checks use Python, NumPy, SciPy and mpmath. Run these commands from this directory.

~~~sh
python -IB -X utf8 recheck.py
python -IB -X utf8 verify_pairs.py
~~~

Open [paired.html](paired.html) and [index.html](index.html) locally after downloading. The small orthogonal examples match scores, with no kernel constraint. The high-precision kernel check uses formal multiplicities of 10^120 and evaluates only initialization. No practical width bound follows from it. The trajectory examples stop at finite radius.

## Status and dependencies

These AI-generated research drafts underwent separate AI reviews of structure and detail. Human peer review and priority are unconfirmed. The public copies replace names and titles of unpublished precursor notes with descriptive bibliography entries. The mathematical text, scripts and data are unchanged.

The unpublished precursors are not included. In particular, the sufficient upper bounds used for the exact threshold infima in the [orthogonal note](boundary.pdf) come from its reference [1]. The existence of the earlier matched four-point zero branch, discussed after Theorem 6.3 of the [main paper](paper.pdf), also relies on an unpublished precursor. The positive family and its stability are proved in §6. The [linear](linear.pdf) and [matched](matched.pdf) constructions use the training and two-input results of the included main paper.

TeX sources are in [source](source). Compile each main.tex in its own directory with Tectonic or XeLaTeX.
