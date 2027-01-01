"""Compare reed_capture with an independent queue, using iCE40 cells_sim.v."""

import argparse
import hashlib
import json
from pathlib import Path
import platform
import re
import subprocess
import sys
import tempfile

from reference import generate


HERE = Path(__file__).resolve().parent
FLAGS = ["-g2012", "-DNO_ICE40_DEFAULT_ASSIGNMENTS", "-s", "capture_tb"]


def digest(path):
    result = hashlib.sha256()
    with path.open("rb") as file:
        for block in iter(lambda: file.read(1024 * 1024), b""):
            result.update(block)
    return result.hexdigest()


def execute(args, directory, logfile, timeout):
    result = subprocess.run(args, cwd=directory, stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT, text=True, errors="replace", timeout=timeout)
    (directory / logfile).write_text(result.stdout, encoding="utf-8")
    return result.returncode, result.stdout


def version(tool):
    result = subprocess.run([tool, "-V"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                            text=True, errors="replace", timeout=30, check=True)
    return result.stdout.splitlines()[0]


def audit_model(program, cells):
    """Confirm both elaborated primitive definitions originated in --cells."""
    compiled = program.read_text(encoding="utf-8", errors="replace")
    files = compiled.split(":file_names ")[-1]
    table = re.findall(r'^\s*"([^"]+)";', files, re.M)
    records = re.findall(r'\.scope module, "[^"]+" "SB_SPRAM256KA" \d+ \d+, (\d+) \d+', compiled)
    if len(records) != 2 or any(int(i) >= len(table) or
                                Path(table[int(i)]).resolve() != cells for i in records):
        raise ValueError("cannot confirm two SB_SPRAM256KA definitions from the selected cells file")
    return len(records)


def audit_reads(path, plan):
    """Check the actual output stream independently of the vector counters."""
    cases = {c["id"]: c for c in plan["cases"] if c["done"] is not None}
    windows = {number: bytearray() for number in cases}
    reads = 0
    with path.open(encoding="ascii") as source:
        for reads, line in enumerate(source, 1):
            row = line.strip()
            if not re.fullmatch(r"[0-9a-fA-F]{10}", row):
                raise ValueError(f"invalid readback row {reads}: {row}")
            number, index, value = (int(row[a:b], 16) for a, b in ((0, 4), (4, 8), (8, 10)))
            window = windows[number]
            if index == len(window) and index < cases[number]["n"]:
                window.append(value)
            elif index >= len(window) or value != window[index]:
                raise ValueError(f"missing or inconsistent read at case {number}, index {index}")
    if reads != plan["reads"] or sum(map(len, windows.values())) != plan["checked_indices"]:
        raise ValueError("readback counts differ from the test plan")
    if any(len(data) != cases[number]["n"] for number, data in windows.items()):
        raise ValueError("some completed windows were not read in full")
    return {cases[number]["name"]: {"indices": len(data), "distinct_values": len(set(data)),
                                    "sha256": hashlib.sha256(data).hexdigest()}
            for number, data in windows.items() if len(data) == 65536}


def summarize(plan):
    cases = plan["cases"]
    randoms = [case for case in cases if case["name"].startswith("random_")]
    return {
        "cycles": plan["cycles"], "sample_beats": plan["samples"],
        "checked_read_cycles": plan["reads"],
        "indices_swept_across_windows": plan["checked_indices"],
        "cases": len(cases), "completed": sum(c["done"] is not None for c in cases),
        "aborted": sum(c["cancel"] == "abort" for c in cases),
        "reset_during_capture": sum(c["cancel"] == "reset" for c in cases),
        "random": {"edge": sum(c["edge"] for c in randoms),
                   "level": sum(not c["edge"] for c in randoms)},
        "directed": [{key: case[key] for key in
                      ("id", "name", "n", "p", "d", "edge", "sampled",
                       "trigger", "cancel", "clear_after")}
                     for case in cases if not case["name"].startswith("random_")],
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--cells", required=True, type=Path,
                        help="Yosys share/yosys/ice40/cells_sim.v")
    parser.add_argument("--work", type=Path, help="private output directory")
    parser.add_argument("--rtl", type=Path, default=HERE.parents[1] / "rtl" / "reed_capture.v")
    parser.add_argument("--seed", type=lambda s: int(s, 0), default=0xc8)
    parser.add_argument("--random", type=int, default=96, help="number of random acquisitions")
    parser.add_argument("--quick", action="store_true", help="omit the long boundary cases")
    parser.add_argument("--timeout", type=int, default=300, help="seconds per tool invocation")
    args = parser.parse_args()
    if not (0 <= args.random <= 60000 and args.timeout > 0 and 0 <= args.seed < 2**32):
        parser.error("require 0..60000 random cases, positive timeout, and an unsigned 32-bit seed")
    directory = (args.work or Path(tempfile.mkdtemp(prefix="reed8-capture-"))).resolve()
    directory.mkdir(parents=True, exist_ok=True)
    print(f"Artifacts in {directory}", flush=True)
    rtl, cells = args.rtl.resolve(), args.cells.resolve()
    report = {"status": "RUNNING", "mode": "quick" if args.quick else "full",
              "seed": hex(args.seed), "random_cases": args.random, "compile_flags": FLAGS,
              "python": platform.python_version()}
    output = directory / "summary.json"

    def save():
        output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8", newline="\n")

    save()
    plan = None
    try:
        report.update(iverilog=version("iverilog"), vvp=version("vvp"),
                      rtl_sha256=digest(rtl), cells_sha256=digest(cells),
                      checker_sha256={k: digest(HERE / k)
                                      for k in ("capture_tb.v", "reference.py", "run.py")})
        rc, log = execute(["iverilog", *FLAGS, "-o", "capture.vvp", str(HERE / "capture_tb.v"),
                           str(rtl), str(cells)], directory, "compile.log", args.timeout)
        if rc:
            raise RuntimeError(f"iverilog exit {rc}\n{log[-2000:]}")
        report["spram_instances_from_cells"] = audit_model(directory / "capture.vvp", cells)
        if digest(rtl) != report["rtl_sha256"] or digest(cells) != report["cells_sha256"]:
            raise RuntimeError("source changed during compilation")
        plan = generate(directory, args.seed, args.random, args.quick)
        (directory / "plan.json").write_text(json.dumps(plan, indent=2) + "\n", encoding="utf-8")
        report["vectors_sha256"] = digest(directory / "vectors.hex")
        report["coverage"] = summarize(plan)
        print(f"Prepared {len(plan['cases'])} cases, {plan['cycles']} cycles, "
              f"{plan['reads']} read checks", flush=True)
        save()
        command = ["vvp", "capture.vvp", f"+LENGTH={plan['cycles']}"]
        report["negative_controls"] = {}
        for control, label, token in ((1, "status_x", "STATUS"), (2, "data_x", "READ")):
            rc, log = execute([*command, f"+CONTROL={control}"], directory, label + ".log", args.timeout)
            match = re.search(rf"FATAL: .*: {token} id=(\d+) cycle=(\d+) .*?got=([0-9a-fx]+)",
                              log, re.I)
            if not rc or not match or "x" not in match[3].lower():
                raise RuntimeError(f"{label} control did not reject X correctly\n{log[-1400:]}")
            report["negative_controls"][label] = dict(rejected=True, at_cycle=int(match[2]),
                                                     observed=match[3])
        save()
        rc, log = execute([*command, "+CONTROL=0"], directory, "simulate.log", args.timeout)
        expected = f"PASS cycles={plan['cycles']} reads={plan['reads']} last_case={len(plan['cases'])}"
        if rc or log.splitlines().count(expected) != 1 or "FATAL:" in log:
            raise RuntimeError(f"simulation exit {rc}\n{log[-2000:]}")
        report["observed_full_windows"] = audit_reads(directory / "readback.hex", plan)
        report["status"] = "PASS"
        save()
        print(f"{expected}\n{output}")
        return 0
    except Exception as error:
        report.update(status="FAIL", error=f"{type(error).__name__}: {error}")
        match = re.search(r"(?:STATUS|READ) id=(\d+) cycle=", str(error))
        if plan and match and 0 < int(match[1]) <= len(plan["cases"]):
            report["failed_case"] = plan["cases"][int(match[1]) - 1]
        save()
        print(f"FAIL {report['error']}\n{output}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
