# NAS-Bench-201 的验证分用到了哪个集合？

[English findings](#findings) · [方法与边界](METHODS.md) · [复算命令](REPRODUCE.md) · [各文件校验值](SHA256SUMS.txt)

NAS-Bench-Suite-Zero 发布表中，CIFAR-10、CIFAR-100 和 ImageNet16-120 各有 15,625 个架构。名为 `val_accuracy` 的 **46,875 个值全部逐浮点等于这次训练的测试准确率**。把准确率换回各自集合上的正确样本数再比较分数，有 45,804 项和验证准确率不同。[逐库核验](reference/field-baseline.json)记录了输入摘要、区分规则和结果。

对固定代理指标和架构表现算相关性，明确目标为测试分后，原数值仍有解释。对每轮都要选新架构的搜索器，问题更直接。BANANAS 用该字段训练预测器，又用它挑选并报告赢家。最后用于打分的数据已经参与了选择。

## 对已发表结果有什么影响

**把验证集和测试集重新分开，BANANAS 搜索的平均报告值下降了。** 在全部 400 个历史种子上，按三项任务和三种预测器输入分成九组，平均降幅为 0.153 至 0.896 个准确率百分点。预先划分的主样本与复验各有 64 个种子，两段中九种设置的平均变化方向也都一致。方法间的相对优势是否改变，证据弱得多。

1. [NeurIPS 2022 论文图 2](https://papers.nips.cc/paper_files/paper/2022/file/b3835dd49b7d5bb062aecccc14d8a675-Paper-Datasets_and_Benchmarks.pdf#page=5)中 NAS-Bench-201 的 39 格，均能以原样本、原标签复现到印刷精度。换成验证分后，有 18 格的两位小数改变。最大绝对改变为 0.0170，三个任务中排第一的仍是 NWOT。[逐格对照](reference/figure2-recheck.csv)
2. [画图存档](https://github.com/automl/NASLib/tree/a8b3aa2decdf6bcb7e796889b6df4ca9a37089e0/plotting)中三种预测器输入、三项任务、400 个种子共 3,600 条 BANANAS 曲线。每条的前十步都可用同种子随机抽取架构、取测试分累计最大来复现。第 11 至 200 步，有 2,960 条曲线刷新过一次在整库验证分中都找不到的成绩。[核查结果](reference/search-summary.json)
3. **按验证分从头重搜。** 本次先报告预先划定的 64 个主样本种子。原标签重放的历史最佳分与公开存档前 200 步共 115,200 个数逐项吻合，比较精度为 float32。保留每批相同的候选池，改用验证分拟合和选优，最后只取被选中架构的测试分。以下列出同时使用架构编码和 13 个代理指标的结果。其他输入与逐步数据见[九种设置](Replay/reference/results/gate/absolute.csv)。

| 任务 | 原版报告值 | 按验证重搜后 | 原版减重搜，百分点 | 配对 95% 区间 |
|---|---:|---:|---:|---:|
| CIFAR-10 | 91.243% | 91.092% | +0.151 | [0.089, 0.212] |
| CIFAR-100 | 72.842% | 72.339% | +0.503 | [0.347, 0.669] |
| ImageNet16-120 | 46.861% | 45.992% | +0.870 | [0.726, 1.013] |

这一降幅在很大程度上来自最后一次选优。保留历史旧名单，仅把赢家改成按验证分挑，三项平均分就分别低了 0.173、0.455、0.889 个百分点。但旧名单曾用测试分生成，不能据此替代完整重搜。例如 CIFAR-100 的 64 个种子中，两种修法有 16 次选中不同编码，7 次的测试结果相差至少 1 个百分点。[逐组差异](Replay/reference/results/gate/rerank.csv)

**绝对成绩变化和相对排名是两个问题。** 合并两类输入相对仅用架构编码的优势，在三项任务上的改变量区间都包含零。本次主样本不足以说明两种输入的相对优劣发生稳定改变。区间只量固定基准上搜索种子的差异。完整样本计划、同分反例、重放假设和局限见[方法说明](METHODS.md)。

## 复验与相对排名

在另一批预先划定的 64 个种子中，九种设置的旧版平均值仍较高。下表沿用合并输入方式。所有差值用取整前的数计算。

| 任务 | 原版报告值 | 按验证重搜后 | 原版减重搜，百分点 | 配对 95% 区间 |
|---|---:|---:|---:|---:|
| CIFAR-10 | 91.229% | 91.045% | +0.185 | [0.120, 0.254] |
| CIFAR-100 | 72.847% | 72.388% | +0.460 | [0.332, 0.589] |
| ImageNet16-120 | 46.805% | 45.934% | +0.871 | [0.709, 1.037] |

合并两类输入相对仅用架构编码的优势，改变量在主样本分别为 +0.016、−0.088、−0.033 个百分点。复验为 −0.023、+0.045、+0.024，三项都与主样本反号，区间都包含零，Holm 调整的符号检验 p 值分别为 0.646、0.859、0.859。**未通过预定的方向复验。** 不能说用错集合已经改变了方法间的胜负，也不能说它们表现相同。[复验统计](Replay/reference/results/holdout/relative.csv)

两段共 128 个种子，原版历史最佳分的 [230,400 个核验点](Replay/reference/results/both/verify.json)全部吻合。可分别查看[主样本图](Replay/reference/results/gate/comparison.png)、[复验图](Replay/reference/results/holdout/comparison.png)和[两段合并图](Replay/reference/results/both/comparison.png)。

## 扩至全部 400 个历史种子

在两段预划样本之外，补齐了[另 271 个种子](Replay/reference/results/extension/absolute.csv)和[已用于调试的种子 9000](Replay/reference/results/calibration/per_seed.csv)。前者是方案中保留的可选扩展，后者单列。400 个种子的汇总描述原论文存档覆盖的范围，不能用作新的独立复验。

**重放**沿用原标签，核对每一步历史最高分。3,600 条曲线的前 200 步共 [720,000 个值](Replay/reference/results/all/verify.json)均与出图存档逐项相符，精度为 float32。有原始训练日志的 32 个种子还可以在原始双精度核对，[57,600 个值](Replay/reference/results/all/logs32.json)也全部相符。历史最高分无法唯一识别每个没有刷新纪录的候选。

**重搜**从第一批起用验证分拟合和选优，结束时才取赢家的测试分。合并输入的[全样本成绩](Replay/reference/results/all/absolute.csv)如下。表中的降幅按取整前的数值算得。

| 任务 | 原标签重放 | 按验证重搜后 | 降幅，百分点 | 配对 95% 区间 |
|---|---:|---:|---:|---:|
| CIFAR-10 | 91.248% | 91.077% | 0.171 | [0.147, 0.196] |
| CIFAR-100 | 72.901% | 72.418% | 0.484 | [0.431, 0.536] |
| ImageNet16-120 | 46.847% | 45.951% | 0.896 | [0.835, 0.959] |

**只重选旧名单会漏掉部分影响。** 在 3,600 条配对记录中，固定原标签重放提出的名单、只改用验证分挑赢家，与按验证分完整重搜相比，[744 次选中了不同编码，188 次测试成绩相差至少 1 个百分点](Replay/reference/results/all/rerank.csv)。即使两种修正的平均结果接近，具体选出的模型也可能不同。

**扩展中有一项需要单列。** 在 ImageNet16-120 上，纠正标签后，合并输入相对仅编码的优势缩小得更频繁。扩展 271 个种子中，58 次扩大、97 次缩小、116 次不变，去平局双侧符号检验经三项任务 Holm 调整后 p = 0.0065。[扩展分项](Replay/reference/results/extension/relative.csv)和[全体结果](Replay/reference/results/all/relative.csv)给出全部设置。400 个种子中分别为 87、136、177 次，调整后 p = 0.0038。平均优势从 +0.093 降到 +0.046 个百分点，改变量 −0.047 的配对 95% 区间为 [−0.110, +0.016]。次数与平均幅度回答的问题不同。预定留出没有通过方向复验，不能把扩展样本的频数差异解释成方法排名已逆转。

![全部 400 个种子上三项任务和三种输入的结果及相对优势变化](Replay/reference/results/all/comparison.png)

![图 2 中全部 39 个秩相关的变化](figures/figure2.png)

## Findings

For the three NAS-Bench-201 tasks in the public NAS-Bench-Suite-Zero table, all 46,875 entries called `val_accuracy` match the corresponding test endpoints exactly. The training protocol matters, especially on CIFAR-10. Its test endpoint here comes from the same 25,000-example training run as the validation score.

Recomputing the proxy correlations in Figure 2 on the validation split changes 18 of 39 printed entries, with a maximum absolute change of 0.0170. NWOT remains first on all three tasks. The historical BANANAS code uses the released labels to fit its predictor and report the incumbent. In an independent implementation, the 64-seed main cohort matches all 115,200 running-best values in the archived first 200 steps at float32 precision. Replacing the feedback and final selection criterion with validation accuracy lowers the mean reported score by 0.151, 0.503 and 0.870 percentage points respectively for the combined predictor. The changes in relative performance versus encoding alone have intervals spanning zero.

These results concern identified artifacts and fixed benchmark tables. Agreement in running maxima cannot determine every non-record proposal. The work does not establish author intent or estimate generalization to an untouched dataset. The original tables stay unchanged. [Run the label detector, generate a separate corrected cache, or replay the search](REPRODUCE.md).

Another 64 seeds were held out from the new intervention analysis. Replacing feedback and selection lowered scores by 0.185, 0.460 and 0.871 points for the combined predictor. The change in its advantage over encoding alone reversed sign in all three tasks relative to the main cohort. No task met the prespecified directional criterion. Together, 128 seeds reproduced all 230,400 historical running-best values at float32 precision.

The optional 271-seed extension plus pilot seed 9000 completes coverage of all 400 historical seeds. The published-label replay matches 720,000 running maxima at float32 precision and all 57,600 overlapping double-precision log entries. With the combined predictor, rerunning the search on validation feedback lowers mean scores by 0.171, 0.484 and 0.896 percentage points. Across all nine settings, reselecting on the original replayed proposals and rerunning the search yield different architectures in 744 of 3,600 cases. In 188 cases, their test scores differ by at least one point.

On ImageNet16-120 the advantage of combined features over encoding alone shrinks more often than it grows in the extension (97 versus 58, with 116 ties, Holm-adjusted sign-test p = 0.0065). Across all 400 seeds its mean change is −0.047 points with a paired 95% interval of [−0.110, +0.016]. The full cohort includes the original replication and the pilot. These descriptive results do not supersede the prespecified replication decision.
