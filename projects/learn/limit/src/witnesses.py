"""Three physical Gymnasium replays, selected using initial position alone.
Requires Python 3.12, NumPy 1.26.4, Gymnasium 1.3.0.
The EnvPool guard is evaluated on a NumPy float32 batch of one.
No EnvPool simulator, reset generator or binary is used.
"""
import hashlib, json, pathlib, sys
import numpy as np
import gymnasium as gym
from switches import BANDS

def guard(obs):
    x,v=obs.reshape(1,2).T
    turn=-.474+v*(6.49-133*v)
    swing=-.849+v*(8.22+178*v)
    assert x.dtype==v.dtype==turn.dtype==swing.dtype==np.float32
    left=np.where(v<0,x>swing,(x<0)&(v<.022)&(x>=turn))
    return 0 if bool(left[0]) else 2

def choose():
    found={}
    for seed in range(100000):
        x0=float(np.random.default_rng(seed).uniform(-.6,-.4))
        for i,(a,b,_,_,_) in enumerate(BANDS):
            if (3*a+b)/4<=1e6*x0<=(a+3*b)/4:
                found.setdefault(i,(seed,x0))
        if len(found)==len(BANDS):return found
    raise AssertionError('No witness in range')

def run(env,seed,start,window,mode):
    a,b,p,q,t=window
    obs,_=env.reset(seed=seed)
    assert float(env.unwrapped.state[0])==start and env.unwrapped.state[1]==0
    assert a<=float(obs[0])*1e6<=b
    trace=[]
    for j in range(200):
        old=obs
        action=guard(old) if mode=='guard' else (0 if p<=j<q else 2)
        obs,reward,hit,truncated,_=env.step(action)
        assert reward==-1 and not truncated
        x,v=map(float,env.unwrapped.state)
        trace.append([j,float(old[0]).hex(),float(old[1]).hex(),action,x.hex(),v.hex(),bool(hit)])
        if hit:break
    assert hit and len(trace)==t+(mode=='guard')
    turns=[j for j,row in enumerate(trace) if row[3]!=(trace[j-1][3] if j else 2)]
    print(seed,start,mode,len(trace),turns)
    return trace

def main():
    assert __debug__ and sys.version_info[:2]==(3,12)
    assert gym.__version__=='1.3.0' and np.__version__=='1.26.4'
    env=gym.make('MountainCar-v0')
    results=[]
    try:
        for i,(seed,start) in sorted(choose().items()):
            record=dict(seed=seed,start_hex=start.hex(),band=BANDS[i])
            for mode in ['guard','clock']:
                record[mode]=run(env,seed,start,BANDS[i],mode)
            results.append(record)
    finally:env.close()
    raw=(json.dumps(results,ensure_ascii=True,separators=(',',':'))+'\n').encode('ascii')
    print('sha256',hashlib.sha256(raw).hexdigest())
    if len(sys.argv)>1:
        output=pathlib.Path(sys.argv[1])
        if output.exists():assert output.read_bytes()==raw
        else:
            with output.open('xb') as f:f.write(raw)
if __name__=='__main__':
    if not __debug__:raise RuntimeError('Enable assertions')
    main()
