"""Newton refinement for the invariant Gram. Only the separate exact checker proves existence."""
from pathlib import Path
from itertools import combinations, combinations_with_replacement
from fractions import Fraction as F
import json,csv,sys
import mpmath as mp
HOME=Path(__file__).resolve().parent
reference=HOME.parents[1]/'submissions/Sphere52/cohn-24-52-coordinates.txt'
n=52
mp.mp.dps=105
def build(gen):
    group={tuple(range(n))}
    stack=list(group)
    while stack:
        p=stack.pop()
        for g in gen:
            q=tuple(g[p[i]] for i in range(n))
            if q not in group:
                stack.append(q)
                group.add(q)
    I=[i for i in range(n) if len({p[i] for p in group}) in (4,10)]
    J=sorted(set(range(n))-set(I))
    def orbit(a,b):
        return tuple(sorted({tuple(sorted((p[a],p[b]))) for p in group}))
    pairs=sorted({orbit(i,j) for i,j in combinations(range(n),2)})
    raw=mp.matrix([[mp.mpf(z) for z in row] for row in csv.reader(reference.read_text(encoding='ascii').splitlines())])
    X=raw*raw.T
    active=sorted(ij for p in pairs if X[p[0]]>mp.mpf('.0443') for ij in p)
    masks=[active]+[p for p in pairs if X[p[0]]<mp.mpf('.0443')]
    idx=sorted({orbit(i,j)[0] for i,j in combinations_with_replacement(J,2)})
    reps=[(J.index(i),J.index(j)) for i,j in idx]
    if len(masks)!=22 or len(reps)!=22 or len(group)!=40:
        raise ValueError('dimensions')
    v=mp.matrix([mp.fsum(X[ij] for ij in p)/len(p) for p in masks])
    return masks,I,J,reps,v
def sub(A,I,J):
    return mp.matrix([[A[i,j] for j in J] for i in I])
def equations(v,masks,I,J,reps):
    H=mp.eye(n)
    for a,orb in enumerate(masks):
        for i,j in orb:
            H[i,j]=H[j,i]=v[a]
    D=sub(H,I,I)
    B=sub(H,I,J)
    W=D**-1
    A=-W*B
    R=sub(H,J,J)+B.T*A
    K=mp.matrix(n,len(J))
    for t,i in enumerate(I):
        for j in range(len(J)): K[i,j]=A[t,j]
    for t,i in enumerate(J): K[i,t]=1
    U=mp.matrix(len(reps),len(masks))
    for r,(i,j) in enumerate(reps):
        for a,orb in enumerate(masks):
            U[r,a]=mp.fsum(K[s,i]*K[t,j]+K[t,i]*K[s,j] for s,t in orb)
    return mp.matrix([R[p] for p in reps]),U,W,H

def main():
    folder=Path(sys.argv[1])
    folder.mkdir(exist_ok=True)
    generators=json.loads((HOME/'symmetry.json').read_text(encoding='ascii'))
    masks,I,J,reps,v=build(generators)
    for k in range(5):
        R,Jac,W,H=equations(v,masks,I,J,reps)
        err=max(abs(x) for x in R)
        print(k,mp.nstr(err,6),mp.nstr(v[0],80),flush=True)
        if err<mp.mpf('1e-92'): break
        v-=mp.lu_solve(Jac,R)
    if err>=mp.mpf('1e-91'): raise ValueError('residual')
    columns=sub(H,range(n),I)
    piv=mp.cholesky(sub(H,I,I))
    X=columns*(piv.T**-1)
    source=[[mp.nstr(X[i,j],90) for j in range(24)] for i in range(52)]
    print('Gram error',mp.nstr(mp.norm(X*X.T-H),12))
    (folder/'exact_vectors.json').write_text(json.dumps(source,separators=(',',':'))+'\n',encoding='ascii')
    S=10**80
    def quant(t): return int(mp.nint(t*S))
    def coords(A):
        return [[quant(A[i,j]) for j in range(A.cols)] for i in range(A.rows)]
    proof=dict(scale=S,center=[quant(a) for a in v],principal=coords(W),jacobian=coords(Jac**-1))
    (folder/'root.json').write_text(json.dumps(proof,separators=(',',':'))+'\n',encoding='ascii')
if __name__=='__main__': main()
