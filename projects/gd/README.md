# Smooth stationarity search in fixed dimension

These AI-generated working papers have undergone separate structural and detailed checks by AI reviewers. Human review is pending. The six-dimensional lower bound with unlimited feedback remains open.

* **[Finite lattice games for randomized stationarity search](main_s.pdf)**   [LaTeX source](main_s.tex). The conjectured constant-factor lower bound is equivalent both to a condition on finite integer boxes and to the existence of a single hard random height field. The note also relates complexities at different accuracies.
* **[全空间单轮驻点搜索的精确阶](one-batch.md)**. With one batch of exact value and gradient queries, the optimal cost in fixed dimension $d$ is $\Theta_d(\varepsilon^{-2d})$.
* **[全空间驻点搜索的轮数与总查询数](batches.md)**. For at most $k$ batches, the lower bound is $\Omega_d(\min\{k,\log D\}D^{d/k})$ with $D=\varepsilon^{-2}$. It is sharp in one dimension. For each fixed $k$, the note also gives a particular family on which one extra round permits an exact solution with $k+1$ queries.

All three notes allow randomized strategies, arbitrary real query locations and unqueried outputs. The objective is to find an $\varepsilon$-stationary point with probability at least $2/3$ on each input. The gradient Lipschitz constant and initial function gap are bounded by one. The cost is the worst-input expected total query count.

六维下，单批需 $\Theta(\varepsilon^{-12})$ 次查询，至多六批有 $\Omega(\varepsilon^{-2})$ 下界。允许无限制地使用反馈时，第一份论文给出了两种等价判据，仍需证明或否定其中一个判据。

The English PDF retains its original working-draft label. The Chinese manuscripts use public reference links and GitHub math delimiters. No claim of publication priority is made.
