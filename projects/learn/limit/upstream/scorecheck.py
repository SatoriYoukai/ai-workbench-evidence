"""Compare every reset in the binary replay with the real-model predictions.
Only the float32 initial observation is used. All calculations of thresholds
are rational. No threshold, seed or result is inferred from a rounded score.
"""
from fractions import Fraction as R
from collections import Counter
from pathlib import Path
import json,csv,sys
SRC=Path(__file__).resolve().parent.parent/"records"
S=10**18
def run(data):
    roots=json.loads((SRC/"roots.json").read_text())
    holes=json.loads((SRC/"exact_loss.json").read_text())
    assert len(roots)==21 and len(holes)==3
    obs=Counter()
    ambiguous=[]
    wrong=[]
    # A whole binary32 spacing over [-0.6,-0.4], rounded out.
    width=S//2**24+1
    starts=[]
    with data.open(newline="") as f:
        for r in csv.DictReader(f):
            x=R(float.fromhex(r["observed_x_hex"]))*S
            s=int(r["seed"])
            assert -600*S//1000<=x-width<=x+width<=-400*S//1000
            obs[x]+=1
            starts.append((r["panel"],s))
            for name in ("old","four","alternate"):
                assert r[name+"_outcome"]=="summit"
            a=83+sum(x+width<L for _,_,_,L,H,*_ in roots)
            b=83+sum(x-width<H for _,_,_,L,H,*_ in roots)
            low=any(l[1]<=x-width and x+width<h[0] for _,l,h,*_ in holes)
            high=any(l[0]<=x+width and x-width<h[1] for _,l,h,*_ in holes)
            if a!=b or low!=high:ambiguous.append((s,a,b,low,high))
            steps=[int(r[n+"_steps"]) for n in ("old","four","alternate")]
            if steps not in [[k+int(u),k,k] for k in range(a,b+1) for u in {low,high}]:
                wrong.append((s,a,b,low,high,steps))
    assert starts==[(k,i) for k,a,b in (("regression",0,64),("published",20000000,20002048),
                      ("new",20270101,20272149)) for i in range(a,b)]
    print("seeds",len(starts),"observations",len(obs))
    print("ambiguous",ambiguous)
    print("contradictions",wrong)
    assert not wrong and not ambiguous
if __name__=="__main__":
    if not __debug__:raise RuntimeError("assertions required")
    run(Path(sys.argv[1]) if len(sys.argv)>1 else SRC/"envpool.csv")
