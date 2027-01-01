# Reed 8

Eight input channels, a 65,536-sample circular buffer, a small RV32I processor and a serial client for an iCEBreaker v1.0e. The primary deliverables are [an offline instrument](../Reed8.html), [the FPGA configuration](artifacts/reed8.bin), [the compiled simulation](artifacts/reed8.wasm) and a reproducible engineering record. **The design has not been run on a physical board.**

[中文导览](../README.md) · [Interface specification](docs/interfaces.md) · [Provenance and board pins](docs/inputs.md) · [Host commands](host/README.md) · [Notices](THIRD_PARTY.md)

## Try the system

Save [Reed8.html](../Reed8.html) locally and open it in a browser with JavaScript and WebAssembly enabled. The page contains the model and data. It needs no server or installation. Run a clock recording, change its SQWE bit, run it again, then inspect or save the received bytes. The register changes from `03` to `13`. The live exercise modifies simulated input. It neither programs a board nor drives a clock chip.

The HTML uses [the pin driver](browser/driver.cpp) to supply reset, probe levels and UART RX to a Yosys-generated CXXRTL model. The driver samples TX line transitions. The design must issue a valid start bit, eight serial data bits and a valid stop bit before an octet reaches the browser. The [JavaScript bridge](browser/replay.js) parses the resulting messages. The CPU executes the [same firmware](firmware/main.c) used in the FPGA image. A [synchronous SPRAM model](browser/spram.v) substitutes for the hard memory primitive in the two-state browser simulation.

Replaying an array is a controlled digital experiment. The harness arranges a trigger from the input, holds levels outside the recording where needed and uses a preparatory change for constant inputs. It compares byte order and values. It does not reproduce asynchronous edge placement, sensor accuracy or electrical behavior. The LCD and SPI quick modes retain the endpoints of each run of identical values. Full mode uses the prepared segments described in the [capture plan](verification/blind/PLAN.md). Displayed protocol values come from software decoding of logic bytes.

## Verify a downloaded copy

Keep `Reed8.html` next to the `reed8` directory. From this directory run the first command using Python 3.10+. The optional second command also runs the actual model with Node.js. Neither command installs software or opens a hardware port.

```sh
python -IBS -X utf8 verify.py
python -IBS -X utf8 verify.py --simulate
```

The verifier checks the supplied file digests and relationships among the firmware, bitstream, routing, simulation, captured samples and software results. It regenerates the HTML in a temporary directory and compares all bytes. It also checks two blind runs and five archived OLS cases. The digest list is a consistency check. A third party has not signed or timestamped it.

## What was run

| Question | Reproduction and evidence |
|---|---|
| Does the integrated device boot and respond? | [RTL](evidence/system/summary.json) and [post-synthesis netlist](evidence/mapped-full/summary.json) each ran 1,869,675 clocks. Both produced the same [26 exchanges](evidence/mapped-full/frames.json) and 1,000 captured bytes. The mapped run gets its firmware from the compiled EBR initialization. |
| Can a separate client read it? | [The production Python driver](verification/cosim/run.py) exercised [21 checks](evidence/cosim/summary.json) on the compiled model. The [stock sigrok-cli driver](verification/ols/README.md) used separate SUMP firmware and a private virtual serial port. Its four captures distinguish immediate and triggered starts. |
| Does the CPU implement the tested behaviors? | [43 rv32ui tests and three negative controls](verification/isa/README.md), [trap cases](evidence/traps.log), [Unicorn comparison](verification/oracle/README.md) and [mutation study](verification/oracle/mutations/README.md). No architecture certification. |
| Can the capture controller wrap, abort and read the right byte? | [114 cases](verification/capture/README.md) and [induction under a symbolic RAM model](verification/formal/README.md). No claim about eventual arrival of an external trigger. |
| Does the image match the design? | [8,192 boot RAM bytes](verification/packing/README.md) and [37,696 LUT bits](verification/physical/README.md) checked using the paired netlists. A [short pin simulation](evidence/physical-boot/summary.json) ran 145,245 clocks with reconstructed settings and returned the expected 16 bytes. |
| What does the placement show? | [Resource counts](evidence/build.json), [routed timing](evidence/placement.json) and [interactive layout](lab/placement.html). The 12 MHz constraint passes. The 21.08 MHz estimate concerns synchronous paths only. |
| Can a reader challenge the output? | [Prepared blind inputs](verification/blind/README.md), [offline browser checks](verification/reader/读者复验.md), [corrective work](docs/返修记录.md) and [a DS1307 decoder regression with two patches](upstream/README.md). |

## Rebuild and run

Follow [the build guide](docs/BUILD.md). The [primary protocol](docs/interfaces.md) and [OLS firmware profile](extras/ols-firmware/README.md) are separate configurations. The project is organized by one person with AI engineering agents. Separate test authors and reviewers were AI agents. Independent human review and board validation remain open.
