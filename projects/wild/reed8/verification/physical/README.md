# Checking the configured logic

[Recorded settings](../../evidence/physical-settings.json) · [Run the check](run.py) · [Independent boot RAM reconstruction](../packing/README.md)

The test asks whether the settings observed inside the packed file agree with the logic described by the routed netlist. It unpacks a fresh copy of [the bitstream](../../artifacts/reed8.bin) with IceStorm. It takes connectivity and placement from the paired `routed.json` in [the netlist archive](../../evidence/mapped.zip). A bitstream alone is insufficient for this check.

| Quantity | Observed |
|---|---:|
| Placed logic cells | 2,356 |
| Four-input LUT truth-table bits compared | 37,696 |
| Connected LUT inputs recovered from routed pin aliases | 6,644 |
| Truth tables whose raw bit sequence changed with pin order | 1,764 |
| Enabled registers / carry cells | 707 / 309 |
| Carry cells with swapped data inputs | 162 |
| EBR initialization bits specified in both inputs | 65,536 |
| EBR initialization bits unspecified in JSON, read from the image | 12,288 |

## Run

From the project root, with Python 3.10+ and IceStorm on PATH, choose a new work directory.

```sh
python verification/physical/run.py --work build/configuration
```

Add `--cells /path/to/share/yosys/ice40/cells_sim.v` for a short Icarus pin simulation of the generated Verilog. Adding `--full` runs the longer system test. The full test recorded in [mapped-full](../../evidence/mapped-full/summary.json) is a separate run of the synthesis netlist.

[The short simulation](../../evidence/physical-boot/summary.json) returned 16 expected samples after 145,245 clocks. The underlying test runner reports the generic `mapped_netlist` mode because the design is supplied as a single generated Verilog file. The `from_image.v` digest in the simulation record must match `generated_verilog_sha256` in the settings record. The testbench reads only pins. This remains a zero-delay simulation.

## Method

1. Take each LUT's position from its placed BEL. Read its two configuration rows using the field order documented by [IceStorm](https://github.com/YosysHQ/icestorm/blob/main/icebox/icebox.py). The same rows encode register enable, set/reset, asynchronous reset and carry behavior.
2. Routing can change the physical order of LUT inputs. Read each physical-input to logical-input alias from the `ROUTING` entry of the corresponding net. Require an injective assignment and the same connected signal IDs as at the logical cell. Complete unused input positions in increasing order. For each of the 16 physical addresses, compare the stored output bit with the output at the corresponding logical address. In carry cells the two data inputs can swap while preserving the majority function.
3. Read each powered EBR's clock polarities, modes and initialization rows. Verify the positions for which the routed data supplies a definite bit. The three EBRs with unspecified initial state outside the firmware are initialized here from the unpacked bits. The rest of the verification suite also runs against separate models.
4. Generate `from_image.v` using those recovered settings, physical LUT input assignments, paired connectivity and the I/O, global buffer and SPRAM connections supplied by nextpnr. Scalar SPRAM pin names are reassembled into the vectors used by Yosys. No project RTL or firmware file is compiled into this simulation.
5. Flip one LUT bit and one register-enable bit in separate temporary copies. Repack, unpack and require rejection at the particular site and field in both cases.

This is a project-specific consistency check. It does not independently decode the routing switches, verify physical wires, recover the program solely from an unknown device, or model delays. The proof and external tests in the engineering package address different questions. This particular reconstruction was reviewed by its implementer.
