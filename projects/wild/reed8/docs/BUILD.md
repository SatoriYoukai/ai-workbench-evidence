# Reproducing Reed 8

Use a clean scratch directory and run commands from the `reed8` project root. Keep the packaged source, evidence and compiled artifacts intact. No command here programs a board. Python 3.10.11 and Node.js 24.18.0 were used on Windows x64. The separate OLS compatibility test uses Linux.

## Toolchain

| Archive used | SHA-256 |
|---|---|
| [OSS CAD Suite Windows x64 2026-12-31](https://github.com/YosysHQ/oss-cad-suite-build/releases/download/2026-12-31/oss-cad-suite-windows-x64-20261231.tgz) | `862eb1356830079e789673d58fcb4d82433fd23c8417a885860c1d05e60e314b` |
| [xPack RISC-V GCC 15.2.0-1](https://github.com/xpack-dev-tools/riscv-none-elf-gcc-xpack/releases/download/v15.2.0-1/xpack-riscv-none-elf-gcc-15.2.0-1-win32-x64.zip) | `85ef714dacd273b1dadf4af4892774520ac01915bfa6da816a56e7e41591e09e` |
| [WASI SDK 35](https://github.com/WebAssembly/wasi-sdk/releases/download/wasi-sdk-35/wasi-sdk-35.0-x86_64-windows.tar.gz) | `1b7b1a913800d15a033e70ec0d2ea5809023e683e08d0d57fd88c752545935ab` |

The build uses Yosys 0.72+162 `4d3a41fae`, nextpnr-ice40 0.11.1-263 `f6fc8a4a`, IceStorm, Icarus Verilog 14 development `3d9bdcc7e`, and clang 23.1.6. Tool versions, host OS, seed, line endings and build arguments can change a result. The archived digests describe this run. The optional differential test uses Unicorn 2.1.4. The [browser test](../verification/reader/读者复验.md) uses Chrome and playwright-core. The host tests use standard-library Python. pySerial 3.5 is needed only for a real port.

## Rebuild

Example PowerShell session. Replace the three example installation paths. Ensure `python` and `node` still resolve to the intended executables after setting PATH. The cross prefix defaults to `riscv-none-elf-`.

```powershell
$cad = 'C:/tools/oss-cad-suite'
$gcc = 'C:/tools/xpack-riscv-none-elf-gcc-15.2.0-1'
$sdk = 'C:/tools/wasi-sdk-35.0-x86_64-windows'
$env:PATH = "$cad/bin;$cad/lib;$gcc/bin;$env:PATH"
$env:PYTHONUTF8 = '1'
$cells = "$cad/share/yosys/ice40/cells_sim.v"
$runtime = "$cad/share/yosys/include/backends/cxxrtl/runtime"
python build.py board --seed 1 --work build/main
python browser/build.py --work build/main/browser --firmware build/main/firmware.hex --clang "$sdk/bin/clang++.exe" --runtime "$runtime" --out build/main/rtl.js
python board/export.py --work build/main --out build/export
Get-FileHash build/main/reed8.bin,artifacts/reed8.bin
Get-FileHash build/main/browser/reed8.wasm,artifacts/reed8.wasm
```

Each command must exit successfully. The build packs the configuration, unpacks it and packs it again. The two binaries must agree. The export utility converts tool-specific absolute source prefixes in logs and netlist attributes to portable prefixes. [Before and after hashes](../evidence/source-paths.json) identify each normalization. Simulator logs use project-relative locations for their final `$finish` lines. The portable archive is [mapped.zip](../evidence/mapped.zip). It includes the synthesis and routed JSON, zero-delay mapped Verilog, ASC, generated CXXRTL and synthesis scripts.

## Exercise the design

These commands use the new build when shown explicitly. The co-simulation, packaging and reconstruction commands read the **distributed** artifacts by default. The unit and integration tests do not require an FPGA. The mapped run can take tens of minutes on a desktop CPU.

```powershell
python -B -m unittest discover -s host -p "test_*.py"
python verification/isa/run.py --prefix riscv-none-elf- --work build/isa
python verification/capture/run.py --work build/capture --cells "$cells"
python verification/capture/audit.py --work build/capture
python verification/formal/prove.py --work build/formal
python verification/formal/prove_memory.py --work build/memory
python verification/system/run.py --work build/system --firmware build/main/firmware.hex --cells "$cells"
python verification/system/run.py --work build/mapped --mapped build/main/reed_mapped.v --cells "$cells" --timeout 8400
python verification/packing/run.py --work build/packing --cells "$cells"
python verification/physical/run.py --work build/physical --cells "$cells"
node browser/check.cjs build/main/rtl.js --full
python verification/cosim/run.py --work build/cosim
python browser/package.py --out build/Reed8.html
```

`browser/package.py` bundles the **packaged** model and evidence. This keeps a new build from silently inheriting an old test report. To rebuild a new release, first rerun the relevant checks and update the corresponding source and artifact hashes. The [blind inputs](../verification/blind/REPRODUCE.md), [differential test](../verification/oracle/README.md), [UART regression](返修记录.md), [OLS bridge](../verification/ols/README.md) and [decoder regression](../upstream/README.md) have their own instructions.
