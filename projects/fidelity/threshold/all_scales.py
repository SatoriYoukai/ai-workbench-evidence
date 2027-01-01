"""Integer checks for all blow-ups s >= 2, up to null probability 1/50."""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from weights import partitions,check,counts
from math import factorial,comb,prod

W,X,Y,N=45,17,86,2478
DEN=224
def node(a,d=DEN):
    # Multiply all per-vertex weights by d. Then D, E, V scale by d^N
    # and U2 by d^(2N). Those powers cancel in both comparisons.
    D=(2*d+a)**(7*W+21*X)*(7*d+a)**(21*Y)
    E=(d+a)**(7*W)*((2*d+a)**X*(5*d+a)**Y)**21
    B=[((1+i)*d+a)**X*((7-i)*d+a)**Y for i in range(7)]
    U2=V=0
    for u,m,selectors,edges in partitions(6):
        C=prod(((1+h)*d+a)**(W*z) for h,z in selectors.items())
        U2+=m*C**2*prod(sum(comb(u,j)*B[h+j]**2 for j in range(u+1))**z for h,z in edges.items())
        V=max(V,C*prod(max(B[h:h+u+1])**z for h,z in edges.items()))
    # Floor 100 times each of the two ratios, before the selector penalty.
    return 100*factorial(7)*(D*E)**2//U2**2,100*D*E//V**2
def main():
    rows=[node(i) for i in range(33)]
    lo,growth=map(min,zip(*rows))
    print('33 rational grid points. Minima of floor(100*ratio):',lo,growth)
    print('Minima attained at indices',min(range(33),key=lambda i:rows[i][0]),min(range(33),key=lambda i:rows[i][1]))
    check(40*4*N<8*DEN**2,'logarithmic error')
    check(7*10000<8**45,'selector penalty')
    check(9999*39*lo>4*100*40*10000,'base')
    check(39*growth>140*100*40,'growth')
    print('All s >= 2, all delta in [0,1/50]: R_s > 4 * 140**(s-2).')
    z5,z6,z7=[counts(k,7,39,2) for k in (5,6,7)]
    check(20*z5*z7 < z6*z6,'s=2 reversal')
    print('At delta=1/40 the s=2 ratio is below 1/20.')
if __name__=='__main__':main()

