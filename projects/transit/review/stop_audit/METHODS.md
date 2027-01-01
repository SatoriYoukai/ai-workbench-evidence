# 到站缺失监测复核方法

## 数据与分组

按 prehistory.csv、manifest.csv 的 service_date 读取指定原始 Parquet。每份文件先按清单校验长度和 SHA-256，再核对文件内服务日。对 2026 年 1 月 1 日至 12 月 30 日的每个日期保留状态。未列、零行和有记录分别标注。服务日沿用原文件，不跨日连接连续段。按服务日、route_id、direction_id、stop_id、parent_station 定义一组，以下称为站台日。路线、方向和站台号相同也不能保证不同日期的实际停靠位置相同。

## 三种次序和两种筛查

- raw 使用所有原始行。先用本站 move_timestamp，空时取本站 stop_timestamp。两者均空时中止排序。两类时刻所指不同，混排只供比较。
- move 仅保留本站 move_timestamp 有值的行。按此时钟排序，不混用到站时刻。它可能跨过 move 为空而 stop 有值的行。
- middle 再要求 A、B、C 同一服务日、线路、方向、车次、车号，车号非空。以 B 的站序为准精确寻找前 10 和后 10 两个站序。站序唯一性在原车次内按全部原始行判定，三者任意一处并列即排除。A、C 到站时刻为 a、c，B 移动时刻为 m，要求 0 < c−a ≤ 1200 秒且 a ≤ m ≤ c。筛选不使用 B 的到站值。另计原始站序排序后有中间行插入的情形，便于核对严格相邻版本。

三种排序遇到同一时钟值时，依次按 trip_id、stop_sequence、vehicle_id、文件内从 0 起算的原行号打破并列。对于保留移动时刻的两种顺序，从 raw 中删行后的顺序与独立重排相同。第一轮仅对每日的命中候选留存原始记录，全部站台日保留汇总。第二轮从官方原件按车次分组，使用 Python 字典按站序查找前后记录，以逐条计数重新核对候选日，独立于第一轮的表连接和连续段扫描。

连续规则使用本站 stop_timestamp 为空的连续条数。整日规则要求记录数达到最低条数且缺失比例至少 95%，用整数比较避免四舍五入。主门槛为 20 条。10、30、50 条时同时给出整日最低条数与门槛同步变化、整日最低条数固定为 20 两种结果。一个站台日可能出现多段，命中站台日数、命中的服务日数、连续段数和站台分组数均分别列出。时间均为行上观测时钟，不能用作真实到站时刻、处理时间或文件最早可用时间。

## 复算环境及目录

运行 python -B -X utf8 run_audit.py，依赖 Python 3.10 以上、Polars 2.0 和 IANA 时区库。Windows 可使用 tzdata。默认读取相对路径 ../../data/raw 的原件，也可通过 AUDIT_CACHE 指定同批文件的目录。首轮不使用主分析的程序或命中名单。年内各站台日计数完成后，才与 ../../data/monitor/raw_station_days.csv.gz 对照。复核过程不联网。

| 文件 | 内容 |
|---|---|
| tests.py、stop_scan.py、rollup.py、verify_raw.py | 合成边界测试、按日扫描、全量汇总及逐车次核对 |
| calendar.csv、raw_counts.csv.gz、raw_comparison.json | 日期和原件状态，各原始站台日的分子分母，与给定原始汇总的逐组比较 |
| station_days.csv.gz、station_totals.csv | 每种规则至少一行的站台日、各站台全期合计。start 是首段起点，reached 是门槛对应行，end 是该段末行，longest 是当日最长段 |
| sensitivity.csv、overlap_counts.csv、overlap_by_station_day.csv | 三种规则、两种整日门槛口径、不同连续条数、三个期间的结果和命中交集 |
| alerts.csv、middle_alerts.csv | 任一筛查过线的记录。前者涵盖全部方案，后者只列中间站 20 条版 |
| candidate_rows.csv.gz | 至少一种方案过线的站台日完整原始行和配对标记 |
| verified_20.csv、middle_evidence.csv | 达到连续 20 条的逐日首段及原件核对。raw_known_inside 表示首段两端之间在原始混排中仍有到站值的行数，move_known_inside 限于移动时刻存在的记录 |
| three_stops.csv、representatives.csv | 中间站首次过线段的逐车次 A、B、C 证据，三种方案首段前一条、首条、第 20 条、末条和后一条 |
| filtered_valid_rows.csv、daily_only.csv | 首段内被筛掉的有值行，及仅整日比例达到主门槛的组 |
| verification.json | 逐车次复查的范围及保留、剔除原因 |

| compare.py、comparison.json | 先重建结果，再逐项核对 ../../data/stops/stop_alerts.csv 及 stop_monitor.json |
| supplement.py、contrasts_20.csv、move_only_20.csv、wood_island_exclusions.csv | 中间站 10 个站台日、筛选后新增的站台日及指定蓝线区间两条排除证据 |
