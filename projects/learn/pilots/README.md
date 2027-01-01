# Candidate search, including a failure

These calculations explain the search reported on page 8 of [Four edits](../limit/Four-edits.pdf). They are explorations in floating-point arithmetic. The separate [interval certificates](../limit/REPRODUCE.md) support the mathematical results. No Gymnasium or EnvPool scores are inferred from the grids.

- [edit.py](edit.py) uses rounded nominal transition points and the actions of their optimal clocks. It fits a polynomial by maximizing margin in an elementary linear program. [Output](edit.log)
- [measure.py](measure.py) tries rounded parameters on an equally spaced grid of 20,001 starts. The original policy misses the nominal target 21 times. The first altered pair misses 148 times. The script prints contiguous ranges of misses. Its exploration assumes free dynamics for 104 steps. A run still unfinished is marked 200. This shortcut is unsuitable for proving deadlines. [Output](measure2.log)
- [literals.py](literals.py) tries small sets of free coefficients in the same linear program. [Output](literals.log)
- [four.py](four.py) keeps the original intercept in the first curve and tries six second curves on 30,001 starts. Five pass this screen. Two are used in the full interval tests. [Output](four.log)

To repeat the exploratory route, run each Python script in that order with NumPy and SciPy installed. Solver tie-breaking and floating-point details may vary. Set BLAS and OpenMP thread counts to one. The figures in the log use units of position and velocity, zero-based switch indices, and a one-based number of steps. The scripts illustrate one discovery path. They do not count every candidate ever considered, price the discovery effort or establish comparative learning speed.
