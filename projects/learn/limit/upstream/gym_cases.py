"""Check the local diffs on four targeted starts in real Gymnasium.
Three seeds are from the companion six-trace experiment. The fourth is
the first nonnegative seed with a reset inside the remaining interval.
"""
import sys,ast,json
from inputs import parse,sources,method
import numpy as np
import gymnasium as gym

def policies(args):
    parts=sources(args)
    del parts["evaluator"]
    for name,src in parts.items():
        scope={"np":np}
        exec(compile(ast.Module([method(src)],[]),name,"exec"),scope)
        yield name,scope["__call__"]
def test(args):
    assert sys.version_info[:2]==(3,12) and gym.__version__=="1.3.0" and np.__version__=="1.26.4"
    first=next(k for k in range(200000) if -.589790<np.random.default_rng(k).uniform(-.6,-.4)<-.589780)
    variants=dict(policies(args))
    records=[]
    env=gym.make("MountainCar-v0")
    try:
        for seed,t,l,h in ((first,103,-.589790,-.589780),(15513,101,-.482275,-.482265),
                           (815,99,-.472050,-.472040),(1077,84,-.415356,-.415346)):
            group={"seed":seed,"T":t}
            records.append(group)
            for name,play in variants.items():
                obs,_=env.reset(seed=seed)
                assert l<float(obs[0])<h and obs[1]==0 and obs.dtype==np.float32,(seed,obs)
                history=[]
                for j in range(200):
                    a=play(None,obs[None,:],j)
                    assert a.dtype==np.int32 and a.shape==(1,)
                    row=[float(y).hex() for y in obs]+[int(a[0])]
                    obs,r,stop,cut,_=env.step(int(a[0]))
                    assert r==-1 and not cut
                    history.append(row)
                    if stop:break
                assert stop and obs[0]>=.5 and obs[1]>=0
                history.append([float(y).hex() for y in obs])
                group[name]=history
                turns=[k for k,v in enumerate(history[:-1]) if v[2]!=(history[k-1][2] if k else 2)]
                print(seed,name,len(history)-1,turns)
                assert j+1==t+int(name=="old" and t!=103)
    finally:env.close()
    args.out.write_text(json.dumps(records,separators=(",",":"))+"\n","ascii")
if __name__=="__main__":test(parse())
