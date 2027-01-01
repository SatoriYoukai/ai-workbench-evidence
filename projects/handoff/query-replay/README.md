# 样例 10 行全对，为什么换一批记录只对 117 行？

波士顿地铁的归档任务要求在同一车次中配对相邻站。两次到站的间隔必须在 1 到 600 秒之间。如果把上限改成 300 秒，给参试模型看的样例仍然 **10 行全对**。在预留的 349 行参考结果中，只剩 **117 行全对**。错误版本返回 347 行，少了 2 个区间，另有 230 行的字段没有全部匹配。

这是事后故意改坏的对照。原答卷使用 600 秒。读者可以直接改动一处数字，检验仅用样例会漏掉什么。

## 用两条命令验证

下载 [evidence.zip](https://github.com/SatoriYoukai/ai-workbench-evidence/releases/latest)，解压后进入 `projects/handoff/query-replay`。推荐 Python 3.12，实测 SQLite 3.45.3。不安装额外软件包，不联网，不调用模型。

~~~sh
python -BS -X utf8 score.py file T01 queries/T01_A1.sql
python -BS -X utf8 score.py file T01 controls/T01.sql
~~~

查看输出中的 `public.correct`、`hidden.correct`、`hidden.expected` 和 `pass`。第一条预期为 10、349、349、true，第二条为 10、117、349、false。[原答卷](queries/T01_A1.sql)和[对照](controls/T01.sql)都可直接阅读。

## 四个真实档案任务

每道题都给定业务定义、表结构和完整样例输入。在作答时，预留记录和两份参考结果均不交给参试模型。研究结束后把所有输入和参考结果一同公开，因此这些题已不能充当未见过的保密测试集。

| 题目 | 需要重建什么 | 作答时可见的输入 | 当时预留的输入 | 预留结果行数 |
| --- | --- | ---: | ---: | ---: |
| [H01](tasks/H01/problem.txt) | NOAA 六分钟潮位读数的完整性、极值、首次过线与最长缺口 | 3 站日 | 314 站日 | 314 |
| [M01](tasks/M01/problem.txt) | 水手九号 968 字节记录的时钟、行号和占位内容 | 33 行 | 7 帧、4,900 行 | 4,900 |
| [T01](tasks/T01/problem.txt) | 逐站重建有向区间和连续缺失记录 | 600 条停站 | 67,755 条停站 | 349 |
| [T02](tasks/T02/problem.txt) | 波士顿绿线转红线的可能首班车及时间范围 | 476 条到站 | 2,446 条到站 | 2,446 |

每道题的 `spec.json` 说明输入、样本选择、输出字段和唯一键。`public.json.gz` 和 `hidden.json.gz` 是输入，配套的 `.gold.json.gz` 是参考结果。按键逐行核对，要求列顺序及整行内容正确，缺行、多行和重复键都无法全对。整数精确比较，非整数实数的绝对误差容限为 0.0000001，文本逐字比较，空字符串与 NULL 不同。

## 等调用次数的两种组织方式

以上四题各做两轮。使用 gemini-4-neon、high 推理设置，每份答卷在独立的纯文本会话中生成。每道题每轮有四份答卷。A、B、C 各自独立作答。D 拿到题面和 A、B 的原始 SQL，可以自行改写，看不到 C、测评结果和参考答案。

1. 单稿只取 A。
2. 三稿选一只在样例上运行 A、B、C，按结果行的两两一致程度选出与另外两份最相近的答卷。比较的是完整且键唯一的结果行，按相同行数的两倍除以两份结果总行数。两份皆空计 1。合计相似度相同则依次优先 A、B、C。
3. 两稿交审取 D。两种多稿方法都需要三份答卷。它们共享 A、B，因此实际每题每轮只生成四份。

| 方法 | 样例与预留表均全对 | 计入的有效调用数 | 输入与输出合计词元 | 各调用耗时之和 |
| --- | ---: | ---: | ---: | ---: |
| 单稿 A | 8/8 | 8 | 633,078 | 1,299.7 秒 |
| 三稿选一 A+B+C | 8/8 | 24 | 1,931,677 | 4,126.3 秒 |
| 两稿交审 A+B+D | 8/8 | 24 | 1,936,345 | 3,998.4 秒 |

32 份原始答卷各自都全对。这批题上单稿已经满分，没有分数空间用来区分两种多稿方案。每题重复两次，同一份预留表并未因此变成两个独立样本。不能据此推断监督无用，也不能推断任何方法在开放式研究中的优势。

[scores.csv](scores.csv)列出各答卷的 SHA-256、逐表匹配数、词元和耗时。文件名中最后的字母代表角色，数字代表轮次。32 次实际调用共 2,584,306 个词元。计数包含平台在输出中报告的思考用量。累计耗时含并发重叠，不能当作挂钟时长。费用与个人劳动时间未测量。正式题没有丢弃的有效答卷。另有一道不计分的流程校准题，前三次派发未完成，第四次取得有效结果。

## 四个故意改坏的对照

以下仅用于检查判分能否识别错误，均从第一轮的 A 稿变更一处得到。未把对照计入方法成绩。

| 对照 | 唯一改动 | 样例全对行 | 预留全对行 |
| --- | --- | ---: | ---: |
| [H01](controls/H01.sql) | 输出日最高值的完整性条件从 240 改成 239 | 2/3 | 176/314 |
| [M01](controls/M01.sql) | 计算记录号的字节步长从 968 改成 969 | 0/33 | 0/4,900 |
| [T01](controls/T01.sql) | 相邻站时间上限从 600 秒改成 300 秒 | 10/10 | 117/349 |
| [T02](controls/T02.sql) | 换乘下限从 133 秒改成 132 秒 | 472/476 | 2,439/2,446 |

程序为这些随附查询提供内存数据库、只读执行、步数和时间限制。建议只运行已审阅的查询。一次通过只证明查询输出与这两份参考表一致。参考表本身仍可有误。题目由了解原项目的团队设计，交通占了一半，部分样本特意挑选了异常记录。

## Sources and use

- H01 uses historical [NOAA CO-OPS data](https://tidesandcurrents.noaa.gov/). See the [NOAA data notice](https://tidesandcurrents.noaa.gov/disclaimers.html). This offline study is unsuitable for warnings or navigation.
- M01 uses the [Mariner 9 imaging experiment data records](https://data.nasa.gov/dataset/mariner-9-mars-imaging-sci-subsystem-exp-data-records-v1-0), [DOI 10.17189/1520252](https://doi.org/10.17189/1520252). Courtesy NASA/JPL-Caltech. Archive access via the USGS PDS Imaging Node. The data have been selected and reformatted for the exercise.
- T01 and T02 use historical observations from the [MBTA LAMP archive](https://performancedata.mbta.com/). **Data provided by the Massachusetts Department of Transportation (MassDOT), via MBTA.** See the [MassDOT Developers License Agreement](https://cdn.mbta.com/sites/default/files/2023-08/mbta-massdot-develop-license-agreement.pdf) and [project data notes](../../transit/DATA_USE.md). All transit rights remain with their holders. No agency affiliation, endorsement or warranty is claimed. The records describe archived events and are unsuitable for live travel planning.

## English summary

Four archive tasks were run twice. The first draft, a consensus pick among three independent queries, and a reviewer with two drafts all passed every task. The single draft cost about one third as many reported tokens. This small sample hit a ceiling. The bundle contains 32 original SQL answers, both input splits, reference rows and an offline scorer. Four deliberately altered queries show how the scorer responds. In T01 a changed cutoff still matches all ten example rows yet matches only 117 of 349 held-out rows.
