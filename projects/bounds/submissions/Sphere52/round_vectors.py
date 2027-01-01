"""Produce a common-norm integer rounding of 52 published real vectors."""
from pathlib import Path
from fractions import Fraction
import os
for name in ('OPENBLAS_NUM_THREADS','MKL_NUM_THREADS','OMP_NUM_THREADS'):
    os.environ[name]='1'
import numpy as np
import json
import csv
import sys

ROOT=Path(__file__).resolve().parent
N=33000000000

def options(t,vals):
    out=np.zeros(1,dtype=np.int64)
    for x in vals:
        additions=np.array([2*x*z+z*z for z in t],dtype=np.int64)
        out=(out[:,None]+additions[None,:]).reshape(-1)
    return out

def ternary(idx,m):
    return [int(idx//(3**i)%3)-1 for i in range(m-1,-1,-1)]

def row(p):
    target=N*N-sum(x*x for x in p)
    base=options((-1,0,1),p[:12])
    order=np.argsort(base,kind='stable')
    left=base[order]
    # Last two coordinates can be tested independently without recomputing these arrays.
    right=options((-1,0,1),p[12:22])
    for radius in range(11):
        for z in range(-radius,radius+1):
            for u in range(-radius,radius+1):
                if max(abs(z),abs(u))!=radius: continue
                desired=target-(2*p[-2]*z+z*z)-(2*p[-1]*u+u*u)-right
                where=np.searchsorted(left,desired)
                where=np.minimum(where,len(left)-1)
                matches=np.nonzero(left[where]==desired)[0]
                if len(matches):
                    j=int(matches[0])
                    i=int(order[where[j]])
                    delta=ternary(i,12)+ternary(j,10)+[z,u]
                    vec=[a+b for a,b in zip(p,delta)]
                    if sum(x*x for x in vec)!=N*N: raise ValueError('norm')
                    return vec
    raise ValueError('no exact correction found')

def orient(v):
    """Apply a fixed common orthogonal change of basis over the rationals."""
    for j in range(6):
        u=[pow(i+17,j+2,10007)-5003 for i in range(24)]
        coeff=2*sum(a*b for a,b in zip(u,v))/sum(a*a for a in u)
        v=[b-coeff*a for a,b in zip(u,v)]
    return v

def build():
    lines=(ROOT/'cohn-24-52-coordinates.txt').read_text('ascii').splitlines()
    rows=[]
    for i,raw in enumerate(csv.reader(lines)):
        p=[round(N*t) for t in orient(list(map(Fraction,raw)))]
        v=row(p)
        rows.append(v)
        print(i,max(abs(x-y) for x,y in zip(p,v)),flush=True)
    gram=[[sum(s*t for s,t in zip(v,u)) for u in rows[:i]] for i,v in enumerate(rows)]
    largest=max(w for line in gram for w in line)
    score=(largest*10**9+N*N-1)//(N*N)
    print('maximum',largest,'/',N*N,'score',score)
    return rows,dict(denominator=N*N,gram_lower=gram)

if __name__=='__main__':
    dest=Path(sys.argv[1]) if len(sys.argv)>1 else ROOT
    v,g=build()
    for name,doc in [('vectors.json',v),('witness.json',g)]:
        (dest/name).write_text(json.dumps(doc,separators=(',',':'))+'\n',encoding='ascii')

