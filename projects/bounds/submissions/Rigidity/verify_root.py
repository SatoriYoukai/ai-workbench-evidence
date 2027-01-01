"""Exact integer tests for a rank-24 Gram root. Python 3.10+ standard library."""
from fractions import Fraction as F
from pathlib import Path
from itertools import combinations,combinations_with_replacement
from math import lcm
from hashlib import sha256
import csv,json

HERE=Path(__file__).resolve().parent
BASE=HERE.parents[1]/'submissions/Sphere52'
XSHA='4926bdd91aecf89357d93984fb9394a37f4d4362d3287d427869ab4c1fd7a1c0'
N=52
def require(p,msg):
    if not p: raise ArithmeticError(msg)
def dot(x,y):
    return sum(i*j for i,j in zip(x,y))
def tr(A):
    return [list(col) for col in zip(*A)]
def times(A,B):
    Bt=tr(B)
    return [[dot(x,y) for y in Bt] for x in A]
def add(A,B):
    return [[x+y for x,y in zip(row,col)] for row,col in zip(A,B)]
def scale(A,factor):
    return [[factor*x for x in u] for u in A]
def eye(m):
    return [[int(i==j) for j in range(m)] for i in range(m)]
def sub(A,I,J):
    return [[A[i][j] for j in J] for i in I]
def norm(A):
    return max(sum(abs(x) for x in row) for row in A)
def pos(A):
    require(A==tr(A),'symmetric')
    # Leading minors by Bareiss elimination.
    old=1
    for k in range(len(A)):
        pivot=A[k][k]
        require(pivot>0,'nonpositive pivot')
        for i in range(k+1,len(A)):
            for j in range(k+1,len(A)):
                a,b=divmod(A[i][j]*pivot-A[i][k]*A[k][j],old)
                require(b==0,'nonexact division')
                A[i][j]=a
        old=pivot
def data():
    raw=(BASE/'cohn-24-52-coordinates.txt').read_bytes()
    require(sha256(raw).hexdigest()==XSHA,'source')
    x=[[F(z) for z in row] for row in csv.reader(raw.decode('ascii').splitlines())]
    require(len(x)==N and all(len(a)==24 for a in x),'dimensions')
    R=lcm(*(v.denominator for a in x for v in a))
    X=[[int(R*v) for v in a] for a in x]
    pos(add(times(tr(X),X),scale(eye(24),-R**2)))
    support=json.loads((BASE/'stress.json').read_text(encoding='ascii'))['weights']
    require(len(support)==1060,'edge count')
    return X,R,sorted((min(i,j),max(i,j)) for i,j,w in support)
def equations():
    X,R,E=data()
    G=times(X,tr(X))
    gen=json.loads((HERE/'symmetry.json').read_text(encoding='ascii'))
    require(len(gen)==2,'generator count')
    for g in gen:
        require(all(type(i) is int for i in g) and sorted(g)==list(range(N)),'permutation')
    group={tuple(range(N))}
    queue=list(group)
    while queue:
        p=queue.pop()
        for g in gen:
            q=tuple(g[j] for j in p)
            if q not in group:
                group.add(q)
                queue.append(q)
                require(len(group)<=40,'large group')
    require(len(group)==40,'small group')
    sizes=sorted(len(o) for o in {frozenset(p[i] for p in group) for i in range(N)})
    require(sizes==[1,2,4,5,10,10,20],'vertex orbits')
    I=[i for i in range(N) if len({p[i] for p in group}) in (4,10)]
    J=sorted(set(range(N))-set(I))
    require(len(I)==24 and len(J)==28,'wrong block sizes')
    def orbit(a,b):
        return tuple(sorted({tuple(sorted((p[a],p[b]))) for p in group}))
    pairs=sorted({orbit(i,j) for i,j in combinations(range(N),2)})
    hits=[p for p in pairs if G[p[0][0]][p[0][1]]*10000>443*R**2]
    require(len(pairs)==59 and len(hits)==38,'wrong orbit counts')
    active=sorted(ij for p in hits for ij in p)
    require(active==E,'stress support mismatch')
    require(active==[(i,j) for i,j in combinations(range(N),2)
                     if G[i][j]*10000>443*R**2],'contact threshold on full pair set')
    masks=[active]+[p for p in pairs if p not in hits]
    require(len(masks)==22,'parameter count')
    reps=sorted({orbit(i,j)[0] for i,j in combinations_with_replacement(J,2)})
    require(len(reps)==22,'equation count')
    rows=[(J.index(i),J.index(j)) for i,j in reps]
    return G,R,I,J,masks,rows
def check():
    G,R,I,J,masks,rows=equations()
    data=json.loads((HERE/'root.json').read_text(encoding='ascii'))
    s,c,Y,Q=[data[k] for k in ['scale','center','principal','jacobian']]
    require(type(s) is int and s==10**80 and len(c)==22 and all(type(t) is int for t in c),'center')
    for a,n,b in [(Y,24,60),(Q,22,80)]:
        require(len(a)==n and all(len(row)==n and all(type(t) is int for t in row) for row in a),'matrix')
        require(norm(a)<b*s,'inverse norm')
    require(Y==tr(Y),'principal inverse symmetry')
    H=scale(eye(N),s)
    for v,mask in zip(c,masks):
        for i,j in mask: H[i][j]=H[j][i]=v
    require(max(abs(t) for t in c[1:])<s//2 and max(c[1:])<s//25,'inactive gap')
    low=F(c[0]-10**20,s)
    high=F(c[0]+10**20,s)
    require(F('.04438104552552154946')<low<high<F('.04438104552552154947'),'contact bounds')
    displayed=F('.04438104552552154946644361548757353842161761411772')
    require(max(abs(low-displayed),abs(high-displayed))<F(1,10**50),'50-place bound')
    require(F(44381045,10**9)<low<high<F(44381046,10**9),'integer score')
    require(max(abs(G[i][j]*s-H[i][j]*R**2) for i in range(N) for j in range(N))*10**16<9*s*R**2,'source Gram error')
    D,B,C=sub(H,I,I),sub(H,I,J),sub(H,J,J)
    pos(add(D,scale(eye(24),-s//50)))
    require(norm(add(times(Y,D),scale(eye(24),-s**2)))*10**70<s**2,'principal residual')
    L=scale(times(Y,B),-1)
    require(max(abs(v) for row in L for v in row)<10*s**2,'lift bound')
    F0=add(scale(C,s**2),times(tr(B),L))
    require(norm(F0)*10**70<s**3,'root residual')
    K=[[0]*28 for _ in range(N)]
    for a,i in enumerate(I): K[i]=L[a]
    for b,j in enumerate(J): K[j][b]=s**2
    Jac=[[sum(K[i][a]*K[j][b]+K[j][a]*K[i][b] for i,j in p) for p in masks] for a,b in rows]
    require(norm(add(times(Q,Jac),scale(eye(22),-s**5)))*10**70<s**5,'Jacobian residual')
    print('Verified 40 symmetries, 22 unknowns, 22 Schur equations, and 1060 contacts.')
    print('Verified rank-24 principal block and contraction bounds on the closed radius 1e-60 box.')
    print('First coordinate center = 0.'+str(c[0]).zfill(80))
    print('Maximum Gram entry error against raw source < 1e-15, X^t X > I.')
if __name__=='__main__':
    check()
