"""Create a small result record from one or more complete run.py reports."""

import argparse
import json
from pathlib import Path


def condense(reports):
    fields = ("python", "unicorn", "iverilog", "vvp", "rtl_sha256", "checker_sha256")
    info = {key: reports[0][key] for key in fields}
    batches = []
    for report in reports:
        if report["status"] != "PASS" or not report["streams"]:
            raise ValueError("require a complete, successful RTL comparison")
        if any(report[key] != info[key] for key in fields):
            raise ValueError("cannot merge runs with different tools or sources")
        block_count = report["random_blocks_per_seed"]
        streams = []
        for stream in report["streams"]:
            coverage = stream["coverage"]
            counts = coverage["counts"]
            runs = stream["runs"]
            if not runs or any(run["retired"] != counts["retired"] or
                               run["accepted"] != counts["retired"] + 1 + counts["data_beats"]
                               for run in runs):
                raise ValueError("incomplete comparison")
            streams.append(dict(seed=stream["seed"], sha256=stream["sha256"],
                                bins_hit={k: len(v) for k, v in coverage.items() if k != "counts"},
                                counts=counts, runs=runs))
        seeds = " ".join("--seed " + stream["seed"] for stream in streams)
        waits = [[run["wait_max"] for run in s["runs"]] for s in streams]
        if any(w != waits[0] for w in waits):
            raise ValueError("inconsistent bus settings across seeds")
        flags = " ".join(f"--wait {w}" for w in waits[0])
        guard = report["watchdog_cycles"]
        command = (f"python -B verification/oracle/run.py --work build/oracle-{block_count} "
                   f"--random {block_count} {seeds} {flags} --watchdog {guard}")
        totals = {name: sum(s["counts"].get(name, 0) for s in streams)
                  for name in ("retired", "random_region_retired", "split_load",
                               "split_store", "data_beats")}
        batches.append(dict(reproduce=command, random_blocks_per_seed=block_count,
                            totals_once_per_seed=totals, streams=streams))
    return dict(status="PASS", **info, batches=batches)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reports", type=Path, nargs="+")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    result = condense([json.loads(path.read_text(encoding="utf-8")) for path in args.reports])
    text = json.dumps(result, indent=2) + "\n"
    if args.out:
        args.out.write_text(text, encoding="utf-8", newline="\n")
    else:
        print(text, end="")
