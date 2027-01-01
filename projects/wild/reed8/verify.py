#!/usr/bin/env python3
"""Check the portable Reed 8 bundle offline with Python 3.10+."""
from pathlib import Path
import argparse
import base64
import hashlib
import json
import re
import subprocess
import sys
import tempfile
import zipfile

ROOT=Path(__file__).resolve().parent
def require(condition,reason):
    if not condition:
        raise ValueError(reason)

def sha(data):
    return hashlib.sha256(data).hexdigest()

def read(path):
    return (ROOT/path).read_bytes()

def digest(path):
    return sha(read(path))

def load(path):
    return json.loads(read(path))

def compare(actual,expected,label):
    require(actual==expected,f"Mismatch in {label}")

def files():
    records=(ROOT/"SHA256SUMS").read_text(encoding="utf-8").splitlines()
    seen=set()
    for line in records:
        value,name=line.split("  ",1)
        require(re.fullmatch("[0-9a-f]{64}",value) and name not in seen,"Invalid digest record")
        target=(ROOT/name).resolve()
        require(target.is_relative_to(ROOT) or name=="../Reed8.html","Unexpected external file")
        compare(digest(name),value,name)
        seen.add(name)
    require({"../Reed8.html","verify.py","artifacts/reed8.bin","artifacts/reed8.wasm"}<=seen,
            "Manifest missing required files")
    print(f"PASS  {len(seen)} listed files match the supplied SHA-256 manifest")

def images():
    board=load("evidence/build.json")
    wasm=load("evidence/model.json")
    pcb=load("evidence/placement.json")
    fw=read("artifacts/firmware.bin")
    words=read("artifacts/firmware.hex").splitlines()
    memory=b"".join(bytes.fromhex(w.decode())[::-1] for w in words)
    compare(memory,fw.ljust(8192,b"\0"),"boot RAM")
    compare(len(fw),board["firmware_image_bytes"],"firmware size")
    compare(digest("board/icebreaker.pcf"),board["pcf_sha256"],"constraint file")
    compare(digest("artifacts/reed8.bin"),board["bitstream_sha256"],"FPGA image")
    compare(digest("artifacts/reed8.wasm"),wasm["model_sha256"],"WebAssembly")
    script=read("lab/rtl.js")
    compare(sha(script),wasm["script_sha256"],"JavaScript wrapper")
    embedded=re.search(rb'const image = "([A-Za-z0-9+/=]+)"',script)
    require(embedded,"Missing embedded model")
    compare(base64.b64decode(embedded[1],validate=True),read("artifacts/reed8.wasm"),"inline WebAssembly")
    rtl={p.name:sha(p.read_bytes()) for p in (ROOT/"rtl").glob("*.v")}
    for source in (board,wasm,load("evidence/system/summary.json")["inputs"]):
        compare(source["rtl_hashes"],rtl,"four shared RTL sources")
        compare(source["firmware_hex_sha256"],digest("artifacts/firmware.hex"),"firmware HEX")
    for name,field in (("driver.cpp","driver_sha256"),("spram.v","spram_sha256")):
        compare(digest("browser/"+name),wasm[field],field)
    compare(pcb["bitstream_sha256"],board["bitstream_sha256"],"placed image")
    compare(pcb["route_report_sha256"],digest("evidence/route.json"),"route report")
    for name,n in pcb["placement_counts"].items():
        compare(board["resources"][name]["used"],n,name)
    pack=load("verification/packing/result-25b1104c.json")
    placed=load("evidence/physical-settings.json")
    for record in (pack,placed):
        compare(record["bitstream_sha256"],board["bitstream_sha256"],"unpacked image")
        compare(record["routed_sha256"],pcb["routed_design_sha256"],"routing identity")
    compare(pack["recovered_sha256"],sha(memory),"recovered physical RAM")
    require(all(obj["rejected"] for obj in pack["negative_controls"].values()),"RAM controls")
    compare(placed["sites"],pcb["placement_counts"],"configured site count")
    with zipfile.ZipFile(ROOT/"evidence/mapped.zip") as z:
        compare(sha(z.read("routed.json")),pack["routed_sha256"],"routed netlist")
        compare(sha(z.read("reed_top.json")),pack["synth_sha256"],"synthesis netlist")
        mapped=sha(z.read("reed_mapped.v"))
    print("PASS  Common RTL, RAM, FPGA image, placement, WASM bytes and recorded reconstruction agree")
    return rtl,mapped,placed["generated_verilog_sha256"]

