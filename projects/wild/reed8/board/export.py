#!/usr/bin/env python3
"""Create a portable evidence bundle from a completed board and browser build."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
MAP_FILES=["reed_top.json","reed_mapped.v","reed_top.asc","routed.json",
           "unpacked.asc","synth.ys","browser/model.cc","browser/model.ys"]
EVIDENCE=["build.json","route.json","route.log","synth.log","browser/model.log","browser/model.json"]
ARTIFACTS=["reed8.bin","firmware.bin","firmware.hex","firmware.elf","firmware.lst","browser/reed8.wasm"]
PUBLIC_PATHS={"reed_top.json","routed.json","route.json","synth.log","route.log","browser/model.log"}
# Yosys Windows builds resolve +/ from the executable's directory. Only the
# prefix of those library source locations is normalized. Net names, placement
# attributes, RAM parameters, primitive netlist and binary files are unaltered.
LIB_PATH=re.compile(rb'(?:[A-Za-z]:[\\/]+|/)(?:[^"\n\r|<>]+?)[\\/]+(?:bin[\\/]+\.\.[\\/]+)?share[\\/]+yosys[\\/]+')

def sha(data):
    return hashlib.sha256(data).hexdigest()

def clean(data):
    return LIB_PATH.sub(b"+/",data)

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work",type=Path,default=ROOT/"build")
    parser.add_argument("--out",type=Path,required=True,help="target directory for artifacts, lab, evidence")
    opts=parser.parse_args()
    work=opts.work.resolve()
    dest=opts.out.resolve()
    if work==dest:
        raise SystemExit("Choose a distinct export directory")
    model=json.loads((work/"browser/model.json").read_bytes())
    board=json.loads((work/"build.json").read_bytes())
    if model["rtl_hashes"]!=board["rtl_hashes"] or model["firmware_hex_sha256"]!=board["firmware_hex_sha256"]:
        raise SystemExit("The board and browser builds differ")
    expected={"reed8.bin":board["bitstream_sha256"],"firmware.hex":board["firmware_hex_sha256"],
              "browser/reed8.wasm":model["model_sha256"],"rtl.js":model["script_sha256"],
              **board["rtl_hashes"]}
    for name,digest in expected.items():
        if sha((work/name).read_bytes())!=digest:
            raise SystemExit("File disagrees with build manifest: "+name)
    with tempfile.TemporaryDirectory(prefix="reed-export-") as scratch:
        folder=Path(scratch)
        for sub in ("artifacts","lab","evidence"):
            (dest/sub).mkdir(parents=True,exist_ok=True)
        changes={}
        for name in MAP_FILES+EVIDENCE+ARTIFACTS+["rtl.js"]:
            original=(work/name).read_bytes()
            text=clean(original) if name in PUBLIC_PATHS else original
            if text!=original:
                changes[name]={"raw_sha256":sha(original),"portable_sha256":sha(text),
                               "source_prefixes_normalized":len(LIB_PATH.findall(original))}
            if name.endswith(".json"):
                json.loads(text)
            if re.search(rb"(?:[A-Za-z]:[\\/]+(?:Users|Documents and Settings)|/home/[^/]+/)",text):
                raise SystemExit("Local path remains in "+name)
            target=folder/name
            target.parent.mkdir(parents=True,exist_ok=True)
            target.write_bytes(text)
            sub="evidence" if name in EVIDENCE else "artifacts" if name in ARTIFACTS else None
            if sub:
                (dest/sub/target.name).write_bytes(text)
        (dest/"lab/rtl.js").write_bytes((folder/"rtl.js").read_bytes())
        with ZipFile(dest/"evidence/mapped.zip","w") as z:
            for name in MAP_FILES:
                info=ZipInfo(name,(1980,1,1,0,0,0))
                info.create_system=3
                info.external_attr=0o100644<<16
                z.writestr(info,(folder/name).read_bytes(),compress_type=ZIP_DEFLATED,compresslevel=6)
        (dest/"evidence/source-paths.json").write_bytes((json.dumps(changes,indent=2,sort_keys=True)+"\n").encode())
        subprocess.run([sys.executable,str(HERE/"placement.py"),"--work",str(folder),
                        "--out",str(dest/"lab/placement.html")],check=True)
        (dest/"evidence/placement.json").write_bytes((folder/"placement.json").read_bytes())
    print("Exported board image, embedded model and matching placement data.")

if __name__=="__main__":
    main()
