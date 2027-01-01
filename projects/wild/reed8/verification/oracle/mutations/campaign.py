"""Reproducible, serial fault-injection campaign for the Reed 8 CPU."""

import argparse
from collections import Counter
import json
from pathlib import Path
import platform
import re
import shutil
import subprocess
import sys
import tempfile

from cases import CASES, SOURCE, TB, driver, substitute

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import run as oracle  # noqa: E402
from program import Program  # noqa: E402
from reference import generate  # noqa: E402
import unicorn  # noqa: E402


# Original campaigns first. Do not expose a survivor to either new bus driver
# until it has completed every original case.
PROGRAMS = {"fixed": (0x5eed, 0), "a": (0x5eed, 50000), "b": (0x72656564, 50000)}
ORIGINAL = [(name, wait, "original") for name in PROGRAMS for wait in (0, 7)]
ADDITIONAL = [("fixed", 7, "ready_idle"), ("fixed", 7, "err_low")]
CATEGORIES = ("detected", "survived", "equivalent", "compile_failed",
              "timeout", "runtime_error")


def profile(job):
    name, wait, mode = job
    return f"{name}_w{wait}" if mode == "original" else mode


def prepare(work, previous, sources):
    """Generate fresh reference inputs or verify and reuse a prior full run."""
    prepared = {}
    original_baseline = {}
    for name, (seed, blocks) in PROGRAMS.items():
        directory = work / name
        directory.mkdir()
        if previous is None:
            program = Program(seed, blocks)
            count = generate(program, directory)["counts"]["retired"]
        else:
            batch = previous / ("full" if blocks else "smoke")
            report = json.loads((batch / "summary.json").read_text(encoding="utf-8"))
            if report["status"] != "PASS" or report["rtl_sha256"] != {"reed_cpu.v": SOURCE}:
                raise ValueError("baseline is incomplete or belongs to another CPU")
            if report["checker_sha256"] != sources or report["random_blocks_per_seed"] != blocks:
                raise ValueError("baseline checker or test size differs")
            stream, = [s for s in report["streams"] if int(s["seed"], 0) == seed]
            count = stream["coverage"]["counts"]["retired"]
            data = batch / f"seed_{seed:08x}_n{blocks}"
            for filename in ("code.hex", "data.hex", "expected.tsv"):
                if oracle.digest(data / filename) != stream["sha256"][filename]:
                    raise ValueError(f"baseline input differs: {filename}")
                shutil.copyfile(data / filename, directory / filename)
            for wait in (0, 7):
                run, = [r for r in stream["runs"] if r["wait_max"] == wait]
                trace = data / f"observed_wait{wait}.tsv"
                actual = oracle.compare(data / "expected.tsv", trace, wait, count)
                if oracle.digest(trace) != run["trace_sha256"] or any(
                        run[k] != value for k, value in actual.items()):
                    raise ValueError(f"baseline trace differs: {trace}")
                original_baseline[profile((name, wait, "original"))] = run
        with (directory / "code.hex").open() as file:
            words = sum(1 for _ in file)
        prepared[name] = directory, words, count
    return prepared, original_baseline


def compact_failure(message):
    """Retain the first concrete mismatch or the protocol monitor assertion."""
    details = {}
    found = re.search(r"event (\d+), after (\d+) matching retirements", message)
    if found:
        details.update(event=int(found[1]), matched_retirements=int(found[2]))
    for label in ("expected", "observed"):
        found = re.search(rf"^{label}\t(.*)$", message, re.M)
        if found:
            details[label] = found[1].replace("\t", " ")
    found = re.search(r"FATAL: .*oracle_tb\.v:\d+:\s*(.*)", message)
    if found:
        details["assertion"] = found[1]
    return details


class Trial:
    def __init__(self, work, prepared, drivers, timeout):
        self.work = work
        self.prepared = prepared
        self.drivers = drivers
        self.timeout = timeout
        self.last_build = None

    def exercise(self, ident, source, job):
        name, wait, mode = job
        directory, words, count = self.prepared[name]
        base = self.work / "logs" / ident / profile(job)
        base.parent.mkdir(parents=True, exist_ok=True)
        target = (ident, name, mode)
        phase = "compile"
        try:
            if self.last_build != target:
                # Keep the exact original compile flags and top-level module.
                cmd = ["iverilog", "-g2012", "-Wall", "-DREED_SIM", "-s", "oracle_tb",
                       f"-Poracle_tb.WORDS={words}", f"-I{source.parent}", "-o", "test.vvp",
                       str(self.drivers[mode]), str(source)]
                error = oracle.execute(cmd, directory, "compile.log", self.timeout)
                if error:
                    base.with_suffix(".txt").write_text(error, encoding="utf-8")
                    return {"status": "compile_failed"}
                self.last_build = target
            phase = "simulation"
            result = oracle.simulate(directory, PROGRAMS[name][0], wait, count, 1024, self.timeout)
            return {"status": "matched", **result}
        except subprocess.TimeoutExpired:
            return {"status": "timeout", "phase": phase}
        except oracle.Mismatch as exc:
            message = str(exc)
            base.with_suffix(".txt").write_text(message, encoding="utf-8")
            details = compact_failure(message)
            if "no retirement for" in message:
                status = "timeout"
            elif ("assertion" in details or
                  ("expected" in details and "observed" in details and "vvp exited" not in message)):
                status = "detected"
            else:
                status = "runtime_error"
            return {"status": status, **details}


