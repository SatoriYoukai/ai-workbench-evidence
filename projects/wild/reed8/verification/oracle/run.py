"""Generate, simulate, and compare the Reed 8 RV32I CPU with Unicorn."""

import argparse
from collections import deque
import hashlib
import json
from pathlib import Path
import platform
import subprocess
import sys
import tempfile

import unicorn

from program import Program
from reference import generate


HERE = Path(__file__).resolve().parent
DEFAULT_RTL = HERE.parents[1] / "rtl" / "reed_cpu.v"


class Mismatch(Exception):
    """The trace failed comparison or was incomplete."""


def compare(reference_path, actual_path, wait, retire_limit):
    """Require exact acceptance and retirement order, including the end trap."""
    previous = deque(maxlen=8)
    last_cycle = retired = transfers = 0
    last_transfer = last_retirement = 0
    with reference_path.open(encoding="ascii") as golden, actual_path.open(encoding="ascii") as dut:
        for line_number, expected in enumerate(golden, 1):
            raw = dut.readline()
            cycle, sep, body = raw.partition("\t")
            if (not sep or not cycle.isdecimal() or int(cycle) < max(last_cycle, 1)
                    or body != expected):
                before = "".join(previous)
                raise Mismatch(
                    f"event {line_number}, after {retired} matching retirements\n"
                    f"recent matching events (cycle, event, fields)\n{before}"
                    f"expected\t{expected}observed\t{raw or '<end of trace>'}")
            last_cycle = int(cycle)
            previous.append(raw)
            if body.startswith("R\t"):
                if last_cycle == last_retirement:
                    raise Mismatch(f"two retirements on cycle {last_cycle}")
                last_retirement = last_cycle
                retired += 1
            if body.startswith(("F\t", "D\t")):
                if last_cycle == last_transfer:
                    raise Mismatch(f"two bus acceptances on cycle {last_cycle}")
                last_transfer = last_cycle
                transfers += 1
        marker = dut.readline().strip().split("\t")
        if len(marker) != 7 or marker[1] != "END" or dut.readline():
            raise Mismatch(f"missing completion or extra events after {retired} retirements: {marker}")
        if not all(field.isdecimal() for field in [marker[0], *marker[2:]]):
            raise Mismatch(f"invalid cycle or stall count {marker}")
        cycles, fetch, read, write, longest, immediate = map(int, [marker[0], *marker[2:]])
        if cycles != last_cycle + 7 or retired != retire_limit:
            raise Mismatch(f"incomplete retirement or sticky trap check {marker}")
        if longest > wait or immediate > transfers:
            raise Mismatch(f"invalid wait profile {marker}")
        if wait == 0 and (fetch + read + write + longest != 0 or immediate != transfers):
            raise Mismatch(f"unexpected wait on zero-delay bus {marker}")
        if wait and (min(fetch, read, write, longest, immediate) == 0 or immediate == transfers):
            raise Mismatch(f"missing wait class or immediate acceptance {marker}")
        return dict(cycles=cycles, retired=retired, accepted=transfers, wait_max=wait,
                    stalled_fetch_cycles=fetch, stalled_load_cycles=read,
                    stalled_store_cycles=write, longest_stall=longest,
                    no_wait_acceptances=immediate)


def digest(path):
    result = hashlib.sha256()
    with path.open("rb") as src:
        for chunk in iter(lambda: src.read(1024 * 1024), b""):
            result.update(chunk)
    return result.hexdigest()


