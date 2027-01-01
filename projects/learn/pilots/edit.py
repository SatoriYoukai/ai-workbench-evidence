"""Find feasible exact-knot pressure rules. Exploratory only."""
from math import cos
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'limit'/'src'))
from critical import DECISIONS
import numpy as np
from scipy.optimize import linprog
def observations():
    rows=[[],[]]
    for i,(a,b,m) in enumerate(DECISIONS):
        T=103-i
        x=-m/1e12;v=0.
        for t in range(T):
            left=a<=t<b
            if v<0 or x<0 and v<.022:
                rows[int(v<0)].append((x,v,1 if left else -1,T,t))
            else:assert not left,(T,t,x,v)
            v+=(-.001 if left else .001)-.0025*cos(3*x);x+=v
    return rows
def fit(rows,d=2):
    X=np.array([[sgn*(v*100)**j for j in range(d+1)]+[1.] for x,v,sgn,T,t in rows])
    Y=np.array([sgn*x for x,v,sgn,T,t in rows])
    res=linprog([0.]*(d+1)+[-1.],A_ub=X,b_ub=Y,bounds=[(None,None)]*(d+2),method='highs',options={'threads':1})
    if not res.success:print(res);return
    print('margin',res.x[-1],'poly',[float(z*(100**j)) for j,z in enumerate(res.x[:-1])])
    for i in np.flatnonzero(res.ineqlin.marginals<0):
        print(rows[i],float(res.ineqlin.marginals[i]))
    return res.x
if __name__=='__main__':
    for k,rows in enumerate(observations()):
        for d in range(1,4):print(k,d);fit(rows,d)
