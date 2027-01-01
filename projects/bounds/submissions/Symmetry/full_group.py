"""Investigate the exact symmetries of the rank-constrained root."""
from pathlib import Path
from collections import Counter
from itertools import product
import json,sys
home=Path(__file__).resolve().parents[2]/'submissions/Rigidity'
sys.path.insert(0,str(home))
from verify_root import equations, require
n=52
identity=tuple(range(n))
def multiply(a,b):return tuple(a[j] for j in b)
def closure(gen):
    G={identity}
    stack=[identity]
    while stack:
        p=stack.pop()
        for g in gen:
            y=multiply(g,p)
            if y not in G:
                stack.append(y)
                G.add(y)
    return sorted(G)
def refine(matrix,anchor):
    colors=[anchor.index(i)+1 if i in anchor else 0 for i in range(n)]
    for step in range(n):
        records=[(colors[i],tuple(sorted((matrix[i][j],colors[j]) for j in range(n)))) for i in range(n)]
        keys=sorted(set(records))
        new=[keys.index(x) for x in records]
        if len(set(new))==len(set(colors)): break
        colors=new
    return colors
_,_,_,_,masks,_=equations()
M=[[0]*n for i in range(n)]
for i,j in masks[0]:
    M[i][j]=M[j][i]=1
C=refine(M,[])
print('colors',sorted(Counter(C).values()))
i=next(i for i in range(n) if C.count(C[i])==20)
D=refine(M,[i])
print('first anchor',i,'colors',sorted(Counter(D).values()))
j=next((j for j in range(n) if D.count(D[j])==2 and len(set(refine(M,[i,j])))==n),-1)
require(i==15 and j==0 and [k for k in range(n) if D[k]==D[j]]==[0,10],'anchor check')
print('second anchor',j, [k for k in range(n) if D[k]==D[j]])
require(j>=0,'missing second anchor')
G=closure(json.loads((home/'symmetry.json').read_bytes()))
require(len(G)==40 and all(M[p[i]][p[j]]==M[i][j] for p in G for i in range(n) for j in range(n)),'lower bound')
order={x:len(closure([x])) for x in G}
print('order histogram',Counter(order.values()))
for g,h in product(G,G):
    if order[g]==5 and order[h]==4 and multiply(h,g)==multiply(multiply(g,g),h):
        H=closure([g,h])
        z=next(y for y in G if y!=identity and all(multiply(y,p)==multiply(p,y) for p in G))
        if len(H)==20 and z not in H and order[z]==2:
            print('group is AGL(1,5) x C2',G.index(g),G.index(h),G.index(z))
            break
else:
    raise ArithmeticError('generators missing')

