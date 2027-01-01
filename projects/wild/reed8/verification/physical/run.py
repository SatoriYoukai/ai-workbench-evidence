#!/usr/bin/env python3
"""Recover LC and EBR settings from the binary and replay with routed connectivity."""
from collections import Counter, defaultdict
from hashlib import sha256
from pathlib import Path
import argparse
import json
import re
import subprocess
import sys
import zipfile

HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
sys.path.insert(0,str(HERE.parent/"packing"))
from mapping import Image

def digest(b):
    return sha256(b).hexdigest()

def check(ok,msg):
    if not ok:
        raise ValueError(msg)

# In each LC, the bit positions listed here start at column 36 in its first
# row, run for ten columns, then continue with ten columns in its second row.
# Field order follows Project IceStorm icebox.py get_lutff_lut_bits().
LUT_FIELDS=(4,14,15,5,6,16,17,7,3,13,12,2,1,11,10,0)
CONTROL_FIELDS={"CARRY_ENABLE":8,"DFF_ENABLE":9,"SET_NORESET":18,"ASYNC_SR":19}
PIN_SWAP=re.compile(r"X(\d+)/Y(\d+)/(\d+)\.(\d+)\.lutff_(\d+):in_([0-3])\.->\.(\d+)\.(\d+)\.lutff_(\d+):in_([0-3])_lut")

def permutations(top):
    result=defaultdict(dict)
    for net in top["netnames"].values():
        route=net["attributes"]["ROUTING"]
        for match in PIN_SWAP.finditer(route):
            x,y,ax,ay,i,p,bx,by,j,l=map(int,match.groups())
            check((x,y,i)==(ax,ay,j)==(bx,by,i),"cross-site LUT alias")
            remap=result[x,y,i]
            check(l not in remap and all(v[0]!=p for v in remap.values()),"ambiguous LUT pin")
            remap[l]=(p,net["bits"])
    return result

def tiles(img):
    result={}
    for i,line in enumerate(img.lines):
        if line.startswith(".logic_tile "):
            key=tuple(map(int,line.split()[1:]))
            check(key not in result,"duplicate logic tile")
            rows=img.lines[i+1:i+17]
            check(len(rows)==16 and all(re.fullmatch("[01]{54}",r) for r in rows),"logic tile size")
            result[key]=rows
    return result

def expect(params,key,physical,site):
    expected=params[key]
    check(re.fullmatch("[01x]+",expected) and len(physical)==len(expected),site+" "+key+" width")
    check(all(e==p or e=="x" for e,p in zip(expected,physical)),site+" "+key+" differs")
    params[key]=physical
    return expected.count("x")

def lc(tile,index,assignments,site,params,ports,counts):
    row=2*index
    raw=tile[row][36:46]+tile[row+1][36:46]
    for k,i in CONTROL_FIELDS.items():
        expect(params,k,raw[i],site)
    expect(params,"NEG_CLK",tile[0][0],site)
    if index==0 and params["CARRY_ENABLE"]=="1":
        expect(params,"CIN_CONST",str(1-int(tile[1][49])),site)
        expect(params,"CIN_SET",tile[1][50],site)
        counts["bottom_carry_selects"]+=1
    connected={j for j in range(4) if ports[f"I{j}"]}
    check(set(assignments)==connected,site+" incomplete routed pin map")
    mapping={}
    for logical,(physical,bits) in assignments.items():
        check(ports[f"I{logical}"]==bits,site+" wrong net on logical input")
        mapping[logical]=physical
    # Complete the unused entries in ascending order, then check all 16 rows.
    free=set(range(4))
    mapping.update(zip(sorted(free-set(mapping)),sorted(free-set(mapping.values()))))
    if params["CARRY_ENABLE"]=="1":
        # Majority is symmetric in the two data inputs. The router may swap them.
        check({mapping[1],mapping[2]}=={1,2},site+" unexpected carry remap")
        counts["carry_input_swaps"]+=int(mapping[1]==2)
    logical=ports.copy()
    for old,new in mapping.items():
        ports[f"I{new}"]=logical[f"I{old}"]
    original=params["LUT_INIT"][::-1]
    check(re.fullmatch("[01]{16}",original),site+" undefined truth table")
    def read(address):
        return original[sum(((address>>new)&1)<<old for old,new in mapping.items())]
    expected="".join(read(n) for n in range(16))
    physical="".join(raw[pos] for pos in LUT_FIELDS)
    check(physical==expected,site+" LUT_INIT differs after routing")
    counts["lut_bits"]+=16
    counts["connected_lut_inputs"]+=len(assignments)
    counts["truth_tables_changed_by_routing"]+=int(original!=physical)
    counts["registers"]+=int(params["DFF_ENABLE"])
    counts["carry_cells"]+=int(params["CARRY_ENABLE"])
    params["LUT_INIT"]=physical[::-1]

