# Reed 8 End-to-End Serial System Verification

External-port-only Icarus Verilog + Python 3.10+ verification of `reed_top` running compiled RV32I C firmware over bit-accurate 8N1 serial (`104` FPGA clocks/bit at a `12 MHz` virtual clock, effective `115,384.615` baud).

The testbench (`tb_system.v`) connects exclusively to the 7 documented top-level ports (`clk`, `btn_n`, `uart_rx`, `uart_tx`, `probes`, `led_g_n`, `led_r_n`) with no `force`, preload, or hierarchical internal peeks. It continuously checks for CPU traps (`led_r_n === 0`), unknown outputs (`X`/`Z`), unsolicited boot serial traffic, and bounded cycle timeouts.

## Usage (run from repository root `reed8/`)

### 1. Normal RTL Mode
Compiles `cells_sim.v`, `rtl/*.v`, and `tb_system.v` with `-g2012 -DNO_ICE40_DEFAULT_ASSIGNMENTS -s tb_system`, loading `--firmware` into `<work>/firmware.hex`:

```sh
python3 verification/system/run.py --work build/sys-rtl --cells cells_sim.v --firmware build/firmware.hex
```

### 2. Post-Synthesis Mapped Netlist Mode (`--mapped`)
Compiles **only** `cells_sim.v`, the Yosys `write_verilog -noattr` post-synthesis netlist (`reed_mapped.v`), and `tb_system.v` with `-g2012 -DNO_ICE40_DEFAULT_ASSIGNMENTS -DMAPPED_NETLIST -s tb_system` (instantiating `reed_top` with no parameters):

```sh
python3 verification/system/run.py --work build/sys-mapped --cells cells_sim.v --firmware build/firmware.hex --mapped build/reed_mapped.v
```

Provenance rules in `--mapped` mode:
- `--firmware` is hashed and recorded solely as a provenance witness; it is **not** passed to `iverilog` or `vvp`.
- No `firmware.hex` is placed or allowed inside `--work`; all EBR firmware initialization comes directly from the `SB_RAM40_4K` `INIT_*` parameters embedded inside the mapped netlist.
- Simulation is **zero-delay functional** gate/primitive verification against Yosys `ice40/cells_sim.v` (no SDF back-annotation or post-route timing).

### 3. Faster Optional Modes (RTL or `--mapped`)
- `--smoke`: Runs the same 26-transaction protocol, error/recovery, busy/abort, and second-capture suite at nominal `104` clocks/bit, capturing the first `64` samples of `examples/rtc.bin` instead of `1000`.
- `--boot-check`: Runs genuine boot check, `I` (identify), `A` (16-sample level capture with distinct external probe pattern), `S` (status poll), and `R` (readout with full framing, checksum, and byte-exact verification).

## Evidence Written to `--work`
- `captured.bin` — Exact captured readout bytes (`examples/rtc.bin` in full/smoke mode; 16-byte synthetic waveform in `--boot-check`).
- `frames.log` / `frames.json` — Raw wire hex frames, cycle timestamps, decoded fields, and independent Python checksum verification.
- `summary.json` — Portable report (no host absolute paths or machine names) recording SHA-256 hashes, provenance booleans, effective UART parameters, exact commands, and transaction counts.
- `compile.log`, `sim.log` — Full `iverilog` and `vvp` output logs.
