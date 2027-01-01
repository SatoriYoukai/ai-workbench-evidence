# 复跑与复审

[项目说明](README.md)　·　[全网查询](Network-audit.html)　·　[单次换乘](Park-Street.html)　·　[方法](METHODS.md)

## 不装程序也能检查

先完整解压项目包，再从浏览器打开两个 HTML，数据和脚本均在文件内部。网站链接只有主动点击时才会访问原件。在全网逐日查询页选「蓝线 · 午后连续缺失」，保存 CSV，筛 2026-09-18。应有 185 对合格记录，83 对缺少移动时刻，最长连续 81 对。再点「蓝线 · 反向到站缺失」，能看到 9 月 17 日 Wood Island 反向站台 209 条到站时间全空，移动时间全部保留。

[最小 SQL](review/minimal.sql)只用[2026 年 8 月 13 日一份日表](https://performancedata.mbta.com/lamp/subway-on-time-performance-v1/2026-08-13-subway-on-time-performance-v1.parquet)，可在 DuckDB 独立检查红线断点前后 88 条有值、123 条空白。最小 SQL 按已查出的临界车次分割。自动找出连续缺失的另一种办法如下。

## 随包三天原件

[8 月 13 日](data/examples/2026-08-13-subway-on-time-performance-v1.parquet)、[9 月 18 日](data/examples/2026-09-18-subway-on-time-performance-v1.parquet)、[10 月 15 日](data/examples/2026-10-15-subway-on-time-performance-v1.parquet)三份日表和[年度换乘时间](sources/transfers-2026.parquet)随包存放。这三天是为复查具体发现而挑选的例子。安装下方依赖后，在项目根目录运行[快速核验](review/quickcheck.py)。

```powershell
python -B -X utf8 review/quickcheck.py
```

程序先按清单核验四件原件的 SHA-256，再查询红线断点前后、蓝线两个方向的缺口，最后重建 Green-E 77745156 转红线的两个备选结果。运行过程无需网络。期望输出的两个到达时间为 06:58:17 和 07:01:25。

## 只查一天或几天

以下命令在包的根目录执行。主程序实测 CPython 3.10.11、Windows x64、DuckDB 1.5.6、requests 2.32.3、tzdata 2025.2。可在独立 Python 环境安装[锁定版本](requirements.txt)。用 `python -X utf8` 运行，保留默认断言。Windows 示例使用 PowerShell。

```powershell
python -m pip install -r requirements.txt
python -X utf8 src/monitor.py --files 2026-08-13-subway-on-time-performance-v1.parquet
```

`--files` 可接多份地铁日表。输入应为每服务日一份的 MBTA LAMP `subway-on-time-performance-v1` Parquet，空表须保留含日期的官方文件名。`--threshold 20` 同时规定最长连续缺失门槛和全日 95% 检查的最小样本。`--output 新目录` 可输出明细。8 月 13 日的第 20 条连续缺失对应下站到站时间 14:57:56，车次 76734400。这是档案回查，不代表现实中此时已收到文件。

## 完整复跑

主分析使用[上半年 180 份日表](data/prehistory.csv)、[下半年 183 份日表](data/manifest.csv)及 [GTFS 2026 年 transfers.parquet](data/gtfs.json)。文件约 494 MB，按原始字节校验。轻量项目包保留代码、数据摘要和结果。公开文件可能回修，默认只用本地输入，不会在发现版本差异后静默接受新版本。

可从下方 MBTA 官方地址取得主分析输入。仓库未分发 494 MB 的本地快照。已有相同版本的 `MBTA-2026-inputs.zip` 时，将它单独解压到下例的 `inputs`。若已持有缓存，可直接把 `--cache` 指向它。日表在缓存根目录，年度换乘表在 `gtfs/transfers.parquet`。压缩包共 364 个输入文件，见[本地快照摘要](review/input_snapshot.json)。这个快照与轻量项目包分开放置。

```powershell
python -B -X utf8 reproduce.py --cache ./inputs --out ./rebuilt
```

没有历史快照时，可从 [MBTA 公开档案](https://performancedata.mbta.com/)取件。`--download` 只补缺少的清单文件。原件大小或 SHA-256 与存档不符就会停止。请使用另一个新目录，不要覆盖原有结果。

```powershell
python -B -X utf8 reproduce.py --download --cache ./inputs --out ./rebuilt_online
```

运行顺序为单元测试、原件校验、网络筛查与断点、换乘区间与遮蔽对照、共用时刻表、连续缺失与原始站台计数、生成两份离线 HTML。程序随后比较 28 件文件，CSV、JSON、HTML 均按 UTF-8 文本统一换行，gzip 解压后比较，不比较压缩时间。输出目录须为新建文件夹，省略 `--out` 则自动创建。`verification.json` 逐项列出参照与复跑 SHA-256。[本次完整复跑](review/reproduction.json)

可选 `--check-viewer` 需要 Node.js，已用 v24.18 验证。它会将换乘页内嵌 JavaScript 与逐条结果进行七种设置的对照，并检查全网逐日查询页的四种连缺门槛及站台汇总。也可单独执行。

```powershell
python -X utf8 src/check_viewer.py
node src/check_network.js Network-audit.html data/monitor
```

[换乘页核对](review/viewer_check.json)覆盖 1,507,100 个端点值。[全网逐日查询页核对](review/network_viewer_check.json)涉及 86,981 个区间日和 122,891 个站台日。页面用的站名来自[年度静态站点表](https://performancedata.mbta.com/lamp/gtfs_archive/2026/stops.parquet)的 277 个唯一站台号。[截取文件](data/station_names.csv)与[版本摘要](data/station_names.json)随包提供。需要重建时用 `python -X utf8 src/station_names.py stops.parquet data/monitor/raw_stations.csv ./names_check`，该脚本拒绝同号多名。

## 独立实现交叉验证

安装[独立审计依赖](review/requirements.txt)，运行下列命令。它将工作材料复制到新目录，独立读取同一批原件。若系统不支持硬链接，暂存后半年的原件副本。

```powershell
python -m pip install -r review/requirements.txt
python -B -X utf8 review/recheck.py --cache ./inputs --out ./independent
```

- [原始日表独立复核](review/fieldaudit/README.md)用 Polars 另做分组，解释并列站序使全网缺失相差一条的原因。
- [连续缺失独立复核](review/monitor_audit/README.md)重建 140 个区间日的全部 16 个字段，与主表逐格比较。
- [独立路线程序](review/independent_routes.py)用 PyArrow 从头构造红线接续与绿线决策记录，比较键及六个时间端点。19 个专项测试包含边界、时区、并列与穷举对照。
- [共同发车时间核对](review/validity/JOINED.md)按时间正向分组，独立于主程序的逆向动态规划。[逐表对照](review/validity/shared_crosscheck.json)覆盖 144 个服务日、1,728 个最值及 576 份构造时刻表。
- [复查产物比对](review/independent_reproduction.json)中 8 组均应为 true。[评审范围](review/validity/REVIEW.md)保留方法审阅时发现的问题。

## 重建两页简报

前述 28 件复跑比对不包括 PDF。需要重建简报时，在 Windows 上另装 ReportLab 4.4.10，字体目录中须有 msyh.ttc、msyhbd.ttc、arial.ttf 和 arialbd.ttf。下例另存一份简报，请使用尚未占用的输出路径。

```powershell
python -m pip install reportlab==4.4.10
python -B -X utf8 src/brief.py --out ./brief-check/Transit-brief.pdf
```

脚本依据项目内保存的统计表绘制图形并核对指定数字，解说文字和部分数字会直接采用脚本中的版本。如改用新档案，应另行核实文字、图表和各处引用是否仍与数据相符。

## 其他产品与初期方案

轻量项目包附有 [215 份补充输入](data/supplement.zip)与[逐件指纹和 GTFS 筛选条件](data/supplement.json)。装好独立审计依赖后，用同一个含 364 份原件的 `inputs` 目录即可离线检查。无需另下 Tableau 和 ArcGIS 的完整大表。

```powershell
python -B -X utf8 review/products.py --cache ./inputs --out ./products
```

脚本先核对日表与截取件哈希，再在临时目录重建红线 Tableau 半年统计、三站核查、逐键匹配、蓝线对照、ArcGIS 月表汇总，并由逐行截取件复算后站计数。[18 项复核](review/supplement_verification.json)均应为 true。CSV 比较保留重复次数，忽略行列次序。截取件能验证所保留行的计算，不能证明上游未经筛选的全表中没有遗漏。若已另存原始投影和年度 GTFS 四表，可用[截取程序](review/projections.py)另建补充包，参照各原件指纹和生成条件核对。

[补件独审](review/validity/ADDENDUM.md)另行重读了蓝线七份原始日表，核对工作日历、页面中的汇总和英文复现用例。四项文字修改已合入。

上述主程序不重取滚动更新的 Tableau、ArcGIS、告警、车辆位置接口或论文。主分析与这些补充证据分别核对。来源、公开下载位置、各产品发布日期与范围记录见[资料说明](sources/资料核对.md)、[红线三表](sources/八月十三日核对.md)、[蓝线核查](sources/蓝线核对.md)与[补充复算](sources/重取与复算.md)。Tableau 大表的行组会变化，原始公开版本不保证可从当前链接再取得。离线截取件可用时，独审程序可另加 `--tableau-h2 ./inputs/sources/tableau-h2` 来复核载客标志。这项可选结果另存到 review/validity/tableau_labels.json，不在上述 8 组自动比对中。

最早研究过另一条去 North Station 的路线，未在主项目报告任何机器学习提升。欲重算转题前的理论空间，可运行下面的指令。第二行输出训练与开发验证阶段样本量、固定路线用时、事后择优用时和两者之差。该程序不读取其后的留出日期。

```powershell
python -X utf8 src/replay.py --cache ./inputs --output ./prototype --through 2026-10-14
python -X utf8 review/development.py ./prototype/events.csv.gz
```

Data provided by the Massachusetts Department of Transportation (MassDOT), via MBTA. Independent analysis. No agency endorsement or warranty.

## 补充检查到站时刻缺失

这项补查使用同一批 363 份日表。其 [6 项边界测试](review/test_stop_monitor.py)、3 份全网汇总与 5 份计划和公告对照表单独复验，未计入前述 28 件。单日可将 `--cache ./inputs` 换成 `--files 2026-09-18-subway-on-time-performance-v1.parquet`，并去掉 `--output` 和 `--compare` 直接查看。

```powershell
python -B -X utf8 review/test_stop_monitor.py
python -B -X utf8 src/stop_monitor.py --cache ./inputs --output ./stops-check --compare
python -B -X utf8 review/stop_context.py --cache ./inputs --out ./context-check --compare
```

[独审目录](review/stop_audit/README.md)内用另一个程序按三种口径复核全部服务日，逐格核对 301 行、15 列与门槛汇总。独立执行时在项目的临时副本中把 `AUDIT_CACHE` 设为原件的绝对路径，再运行 `python -B -X utf8 review/stop_audit/run_audit.py`。程序会重新写入副本内的独审表。

[计划核对用的四份 GTFS 投影](data/stop_inputs/manifest.json)与[信号维护告警投影](data/signal_inputs/signal.json)均附原始哈希、筛选条件及截取哈希。计划清单中的 alerts 条目是确定通告编号时的补充搜索记录，重建五份表无需这个宽泛的搜索子集。可选的[计划截取脚本](review/stop_inputs.py)及[按短语检索](review/signal_inputs.py)需要符合指纹的 `gtfs` 年度原表和 `sources/alerts-all-20270101.parquet`。用 `--cache` 指定其共同父目录，`--dest` 传新的输出目录。年度原件和通告会更新，不宜混用不同版本。

[第三方白天记录](sources/daytime-public/README.md)另附三条查询、原件指纹、汇总和离线复核程序。逐车原件需从该服务的公开查询取得。
