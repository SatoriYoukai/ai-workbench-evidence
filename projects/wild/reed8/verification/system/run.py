#!/usr/bin/env python3
"""End-to-end serial-only system verification runner for Reed 8.

Supports both RTL simulation (rtl/*.v + cells_sim.v + runtime firmware.hex)
and genuine post-synthesis mapped netlist simulation (--mapped PATH, using
only the Yosys write_verilog -noattr netlist + cells_sim.v + tb_system.v,
with EBR firmware initialization embedded solely in the mapped netlist).
"""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[2]
TB_PATH = Path(__file__).resolve().parent / "tb_system.v"

CLOCK_HZ = 12_000_000
CLKS_PER_BIT = 104
NOMINAL_BAUD = 115_200
FIRMWARE_WORDS = 2048
RTC_FULL_SAMPLES = 1000
RTC_SMOKE_SAMPLES = 64
RTC_DIV_M1 = 23
RTC_PRE = 10
RTC_MASK = 2
RTC_VALUE = 0
SYNTH_EXPECTED = bytes([
    0xC1, 0xC2, 0xC3, 0xC4, 0xA5, 0x15, 0x26, 0x37,
    0x48, 0x59, 0x6A, 0x7B, 0x8C, 0x9D, 0xAE, 0xBF,
])
IDENT_EXPECTED = b"REED8/1 12000000 65536"

TAG_NAMES: dict[int, str] = {
    1: "ident_initial",
    2: "status_idle",
    3: "read_not_ready_idle",
    4: "bad_checksum",
    5: "unknown_op",
    6: "invalid_param_arm_pre",
    7: "invalid_param_edge_mask0",
    8: "junk_prefix_recovery",
    9: "framing_err_recovery",
    10: "rtc_arm_edge",
    11: "rtc_poll_status",
    12: "rtc_read",
    13: "busy_arm",
    14: "busy_status",
    15: "busy_reject_arm",
    16: "busy_reject_edge",
    17: "busy_reject_read",
    18: "busy_abort",
    19: "post_abort_status",
    20: "post_abort_read",
    21: "second_arm_level",
    22: "second_poll_status",
    23: "second_read_1",
    24: "second_read_2",
    25: "second_discard",
    26: "post_discard_read",
}

EXPECTED_RESP_SPEC: dict[str, tuple[int, int, int | None]] = {
    # tag_name: (expected_op_byte, expected_status, expected_len or None for dynamic)
    "ident_initial": (ord("I"), 0, 22),
    "status_idle": (ord("S"), 0, 1),
    "read_not_ready_idle": (ord("R"), 5, 0),
    "bad_checksum": (ord("A"), 1, 0),
    "unknown_op": (ord("Q"), 2, 0),
    "invalid_param_arm_pre": (ord("A"), 3, 0),
    "invalid_param_edge_mask0": (ord("E"), 3, 0),
    "junk_prefix_recovery": (ord("S"), 0, 1),
    "framing_err_recovery": (ord("I"), 0, 22),
    "rtc_arm_edge": (ord("E"), 0, 0),
    "rtc_poll_status": (ord("S"), 0, 1),
    "rtc_read": (ord("R"), 0, None),
    "busy_arm": (ord("A"), 0, 0),
    "busy_status": (ord("S"), 0, 1),
    "busy_reject_arm": (ord("A"), 4, 0),
    "busy_reject_edge": (ord("E"), 4, 0),
    "busy_reject_read": (ord("R"), 5, 0),
    "busy_abort": (ord("X"), 0, 0),
    "post_abort_status": (ord("S"), 0, 1),
    "post_abort_read": (ord("R"), 5, 0),
    "second_arm_level": (ord("A"), 0, 0),
    "second_poll_status": (ord("S"), 0, 1),
    "second_read_1": (ord("R"), 0, len(SYNTH_EXPECTED)),
    "second_read_2": (ord("R"), 0, len(SYNTH_EXPECTED)),
    "second_discard": (ord("X"), 0, 0),
    "post_discard_read": (ord("R"), 5, 0),
}

