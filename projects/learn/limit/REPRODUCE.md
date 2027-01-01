# Reproduce the MountainCar results

Run from the directory containing [verify.py](../verify.py). Keep `limit` and `cover/study` together. A Python 3.10 or newer interpreter and the standard library suffice to check the data. The full proof also requires a C11 compiler with signed `__int128`. Run with assertions enabled. No external source files, simulator or network connection are needed for the mathematical checks.

```sh
python -B verify.py --data-only
python -B verify.py --independent
```

The first command recomputes panel counts and scores, checks all seed pairs against the reported real-model thresholds, and checks the selected trace summaries. It does not replay a simulator. The second command also builds both C programs in a temporary directory, reproduces their outputs, regenerates 13 numerical records, and runs nine additional checks. With no options the script omits the nine additional checks. For Clang append `--cc clang`, or use `--cc zig cc` for Zig. There is also `--bins DIR` to supply already compiled `extreme` and `necessary` binaries. We ran the checks serially under Python 3.12 with the two programs compiled by Zig. The verifier compares all CSV rows, ignoring line endings, and all JSON values.

## Proof map

[The main paper](Nine-clocks.pdf) defines the model, derives the switch and endpoint bounds, gives the rule and proves the sensor threshold. The [companion](Four-edits.pdf) asks which changes to Weng's existing player suffice. Both are computer-assisted. The source files are [Nine-clocks.tex](Nine-clocks.tex) and [Four-edits.tex](Four-edits.tex), each built with Tectonic 0.17.0. The interactive [HTML file](demo/index.html) is self-contained. Its moving trajectories are illustrations. The proofs use the separate interval programs.

| Question | Program and inputs | Checked output |
|---|---|---|
| Could any real-valued policy arrive earlier? | [extreme.c](src/extreme.c), [bands.txt](records/bands.txt) | [91 signed bounds](records/verified.csv) |
| Where does the minimum drop by one? | [critical.py](src/critical.py) | [21 brackets](records/roots.json) |
| Do all nine schedules work everywhere? | [optimal.py](src/optimal.py) | [Coverage](records/optimal.json) |
| How accurate must the first reading be? | [observation.py](src/observation.py) | [Critical radius](records/observation.json) |
| Which starts withstand per-step noise? | [robust.py](src/robust.py) | [Clock bounds](records/robust.json) |
| Where is the original rule suboptimal? | [envpool_guard.py](../cover/study/envpool_guard.py), [comparison.py](src/comparison.py), [exact_loss.py](src/exact_loss.py) | [Exact loss intervals](records/exact_loss.json) |
| Which three smaller windows give robust witnesses? | [switches.py](src/switches.py) | [Windows](records/switches.json) |
| Is every start covered after either edit? | [edited.py](src/edited.py) | [First](records/edited.json), [second](records/edited_alt.json) |
| Which wrong actions are irrecoverable? | [necessary.c](src/necessary.c), [cases.txt](records/cases.txt), [conditions.py](src/conditions.py) | [17,643 families](records/necessary.csv), [six constraints](records/conditions.json) |
| Could the new policy ever take longer? | [paired.py](src/paired.py), [paired_cold.py](review/paired_cold.py), [adjoint.py](review/adjoint.py) | [446 boxes](records/paired.json), [19 reversal intervals and sharp mean bounds](review/adjoint.md) |

The C programs use position and velocity units of $10^{-15}$. In `verified.csv` the columns are lower and upper start, horizon, coordinate, sign, strict threshold, certified upper value, step of that bound, families, leaves, maximum split depth, propagation steps and status. The last three rows begin at the wall. In `necessary.csv` the first six fields repeat the test input $T,a,b,k,l,h$, followed by families, free endpoint bound, leaves, depth, propagation steps and status. The Python proof coordinates use $10^{-18}$ unless stated otherwise. Rows in [roots.json](records/roots.json) begin with $T,a,b,L_T,H_T$. In [exact_loss.json](records/exact_loss.json), each row contains the optimal time, brackets for left and right endpoints, then the optimal and original switch pairs near the loss. Include the left endpoint, exclude the right. The two [guard](../cover/study/envpool_guard.py) runs use 29 bits with `--nominal` and 20 with errors. Their records are [nominal](records/nominal_envpool.json) and [perturbed](../cover/study/tight_envpool.json). Both share the integer kernel in [continuous.py](../cover/study/continuous.py).

For the extra checks, [sharp_upper.py](review/sharp_upper.py) checks the upper construction conditional on the root brackets, [observation_cold.py](review/observation_cold.py) checks the sensor result, [gap_check.py](review/gap_check.py) and [gap_windows.py](review/gap_windows.py) reconstruct the comparison, and [four_check.py](review/four_check.py) runs twice. [support_cold.py](review/support_cold.py) recomputes the four intervals without using the root table to exclude earlier arrivals. The paired checks include a second forward propagation and a sign check on the true derivatives. For endpoint brackets use `python -BS limit/review/adjoint.py --bands`. Some checkers share prior mathematical statements or numerical kernels. The entire proof has not been formalized. Hashes in the review notes refer to the original file line endings.

