"""Integer certificate of proximity to the rational #216 Gram witness."""
from fractions import Fraction as F
from pathlib import Path
from math import lcm
import csv
import hashlib
import json
import sys
HERE=Path(__file__).resolve().parent
ROOT=HERE.parents[1]
PUBLISHED='67cc223b302ff0ceb1cf7b11f2dc8d81cff1a3072cd7b55ee475b04646377662'
REFERENCE='4926bdd91aecf89357d93984fb9394a37f4d4362d3287d427869ab4c1fd7a1c0'
def check(test,label):
    if not test:
        raise ValueError(label)
def digest(path, expected):
    raw=path.read_bytes()
    check(hashlib.sha256(raw).hexdigest()==expected, 'source hash mismatch')
    return raw.decode('ascii')
def dot(x,y):
    return sum(i*j for i,j in zip(x,y))
def verify():
    base=ROOT/'submissions/Sphere52/cohn-24-52-coordinates.txt'
    mat=ROOT/'data/repo/papers/spherical-code-angle-d24-n52/submissions/queelius_44381134.json'
    if len(sys.argv)==3: base,mat=map(Path,sys.argv[1:])
    elif len(sys.argv)>1: raise SystemExit('optional arguments: PATH_TO_COHN_COORDS PATH_TO_PR216_GRAM')
    raw=digest(base,REFERENCE)
    x=[[F(t) for t in row] for row in csv.reader(raw.splitlines())]
    check(len(x)==52 and all(len(v)==24 for v in x),'source dimensions')
    check(max(abs(dot(v,v)-1) for v in x)<=F(1,10**12),'nonunit source')
    q=json.loads(digest(mat,PUBLISHED))
    c=json.loads((HERE/'alignment.json').read_text(encoding='ascii'))
    p=c['order']
    z=c['matrix']
    den=c['denominator']
    check(type(den) is int and den>0,'invalid scale')
    check(all(type(i) is int for i in p) and sorted(p)==list(range(52)),'order')
    check(len(z)==52 and all(len(row)==24 and all(type(v) is int for v in row) for row in z),'alignment matrix')
    d=q['denominator']
    g=[[q['gram_lower'][max(i,j)][min(i,j)] if i!=j else d for j in p] for i in p]
    cols=list(zip(*z))
    y=[[dot(r,v) for v in cols] for r in g]
    e=sum((dot(u,v)-d*den*den*int(i==j))**2
          for i,u in enumerate(cols) for j,v in enumerate(zip(*y)))
    check(e*10**24<=(d*den**2)**2,'polar approximation')
    errors=[sum((F(a,d*den)-b)**2 for a,b in zip(u,v)) for u,v in zip(y,x)]
    check(max(errors)<=F(1155,10**10)**2,'row discrepancy')
    check(F(1155,10**10)+2*F(1,10**12)<F(116,10**9),'rounding')
    Q=F(443,10**4)
    contacts=0
    delta=F()
    for i in range(52):
        for j in range(i):
            a=dot(x[i],x[j])
            b=F(g[i][j],d)
            check(a*a!=Q*Q*dot(x[i],x[i])*dot(x[j],x[j]),'threshold equality')
            hit=a>0 and a*a>Q*Q*dot(x[i],x[i])*dot(x[j],x[j])
            check(hit==(b>Q),'contacts disagree')
            contacts+=int(hit)
            delta=max(delta,abs(a-b))
    check(contacts==1060,'contact count')
    check(delta+3*F(1,10**12)<F(103,10**9),'inner-product error')
    # This is the radius transferred by Theorem 1 in R^24, conditional on
    # that theorem. This script establishes only the alignment distance.
    radius='0.000249884'
    check(F(radius)+F(116,10**9)==F(1,4000),'transferred radius')
    return {'pairs':1326,'matched_contacts':contacts,'threshold':'0.0443',
            'normalized_Gram_error_lt':'0.000000103',
            'point_displacement_after_alignment_lt':'0.000000116',
            'radius_about_PR216_by_theorem_1_in_R24':radius}
if __name__=='__main__':
    print(json.dumps(verify(),indent=2))