def ram(img,x,y,site,params,counts):
    for i,value in enumerate(img.data[x,y]):
        n=expect(params,f"INIT_{i:X}",format(value,"0256b"),site)
        counts["ebr_bits_checked"]+=256-n
        counts["ebr_unspecified_bits_from_image"]+=n
    read,write=img.modes[x,y]
    expect(params,"READ_MODE",read,site)
    expect(params,"WRITE_MODE",write,site)
    lower=img.positions["ramb_tile",(x,y)]
    upper=img.positions["ramt_tile",(x,y+1)]
    expect(params,"NEG_CLK_W",img.lines[lower][0],site)
    expect(params,"NEG_CLK_R",img.lines[upper][0],site)

def literal(value):
    if value=="SB_LVCMOS":
        return '"SB_LVCMOS"'
    check(re.fullmatch("[01]+",value),"unexpected parameter "+str(value))
    return f"{len(value)}'b{value}"

def reconstruct(img,top):
    logic=tiles(img)
    pins=permutations(top)
    counts=Counter()
    types=Counter()
    sites=set()
    wires=set()
    declarations=[]
    connections=[]
    def wire(bit):
        check(isinstance(bit,int) and bit>=0,"unexpected wire")
        wires.add(bit)
        return f"n{bit}"
    for name,info in top["ports"].items():
        direction=info["direction"]
        bits=info["bits"]
        check(direction in ("input","output") and re.fullmatch("[a-z_]+",name),"unsupported port")
        width=f"[{len(bits)-1}:0] " if len(bits)>1 else ""
        declarations.append(f"{direction} wire {width}{name}")
        for i,b in enumerate(bits):
            port=name+("["+str(i)+"]" if width else "")
            dest,src=(wire(b),port) if direction=="input" else (port,wire(b))
            connections.append(f"assign {dest}={src};")
    for idx,c in enumerate(top["cells"].values()):
        site=c["attributes"]["NEXTPNR_BEL"]
        check(site not in sites,"duplicate location")
        sites.add(site)
        x,y,z=map(int,(re.findall(r"\d+",site)+["0"])[:3])
        kind=c["type"]
        types[kind]+=1
        params=c["parameters"].copy()
        ports=c["connections"].copy()
        if kind=="ICESTORM_LC":
            lc(logic[x,y],z,pins.pop((x,y,z),{}),site,params,ports,counts)
        elif kind=="ICESTORM_RAM":
            ram(img,x,y,site,params,counts)
        elif kind=="ICESTORM_SPRAM":
            kind="SB_SPRAM256KA"
            for group,width in dict(MASKWREN=4,ADDRESS=14,DATAIN=16,DATAOUT=16).items():
                ports[group]=[ports.pop(f"{group}_{j}")[0] for j in range(width)]
        elif kind=="SB_IO":
            check(int(params["PIN_TYPE"],2)<64,"unknown pin mode")
            params["PIN_TYPE"]=params["PIN_TYPE"][-6:]
        else:
            check(kind=="SB_GB","unsupported cell "+kind)
        def signal(bits):
            if len(bits)==1:
                return wire(bits[0])
            return "{"+",".join(wire(b) for b in reversed(bits))+"}"
        entries=[f".{k}({literal(v)})" for k,v in sorted(params.items())]
        setup=" #("+",".join(entries)+")" if entries else ""
        pinspec=",".join(f".{k}({signal(v)})" for k,v in sorted(ports.items()) if v)
        connections.append(f"// {site}\n{kind}{setup} c{idx} ({pinspec});")
    check(not pins,"orphan LUT route")
    check(types["ICESTORM_RAM"]==len(img.modes),"powered EBR mismatch")
    output=["module reed_top("+",".join(declarations)+");",
            "wire "+",".join(f"n{x}" for x in sorted(wires))+";",
            *connections,"endmodule"]
    return ("\n".join(output)+"\n").encode(),dict(counts=counts,sites=types,wires=len(wires))

