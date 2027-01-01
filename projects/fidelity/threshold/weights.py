"""Exact weighted counts for the 7-selector construction. Null weight n/d.
Each ordinary colour has weight 1. The event ignores the null symbol.
"""
from functools import lru_cache
from collections import Counter
from itertools import combinations,combinations_with_replacement
from math import factorial as fact,comb,prod
from fractions import Fraction as F
def check(ok,msg):
    if not ok:raise ArithmeticError(msg)
@lru_cache(maxsize=None)
def partitions(k):
    result=[]
    for a in combinations_with_replacement(range(k+1),7):
        u=k-sum(a)
        if u<0:continue
        mult=fact(7)*fact(k)//(fact(u)*prod(fact(m) for m in Counter(a).values())*prod(map(fact,a)))
        result.append((u,mult,Counter(a),Counter(i+j for i,j in combinations(a,2))))
    check(sum(r[1] for r in result)==8**k,'multiplicity')
    return result
def counts(k,n=0,d=1,scale=1,pars=(45,17,86)):
    w,x,y=[v*scale for v in pars]
    base=(7-k)*d+n
    @lru_cache(None)
    def onto(m,h,r):
        # h available restricted colours, r of them required to occur.
        return sum((-1)**j*comb(r,j)*(base+(h-j)*d)**m for j in range(r+1))
    @lru_cache(None)
    def pair(u,h):
        return sum(comb(u,r)*onto(x,h+r,r)*(base+(k-h-r)*d)**y for r in range(u+1))
    return sum(mult*prod(onto(w,h,h)**m for h,m in selector.items())*
               prod(pair(u,h)**m for h,m in links.items())
               for u,mult,selector,links in partitions(k))
def ratio(delta):
    t=7*delta/(1-delta)
    a,b,c=[counts(k,t.numerator,t.denominator) for k in (5,6,7)]
    return F(a*c,b*b)
if __name__=='__main__':
    for v in ['0','0.000004','0.00001','0.00005','0.0001','0.0002','0.0005','0.001','0.003','0.005','0.01','0.02','0.04','0.05','0.06','0.08','0.1','0.15','0.2','0.25','0.5']:
        print(v,float(ratio(F(v))))

