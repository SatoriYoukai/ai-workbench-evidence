"""Check the distributed records or replay the proofs in an empty directory."""
from pathlib import Path
import argparse
from datetime import datetime, timezone
import hashlib
import os
import re
import shutil
import subprocess
import tempfile
import time

ROOT = Path(__file__).resolve().parent
CORE = ("Bounds", "Lift", "Ordered", "PeakOrdered")
MODULES = CORE + ("Assignments", "Model", "Upper", "Five", "Seven", "Farr7", "Public", "Audit", "PeakUpper", "Growth")
STANDARD = {"propext", "Classical.choice", "Quot.sound"}


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def sha(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def check_manifest():
    lines = (ROOT / "SHA256SUMS").read_text(encoding="utf-8").splitlines()
    for line in lines:
        expected, path = line.split("  ", 1)
        require(sha(ROOT / path) == expected, "Checksum failed for " + path)
    print("Verified", len(lines), "distributed file hashes.", flush=True)


def audit(module, text):
    require(not re.search(r"error:|warning:|sorryAx|ofReduceBool|ofReduceNat|native_decide", text),
            "Unexpected diagnostic or axiom in " + module)
    expected = re.findall(r"^#print axioms (\S+)$", (ROOT / (module + ".lean")).read_text(encoding="utf-8"), re.M)
    actual = {}
    for line in text.splitlines():
        found = re.fullmatch(r"'([^']+)' (?:does not depend on any axioms|depends on axioms: \[([^\]]*)\])", line)
        if found:
            axioms = set(found.group(2).split(", ")) if found.group(2) else set()
            require(axioms <= STANDARD, "Nonstandard axiom for " + found.group(1))
            actual[found.group(1)] = axioms
    require(set(expected) == set(actual), "Incomplete axiom output for " + module)
    if module in ("Bounds", "Ordered"):
        require(not any(actual.values()), "Numerical proof used an axiom")
    if module == "Audit":
        require("Kernel7.graph_counterexample" in actual, "Missing graph theorem")
    return len(actual)


def check_records():
    checks = 0
    for module in MODULES:
        text = (ROOT / (module + ".log")).read_text(encoding="utf-8")
        require("Source SHA256 " + sha(ROOT / (module + ".lean")) in text, "Mismatched source " + module)
        require(re.search(r"^Exit 0 ", text, re.M), "Failed module " + module)
        checks += audit(module, text)
    print("Verified", len(MODULES), "recorded Lean commands and", checks, "axiom checks.", flush=True)


def rebuild(lean, core):
    modules = CORE if core else MODULES
    env = dict(os.environ)
    env["LEAN_NUM_THREADS"] = "1"
    with tempfile.TemporaryDirectory(prefix="kernel7-replay-") as scratch:
        fresh = Path(scratch)
        for item in ["lean-toolchain"] + [m + ".lean" for m in modules]:
            shutil.copyfile(ROOT / item, fresh / item)
        extra = env.get("LEAN_PATH", "") if not core else ""
        env["LEAN_PATH"] = str(fresh) + (os.pathsep + extra if extra else "")
        print("Fresh replay UTC", datetime.now(timezone.utc).isoformat(timespec="seconds"), flush=True)
        version = subprocess.check_output([lean, "--version"], cwd=fresh, env=env, text=True).strip()
        print(version, flush=True)
        require("version 4.33.1," in version, "The proof pins Lean 4.33.1.")
        count = 0
        for module in modules:
            src = module + ".lean"
            options = ["-j1", "-o", module + ".olean", src]
            print("\nlean", *options, flush=True)
            print("Source SHA256", sha(fresh / src), flush=True)
            start = time.monotonic()
            result = subprocess.run([lean] + options, cwd=fresh, env=env, stdout=subprocess.PIPE,
                                    stderr=subprocess.STDOUT, text=True, encoding="utf-8")
            if result.stdout:
                print(result.stdout.rstrip(), flush=True)
            print("Exit", result.returncode, "elapsed %.2f s" % (time.monotonic()-start), flush=True)
            require(result.returncode == 0, "Lean failed on " + src)
            count += audit(module, result.stdout)
        print("Fresh replay passed for", len(modules), "modules with", count, "axiom checks.", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", action="store_true", help="Rebuild using the current Lean dependency path")
    parser.add_argument("--core", action="store_true", help="Rebuild just the four pure Lean modules")
    parser.add_argument("--lean", default="lean", help="Lean executable or Elan shim")
    args = parser.parse_args()
    check_manifest()
    check_records()
    if args.build or args.core:
        rebuild(args.lean, args.core)
    else:
        print("No recompilation requested. See README.md to replay the proof.")
