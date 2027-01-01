"""Re-run the two frozen local diffs with the PR evaluator and EnvPool binary.

The PR used Linux x86-64, Python 3.12, EnvPool 1.3.0 and NumPy 2.3.5.
Two preselected panels and the small regression range are kept separate.
"""
import csv, sys, platform, types
from collections import Counter
from importlib.metadata import version
from time import monotonic
from inputs import parse,sources
import numpy as np
import envpool

PANELS={"regression":range(64),"published":range(20000000,20002048),
        "new":range(20270101,20272149)}

def module(name,src):
    m=types.ModuleType(name)
    sys.modules[name]=m
    exec(compile(src,name,"exec"),m.__dict__)
    return m
def classes(args):
    parts=sources(args)
    module("envpool.heuristic",parts.pop("evaluator"))
    return {name:module("local_"+name,src).MountainCar for name,src in parts.items()}

def eval_one(cls,seeds):
    # Use the PR code unchanged for the actual score. Separately log the
    # public initial observations, without passing routing information to
    # the policy. Each entry is the first episode of a new slot.
    x0={}
    class Recorder(cls):
        def _rollout(self,batch,initial,advance,policy):
            obs,info=initial
            assert obs.dtype==np.float32 and np.all(obs[:,1]==0)
            for row,j in zip(obs,info["env_id"],strict=True):
                seed=batch[j]
                assert seed not in x0
                x0[seed]=float(row[0]).hex()
            return super()._rollout(batch,initial,advance,policy)
    begin=monotonic()
    ep=Recorder().evaluate(seeds)
    elapsed=monotonic()-begin
    assert all(r.seed==s and r.score==-r.steps for r,s in zip(ep,seeds,strict=True))
    return x0,ep,elapsed

def main(args):
    print("system",platform.system(),platform.machine(),platform.python_version(),platform.libc_ver())
    print("builds",[(k,version(k)) for k in ["envpool","numpy","gymnasium","dm-env","optree"]])
    assert sys.version_info[:2]==(3,12) and np.__version__=="2.3.5"
    assert version("envpool")=="1.3.0"
    variants=classes(args)
    errors=[]
    with args.out.open("w",newline="",encoding="ascii") as f:
        table=csv.writer(f,lineterminator="\n")
        table.writerow(["panel","seed","observed_x_hex"]+
                       [col for name in variants for col in (name+"_steps",name+"_outcome")])
        for panel,seeds in PANELS.items():
            episodes=[]
            x=None
            for name,cls in variants.items():
                z,ep,t=eval_one(cls,seeds)
                if x is None:x=z
                assert z==x
                episodes.append(ep)
                arr=np.array([r.score for r in ep])
                print(panel,name,len(ep),"unique x0",len(set(z.values())),
                      Counter(r.outcome for r in ep),"return",arr.mean(),arr.std(),
                      "steps",int(-arr.max()),int(-arr.min()),"seconds",round(t,4),flush=True)
            changes=Counter()
            for seed,*ep in zip(seeds,*episodes,strict=True):
                table.writerow([panel,seed,x[seed]]+[col for r in ep for col in (r.steps,r.outcome)])
                delta=tuple(ep[0].steps-r.steps for r in ep[1:])
                changes[delta]+=1
                if any(delta):print("changed",seed,x[seed],*[r.steps for r in ep])
                if any(r.outcome!="summit" for r in ep) or delta not in ((0,0),(1,1)):
                    errors.append((seed,ep))
            print(panel,"saved",changes,flush=True)
    assert not errors,errors[:3]
if __name__=="__main__":main(parse())
