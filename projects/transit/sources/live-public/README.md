# 跨年夜，车辆接口里能看到哪一步？

**同一轮采样里，20 组南行红线车次都有连续三站的停站报告。指向第二站 Downtown Crossing 的移动报告一次没见，指向第三站 South Station 的移动报告 20 组全有。** 这和历史档案中看到的差异同向。两次读取间仍有约 20 秒空隙，不能据此排除短暂状态，更不能判定真实发车、开门或设备故障。

波士顿当地时间 2026 年 12 月 31 日 22:51:52 至 2027 年 1 月 1 日 00:44:43，串行读取 [MBTA 增强车辆位置接口](https://cdn.mbta.com/realtime/VehiclePositions_enhanced.json)共 339 次，全部收到成功响应。报告的时钟为终端解析完成时间。第一段 29 次，第二段 310 次才加入下表所需的额外五个站台，交接两次请求开始相隔 25.782 秒。[采样及档案版本](source_manifest.json)　[观测回执](results/receipt.json)

## 同一车号的三站过渡

红线专项只用第二段。同一方向、车次、车号的三站都要有按时间递增的停站报告。逐段检查上一站最后一次 STOPPED_AT 与下一站首次 STOPPED_AT 两次采样之间，是否见到指向下一站的 INCOMING_AT 或 IN_TRANSIT_TO。

| 区间 | 三站组数 | 见到移动报告 | 两次停站报告在相邻采样 |
|---|---:|---:|---:|
| 南行 Park Street → Downtown Crossing | 20 | 0 | 20 |
| 南行 Downtown Crossing → South Station | 20 | 20 | 0 |
| 北行 Park Street → Charles/MGH | 16 | 16 | 0 |
| 北行 Charles/MGH → Kendall/MIT | 16 | 16 | 0 |

以 80191388 为例，第二段的第 10 次采样仍在报告 70075 的停站状态，报告的事件时间距解析完成已经有 81.56 秒。第 11 次就报告 70077 停站。这个时差会包括旧状态持续显示的时间，不能说列车停了 81.56 秒或网络慢了这么久。[逐段记录](results/red_transitions.csv)　[全部及与日表逐秒相同的子集](results/red_transition_summary.csv)

第二个日表版本中，11 组南行和 8 组北行能同时核对三个相同停站时刻。南行这 11 组的日表 70077 移动时刻也均为空。其余组不要求当时已经写入日表。车辆接口和日表有共同上游。

## 历史表的时间，决策当时已经能用吗？

另一个检验使用两段采样共同覆盖的站台。以蓝线 70041 和红线 70078 的历史到站时间 t 为决策时点。对 16 个目标站台，分别查最近和上一次停站，共 32 项。日表和实况都只看事件时间不晚于 t 减去指定秒数的报告。实况还要求解析完成时间不晚于 t。已封顶或没有历史、早于采样窗口、对应站的日表进度不足时，均单列，不能当成漏报。


[12 月 31 日日表](https://performancedata.mbta.com/lamp/subway-on-time-performance-v1/2026-12-31-subway-on-time-performance-v1.parquet)会增补。此处冻结的两个版本，最后一个的 Last-Modified 为 2027 年 1 月 1 日 04:53:09 UTC。末次目标事件到波士顿 23:49:31，各站进度不齐。25 个可核决策最晚到 23:48:09，未覆盖整晚。较晚的 219 个现场停站键标为等待日表进度。没有达到一小时热身后的可核决策。[版本比较](results/archive_versions.csv)　[各站进度](results/archive_progress.csv)

**这 25 个时点是用事后日表设定的。** 25 组到站报告后来都能在接口中找到相同的停站时刻，但在各自的 t 之前或恰在 t 时，没有一组报告已在采样端完成解析。首次见到停站报告比其事件时钟晚 5.50 至 23.34 秒，中位数 14.58 秒，包含轮询间隔和处理耗时。因此，下表只检验假如另有办法知道到站时刻，当时可见的其他站信息能否还原。不能把它当成实时出行系统的表现。[逐次时钟](results/feeder_anchors.csv)

对三个滞后值都能完整核对 32 项的同一批 14 个决策，每个设定共 448 项。将实况按自己的事件时钟排序，核对同一排名的时间是否相同。时钟相同不要求车次标识相同。

| 滞后秒数 | 单项时刻相同 | 单项相差不超过 20 秒 | 32 项全部相同的决策 | 32 项均相差不超过 20 秒 |
|---:|---:|---:|---:|---:|
| 45 | 430 / 448 | 437 / 448 | 2 / 14 | 6 / 14 |
| 90 | 430 / 448 | 436 / 448 | 3 / 14 | 5 / 14 |
| 180 | 429 / 448 | 433 / 448 | 4 / 14 | 4 / 14 |

同一个历史事件可供多个决策反复使用。45 秒设定下这 448 项只涉及 138 个不同源事件。若放宽到所有能单项比较的位置，45 秒下可比 649 / 800 项，其中 614 项同车次且时刻相同，再加同车号和站序限制余 594 项。不能把 448 或 649 当成独立乘客样本，也不能用此夜估计全天可靠性。[共同比较范围](results/common_and_reuse.csv)　[各滞后与未能比较的项目](results/coverage_overview.csv)　[身份条件](results/identity_coverage.csv)

## 离线核对

在本目录用 Python 3.10 或更新版本运行 `python -B -X utf8 verify.py`。系统需提供 America/New_York 时区数据，Windows 可另装 tzdata。程序校验[文件摘要](hashes.json)，在临时目录重算全部结果并逐表比较。`python -B -X utf8 -m unittest test_audit_vp.py` 运行 5 项合成测试。采样代码仅记录方法，已移除本机路径和进程号，直接运行采样入口已禁用。仅保存研究需要的车辆、站台、时钟与状态字段。

Data provided by the Massachusetts Department of Transportation (MassDOT), via MBTA. [Developer terms](https://cdn.mbta.com/sites/default/files/2023-08/mbta-massdot-develop-license-agreement.pdf). Independent analysis. No agency endorsement or warranty.
