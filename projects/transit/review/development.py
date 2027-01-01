"""Report the early development split without implying a deployable policy."""
from collections import defaultdict,Counter
import gzip,csv,json,sys
data=defaultdict(Counter)
with gzip.open(sys.argv[1],"rt",encoding="utf-8",newline="") as f:
    for r in csv.DictReader(f):
        if r["split"] not in ("train","validate") or int(r["service_date"])>20261014:
            raise ValueError("This check only uses the development period")
        v=data[r["split"]];v["n"]+=1
        a=int(r["cost_o"]);b=int(r["cost_g"])
        v["fixed"]+=a;v["oracle"]+=min(a,b)
summary={}
for k,v in data.items():
    summary[k]={"n":v["n"],"fixed_s":v["fixed"]/v["n"],"hindsight_s":v["oracle"]/v["n"],
                "max_gain_s":(v["fixed"]-v["oracle"])/v["n"]}
print(json.dumps(summary,indent=2))

