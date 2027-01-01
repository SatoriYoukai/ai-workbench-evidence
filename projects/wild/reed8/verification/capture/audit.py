"""Independently relate every recorded RTL byte to its original probe edge."""

import argparse
import hashlib
import json
from pathlib import Path


def audit(directory):
    summary = json.loads((directory / "summary.json").read_text(encoding="utf-8"))
    plan = json.loads((directory / "plan.json").read_text(encoding="utf-8"))
    if summary["status"] != "PASS":
        raise ValueError("require a complete successful simulation")
    cases = {c["id"]: c for c in plan["cases"]}
    raw = bytearray([0])  # Vector clock numbers start at one.
    arms = {}
    fingerprint = hashlib.sha256()
    with (directory / "vectors.hex").open("rb") as source:
        for cycle, line in enumerate(source, 1):
            fingerprint.update(line)
            raw.append(int(line[5:7], 16))
            if (int(line[4:5], 16) & 14) == 4:
                ident = int(line[:4], 16)
                arms[ident] = cycle
                if cases[ident]["arm"] != cycle:
                    raise ValueError(f"case {ident} arm clock differs from the plan")
    if fingerprint.hexdigest() != summary["vectors_sha256"] or arms.keys() != cases.keys():
        raise ValueError("altered or incomplete input trace")

    seen = {i: bytearray(c["n"]) for i, c in cases.items() if c["done"] is not None}
    reads = 0
    with (directory / "readback.hex").open(encoding="ascii") as source:
        for reads, line in enumerate(source, 1):
            i, index, actual = int(line[:4], 16), int(line[4:8], 16), int(line[8:], 16)
            case = cases[i]
            ordinal = case["trigger"] - case["p"] + index
            probe_clock = arms[i] + (ordinal + 1) * case["d"] - 2
            if actual != raw[probe_clock]:
                raise ValueError(f"case {i} index {index}, probe clock {probe_clock}, "
                                 f"input {raw[probe_clock]:02x}, RTL {actual:02x}")
            seen[i][index] = 1
    if reads != plan["reads"] or any(0 in window for window in seen.values()):
        raise ValueError("missing readbacks or unswept logical indices")
    print(f"PASS {reads} reads from {len(seen)} windows match original probe bytes")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", required=True, type=Path, help="run.py artifact directory")
    audit(parser.parse_args().work)
