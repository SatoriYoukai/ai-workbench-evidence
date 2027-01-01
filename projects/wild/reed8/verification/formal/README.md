# Capture controller proof

The controller in [reed_capture.v](../../rtl/reed_capture.v) uses a modular write pointer and down-counters. Its independent monitor in [capture_properties.vh](capture_properties.vh) counts **retained** samples upward. A synchronous reset starts checking. At every subsequent tick, the monitor predicts the observable states, trigger eligibility, byte selection and timing of the next sample. It leaves probe levels, control inputs and configuration words free at every step.

## Inductive argument

For a requested length N and pre-trigger length P, let k be the monitor's retained count.

1. While waiting for a trigger, k increases until P and then stays at P. This accounts for overwriting the oldest byte even after many 16-bit pointer wraps. The trigger needs P preceding samples. An edge trigger also needs a previous sampled value whose mask did not match.
2. On a trigger, k becomes P + 1. The controller's first logical address equals the next physical write address minus k, reduced modulo 65,536. Both the next write address and k advance together after the trigger, preserving this equality.
3. When k reaches N, the monitor requires the controller to stop and assert done. N and the sample period are represented as 17-bit positive integers, so 65,536 is distinct from zero. The monitor checks bank, write address, byte enables and byte value whenever a write is due. It checks read address and the registered bank and byte selectors after completion.
4. The source file is left untouched. [prove.py](prove.py) inserts the monitor into a temporary copy of the controller, replaces the two memory wrappers with unconstrained outputs, and asks Yosys SAT to prove the conjunction by temporal induction. The base case includes the monitor's initial invalid state. With checking enabled, the inductive step assumes the current conjunction and shows that the next state satisfies it for every input combination. Reset, abort, re-arm and invalid configurations are included.

The result applies to the controller's digital state and memory interface. It does not establish storage-cell contents, analog behavior, placement timing, eventual arrival of a trigger, CPU execution, or correctness of the reference specification itself.

## Run

From the repository root with Yosys on PATH, run

```sh
python verification/formal/prove.py --work build/formal
```

A successful run produces `proof.log`, a machine-readable `formal.json`, generated sources and five counterexample waveforms for deliberately incorrect temporary copies. The perturbations test premature eligibility, double pointer increments, reversed byte enables, a one-byte origin error and early completion. Each must produce a counterexample within eight steps. A solver timeout or malformed circuit fails the check. See [the recorded result](../../evidence/formal.json).

## Extending the argument to the stored data

Run the stronger version from the repository root.

```sh
python verification/formal/prove_memory.py --work build/formal-memory
```

[The memory monitor](watch.vh) selects one arbitrary but fixed physical byte address with `anyconst`. Both banks track the addressed word with [a synchronous masked RAM model](symbolic_ram.v). Reads outside the tracked word and initial contents remain unconstrained. When the monitored address is overwritten, the reference side saves the new sample. A retained address must have been written in this acquisition. Its byte must agree with the saved sample. Once the acquisition completes, an in-range logical index that maps to this address must return that byte after the registered read.

Because the address is arbitrary, the argument covers all 65,536 byte positions under this RAM model. [The stronger result](../../evidence/memory.json) checks **40 properties in total**, including the 36 above. A wrong-bank output and an inverted input bit each give a short counterexample. The two passes share a reference monitor. They do not establish physical memory behavior, or that an external clock and a probe signal are synchronized. [Proof logs and counterexample VCDs](../../evidence/proofs.zip) are included.
