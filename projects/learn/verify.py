"""Regenerate the interval certificates, or check the recorded panels offline.

Run from any folder. No downloads. Python 3.10+, standard library and a
C11 compiler with signed __int128 support. Use --data-only to skip C and
the longer proofs. Use --independent for additional checkers.
"""
import argparse,csv,json,os,subprocess,sys,tempfile
from collections import Counter
from pathlib import Path
from statistics import mean,pstdev

ROOT=Path(__file__).resolve().parent
LIMIT=ROOT/"limit"
DATA=LIMIT/"records"
SHARED=ROOT/"cover"/"study"

def call(cmd):
    r=subprocess.run(cmd,cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                     text=True,encoding="utf-8",errors="replace")
    if r.returncode:
        print(r.stdout)
        raise RuntimeError(f"exit {r.returncode} from {cmd}")
    return r.stdout

def py(src,*args):
    return call([sys.executable,"-BS","-X","utf8",src,*args])

def recorded():
    print(py(LIMIT/"upstream"/"scorecheck.py"),end="")
    with (DATA/"envpool.csv").open(newline="") as f:rows=list(csv.DictReader(f))
    by_seed={int(row["seed"]):row for row in rows}
    assert len(rows)==len(by_seed)==4160
    keys=["old","four","alternate"]
    for panel,saved in [("regression",0),("published",3),("new",2)]:
        part=[r for r in rows if r["panel"]==panel]
        ret=[[-int(r[k+"_steps"]) for r in part] for k in keys]
        assert ret[1]==ret[2]
        changes=Counter(b-a for a,b in zip(ret[0],ret[1],strict=True))
        assert changes==Counter({0:len(part)-saved,1:saved})
        print(panel,"seeds",len(part),"steps saved",dict(changes))
        for k,v in zip(keys,ret,strict=True):
            print(" ",k,"mean return",mean(v),"SD",round(pstdev(v),10))
    trace=json.loads((DATA/"envpool-traces.json").read_bytes())
    assert set(trace)==set(keys)
    seen=set()
    for a,b,c in zip(*(trace[k] for k in keys),strict=True):
        seed=a["seed"]
        assert seed not in seen
        seen.add(seed)
        row=by_seed[seed]
        for k,t in zip(keys,(a,b,c),strict=True):
            assert t["seed"]==seed and t["states"][0][0]==row["observed_x_hex"]
            assert len(t["states"])-1==len(t["actions"])==int(row[k+"_steps"])
            assert set(t["actions"])=={0,2}
            assert t["terminated"] and not t["truncated"] and t["outcome"]=="summit"
            assert float.fromhex(t["max_abs_obs_diff"])<1e-5
        if len(a["actions"])!=len(b["actions"]):
            tick=next(i for i,(u,v) in enumerate(zip(a["actions"],b["actions"])) if u!=v)
            print(" first change",seed,tick,a["actions"][tick],"->",b["actions"][tick])
            assert a["states"][:tick+1]==b["states"][:tick+1]
    assert len(seen)==14
    assert all(s in seen for s,r in by_seed.items() if r["old_steps"]!=r["four_steps"])
    gym=json.loads((DATA/"gym_cases.json").read_bytes())
    for t,w in zip(gym,[103,101,99,84],strict=True):
        assert t["T"]==w and len(t["old"])==w+1+(w!=103)
        assert len(t["four"])==len(t["alternate"])==w+1
    print("Recorded EnvPool tables and trace summaries agree.",flush=True)

def full(args,tmp):
    for name,inp,out in (("extreme","bands","verified"),("necessary","cases","necessary")):
        binary=(name+".exe") if os.name=="nt" else name
        if args.bins:
            exe=args.bins.resolve()/binary
        else:
            exe=tmp/binary
            call([*args.cc,"-std=c11","-O2","-UNDEBUG",LIMIT/"src"/(name+".c"),"-o",exe])
        actual=call([exe,DATA/(inp+".txt")])
        assert actual.splitlines()==(DATA/(out+".csv")).read_text("ascii").splitlines(),name
        print(name,"reproduced",len(actual.splitlines()),"rows",flush=True)

    def regenerate(job,expected=None,*extra):
        if expected is None:expected=DATA/(job+".json")
        src=(SHARED if job=="envpool_guard" else LIMIT/"src")/(job+".py")
        dest=tmp/expected.name
        py(src,dest,*extra)
        assert json.loads(dest.read_bytes())==json.loads(expected.read_bytes()),expected
        print("matched",expected.name,flush=True)

    regenerate("critical",DATA/"roots.json")
    for job in ("optimal","observation","robust"):regenerate(job)
    regenerate("envpool_guard",DATA/"nominal_envpool.json","29","--nominal")
    regenerate("envpool_guard",SHARED/"tight_envpool.json","20")
    for job in ("comparison","exact_loss","switches","edited","conditions","paired"):
        regenerate(job)
    regenerate("edited",DATA/"edited_alt.json","--alt")
    if args.independent:
        for task in ("sharp_upper","observation_cold","gap_check","gap_windows","four_check",
                     "four_check --alternate","support_cold","paired_cold","adjoint --bands"):
            name,*rest=task.split()
            py(LIMIT/"review"/(name+".py"),*rest)
            print("independent check",task,"passed",flush=True)

def main():
    if not __debug__:raise RuntimeError("assertions required")
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--bins",type=Path,help="directory with precompiled extreme and necessary")
    ap.add_argument("--cc",nargs="+",default=["cc"],help="compiler command, e.g. --cc zig cc")
    mode=ap.add_mutually_exclusive_group()
    mode.add_argument("--data-only",action="store_true")
    mode.add_argument("--independent",action="store_true")
    args=ap.parse_args()
    recorded()
    if not args.data_only:
        with tempfile.TemporaryDirectory() as tmp:full(args,Path(tmp))
        print("All requested certificate checks passed.")
if __name__=="__main__":main()