## Optional binary replays

These are separate from the proofs. The public repository does not bundle EnvPool, Gymnasium or upstream Python snapshots. Give the programs two source directories. Their required files are

| Directory | Required files |
|---|---|
| `PR` at [44ad079b35ae0ea22a14ffb324f6632bf35c1033](https://github.com/sail-sg/envpool/tree/44ad079b35ae0ea22a14ffb324f6632bf35c1033) | [envpool/heuristic.py](https://github.com/sail-sg/envpool/blob/44ad079b35ae0ea22a14ffb324f6632bf35c1033/envpool/heuristic.py) and [envpool/classic_control/heuristic.py](https://github.com/sail-sg/envpool/blob/44ad079b35ae0ea22a14ffb324f6632bf35c1033/envpool/classic_control/heuristic.py) |
| `HEAD` at [3baecd0ce50c0e9b1664b4a9e291ed0c8e68dd74](https://github.com/sail-sg/envpool/tree/3baecd0ce50c0e9b1664b4a9e291ed0c8e68dd74) | [envpool/classic_control/heuristic.py](https://github.com/sail-sg/envpool/blob/3baecd0ce50c0e9b1664b4a9e291ed0c8e68dd74/envpool/classic_control/heuristic.py) |

[inputs.py](upstream/inputs.py) checks the normalized hashes before loading code. It applies and reverses the two patches in temporary directories. Git must be installed. The decision method on the newer source tree is checked for equality of the Python syntax tree with the PR method. The [license and source note](upstream/README.md) describes influences on development and outstanding upstream requirements.

### EnvPool

Use a fresh Linux x86-64 Python 3.12 environment. The exact versions used here were Python 3.12.16, glibc 2.35, EnvPool 1.3.0, NumPy 2.3.5, Gymnasium 1.3.0, dm-env 2.0 and optree 0.20.0. The engine wheel was `envpool-1.3.0-cp312-cp312-manylinux_2_28_x86_64.whl`. Our installation only supplied the assets required for imports and the Classic Control task. This included the MyoSuite metadata in envpool-assets-mujoco-large 0.5.0. No ROMs were used. A normal full installation may also be used. The first import can require the system EGL and OpenGL libraries.

```sh
python -B limit/upstream/replay.py --pr PR --head HEAD --out local.csv
python -B limit/upstream/scorecheck.py local.csv
python -B limit/upstream/trace.py --pr PR --head HEAD --out trace-local.json
```

[replay.py](upstream/replay.py) uses the original evaluator, with a recorder for the initial observations. Scores are for one episode per seed, in batches of up to 32 and up to four native worker threads. [envpool.csv](records/envpool.csv) contains full episode lengths and outcomes, with the observed initial position in hexadecimal. Compare every field with `local.csv`, allowing line-ending differences. [scorecheck.py](upstream/scorecheck.py) checks both the seed list and all nominal predictions with a full binary32 spacing of input uncertainty. It does not prove the engine’s update-error envelope.

[trace.py](upstream/trace.py) deliberately uses the archived seed list and scores to select the five changes, four pairs with the same first observation and one start close to a root. This diagnostic replays those 14 seeds and duplicates the first in each batch. It also plays the EnvPool actions through Gymnasium. In test builds it uses the alignment field for this comparison only. The published wheel had no such field. We therefore synchronized the public float32 initial position and used zero velocity. In [the log](records/envpool-traces.log) `aligned 0` means zero hidden initial positions were supplied. All 42 comparisons have matching terminal steps and an absolute observation difference below $1.2\times10^{-7}$. They are approximate comparisons. The diagnostic and duplicated seed do not enter either scored panel. [Trace data](records/envpool-traces.json) include observations in hexadecimal, action codes 0 and 2, end flags and maximum absolute discrepancies.

### Gymnasium

For the separate targeted runs we used Windows x86-64, Python 3.12, NumPy 1.26.4 and Gymnasium 1.3.0. The second command also needs the pinned files and Git. The first has no EnvPool dependency.

```sh
python -B limit/src/witnesses.py witnesses-local.json
python -B limit/upstream/gym_cases.py --pr PR --head HEAD --out gym-local.json
```

[witnesses.json](records/witnesses.json) compares the original rule with the clocks on three diagnostic starts chosen by reset position alone. [gym_cases.json](records/gym_cases.json) compares the original with both edited methods on the four forcing intervals. The first seed 66633 is the first match for the added test interval. The other three are inherited from the first experiment. These targeted trajectories are not random estimates of improvement. Gymnasium and EnvPool map the same integer to different starts. Keep the two panels separate.
