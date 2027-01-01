"""Check a common-denominator Gram certificate and its distance to the source."""
from fractions import Fraction as F
from math import lcm
from pathlib import Path
import csv
import hashlib
import json

ROOT=Path(__file__).resolve().parent
COHN_SHA="4926bdd91aecf89357d93984fb9394a37f4d4362d3287d427869ab4c1fd7a1c0"
N=33000000000
Q=10**9

def require(test,label):
    if not test: raise ValueError(label)

def unique_object(pairs):
    obj=dict(pairs)
    require(len(obj)==len(pairs),'duplicate JSON key')
    return obj

def dot(u,v):
    return sum(a*b for a,b in zip(u,v))

def original():
    b=(ROOT/'cohn-24-52-coordinates.txt').read_bytes()
    require(hashlib.sha256(b).hexdigest()==COHN_SHA,'unexpected CSV')
    rows=[[F(x) for x in row] for row in csv.reader(b.decode('ascii').splitlines())]
    require(len(rows)==52 and all(len(v)==24 for v in rows),'CSV dimensions')
    return rows

def reflected(v):
    for j in range(6):
        u=[pow(i+17,j+2,10007)-5003 for i in range(24)]
        t=2*dot(u,v)/dot(u,u)
        v=[a-t*b for a,b in zip(v,u)]
    return v

def check():
    x=original()
    v=json.loads((ROOT/'vectors.json').read_text(encoding='ascii'),object_pairs_hook=unique_object)
    w=json.loads((ROOT/'witness.json').read_text(encoding='ascii'),object_pairs_hook=unique_object)
    require(type(v) is list and len(v)==52,'row count')
    for u in v:
        require(type(u) is list and len(u)==24 and all(type(z) is int for z in u),'integer vectors')
        require(dot(u,u)==N*N,'unequal length')
    gram=[[dot(u,z) for z in v[:i]] for i,u in enumerate(v)]
    require(type(w) is dict and type(w.get('denominator')) is int,'denominator type')
    require(type(w.get('gram_lower')) is list and all(
        type(row) is list and all(type(z) is int for z in row)
        for row in w['gram_lower']),'Gram entry type')
    require(w==dict(denominator=N*N,gram_lower=gram),'incorrect Gram matrix')
    largest=max(t for a in gram for t in a)
    require(largest<N*N and (largest*Q+N*N-1)//(N*N)==44381046,'wrong score')
    maxpair=max((x0,i,j) for i,u in enumerate(gram) for j,x0 in enumerate(u))
    norm=[dot(u,u) for u in x]
    require(all(abs(t-1)<=F(1,10**12) for t in norm),'input normalization')
    source_max,i,j=max((max(F(),dot(u,t))**2/(norm[i]*norm[j]),i,j)
                       for i,u in enumerate(x) for j,t in enumerate(x[:i]))
    require((F(44381045,Q)**2<source_max<=F(44381046,Q)**2),'source score')
    require(F(largest,N*N)**2>source_max,'comparison with original')
    maxdist=F(0)
    for u,z in zip(x,v):
        ref=reflected(u)
        require(dot(u,u)==dot(ref,ref),'inexact orientation')
        maxdist=max(maxdist,sum((a-F(b,N))**2 for a,b in zip(ref,z)))
    require(maxdist<=F(3,10**10)**2,'large rounding error')
    # Reflections preserve length, so normalization adds at most 10^-12.
    return dict(n=52,d=24,norm=N,score=44381046,max_cosine=str(F(largest,N*N)),
                max_dot=largest,max_pair_zero_based=list(maxpair[1:]),source_score=44381046,
                source_pair_zero_based=[i,j], source_strictly_better_before_tick_rounding=True,
                max_distance_to_rotated_normalized_source_le='0.000000000301')

if __name__=='__main__':
    print(json.dumps(check(),indent=2))