def tally(rows, extended):
    counters = Counter()
    for row in rows:
        status = row["original"]
        if extended and status == "survived":
            outcomes = [v["status"] for v in row["additional"].values()]
            if "detected" in outcomes:
                status = "detected"
            elif any(result != "matched" for result in outcomes):
                status = next(result for result in outcomes if result != "matched")
        counters[status] += 1
    denominator = counters["detected"] + counters["survived"]
    return {**{status: counters[status] for status in CATEGORIES},
            "scored": denominator, "fraction": f"{counters['detected']}/{denominator}"}


def main():
    arg = argparse.ArgumentParser(description=__doc__)
    arg.add_argument("--cpu", type=Path, default=oracle.DEFAULT_RTL)
    arg.add_argument("--work", type=Path, help="new working directory for private simulation files")
    arg.add_argument("--baseline-root", type=Path,
                     help="optional prior smoke/ and full/ run.py results including raw logs")
    arg.add_argument("--timeout", type=int, default=300, help="per process in seconds")
    args = arg.parse_args()
    work = (args.work or Path(tempfile.mkdtemp(prefix="reed8-mut-"))).resolve()
    work.mkdir(parents=True, exist_ok=True)
    print(f"Working in {work}", flush=True)
    source = work / "base" / "reed_cpu.v"
    source.parent.mkdir(exist_ok=True)
    shutil.copyfile(args.cpu, source)
    text = source.read_text(encoding="utf-8")
    bench = HERE.parent / "oracle_tb.v"
    if oracle.digest(source) != SOURCE or oracle.digest(bench) != TB:
        raise ValueError("this campaign is bound to the CPU and driver specified in cases.py")
    variants = {}
    for case in CASES:
        changed, line = substitute(text, case.before, case.after)
        path = work / "rtl" / case.name / source.name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(changed, encoding="utf-8", newline="\n")
        variants[case.name] = (path, line)
    if len(set(oracle.digest(v[0]) for v in variants.values())) != len(CASES):
        raise ValueError("duplicate variants")
    drivers = {"original": bench}
    for _, _, mode in ADDITIONAL:
        path = work / "drivers" / mode / bench.name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(driver(bench.read_text(encoding="utf-8"), mode), encoding="utf-8", newline="\n")
        drivers[mode] = path
    sources = {name: oracle.digest(HERE.parent / name)
               for name in ("oracle_tb.v", "program.py", "reference.py", "run.py")}
    prepared, baseline = prepare(work, args.baseline_root, sources)
    trial = Trial(work, prepared, drivers, args.timeout)
    results = {"status": "RUNNING", "cpu_sha256": SOURCE, "checker_sha256": sources,
               "campaign_sha256": {name: oracle.digest(HERE / name)
                                   for name in ("cases.py", "campaign.py")},
               "drivers_sha256": {mode: oracle.digest(path) for mode, path in drivers.items()},
               "python": platform.python_version(), "unicorn": unicorn.__version__,
               "iverilog": oracle.version("iverilog"), "vvp": oracle.version("vvp"),
               "programs": {name: dict(seed=f"0x{seed:08x}", random_blocks=n)
                            for name, (seed, n) in PROGRAMS.items()},
               "original_order": [profile(job) for job in ORIGINAL],
               "additional": [profile(job) for job in ADDITIONAL],
               "baseline": {}, "mutants": []}

    def save():
        (work / "report.json").write_text(json.dumps(results, indent=2) + "\n",
                                          encoding="utf-8", newline="\n")

    save()
    for job in ORIGINAL + ADDITIONAL:
        key = profile(job)
        info = baseline.get(key)
        if info is None:
            info = trial.exercise("base", source, job)
            if info["status"] != "matched":
                raise ValueError(f"baseline {key} failed: {info}")
        results["baseline"][key] = {k: info[k] for k in ("retired", "cycles", "trace_sha256")}
        print(f"Baseline {key} matched {info['retired']}", flush=True)
        save()
    for case in CASES:
        identifier = case.name
        path, line = variants[identifier]
        row = dict(id=identifier, line=line, change=case.change, sha256=oracle.digest(path),
                   passed=[])
        for job in ORIGINAL:
            info = trial.exercise(identifier, path, job)
            if info["status"] == "matched":
                row["passed"].append(profile(job))
                continue
            row.update(original=info.pop("status"), first_failure=profile(job), details=info)
            break
        else:
            row["original"] = "equivalent" if case.equivalent else "survived"
        if case.equivalent and row["original"] != "equivalent":
            raise ValueError(f"equivalence control failed: {row}")
        results["mutants"].append(row)
        print(f"{identifier} {row['original']} {row.get('first_failure', '')}", flush=True)
        save()
    results["original"] = tally(results["mutants"], False)
    save()
    print(f"Original {results['original']}", flush=True)
    for row in results["mutants"]:
        if row["original"] not in ("survived", "equivalent"):
            continue
        identifier = row["id"]
        row["additional"] = {}
        for job in ADDITIONAL:
            info = trial.exercise(identifier, variants[identifier][0], job)
            if row["original"] == "equivalent" and info["status"] != "matched":
                raise ValueError(f"equivalence control failed: {info}")
            row["additional"][profile(job)] = info
            print(f"{identifier} {profile(job)} {info['status']}", flush=True)
            save()
    results["with_additional"] = tally(results["mutants"], True)
    results["status"] = "COMPLETE"
    save()
    print(f"With additional probes {results['with_additional']}", flush=True)
    if any(results["with_additional"][k] for k in ("timeout", "runtime_error", "compile_failed")):
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