def controls(img,top,work):
    # Alter a temporary configuration, then force a real pack/unpack cycle.
    site=next(c["attributes"]["NEXTPNR_BEL"] for c in top["cells"].values()
              if c["type"]=="ICESTORM_LC" and c["parameters"]["DFF_ENABLE"]=="1")
    x,y,i=map(int,re.findall(r"\d+",site))
    pos=img.lines.index(f".logic_tile {x} {y}")+1+2*i
    outcomes={}
    for col,key in ((40,"LUT_INIT"),(45,"DFF_ENABLE")):
        lines=img.lines.copy()
        line=lines[pos]
        lines[pos]=line[:col]+str(1-int(line[col]))+line[col+1:]
        src="reject-"+key
        (work/(src+".asc")).write_bytes(("\n".join(lines)+"\n").encode())
        subprocess.run(["icepack",src+".asc",src+".bin"],cwd=work,check=True)
        subprocess.run(["icepack","-u",src+".bin",src+"-check.asc"],cwd=work,check=True)
        bad=Image(work/(src+"-check.asc"))
        try:
            reconstruct(bad,top)
        except ValueError as err:
            check(str(err).startswith(site+" "+key+" differs"),str(err))
            outcomes[key]=str(err)
        else:
            raise ValueError(key+" corruption not detected")
    return outcomes

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--work",required=True,type=Path)
    p.add_argument("--cells",type=Path,help="Yosys iCE40 cells_sim.v, enables functional pin test")
    p.add_argument("--full",action="store_true",help="run the full pin suite instead of the boot test")
    p.add_argument("--bitstream",type=Path,default=ROOT/"artifacts/reed8.bin")
    p.add_argument("--archive",type=Path,default=ROOT/"evidence/mapped.zip")
    a=p.parse_args()
    work=a.work.resolve()
    if a.full and not a.cells:
        p.error("--full requires --cells")
    work.mkdir(parents=True,exist_ok=True)
    with zipfile.ZipFile(a.archive) as f:
        route=f.read("routed.json")
    top=json.loads(route)["modules"]["top"]
    binary=a.bitstream.read_bytes()
    (work/"image.bin").write_bytes(binary)
    subprocess.run(["icepack","-u","image.bin","image.asc"],cwd=work,check=True)
    img=Image(work/"image.asc")
    code,summary=reconstruct(img,top)
    summary.update(scope="LC and EBR settings from unpacked image with companion routed connectivity, no timing delays",
                   bitstream_sha256=digest(binary),routed_sha256=digest(route),
                   generated_verilog_sha256=digest(code),negative_controls=controls(img,top,work))
    net=work/"from_image.v"
    net.write_bytes(code)
    (work/"settings.json").write_bytes((json.dumps(summary,indent=2,sort_keys=True)+"\n").encode())
    print(json.dumps(summary,indent=2),flush=True)
    if a.cells:
        cmd=[sys.executable,HERE.parent/"system/run.py","--work",work/"pins","--mapped",net,
             "--cells",a.cells.resolve(),"--timeout","8400"]
        if not a.full:
            cmd+=["--boot-check"]
        subprocess.run(cmd,check=True)

if __name__=="__main__":
    main()