def evidence(rtl,mapped,recovered):
    isa=load("evidence/isa.json")
    require(isa["totals"]["overall_passed"],"ISA tests")
    for path,expected in isa["hashes"].items():
        compare(digest(path),expected,path)
    check=load("verification/oracle/result-e1090327.json")
    compare(check["rtl_sha256"]["reed_cpu.v"],rtl["reed_cpu.v"],"CPU differential test")
    cap=load("verification/capture/result-b43a9580.json")
    compare(cap["rtl_sha256"],rtl["reed_capture.v"],"capture test")
    for path,value in load("evidence/memory.json")["sha256"].items():
        compare(digest(("rtl/" if path in rtl else "verification/formal/")+path),value,path)
    print("PASS  Test sources, capture model, RV32I and RAM proof input identities")
    rtc=read("examples/rtc.bin")
    with zipfile.ZipFile(ROOT/"examples/rtc.sr") as sr:
        compare(rtc,b"".join(sr.read(f"logic-1-{j}") for j in (1,2,3)),"original recording")
    for path in ("cosim","system","mapped-boot","mapped-full","physical-boot"):
        base="evidence/"+path+"/"
        if path in ("mapped-full","physical-boot") and not (ROOT/base).is_dir():
            continue
        s=load(base+"summary.json")
        compare(s["status"],"PASS",path)
        data=read(base+"captured.bin")
        if path=="cosim":
            compare(s["sha256"]["reed8.wasm"],digest("artifacts/reed8.wasm"),"co-sim model")
            compare(s["sha256"]["reed8_protocol.py"],digest("host/reed8_protocol.py"),"host driver")
        elif path!="system":
            expected=recovered if path=="physical-boot" else mapped
            compare(s["inputs"]["mapped_netlist_sha256"],expected,path+" netlist")
            require(not s["provenance"]["firmware_loaded_at_sim_runtime"],"Unexpected runtime image")
        if path.endswith("-boot"):
            compare(sha(data),s["boot_check_capture"]["expected_sha256"],path+" test pattern")
        else:
            compare(data,rtc,path+" RTC bytes")
        print(f"PASS  {path} | {len(data)} captured bytes")
    alt=load("verification/ols/evidence/rtl/inputs.json")
    for key in ("frames.json","frames.log","captured.bin"):
        compare(read("evidence/system/"+key),read("evidence/mapped-full/"+key),"RTL and mapped "+key)
    require(b"False RX activity" in read("verification/uart/regression/before.log"),"Missing regression")
    require(b"ALL REED_UART VERIFICATION SUITES PASSED" in read("evidence/uart.log"),"UART retest")
    compare(alt["generated_sha256"]["firmware.hex"],digest("extras/ols-firmware/artifacts/firmware.hex"),"OLS firmware")
    compare(read("evidence/decoded.txt"),read("examples/rtc.sigrok.txt"),"I2C annotations")
    print("PASS  Original .sr recording, UART captures and I²C annotations")

def run(cmd):
    result=subprocess.run(cmd,cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.STDOUT)
    if result.returncode:
        sys.stdout.buffer.write(result.stdout)
        raise RuntimeError(f"Command failed with exit {result.returncode}")
    return result.stdout

def check_bundle():
    py=[sys.executable,"-IBS","-X","utf8"]
    for script in ("verify","journey","handoff","scale"):
        browser=load("verification/reader/"+script+"-final.json")
        compare(browser["sha256"],digest("../Reed8.html"),"browser QA version")
        require(browser["sameFile"] and not browser["external"] and not browser["errors"],script)
        if script=="verify":
            require(browser["outcome"]=="passed" and browser["loaded"],"WASM load not observed")
            for item in browser["loaded"]:
                compare(item["sha256"],digest("artifacts/reed8.wasm"),"browser-loaded model")
    print("PASS  Four browser records reference the final file and the loaded WASM matches")
    for script,args in (("blind/verify.py",["first"]),("blind/verify.py",["second"]),
                        ("blind/compare.py",["first","second"]),("ols/check_evidence.py",[])):
        run([*py,"verification/"+script,*args])
        print("PASS  "+script+" "+" ".join(args))
    with tempfile.TemporaryDirectory() as tmp:
        page=Path(tmp)/"Reed8.html"
        run([*py,"browser/package.py","--out",page])
        compare(page.read_bytes(),read("../Reed8.html"),"single-file offline reproduction")
        print("PASS  Rebuilt identical offline HTML from local source and artifacts")

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--simulate",action="store_true",help="also run the compiled model with Node.js")
    args=parser.parse_args()
    files()
    evidence(*images())
    check_bundle()
    if args.simulate:
        run(["node","lab/test_lab.js"])
        print("PASS  Nine instrument checks including live UART replay in the compiled model")
    print("OK    No board accessed. This checks internal consistency, not author identity.")

if __name__=="__main__":
    main()
