# Which four numbers have to change in MountainCar?

[中文摘要](#只改哪四个数) · [Four edits, 8-page PDF](limit/Four-edits.pdf) · [Nine clocks, 13-page proof](limit/Nine-clocks.pdf) · [Offline interactive demo](limit/demo/index.html) · [Reproduce](limit/REPRODUCE.md) · [Patches and provenance](limit/upstream/README.md)

**The score looks unchanged at two decimal places.** On [Jiayi Weng’s original 2,048 EnvPool seeds](https://github.com/sail-sg/envpool/pull/458), an edit to four coefficients saves exactly one step on three starts. Both mean returns round to −97.70. Two different edits agree on every tested seed. The interesting result is knowing **where a change is necessary and when to stop searching**.

We study the first arrival time in discrete MountainCar-v0 from rest, over every initial position in $[-0.6,-0.4]$. Proofs use a stated real-arithmetic model. Simulator trials are separate.

1. **How fast could any policy be?** Read the initial position just once. Eight cuts select one of nine timed sequences of left and right thrusts. They attain the pointwise minimum against even feedback policies using arbitrary real thrusts. Eight preloaded sequences cannot match the uniform mean. We locate all 21 jumps in the optimal time and give a sharp tolerance to a single imperfect initial reading. [Proof and schedules](limit/Nine-clocks.pdf)
2. **Where can Weng’s rule improve?** The original mathematical policy is optimal on about 99.895443% of uniform starts. It loses exactly one step on three short intervals and nowhere else. A grid of 501 equally spaced starts misses all three. [Endpoint brackets](limit/records/exact_loss.json)
3. **What must an edit do?** Four small test intervals force six steering decisions. Keep the two quadratic comparisons, branch structure and actions fixed. Of the 15 possible ways to select four of the six coefficients, only two permit an everywhere optimal policy. We supply both. Any change to three or fewer leaves a uniform mean loss of at least 1/20,000 step. An early trial actually increased the number of losses on a 20,001-point grid from 21 to 148. [Proof, failed candidate and both edits](limit/Four-edits.pdf)
4. **Could either edit backfire?** For each start, both tie and neither loses to the original if identical action prefixes have identical physical updates within our error bounds. With separately chosen physical errors the order can reverse on 19 short intervals. The continuous uniform mean still improves by more than 0.001 step, even for the worst admissible error choices. This assumes exact zero initial speed and speed reading, exact clips and goal, coordinate update errors at most $10^{-10}$, observation errors at most $10^{-7}$ and quadratic evaluation errors at most $10^{-6}$. [Checks](limit/review/adjoint.py) · [Derivation in Chinese](limit/review/adjoint.md)

## Binary replay

We ran the pinned EnvPool 1.3.0 Linux wheel and the published Python evaluator. All 12,480 scored episodes reached the summit. Each of the two frozen edits produced the following results.

| Seeds, inclusive | Original return mean | Edited return mean | One step faster | Same | Slower |
|---|---:|---:|---:|---:|---:|
| 0–63 | −97.375 | −97.375 | 0 | 64 | 0 |
| 20,000,000–20,002,047 | −97.6982421875 | −97.69677734375 | 3 | 2,045 | 0 |
| 20,270,101–20,272,148 | −97.52294921875 | −97.52197265625 | 2 | 2,046 | 0 |

[All 4,160 paired seed records](limit/records/envpool.csv) · [Scores, population SD and timing](limit/records/envpool.log) · [State and action traces](limit/records/envpool-traces.json)

The first different action occurred at zero-based tick 33 for seeds 20000529 and 20001335, at tick 37 for 20001694 and 20272096, and at tick 12 for 20270746. With one binary32 spacing of uncertainty in initial position, the real-model prediction is unambiguous on all 4,160 recorded starts and agrees with all three scores per start. The trials establish no universal guarantee for a specific binary.

Run `python -B verify.py --data-only` from this directory for a quick offline check. Use `python -B verify.py --independent` for the proofs and additional checks. The latter requires a C11 compiler supporting signed 128-bit integers. To use the bilingual demo, download the HTML file and open it locally.

## 只改哪四个数

[九张时刻表的中文讲解](limit/读者指南.md) · [四个起点区间怎样锁定改动](limit/review/support-cold.md) · [误差下的逐点比较](limit/review/paired-cold.md) · [误差极值与反转区间](limit/review/adjoint.md)

翁家翌的原程序每一步都看位置和速度，用两条二次曲线决定向哪边推。在默认实数模型里，它已经有约 99.895443% 的起点做到了最快。从这里接着改，最有用的反馈是什么？

**先找出走错一步就再也追不回来的时刻。** 例如某些起点必须在第 12 个动作继续向右推。把这一步换成左推，给后续控制器完全的状态信息，甚至允许它自由调节推力大小，仍然赶不上原来的最短时间。找四小段起点，各取一个开局，就能得到六条这样的约束。它们直接排除了所有只改三个系数的方案。

设两条曲线分别是 $A+Bv+Cv^2$ 和 $D+Ev+Fv^2$。在分支、比较方式和动作不变的前提下，要从每个起点都走得最快，必须增大 $B$、减小 $C$、增大 $D$，还要增大 $E$ 或减小 $F$。两种最小改法都找到了，均通过全区间检验。证明的是哪些系数必须改，具体数值有很多组解。

原版 EnvPool 的 2,048 个测试开局中，两版改法都让 3 局各省一步。在另外 2,048 个开局中，都让 2 局各省一步。两个大样本里没有变慢的开局。若允许两次实验受到不同的动力学扰动，逐点保证就有反例。论文把数学模型、误差范围和实际运行分开报告。

## Scope and credit

SatoriYoukai organized the research. AI agents developed the arguments, experiments, software and exposition and performed separate checks. These are computer-assisted research drafts, without independent human peer review or formal proof. They build on the [earlier 104-step worst-case study](https://github.com/SatoriYoukai/heuristic-learning-studies/blob/v1.0/selected/clock/MountainCar-104.pdf) and [Weng’s published player](https://github.com/sail-sg/envpool/blob/44ad079b35ae0ea22a14ffb324f6632bf35c1033/envpool/classic_control/heuristic.py#L36-L56). We did not test how quickly an autonomous coding agent would discover these edits. This project is independent of EnvPool. The [source and development note](limit/upstream/README.md) identifies the public inputs, local modifications, restrictions on interpretation and outstanding upstream requirements.
