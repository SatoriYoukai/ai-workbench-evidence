"""Audit the five gains, the closest reset to a root and four pairs whose
initial float32 observations coincide. The first gain is duplicated inside
each batch. This is an alignment check after freezing both policies.
"""
import csv,json
from contextlib import closing
import gymnasium
from replay import classes,np,envpool
from inputs import parse,HERE

def rows():
    with (HERE.parent/"records"/"envpool.csv").open(newline="") as f:
        return {int(r["seed"]):r for r in csv.DictReader(f)}
def capture(cls,seeds):
    n=len(seeds)
    play=cls()
    with closing(envpool.make_gymnasium(play.task,num_envs=n,num_threads=4,seed=seeds)) as env:
        obs,info=env.reset()
        ids=info["env_id"]
        assert obs.dtype==np.float32 and np.all(obs[:,1]==0)
        traces=[None]*n
        for row,slot in enumerate(ids):
            # This field exists only in some test builds. Never used by a policy.
            true_start=float(info["position"][row]).hex() if "position" in info else None
            traces[slot]=dict(seed=seeds[slot],alignment_x=true_start,states=[],actions=[])
            traces[slot]["states"].append([float(z).hex() for z in obs[row]])
        for j in range(200):
            actions=play(obs,j)
            for slot,action in zip(ids,actions,strict=True):
                traces[slot]["actions"].append(int(action))
            nxt,r,term,cut,info=env.step(actions,ids)
            ids=info["env_id"]
            assert np.all(r==-1)
            for i,slot in enumerate(ids):
                t=traces[slot]
                t["states"].append([float(z).hex() for z in nxt[i]])
                if term[i] or cut[i]:
                    t["terminated"]=bool(term[i])
                    t["truncated"]=bool(cut[i])
                    t["outcome"]=play._outcome(nxt[i],r[i],term[i])
            live=~(term|cut)
            ids,obs=ids[live],nxt[live]
            if not len(ids):break
        assert not len(ids)
        assert traces[0]==traces[1]
        return traces[1:]
def align(t,oracle):
    ob=np.array([[float.fromhex(z) for z in r] for r in t["states"]])
    oracle.reset(seed=0)
    start=float.fromhex(t["alignment_x"]) if t["alignment_x"] else ob[0,0]
    oracle.unwrapped.state=np.array([start,0.0],dtype=np.float64)
    maxerr=0.
    for j,a in enumerate(t["actions"]):
        z,r,done,cut,_=oracle.step(a)
        assert r==-1 and not cut
        assert done==(j+1==len(t["actions"])),(t["seed"],j,done)
        maxerr=max(maxerr,float(np.max(np.abs(ob[j+1]-z))))
    assert maxerr<1e-5
    t["max_abs_obs_diff"]=maxerr.hex()
    return maxerr

def main(args):
    data=rows()
    changed=[s for s,r in data.items() if r["old_steps"]!=r["four_steps"]]
    assert len(changed)==5
    pairs={}
    for seed,r in data.items():pairs.setdefault(r["observed_x_hex"],[]).append(seed)
    pairs=[v for v in pairs.values() if len(v)>1]
    assert len(pairs)==4
    seeds=[changed[0]]+changed+[20271214]+sum(pairs,[])
    reports={}
    with closing(gymnasium.make("MountainCar-v0")) as oracle:
        for name,cls in classes(args).items():
            runs=capture(cls,seeds)
            maximum=0
            for t in runs:
                s=t["seed"]
                assert t["outcome"]=="summit" and t["terminated"] and not t["truncated"]
                assert len(t["actions"])==int(data[s][name+"_steps"])
                assert t["states"][0][0]==data[s]["observed_x_hex"]
                maximum=max(maximum,align(t,oracle))
            print(name,len(runs),"aligned",sum(t["alignment_x"] is not None for t in runs),
                  "max obs difference",maximum,flush=True)
            by_seed={t["seed"]:t for t in runs}
            for a,b in pairs:
                print("same observed start",a,b,
                      "same public trajectory",by_seed[a]["states"]==by_seed[b]["states"])
            reports[name]=runs
    for a,b,c in zip(*reports.values(),strict=True):
        if a["seed"] in changed:
            tick=next(i for i,(j,k) in enumerate(zip(a["actions"],b["actions"])) if j!=k)
            print("gain",a["seed"],"first different tick",tick,
                  "directions",a["actions"][tick]-1,b["actions"][tick]-1,c["actions"][tick]-1)
    args.out.write_text(json.dumps(reports,separators=(",",":"))+"\n","ascii")
if __name__=="__main__":main(parse())
