# Two local MountainCar diffs

[Edit 1](four.patch) · [Edit 2](alternate.patch) · [Four necessary changes](../Four-edits.pdf) · [Paired scores](../records/envpool.csv) · [Replay instructions](../REPRODUCE.md)

These are alternatives against the same file. Apply only one, on a disposable clean copy of EnvPool commit [3baecd0ce50c0e9b1664b4a9e291ed0c8e68dd74](https://github.com/sail-sg/envpool/commit/3baecd0ce50c0e9b1664b4a9e291ed0c8e68dd74). Each changes four coefficient literals on [two lines](https://github.com/sail-sg/envpool/blob/3baecd0ce50c0e9b1664b4a9e291ed0c8e68dd74/envpool/classic_control/heuristic.py#L83-L91). Both leave the velocity split, the two additional gates, the strict and weak comparisons, and the action pair intact. The continuous-control subclass supplies its own action method.

```sh
git -c core.autocrlf=false apply --check --whitespace=error /path/to/four.patch
git -c core.autocrlf=false apply --whitespace=error /path/to/four.patch
```

The reproduction scripts apply each diff in a temporary directory and verify its reverse. They check hashes after converting CRLF to LF. The input and two results are

| Snapshot | SHA-256 of envpool/classic_control/heuristic.py |
|---|---|
| Unmodified | `c364a9eb0acfa4ea0f2f920f9fadff3f0fac515637c152b2c2688a2757272237` |
| Edit 1 | `099a6eed651761527beaf40e170c2c44174c213a8d8e0eba0ad3e22f7c1da41f` |
| Edit 2 | `54195f8f670e958949a867f3f9bec7b5b762b6ee6ce2cbf132aaccca405aade0` |

## What changed and why

[Jiayi Weng’s PR 458](https://github.com/sail-sg/envpool/pull/458) supplied the player, observations, two quadratics, gate structure, initial coefficients, published comparison and test protocol. The edit directly adapts that solution. We used the [earlier 104-step study](https://github.com/SatoriYoukai/heuristic-learning-studies/blob/v1.0/selected/clock/MountainCar-104.pdf) for the clock family, all-control extremal argument and interval method. We consulted the [public Gymnasium dynamics](https://github.com/Farama-Foundation/Gymnasium/blob/v1.3.0/gymnasium/envs/classic_control/mountain_car.py), [EnvPool engine](https://github.com/sail-sg/envpool/blob/912890e1d962e65e6bc384d0ba3268ea44ebeca9/envpool/classic_control/mountain_car.h), registration, evaluator and tests to establish the model, scoring, observation precision and replay conventions. Section references and other intellectual precedents appear in the [companion proof](../Nine-clocks.pdf).

The fitted labels came from optimal model trajectories near the 21 deadlines. We tried linear programs, fixed-coefficient variants and rounded candidates. The initial positive-velocity intercept change created many losses near −0.475, motivating restoration of the original intercept. [Exploratory code](../../pilots/README.md) records this particular failure. Both final candidates were checked across the continuous reset interval. The proof of necessity was developed during verification. Search used the model and existing solution. This research does not claim discovery from raw play alone.

The [neighboring tests](https://github.com/sail-sg/envpool/blob/44ad079b35ae0ea22a14ffb324f6632bf35c1033/envpool/classic_control/classic_control_test.py) informed the 64-seed check, duplicate test and Gymnasium comparison. They use hidden initial position for alignment in a test build. The wheel here exposed only the public reset observation for that replay. Policies receive public observations and step only, and ignore the step. Routing and reset logging stay outside the decision method. No seed or hidden state is passed to the player. Historical and additional seed panels were run after the two candidates were fixed.

## Status and upstream conditions

The original score was remeasured from the first episode of each slot. [Raw output](../records/envpool.log) includes population SD and local timing on a single logical CPU. These times include batch creation and the reset logger. They do not compare computational efficiency. The published and additional panels are reported separately. A separate [trajectory audit](../records/envpool-traces.log) checks the observed differences. No leaderboard or benchmark result is being replaced.

This is a research artifact. No upstream submission, issue or endorsement is implied. The [upstream agent guide](https://github.com/sail-sg/envpool/blob/3baecd0ce50c0e9b1664b4a9e291ed0c8e68dd74/AGENTS.md#L352-L379) introduces itself as guidance for new families and separately addresses replacing players. It restricts hints, source-based development and offline parameter choices, and calls for disclosing prior solutions. Our study examined the existing solution and implementation sources. We cannot assert compliance with an independent-play-only development requirement. It also has no exhaustive floating-point optimality result, 100-iteration plateau study, platform-wide CI checks, fresh upstream release testing or reviewer video. The local checks here do not settle those requirements. See the [upstream contribution guide](https://github.com/sail-sg/envpool/blob/3baecd0ce50c0e9b1664b4a9e291ed0c8e68dd74/CONTRIBUTING.md) and [PR template](https://github.com/sail-sg/envpool/blob/3baecd0ce50c0e9b1664b4a9e291ed0c8e68dd74/.github/PULL_REQUEST_TEMPLATE.md).

## Third-party notices

The two patch files contain original and modified excerpts from EnvPool. **Copyright 2026 Garena Online Private Limited.** The source is [licensed under Apache License 2.0](EnvPool-LICENSE). This project changed the four coefficients indicated by each diff. Retain the source copyright, license and change attribution when redistributing the excerpts. The license file here belongs to EnvPool. It grants no general license for unrelated work in this collection.

Gymnasium, NumPy, SciPy and EnvPool are separately obtained tools. The scripts require the user to provide the three pinned source files for binary replay. Full third-party source trees, third-party papers, executable dependencies and model sessions are excluded.
