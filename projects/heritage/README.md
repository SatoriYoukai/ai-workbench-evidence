# 清代杭州桥名三图对读

[抽查前后，桥名一致率为什么变了？](recheck/supplement.md) 在三图位置吻合的 95 组桥中，严格按原字比较，三图同名由 3 组降至 1 组。只统一末字「橋」「桥」，两版均为 11 组。按表内规则进一步规范，两版均为 54 组。[逐项变化](recheck/changed-ids.csv)可对照原图复核。解压 `Hangzhou-bridges-v1.zip` 后，用 `python recheck/bridge_compare.py --root 解压目录 --dry-run` 复算。

**一幅标作康熙、雍正之际的杭州图，为什么画了一座道光年间才落成的义仓？**

[八页图文读本](Hangzhou-bridges.pdf) · [三图对照表](data/concordance.tsv) · [两志对照表](data/book-crosswalk.tsv) · [离线阅读器和全部底本](https://github.com/SatoriYoukai/ai-workbench-evidence/releases/latest)

![杭州旧图武林门内局部，右上为中正桥，中央三个斜框顺次写普濟堂、義倉、萬壽宫](figures/station.png)

甲图《杭城西湖江干湖墅圖》局部。先找右上黑拱旁的「中正」，再从右上向左下读三个斜框。依次是普濟堂、義倉、萬壽宫。[全图与版本](https://commons.wikimedia.org/w/index.php?oldid=1294456443) · [原图裁取坐标](data/figures.tsv)

## 从邻居查这座仓

英国图书馆 Maps Tab.1.e.2 的两种著录相差近两个世纪。[英国图书馆](https://catalogue.bl.uk/permalink/44BL_MAIN/1ukv6a9/alma990048562390109251)估作约 1900 年，[中研院《數位方輿》](https://digitalatlas.asdc.sinica.edu.tw/map_detail.jsp?id=A104000026)估作 1716 至 1727 年。义仓二字很常见，辨认这座仓靠的是中正桥和普济堂。

[丁丙《北隅續錄》卷下第八叶背](https://upload.wikimedia.org/wikipedia/commons/f/f9/NLC403-312001070682-30044_北隅綴錄_卷二.pdf#page=57)记义仓在普济堂东。胡敬代写的〈會城新建義倉碑記〉把地点说到[城北普济堂隙地](figures/hu-site.png)，又留下[开工](figures/hu-from.png)和[落成](figures/hu-to.png)的月份。图中上西下东，义仓恰在普济堂偏下方。按时宪书的月大小和次年元旦[回推](data/months.tsv)，碑上的丙申十二月落在 **1837 年 1 月 7 日至 2 月 4 日**。

若题框指已经建成的这座仓，图中这一处信息至早在 1837 年初。若指筹建，落成月就不能用作下限。两种解释都使「1716 至 1727 年全城同一时刻的记录」难以成立。纸本何时绘成、是否加笔，仍待查实物。胡敬集、丁丙书和民国府志所引的碑文出自同一篇。详见[读本第 1 至 3 页](Hangzhou-bridges.pdf)和[书影来源](data/sources.tsv)。

## 两项可以直接查图的校读

**乙图的北向。** [《數位方輿》A103000150 中文页](https://digitalatlas.asdc.sinica.edu.tw/map_detail.jsp?id=A103000150)写「北在圖左」。乙图《浙江省垣坊巷全圖》三边实际题字如下。

| 左缘 | 上缘 | 下缘 |
|:---:|:---:|:---:|
| ![南](figures/south.png) | ![西](figures/west.png) | ![東](figures/east-b.png) |

因此建议改作「北在圖右，西在圖上方」，与[英文页](https://digitalatlas.asdc.sinica.edu.tw/digitalatlasen/map_detail.jsp?id=A103000150)和[美国国会图书馆同号记录](https://lccn.loc.gov/gm71005032/marcxml)吻合。北向由这三个字推出。两份同尺寸 JPEG 的 [315,250 个抽样像素](data/audit/orientation.json)原位灰度相关系数为 0.9971，水平翻转后为 0.2073。两份图方向相同。尚未向馆方提交更正。

**乾隆志卷六第一叶的「三」。** 国图本「居此」下近乎空白。按这一份影像，首稿清湖河段只读出 46 条，段首却说 47。哈佛本同位置有个大字「三」。[北大藏本第 39 面](https://commons.wikimedia.org/w/index.php?oldid=1103778354)也见该字。跨叶接读，「俗曰三橋子」与后一条軍將在三桥北的说法互证。校读本据此补入 [Q020](data/book/Q.tsv)，与[康熙志 K053](data/book/K.tsv)对照。国图所见是木板损伤、印刷差别还是数字化损失，仍待进一步查明。

| 中国国家图书馆藏本，卷六 1b | 哈佛燕京图书馆藏本，第 5 册第 520 张 |
|:---:|:---:|
| ![国图本小字「居此」之下近乎空白](figures/q20-nlc.png) | ![哈佛本同处可见大字「三」](figures/q20-hy.png) |

[国图影印文件](https://commons.wikimedia.org/w/index.php?oldid=1067935663)文件名作卷七，内题与版心为卷六。[Harvard-Yenching Library, Harvard University, T 3209 4132.83, vol. 5, image 520](https://mps.lib.harvard.edu/assets/images/drs:50690935/full/full/0/default.jpg) · [各本位置](data/book/Q-witness.tsv)

## 三张地图的桥名能直接匹配多少

本表按河段、支口与相邻桥形对位置。共 126 组跨图候选，104 组位置相合，22 组待核。另有一行 FR02 仅用丙图对书。下表限于位置相合、三图都标作桥形的 95 组。每一步都保留上一步找回的组数。

| 处理 | 三图题字可匹配 |
|---|---:|
| 完整原字逐字相同 | 1 |
| 统一末字「橋」「桥」的字形 | 11 |
| 再容许一图或两图省去桥字 | 45 |
| 再按[列明的 17 项字形规则](data/summary.json)处理 | 54 |

唯一完全同字的「東橋」，甲图末字还标了疑。只看三图都读得较有把握的 38 组，逐字相同的为 0，末步可对上 34 组。上表说明按字检索的损失，不能据此认定桥梁改名或重建。[逐组结果](data/audit/triple-text.tsv)把缺字、无字和其余异读分开。

| 甲图 A120 | 乙图 B311 | 丙图 C067 |
|:---:|:---:|:---:|
| ![宝善](figures/baoshan.png) | ![寶善](figures/baoshan-b.png) | ![寶善橋](figures/baoshan-c.png) |

东河上，新桥与坝子之间依次读作「宝善」「寶善」「寶善橋」。[乾隆志第四叶背](figures/q127-small.png)写「乾隆二年里人茅瀚等建」。一个「建」字不足以排除早年已有旧桥或旧名。见读本第 4 页。

## 数据与复核

| 文件 | 范围和用法 |
|---|---|
| [甲](data/maps/A.tsv) · [乙](data/maps/B.tsv) · [丙](data/maps/C.tsv) | 400 个图点，含桥形 344 个，其余有墙口、闸、参照物及疑记等。像素坐标从左上向右、向下，字框不含右边界和下边界。 |
| [康熙本](data/book/K.tsv) · [乾隆本](data/book/Q.tsv) | 城内桥目分别 132 条、142 条。后者含附记 13 条。保留版心叶码、题框、别名和注。两书收录口径有别。 |
| [图间对应](data/concordance.tsv) · [志书对应](data/book-crosswalk.tsv) · [未配项](data/unlinked.tsv) | 129 对志书参读关系，581 条书目到图点的链接，涉及 298 个不同图点。按说明区分同名、异名、仅可参考次序和残题。 |
| [标注索引](annotations/references.tsv) · [甲](annotations/A.jsonld) · [乙](annotations/B.jsonld) · [丙](annotations/C.jsonld) | W3C Web Annotation。400 个点、376 个题字或残墨框。坐标仅对[指定数字底图](data/map-sources.tsv)有效。乙有两份 JPEG，坐标依 Fang.jpg。 |
| [数字文本的逐题位置](data/digital/labels.csv) · [分段结果](data/digital/counts.csv) | 以乾隆志版面 142 题为目标，只按识典古籍主行在原位查，两个版本各保留 132、124 题，合起来仍漏日新樓。结果针对特定版本与筛选法。 |

两份独立 AI 读图初稿在 344 个桥形中有 241 个给出相同的完整读法。校读后再由未见对照表的 AI 复读每图 30 个原比例局部。90 个中 63 个与抽样前稿件完整同字，双方都标「确」的 47 个中有 44 个同字。两读同样可能同误，取样也没有检验漏画与漏检率。抽查随后引出 172 个含桥字的题框复查，甲图 23 处改录「桥」。[抽查方法](audit/third-method.md) · [冻结输入摘要](audit/third-freeze.txt) · [抽查逐项结果](data/audit/third-comparison.tsv) · [改字记录](data/audit/final-edits.tsv)

在本目录用 Python 3.10 或以上运行，无需联网或安装依赖。程序在临时目录重建并比对 12 张派生表，逐条查标注正文、志图双向链接和盲读摘要。

```
python -X utf8 code/verify.py
```

要看原图和原叶，请从 [Releases](https://github.com/SatoriYoukai/ai-workbench-evidence/releases/latest) 下载 **Hangzhou-bridges-v1.zip**，完整解压，打开 **study.html**。查图用 index.html，翻书用 book.html 和 qbook.html，版本与重建步骤见 sources.html。完整包另含 67 幅书影、原图图块、IIIF Presentation 3 清单和逐件校验表。北大藏本第 39 面仅给[外部定位](data/external-witness.tsv)。

## 来源和分工

甲图据英国图书馆 Maps Tab.1.e.2 对应的 [Commons 文件](https://commons.wikimedia.org/w/index.php?oldid=1294456443)。乙、丙图请署 **Library of Congress, Geography and Map Division**。[乙图](https://www.loc.gov/item/gm71005032/) · [丙图](https://www.loc.gov/item/89691149/) · [使用说明](https://www.loc.gov/collections/general-maps/about-this-collection/rights-and-access/)。书影逐页来源见[明细](data/sources.tsv)、[Commons 文件许可字段](data/commons-rights.tsv)和[哈佛公版复制件说明](https://library.harvard.edu/about/policies/policy-access-digital-reproductions-works-public-domain)。材料沿用各自使用条件。

研究校读本 1.0。发起人提出跨领域研究和可核验的交付目标。AI 承担选题、取证、编程和写作。Codex 做独立读稿、对校和测试，Gemini 参与桥名、桥序及断代反证复核。尚未经人工逐项校勘、同行评审或馆方确认。引用请注明版本、原件、卷叶和点号。
