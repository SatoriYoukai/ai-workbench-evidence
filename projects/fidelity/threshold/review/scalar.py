from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from independent import shapes,z,comb,prod,combinations
from gmpy2 import mpz
assert __debug__
assert 315*1041+357*311+1806*107==2*316092
assert 316092-(315*1041**2+357*311**2+1806*107**2)==-396249714
for i,expected in [(661440283292279691,1540),(661440283292279692,-546)]:
    a,b,c=(z(k,mpz(7*i),10**21-i) for k in (5,6,7))
    assert 10**22*(a*c-b*b)//(b*b)==expected
    print('delta',i,'/ 10^21 floor(10^22*(R-1))',expected)
a,b,c=(z(k,mpz(7),39,2) for k in (5,6,7))
assert 20*a*c<b*b
print('s=2 delta=1/40 floor(10^8*R)',10**8*a*c//(b*b))
a,b,c=(z(k,mpz(0),1) for k in (5,6,7))
assert 10**30*a*c//(b*b)==1141634569756545149609407796701
print('R(0) checked to 30 decimals.')
def grid(n):
    d=mpz(224)
    de=(n+2*d)**1029*(n+7*d)**1806*(n+d)**315*(n+5*d)**1806
    u2=v=0
    for shape,mass in shapes(6).items():
        u=6-sum(shape)
        b=prod((n+(1+i)*d)**45 for i in shape)
        a=mass*b*b
        for i,j in combinations(shape,2):
            vals=[(n+(1+i+j+u-r)*d)**17*(n+(7-i-j-u+r)*d)**86 for r in range(u+1)]
            a*=sum(comb(u,r)*q*q for r,q in enumerate(vals))
            b*=max(vals)
        u2+=a
        v=max(v,b)
    return int(504000*de**2//u2**2),int(100*de//v**2)
res=[grid(i) for i in range(33)]
print('grid minima',list(map(min,zip(*res))))
assert res[-1]==tuple(map(min,zip(*res)))==(417,14642)
assert 40*4*2478<8*224**2 and 7*10000<8**45
assert 9999*39*417>4*100*40*10000 and 39*14642>140*100*40
