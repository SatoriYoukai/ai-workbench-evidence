#!/usr/bin/env python3
"""Reed 8 加固补充包独立离线校验与源码树重建工具（仅用 Python 3.11+ 标准库）。"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sys
from pathlib import Path

HARDENED = Path(__file__).resolve().parent
PERSONAL_PATH_RE = re.compile(r"(?:[A-Za-z]:[\\/]|/(?:Users|home)/)[^\s\"',)]+")
HUNK_RE = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@")
SUM_RE = re.compile(
    r"^SUMMARY\[CPB=(\d+)\]\s+group=(\S+)\s+total=(\d+)\s+pass=(\d+)\s+"
    r"fail=(\d+)\s+sc=(\d+)\s+sd=(\d+)\s+fe=(\d+)\s+inv=(\d+)$"
)
CPB_RE = re.compile(
    r"^CPB_TOTAL\[CPB=(\d+)\]\s+total=(\d+)\s+pass=(\d+)\s+fail=(\d+)\s+"
    r"sc=(\d+)\s+sd=(\d+)\s+fe=(\d+)\s+inv=(\d+)\s+ctrl_fail=(\d+)\s+"
    r"inv_detail=\([^)]+\)\s+cycles=(\d+)$"
)
GRAND_RE = re.compile(
    r"^GRAND_TOTAL\[LABEL=([^\]]+)\]\s+cpbs=(\d+)\s+total=(\d+)\s+pass=(\d+)\s+"
    r"fail=(\d+)\s+sc=(\d+)\s+sd=(\d+)\s+fe=(\d+)\s+inv=(\d+)\s+"
    r"ctrl_fail=(\d+)\s+cycles=(\d+)$"
)
VERDICT_RE = re.compile(r"^VERDICT\[LABEL=([^\]]+)\]\s+(PASS|FAIL)\s+\((?:fail=)?(\d+)/(\d+)")
SKIP_TOP = {
    "artifacts": "旧版预编译 reed8.bin/reed8.wasm，避免新构建混用旧产物",
    "evidence": "原版发布证据与报告，禁止被加固源码树静默继承",
    "lab": "原版预编译 rtl.js 与布局页，需由新构建重新生成",
    "derived": "本地派生草稿目录，非源码输入",
    "build": "历史构建缓存，重建须从空目录开始",
    "Reed8.html": "封装原版模型与旧证据的离线页",
    "verify.py": "仅校验原版发布哈希的旧校验器",
    ".git": "版本库元数据",
    "__pycache__": "Python 字节码缓存",
}
SKIP_BLIND_RUNS = {"first", "second"}


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def safe_rel(root: Path, rel: str) -> Path:
    if chr(92) in rel or rel.startswith("/") or Path(rel).is_absolute() or Path(rel).drive or ".." in Path(rel).parts:
        raise ValueError(f"Unsafe relative path: {rel}")
    root_r = root.resolve()
    target = (root_r / rel).resolve()
    if root_r not in target.parents:
        raise ValueError(f"Path escapes root: {rel}")
    return target


def apply_unified_diff(orig_map: dict[str, bytes], diff_text: str) -> dict[str, bytes]:
    if "\r" in diff_text:
        raise ValueError("patch.diff contains CR byte")
    lines, i, rebuilt = diff_text.splitlines(), 0, {}
    while i < len(lines):
        if not lines[i].startswith("--- a/") or i + 1 >= len(lines) or not lines[i + 1].startswith("+++ b/"):
            raise ValueError(f"Bad diff header at line {i + 1}")
        rel = lines[i][6:]
        if lines[i + 1][6:] != rel or rel not in orig_map:
            raise ValueError(f"Unexpected diff path: {rel}")
        if b"\r" in orig_map[rel]:
            raise ValueError(f"Original file has CR byte: {rel}")
        src, out, cursor, i, hunks = orig_map[rel].decode("utf-8").splitlines(), [], 0, i + 2, 0
        while i < len(lines) and lines[i].startswith("@@ "):
            m = HUNK_RE.match(lines[i])
            if not m:
                raise ValueError(f"Bad hunk header in {rel}")
            o_s = int(m.group(1))
            o_n = int(m.group(2)) if m.group(2) is not None else 1
            n_n = int(m.group(4)) if m.group(4) is not None else 1
            idx = o_s if o_n == 0 else o_s - 1
            if idx < cursor or idx > len(src):
                raise ValueError(f"Hunk out of range in {rel}")
            out.extend(src[cursor:idx])
            cursor, i, so, sn = idx, i + 1, 0, 0
            while so < o_n or sn < n_n:
                tag, body = lines[i][0], lines[i][1:]
                if tag == " ":
                    if src[cursor] != body:
                        raise ValueError(f"Context mismatch in {rel}")
                    out.append(body); cursor += 1; so += 1; sn += 1
                elif tag == "-":
                    if src[cursor] != body:
                        raise ValueError(f"Delete mismatch in {rel}")
                    cursor += 1; so += 1
                elif tag == "+":
                    out.append(body); sn += 1
                else:
                    raise ValueError(f"Invalid diff line in {rel}")
                i += 1
            if so != o_n or sn != n_n:
                raise ValueError(f"Hunk count mismatch in {rel}")
            hunks += 1
        if hunks == 0:
            raise ValueError(f"Empty hunk list for {rel}")
        out.extend(src[cursor:])
        rebuilt[rel] = (("\n".join(out) + "\n") if out else "").encode("utf-8")
    return rebuilt


def recompute_stress_log(path: Path) -> dict[str, int | str]:
    keys = ("total", "pass", "fail", "sc", "sd", "fe", "inv")
    rows: dict[int, list[dict[str, int | str]]] = {}
    cpbs: dict[int, dict[str, int]] = {}
    grand, verdict = None, None
    for ln in path.read_text(encoding="utf-8").splitlines():
        if m := SUM_RE.match(ln):
            cpb, grp = int(m.group(1)), m.group(2)
            r = {k: int(m.group(idx)) for idx, k in enumerate(keys, start=3)}
            if r["pass"] + r["fail"] != r["total"] or r["sc"] + r["sd"] + r["fe"] + r["inv"] != r["fail"]:
                raise ValueError(f"Row sum failed in {path.name}: {ln}")
            rows.setdefault(cpb, []).append({"group": grp, **r})
        elif m := CPB_RE.match(ln):
            cpbs[int(m.group(1))] = {**{k: int(m.group(idx)) for idx, k in enumerate(keys, start=2)},
                                     "ctrl_fail": int(m.group(9)), "cycles": int(m.group(10))}
        elif m := GRAND_RE.match(ln):
            grand = {"label": m.group(1), "cpbs": int(m.group(2)),
                     **{k: int(m.group(idx)) for idx, k in enumerate(keys, start=3)},
                     "ctrl_fail": int(m.group(10)), "cycles": int(m.group(11))}
        elif m := VERDICT_RE.match(ln):
            verdict = (m.group(1), m.group(2), int(m.group(3)), int(m.group(4)))
    if not rows or set(rows) != set(cpbs) or grand is None or verdict is None:
        raise ValueError(f"Incomplete stress log: {path.name}")
    for cpb, recs in rows.items():
        for k in keys:
            if sum(int(r[k]) for r in recs) != cpbs[cpb][k]:
                raise ValueError(f"CPB={cpb} {k} sum mismatch")
        if sum(int(r["fail"]) for r in recs if r["group"] in ("A_POS_CTRL", "B_NEG_CTRL")) != cpbs[cpb]["ctrl_fail"]:
            raise ValueError(f"CPB={cpb} ctrl_fail mismatch")
    if len(cpbs) != grand["cpbs"]:
        raise ValueError("CPB count mismatch")
    for k in (*keys, "ctrl_fail", "cycles"):
        if sum(c[k] for c in cpbs.values()) != grand[k]:
            raise ValueError(f"GRAND_TOTAL {k} mismatch")
    exp_v = "PASS" if grand["fail"] == 0 and grand["ctrl_fail"] == 0 else "FAIL"
    if verdict != (grand["label"], exp_v, grand["fail"], grand["total"]):
        raise ValueError(f"VERDICT mismatch in {path.name}")
    return grand


def verify_against_orig(orig_dir: Path, manifest: dict) -> dict[str, bytes]:
    orig_map: dict[str, bytes] = {}
    for rel, exp_sha in manifest["original_sha256"].items():
        p = safe_rel(orig_dir, rel)
        if not p.is_file():
            raise ValueError(f"Missing original file: {p}")
        data = p.read_bytes()
        if sha256_bytes(data) != exp_sha:
            raise ValueError(f"Original SHA-256 mismatch: {rel}")
        orig_map[rel] = data
    diff_text = (HARDENED / "patch.diff").read_bytes().decode("utf-8")
    rebuilt = apply_unified_diff(orig_map, diff_text)
    if set(rebuilt) != set(manifest["patched_sha256"]):
        raise ValueError("patch.diff file list mismatch")
    for rel, exp_sha in manifest["patched_sha256"].items():
        if sha256_bytes(rebuilt[rel]) != exp_sha:
            raise ValueError(f"Reconstructed patched SHA mismatch: {rel}")
        if rebuilt[rel] != safe_rel(HARDENED, f"patched/{rel}").read_bytes():
            raise ValueError(f"Reconstructed bytes differ from patched/{rel}")
    return rebuilt


def materialize_tree(orig_dir: Path, dest_arg: str, manifest: dict) -> None:
    dest = Path(dest_arg).expanduser().resolve()
    if dest.exists() or dest.is_symlink():
        raise ValueError(f"Refusing to overwrite existing destination: {dest}")
    for forbidden in (HARDENED, orig_dir):
        if dest == forbidden or forbidden in dest.parents or dest in forbidden.parents:
            raise ValueError(f"Destination overlaps protected directory: {dest}")
    rebuilt = verify_against_orig(orig_dir, manifest)
    dest.mkdir(parents=True, exist_ok=False)
    excluded: list[str] = []
    for item in sorted(orig_dir.iterdir()):
        if item.name in SKIP_TOP:
            excluded.append(f"{item.name} ({SKIP_TOP[item.name]})")
            continue
        if item.is_symlink():
            excluded.append(f"{item.name} (符号链接已跳过)")
            continue
        dst_item = dest / item.name
        if item.is_file():
            shutil.copyfile(item, dst_item)
        elif item.is_dir():
            for src_file in sorted(item.rglob("*")):
                rel_p = src_file.relative_to(orig_dir)
                if "__pycache__" in rel_p.parts or src_file.suffix == ".pyc" or src_file.is_symlink():
                    continue
                if rel_p.parts[:2] == ("verification", "blind") and len(rel_p.parts) >= 3 and rel_p.parts[2] in SKIP_BLIND_RUNS:
                    tag = f"verification/blind/{rel_p.parts[2]} (原版盲测旧结果，避免混充新版证据)"
                    if tag not in excluded:
                        excluded.append(tag)
                    continue
                out_f = dest / rel_p
                if src_file.is_dir():
                    out_f.mkdir(parents=True, exist_ok=True)
                else:
                    out_f.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copyfile(src_file, out_f)
    for rel, content in rebuilt.items():
        out_f = safe_rel(dest, rel)
        out_f.parent.mkdir(parents=True, exist_ok=True)
        out_f.write_bytes(content)
        if sha256_bytes(out_f.read_bytes()) != manifest["patched_sha256"][rel]:
            raise ValueError(f"Materialized file check failed: {rel}")
    print(f"MATERIALIZED: {dest} (4 patched files applied and SHA-verified)")
    print("EXCLUDED_STALE:")
    for note in excluded:
        print(f"  - {note}")


def main() -> int:
    ap = argparse.ArgumentParser(description="Verify Reed 8 hardened supplement offline.")
    ap.add_argument("--orig", type=Path, help="Original reed8 directory (default: ../reed8)")
    ap.add_argument("--materialize", type=str, help="Build clean patched source tree at new path")
    args = ap.parse_args()
    manifest = json.loads((HARDENED / "manifest.json").read_text(encoding="utf-8"))
    expected_files = set(manifest["files"])
    actual_files = {
        p.relative_to(HARDENED).as_posix()
        for p in HARDENED.rglob("*")
        if p.is_file() and p.name != "manifest.json" and "__pycache__" not in p.parts
    }
    if actual_files != expected_files:
        raise ValueError(f"File set mismatch: extra={sorted(actual_files - expected_files)}, missing={sorted(expected_files - actual_files)}")
    for rel, meta in manifest["files"].items():
        data = safe_rel(HARDENED, rel).read_bytes()
        if len(data) != meta["bytes"] or sha256_bytes(data) != meta["sha256"]:
            raise ValueError(f"Integrity mismatch: {rel}")
    diff_raw = (HARDENED / "patch.diff").read_bytes()
    if b"\r" in diff_raw:
        raise ValueError("patch.diff contains CR byte")
    build_text = (HARDENED / "build/build.json").read_text(encoding="utf-8")
    if PERSONAL_PATH_RE.search(build_text):
        raise ValueError("Personal path detected in build/build.json")
    binfo = json.loads(build_text)
    if binfo["bitstream_sha256"] != manifest["files"]["build/reed8.bin"]["sha256"]:
        raise ValueError("build.json bitstream_sha256 mismatch")
    if binfo["rtl_hashes"]["reed_uart.v"] != manifest["files"]["patched/rtl/reed_uart.v"]["sha256"]:
        raise ValueError("build.json reed_uart.v hash mismatch")
    if binfo["bitstream_roundtrip"] != "identical":
        raise ValueError("build.json bitstream_roundtrip not identical")
    if any(c["constraint"] < 12 or c["achieved"] < c["constraint"] for c in binfo["clock_MHz"].values()):
        raise ValueError("build.json 12 MHz timing constraint not met")
    orig_g = recompute_stress_log(HARDENED / "tests/stress/original.log")
    cand_g = recompute_stress_log(HARDENED / "tests/stress/candidate.log")
    if orig_g != manifest["stress_summary"]["original"] or cand_g != manifest["stress_summary"]["candidate"]:
        raise ValueError("Recomputed stress totals differ from manifest.json")
    if orig_g["fail"] != 236 or orig_g["total"] != 7522 or cand_g["fail"] != 0 or cand_g["total"] != 7522:
        raise ValueError("Unexpected stress failure counts")
    print(f"SHA_AND_BUILD_OK: {len(expected_files)} files verified")
    print(f"STRESS_RECOMPUTED_OK: original={orig_g['fail']}/{orig_g['total']} fail, candidate={cand_g['fail']}/{cand_g['total']} fail")
    orig_dir = (args.orig.resolve() if args.orig else (HARDENED.parent / "reed8").resolve())
    if args.materialize:
        if not orig_dir.is_dir():
            raise ValueError(f"Original reed8 directory required for --materialize: {orig_dir}")
        materialize_tree(orig_dir, args.materialize, manifest)
    elif orig_dir.is_dir():
        verify_against_orig(orig_dir, manifest)
        print(f"DIFF_APPLY_OK: 4 files reconstructed from {orig_dir} match patched/* byte-for-byte")
    elif args.orig is not None:
        raise ValueError(f"Specified --orig directory not found: {orig_dir}")
    else:
        print("DIFF_APPLY_SKIPPED: sibling ../reed8 not found (pass --orig <path> to verify against original)")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"VERIFY_FAIL: {exc}", file=sys.stderr)
        raise SystemExit(1)