BOOT_CHECK_TAGS: set[str] = {
    "ident_initial",
    "second_arm_level",
    "second_poll_status",
    "second_read_1",
}


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def sha256_file(path: Path) -> str:
    return sha256_bytes(path.read_bytes())


def portable_path(path: Path, work: Path) -> str:
    """Return a portable POSIX path with no host home/machine prefixes."""
    resolved = path.resolve()
    try:
        return resolved.relative_to(ROOT).as_posix()
    except ValueError:
        pass
    try:
        return resolved.relative_to(work).as_posix()
    except ValueError:
        pass
    return resolved.name


def frame_checksum(payload: bytes) -> tuple[int, int]:
    a = 0
    b = 0
    for x in payload:
        a = (a + x) & 0xFF
        b = (b + a) & 0xFF
    return a, b


def validate_firmware_hex(path: Path) -> None:
    if not path.is_file():
        raise SystemExit(f"Firmware hex file not found: {path}")
    lines = [ln.strip() for ln in path.read_text(encoding="ascii").splitlines() if ln.strip()]
    if len(lines) != FIRMWARE_WORDS:
        raise SystemExit(
            f"Expected {FIRMWARE_WORDS} 32-bit hex words in {path}, got {len(lines)}"
        )
    for idx, word in enumerate(lines):
        if len(word) != 8:
            raise SystemExit(f"Invalid hex word length at line {idx + 1} in {path}: {word!r}")
        try:
            int(word, 16)
        except ValueError as exc:
            raise SystemExit(f"Invalid hex word at line {idx + 1} in {path}: {word!r}") from exc


