from itertools import combinations
from collections import Counter
from math import comb, prod, factorial as F

def rows(n=7, left=6, cap=6):
    if not n:
        yield ()
        return
    for i in range(min(left, cap)+1):
        for tail in rows(n-1, left-i, i):
            yield (i,) + tail

def certify(q, w, x, y):
    U = V = mass = 0
    b = [(q-6+a)**x * (q-a)**y for a in range(7)]
    for d in rows():
        u = 6-sum(d)
        c = F(u)*prod(map(F, d))*prod(map(F, Counter(d).values()))
        m, rem = divmod(F(7)*F(6), c)
        assert not rem
        mass += m
        a = v = prod((q-6+i)**w for i in d)
        for i, j in combinations(d, 2):
            h = i+j
            a *= sum(comb(u,r)*b[h+r] for r in range(u+1))
            v *= max(b[h:h+u+1])
        U += m*a
        V = max(V, v)
    assert mass == 8**6
    D = (q-5)**(7*w+21*x)*q**(21*y)
    E = (q-6)**(7*w)*((q-5)**x*(q-2)**y)**21
    if q == 7:
        L = 2**(7*w)*(2**x*7**y + 5*(3**x-2**x)*6**y)**21
        assert 1000*F(7)*L*E > 1141*U**2
        assert 20*F(7)*D*E > 19*U**2 and D*E > 2000000*V**2
    else:
        assert 1000*D*E > 18716*U**2
        assert 5040*(6**w-7*5**w) > 5039*6**w

certify(7, 45, 17, 86)
certify(12, 2727, 3967, 7028)
