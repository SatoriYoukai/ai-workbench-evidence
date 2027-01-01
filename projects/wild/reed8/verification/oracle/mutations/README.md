# Reed 8 CPU mutation experiment

[Recorded results for e1090327](result-e1090327.json) show 17 of 19
non-equivalent variants detected by the original suite and 19 of 19 with
the two additional bus schedules. All variants compiled. There were no
timeouts or simulator errors. One structural equivalence control matched
all eight runs and is excluded from both fractions.

Thirteen variants diverged on the fixed zero-wait stream. STORE_HOLD
required a stall. Three more required the random region of seed 0x5eed.
BGEU_EQ first chose the wrong next PC at cycle 9,109. Its later retirement
limit assertion followed that earlier concrete mismatch. RF_X31 first
changed a dependent branch at cycle 9,693 despite a correct-looking trace
at writeback. SW_ORDER put 0x0080 on the two enabled lanes instead of
0x8000 at cycle 10,070.

READY_FIRST and ERR_AS_ACK matched all six original tests. The
`ready_idle` probe caught the former at cycle 34 and the `err_low` probe
caught the latter at cycle 6,972. Each still passed the opposite probe.
The unmodified CPU passed both. The added schedules expose the injected
faults without changing the saved original scores.

This experiment measures which deliberately introduced RTL faults the
differential tests detect. It targets the CPU source identified by
`cases.SOURCE`. Each variant changes a single site in an independent
temporary copy. The script requires one unambiguous match at every site and
records each mutant's source hash and line number. The CPU in `rtl/`, its
trace generation logic, and the expected events are unchanged.

## Run

Use the [oracle prerequisites](../README.md) from the repository root.

```sh
python -B verification/oracle/mutations/campaign.py
```

The command prints a fresh working directory. It generates test images with
Unicorn, checks the unmodified CPU first, then compiles and simulates one
variant at a time. See `report.json` for results and `logs/` for the first
failure of each detected mutant. The working directory retains temporary
source copies and reuses the simulation files for each program. Use a new
directory when specifying `--work`. An unavailable or mismatched baseline
aborts the experiment.

To repeat just the two extra bus checks on any compatible CPU, run

```sh
python -B verification/oracle/mutations/bus_edges.py
```

This short command tests the unmodified processor with both additional
drivers. It exits nonzero if either comparison fails. The original
`run.py` cases remain available unchanged.

## Selection and interpretation

The cases were selected by inspecting where a single RTL change can affect
architectural state, a bus side effect, or the request protocol.

| Logic under test | Mutation IDs |
| --- | --- |
| Register-file read enable, x0 bypass, physical writeback | RF_RE, X0_STALE, RF_X31 |
| Signed comparison and register shifts | CMP_MSB, SRA_FILL, SHIFT_WIDTH |
| Branch equality and alignment, JAL immediate, JALR alignment | BGEU_EQ, BR_ALIGN, JAL_BIT11, JALR_ODD |
| Discarded loads, byte extension, split transfers and mask alignment | LOAD_X0, LB_SIGN, HALF_BEAT, SW_ORDER, LW_ORDER, SW_MASK |
| Stalled strobes and request/response timing | STORE_HOLD, READY_FIRST, ERR_AS_ACK |
| Observational equivalence control | X0_STORAGE |

The reference and the monitor use the same rules throughout. Every
non-equivalent variant faces the six original runs in this order until its
first divergence.

| Program | Seed | Random blocks | Wait intervals in cycles |
| --- | --- | ---: | --- |
| fixed | 0x5eed | 0 | 0, then 0–7 |
| a | 0x5eed | 50,000 | 0, then 0–7 |
| b | 0x72656564 | 50,000 | 0, then 0–7 |

The first failure identifies the earliest run that exposed a defect.
Later runs of that mutant are skipped. The original survivors and the
equivalence control get two more independent runs using the fixed program
and 0–7 waits. The driver variants alter only stimulus in temporary copies
of `oracle_tb.v`. Acceptance still requires valid and ready on a rising edge.

* `ready_idle` drives ready high when valid is low. A sender must request a
  transfer even when the receiver already advertises readiness.
* `err_low` drives the error line low during waits. Only actual acceptance
  authorizes consuming a load response.

The original driver holds ready low whenever valid is low and asserts the
error line throughout waits. This makes READY_FIRST indistinguishable from
the correct fetch logic under that driver. It also makes a premature
`mem_ready || !mem_err` load gate behave like `mem_ready` on its own.

X0_STORAGE removes the write inhibit for the physical RAM cell at address
zero. The only architectural consumers of register RAM are the rs1 and rs2
paths, each independently forced to zero on an x0 read. No different RAM
cell can change as a result. The retirement logic independently suppresses
x0 and the CPU has no debug port exposing that cell. Thus this mutation is
equivalent at the public interface for this version. Its classification
rests on the circuit structure, independent of the simulation outcome.

The denominator counts detected and surviving non-equivalent variants.
Compilation failures, runtime errors, timeouts and the equivalence control
are separate. The score describes this small, deliberately selected set
only. It does not estimate the probability of finding arbitrary bugs or
prove ISA compliance.
