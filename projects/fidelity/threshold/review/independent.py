from collections import Counter
from math import comb,prod
from functools import lru_cache
from itertools import combinations
from pathlib import Path
from hashlib import sha256
import sys
root=Path(__file__).resolve().parents[1]
from gmpy2 import mpz
@lru_cache(None)
def shapes(k):
    if k==0:return Counter({(0,)*7:1})
    c=shapes(k-1).copy()
    for d,m in shapes(k-1).items():
        for i in range(7):
            e=list(d)
            e[i]+=1
            c[tuple(sorted(e))]+=m
    assert sum(c.values())==8**k
    return c
def z(k,n,d,s=1):
    # Recursion by finite differences, j specified colours required.
    @lru_cache(None)
    def f(m,h,j=0):
        if j:return f(m,h+1,j-1)-f(m,h,j-1)
        return (n+(7-k+h)*d)**(m*s)
    @lru_cache(None)
    def pair(u,h):
        # j absent colours actually used on the right.
        return sum(comb(u,j)*f(86,k-u-h,j)*f(17,h+u-j) for j in range(u+1))
    total=0
    for a,mu in shapes(k).items():
        u=k-sum(a)
        vals=[mu*prod(f(45,0,i) for i in a)]
        vals.extend(pair(u,h)**v for h,v in Counter(i+j for i,j in combinations(a,2)).items())
        while len(vals)>1:
            vals.sort(key=lambda b:b.bit_length(),reverse=True)
            vals.append(vals.pop()*vals.pop())
        total+=vals[0]
    f.cache_clear()
    pair.cache_clear()
    return total
def unpack(x):
    raw=x.to_bytes(4957*1860,'little')
    dig=sha256()
    digits=[]
    for i in range(4956,-1,-1):
        c=int.from_bytes(raw[i*1860:(i+1)*1860],'little')
        digits.append(c)
        dig.update(c.to_bytes(1859,'little'))
    print(dig.hexdigest(),flush=True)
    assert dig.hexdigest() in (root/'signs.log').read_text()
    return digits
if __name__=='__main__':
    assert __debug__
    d=mpz(1)<<14880
    l=unpack(z(5,1,d)*z(7,1,d))
    r=unpack(z(6,1,d)**2)
    signs=''.join('+' if a>b else '-' if a<b else '0' for a,b in zip(l,r))
    assert signs=='+'*7+'-'*4946+'0'*4==(root/'signs.txt').read_text().strip()
    print('Full independent signs checked.')
