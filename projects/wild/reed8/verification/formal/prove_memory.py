#!/usr/bin/env python3
"""Check each logical byte using a symbolic-word model of the two RAM banks."""
from pathlib import Path
import subprocess
import hashlib
import argparse
import json

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]

def replace(text, old, new):
    if text.count(old)!=1:
        raise ValueError("Inspect changed RTL wrapper at "+old)
    return text.replace(old,new)

def generate(src):
    code=src.read_text(encoding="utf-8")
    props=(HERE/"capture_properties.vh").read_text()+"\n"+(HERE/"watch.vh").read_text()
    ctrl,tail=code.split("endmodule",1)
    declarations="""(* anyconst *) reg [15:0] f_watch;
    wire [15:0] f_contents0;
    wire [15:0] f_contents1;
    """
    ctrl=replace(ctrl,"reed_spram_bank u_bank0 (",declarations+"reed_spram_bank u_bank0 (")
    for bank in ("0","1"):
        anchor="reed_spram_bank u_bank"+bank+" ("
        ctrl=replace(ctrl,anchor,anchor+"\n        .f_word(f_watch[14:1]), .f_contents(f_contents"+bank+"),")
    tail=replace(tail,"module reed_spram_bank (",
                 "module reed_spram_bank (\n    input [13:0] f_word, output [15:0] f_contents,")
    tail=replace(tail,"SB_SPRAM256KA u_spram (",
                 "SB_SPRAM256KA u_spram (\n        .f_word(f_word), .f_contents(f_contents),")
    return ctrl+"\n"+props+"\nendmodule\n"+tail+"\n"+(HERE/"symbolic_ram.v").read_text()

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--work",type=Path,default=ROOT/"build"/"formal-memory")
    work=p.parse_args().work.resolve()
    work.mkdir(parents=True,exist_ok=True)
    result=work/"memory.json"
    result.unlink(missing_ok=True)
    source=ROOT/"rtl/reed_capture.v"
    design=generate(source)
    cases={
        "correct":None,
        "wrong_bank":("assign rd_data = rd_byte_q ? rd_word[15:8] : rd_word[7:0];",
                      "assign rd_data = rd_byte_q ? bank1_dout[15:8] : bank1_dout[7:0];"),
        "bad_wire":(".DATAIN     (DATAIN),",".DATAIN     (DATAIN ^ 16'h0080),")
    }
    lines={}
    for name,defect in cases.items():
        source_text=replace(design,*defect) if defect else design
        script=["read_verilog -formal -sv "+name+".v","prep -top reed_capture -flatten",
                "chformal -lower","opt_clean","check -assert"]
        script.append("sat -seq 8 -falsify -prove-asserts -timeout 20 -show-ports -dump_vcd "+name+".vcd"
                      if defect else "sat -seq 1 -tempinduct -maxsteps 2 -verify -prove-asserts -timeout 65 -show-regs -show-ports")
        (work/(name+".v")).write_text(source_text,encoding="utf-8")
        (work/(name+".ys")).write_text("\n".join(script)+"\n",encoding="ascii")
        proc=subprocess.run(["yosys","-Q","-s",name+".ys"],cwd=work,stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT,timeout=165)
        log=proc.stdout.decode("utf8","replace")
        (work/(name+".log")).write_bytes(proc.stdout)
        expected="model found: FAIL" if defect else "Induction step proven: SUCCESS"
        if proc.returncode or expected not in log or log.count("Import proof for assert:")<40:
            print("\n".join(log.splitlines()[-12:]))
            raise SystemExit("Check unresolved for "+name)
        lines[name]=[s for s in log.splitlines() if expected in s]
    files=[source,HERE/"capture_properties.vh",HERE/"watch.vh",HERE/"symbolic_ram.v"]
    metadata={"result":lines,"properties":40,
              "scope":"Any logical byte after completion, under the synchronous symbolic-word model",
              "sha256":{p.name:hashlib.sha256(p.read_bytes()).hexdigest() for p in files},
              "yosys":subprocess.check_output(["yosys","-V"],text=True).strip()}
    data=json.dumps(metadata,indent=2)+"\n"
    result.write_bytes(data.encode())
    print(data)

if __name__=="__main__":
    main()
