# 两个版本换个顺序，AI 还会选同一个吗？

6 个开源项目、32 个语言地区代码、89 种项目与语言组合，共 2,583 条已经过筛选的译文修改建议。把现译和改译的顺序反过来再评一次，2,499 条在两次评审中都选中了改译。**这是模型对候选的偏好。没有母语审校或维护者采纳记录，无法据此估计改译的正确率。**

本次实验与上级目录中 183 项修改建议分别统计，两个数字不能相加。候选已经过同类模型的多轮筛选，生成和评审可能共享相同偏好。结果也不能外推到未经筛选的词条。

## 两次选择如何对读

先按项目与语言分配初始顺序，用不同编号隐藏哪个是现译。第二轮颠倒顺序、重新组卷，独立评审。判定分为选 A、选 B、两者均准确、两者均有实质错误、无法判断。解开位置标签后，两轮结果如下。

| 两轮判定 | 条数 |
| --- | ---: |
| 都选改译 | 2,499 |
| 都选现译 | 4 |
| 都认为两个版本准确 | 1 |
| 都认为两个版本有实质错误 | 0 |
| 都无法判断 | 36 |
| 两轮不一致 | 43 |
| 合计 | 2,583 |

两轮不一致的 43 条中，只有 2 条每轮都选同一个位置，因而在现译和改译之间完全反转。其余 41 条有一轮没选出较好版本。仅靠这两轮不能将所有分歧归因于排列顺序。

## 同文对照触发了事前警报

200 份评审任务中混入 582 次同文对照，两侧均为同一份现译或同一份改译。事先设定的警戒线是超过 5% 未判为 `equal`。实测有 219 次，占 **37.63%**。保留这一警报。

| 两侧完全相同 | 总数 | 都准确 | 都有实质错误 | 无法判断 | 单选一侧 |
| --- | ---: | ---: | ---: | ---: | ---: |
| 重复现译 | 287 | 72 | 215 | 0 | 0 |
| 重复改译 | 295 | 291 | 1 | 3 | 0 |
| 合计 | 582 | 363 | 216 | 3 | 0 |

警戒线和评分规则不完全匹配。`equal` 要求两份都准确。如果一句错误译文被复制两次，判为「两者都有实质错误」也符合规则。没有一次同文对照单选一侧。37.63% 不能当成误判率。现译和改译的对照结果相差很大，仍需独立读者检查是否存在同类模型的系统偏好。

## 复算

使用 Python 3.11 或更新版本，在本目录执行 `python -IBS -X utf8 verify.py`。无需网络或外部依赖。[逐项投票](votes.csv)记录两个顺序、原始选择和还原后的标签。[对照表](controls.csv)记录重复的是现译还是改译。[汇总](summary.json)保留所有分组和零计数。表中 `target` 表示现译，`fix` 表示改译，`id` 用作语言代码时表示印尼语。

复算器从两份 CSV 重算选择结果和分组计数。任务完成数来自实验记录，公开包只检查该字段的内部一致性。没有收录译文、模型解释和内部日志，读者无法仅凭此包复评语义。

## English summary

In a counterbalanced blind comparison, an AI judge preferred the proposed wording in both orders for 2,499 of 2,583 preselected pairs. It never picked one side on 582 identical-text controls. The prespecified 5% alert fired because 219 controls were not labelled `equal`. That label required accuracy. Of the 219, 216 were judged wrong on both sides and three were uncertain. Shared model preferences and prior screening limit interpretation. This release supports recounting votes. Human validation is pending.
