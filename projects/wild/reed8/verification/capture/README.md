# Reed 8 capture verification

The [recorded full run](result-b43a9580.json) checked CPU-independent capture
RTL revision `b43a9580` using both official four-state iCE40 SPRAM cells.
It passed 18 directed and 96 seeded random cases. Status matched every one
of 1,120,219 rising edges. The test read every index of all 108 completed
windows, including three complete 64 KiB acquisitions. Six other acquisitions
were intentionally cancelled by abort or reset. The 206,264 checked output
bytes include repeats during address holds.

## Reproduce

Use Python 3.10 or newer and Icarus Verilog with `iverilog` and `vvp` on
PATH. No third-party Python packages are required. From the repository root,
replace the cells file argument with the path supplied by the installed
Yosys or OSS CAD Suite.

```sh
python -B verification/capture/run.py --work build/capture --cells /path/to/share/yosys/ice40/cells_sim.v
python -B verification/capture/audit.py --work build/capture
```

The default seed is `0xc8`. Use `--seed` and `--random` to vary the
random tests. `--quick` skips all three large windows and the maximum divider
test. A rerun in the same output directory replaces the prior simulation
artifacts. The runner compiles with `-g2012 -DNO_ICE40_DEFAULT_ASSIGNMENTS`
and checks the generated Icarus file table to confirm that the two
`SB_SPRAM256KA` instances use definitions from the supplied model.
It never enables `REED_SIM`. The report includes SHA-256 digests of the
selected model, RTL, checker, vectors and actual full-window outputs.

## What the tests observe

The Verilog monitor uses only the module ports. The Python reference holds
a chronological deque of at most N octets. It samples the raw probe value
from two clock edges earlier at times D, 2D, 3D and so on after arm.
Trigger eligibility uses the number of real samples before the current one.
The edge detector compares successive sampled conditions, even while the
external input changes on intervening clocks. Once triggered, the reference
retains N−P−1 more samples. No model of physical bank addresses or RTL
write pointers is needed.

The monitor compares busy, triggered and done after each clock edge.
Configuration pins vary continuously after arm. For every completed window
it checks each read address after two stable rising edges and checks held
outputs again. It also changes addresses on successive clocks before
settling, revisits boundaries in non-sequential order and verifies that a
completed capture stays frozen. Separate negative controls inject unknown
status and unknown read data. A run fails if either control escapes detection.

| Boundary | Stimulus |
| --- | --- |
| Smallest window | Single-sample level and edge captures, same-edge trigger and completion |
| Two-stage synchronization | A one-clock matching probe on the arm edge, with D of 1 and 2 |
| Trigger qualification | True during prefill, already high at eligibility, first eligible edge, long no-match waits |
| Cancellation | Abort or reset concurrent with arm, including the trigger or final sample edge, then restart |
| Longest divider | D = 65,536, three sampled octets, masked edge at P = 1 |
| Full capacity | N = 65,536 with P of 0, 65,535 and 32,768 |

The late edge case takes 229,375 samples before finishing. Its oldest retained
sample has ordinal 163,839, or 32,767 modulo 65,536. The chronological sweep
therefore crosses the half-buffer boundary and wraps through zero. Each
full-window output in the saved run contained all 256 possible byte values.

## Diagnose failures

A nonzero exit, missing final marker, or a summary other than `PASS`
invalidates a run. The simulation reports the first failing case, cycle,
arm edge, expected and actual value, and the logical index for a read.
`plan.json` maps case IDs to settings and clock ranges. Trigger ordinals
are zero-based. `vectors.hex` stores the input and expected outputs for each
clock. `readback.hex` stores the acquisition ID, logical index and actual byte
in 4, 4 and 2 hex digits. The expected assertion failures of the two controls
are isolated in `status_x.log` and `data_x.log`. The unmodified positive run
uses `simulate.log`.

The second command checks the recorded readbacks directly against the raw
input sequence. For logical index i, it locates the probe clock at
`arm + (trigger − P + i + 1) × D − 2`. It checks the input digest and rejects
any missing index without importing the queue model. These are digital
simulation results. They do not establish physical input timing, CDC
metastability behavior, board operation or sustained serial throughput.
