#!/usr/bin/env python3
"""Build Reed 8 firmware and its iCEBreaker FPGA image. Never programs a board."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parent
CLOCK_MHZ = 12
RAM_BYTES = 8192

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def invoke(work, argv, log=None):
    print("+", subprocess.list2cmdline([str(a) for a in argv]), flush=True)
    if shutil.which(argv[0]) is None:
        raise SystemExit(f"{argv[0]} missing. See the toolchain section in README.md.")
    env = os.environ.copy()
    if os.name == "nt" and argv[0] == "nextpnr-ice40":
        # The Windows OSS CAD binary embeds its own Python runtime.
        # Keep this local to the subprocess, leaving the host Python intact.
        cad = Path(shutil.which(argv[0])).resolve().parent.parent
        if any((cad / "lib").glob("python3.*/encodings/__init__.py")):
            env.update(PYTHONHOME=str(cad), PYTHONPATH="")
    result = subprocess.run(argv, cwd=work, stdin=subprocess.DEVNULL, env=env,
                            stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    if log:
        (work / log).write_bytes(result.stdout)
    output = result.stdout.decode("utf-8", "replace")
    if result.returncode:
        print("\n".join(output.splitlines()[-40:]), file=sys.stderr)
        raise SystemExit(f"{argv[0]} returned {result.returncode}. Full log: {log}")
    return output

def firmware(work, prefix, alternate_main=None):
    flags = [
        "-march=rv32i", "-mabi=ilp32", "-nostdlib", "-nostartfiles",
        "-ffreestanding", "-fno-builtin", "-Os", "-msmall-data-limit=0",
        "-Wall", "-Wextra", "-Wl,--no-relax", "-Wl,--build-id=none",
        "-Wl,-Map=firmware.map", "-T", "firmware/link.ld",
        "firmware/boot.S", "firmware/main.c", "-o", "firmware.elf",
    ]
    fw = work / "firmware"
    fw.mkdir(exist_ok=True)
    for src in sorted((ROOT / "firmware").iterdir()):
        if src.suffix in (".S", ".c", ".h", ".ld"):
            shutil.copyfile(src, fw / src.name)
    if alternate_main is not None:
        shutil.copyfile(alternate_main, fw / "main.c")
    compiler = invoke(work, [prefix+"gcc", "--version"]).splitlines()[0]
    invoke(work, [prefix+"gcc", *flags], "cc.log")
    invoke(work, [prefix+"objcopy", "-O", "binary", "firmware.elf", "firmware.bin"], "objcopy.log")
    invoke(work, [prefix+"objdump", "-M", "no-aliases", "-d", "firmware.elf"], "firmware.lst")
    size = invoke(work, [prefix+"size", "firmware.elf"], "size.log")
    print(size.rstrip())
    data = (work / "firmware.bin").read_bytes()
    if not 0 < len(data) < RAM_BYTES:
        raise SystemExit(f"Bad image size {len(data)}")
    padded = data.ljust(RAM_BYTES, b"\0")
    words = "".join(padded[i:i+4][::-1].hex()+"\n" for i in range(0, RAM_BYTES, 4))
    (work / "firmware.hex").write_bytes(words.encode("ascii"))
    return {"compiler":compiler, "firmware_image_bytes":len(data), "ebr_bytes":RAM_BYTES,
            "firmware_hex_sha256":sha(work / "firmware.hex")}

def synthesize(work):
    srcs = sorted((ROOT / "rtl").glob("*.v"))
    if not srcs or any(not p.stem.replace("_","").isalnum() for p in srcs):
        raise SystemExit("Missing RTL files or unsupported file name")
    for src in srcs:
        shutil.copyfile(src, work / src.name)
    shutil.copyfile(ROOT / "board/icebreaker.pcf", work / "icebreaker.pcf")
    commands = [
        "read_verilog -sv "+" ".join(p.name for p in srcs),
        "synth_ice40 -top reed_top -json reed_top.json",
        "check -assert", "stat", "write_verilog -noattr reed_mapped.v",
    ]
    (work / "synth.ys").write_bytes(("\n".join(commands)+"\n").encode())
    vers = invoke(work, ["yosys","-V"]).strip()
    invoke(work, ["yosys", "-s", "synth.ys"], "synth.log")
    return {"yosys":vers, "rtl_hashes":{p.name:sha(p) for p in srcs},
            "pcf_sha256":sha(work / "icebreaker.pcf")}

def route(work, seed):
    vers = invoke(work, ["nextpnr-ice40","--version"]).strip()
    flags = [
        "--up5k", "--package", "sg48", "--freq", str(CLOCK_MHZ),
        "--json", "reed_top.json", "--pcf", "icebreaker.pcf", "--asc", "reed_top.asc",
        "--report", "route.json", "--write", "routed.json", "--seed", str(seed),
        "--threads", "1",
    ]
    invoke(work, ["nextpnr-ice40", *flags], "route.log")
    report = json.loads((work/"route.json").read_text(encoding="utf-8"))
    clocks = report["fmax"]
    if len(clocks) != 1 or any(x["constraint"] < CLOCK_MHZ or x["achieved"] < x["constraint"]
                               for x in clocks.values()):
        raise SystemExit(f"Missing or failed 12 MHz timing constraint: {clocks}")
    utilization = report["utilization"]
    if utilization["ICESTORM_SPRAM"]["used"] != 2 or utilization["SB_IO"]["used"] != 14:
        raise SystemExit("Capture banks or pin count changed. Inspect the mapped netlist.")
    invoke(work, ["icepack", "reed_top.asc", "reed8.bin"], "pack.log")
    image = work / "reed8.bin"
    if image.stat().st_size < 1024:
        raise SystemExit("Missing bitstream payload")
    invoke(work, ["icepack", "-u", "reed8.bin", "unpacked.asc"], "unpack.log")
    invoke(work, ["icepack", "unpacked.asc", "repacked.bin"], "repack.log")
    if image.read_bytes() != (work/"repacked.bin").read_bytes():
        raise SystemExit("Bitstream pack/unpack roundtrip mismatch")
    return {"nextpnr":vers, "seed":seed, "clock_MHz":clocks, "resources":utilization,
            "bitstream_bytes":image.stat().st_size, "bitstream_sha256":sha(image),
            "bitstream_roundtrip":"identical"}

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("target", choices=("firmware","synth","board"), nargs="?", default="board")
    p.add_argument("--work", type=Path, default=ROOT/"build")
    p.add_argument("--prefix", default=os.environ.get("RISCV_PREFIX","riscv-none-elf-"),
                   help="RISC-V GCC prefix, e.g. riscv64-unknown-elf-")
    p.add_argument("--seed",type=int,default=1)
    p.add_argument("--main",type=Path,help="optional alternate bare-metal main.c (use a separate --work)")
    args=p.parse_args()
    work=args.work.resolve()
    if work==ROOT or ROOT in work.parents and work.relative_to(ROOT).parts[0] in {
        "board","docs","firmware","vendor","rtl","lab","evidence","verification","host","examples","browser","artifacts"
    }:
        raise SystemExit("Use a separate build directory")
    work.mkdir(parents=True,exist_ok=True)
    record=work/"build.json"
    record.unlink(missing_ok=True)
    result={"target":args.target,"board":"iCEBreaker v1.0e, iCE40UP5K-SG48"}
    result.update(firmware(work,args.prefix,args.main))
    if args.main is not None:
        result["alternate_main_sha256"]=sha(work/"firmware/main.c")
    if args.target in ("synth","board"):
        result.update(synthesize(work))
    if args.target=="board":
        result.update(route(work,args.seed))
    summary=json.dumps(result,indent=2,sort_keys=True)+"\n"
    record.write_bytes(summary.encode())
    print(summary)

if __name__=="__main__":
    main()
