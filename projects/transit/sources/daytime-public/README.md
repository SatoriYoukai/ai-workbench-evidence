# 白天的另一份车辆状态存档里，能否看见驶向 Downtown Crossing 的记录？

**三个周三的白天，560 组南行列车在三站都有停站报告。指向 Downtown Crossing 的移动状态全缺，指向下一站 South Station 的移动状态全有。** 北行对照的 558 组两段都有移动报告。这是从 [ClickHouse 对 MBTA VehiclePositions.pb 的公开存档](https://everything.select/dataset/gtfs)核得的白天记录，独立于本项目在新年夜的采样。均按波士顿当地时间统计，时段从 06:00 起，到 22:00 前。

Massachusetts Department of Transportation (MassDOT) 提供交通数据，MBTA 发布，ClickHouse 保存第三方采样。此处用另一套采集和整理程序观察同一机构发布的公共车辆信息。没有直接观测轨道上的真实位置、列车开门、载客情况或车站设备。以下为独立核查，不受官方背书，也没有数据质量保证。

## 同车逐组核对

先查询 12 月 30 日的逐站结果，再按两周间隔向前选 12 月 16 日和 2 日。这是发现异常后的定向核查，三个日期全是周三。未覆盖周末，不能代表整个季度。按服务日、方向、车次号和车号分组，取三站最早的 STOPPED_AT 时钟，要求相邻两站依次相隔 1 至 600 秒。在相邻停站时刻之间含两端，检查是否有指向下一站的 INCOMING_AT 或 IN_TRANSIT_TO。南行三站为 Park Street → Downtown Crossing → South Station，北行取 Park Street → Charles/MGH → Kendall/MIT 作对照。北行与南行的区间不同。

| 2026 年服务日 | 方向 | 至少一站有状态 | 第三方存档三站合格 | 其中第一段有移动 | 其中第二段有移动 | LAMP 三站合格 | 两份三站到站逐秒相同 |
|---|---|---:|---:|---:|---:|---:|---:|
| 12 月 2 日 | 南 | 189 | 187 | 0 | 187 | 187 | 187 |
| 12 月 16 日 | 南 | 203 | 198 | 0 | 198 | 200 | 197 |
| 12 月 30 日 | 南 | 177 | 175 | 0 | 175 | 175 | 172 |
| 12 月 2 日 | 北 | 189 | 185 | 185 | 185 | 185 | 184 |
| 12 月 16 日 | 北 | 202 | 198 | 198 | 198 | 199 | 197 |
| 12 月 30 日 | 北 | 178 | 175 | 175 | 175 | 175 | 174 |

两份数据分别有南行 569 个键和北行 569 个键。LAMP 要求相同站台中至少一个到站或移动时刻落在时窗内。两边的 1,138 个键一一对应，再分别按完整三站条件筛选。第三方满足条件的每个组，在 LAMP 都有同车号、同车次、站序各增 10 的三站，南行 556 / 560 与北行 555 / 558 的三个到站时刻全相同。其余七组均有一个时刻相差 5 至 84 秒。另有三组只在 LAMP 满足完整条件，均为 12 月 16 日，第三方的两组南行缺中站停站记录，一组北行缺首站。对两份数据都不完整的 17 组没有补入任何时刻。

即使不要求三站完整，南行的 569 个键中有 565 个报过中站停站，指向该站的移动状态仍然一条也没有。缩小到两份数据三站停站时刻全同的 556 组，第一段 556 组都没有移动，第二段全有。其中 13 组南行和 6 组北行完整样本使用 NONREV- 前缀。未按前缀排除，因为 LAMP 已按车次的显式载客标志筛选。

**记到移动不等于记到同一秒。** 560 组南行第二段中，有 452 组的逐次移动时刻包含日表记录的那一秒。北行两段分别为 436 / 558、448 / 558。南行 80151605 在 12 月 30 日到 Downtown Crossing 后，第三方所见最早下一站移动时钟比 LAMP 晚 222 秒。两边仍在同一对停站时钟内。该差值不能直接当作网络传输延迟。第三方采样有可能漏掉较早报告。

## 12 月 30 日逐站结果

| 方向及站台 | STOPPED_AT 行 | 停站的车次与车号组合 | INCOMING_AT 行 | IN_TRANSIT_TO 行 | LAMP 到站有值 | LAMP 移动有值 |
|---|---:|---:|---:|---:|---:|---:|
| 南行 Park Street 70075 | 178 | 176 | 437 | 65 | 176 | 176 |
| 南行 Downtown Crossing 70077 | 179 | 177 | 0 | 0 | 177 | 0 |
| 南行 South Station 70079 | 177 | 177 | 298 | 0 | 177 | 177 |
| 北行 Park Street 70076 | 180 | 177 | 161 | 0 | 177 | 175 |
| 北行 Charles/MGH 70074 | 176 | 176 | 403 | 0 | 177 | 177 |
| 北行 Kendall/MIT 70072 | 176 | 176 | 315 | 0 | 176 | 176 |

第三方数据按自身时间字段筛选，实际每条入库的车辆报文可能重复到站，也可能在轮询间隔内漏掉。LAMP 两列各自依据对应字段筛选，列出该字段落在时窗内的非空站行数。两者并不要求计数一致。六站的首末停站时钟在两份产品中均逐秒相同。70077 首末时钟为 06:00:33 与 21:57:59。70074 有一组停站计数的差异。不能由两组总数和首尾记录推导中间每条也一致。

**只找 IN_TRANSIT_TO 会得出误导性的比较。** 本样本中，70079、70074 与 70072 也没有这一状态，却能见到大量 INCOMING_AT。核查时把两种朝向目标站的移动状态分别列出。指向 70077 的两种状态都没有记录，但停站状态仍在。LAMP 的[导出逻辑](https://github.com/mbta/lamp/blob/51c8290c46a5d86b6595fe154f5519fd292162b3/src/lamp_py/performance_manager/flat_file.py#L264-L324)按车次使用载客标志。不能将 12 月 30 日的现象直接追溯到 8 月 13 日，不能排除源端与第三方采集之间的漏记。

## 数据为何有缺口

- [项目说明](https://github.com/ClickHouse/datasets/blob/0ff730a552d707422d0ebf15ec430fb421dcb30b/gtfs/README.md#L1-L20)将首次采集日列为 2026 年 11 月 26 日。存档不足以反查 8、9 月。[批量写入脚本](https://github.com/ClickHouse/datasets/blob/0ff730a552d707422d0ebf15ec430fb421dcb30b/gtfs/update/run.sh#L1-L30)默认间隔 15 秒，约 5 分钟写入一次，实际执行可能有中断。
- [采集代码](https://github.com/ClickHouse/datasets/blob/0ff730a552d707422d0ebf15ec430fb421dcb30b/gtfs/update/poll.py#L28-L90)要求位置有效，过滤默认过期 90 分钟以上的报告。按来源和车号仅记录比此前更新的时间戳。因此同一时刻的状态转换有可能被丢弃。没有车号时可用实体号，车辆时钟缺失时可回退至数据头或采集机器时间。缺状态时写空值。此处没有把缺状态推定为行驶。
- [公开表结构](https://github.com/ClickHouse/datasets/blob/0ff730a552d707422d0ebf15ec430fb421dcb30b/gtfs/gtfs_vehicle_positions.sql)没有逐次请求、接收或解析时钟，不能用于判断在线决策时看到某条消息的具体时间。没有 is_revenue 列，因此未按是否载客筛选，也没有用车次前缀代替载客标志。
- 第一份查询只读公开页面的 12 条汇总结果，未下载全库、经纬度或其他线路信息。新年夜本地记录保留重复快照，两者不能合并作同一实验。

## 如何核对

本页只附统计表、查询语句、校验值与离线比对程序。逐车的第三方数据可由读者自行在[公开查询页](https://everything.select/dataset/gtfs)按下列步骤取得。请遵守该站和[数据提供方的使用条款](https://cdn.mbta.com/sites/default/files/2023-08/mbta-massdot-develop-license-agreement.pdf)。数据权利归原权利方，项目不对原数据另行授权。

Data provided by the Massachusetts Department of Transportation (MassDOT), via MBTA and the ClickHouse datasets project. Independent analysis. No agency endorsement or warranty.

1. 在公开页面的示例编辑器运行[单日查询](daytime-red.sql)，对照[12 行分组](daytime-red.csv)。[单日读取说明](daytime-red-source.json)标明查询时刻和采集程序版本。
2. 运行[三日汇总](daytime-red-triples.sql)，可比对[六个分组](daytime-red-triples-summary.csv)。查询最后一列提供每组首个示例，本表只列汇总。读取时原页面曾短暂中断，后从原结果页恢复，六行转录已用下一步导出的逐车结果重算核实。对照[导出回执](daytime-red-export-receipt.json)中的文件名与校验值，其中逐车数据及过程文件仅记录指纹。页面显示的读取字节数为服务器读取量。
3. 运行[三日逐车查询](daytime-red-grouped.sql)。通过该查询下的 Download the result 选择 CSVWithNames 格式。2027 年 1 月 1 日 05:13 UTC，网页预览仅示 25 行，完整结果为 1,138 行、124,468 字节。将下载文件放在本目录下的 `input/daytime-red-grouped.csv`。a、b、c 为各站最早停站时钟，0 表示未筛到记录。mid_moves 和 last_moves 为两段移动时刻，以竖线分隔。这里没有把 0 视为到站时刻。
4. 将 [12 月 2 日](https://performancedata.mbta.com/lamp/subway-on-time-performance-v1/2026-12-02-subway-on-time-performance-v1.parquet)、[16 日](https://performancedata.mbta.com/lamp/subway-on-time-performance-v1/2026-12-16-subway-on-time-performance-v1.parquet)、[30 日](https://performancedata.mbta.com/lamp/subway-on-time-performance-v1/2026-12-30-subway-on-time-performance-v1.parquet)的日表按原名放在 input 下，或把 MBTA_TRANSIT_CACHE 环境变量设为已有日表目录。
5. 用 Python 3.11 或更新版本、pyarrow 及可用的 America/New_York 时区数据，执行 `python -B -X utf8 verify.py`。离线程序在 recomputed 目录重算[逐站结果](daytime-red-vs-lamp.csv)、[配对结果](daytime-red-paired-summary.csv)及差异行，逐项核原汇总。数据库和日表都有可能修订，若校验不符需分清版本与分析口径。该程序不会联网。
