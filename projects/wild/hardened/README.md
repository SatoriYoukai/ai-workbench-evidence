# Reed 8 加固补充包

本目录为原版 Reed 8（`../reed8`）的独立加固补充包，定位与 `../reed8` 并列存放。原版 `../reed8` 的全部源码、构建产物、WASM、历史测试与文档保持原样不变并明确标为原版。

## 原始目录与本补充包边界

- 原版目录 `../reed8`：保留原始发布状态及其自身证据，本包与校验脚本绝不改写其中任何字节。
- 本补充包 `hardened/`：仅收录四份修正源码、对应的新构建产物、独立压力测试与日志、统一补丁 `patch.diff`、实测报告 `REPORT.md` 与零依赖校验器 `verify.py`。

## 问题机理与四项改动

1. `rtl/reed_uart.v`：原接收器在起始位等待阶段遇到任意 1 拍高电平毛刺（`rx_bit == 0 && rx_timer != 0 && rx_line`）即中止接收并重置相位，导致单拍毛刺触发静默错字节、静默丢帧或帧错误。加固版改为 `rx_timer != CENTER && voted`，在起始首拍后改用三拍多数表决，过滤单拍高毛刺同时保留空闲短低脉冲抑制。
2. `host/reed8_protocol.py` 与 `host/test_protocol.py`：`status()` 观测到 `Status.IDLE` 时清空缓存 `_count`；`capture()` 遇到非预期 `IDLE` 时先置 `self._lost = True` 再抛出 `ProtocolError`，与文档规定的失效封闭契约一致，并新增 2 项回归测试。
3. `verification/capture/reference.py`：`tick()` 在 `rst` 置位时将两级输入同步队列清零并输出 `0`，与硬件复位行为对齐。

## 已验证结果摘要

- Icarus Verilog 14.0 单拍毛刺压力测试（7,522 用例）：原版 236/7,522 失败，加固版 0/7,522 失败。
- 宿主机协议与主机测试：26/26 通过。
- 采集验证（含复位同步修正）：114 用例、1,120,219 周期、108 窗口 206,264 次读取通过。
- 联合仿真：21 项检查通过。
- 封存盲测宿主机复跑：12 次合法调用通过、136,016 点逐点一致、4 项负对照拒绝（重复既有封存向量，非新增数据）。
- 综合布线：12 MHz 约束通过，同步路径静态时序估算 21.55 MHz，比特流解包再打包字节一致。
- 详细数据见 `REPORT.md`。

## 新旧产物对照

| 类别 | 原版旧产物（`../reed8`） | 本补充包新产物（`hardened/`） |
|---|---|---|
| FPGA 比特流 | `../reed8/artifacts/reed8.bin`（原版） | `build/reed8.bin`（加固重编） |
| 浏览器模型 | `../reed8/artifacts/reed8.wasm`、`../reed8/lab/rtl.js` | `build/reed8.wasm`、`build/rtl.js` |
| 构建记录 | `../reed8/evidence/build.json` | `build/build.json`（已去除个人路径） |
| 测试与证据 | `../reed8/evidence/*`、`../reed8/Reed8.html`（仅属原版） | `tests/stress/*`、`REPORT.md`、`manifest.json` |

## 复验与重建命令

在 `hardened/` 目录执行离线校验（仅需 Python 3.11+ 标准库，不改写任何原文件）：

```sh
python3 verify.py
python3 verify.py --materialize ../reed8-hardened
```

若在生成工作区根目录 `Round2/` 复验，请显式指定原版路径：

```sh
python3 ship-v2/wild/hardened/verify.py --orig wild/reed8
python3 ship-v2/wild/hardened/verify.py --orig wild/reed8 --materialize ship-v2/wild/reed8-hardened
```

使用 Icarus Verilog 14.0 复跑独立单拍毛刺对照与定点回归（在 `hardened/` 目录执行）：

```sh
iverilog -g2012 -s tb_independent_uart -o /tmp/sim_orig.vvp ../reed8/rtl/reed_uart.v tests/stress/bench.v
vvp /tmp/sim_orig.vvp +LABEL=original
iverilog -g2012 -s tb_independent_uart -o /tmp/sim_cand.vvp patched/rtl/reed_uart.v tests/stress/bench.v
vvp /tmp/sim_cand.vvp +LABEL=candidate +STRICT=1
iverilog -g2012 -o /tmp/sim_glitch.vvp patched/rtl/reed_uart.v tests/tb_uart_glitch_fix.v
vvp /tmp/sim_glitch.vvp
```

在 `--materialize` 生成的全新源码目录 `../reed8-hardened` 中复跑宿主机测试、采集验证、重建与封存盲测复跑（其 `verification/blind/` 对应既有 [../reed8/verification/blind](../reed8/verification/blind) 封存套件并剔除原版 `first`/`second` 历史结果，不修改 `../reed8`）：

```sh
cd ../reed8-hardened
python3 -B -m unittest discover -s host -p "test_*.py"
python3 verification/capture/run.py --work build/capture --cells "<oss-cad>/share/yosys/ice40/cells_sim.v"
python3 build.py board --seed 1 --work build/main
python3 browser/build.py --work build/main/browser --firmware build/main/firmware.hex --clang "<wasi-sdk>/bin/clang++" --runtime "<oss-cad>/share/yosys/include/backends/cxxrtl/runtime" --out build/main/rtl.js
cd verification/blind
node run.cjs ../../build/main/rtl.js hardened
python -IBS -X utf8 verify.py hardened
```

## 加固版封存盲测宿主机复跑

加固版已完成宿主机上的新版盲测复跑：在 `board/reed8/verification/blind` 依次执行 `node run.cjs ../../build/main/rtl.js hardened` 与 `python -IBS -X utf8 verify.py hardened`，12 次合法调用全部通过，136,016 个采样点逐点精确一致，4 项非法参数负对照全部拒绝。该复跑重复使用既有 [../reed8/verification/blind](../reed8/verification/blind) 封存向量，并非新增独立数据，亦非真实 FPGA 开发板实测；`--materialize` 生成的干净源码树同样基于既有 [../reed8/verification/blind](../reed8/verification/blind) 封存套件（剔除原版 `first`/`second` 输出），绝不改写 `../reed8`。

## 窄范围限制与未验证项

- **无实板验证**：本设计未烧录至真实 iCEBreaker FPGA 开发板，不做电气特性、亚稳态或实板串口结论。
- **时序仅为静态估算**：布线报告中的频率仅反映同步路径静态时序模型。
- **不迁移旧宣称**：原版 `../reed8` 的 `Reed8.html`、映射后全系统仿真、物理启动、形式化证明、ISA、OLS 与原版 `first`/`second` 盲测归档均仅对应原版，不自动继承至本加固版。
- **盲测复跑边界**：加固版已完成宿主机封存盲测复跑，但仅重复既有封存向量而非新增独立数据，且不能替代真实 FPGA 开发板验证。

## 人类与人工智能分工

- 项目作者（人类）：提供自有 Reed 8 原始工程，定义加固范围与边界，在本机运行 FPGA 综合布线/仿真/宿主机工具链，并审定公开发布内容。
- 人工智能代理：分析缺陷机理，起草最小源码补丁，编写独立压力测试台、校验脚本与说明文档。
- 独立第三方人工复核与真实硬件测试仍待开展。
