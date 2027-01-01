# 李思源 · 跨领域作品核验

[打开交互作品页](https://satoriyoukai.github.io/ai-workbench-evidence/)　·　[亲手消除 422 处冲突](https://satoriyoukai.github.io/ai-workbench-evidence/organization.html)　·　[从斜纹中读回火星地表](https://satoriyoukai.github.io/ai-workbench-evidence/mariner9.html)　·　[下载核验包](https://github.com/SatoriYoukai/ai-workbench-evidence/releases/latest)

李思源发起项目，设定实际用途和核验要求，校准选题范围。首轮题目偏向数学和 AI，他要求拓展领域，排除只供演示的选题。AI 团队负责具体选题、调度、设计、编程、计算、写作、交叉核验与返修。这里分别标出哪些结果可当场重算，哪些依赖原始记录或完整证明。项目内部复核由 AI 完成，尚未经人工同行评审。

## 一个人怎样知道团队做对了

**先让不同方法对同一件事作出可比较的预测。** 两份 52 点球面构型的资料直接按行号对读，1,326 对点中有 422 对的接触关系对不上。[试着重新匹配点号](docs/organization.html)，可以把冲突降到零。还有 39 个等价解。重新打乱任意两点，至少又会出现 20 处冲突。这一步只核对接触图，构型的几何性质另有证明。

**再让测试有机会推翻原来的结果。** 逻辑分析仪通过了整段录制回放，但在串口起始位插入一拍干扰后，原版会把部分字节读成另一个值，接收端还不报错。相同的 7,522 个仿真用例，原版失败 236 次，含 154 次静默错字节。[修订电路](projects/wild/hardened/)全部通过。没有实板测量。

**最后，连分工方式也拿来做对照。** [新会话接手](projects/handoff/)后，39 道配对任务有 36 道仍选中同一架构。另一项[软件评审实验](projects/reviewer-context/)中，补足相关定义和配置后，45 个完整案例中同时判对结果和细节的数量从 39 增加到 45，继续添加其他评审意见没有再增加命中。两项结果都只适用于各自的样本和设置。

**把词元用量提高到约三倍，成绩会变吗？** 从潮位、航天和地铁档案中选出[四个查询任务](projects/handoff/query-replay/)，每题做两轮。单稿、三稿选一和两稿交审都拿到了 8/8。单稿已满分。更有区分力的检查来自更换输入。把一份地铁查询的时间上限从 600 秒改成 300 秒，给模型看的 10 行样例仍然全对，预留的 349 行只对了 117 行。下载后可用两条命令重现。

## 第一次打开

1. 在作品页点「寻找最佳对齐」。两份火星档案相差 24 行，重叠的 676 行逐字节一致。手动改成 23 行试试。
2. 到硬件仿真一节，输入一段自选字节，比较送入和读回的内容。网页保留原版仿真。新电路、差异和压力测试见[修订包](projects/wild/hardened/)。
3. 在论文复算一节切换分数来源和显示精度。按论文的精度，39 格中有 18 格改变，三列首名均保留。

作品页可离线操作。下载 `evidence.zip`，解压后用近期版本的 Chrome 或 Edge 打开 [docs/index.html](docs/index.html)。各项目复现所需的外部软件、数据和运行条件另见各自说明。界面中的试算只覆盖各节明示的范围。

## 16 个项目的证据与复现

| 项目 | 可以核对什么 | 结论边界 |
| --- | --- | --- |
| [水手九号影像复原](projects/rescue/) | 对原始字节进行第二次解码，从图片和剩余字节重建原文件 | 08259834 号的 700 行中确认 667 行，缺失处留黑 |
| [Reed 8 逻辑分析仪](projects/wild/) | 源码、固件、位流和盲测输入。两版仿真各回放 12 次，每版 136,016 个采样点 | 尚未在实体板上测试 |
| [清代杭州桥名校勘](projects/heritage/) | 对读三张地图和两部方志，复建 12 张派生表并查 344 个桥形符号，另见[桥名字形复算](projects/heritage/recheck/supplement.md) | 图上信息的年代不能直接确定纸本绘制年份 |
| [波士顿地铁档案](projects/transit/) | 复算 3 份日表，定位移动时间戳缺失的断点，另查[跨年夜 339 次接口采样](projects/transit/sources/live-public/) | 缺值不代表停运，档案不能用于实时出行 |
| [NAS-Bench-201 评测](projects/trial/) | 复算论文图表。400 个种子、9 种设置各重放 200 步，720,000 个历史分数点逐一相符。换回验证分后再完整重搜 | 九种设置的平均报告值都下降。输入方式相对优势的变化未通过预先划定的复验 |
| [食双星周期复查](projects/sky/) | 重新取回公开测光资料，预测 12 颗星的 3,947 个后期测点 | 对象按全期资料筛选，仅为回顾性检验 |
| [球面码与组合几何](projects/bounds/) | 核对 24 维 52 点的局部证明、26 × 40 无矩形表和深洞构造。另证[固定原表后为什么第 56 行只能增加两个 1](projects/bounds/submissions/Incidence/fixed-core/) | 逐点半径 1/900 内的最优性不推出全局最优。307 的上界要求保留指定原表 |
| [潮位日极值](projects/climate/) | 逐点复算西雅图等站的阈值判断，检查月界附近的日摘要。另附[采样网格补丁](projects/climate/supplement/)与合成回归测试 | 额外抽查中 2,361 个分歧日已核 2,030 个，还有 331 个未逐点核实。原归档未触发网格缺口 |
| [多语言软件校对](projects/language/) | 6 个项目、37 份译文补丁、183 项修改建议及独立的会议室提示修正。另有[2,583 对译文的盲评](projects/language/study/)与[414 条译文的源码对照](projects/language/matched-study/) | 各批样本分别报告。AI 偏好不能代替母语审校，未提交上游 |
| [MountainCar 控制策略](projects/learn/) | 核对两种四系数改法与 4,160 组配对记录，其中 5 组各省一步 | 实数模型证明和二进制仿真分开报告 |
| [Babel 译文检查扩展](projects/upstream/) | 运行 65 项测试，检查编译失败时旧译本是否保留 | 译文含义、调用参数的实际类型仍需另查 |
| [Farr 条件不等式反例](projects/fidelity/) | 复算七色和十二色图的整数计数，重建七色 Lean 证明，查验[空符号概率分界](projects/fidelity/threshold/) | 十二色与空符号结论依赖纸面证明和整数证书，未声称最小 |
| [固定维数驻点搜索](projects/gd/) | 阅读有限博弈归约和查询轮数下界，核对模型假设 | 六维且不限轮数的常数因子下界仍未解决 |
| [SiLU 网络训练](projects/silu/) | 复算五项数值检查，核对配对初始化与训练轨迹 | 数值仅覆盖有限样例，部分背景结果依赖未附前作，详见项目说明 |
| [同一草稿，谁来修订](projects/handoff/) | 核对 18 组、54 道架构选择题的计分、超时和回退 | 两路完整的 13 组里，接手方 11 平 2 负。无法断言两种策略等效 |
| [软件评审要给多少上下文](projects/reviewer-context/) | 从 47 条渲染记录复算四种条件的命中数。另可[重跑 32 份 SQL 答卷与四个刻意改坏的对照](projects/handoff/query-replay/) | 45 条完整配对，2 条缺答。各实验的样本有选择，不能当作通用准确率 |

## 选择下载内容

在[发布页](https://github.com/SatoriYoukai/ai-workbench-evidence/releases/latest)选择所需文件。

- **evidence.zip** 包含作品页、上表各项目的代码、说明和复算材料。
- **Hangzhou-bridges-v1.zip** 包含古图图块、67 份书影和离线阅读器。解压后从 `study.html` 开始。
- **NOAA-annual.zip** 和 **NOAA-maintainer.zip** 是两个独立小例。要完整复跑潮位分析，请将 **NOAA-tide-audit.zip** 与 **NOAA-observations.zip** 解压到同一目录，按其中的复现指南运行。

## 校验下载

从同一发布页下载 `SHA256SUMS`，将其中 `evidence.zip` 一行与本地计算的 SHA-256 比对。在解压后的根目录运行以下命令，可检查清单内的文件并重算一个火星样例。只需 Python 3.10 或以上版本的标准库。

~~~sh
python -IBS -X utf8 verify.py
~~~

文件摘要用于检查下载和存储的一致性。它不能证明科学结论，也不能代替对公开原件的查证。[来源与使用说明](NOTICE.md)列出交互作品页的材料及其来源。

## English

Siyuan Li initiated this cross-disciplinary project and set its goals and acceptance criteria. AI agents selected and developed the individual studies, wrote the software and research notes, performed checks and revised the work. Human peer review is pending. Start with the [interactive portfolio in Chinese](https://satoriyoukai.github.io/ai-workbench-evidence/), the [Mariner 9 reconstruction](projects/rescue/), or the [graph-colouring counterexample](projects/fidelity/). The [latest release](https://github.com/SatoriYoukai/ai-workbench-evidence/releases/latest) includes the offline pages, source files and checksums.

For an executable test, [compare the original and altered subway queries](projects/handoff/query-replay/). Both pass the examples. Only one passes all 349 held-out rows. For a proof, read [why a fixed 175-mark board can reach 305 marks with 55 rows but only 307 with 56](projects/bounds/submissions/Incidence/fixed-core/fixed-core.pdf). For a comparison of AI workflows, inspect [the paired handoff study](projects/handoff/) including its timeouts and fallback policy.
