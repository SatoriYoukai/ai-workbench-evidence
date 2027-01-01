# RV32I differential test

Run from the repository root with Python 3.10 or newer and Icarus Verilog
(`iverilog` and `vvp` on PATH). On Windows the OSS CAD Suite shell supplies
the Icarus runtime libraries. The commands also work on Linux and macOS with
an active Python environment and Icarus installed.

```sh
python -m pip install -r verification/oracle/requirements.txt
python -B verification/oracle/checks.py
python -B verification/oracle/run.py
python -B verification/oracle/mutations/bus_edges.py
```

The default run uses seed `0x5eed`, 10,000 random blocks and two bus
configurations. The first has no delay. The second inserts 0–7 wait cycles
per request. Each invocation without `--work` prints a fresh temporary
directory. Use a dedicated work directory when saving logs. A repeat with
the same settings there replaces the prior files.

The last command separately exercises ready before valid and a low error
line while stalled. The [CPU mutation experiment](mutations/README.md)
explains why these two additional legal bus schedules matter.

```sh
python -B verification/oracle/run.py --random 0 --wait 0
python -B verification/oracle/run.py --work build/oracle --seed 0x5eed --seed 0x72656564 --random 50000 --wait 0 --wait 7
```

The first example runs just the directed prefix and final signature. The
second compares two distinct streams twice each. To count distinct
instructions tested across runs, count the dynamic retirements once per
stream. `--random` counts generated blocks. A block may execute several
instructions, branch over words, or loop. The actual dynamic counts are in
`summary.json`. Add `--rtl path/to/file.v` once per input file to replace the
default `rtl/reed_cpu.v`. The runner compiles with `-g2012 -DREED_SIM`.
Use `--help` for the clock watchdog and simulator timeout.

## What is compared

* `program.py` emits machine words at PC zero and deterministic initial data.
  Data occupies an independent 8 KiB window at `0x40000000` in this CPU
  testbench. Code and data share the processor's single bus. This memory map
  is deliberately larger than the physical board's firmware RAM.
* `reference.py` steps Unicorn in RV32 mode. It reads the next PC and actual
  destination value after every instruction. Destination selection comes
  from the instruction encoding, so unchanged writes are still required.
  An instruction with no GPR write, including a discarded x0 destination,
  must report zero for both retirement fields.
* Unicorn memory callbacks supply byte addresses, transfer widths and stored
  values. The checker projects those accesses onto aligned bus words. It
  tracks little-endian bytes and checks the final copy against Unicorn RAM.
* `oracle_tb.v` talks only to the public CPU pins. It loads the two initial
  images and has no expected register or memory results. A deterministic
  xorshift sequence drives stalls. During waits the input data changes and
  the error line is asserted. The monitor checks request stability, active
  fields for unknowns, alignment, accepted bus events and post-edge
  retirement pulses. Only enabled write lanes enter RAM or the comparison.
* `run.py` checks the entire event sequence, including store masks, read
  words, retirement PC, instruction, next PC, destination and data. A final
  EBREAK must enter local cause 3 without retiring. The test observes eight
  consecutive trap cycles with no additional request or retirement. The
  end trap is checked directly by the monitor, outside Unicorn execution.

The comparison assumes the scalar core fetches exactly once per retired
instruction and once for the final trap, with no speculative prefetch.
It expects the minimum number of aligned data beats, lowest address first,
before retirement. These are checks of this implementation's bus behavior.
A core with speculative fetch, caching, or another valid transfer schedule
would need a different bus comparator.

## Coverage and failure evidence

The directed prefix exercises all 39 successful instruction classes, both
outcomes of every branch, backward control flow, odd JALR targets, aliased
JALR registers, zero and nonzero reserved fence fields, all 32 shift amounts
for each shift type, every byte offset for all eight load/store forms, and
all ten contiguous store masks. Missing required bins fail reference
generation. The program observes all reset register values before clobbering
them. Its final signature stores the register file on the actual data bus and
loads every word touched by the random store window, including a spill past
the upper edge. These extra observations can catch a correct-looking trace
with a faulty register file or memory side effect.

`checks.py` checks explicit byte patterns and a hand-written trace. It
requires rejection of mutations including a missing beat, an extra
retirement, an incorrect next PC, stale read data, a wrong mask, a bad trap
cause and a truncated trace.

A comparison is valid only on exit code zero and `summary.json` status
`PASS`. A `--reference-only` run generates inputs and reference coverage,
always labeled `REFERENCE_ONLY`. It exercises no RTL. Any discrepancy,
timeout, missing completion, simulator error, or failed coverage check
produces a nonzero exit. For reproduction, retain `summary.json` with the
seed, block count, wait settings, tool versions and file digests. The
per-seed directory includes the following files.

| File | Contents |
| --- | --- |
| `code.hex`, `data.hex` | Input images, one little-endian word per line |
| `expected.tsv` | Unicorn-derived event sequence plus terminal EBREAK |
| `observed_waitN.tsv` | Observed sequence with a leading decimal cycle column |
| `compile.log`, `simulate_waitN.log` | Icarus output and protocol assertion diagnostics |

Event fields after the tag are hexadecimal, except the decimal END counters.

| Tag | Fields |
| --- | --- |
| F | Fetch address, word |
| D | Aligned address, write mask, whole read word or enabled write bytes |
| R | PC, word, next PC, destination number, destination value |
| T | Terminal cause |
| END | Stalled fetch, load and store cycles, longest wait, immediate acceptances |

A mismatch prints the first divergent event and preceding context. Replay
the same seed, random block count and wait limit to reproduce the original
stream. This is sampled CPU verification. It does not prove full ISA
conformance, exercise faults other than the terminal breakpoint, validate
the SoC memory map, or demonstrate operation on a board.

## Recorded CPU runs

Each `result-*.json` identifies the CPU revision by its full source SHA-256.
Use the two commands in its `batches[].reproduce` fields from the repository
root with that revision. The directed run and the longer randomized run are
separate. Each `totals_once_per_seed` counts a stream only once across bus
settings. A later CPU revision needs its own comparisons. To condense the
new reports without changing the saved evidence, run

```sh
python -B verification/oracle/evidence.py build/oracle-0/summary.json build/oracle-50000/summary.json --out build/oracle-result.json
```

Raw file digests may vary with line endings. For cross-platform checks,
compare the events, counter values, and reported tool and source versions.
