# 李思源 · 跨领域作品核验

[打开交互作品页](https://satoriyoukai.github.io/ai-workbench-evidence/)　·　[从斜纹中读回火星地表](https://satoriyoukai.github.io/ai-workbench-evidence/mariner9.html)　·　[下载核验包](https://github.com/SatoriYoukai/ai-workbench-evidence/releases/latest)

李思源发起项目，设定实际用途和核验要求，校准选题范围。首轮题目偏向数学和 AI，他要求拓展领域，排除只供演示的选题。AI 团队负责具体选题、调度、设计、编程、计算、写作、交叉核验与返修。这里分别标出哪些结果可当场重算，哪些依赖原始记录或完整证明。项目内部复核由 AI 完成，尚未经人工同行评审。

## 第一次打开

1. 在作品页点「寻找最佳对齐」。两份火星档案相差 24 行，重叠的 676 行逐字节一致。手动改成 23 行试试。
2. 到硬件仿真一节，输入一段自选字节，比较送入和读回的内容。运行的是电路和固件仿真，尚未在实体板上测试。
3. 在论文复算一节切换分数来源和显示精度。按论文的精度，39 格中有 18 格改变，三列首名均保留。

作品页可离线操作。下载 `evidence.zip`，解压后用近期版本的 Chrome 或 Edge 打开 [docs/index.html](docs/index.html)。各项目复现所需的外部软件、数据和运行条件另见各自说明。界面中的试算只覆盖各节明示的范围。

## 证据与复现

| 项目 | 可以核对什么 | 结论边界 |
| --- | --- | --- |
| [水手九号影像复原](projects/rescue/) | 对原始字节进行第二次解码，从图片和剩余字节重建原文件 | 08259834 号的 700 行中确认 667 行，缺失处留黑 |
| [Babel 译文检查扩展](projects/upstream/) | 运行 65 项测试，检查编译失败时旧译本是否保留 | 译文含义、调用参数的实际类型仍需另查 |
| [Farr 条件不等式反例](projects/fidelity/) | 复算七色和十二色图的整数计数，重建七色 Lean 证明 | 十二色结论依赖纸面证明和整数证书，未声称最小 |
| [固定维数驻点搜索](projects/gd/) | 阅读有限博弈归约和查询轮数下界，核对模型假设 | 六维且不限轮数的常数因子下界仍未解决 |
| [SiLU 网络训练](projects/silu/) | 复算五项数值检查，核对配对初始化与训练轨迹 | 数值仅覆盖有限样例，部分背景结果依赖未附前作，详见项目说明 |

## 校验下载

从同一发布页下载 `SHA256SUMS`，将其中 `evidence.zip` 一行与本地计算的 SHA-256 比对。在解压后的根目录运行以下命令，可检查清单内的文件并重算一个火星样例。只需 Python 3.10 或以上版本的标准库。

~~~sh
python -IBS -X utf8 verify.py
~~~

文件摘要用于检查下载和存储的一致性。它不能证明科学结论，也不能代替对公开原件的查证。[来源与使用说明](NOTICE.md)列出交互作品页的材料及其来源。

## English

Siyuan Li initiated this cross-disciplinary project and set its goals and acceptance criteria. AI agents selected and developed the individual studies, wrote the software and research notes, performed checks and revised the work. Human peer review is pending. Start with the [interactive portfolio in Chinese](https://satoriyoukai.github.io/ai-workbench-evidence/), the [Mariner 9 reconstruction](projects/rescue/), or the [graph-colouring counterexample](projects/fidelity/). The [latest release](https://github.com/SatoriYoukai/ai-workbench-evidence/releases/latest) includes the offline pages, source files and checksums.
