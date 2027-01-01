"""Cross-check all embedded decisions against the exported research tables using Node."""
from __future__ import annotations
from pathlib import Path
import gzip,csv,subprocess,sys,itertools,json
ROOT=Path(__file__).resolve().parents[1]


def check(viewer,tables):
    scenarios=("interval","recorded","hidden","door","slow","shortest","platform")
    cols=[f"{route}_{sc}_{end}" for sc in scenarios for route in ("park","dt") for end in ("lo","hi")]
    cmd=["node",str(ROOT/"src"/"check_viewer.js"),str(viewer)]
    n=0
    with subprocess.Popen(cmd,stdout=subprocess.PIPE,text=True,encoding="utf-8") as node:
        try:
            with gzip.open(tables/"transfer_bounds.csv.gz","rt",encoding="utf-8",newline="") as f:
                for r,line in itertools.zip_longest(csv.DictReader(f),node.stdout):
                    if not r or not line:raise ValueError("Different row counts")
                    actual=line.rstrip("\n\r").split("\t")
                    expected=[r["service_date"],r["clock"],r["feeder_line"][-1],r["feeder_trip"]]+[r[c] for c in cols]
                    if actual!=expected:raise AssertionError((n,expected,actual))
                    n+=1
        except BaseException:
            node.terminate();raise
        if node.wait():raise RuntimeError("Node solver error")
    result={"events":n,"scenarios":list(scenarios),"endpoint_values_checked":n*len(cols),"mismatches":0}
    print(json.dumps(result))
    return result

if __name__=="__main__":
    check(ROOT/"Park-Street.html",ROOT/"data"/"interval")

