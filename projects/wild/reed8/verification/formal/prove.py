#!/usr/bin/env python3
"""Prove sampler control and addressing by induction on a symbolic input stream."""
from pathlib import Path
import argparse
import hashlib
import json
import subprocess

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]

def check(ok,message):
    if not ok:
        raise SystemExit(message)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--work",type=Path,default=ROOT/"build"/"formal")
    args=p.parse_args()
    work=args.work.resolve()
    work.mkdir(parents=True,exist_ok=True)
    report=work/"formal.json"
    report.unlink(missing_ok=True)
    source=ROOT/"rtl/reed_capture.v"
    code=source.read_text(encoding="utf-8")
    controller,tail=code.split("endmodule",1)
    check("module reed_spram_bank" in tail,"Inspect the new memory wrapper")
    prop=(HERE/"capture_properties.vh").read_text(encoding="utf-8")
    # Only the memory boundary is abstracted. Each memory can return any word.
    header=tail.split("module reed_spram_bank",1)[1].split(");",1)[0]
    boundary="module reed_spram_bank"+header+");\n"
    boundary+="(* anyseq *) wire [15:0] unmodeled;\nassign DATAOUT = unmodeled;\nendmodule\n"
    formal=controller+"\n"+prop+"\nendmodule\n"+boundary
    script=[
        "read_verilog -formal -sv formal.v",
        "prep -top reed_capture -flatten",
        "chformal -lower",
        "opt_clean",
        "check -assert",
        "sat -seq 1 -tempinduct -maxsteps 3 -verify -prove-asserts -timeout 35 -show-ports -show-regs",
    ]
    (work/"proof.ys").write_text("\n".join(script)+"\n",encoding="ascii")
    (work/"formal.v").write_text(formal,encoding="utf-8")
    r=subprocess.run(["yosys","-Q","-s","proof.ys"],cwd=work,stdout=subprocess.PIPE,
                     stderr=subprocess.STDOUT,timeout=130)
    (work/"proof.log").write_bytes(r.stdout)
    log=r.stdout.decode("utf-8","replace")
    if r.returncode or "Induction step proven: SUCCESS" not in log:
        print("\n".join(log.splitlines()[-24:]))
        raise SystemExit("Induction not established")
    check(log.count("Import proof for assert:") >= prop.count("assert("),
          "Not all properties appeared in the SAT transcript")
    # A vacuous or disconnected proof would fail to reject these perturbed circuits.
    # They live only in the private work directory, never in the source tree.
    controls={
        "premature_trigger":("if (pre_rem != 16'd0)", "if (pre_rem > 16'd1)"),
        "wrong_increment":("wr_ptr + 16'd1","wr_ptr + 16'd2"),
        "reversed_lanes":("4'b1100 : 4'b0011","4'b0011 : 4'b1100"),
        "off_by_one_origin":("wr_ptr - cfg_pre;","wr_ptr - cfg_pre + 16'd1;"),
        "early_done":("post_is_zero) begin","post_is_one) begin"),
    }
    failures=[]
    for name,(old,new) in controls.items():
        check(controller.count(old)==1, "Review mutation site "+name)
        mutant=controller.replace(old,new)+formal[len(controller):]
        (work/(name+".v")).write_text(mutant,encoding="utf-8")
        commands=[f"read_verilog -formal -sv {name}.v",*script[1:-1],
                  f"sat -seq 8 -falsify -prove-asserts -timeout 12 -show-ports -dump_vcd {name}.vcd"]
        (work/(name+".ys")).write_text("\n".join(commands)+"\n",encoding="ascii")
        test=subprocess.run(["yosys","-Q","-s",name+".ys"],cwd=work,stdout=subprocess.PIPE,
                            stderr=subprocess.STDOUT,timeout=30)
        (work/(name+".log")).write_bytes(test.stdout)
        check(test.returncode==0 and b"model found: FAIL" in test.stdout and
              (work/(name+".vcd")).is_file(), "No negative witness for "+name)
        failures.append(name)
    result={
        "proof":"inductive","scope":"trigger control, acquisition counts, ring addresses, write strobes, read selection",
        "omissions":["memory contents","analog behavior","eventual trigger","physical timing"],
        "checks":prop.count("assert("),"assumptions":0,
        "rejected_control_mutations":failures,
        "source_sha256":hashlib.sha256(source.read_bytes()).hexdigest(),
        "properties_sha256":hashlib.sha256((HERE/"capture_properties.vh").read_bytes()).hexdigest(),
        "yosys":subprocess.check_output(["yosys","-V"],text=True).strip(),
        "proof_lines":[line for line in log.splitlines() if "proven" in line],
    }
    text=json.dumps(result,indent=2)+"\n"
    report.write_bytes(text.encode())
    print(text)

if __name__=="__main__":
    main()
