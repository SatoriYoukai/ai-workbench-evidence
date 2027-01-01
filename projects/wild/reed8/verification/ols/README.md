# OLS compatibility check

The stock OLS driver in sigrok-cli [identified Reed 8](evidence/rtl/show/device.txt) and captured 1,000 samples on eight channels at 500 kHz. The endpoint was a **CXXRTL simulation of the top-level RTL running the alternate SUMP firmware**. A private Linux PTY connected the driver to the simulated UART pins. A local adapter supplied missing virtual-port metadata. No physical board or serial device was involved.

| Simulated input | Trigger | First I²C START | I²C STOP | Stock CLI session |
|---|---|---:|---:|---|
| [Original recording](evidence/rtl/d2/report.json) | D2 high | 10 | 552 | [Open .sr](evidence/rtl/d2/capture.sr) |
| [Original recording](evidence/rtl/free/report.json) | None | 10 | 552 | [Open .sr](evidence/rtl/free/capture.sr) |
| [16 low D2 samples first](evidence/rtl/late-d2/report.json) | D2 high | 10 | 552 | [Open .sr](evidence/rtl/late-d2/capture.sr) |
| [16 low D2 samples first](evidence/rtl/late-free/report.json) | None | 26 | 568 | [Open .sr](evidence/rtl/late-free/capture.sr) |

The first two captures both match [the original bytes](../../examples/rtc.bin) and all 115 [I²C annotations](../../examples/rtc.sigrok.txt). D2 is high throughout that input, so these two runs alone cannot tell whether the trigger matters. The second pair supplies [the same delayed input](evidence/rtl/late-d2/driven-probes.bin) to both modes. The probe driver holds D2 low for 16 sample intervals after arming, presents the first 984 original samples, then holds the final idle value. The triggered capture skips the low prefix and reproduces the original bytes. The immediate capture keeps the prefix. All 115 [annotation spans](evidence/rtl/late-free/i2c.txt) move later by 16 samples, or 32 µs.

For each capture sigrok-cli reopened its saved session, checked the rate and channel count, converted it to binary and decoded I²C. The test compared all 1,000 bytes both on the UART in reverse order and in the session in chronological order. The [recorded inputs and file hashes](evidence/rtl/inputs.json) identify the tested firmware, generated model, stock tools and evidence. To check the archive offline from the project root, run `python3 -IBS verification/ols/check_evidence.py`. This step uses Python 3.10+ and does not rebuild or rerun the simulation.

### Separate Python replay tests

These checks exercise the host with a Python responder that returns a known recording. Its [discovery output](evidence/fake-show.txt) and captures provide a reference for the driver. They do not exercise the RTL or firmware.

| Replay case | Driver result |
|---|---|
| [1SLO, D2 high](evidence/fake-d2.json) | 1,000 bytes match. [Open the session](evidence/fake-d2.sr) |
| [1SLO, no trigger](evidence/fake-free.json) | 1,000 bytes match |
| [1ALS, D2 high](evidence/fake-als.json) | 1,000 bytes match |

The regular [Reed 8 client](../../host/README.md) speaks a different protocol. To run the OLS tests against the RTL, build the alternate firmware below.

## Reproduce on Linux

