"""Pure-integer proof checker for the local exclusion in NOTE.md, Python 3.10+."""
from pathlib import Path
from fractions import Fraction as F
from math import lcm
import csv
import hashlib
import json
import sys

ROOT=Path(__file__).resolve().parent
COHN_SHA="4926bdd91aecf89357d93984fb9394a37f4d4362d3287d427869ab4c1fd7a1c0"
TARGET=F(44381045,10**9)
RADIUS=F(4,100000)
ERROR=F(1,10**12)

def require(ok,msg):
    if not ok:
        raise ValueError(msg)

def unique_object(pairs):
    obj=dict(pairs)
    require(len(obj)==len(pairs),'duplicate JSON key')
    return obj

def dot(a,b):
    return sum(x*y for x,y in zip(a,b))

def certified_positive_definite(a):
    """Symmetric fraction-free elimination. The pivots are leading principal minors."""
    n=len(a)
    old=1
    for k in range(n):
        p=a[k][k]
        require(p>0,'nonpositive leading principal minor')
        for i in range(k+1,n):
            for j in range(k+1,i+1):
                num=p*a[i][j]-a[i][k]*a[j][k]
                val,rem=divmod(num,old)
                require(rem==0,'inexact Bareiss division')
                a[i][j]=val
        old=p
    return old

def rows():
    raw=(ROOT/'cohn-24-52-coordinates.txt').read_bytes()
    require(hashlib.sha256(raw).hexdigest()==COHN_SHA,'unexpected coordinate data')
    x=[[F(z) for z in row] for row in csv.reader(raw.decode('ascii').splitlines())]
    require(len(x)==52 and all(len(row)==24 for row in x),'invalid dimensions')
    m=lcm(*(z.denominator for row in x for z in row))
    X=[[int(z*m) for z in row] for row in x]
    require(all(abs(F(dot(v,v),m*m)-1)<=ERROR for v in X),'input norm error')
    return X,m

def certificate(data):
    X,m=rows()
    n=len(X)
    w=[[0]*n for _ in range(n)]
    lam=data['normal']
    mu=data['diagonal']
    require(len(mu)==len(lam)==n,'wrong diagonal length')
    require(all(type(x) is int and x>=0 for x in lam+mu),'bad diagonal')
    total=0
    c0=0
    for i,j,t in data['weights']:
        require(all(type(v) is int for v in (i,j,t)) and 0<=j<i<n and t>0,'bad edge')
        require(w[i][j]==0,'repeated edge')
        w[i][j]=w[j][i]=t
        total+=t
        c0+=t*dot(X[i],X[j])
    require(total>0,'no weights')
    A=[row[:] for row in w]
    for i in range(n):
        A[i][i]=mu[i]
    determinant=certified_positive_definite(A)
    normal=sum(lam[i]*(m*m-dot(X[i],X[i])) for i in range(n))
    residual=sum(abs(sum(w[i][j]*X[j][k] for j in range(n))-lam[i]*X[i][k])
                 for i in range(n) for k in range(24))
    constant=F(2*c0+normal,2*total*m*m)
    linear=F(residual,total*m)
    quadratic=F(sum(lam)+sum(mu),2*total)
    rho=RADIUS+ERROR
    bound=constant-linear*rho-quadratic*rho*rho
    require(bound>TARGET,'inequality does not exclude target')
    return dict(edges=len(data['weights']),radius=str(RADIUS),target=str(TARGET),
                determinant_positive=determinant>0,constant=str(constant),linear=str(linear),
                quadratic=str(quadratic),lower_bound=str(bound),strict_margin=str(bound-TARGET),
                lower_bound_rounded_down_16dp=str((bound*10**16)//1) + '/10000000000000000',
                minimum_possible_nanoticks= -((-bound*10**9)//1))

if __name__=='__main__':
    path=Path(sys.argv[1]) if len(sys.argv)==2 else ROOT/'stress.json'
    print(json.dumps(certificate(json.loads(path.read_text(encoding='ascii'),object_pairs_hook=unique_object)),indent=2))
