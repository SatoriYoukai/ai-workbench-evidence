import sys,itertools
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parent))
from measure import *
def fit_fixed(rows,orig,free):
    lo=np.zeros(3);hi=np.zeros(3)
    active={}
    X=[];Y=[]
    for x,v,sgn,T,t in rows:
        X.append([sgn*(v*100)**j for j in free]+[1.])
        Y.append(sgn*(x-sum(z*(v**j) for j,z in enumerate(orig) if j not in free)))
    res=linprog([0.]*len(free)+[-1.],A_ub=X,b_ub=Y,bounds=[(None,None)]*(len(free)+1),method='highs',options={'threads':1})
    co=orig.copy()
    for j,z in zip(free,res.x):co[j]=float(z*100**j)
    print('free',free, 'margin',res.x[-1],'poly',co,'active',[rows[i] for i in np.flatnonzero(res.ineqlin.marginals<0)])
    return co
if __name__=='__main__':
    rows=observations()
    for k in range(2):
        for n in (1,2):
            for free in itertools.combinations(range(3),n):fit_fixed(rows[k],f0[k],free)
