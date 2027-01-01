#!/usr/bin/env python3
"""Generate the in-browser Reed 8 RTL simulator without a web server."""
import argparse
import base64
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
EXPORTS=["advance","consume","cycle_count","rx_pointer","rx_size"]

def digest(p):
    return sha256(p.read_bytes()).hexdigest()

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work",required=True,type=Path,help="private scratch directory")
    parser.add_argument("--firmware",required=True,type=Path,help="built firmware.hex")
    parser.add_argument("--clang",required=True,type=Path,help="WASI SDK bin/clang++")
    parser.add_argument("--runtime",required=True,type=Path,
                        help="Yosys share/yosys/include/backends/cxxrtl/runtime")
    parser.add_argument("--out",type=Path,default=ROOT/"lab"/"rtl.js")
    args=parser.parse_args()
    work=args.work.resolve()
    work.mkdir(parents=True,exist_ok=True)
    files=sorted((ROOT/"rtl").glob("*.v"))
    if not files or not all(p.stem.replace("_","").isalnum() for p in files):
        raise SystemExit("Missing or invalid RTL sources")
    for src in [*files,HERE/"spram.v",HERE/"driver.cpp"]:
        shutil.copyfile(src,work/src.name)
    shutil.copyfile(args.firmware,work/"firmware.hex")
    program="read_verilog -sv "+" ".join(p.name for p in files)+" spram.v\n"
    program+="hierarchy -check -top reed_top\nproc\nflatten\nopt\nmemory_collect\n"
    program+="opt_clean\ncheck -assert\nwrite_cxxrtl -g0 -O5 model.cc\n"
    (work/"model.ys").write_text(program,encoding="ascii")
    subprocess.run(["yosys","-q","-l","model.log","-s","model.ys"],cwd=work,check=True)
    clang=str(args.clang.resolve())
    flags=[clang,"-I",str(args.runtime.resolve()),"-std=c++17","-O3","-DNDEBUG",
           "-fno-exceptions","-mexec-model=reactor","-Wl,--strip-all","-Wl,--threads=1",
           *["-Wl,--export="+name for name in EXPORTS],"driver.cpp","-o","reed8.wasm"]
    subprocess.run(flags,cwd=work,check=True)
    image=work/"reed8.wasm"
    template=(HERE/"replay.js").read_text(encoding="utf-8")
    if template.count("__WASM_B64__")!=1:
        raise SystemExit("Missing model placeholder")
    js=template.replace("__WASM_B64__",base64.b64encode(image.read_bytes()).decode("ascii"))
    args.out.parent.mkdir(parents=True,exist_ok=True)
    args.out.write_bytes(js.encode("utf-8"))
    summary={
        "yosys":subprocess.check_output(["yosys","-V"],text=True).strip(),
        "clang":subprocess.check_output([clang,"--version"],text=True).splitlines()[0],
        "firmware_hex_sha256":digest(work/"firmware.hex"),
        "rtl_hashes":{p.name:digest(p) for p in files},
        "model_sha256":digest(image),"script_sha256":digest(args.out),
        "driver_sha256":digest(HERE/"driver.cpp"),"spram_sha256":digest(HERE/"spram.v"),
        "wasm_bytes":image.stat().st_size,
    }
    report=json.dumps(summary,sort_keys=True,indent=2)+"\n"
    (work/"model.json").write_bytes(report.encode("utf-8"))
    print(report)

if __name__=="__main__":
    main()
