# Firmware initialization in the Reed 8 bitstream

[Recorded verification](result-25b1104c.json) recovered every one of the
2,048 32-bit words in the project's UP5K image. All 8,192 bytes matched,
including the 1,424-byte firmware payload and 6,768 trailing zero bytes.
The check establishes RAM initialization under the companion netlist's
signal mapping. It does not certify all routing, startup logic, execution
behavior or physical board operation.

## Reproduce

Use Python 3.10 or newer and IceStorm's `icepack` on PATH. To include the
independent RAM read simulation, also install Icarus Verilog and supply
the path to the Yosys iCE40 cells model. Run from the repository root.

```sh
python -B verification/packing/run.py --work build/packing --cells /path/to/share/yosys/ice40/cells_sim.v
```

Without `--cells`, all physical INIT, mode, netlist, byte comparisons and
fault controls still run. The `model` entry in the report will be null.
No synthesis or place-and-route is needed. The runner reads the project's
`artifacts/reed8.bin`, `artifacts/firmware.hex`, `artifacts/firmware.bin`
and `evidence/mapped.zip`. The archive supplies `reed_top.json`,
`routed.json` and the placed ASC. Use `--synth` and `--routed` together
for separate JSON inputs. That variant omits the archived ASC repack test.

Use a private work directory. Its `recovered.hex` and `recovered.bin`
contain the logical RAM words and little-endian bytes recovered from
the physical image. `model.hex` is the separate RTL memory readout when
enabled. `summary.json` records input digests, the physical placement of
every firmware bit pair, checked field counts and negative controls.
Require exit code zero and status `PASS`.

## How the comparison works

1. The script unpacks a copy of the delivered binary with `icepack -u`.
   It reads the actual initialization rows from the resulting ASC. It
   ignores any archived copy of the unpacked data.
2. It matches powered RAM sites and their read/write modes to routed BELs.
   This image uses 19 powered EBRs. The 16 connected to the logical
   32-bit `ram_rdata` bus hold firmware. The other three serve the register
   file and UART. The UP5K configuration fields follow the
   [IceStorm tile database](https://github.com/YosysHQ/icestorm/blob/main/icebox/iceboxdb.py#L8148-L8156)
   and [IceStorm RAM interpretation](https://github.com/YosysHQ/icestorm/blob/main/icebox/icebox_vlog.py#L710-L719).
3. The checker derives address permutations from `cpu.mem_addr[12:2]`
   and bit positions from `ram_rdata` in the synthesis netlist. It
   verifies the corresponding write address and data lanes. The names
   retained by nextpnr resolve back to Yosys aliases for each of 416
   active address/data pin connections. This avoids assuming that sorted
   RAM names imply logical word order.
4. Each mode-3 block stores two bits at each of 2,048 addresses. In the
   [Yosys RAM model](https://github.com/YosysHQ/yosys/blob/main/techlibs/ice40/cells_sim.v#L1538-L1630),
   RADDR[7:0] selects a 16-bit row and RADDR[10:8] selects a bit within
   each octet. The [technology mapping](https://github.com/YosysHQ/yosys/blob/main/techlibs/ice40/brams_map.v#L75-L81)
   uses output pins 3 and 11. The checker consumes all 4,096 unique
   physical bits per block and verifies that each logical bit has exactly
   one driver.
5. With `--cells`, a generated independent Verilog harness initializes
   sixteen official SB_RAM40_4K instances from the unpacked rows, connects
   their address and data pins according to the netlists and sweeps all
   addresses with writes disabled. Unknown outputs fail. Neither the
   simulation nor the Python reconstruction reads the expected firmware.
6. The recovered words are compared to `firmware.hex` and the recovered
   bytes to `firmware.bin` plus zero padding. All 256 physical INIT fields
   are also compared directly to both JSON netlists. When the original
   placed ASC is available, packing that file must reproduce the supplied
   binary byte for byte.

## Fault controls

The runner changes one field at a time on temporary copies, repacks each
copy and unpacks the resulting binary. It requires each error to be
detected. Two cases each change one initialization bit. The third changes
only a RAM mode.

| Temporary input | Change in this run | Required response |
| --- | --- | --- |
| `payload.bin` | X6/Y11 INIT_2 bit 78 | Word 291 bit 13 differs |
| `padding.bin` | X19/Y17 INIT_F bit 255 | Word 2,047 bit 31 differs |
| `read_mode.bin` | X6/Y9 mode 3 to 2 | Mode mismatch even with identical RAM data |

These three files are negative test fixtures. Keep them separate from
the board image. To verify the standalone failure path, run the following
command after the full test. It must exit with code 1 and identify the
changed INIT field and logical word.

```sh
python -B verification/packing/run.py --work build/reject --bitstream build/packing/payload.bin
```
