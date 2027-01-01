"""Exact finite counts for the two graphs in main.tex, independent of the upper bound."""
from functools import lru_cache
from itertools import combinations
from collections import Counter
from math import comb, factorial as f, prod


def profiles(n, k, cap):
    """Weakly decreasing occupancies of n selectors with total at most k."""
    if n == 0:
        yield ()
        return
    for i in range(min(k, cap)+1):
        for rest in profiles(n-1, k-i, i):
            yield (i,)+rest


@lru_cache(None)
def H(length, v, t):
    """Words over v symbols in which all t designated symbols occur."""
    return sum((-1)**j * comb(t,j) * (v-j)**length for j in range(t+1))


@lru_cache(None)
def pair_count(q, x, y, absent, alpha, beta):
    # Alpha (respectively beta) restricted colours may occur solely on the
    # left (right). A colour absent from all selectors is allowed on either
    # side. Inclusion-exclusion removes occurrences on both sides.
    return sum((-1)**j * comb(absent,j) * H(x,q-beta,j) * H(y,q-alpha,j)
               for j in range(absent+1))


def count(k, q, w, x, y):
    result = mass = 0
    for d in profiles(7,k,k):
        absent = k-sum(d)
        denominator = f(absent) * prod(map(f,d)) * prod(map(f,Counter(d).values()))
        weight, rem = divmod(f(7)*f(k), denominator)
        if rem:
            raise ArithmeticError("non-integral multiplicity")
        mass += weight
        # A restricted colour assigned to a selector has to appear in it.
        term = weight*prod(H(w,q-k+i,i) for i in d)
        if term:
            for a,m in Counter(i+j for i,j in combinations(d,2)).items():
                term *= pair_count(q,x,y,absent,a,k-absent-a)**m
        result += term
    if mass != 8**k:
        raise ArithmeticError("incomplete assignment count")
    return result


def verify():
    cases = ((7, 45, 17, 86, 2478, 316092, 1141634569756545149609407),
             (12, 2727, 3967, 7028, 249984, 2682484602, 94331022888091339376504389956))
    scale = 10**24
    for q,w,x,y,n,e,expected in cases:
        if (n,e) != (7*w+21*(x+y),21*(w*w+x*y+w*(2*y+5*x))):
            raise ArithmeticError("wrong graph order or edge count")
        a,b,c = (count(k,q,w,x,y) for k in (5,6,7))
        if q == 7 and c != f(7)*(2**x*5**y)**21:
            raise ArithmeticError("proper-colouring check failed")
        if not 0 < c <= b <= a <= q**n or a*c <= b*b:
            raise ArithmeticError("wrong probability ordering")
        floor = scale*a*c//(b*b)
        if floor != expected:
            raise ArithmeticError("unexpected lower endpoint: " + str(floor))
        print(f"q={q}, vertices={n}, edges={e}, "
              f"R in [{floor//scale}.{floor%scale:024d}, "
              f"{(floor+1)//scale}.{(floor+1)%scale:024d})", flush=True)


if __name__=="__main__":
    verify()

