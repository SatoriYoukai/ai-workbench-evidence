"""Combine the nominal all-controller lower bound and EnvPool policy enclosures."""
import json
from fractions import Fraction as R
from pathlib import Path
import sys
from critical import S,F,coarse,DECISIONS
from optimal import PLANS
from switches import BANDS
ROOT=Path(__file__).resolve().parents[1]/'records'
def load(name):
    return json.loads((ROOT/(name+'.json')).read_text(encoding='utf8'))

def weighted(rows,k):
    return sum(R((b-a)*t[k],200*F) for a,b,t in rows)

def profile(rows,roots):
    assert rows[0][0]==-600*F and rows[-1][1]==-400*F
    assert all(a[1]==b[0] for a,b in zip(rows,rows[1:]))
    assert all(l<h and 83<=s<=t<=104 for l,h,(s,t) in rows)
    assert len(roots)==21 and all(r[0]==103-i for i,r in enumerate(roots))
    assert all(r[4]<s[3] for r,s in zip(roots,roots[1:]))
    lo,hi=[83+sum(R(row[j]+600*F,200*F) for row in roots) for j in (3,4)]
    a,b=[weighted(rows,k) for k in (0,1)]
    gainlo,gainhi=a-hi,b-lo
    print('optimal',lo,hi,float(lo),float(hi))
    print('policy',a,b,float(a),float(b))
    print('time difference',gainlo,gainhi,float(gainlo),float(gainhi))
    print('optimal percentage',float((1-gainhi)*100),float((1-gainlo)*100))
    left=[-600*F]+[r[3] for r in roots]+[-400*F]
    right=[-600*F]+[r[4] for r in roots]+[-400*F]
    bins=[]
    for i in range(22):
        t=104-i
        for l,h,(a,b) in rows:
            if l>right[i+1] or h<left[i]:continue
            # A box touching only the right fringe of the outer plateau
            # may have b<t. The true plateau cannot extend into that box.
            assert b<=t+1,(l,h,t,a,b)
            if b>t:
                bins.append([max(l,left[i]),min(h,right[i+1])])
    merged=[]
    for l,h in sorted(bins):
        if merged and merged[-1][1]>=l:merged[-1][1]=max(merged[-1][1],h)
        else:merged.append([l,h])
    print("outer components of possible losses",len(merged))
    for l,h in merged:
        print(float(R(l,S)),float(R(h,S)),float(R(h-l,S)))
        assert not any(l<=g*F//5<=h for g in range(-3000,-1999,2))
    return merged

if __name__=='__main__':
    if not __debug__:raise RuntimeError("assertions required")
    z=profile(load('nominal_envpool'),load('roots'))
    if len(sys.argv)>1:Path(sys.argv[1]).write_text(json.dumps(z,indent=1)+'\n','utf8')
