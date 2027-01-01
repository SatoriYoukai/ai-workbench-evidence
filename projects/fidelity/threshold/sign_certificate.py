"""Exact coefficient signs for the conditional-correlation polynomial.
Uses a single GMP integer per polynomial, with a proved digit bound.
"""
from pathlib import Path
import sys
HERE=Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
from weights import counts,check
from gmpy2 import mpz,version
from hashlib import sha256
from itertools import groupby
from math import prod
N=2478
WIDTH=(6*N)//8+1
BASE=mpz(1)<<(8*WIDTH)
def main():
    print('gmpy2',version(),'bits per block',8*WIDTH,flush=True)
    z={}
    for k in (5,6,7):
        z[k]=counts(k,BASE,1)
        print('Z',k,'at base: bits',z[k].bit_length(),flush=True)
        check(z[k]//(BASE**N)==1,'leading')
    size=(2*N+1)*WIDTH
    left=(z[5]*z[7]).to_bytes(size,'little')
    right=(z[6]*z[6]).to_bytes(size,'little')
    print('product digests, little endian',sha256(left).hexdigest(),sha256(right).hexdigest(),flush=True)
    def blocks(raw):
        return [int.from_bytes(raw[i:i+WIDTH],'little') for i in range(0,len(raw),WIDTH)]
    a=blocks(left);b=blocks(right)
    check(sum(a)==counts(5,1)*counts(7,1) and sum(b)==counts(6,1)**2,'checksum at t=1')
    signs=''.join('+' if u>v else '-' if u<v else '0' for u,v in zip(a,b))
    print('coefficient sign runs (in increasing degree)',[(ch,len(list(g))) for ch,g in groupby(signs)],flush=True)
    print('last five signed values',[a[i]-b[i] for i in range(-5,0)],flush=True)
    check(signs=='+'*7+'-'*4946+'0'*4,'sign pattern')
    check(a[-5]-b[-5]==-396249714,'leading nonzero coefficient')
    (HERE/'signs.txt').write_text(signs+'\n',encoding='ascii')
if __name__=='__main__':main()

