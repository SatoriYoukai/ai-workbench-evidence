# Reed 8 加固补充实测报告

本报告仅汇总本补充包可核查的实测数据，不迁移原版 `../reed8` 的历史证据，也不作物理开发板结论。

## 四项源码改动核验

`patch.diff` 采用统一 LF 换行并经字节级内存回放验证，覆盖以下四个文件。

| 文件 | 原版字节 | 加固字节 | 差值 | 行改动 |
|---|---:|---:|---:|---:|
| `rtl/reed_uart.v` | 4461 | 4562 | +101 | +3 / -2 |
| `host/reed8_protocol.py` | 9649 | 9785 | +136 | +5 / -1 |
| `host/test_protocol.py` | 11962 | 13341 | +1379 | +30 / -0 |
| `verification/capture/reference.py` | 11868 | 11994 | +126 | +7 / -2 |

## 单拍毛刺压力测试对照

使用 Icarus Verilog 14.0 运行同一份独立接口测试台 `tests/stress/bench.v`（覆盖 CPB=8, 9, 15, 104, 105，共 7,522 用例）。

- 原版 `../reed8/rtl/reed_uart.v`：失败 **236/7522**（通过 7286，sc=154，sd=14，fe=68，inv=0，ctrl_fail=0，周期 `6,869,843`）。
- 加固 `patched/rtl/reed_uart.v`：失败 **0/7522**（通过 7522，sc=0，sd=0，fe=0，inv=0，ctrl_fail=0，周期 `6,869,960`）。

| 分组 | 用例数 | 原版失败明细 | 加固失败数 |
|---|---:|---|---:|
| `A_POS_CTRL` | 120 | 0 (sc=0, sd=0, fe=0) | 0 |
| `B_NEG_CTRL` | 65 | 0 (sc=0, sd=0, fe=0) | 0 |
| `C_START_1CLK` | 1344 | 112 (sc=98, sd=14, fe=0) | 0 |
| `D_DATA_1CLK` | 3008 | 0 (sc=0, sd=0, fe=0) | 0 |
| `E_STOP_1CLK` | 1008 | 0 (sc=0, sd=0, fe=0) | 0 |
| `F_B2B_1CLK` | 1592 | 84 (sc=21, sd=0, fe=63) | 0 |
| `G_EDGE_STRESS` | 385 | 40 (sc=35, sd=0, fe=5) | 0 |

## 宿主机与系统级复验记录

- 宿主机单元测试：26 项通过（`host/test_protocol.py` 16 项含 2 项新增 IDLE 状态回归测试，`host/test_host.py` 10 项）。
- 采集控制器回归（含复位同步修复）：114 项用例、`1,120,219` 周期、108 窗口 `206,264` 次读取全部通过，另附 `tests/tb_capture_reset_audit.v` 与 `tests/tb_uart_glitch_fix.v`。
- 联合仿真：21 项检查通过（`4,648,481` 时钟，主机发 `425` B、设备发 `2563` B；与本包 `reed8.wasm` 一致=`True`，与 `reed8_protocol.py` 一致=`True`）。
- 封存盲测宿主机复跑：12 次合法调用、136,016 点逐点一致，4 项负对照全部拒绝（重复既有封存向量，非新增数据、非实板证据）。

## 综合布线与静态时序估算

- 目标器件与约束：`iCEBreaker v1.0e, iCE40UP5K-SG48`，12 MHz 约束布线通过，静态时序估算 **21.55 MHz**（仅限同步路径静态估算，非实板测得）。
- 资源占用：LC `2338/5280`，RAM `19/30`，SPRAM `2/4`，SB_IO `14/39`。
- 比特流回环：`build/reed8.bin` 共 `104,090` 字节，`icepack` 解包再打包 `identical`。

## 已知边界与旧证据隔离说明

- 本包未打包盲测原始输出目录；宿主机新版复跑可基于 `../reed8/verification/blind` 既有封存向量复现，属于重复既有向量，非新增数据或实板结论。
- 原版 `../reed8` 的 `artifacts/`、`evidence/`、`lab/`、`Reed8.html`、形式化/ISA/OLS/物理启动记录仅对应原版，不自动适用于本补充包。
