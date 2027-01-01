#!/usr/bin/env python3
"""Exercise the shipping Python client against the shipping WebAssembly SoC."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from contextlib import contextmanager

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(ROOT))
from host.reed8_protocol import Reed8, DeviceError, Status, checksum, encode_request

def check(ok,msg):
    if not ok:
        raise RuntimeError(msg)

def hashfile(path):
    return sha256(path.read_bytes()).hexdigest()

class SerialAdapter:
    """Transport API plus external probe control. No knowledge of protocol."""
    def __init__(self,proc):
        self.proc=proc
        self.clocks=104
        self.cycle=0
        self.tx=bytearray()
        self.rx=bytearray()
        self.log=[]
        self.read_limit=23

    def command(self,cmd,**params):
        row={"cmd":cmd,**params}
        self.proc.stdin.write(json.dumps(row)+"\n")
        self.proc.stdin.flush()
        answer=self.proc.stdout.readline()
        check(answer,"The Node bridge exited before replying")
        reply=json.loads(answer)
        self.log.append({"at":self.cycle,**row,**{"result":reply}})
        self.cycle=reply["cycles"]
        return reply

    def write(self,data):
        self.inject(data)
        return len(data)

    def inject(self,data,stop=1):
        self.command("write",data=data.hex(),clocks=self.clocks,stop=stop)
        self.tx.extend(data)

    def read(self,n):
        n=min(n,self.read_limit)
        b=bytes.fromhex(self.command("read",size=n)["data"])
        self.rx.extend(b)
        return b

    def idle(self,n,**signals):
        return self.command("advance",n=n,**signals)["pending"]

    def wave(self,samples,div):
        self.command("wave",data=samples.hex(),div=div)

@contextmanager
def adapter(node,model):
    p=subprocess.Popen([node,str(HERE/"serial.cjs"),str(model)],stdin=subprocess.PIPE,
                       stdout=subprocess.PIPE,text=True,encoding="ascii")
    try:
        yield SerialAdapter(p)
        p.stdin.close()
        check(p.wait(timeout=8)==0,"Node bridge failed")
    finally:
        if p.poll() is None:
            p.kill()
            p.wait()
        p.stdout.close()
        p.stdin.close()

def raw_error(port,frame,status):
    port.write(frame)
    header=frame[:3]+bytes([status,0,0,0,0])
    actual=port.read(10)
    check(actual==header+checksum(header),f"Bad error reply {actual.hex()} for {frame.hex()}")
    port.idle(128)

def expect_status(fn,status):
    try:
        fn()
    except DeviceError as e:
        check(e.status==status,f"Device error {e.status}, expected {status}")
    else:
        raise RuntimeError(f"Host failed to detect device error {status}")

def exercise(port,work):
    d=Reed8(port,timeout=120.0)
    cases=[]
    def confirm(name,ok):
        check(ok,name)
        cases.append({"check":name,"cycle":port.cycle})
    port.idle(64,reset=1,probes=255)
    confirm("quiet boot",port.idle(4096)==0)
    device_id=d.info()
    confirm("device ID",device_id=="REED8/1 12000000 65536")
    confirm("initial idle",d.status()==Status.IDLE)
    expect_status(d.read,5)
    confirm("read while idle rejected",True)

    # Send invalid frames independently of client validation.
    data=bytearray(encode_request("A",count=3))
    data[-1]^=128
    raw_error(port,bytes(data),1)
    for raw,code in [(b"R8?"+bytes(8),2),(b"R8E"+bytes(8),3),
                     (b"R8A"+bytes(4)+bytes([1])+bytes(3),3)]:
        raw_error(port,raw+checksum(raw),code)
    confirm("checksum, unknown opcode, zero edge mask and pre >= N",d.status()==Status.IDLE)

    # Without parser timeout these five bytes would absorb most of the next I frame.
    port.inject(encode_request("A",count=4)[:5])
    confirm("partial frame expires silently",port.idle(1_212_000)==0)
    confirm("valid frame after 101 ms gap",d.info()==device_id)
    port.inject(b"R8A")
    port.inject(b"\x01",stop=0)
    confirm("bad stop discards partial command",port.idle(8000)==0 and d.info()==device_id)
    for period in (100,108):
        port.clocks=period
        confirm(f"host serial {period} clocks per bit",d.info()==device_id)
    port.clocks=104

    d.arm(31,pre=4,edge=True,mask=1,value=0)
    confirm("waiting for edge",d.status()==Status.BUSY)
    expect_status(lambda:d.arm(1),4)
    expect_status(d.read,5)
    confirm("busy protects existing acquisition",d.status()==Status.BUSY)
    d.abort()
    confirm("abort",d.status()==Status.IDLE)
    source=(ROOT/"examples"/"rtc.bin").read_bytes()
    d.arm(len(source),div=24,pre=10,mask=2,value=0,edge=True)
    port.idle(512)
    port.wave(source,24)
    port.idle(64)
    confirm("triggered and done",d.status()==(Status.TRIGGERED|Status.DONE))
    got=d.read()
    (work/"captured.bin").write_bytes(got)
    confirm("1000 UART samples agree with RTC archive",got==source and len(got)==1000)
    confirm("repeat read preserves payload",d.read()==got)
    d.abort()
    port.idle(16,probes=0xA3)
    constant=d.capture(39,div=17,pre=13,poll_interval=0,timeout=120.0)
    confirm("production capture API, unconditional trigger",constant==bytes([0xA3])*39)

    # Insert a long pretrigger to force a pointer wrap from pin IO. Read all
    # channels, across the trigger, after the circular buffer has overwritten.
    port.idle(64,probes=0)
    d.arm(64,pre=32,div=1,mask=128,value=128,edge=True)
    port.idle(131072)
    vector=bytes((i*37+13)&127 | (128 if i>=32 else 0) for i in range(64))
    port.wave(vector,1)
    port.idle(32)
    confirm("after two wraps, edge sample at logical index 32",d.read()==vector)
    port.idle(1024)
    confirm("quiet after final response",port.idle(128)==0)

    # Soft reset retains EBR contents, including dirty RAM. Firmware must reboot.
    port.idle(128,reset=1)
    port.idle(4096)
    d=Reed8(port,timeout=120)
    confirm("button reboot and idle",d.info()==device_id and d.status()==Status.IDLE)
    expect_status(d.read,5)
    port.idle(2048)
    confirm("pre-reset recording discarded",port.idle(1)==0)
    return cases

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--node",default="node")
    p.add_argument("--model",type=Path,default=ROOT/"artifacts"/"reed8.wasm")
    p.add_argument("--work",type=Path,default=ROOT/"build"/"cosim")
    args=p.parse_args()
    work=args.work.resolve()
    work.mkdir(parents=True,exist_ok=True)
    report=work/"summary.json"
    report.unlink(missing_ok=True)
    with adapter(args.node,args.model.resolve()) as port:
        checks=exercise(port,work)
    for name,data in [("pc_to_device.bin",port.tx),("device_to_pc.bin",port.rx)]:
        (work/name).write_bytes(data)
    (work/"pins.jsonl").write_bytes("".join(json.dumps(row,separators=(",",":"))+"\n"
                                              for row in port.log).encode())
    result={"status":"PASS","scope":"Python driver and compiled two-state model via UART pin transitions",
            "node":subprocess.check_output([args.node,"--version"],text=True).strip(),
            "python":sys.version.split()[0],"device_clocks":port.cycle,
            "host_tx_bytes":len(port.tx),"device_tx_bytes":len(port.rx),
            "max_transport_read":port.read_limit,"checks":checks,
            "sha256":{p.name:hashfile(p) for p in (
                args.model,HERE/"serial.cjs",ROOT/"host"/"reed8_protocol.py",
                work/"captured.bin",work/"device_to_pc.bin",work/"pc_to_device.bin",
                work/"pins.jsonl")}}
    report.write_bytes((json.dumps(result,indent=2)+"\n").encode())
    print(f"Passed {len(checks)} checks over {port.cycle} cycles. {len(port.tx)} / {len(port.rx)} wire bytes.")

if __name__=="__main__":
    main()
