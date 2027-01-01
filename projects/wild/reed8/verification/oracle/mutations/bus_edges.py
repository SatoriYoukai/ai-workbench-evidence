"""Exercise the two supplemental bus schedules on an unmodified CPU."""

import argparse
import json
from pathlib import Path
import sys
import tempfile

from campaign import ADDITIONAL, HERE, PROGRAMS, Trial, generate, oracle, profile, Program
from cases import driver


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cpu", type=Path, default=oracle.DEFAULT_RTL)
    parser.add_argument("--work", type=Path, help="private directory for logs and simulator files")
    parser.add_argument("--timeout", type=int, default=300)
    args = parser.parse_args()
    work = (args.work or Path(tempfile.mkdtemp(prefix="reed8-bus-"))).resolve()
    work.mkdir(exist_ok=True, parents=True)
    source = args.cpu.resolve()
    bench = HERE.parent / "oracle_tb.v"
    report = {"cpu_sha256": oracle.digest(source), "status": "RUNNING", "runs": {}}
    output = work / "bus-edges.json"
    print(f"Artifacts in {work}", flush=True)
    output.write_text(json.dumps(report), encoding="utf-8")
    program = Program(*PROGRAMS["fixed"])
    count = generate(program, work)["counts"]["retired"]
    for job in ADDITIONAL:
        mode = profile(job)
        subdir = work / mode
        subdir.mkdir(exist_ok=True)
        path = subdir / bench.name
        path.write_text(driver(bench.read_text(encoding="utf-8"), mode),
                        encoding="utf-8", newline="\n")
        for file in ("code.hex", "data.hex", "expected.tsv"):
            (subdir / file).write_bytes((work / file).read_bytes())
        prepared = {"fixed": (subdir, len(program.words), count)}
        probe = Trial(work, prepared, {mode: path}, args.timeout)
        result = probe.exercise("unmodified", source, job)
        report["runs"][mode] = result
        print(f"{mode} {result}", flush=True)
    passed = all(run["status"] == "matched" for run in report["runs"].values())
    report["status"] = "PASS" if passed else "FAIL"
    output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
