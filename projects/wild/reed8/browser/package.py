#!/usr/bin/env python3
"""Create a single offline HTML file with data, live model, lab and placement viewer."""
from pathlib import Path
from hashlib import sha256
import argparse
import base64
import html
from html.parser import HTMLParser
import json
import re

HERE=Path(__file__).resolve().parent
ROOT=HERE.parent
LAB=ROOT/"lab"

def read(path):
    return path.read_text(encoding="utf-8")
def get(path):
    return json.loads((ROOT/path).read_bytes())
def b64(data):
    return base64.b64encode(data).decode("ascii")
def digest(data):
    return sha256(data).hexdigest()
def js(path):
    code=read(path)
    if re.search(r"</script\s*>",code,re.I):
        raise SystemExit(f"Cannot directly inline {path.name}")
    return code

class RequireInline(HTMLParser):
    def handle_starttag(self,tag,attrs):
        if tag in ("script","img","iframe","link") and set(dict(attrs)) & {"src","href"}:
            raise SystemExit("Unbundled instrument resource: "+tag)

def pages():
    lab=read(LAB/"index.html")
    for f in ("trace_data.js","i2c_decoder.js","rtl.js","app.js"):
        marker='<script src="'+f+'"></script>'
        if lab.count(marker)!=1:
            raise SystemExit("Check instrument page source reference: "+f)
        lab=lab.replace(marker,"<script>"+js(LAB/f)+"</script>")
    RequireInline().feed(lab)
    return {"lab":b64(lab.encode()),"map":b64((LAB/"placement.html").read_bytes())}

def summary():
    names={"build":"evidence/build.json","model":"evidence/model.json",
           "placement":"evidence/placement.json","browser":"evidence/browser.json",
           "protocol":"evidence/cosim/summary.json","sigrok":"evidence/fixtures.json",
           "mapped_boot":"evidence/mapped-boot/summary.json",
           "configured_cells":"evidence/physical-settings.json",
           "packing":"verification/packing/result-25b1104c.json",
           "capture_controller":"evidence/formal.json","symbolic_memory":"evidence/memory.json"}
    for sub in ("system","mapped-full"):
        if (ROOT/"evidence"/sub/"summary.json").is_file():
            names[sub]=f"evidence/{sub}/summary.json"
    result={k:get(v) for k,v in names.items()}
    for case in ("d2","free","late-d2","late-free"):
        result["ols_"+case]=get(f"verification/ols/evidence/rtl/{case}/report.json")
    for n in ["first","second"]:
        r=get(f"verification/blind/{n}/report.json")
        result["blind_"+n]={k:r[k] for k in ("seal","runnerHash","totalPoints","passed")}
    result["isa"]=get("evidence/isa.json")["coverage"]
    return result

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,default=ROOT.parent/"Reed8.html")
    output=p.parse_args().out
    resources={"report":summary(),"pages":pages(),"samples":{}}
    for name,file in {"rtc":"examples/rtc.bin","lcd":"verification/blind/inputs/lcd.bin",
                      "spi":"verification/blind/inputs/spi.bin"}.items():
        resources["samples"][name]=b64((ROOT/file).read_bytes())
    report=resources["report"]
    if report["model"]["script_sha256"]!=digest((LAB/"rtl.js").read_bytes()):
        raise SystemExit("Stale browser model")
    if report["build"]["rtl_hashes"]!=report["model"]["rtl_hashes"]:
        raise SystemExit("Browser and FPGA input RTL do not match")
    slots={"__EMBEDDED__":json.dumps(resources,separators=(",",":"),ensure_ascii=True).replace("<",r"\u003c"),
           "__I2C__":js(LAB/"i2c_decoder.js"),"__CASES__":js(HERE/"signals.js"),
           "__RTL__":js(LAB/"rtl.js"),"__APP__":js(HERE/"reader.js"),
           "__NOTICES__":html.escape(read(HERE/"THIRD_PARTY.txt"))}
    page=read(HERE/"reader.html.in")
    for key,val in slots.items():
        if page.count(key)!=1:
            raise SystemExit("Check template marker "+key)
        page=page.replace(key,val)
    if re.search(r'(?:[A-Za-z]:[\\/]+Users|/home/[^/]+/)',page):
        raise SystemExit("Remove local account paths from the evidence")
    output.parent.mkdir(parents=True,exist_ok=True)
    output.write_bytes(page.encode("utf-8"))
    print(output.name,output.stat().st_size,digest(output.read_bytes()))

if __name__=="__main__":
    main()
