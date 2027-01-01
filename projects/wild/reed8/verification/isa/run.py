#!/usr/bin/env python3
"""
Portable Python 3.10+ runner for all 43 unmodified upstream riscv-tests rv32ui
tests on the Reed 8 RV32I core using Icarus Verilog (-g2012).

Usage (from repository root):
    python3 verification/isa/run.py --work DIR [--prefix riscv-none-elf-]

Scope notice:
    This runner executes the pinned upstream rv32ui integer unit tests inside a
    custom bare-metal PC=0/no-CSR testbench environment (64 KiB unified RWX RAM
    and MMIO sentinel). Passing these tests verifies RV32I base-ISA behavior in
    this harness and does NOT constitute official RISC-V certification
    (riscv-arch-test).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

ISA_DIR = Path(__file__).resolve().parent
ROOT = ISA_DIR.parents[1]
ENV_DIR = ISA_DIR / "env"
NEG_DIR = ISA_DIR / "neg"
CPU_RTL = ROOT / "rtl" / "reed_cpu.v"
TB_SRC = ISA_DIR / "tb_isa.v"

VENDOR_ISA = ROOT / "vendor" / "riscv-tests" / "isa"
RV32UI_DIR = VENDOR_ISA / "rv32ui"
RV64UI_DIR = VENDOR_ISA / "rv64ui"
MAKEFRAG = RV32UI_DIR / "Makefrag"
TEST_MACROS = VENDOR_ISA / "macros" / "scalar" / "test_macros.h"

RAM_BYTES = 65536
RAM_WORDS = RAM_BYTES // 4
EXPECTED_TEST_COUNT = 43
PASS_SENTINEL = 0x50410001

FORBIDDEN_WORK_TOPDIRS = {
    "board", "docs", "firmware", "vendor", "rtl",
    "lab", "evidence", "verification", "host", "examples",
}

INT_RESULT_FIELDS = {
    "testnum", "last_testnum", "x3", "insns", "cycles",
    "trap", "trap_cause", "ram_writes", "self_mod_fetches", "split_mem_ops",
}


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run_tool(argv: list[str], cwd: Path, log_path: Path | None = None) -> tuple[int, str]:
    if shutil.which(argv[0]) is None:
        raise SystemExit(f"Required tool not found on PATH: {argv[0]}")
    proc = subprocess.run(
        argv,
        cwd=cwd,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    out = proc.stdout.decode("utf-8", errors="replace")
    if log_path is not None:
        log_path.write_text(out, encoding="utf-8")
    return proc.returncode, out


def parse_makefrag(path: Path) -> list[str]:
    """Parse rv32ui_sc_tests list from pinned vendor Makefrag."""
    raw_lines = path.read_text(encoding="utf-8").splitlines()
    # Join backslash-continued lines after stripping comments
    logical_lines: list[str] = []
    buf = ""
    for line in raw_lines:
        stripped = line.split("#", 1)[0].rstrip()
        if stripped.endswith("\\"):
            buf += stripped[:-1] + " "
        else:
            buf += stripped
            if buf.strip():
                logical_lines.append(buf.strip())
            buf = ""
    if buf.strip():
        logical_lines.append(buf.strip())

    for entry in logical_lines:
        m = re.match(r"^rv32ui_sc_tests\s*[:+]?=\s*(.+)$", entry)
        if m:
            names = [tok for tok in m.group(1).split() if tok]
            return names
    raise SystemExit(f"Could not find rv32ui_sc_tests in {path}")


def verify_manifest_coverage() -> tuple[list[str], dict[str, Any]]:
    for req in (VENDOR_ISA, RV32UI_DIR, RV64UI_DIR, MAKEFRAG, TEST_MACROS, CPU_RTL, TB_SRC):
        if not req.exists():
            raise SystemExit(f"Required input missing: {req}")

    manifest_tests = parse_makefrag(MAKEFRAG)
    if len(manifest_tests) != len(set(manifest_tests)):
        raise SystemExit("Duplicate entries found in rv32ui Makefrag")

    disk_rv32 = sorted(p.stem for p in RV32UI_DIR.glob("*.S"))
    manifest_set = set(manifest_tests)
    disk_set = set(disk_rv32)

    missing_from_disk = sorted(manifest_set - disk_set)
    missing_from_manifest = sorted(disk_set - manifest_set)
    missing_rv64_bodies = sorted(
        name for name in manifest_tests if not (RV64UI_DIR / f"{name}.S").exists()
    )

    coverage = {
        "manifest_path": str(MAKEFRAG.relative_to(ROOT)),
        "expected_count": EXPECTED_TEST_COUNT,
        "manifest_count": len(manifest_tests),
        "disk_count": len(disk_rv32),
        "missing_from_disk": missing_from_disk,
        "missing_from_manifest": missing_from_manifest,
        "missing_rv64_bodies": missing_rv64_bodies,
        "complete": (
            len(manifest_tests) == EXPECTED_TEST_COUNT
            and not missing_from_disk
            and not missing_from_manifest
            and not missing_rv64_bodies
        ),
    }
    if not coverage["complete"]:
        raise SystemExit(
            f"Upstream rv32ui source coverage check failed: {json.dumps(coverage, indent=2)}"
        )
    return manifest_tests, coverage


def build_test_image(
    prefix: str,
    src_path: Path,
    work_dir: Path,
    tag: str,
) -> tuple[Path, int]:
    """Assemble and link a single test .S into a 64 KiB 32-bit little-endian hex file."""
    elf_path = work_dir / f"{tag}.elf"
    bin_path = work_dir / f"{tag}.bin"
    hex_path = work_dir / f"{tag}.hex"
    cc_log = work_dir / f"{tag}.cc.log"

    gcc_cmd = [
        f"{prefix}gcc",
        "-march=rv32i_zifencei",
        "-mabi=ilp32",
        "-nostdlib",
        "-nostartfiles",
        "-Wl,--no-relax",
        "-Wl,--build-id=none",
        "-I", str(ENV_DIR),
        "-I", str(TEST_MACROS.parent),
        "-T", str(ENV_DIR / "link.ld"),
        str(src_path),
        "-o", str(elf_path),
    ]
    rc, out = run_tool(gcc_cmd, cwd=ROOT, log_path=cc_log)
    if rc != 0:
        raise RuntimeError(f"Compilation failed for {tag} (rc={rc}):\n{out}")

    objcopy_cmd = [f"{prefix}objcopy", "-O", "binary", str(elf_path), str(bin_path)]
    rc, out = run_tool(objcopy_cmd, cwd=ROOT)
    if rc != 0:
        raise RuntimeError(f"objcopy failed for {tag} (rc={rc}):\n{out}")

    raw = bin_path.read_bytes()
    if not (0 < len(raw) <= RAM_BYTES):
        raise RuntimeError(f"Invalid binary size for {tag}: {len(raw)} bytes (limit {RAM_BYTES})")

    padded = raw.ljust(RAM_BYTES, b"\x00")
    words = [padded[i : i + 4][::-1].hex() for i in range(0, RAM_BYTES, 4)]
    hex_path.write_text("\n".join(words) + "\n", encoding="ascii")
    return hex_path, len(raw)


def compile_sim(work_dir: Path) -> tuple[Path, str]:
    rc_v, iverilog_ver = run_tool(["iverilog", "-V"], cwd=ROOT)
    if rc_v != 0:
        raise SystemExit(f"iverilog -V failed:\n{iverilog_ver}")
    ver_line = iverilog_ver.splitlines()[0].strip() if iverilog_ver.splitlines() else "unknown"

    sim_bin = work_dir / "tb_isa.vvp"
    cmd = [
        "iverilog",
        "-g2012",
        "-Wall",
        "-s", "tb_isa",
        "-o", str(sim_bin),
        str(CPU_RTL),
        str(TB_SRC),
    ]
    rc, out = run_tool(cmd, cwd=ROOT, log_path=work_dir / "iverilog.log")
    if rc != 0:
        raise SystemExit(f"iverilog compilation failed (rc={rc}):\n{out}")
    return sim_bin, ver_line


def parse_isa_result(stdout: str) -> dict[str, Any] | None:
    matches = [ln.strip() for ln in stdout.splitlines() if ln.strip().startswith("ISA_RESULT ")]
    if len(matches) != 1:
        return None
    parsed: dict[str, Any] = {}
    for tok in matches[0].split()[1:]:
        if "=" not in tok:
            return None
        k, v = tok.split("=", 1)
        if k in INT_RESULT_FIELDS:
            try:
                parsed[k] = int(v, 10)
            except ValueError:
                return None
        elif k == "sentinel":
            try:
                parsed[k] = int(v, 16)
            except ValueError:
                return None
        else:
            parsed[k] = v
    required = {"status", "reason", "sentinel"} | INT_RESULT_FIELDS
    if not required.issubset(parsed.keys()):
        return None
    return parsed


def run_sim(
    sim_bin: Path,
    hex_path: Path,
    test_name: str,
    max_cycles: int,
    log_path: Path,
) -> tuple[int, str, dict[str, Any] | None]:
    cmd = [
        "vvp",
        str(sim_bin),
        f"+HEX={hex_path.as_posix()}",
        f"+MAX_CYCLES={max_cycles}",
        f"+TEST_NAME={test_name}",
    ]
    rc, out = run_tool(cmd, cwd=ROOT, log_path=log_path)
    return rc, out, parse_isa_result(out)


def run_upstream_test(
    name: str,
    prefix: str,
    sim_bin: Path,
    work_dir: Path,
    max_cycles: int,
) -> dict[str, Any]:
    src_path = RV32UI_DIR / f"{name}.S"
    rel_src = str(src_path.relative_to(ROOT))
    base_rec: dict[str, Any] = {
        "name": name,
        "source": rel_src,
        "status": "ERROR",
        "passed": False,
        "reason": "",
        "instructions": 0,
        "cycles": 0,
        "timeout": False,
        "mismatch": False,
        "testnum": 0,
        "last_testnum": 0,
        "x3": 0,
        "sentinel": "0x00000000",
        "trap": 0,
        "trap_cause": 0,
        "ram_writes": 0,
        "self_mod_fetches": 0,
        "split_mem_ops": 0,
        "binary_bytes": 0,
    }

    try:
        hex_path, bin_bytes = build_test_image(prefix, src_path, work_dir, f"rv32ui_{name}")
    except RuntimeError as exc:
        base_rec["reason"] = f"BUILD_ERROR: {exc}"
        return base_rec

    base_rec["binary_bytes"] = bin_bytes
    rc, out, res = run_sim(sim_bin, hex_path, name, max_cycles, work_dir / f"rv32ui_{name}.sim.log")
    if rc != 0 or res is None:
        base_rec["status"] = "ERROR"
        base_rec["reason"] = f"SIM_ERROR (rc={rc}, malformed_or_missing_ISA_RESULT)"
        return base_rec

    status = str(res["status"])
    reason = str(res["reason"])
    insns = int(res["insns"])
    cycles = int(res["cycles"])
    sentinel_int = int(res["sentinel"])

    base_rec.update(
        {
            "status": status,
            "reason": reason,
            "instructions": insns,
            "cycles": cycles,
            "timeout": status == "TIMEOUT",
            "testnum": int(res["testnum"]),
            "last_testnum": int(res["last_testnum"]),
            "x3": int(res["x3"]),
            "sentinel": f"0x{sentinel_int:08x}",
            "trap": int(res["trap"]),
            "trap_cause": int(res["trap_cause"]),
            "ram_writes": int(res["ram_writes"]),
            "self_mod_fetches": int(res["self_mod_fetches"]),
            "split_mem_ops": int(res["split_mem_ops"]),
        }
    )

    # Strict anti-false-positive checks (no silent pass)
    passed = (
        status == "PASS"
        and reason == "OK"
        and sentinel_int == PASS_SENTINEL
        and base_rec["x3"] == 1
        and base_rec["trap"] == 0
        and insns > 0
        and cycles > 0
    )

    extra_error = None
    if passed and name != "simple":
        if base_rec["last_testnum"] < 1 or insns < 10:
            passed = False
            extra_error = f"SANITY_FAIL (last_testnum={base_rec['last_testnum']}, insns={insns})"
    if passed and name == "fence_i" and base_rec["self_mod_fetches"] < 2:
        passed = False
        extra_error = f"FENCE_I_SELF_MOD_NOT_OBSERVED (self_mod_fetches={base_rec['self_mod_fetches']})"
    if passed and name == "ma_data" and base_rec["split_mem_ops"] < 1:
        passed = False
        extra_error = f"MA_DATA_SPLIT_NOT_OBSERVED (split_mem_ops={base_rec['split_mem_ops']})"

    if extra_error is not None:
        base_rec["status"] = "FAIL"
        base_rec["reason"] = extra_error
        base_rec["mismatch"] = True
    else:
        base_rec["mismatch"] = (not passed) and (not base_rec["timeout"])

    base_rec["passed"] = passed
    return base_rec


def run_negative_controls(
    prefix: str,
    sim_bin: Path,
    work_dir: Path,
    neg_max_cycles: int,
) -> list[dict[str, Any]]:
    specs = [
        {
            "name": "neg_explicit_fail",
            "src": NEG_DIR / "neg_fail.S",
            "expected_status": "FAIL",
            "expected_reason": "RVTEST_FAIL",
            "expected_testnum": 42,
            "expected_trap": 0,
            "expected_trap_cause": None,
        },
        {
            "name": "neg_infinite_loop",
            "src": NEG_DIR / "neg_loop.S",
            "expected_status": "TIMEOUT",
            "expected_reason": "CYCLE_LIMIT",
            "expected_testnum": None,
            "expected_trap": 0,
            "expected_trap_cause": None,
        },
        {
            "name": "neg_illegal_trap",
            "src": NEG_DIR / "neg_trap.S",
            "expected_status": "FAIL",
            "expected_reason": "CPU_TRAP",
            "expected_testnum": None,
            "expected_trap": 1,
            "expected_trap_cause": 2,
        },
    ]

    results: list[dict[str, Any]] = []
    for spec in specs:
        src_path: Path = spec["src"]
        if not src_path.exists():
            raise SystemExit(f"Negative control source missing: {src_path}")
        rec: dict[str, Any] = {
            "name": spec["name"],
            "source": str(src_path.relative_to(ROOT)),
            "expected_status": spec["expected_status"],
            "expected_reason": spec["expected_reason"],
            "observed_status": "ERROR",
            "observed_reason": "",
            "control_passed": False,
            "instructions": 0,
            "cycles": 0,
            "testnum": 0,
            "x3": 0,
            "trap": 0,
            "trap_cause": 0,
        }
        try:
            hex_path, _ = build_test_image(prefix, src_path, work_dir, spec["name"])
        except RuntimeError as exc:
            rec["observed_reason"] = f"BUILD_ERROR: {exc}"
            results.append(rec)
            continue

        rc, _out, res = run_sim(
            sim_bin, hex_path, spec["name"], neg_max_cycles, work_dir / f"{spec['name']}.sim.log"
        )
        if rc != 0 or res is None:
            rec["observed_reason"] = f"SIM_ERROR (rc={rc})"
            results.append(rec)
            continue

        rec.update(
            {
                "observed_status": str(res["status"]),
                "observed_reason": str(res["reason"]),
                "instructions": int(res["insns"]),
                "cycles": int(res["cycles"]),
                "testnum": int(res["testnum"]),
                "x3": int(res["x3"]),
                "trap": int(res["trap"]),
                "trap_cause": int(res["trap_cause"]),
            }
        )

        ok = (
            rec["observed_status"] == spec["expected_status"]
            and rec["observed_reason"] == spec["expected_reason"]
            and rec["trap"] == spec["expected_trap"]
        )
        if spec["expected_testnum"] is not None:
            ok = ok and (rec["testnum"] == spec["expected_testnum"]) and (rec["x3"] == spec["expected_testnum"])
        if spec["expected_trap_cause"] is not None:
            ok = ok and (rec["trap_cause"] == spec["expected_trap_cause"])
        rec["control_passed"] = ok
        results.append(rec)
    return results


def validate_work_dir(work: Path) -> Path:
    resolved = work.resolve()
    if resolved == ROOT:
        raise SystemExit("--work must not be the repository root")
    if ROOT in resolved.parents:
        top = resolved.relative_to(ROOT).parts[0]
        if top in FORBIDDEN_WORK_TOPDIRS:
            raise SystemExit(f"--work must not write inside source directory '{top}/'")
    resolved.mkdir(parents=True, exist_ok=True)
    return resolved


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--work",
        type=Path,
        required=True,
        help="Working directory for build artifacts, simulation logs, and isa_report.json",
    )
    parser.add_argument(
        "--prefix",
        default=os.environ.get("RISCV_PREFIX", "riscv-none-elf-"),
        help="RISC-V GCC toolchain prefix (default: $RISCV_PREFIX or riscv-none-elf-)",
    )
    parser.add_argument(
        "--max-cycles",
        type=int,
        default=200000,
        help="Per-test cycle timeout for upstream rv32ui tests (default: 200000)",
    )
    parser.add_argument(
        "--neg-max-cycles",
        type=int,
        default=5000,
        help="Per-test cycle timeout for negative controls (default: 5000)",
    )
    args = parser.parse_args()

    work_dir = validate_work_dir(args.work)
    t_start = time.monotonic()

    # 1. Verify pinned upstream manifest and source coverage (43/43, no skips)
    manifest_tests, coverage = verify_manifest_coverage()

    # 2. Check GCC version and compile testbench once with iverilog -g2012
    rc_gcc, gcc_ver_out = run_tool([f"{args.prefix}gcc", "--version"], cwd=ROOT)
    if rc_gcc != 0:
        raise SystemExit(f"{args.prefix}gcc --version failed:\n{gcc_ver_out}")
    gcc_version = gcc_ver_out.splitlines()[0].strip() if gcc_ver_out.splitlines() else "unknown"

    sim_bin, iverilog_version = compile_sim(work_dir)

    # 3. Run all 43 upstream rv32ui tests
    test_results: list[dict[str, Any]] = []
    for name in manifest_tests:
        rec = run_upstream_test(name, args.prefix, sim_bin, work_dir, args.max_cycles)
        test_results.append(rec)
        flag = "PASS" if rec["passed"] else f"{rec['status']}({rec['reason']})"
        print(
            f"[rv32ui] {name:<10s} {flag:<18s} insns={rec['instructions']:<6d} "
            f"cycles={rec['cycles']:<7d} last_testnum={rec['last_testnum']}",
            flush=True,
        )

    # 4. Run negative controls
    neg_results = run_negative_controls(args.prefix, sim_bin, work_dir, args.neg_max_cycles)
    for rec in neg_results:
        flag = "OK" if rec["control_passed"] else "BROKEN"
        print(
            f"[neg]    {rec['name']:<18s} {flag:<8s} observed={rec['observed_status']}({rec['observed_reason']}) "
            f"insns={rec['instructions']} cycles={rec['cycles']}",
            flush=True,
        )

    # 5. Aggregate totals and write JSON report
    passed_count = sum(1 for r in test_results if r["passed"])
    timeout_count = sum(1 for r in test_results if r["timeout"])
    mismatch_count = sum(1 for r in test_results if r["mismatch"])
    error_count = sum(1 for r in test_results if r["status"] == "ERROR")
    failed_count = len(test_results) - passed_count
    neg_passed = sum(1 for r in neg_results if r["control_passed"])

    coverage["executed_count"] = len(test_results)
    overall_passed = (
        coverage["complete"]
        and passed_count == len(manifest_tests)
        and failed_count == 0
        and timeout_count == 0
        and mismatch_count == 0
        and error_count == 0
        and neg_passed == len(neg_results)
    )

    report = {
        "suite": "rv32ui",
        "scope_notice": (
            "Custom bare-metal RV32I unit-test environment (PC=0, no CSR/privileged ISA, "
            "64 KiB unified RWX testbench RAM, MMIO sentinel at 0x80000000) executing "
            "all 43 unmodified upstream riscv-tests rv32ui sources. This is an engineering "
            "verification harness and does not constitute official RISC-V certification "
            "(riscv-arch-test)."
        ),
        "toolchain": {
            "prefix": args.prefix,
            "gcc": gcc_version,
            "iverilog": iverilog_version,
            "march": "rv32i_zifencei",
            "mabi": "ilp32",
            "flags": ["-nostdlib", "-nostartfiles", "-Wl,--no-relax"],
        },
        "coverage": coverage,
        "hashes": {
            "rtl/reed_cpu.v": sha256_file(CPU_RTL),
            "verification/isa/tb_isa.v": sha256_file(TB_SRC),
            "verification/isa/env/riscv_test.h": sha256_file(ENV_DIR / "riscv_test.h"),
            "verification/isa/env/link.ld": sha256_file(ENV_DIR / "link.ld"),
            "vendor/riscv-tests/isa/rv32ui/Makefrag": sha256_file(MAKEFRAG),
            "vendor/riscv-tests/isa/macros/scalar/test_macros.h": sha256_file(TEST_MACROS),
        },
        "totals": {
            "total_tests": len(test_results),
            "passed": passed_count,
            "failed": failed_count,
            "timeout": timeout_count,
            "mismatch": mismatch_count,
            "error": error_count,
            "total_instructions": sum(r["instructions"] for r in test_results),
            "total_cycles": sum(r["cycles"] for r in test_results),
            "negative_controls_passed": neg_passed,
            "negative_controls_total": len(neg_results),
            "elapsed_seconds": round(time.monotonic() - t_start, 3),
            "overall_passed": overall_passed,
        },
        "tests": test_results,
        "negative_controls": neg_results,
    }

    report_path = work_dir / "isa_report.json"
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(
        f"\nSummary: rv32ui {passed_count}/{len(test_results)} passed "
        f"(timeout={timeout_count}, mismatch={mismatch_count}, error={error_count}), "
        f"negative controls {neg_passed}/{len(neg_results)} passed. "
        f"Report: {report_path}"
    )
    return 0 if overall_passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
