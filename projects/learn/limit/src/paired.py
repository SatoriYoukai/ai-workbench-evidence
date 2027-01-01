"""Coupled comparison of the original guard and both four-edit variants.
The two players see the same physical transitions for equal action histories.
The independent-error mean bounds do not require this coupling.
"""
from fractions import Fraction as R
import json,sys
from pathlib import Path
from edited import Q,Q2,choices,S,F,cover,check_trig,init,advance,xb,velocity_min
from envpool_guard import choices as old,GOAL
from switches import BANDS,OBS,U

def bound(l,h,choose):
    pending=[init(l,h)]
    first=105
    for j in range(104):
        new=[]
        for z in pending:
            for u in choose(z,j):
                y=advance(z,u)
                if y is None:return
                a,b=xb(y)
                if b>=GOAL:first=min(first,j+1)
                if a<GOAL or velocity_min(y)<0:new.append(y)
        if not new:return [first,j+1]
        if len(new)>16:return
        pending=new

def same_prefix(l,h,players):
    z=init(l,h)
    for j in range(104):
        actions={u for play in players for u in play(z,j)}
        if len(actions)!=1:return False
        z=advance(z,actions.pop())
        if z is None:return False
        if xb(z)[0]>=GOAL and velocity_min(z)>=0:return True
    return False

def check(l,h):
    if h-l>2*F:return
    players=[old,choices,lambda z,j:choices(z,j,Q2)]
    a,b,c=[bound(l,h,play) for play in players]
    if not a or not b or not c:return
    if any(lo<hi for lo,hi in [a,b,c]) and h-l>S//10**6:return
    assert all(83<=lo<=hi<=104 and hi-lo<=1 for lo,hi in [a,b,c])
    # Old/each edit never reverse. The two edits always tie.
    eq=b[0]==b[1]==c[0]==c[1]
    if not eq and not same_prefix(l,h,players[1:]):return
    mode='tied' if eq else 'edits_identical'
    if a[0]<max(b[1],c[1]):
        if not same_prefix(l,h,players):return
        mode='all_identical'
    return [a,b,c,mode]

def run():
    check_trig()
    rows=cover(-600*F,-400*F,check)
    print('boxes',len(rows))
    bounds=[]
    for i in range(3):
        mean=[sum(R(h-l,200*F)*p[i][j] for l,h,p in rows) for j in (0,1)]
        print('mean',i,mean,list(map(float,mean)))
        bounds.append(mean)
    for mode in ('tied','edits_identical','all_identical'):
        inside=[(l,h) for l,h,p in rows if p[3]==mode]
        w=sum(R(h-l,200*F) for l,h in inside)
        print(mode,len(inside),w,float(w))
    assert all(max(p[0][1]-p[j][0] for j in (1,2))<=1 or p[3]=='all_identical' for _,_,p in rows)
    for j in (1,2):
        gain=[sum(R(h-l,200*F)*max(0,p[0][k]-p[j][1-k])
                  for l,h,p in rows if p[3]!='all_identical') for k in (0,1)]
        print('coupled',j,gain,list(map(float,gain)))
        sep=[bounds[0][k]-bounds[j][1-k] for k in (0,1)]
        print('independent',j,sep,list(map(float,sep)))
    return rows
if __name__=='__main__':
    if not __debug__:raise RuntimeError('assertions required')
    rows=run()
    if len(sys.argv)>1:Path(sys.argv[1]).write_text(json.dumps(rows,indent=1)+'\n','utf8')