def version(command):
    lines = subprocess.run([command, "-V"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           text=True, errors="replace", timeout=30, check=True).stdout.splitlines()
    return lines[0] if lines else "unknown"


def execute(command, cwd, log, timeout):
    with (cwd / log).open("wb") as output:
        result = subprocess.run(command, cwd=cwd, stdout=output, stderr=subprocess.STDOUT,
                                timeout=timeout, check=False)
    if result.returncode:
        tail = (cwd / log).read_text(encoding="utf-8", errors="replace")[-3000:]
        return f"{command[0]} exited with {result.returncode}\n{tail}"
    return None


def compile_rtl(directory, rtl, word_count, timeout):
    includes = [f"-I{p}" for p in dict.fromkeys(f.parent for f in rtl)]
    cmd = ["iverilog", "-g2012", "-Wall", "-DREED_SIM", "-s", "oracle_tb",
           f"-Poracle_tb.WORDS={word_count}", *includes, "-o", "test.vvp",
           str(HERE / "oracle_tb.v"), *map(str, rtl)]
    error = execute(cmd, directory, "compile.log", timeout)
    if error:
        raise Mismatch(error)


def simulate(directory, seed, wait, retire_limit, watchdog, timeout):
    observed = directory / "observed.tsv"
    observed.unlink(missing_ok=True)
    actual = directory / f"observed_wait{wait}.tsv"
    bus_seed = (seed ^ 0x9e3779b9) or 1
    cmd = ["vvp", "test.vvp", f"+WAIT={wait}", f"+SEED={bus_seed:08x}",
           f"+WATCHDOG={watchdog}", f"+LIMIT={retire_limit}"]
    log = f"simulate_wait{wait}.log"
    error = execute(cmd, directory, log, timeout)
    if not observed.is_file():
        raise Mismatch(error or f"no trace produced, see {directory / log}")
    observed.replace(actual)
    try:
        outcome = compare(directory / "expected.tsv", actual, wait, retire_limit)
    except Mismatch as mismatch:
        raise Mismatch(f"{mismatch}\n{error or ''}") from mismatch
    if error:
        raise Mismatch(error)
    outcome.update(wait_seed=f"{bus_seed:08x}", trace_sha256=digest(actual))
    return outcome


def integer(value):
    return int(value, 0)


def options():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, help="private directory for logs and simulator files")
    parser.add_argument("--rtl", action="append", type=Path,
                        help="RTL file, repeat for dependencies (default rtl/reed_cpu.v)")
    parser.add_argument("--seed", type=integer, action="append",
                        help="32-bit integer, repeat for more streams (default 0x5eed)")
    parser.add_argument("--random", type=integer, default=10000, dest="blocks",
                        help="random blocks between fixed tests (default 10000)")
    parser.add_argument("--wait", type=integer, action="append",
                        help="maximum per-request wait in [0,31], repeatable (default 0 and 7)")
    parser.add_argument("--timeout", type=int, default=300,
                        help="wall-clock timeout per compile or simulation in seconds")
    parser.add_argument("--watchdog", type=int, default=1024,
                        help="maximum gap between retirements in clocks")
    parser.add_argument("--reference-only", action="store_true",
                        help="do not simulate or claim a DUT comparison")
    args = parser.parse_args()
    args.seed = list(dict.fromkeys(args.seed or [0x5eed]))
    args.wait = list(dict.fromkeys(args.wait or [0, 7]))
    args.rtl = [p.resolve() for p in args.rtl or [DEFAULT_RTL]]
    if any(not 0 <= v < 2**32 for v in args.seed):
        parser.error("require a 32-bit unsigned seed")
    if any(not 0 <= v <= 31 for v in args.wait):
        parser.error("require a wait maximum in [0,31]")
    if args.blocks < 0 or args.watchdog < 8 or args.timeout < 1:
        parser.error("require nonnegative block count, watchdog >=8 and timeout >=1")
    return args


def main():
    args = options()
    work = (args.work or Path(tempfile.mkdtemp(prefix="reed8-oracle-"))).resolve()
    work.mkdir(parents=True, exist_ok=True)
    print(f"Artifacts in {work}", flush=True)
    summary = {"status": "RUNNING", "python": platform.python_version(),
               "unicorn": unicorn.__version__, "random_blocks_per_seed": args.blocks,
               "watchdog_cycles": args.watchdog, "streams": []}
    report = work / "summary.json"

    def save():
        report.write_text(json.dumps(summary, indent=2, sort_keys=True) + "\n", encoding="utf-8")

    save()
    try:
        summary["checker_sha256"] = {name: digest(HERE / name) for name in
                                     ("oracle_tb.v", "program.py", "reference.py", "run.py")}
        if not args.reference_only:
            summary["rtl_sha256"] = {p.name: digest(p) for p in args.rtl}
            summary["iverilog"] = version("iverilog")
            summary["vvp"] = version("vvp")
        for seed in args.seed:
            directory = work / f"seed_{seed:08x}_n{args.blocks}"
            directory.mkdir(exist_ok=True)
            program = Program(seed, args.blocks)
            coverage = generate(program, directory)
            counts = coverage["counts"]
            stream = {"seed": f"0x{seed:08x}", "coverage": coverage, "runs": [],
                      "sha256": {name: digest(directory / name) for name in
                                 ("code.hex", "data.hex", "expected.tsv")}}
            summary["streams"].append(stream)
            save()
            print(f"seed={seed:#010x} reference_retired={counts['retired']} "
                  f"random_region={counts.get('random_region_retired', 0)} "
                  f"opcodes={len(coverage['op'])} split_loads={counts['split_load']} "
                  f"split_stores={counts['split_store']}", flush=True)
            if args.reference_only:
                continue
            compile_rtl(directory, args.rtl, len(program.words), args.timeout)
            for wait in args.wait:
                print(f"Comparing seed={seed:#010x} wait=0..{wait}", flush=True)
                run = simulate(directory, seed, wait, counts["retired"], args.watchdog, args.timeout)
                stream["runs"].append(run)
                save()
                print(f"Matched {run['retired']} retirements and {run['accepted']} transfers "
                      f"in {run['cycles']} cycles", flush=True)
        summary["status"] = "REFERENCE_ONLY" if args.reference_only else "PASS"
        save()
        print(f"{summary['status']}  {report}")
        return 0
    except Exception as exc:
        summary.update(status="FAIL", error=f"{type(exc).__name__}: {exc}")
        save()
        print(f"FAIL  {summary['error']}\n{report}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