def invoke(work: Path, argv: list[str], log_name: str, timeout: int) -> str:
    print("+", subprocess.list2cmdline(argv), flush=True)
    if shutil.which(argv[0]) is None:
        raise SystemExit(f"Required tool missing from PATH: {argv[0]}")
    try:
        proc = subprocess.run(
            argv,
            cwd=work,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired as exc:
        partial = (exc.stdout or b"").decode("utf-8", "replace")
        (work / log_name).write_text(partial + "\nTIMEOUT\n", encoding="utf-8")
        raise SystemExit(f"{argv[0]} timed out after {timeout}s (see {work / log_name})") from exc

    (work / log_name).write_bytes(proc.stdout)
    output = proc.stdout.decode("utf-8", "replace")
    if proc.returncode != 0:
        print("\n".join(output.splitlines()[-40:]), file=sys.stderr)
        raise SystemExit(f"{argv[0]} exited with status {proc.returncode} (see {work / log_name})")
    return output


def verify_and_collect(
    work: Path,
    rtc_expected: bytes | None,
    rtc_count: int,
    boot_check: bool = False,
) -> tuple[list[dict], dict, bytes]:
    log_path = work / "frames.log"
    if not log_path.is_file():
        raise SystemExit(f"Simulation did not produce {log_path}")

    frames: list[dict] = []
    playback: dict[str, dict] = {}
    sim_pass: dict[str, int] | None = None
    last_req_tag: str | None = None
    last_req_op: int | None = None
    seen_resp_tags: dict[str, list[bytes]] = {}
    rtc_captured: bytes | None = None
    second_captured: bytes | None = None
    host_tx_counted = 0
    dut_tx_counted = 0
    req_counted = 0
    resp_counted = 0

    expected_tags = BOOT_CHECK_TAGS if boot_check else set(EXPECTED_RESP_SPEC.keys())

    for line_no, raw_line in enumerate(log_path.read_text(encoding="ascii").splitlines(), 1):
        parts = raw_line.strip().split()
        if not parts:
            continue
        kind = parts[0]

        if kind == "SIM_FAIL":
            raise SystemExit(f"Simulation reported failure at line {line_no}: {raw_line}")

        if kind == "SIM_PASS":
            if len(parts) != 6:
                raise SystemExit(f"Malformed SIM_PASS line {line_no}: {raw_line}")
            sim_pass = {
                "total_cycles": int(parts[1]),
                "host_tx_bytes": int(parts[2]),
                "dut_tx_bytes": int(parts[3]),
                "requests_sent": int(parts[4]),
                "responses_received": int(parts[5]),
            }
            continue

        if kind in ("PLAY_RTC", "PLAY_SYNTH"):
            playback[kind.lower()] = {
                "start_cycle": int(parts[1]),
                "end_cycle": int(parts[2]),
                "samples": int(parts[3]),
                "clks_per_sample": int(parts[4]),
            }
            continue

        if kind in ("JUNK", "FRAMING_ERR"):
            tag_id = int(parts[1])
            tag_name = TAG_NAMES.get(tag_id, f"tag_{tag_id}")
            raw_bytes = bytes.fromhex(parts[3])
            host_tx_counted += len(raw_bytes)
            frames.append({
                "direction": "host_to_dut",
                "kind": kind.lower(),
                "tag_id": tag_id,
                "tag": tag_name,
                "start_cycle": int(parts[2]),
                "end_cycle": int(parts[4]),
                "length": len(raw_bytes),
                "raw_hex": raw_bytes.hex(),
            })
            continue

        if kind == "REQ":
            tag_id = int(parts[1])
            tag_name = TAG_NAMES.get(tag_id, f"tag_{tag_id}")
            start_cyc = int(parts[2])
            raw_bytes = bytes.fromhex(parts[3])
            end_cyc = int(parts[4])
            led_g_n = int(parts[5])
            led_r_n = int(parts[6])

            if len(raw_bytes) != 13:
                raise SystemExit(f"REQ {tag_name} length != 13: {len(raw_bytes)}")
            if raw_bytes[0:2] != b"\x52\x38":
                raise SystemExit(f"REQ {tag_name} bad magic: {raw_bytes[0:2].hex()}")
            if led_r_n != 1:
                raise SystemExit(f"CPU trap LED active on REQ {tag_name}")

            exp_a, exp_b = frame_checksum(raw_bytes[:11])
            ck_valid = (raw_bytes[11] == exp_a and raw_bytes[12] == exp_b)
            if tag_name == "bad_checksum":
                if ck_valid:
                    raise SystemExit("bad_checksum request unexpectedly had valid checksum")
            elif not ck_valid:
                raise SystemExit(f"REQ {tag_name} had invalid checksum")

            op = raw_bytes[2]
            div_m1, count_m1, pre, mask, value = struct.unpack_from("<HHHBB", raw_bytes, 3)
            last_req_tag = tag_name
            last_req_op = op
            host_tx_counted += len(raw_bytes)
            req_counted += 1

            frames.append({
                "direction": "host_to_dut",
                "kind": "request",
                "tag_id": tag_id,
                "tag": tag_name,
                "start_cycle": start_cyc,
                "end_cycle": end_cyc,
                "op": chr(op) if 32 <= op < 127 else f"0x{op:02x}",
                "div_m1": div_m1,
                "count_m1": count_m1,
                "pre": pre,
                "mask": mask,
                "value": value,
                "checksum_valid": ck_valid,
                "checksum_hex": raw_bytes[11:13].hex(),
                "led_g_n": led_g_n,
                "led_r_n": led_r_n,
                "raw_hex": raw_bytes.hex(),
            })
            continue

        if kind == "RESP":
            tag_id = int(parts[1])
            tag_name = TAG_NAMES.get(tag_id, f"tag_{tag_id}")
            start_cyc = int(parts[2])
            raw_bytes = bytes.fromhex(parts[3])
            end_cyc = int(parts[4])
            led_g_n = int(parts[5])
            led_r_n = int(parts[6])

            if len(raw_bytes) < 10:
                raise SystemExit(f"RESP {tag_name} too short: {len(raw_bytes)} bytes")
            if raw_bytes[0:2] != b"\x52\x38":
                raise SystemExit(f"RESP {tag_name} bad magic: {raw_bytes[0:2].hex()}")
            if led_r_n != 1:
                raise SystemExit(f"CPU trap LED active on RESP {tag_name}")

            op = raw_bytes[2]
            status = raw_bytes[3]
            body_len = struct.unpack_from("<I", raw_bytes, 4)[0]
            if len(raw_bytes) != 8 + body_len + 2:
                raise SystemExit(
                    f"RESP {tag_name} frame size mismatch: got {len(raw_bytes)}, "
                    f"expected {10 + body_len}"
                )
            body = raw_bytes[8 : 8 + body_len]
            exp_a, exp_b = frame_checksum(raw_bytes[:-2])
            if raw_bytes[-2] != exp_a or raw_bytes[-1] != exp_b:
                raise SystemExit(
                    f"RESP {tag_name} checksum mismatch: got {raw_bytes[-2:].hex()}, "
                    f"expected {exp_a:02x}{exp_b:02x}"
                )

            if last_req_tag != tag_name or last_req_op != op:
                raise SystemExit(
                    f"RESP {tag_name} OP echo mismatch: req=({last_req_tag}, {last_req_op}) "
                    f"resp=({tag_name}, {op})"
                )

            if tag_name not in expected_tags:
                raise SystemExit(f"Unexpected response tag for this mode: {tag_name}")
            exp_op, exp_status, exp_len = EXPECTED_RESP_SPEC[tag_name]
            if exp_len is None:
                exp_len = rtc_count
            if op != exp_op or status != exp_status or body_len != exp_len:
                raise SystemExit(
                    f"RESP {tag_name} mismatch: got (op=0x{op:02x}, status={status}, len={body_len}), "
                    f"expected (op=0x{exp_op:02x}, status={exp_status}, len={exp_len})"
                )

            seen_resp_tags.setdefault(tag_name, []).append(body)
            if tag_name == "rtc_read":
                rtc_captured = body
            elif tag_name == "second_read_1":
                second_captured = body

            dut_tx_counted += len(raw_bytes)
            resp_counted += 1

            frames.append({
                "direction": "dut_to_host",
                "kind": "response",
                "tag_id": tag_id,
                "tag": tag_name,
                "start_cycle": start_cyc,
                "end_cycle": end_cyc,
                "op": chr(op) if 32 <= op < 127 else f"0x{op:02x}",
                "status": status,
                "body_length": body_len,
                "checksum_valid": True,
                "checksum_hex": raw_bytes[-2:].hex(),
                "led_g_n": led_g_n,
                "led_r_n": led_r_n,
                "raw_hex": raw_bytes.hex(),
            })
            continue

        raise SystemExit(f"Unknown frames.log record at line {line_no}: {raw_line}")

    if sim_pass is None:
        raise SystemExit("Simulation ended without SIM_PASS record")

    if (
        sim_pass["host_tx_bytes"] != host_tx_counted
        or sim_pass["dut_tx_bytes"] != dut_tx_counted
        or sim_pass["requests_sent"] != req_counted
        or sim_pass["responses_received"] != resp_counted
    ):
        raise SystemExit(
            f"Count mismatch between TB and Python parser: tb={sim_pass}, "
            f"py=({host_tx_counted}, {dut_tx_counted}, {req_counted}, {resp_counted})"
        )

    missing = sorted(expected_tags - set(seen_resp_tags.keys()))
    if missing:
        raise SystemExit(f"Missing expected verification transactions: {missing}")

    if seen_resp_tags["ident_initial"][-1] != IDENT_EXPECTED:
        raise SystemExit(f"ident_initial payload mismatch: {seen_resp_tags['ident_initial'][-1]!r}")
    if seen_resp_tags["second_poll_status"][-1] != b"\x06":
        raise SystemExit(f"Final second_poll_status != 0x06: {seen_resp_tags['second_poll_status'][-1].hex()}")
    if second_captured != SYNTH_EXPECTED:
        raise SystemExit(
            f"second_read_1 payload mismatch: got {None if second_captured is None else second_captured.hex()}, "
            f"expected {SYNTH_EXPECTED.hex()}"
        )

    if boot_check:
        return frames, {"sim_pass": sim_pass, "playback": playback}, second_captured

    if seen_resp_tags["framing_err_recovery"][-1] != IDENT_EXPECTED:
        raise SystemExit("framing_err_recovery IDENT payload mismatch")
    if seen_resp_tags["status_idle"][-1] != b"\x00":
        raise SystemExit(f"status_idle != 0x00: {seen_resp_tags['status_idle'][-1].hex()}")
    if seen_resp_tags["junk_prefix_recovery"][-1] != b"\x00":
        raise SystemExit("junk_prefix_recovery status != 0x00")
    if seen_resp_tags["rtc_poll_status"][-1] != b"\x06":
        raise SystemExit(f"Final rtc_poll_status != 0x06: {seen_resp_tags['rtc_poll_status'][-1].hex()}")
    if seen_resp_tags["busy_status"][-1] != b"\x01":
        raise SystemExit(f"busy_status != 0x01: {seen_resp_tags['busy_status'][-1].hex()}")
    if seen_resp_tags["post_abort_status"][-1] != b"\x00":
        raise SystemExit(f"post_abort_status != 0x00: {seen_resp_tags['post_abort_status'][-1].hex()}")
    if seen_resp_tags["second_read_2"][-1] != SYNTH_EXPECTED:
        raise SystemExit("second_read_2 payload mismatch")

    if rtc_expected is None or rtc_captured != rtc_expected:
        raise SystemExit(
            f"RTC captured data mismatch (got {0 if rtc_captured is None else len(rtc_captured)} bytes, "
            f"expected {0 if rtc_expected is None else len(rtc_expected)} bytes)"
        )

    return frames, {"sim_pass": sim_pass, "playback": playback}, rtc_captured


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, default=ROOT / "build" / "system",
                        help="Private working directory for simulation artifacts and evidence")
    parser.add_argument("--cells", type=Path, default=ROOT / "cells_sim.v",
                        help="Path to Yosys ice40 cells_sim.v primitive models")
    parser.add_argument("--firmware", type=Path, default=None,
                        help="Compiled 2048-word firmware.hex (loaded in RTL mode; provenance witness only in --mapped mode)")
    parser.add_argument("--mapped", type=Path, default=None,
                        help="Post-synthesis Yosys write_verilog -noattr netlist (replaces rtl/*.v and embeds EBR init)")
    parser.add_argument("--smoke", action="store_true",
                        help="Fast smoke mode: nominal 104 clks/bit UART timing with 64 RTC samples")
    parser.add_argument("--boot-check", action="store_true",
                        help="Fast boot + identify + 16-sample level capture check with external probe pattern")
    parser.add_argument("--timeout", type=int, default=None,
                        help="Wall-clock timeout in seconds for vvp simulation")
    args = parser.parse_args()

    if args.smoke and args.boot_check:
        raise SystemExit("Choose at most one of --smoke and --boot-check")

    mapped_mode = args.mapped is not None
    work = args.work.resolve()
    cells_path = args.cells.resolve()
    mapped_path = args.mapped.resolve() if mapped_mode else None
    rtc_path = (ROOT / "examples" / "rtc.bin").resolve()

    if args.firmware is not None:
        firmware_path: Path | None = args.firmware.resolve()
    elif not mapped_mode:
        firmware_path = (ROOT / "build" / "firmware.hex").resolve()
    else:
        firmware_path = None

    if work == ROOT or (
        ROOT in work.parents
        and work.relative_to(ROOT).parts[0]
        in {"board", "docs", "firmware", "vendor", "rtl", "examples", "verification"}
    ):
        raise SystemExit(f"Refusing to use source directory as --work: {work}")

    if not cells_path.is_file():
        raise SystemExit(f"cells_sim.v not found: {cells_path}")
    if mapped_mode:
        assert mapped_path is not None
        if not mapped_path.is_file():
            raise SystemExit(f"Mapped netlist not found: {mapped_path}")
    if firmware_path is not None:
        validate_firmware_hex(firmware_path)
    elif not mapped_mode:
        raise SystemExit("--firmware PATH is required in RTL mode")

    rtl_srcs: list[Path] = []
    if not mapped_mode:
        rtl_srcs = sorted((ROOT / "rtl").glob("*.v"))
        if not rtl_srcs:
            raise SystemExit(f"No RTL Verilog files found under {ROOT / 'rtl'}")

    rtc_full: bytes | None = None
    rtc_expected: bytes | None = None
    rtc_count = RTC_SMOKE_SAMPLES if args.smoke else RTC_FULL_SAMPLES
    if not args.boot_check:
        if not rtc_path.is_file():
            raise SystemExit(f"RTC trace not found: {rtc_path}")
        rtc_full = rtc_path.read_bytes()
        if len(rtc_full) != RTC_FULL_SAMPLES:
            raise SystemExit(f"Expected {RTC_FULL_SAMPLES} bytes in {rtc_path}, got {len(rtc_full)}")
        if not all(b == 0xFF for b in rtc_full[:10]) or ((rtc_full[10] ^ RTC_VALUE) & RTC_MASK) != 0:
            raise SystemExit("RTC input trace does not match expected pre=10 D1 falling edge contract")
        rtc_expected = rtc_full[:rtc_count]

    if args.boot_check:
        mode_name = "boot-check"
        max_cycles = 600_000
        default_timeout = 300 if mapped_mode else 120
    elif args.smoke:
        mode_name = "smoke"
        max_cycles = 1_500_000
        default_timeout = 600 if mapped_mode else 120
    else:
        mode_name = "full"
        max_cycles = 6_000_000
        default_timeout = 1800 if mapped_mode else 600
    sim_timeout = args.timeout if args.timeout is not None else default_timeout

    work.mkdir(parents=True, exist_ok=True)
    work_fw = work / "firmware.hex"
    if mapped_mode:
        if work_fw.exists():
            if firmware_path is not None and work_fw.resolve() == firmware_path:
                raise SystemExit(
                    "In --mapped mode, --work must be a private directory that does not "
                    "contain the --firmware witness file"
                )
            work_fw.unlink()
        if work_fw.exists():
            raise SystemExit("Failed to keep firmware.hex out of mapped simulation workdir")
    else:
        assert firmware_path is not None
        shutil.copyfile(firmware_path, work_fw)

    if not args.boot_check:
        assert rtc_full is not None
        (work / "rtc_probes.hex").write_text(
            "".join(f"{b:02x}\n" for b in rtc_full),
            encoding="ascii",
        )
    else:
        (work / "rtc_probes.hex").unlink(missing_ok=True)

    t0 = time.monotonic()
    vvp_path = work / "system_tb.vvp"
    iverilog_ver = invoke(work, ["iverilog", "-V"], "iverilog_version.log", 30).splitlines()[0]

    compile_flags = ["-g2012", "-DNO_ICE40_DEFAULT_ASSIGNMENTS"]
    if mapped_mode:
        compile_flags.append("-DMAPPED_NETLIST")
    compile_flags.extend(["-s", "tb_system"])

    if mapped_mode:
        assert mapped_path is not None
        compile_sources = [cells_path, mapped_path, TB_PATH]
    else:
        compile_sources = [cells_path, *rtl_srcs, TB_PATH]

    compile_argv = [
        "iverilog",
        *compile_flags,
        "-o", str(vvp_path),
        *[str(p) for p in compile_sources],
    ]
    portable_compile_cmd = [
        "iverilog",
        *compile_flags,
        "-o", vvp_path.name,
        *[portable_path(p, work) for p in compile_sources],
    ]
    invoke(work, compile_argv, "compile.log", 180)

    sim_plusargs = [f"+MAX_CYCLES={max_cycles}"]
    if args.boot_check:
        sim_plusargs.insert(0, "+BOOT_CHECK=1")
    else:
        sim_plusargs.insert(0, f"+RTC_COUNT={rtc_count}")

    sim_argv = ["vvp", str(vvp_path), *sim_plusargs]
    portable_sim_cmd = ["vvp", vvp_path.name, *sim_plusargs]
    invoke(work, sim_argv, "sim.log", sim_timeout)
    elapsed_s = round(time.monotonic() - t0, 3)

    if mapped_mode and work_fw.exists():
        raise SystemExit("Unexpected firmware.hex found in mapped simulation workdir after vvp")

    frames, parsed_meta, captured_bytes = verify_and_collect(
        work,
        rtc_expected=rtc_expected,
        rtc_count=rtc_count,
        boot_check=args.boot_check,
    )
    captured_path = work / "captured.bin"
    captured_path.write_bytes(captured_bytes)

    effective_baud = CLOCK_HZ / CLKS_PER_BIT
    baud_err_pct = ((effective_baud - NOMINAL_BAUD) / NOMINAL_BAUD) * 100.0
    sim_pass = parsed_meta["sim_pass"]

    (work / "frames.json").write_text(
        json.dumps(frames, indent=2) + "\n",
        encoding="utf-8",
    )

    inputs_info: dict[str, object] = {
        "cells_sim": portable_path(cells_path, work),
        "cells_sim_sha256": sha256_file(cells_path),
    }
    if mapped_mode:
        assert mapped_path is not None
        inputs_info["mapped_netlist"] = portable_path(mapped_path, work)
        inputs_info["mapped_netlist_sha256"] = sha256_file(mapped_path)
        if firmware_path is not None:
            inputs_info["firmware_witness"] = portable_path(firmware_path, work)
            inputs_info["firmware_witness_sha256"] = sha256_file(firmware_path)
    else:
        assert firmware_path is not None
        inputs_info["firmware_hex"] = portable_path(firmware_path, work)
        inputs_info["firmware_hex_sha256"] = sha256_file(firmware_path)
        inputs_info["rtl_hashes"] = {p.name: sha256_file(p) for p in rtl_srcs}
    if rtc_full is not None:
        inputs_info["rtc_bin"] = "examples/rtc.bin"
        inputs_info["rtc_bin_sha256"] = sha256_bytes(rtc_full)

    if args.boot_check:
        rtc_section = None
        boot_capture_section = {
            "mode": "level",
            "sample_rate_hz": CLOCK_HZ // 12,
            "div_m1": 11,
            "pre": 4,
            "mask": 0xFF,
            "value": 0xA5,
            "expected_bytes": len(SYNTH_EXPECTED),
            "captured_bytes": len(captured_bytes),
            "exact_match": captured_bytes == SYNTH_EXPECTED,
            "captured_bin": "captured.bin",
            "captured_sha256": sha256_bytes(captured_bytes),
            "expected_sha256": sha256_bytes(SYNTH_EXPECTED),
        }
        second_capture_section = None
        exercised_list = [
            "boot_without_unsolicited_uart_traffic",
            "continuous_cpu_trap_led_and_unknown_monitoring",
            "cmd_I_identify_22B_ascii_exact",
            "boot_check_level_arm_16B_external_probe_pattern_status_and_readout_exact_match",
        ]
        counts_section = {
            "total_cycles": sim_pass["total_cycles"],
            "virtual_time_ms": round(sim_pass["total_cycles"] / (CLOCK_HZ / 1000.0), 3),
            "host_tx_bytes": sim_pass["host_tx_bytes"],
            "dut_tx_bytes": sim_pass["dut_tx_bytes"],
            "requests_sent": sim_pass["requests_sent"],
            "responses_received": sim_pass["responses_received"],
            "invalid_requests_tested": 0,
            "recovery_sequences_tested": 0,
            "rtc_readout_bytes": 0,
            "second_capture_bytes": len(captured_bytes),
            "cpu_traps": 0,
            "unknown_events": 0,
            "dut_tx_framing_errors": 0,
        }
    else:
        assert rtc_expected is not None
        rtc_section = {
            "source": "examples/rtc.bin",
            "sample_rate_hz": CLOCK_HZ // (RTC_DIV_M1 + 1),
            "div_m1": RTC_DIV_M1,
            "clks_per_sample": RTC_DIV_M1 + 1,
            "edge_mode": True,
            "pre": RTC_PRE,
            "mask": RTC_MASK,
            "value": RTC_VALUE,
            "expected_bytes": rtc_count,
            "captured_bytes": len(captured_bytes),
            "exact_match": captured_bytes == rtc_expected,
            "captured_bin": "captured.bin",
            "captured_sha256": sha256_bytes(captured_bytes),
            "expected_sha256": sha256_bytes(rtc_expected),
        }
        boot_capture_section = None
        second_capture_section = {
            "mode": "level",
            "sample_rate_hz": CLOCK_HZ // 12,
            "div_m1": 11,
            "pre": 4,
            "mask": 0xFF,
            "value": 0xA5,
            "samples": len(SYNTH_EXPECTED),
            "repeatable_readouts_verified": 2,
            "discard_verified": True,
        }
        exercised_list = [
            "boot_without_unsolicited_uart_traffic",
            "continuous_cpu_trap_led_and_unknown_monitoring",
            "cmd_I_identify_22B_ascii_exact",
            "cmd_S_status_idle_busy_done_aborted",
            "cmd_R_not_ready_status_5_when_idle_busy_aborted_discarded",
            "invalid_bad_checksum_status_1_without_state_change",
            "invalid_unknown_op_status_2",
            "invalid_params_arm_pre_gt_count_status_3",
            "invalid_params_edge_mask_zero_status_3",
            "junk_before_magic_including_repeated_0x52_recovery",
            "partial_frame_uart_framing_error_bad_stop_bit_recovery",
            f"rtc_edge_arm_D1_falling_pre10_500kHz_{rtc_count}_samples_exact_match",
            "busy_rejection_A_E_status_4_R_status_5_and_X_abort",
            "second_level_acquisition_16B_distinct_pattern_repeatable_R_and_X_discard",
        ]
        counts_section = {
            "total_cycles": sim_pass["total_cycles"],
            "virtual_time_ms": round(sim_pass["total_cycles"] / (CLOCK_HZ / 1000.0), 3),
            "host_tx_bytes": sim_pass["host_tx_bytes"],
            "dut_tx_bytes": sim_pass["dut_tx_bytes"],
            "requests_sent": sim_pass["requests_sent"],
            "responses_received": sim_pass["responses_received"],
            "invalid_requests_tested": 4,
            "recovery_sequences_tested": 2,
            "rtc_readout_bytes": len(captured_bytes),
            "second_capture_bytes": len(SYNTH_EXPECTED),
            "cpu_traps": 0,
            "unknown_events": 0,
            "dut_tx_framing_errors": 0,
        }

    summary = {
        "status": "PASS",
        "target_kind": "mapped_netlist" if mapped_mode else "rtl",
        "mode": mode_name,
        "provenance": {
            "netlist_mode": mapped_mode,
            "rtl_sources_compiled": not mapped_mode,
            "mapped_netlist_compiled": mapped_mode,
            "firmware_loaded_at_sim_runtime": not mapped_mode,
            "firmware_hex_present_in_workdir": work_fw.exists(),
            "firmware_witness_provided": mapped_mode and (firmware_path is not None),
            "ebr_init_from_mapped_netlist": mapped_mode,
            "port_only_testbench": True,
            "zero_delay_functional_sim": True,
            "timing_backannotation_sdf": False,
        },
        "timing_scope": (
            "Zero-delay functional post-synthesis gate/primitive simulation against Yosys "
            "ice40 cells_sim.v (no SDF back-annotation or post-route delay modeling)."
            if mapped_mode
            else "Zero-delay RTL functional simulation with Yosys ice40 cells_sim.v SPRAM primitives."
        ),
        "effective_comm": {
            "clock_hz": CLOCK_HZ,
            "clks_per_bit": CLKS_PER_BIT,
            "nominal_baud": NOMINAL_BAUD,
            "effective_baud": round(effective_baud, 3),
            "baud_error_pct": round(baud_err_pct, 4),
            "framing": "8N1, idle high, LSB first",
            "clks_per_byte": 10 * CLKS_PER_BIT,
        },
        "rtc_capture": rtc_section,
        "boot_check_capture": boot_capture_section,
        "second_capture": second_capture_section,
        "counts": counts_section,
        "playback": parsed_meta["playback"],
        "exercised": exercised_list,
        "inputs": inputs_info,
        "evidence": {
            "captured_bin": "captured.bin",
            "frames_log": "frames.log",
            "frames_json": "frames.json",
            "summary_json": "summary.json",
            "compile_log": "compile.log",
            "sim_log": "sim.log",
        },
        "tools": {
            "iverilog": iverilog_ver,
            "compile_flags": compile_flags,
            "compile_command": portable_compile_cmd,
            "sim_command": portable_sim_cmd,
            "wall_seconds": elapsed_s,
        },
    }

    summary_text = json.dumps(summary, indent=2) + "\n"
    (work / "summary.json").write_text(summary_text, encoding="utf-8")
    print(summary_text, end="")


if __name__ == "__main__":
    main()