Use the matching [official Linux AppImage](https://sigrok.org/wiki/Downloads#Linux_AppImage_binaries), extracted with `--appimage-extract`. The tested versions were sigrok-cli `0.8.0-git-f44dd91`, libsigrok `0.6.0-git-883c2ac` and libserialport `0.1.1` on Ubuntu 22.04 x86-64. See the [pinned AppImage hash](../../upstream/README.md#pinned-inputs). Run from the repository root.

```sh
APPDIR=/path/to/squashfs-root
WORK=$(mktemp -d)
cc -O2 -fPIC -shared verification/ols/pty_metadata.c -ldl -o "$WORK/pty_metadata.so"
run_reed_ols() {
    python3 verification/ols/run.py --appdir "$APPDIR" --adapter "$WORK/pty_metadata.so" "$@"
}
run_reed_ols --out "$WORK/show" --fake --identify-only
run_reed_ols --out "$WORK/d2" --fake
run_reed_ols --out "$WORK/free" --fake --trigger free
run_reed_ols --out "$WORK/als" --fake --identity 1ALS
```

The [test harness](run.py) opens its own Linux PTY. It does not scan ports or connect to hardware. Use a new destination each time. Each complete run writes `report.json`, `capture.sr`, `wire-samples.bin`, `samples.bin` and `i2c.txt`. The report includes actual driver requests, short replies, hashes and local elapsed times. Its `reply_ms` measures the interval from assembling a command group to receiving the final reply line and forwarding all bytes to the PTY. For streamed discovery responses, `first_byte_ms` measures time to the first byte. These are wall-clock measurements on the test host.

### Build the simulated endpoint

Keep the same `WORK`, `APPDIR` and `run_reed_ols` definitions. This step uses a RISC-V bare-metal toolchain, Yosys with its CXXRTL headers, and a native C++17 compiler. The [alternate firmware](../../extras/ols-firmware/main.c) replaces only the entry point in a separate build. The [pin bridge](../../extras/ols-bridge/runner.cpp) drives the UART RX pin and waits for the busy LED before applying the eight probe inputs. The [UART monitor](../../browser/driver.cpp) samples the TX pin, checks start and stop bits and assembles reply octets. The [SPRAM model](../../browser/spram.v) supplies simulated block memory.

```sh
python3 build.py firmware --main extras/ols-firmware/main.c --work "$WORK/ols-fw"
mkdir "$WORK/model"
cp rtl/*.v browser/spram.v browser/driver.cpp extras/ols-bridge/runner.cpp \
    "$WORK/ols-fw/firmware.hex" "$WORK/model/"
CXXRTL="${CXXRTL:-$(yosys-config --datdir)/include/backends/cxxrtl/runtime}"
(
    cd "$WORK/model" || exit 1
    yosys -q -p '
        read_verilog -sv reed_capture.v reed_cpu.v reed_top.v reed_uart.v spram.v
        hierarchy -check -top reed_top
        proc
        flatten
        opt
        memory_collect
        opt_clean
        check -assert
        write_cxxrtl -g0 -O5 model.cc
    ' &&
    g++ -std=c++17 -O2 -fno-exceptions -DNDEBUG -I"$CXXRTL" runner.cpp -o ols-pins
)
model="$WORK/model/ols-pins"
run_reed_ols --out "$WORK/rtl-show" --identify-only --pins "$model"
run_reed_ols --out "$WORK/rtl-d2" --pins "$model"
run_reed_ols --out "$WORK/rtl-free" --trigger free --pins "$model"
run_reed_ols --out "$WORK/rtl-late-d2" --delay-d2 --pins "$model"
run_reed_ols --out "$WORK/rtl-late-free" --delay-d2 --trigger free --pins "$model"
```

If your distribution ships separate Yosys development files, set `CXXRTL` to the installed runtime directory. In the tested setup, xPack RISC-V GCC 15.2.0 built the 972-byte firmware image, Yosys 0.72+162 (`4d3a41fae`) generated the model, and Ubuntu G++ 11.4.0 compiled the bridge with static libstdc++ and libgcc. The CXXRTL generator warned that feedback wires require delta cycles. The bridge uses `dut.step()` on each half-cycle so the runtime can perform those updates. The model advances by 104 clocks per UART bit and 24 clocks per sample. Physical timing and board signal integrity remain untested.

### Why the virtual port needs an adapter

The tested [TCP serial backend](https://github.com/sigrokproject/libsigrok/blob/883c2ac12b1de17c6a99c7aba833c38ea5e8006c/src/serial_tcpraw.c#L315-L326) lacks transmit drain and available-byte reporting. A localhost test with `ols:conn=tcp-raw/127.0.0.1/<port>` stopped after the first reset byte. The OLS driver [requires a successful drain](https://github.com/sigrokproject/libsigrok/blob/883c2ac12b1de17c6a99c7aba833c38ea5e8006c/src/hardware/openbench-logic-sniffer/protocol.c#L29-L64) and checks for queued replies during identification. A plain Linux PTY also lacks the [sysfs device metadata expected by libserialport](https://github.com/sigrokproject/libserialport/blob/libserialport-0.1.1/linux.c#L42-L60).

The local [PTY adapter](pty_metadata.c) is loaded with `LD_PRELOAD` only for the acquisition subprocess. It supplies a missing virtual sysfs entry for the selected PTY and treats unsupported modem-line queries and changes as passive lines. It leaves the executable, shared libraries, byte I/O and protocol handlers unchanged. The conversion and decoding processes run without this adapter. No system files, serial devices or port permissions are changed. The local build used TinyCC 0.9.27 and GNU ld 2.38. The command above uses the ordinary system C compiler.

## Exact capture profile

The equivalent stock command on the private PTY is shown below. The harness supplies the PTY, adapter and output location.

```sh
sigrok-cli -l 4 -d "ols:conn=$PRIVATE_PTY" -c samplerate=500000 \
    --samples 1000 -O srzip -o capture.sr --triggers 2=1
```

The nominal serial link is 115200 baud, 8N1. The four groups below are [captured driver output](evidence/rtl/d2/report.json). Group boundaries are for transport to the model. A real serial stream has no such framing.

| Step | Host bytes in hexadecimal | Reply |
|---|---|---|
| Reset and identify | `00 00 00 00 00 02` | `31 53 4c 4f` (ASCII `1SLO`) |
| Metadata | `04` | `01 52 65 65 64 20 38 00 40 08 21 00 01 00 00 23 00 3d 09 00 41 01 00` |
| Configure and arm | See below | 1,000 octets in reverse chronological order |
| Reset after capture | `00 00 00 00 00` | Empty |

```text
00 00 00 00 00   reset before explicit trigger
c0 04 00 00 00   stage 0 mask D2
c1 04 00 00 00   stage 0 value D2 high
c2 00 00 00 08   start on this stage
80 c7 00 00 00   OLS divider field 199
81 f9 00 f9 00   read and delay counts, both 249
82 3a 00 00 00   low group enabled, internal clock, noise-filter flag set
01               arm
```

The [metadata parser](https://github.com/sigrokproject/libsigrok/blob/883c2ac12b1de17c6a99c7aba833c38ea5e8006c/src/hardware/openbench-logic-sniffer/protocol.c#L160-L308) interprets `40 08` as eight channels, the four-byte big-endian fields after `21` and `23` as 65,536 bytes and 4 MHz respectively, and `41 01` as protocol version 1. Long command payloads use little-endian fields. Without an explicit trigger the driver omits the second reset sequence and sets both mask and value to zero. The remaining commands stay identical.

- **Rates.** The [driver uses a fixed 100 MHz reference](https://github.com/sigrokproject/libsigrok/blob/883c2ac12b1de17c6a99c7aba833c38ea5e8006c/src/hardware/openbench-logic-sniffer/protocol.c#L309-L343). A field of 199 means 100 MHz / 200 = 500 kHz. Reed 8 must use 12 MHz / 24. The two clocks allow exact common division when the OLS divisor is 25k and the hardware divisor is 3k, for positive integer k within the divider limits. Use whole-Hz common rates for exact integer metadata. The 4 MHz maximum does not make every frequency in the driver's generic range valid.
- **Trigger and record length.** The [driver counts four-sample blocks](https://github.com/sigrokproject/libsigrok/blob/883c2ac12b1de17c6a99c7aba833c38ea5e8006c/src/hardware/openbench-logic-sniffer/protocol.c#L596-L681). Here both fields encode (249 + 1) × 4 samples. At zero capture ratio, the single-stage trigger index computed by this driver is −1, its no-marker sentinel. The session contains no separate trigger marker. D2 is high throughout this fixture. A model can hold D2 low beforehand and present the first fixture sample to trigger acquisition.
- **Timing.** [Discovery](https://github.com/sigrokproject/libsigrok/blob/883c2ac12b1de17c6a99c7aba833c38ea5e8006c/src/hardware/openbench-logic-sniffer/api.c#L136-L210) waits 20 ms after each inquiry before looking for bytes. Both `1SLO` and `1ALS` are accepted. The simulated firmware returns `1SLO`. [During acquisition](https://github.com/sigrokproject/libsigrok/blob/883c2ac12b1de17c6a99c7aba833c38ea5e8006c/src/hardware/openbench-logic-sniffer/protocol.c#L357-L378), timeouts are ignored before the first sample. Once streaming starts, a [100 ms idle interval](https://github.com/sigrokproject/libsigrok/blob/883c2ac12b1de17c6a99c7aba833c38ea5e8006c/src/hardware/openbench-logic-sniffer/api.c#L464-L471) can end the transfer. The bridge streams discovery bytes individually and buffers the full sample block before delivery. This test cannot establish physical inter-byte timing.
- **Scope.** Only the profile above and its stated variants have been checked. Driver menu entries for multi-stage triggers, pretrigger ratios, RLE, external clocks, filtering and test patterns do not imply that the endpoint implements them. The stock driver sets the filter flag automatically.

## External UART model interface

`--pins PROGRAM` runs `PROGRAM <probe-file> 24 --stream-discovery`. For another simulator, pass `--backend PROGRAM [ARG ...]` as the final arguments. The external process must first print `READY` and flush. Each subsequent stdin line contains the actual driver bytes as contiguous hex. For ID and metadata the simulator may return individual UART bytes as lines like `+31`. End each exchange with one line of contiguous hex for the remaining bytes, or a blank line when none remain. Flush each line and send diagnostics only to stderr. Exit successfully on EOF.

With full-response buffering, the initial model runs missed the metadata deadline. The driver reported no metadata and sent `81 ff ff ff ff 82 02 00 00 00`, which the harness rejected. Streaming the actual decoded UART bytes gave a first metadata byte in 2.213–3.353 ms across the five archived runs. A slow or heavily loaded host can still miss the discovery deadline. See `failed.log` for driver diagnostics and `backend.log` for simulated cycle and byte counts.

The harness checks the incoming command prefix before forwarding each group. It compares every returned byte against the independent expectation and then rereads the resulting session. It never falls back to replay if the external model fails. An external run is evidence about that model only when its implementation and inputs are independently identified.
