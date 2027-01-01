#!/usr/bin/env python3
"""Check pinned inputs and compare the original with the reconstructed signal."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import subprocess
import zipfile

ROOT=Path(__file__).resolve().parents[1]
RTC="bd0ee369a1c8f134b8505fd928700088ee4e3034bb09226bf1e67d81eb438db5"
PCB="5fdeded74e6dcaea43feb040877e73d3435fd4da4585ed725d6152a7d00481bf"
NETS=dict(clk="FTDI_CLK",btn_n="~BUTTON",uart_rx="Rx_TTL|FIFO_D0",
          uart_tx="Tx_TTL|FIFO_D1",led_g_n="~LEDG",led_r_n="~LEDR")
NETS.update({f"probes[{i}]":f"P1A{pin}" for i,pin in enumerate((1,2,3,4,7,8,9,10))})

def require(condition, message):
    if not condition:
        raise SystemExit(message)

def verify_pins(pcb):
    require(sha256(pcb.read_bytes()).hexdigest()==PCB,"Unexpected PCB revision")
    qfn=pcb.read_text(encoding="utf8").split("QFN-48-1EP",1)[1].split("  (module ",1)[0]
    pairs=re.findall(r"\(pad (\d+) [^\n]*\n\s*\(net \d+ /([^)]+)\)",qfn)
    pads=dict(pairs)
    constrained={}
    for line in (ROOT/"board/icebreaker.pcf").read_text(encoding="utf8").splitlines():
        line=line.split("#",1)[0].strip()
        if line:
            tag,signal,pad=line.split()
            require(tag=="set_io" and signal not in constrained,"Unexpected constraint")
            constrained[signal]=pads[pad]
    require(constrained==NETS,"Signal-to-pad assignment does not match the routed PCB")
    return len(constrained)

def decode(program, path, native):
    options = [] if native else ["-I","binary:numchannels=8:samplerate=500000"]
    ids = "i2c:scl=CLK:sda=DATA" if native else "i2c:scl=0:sda=1"
    result=subprocess.run([program,"-i",str(path),*options,"-P",ids,
                           "--protocol-decoder-samplenum"],check=True,
                          stdout=subprocess.PIPE)
    return result.stdout.decode("utf-8").splitlines()

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--pcb",type=Path,help="original v1.0e KiCad PCB from docs/inputs.md")
    p.add_argument("--captured",type=Path,help="UART sample payload returned by the full SoC simulation")
    p.add_argument("--sigrok",metavar="PROGRAM",help="sigrok-cli executable or compatible wrapper")
    p.add_argument("--work",type=Path,default=ROOT/"build"/"fixtures")
    args=p.parse_args()
    args.work.mkdir(parents=True,exist_ok=True)
    report=args.work/"fixtures.json"
    report.unlink(missing_ok=True)
    src=ROOT/"examples"/"rtc.sr"
    require(sha256(src.read_bytes()).hexdigest()==RTC,"Original recording hash mismatch")
    with zipfile.ZipFile(src,"r") as z:
        chunks=[z.read("logic-1-"+str(i)) for i in (1,2,3)]
        require([len(c) for c in chunks]==[10,862,128],"Unexpected session chunks")
        meta=z.read("metadata").decode()
        require("samplerate=500 kHz" in meta and "probe1=CLK" in meta and
                "probe2=DATA" in meta,"Unexpected session metadata")
    raw=b"".join(chunks)
    require(raw==(ROOT/"examples"/"rtc.bin").read_bytes(),"Raw capture extraction mismatch")
    result={"input_sha256":RTC,"samples":len(raw),"sample_hz":500000,
            "signal_sha256":sha256(raw).hexdigest(),"uart_checked":False,"decoder_checked":False}
    if args.pcb:
        result["verified_pins"]=verify_pins(args.pcb)
    replay=ROOT/"examples"/"rtc.bin"
    if args.captured:
        replay=args.captured
        require(replay.resolve()!=(ROOT/"examples"/"rtc.bin").resolve(),
                "The source waveform is not a UART recording")
        got=replay.read_bytes()
        require(len(got)==len(raw),f"Length mismatch, UART returned {len(got)} bytes")
        differences=[i for i,(x,y) in enumerate(zip(raw,got)) if x!=y]
        require(not differences,f"Differing UART indices: {differences[:8]}")
        result.update(uart_checked=True,uart_differences=0,uart_sha256=sha256(got).hexdigest())
    if args.sigrok:
        ref=decode(args.sigrok,src,True)
        actual=decode(args.sigrok,replay,False)
        require(ref==actual,"sigrok annotations differ between original session and replay")
        reads=[line.split("Data read: ")[1] for line in ref if "Data read: " in line]
        require(reads=="41 39 68 06 02 02 19 03".split(),"Unexpected RTC read payload")
        require(sum("Address write: 68" in line for line in ref)==1 and
                sum("Address read: 68" in line for line in ref)==1 and
                sum("Data write: 00" in line for line in ref)==1,"Unexpected address or pointer")
        (args.work/"decoded.txt").write_bytes(("\n".join(actual)+"\n").encode())
        result.update(decoder_checked=True,annotation_count=len(actual),
                      annotation_differences=0,rtc_read_hex=reads)
    data=json.dumps(result,indent=2,sort_keys=True)+"\n"
    report.write_bytes(data.encode())
    print(data)

if __name__=="__main__":
    main()
