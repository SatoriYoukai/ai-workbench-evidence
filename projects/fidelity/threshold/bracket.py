"""Verify both rational endpoints of the unique threshold without GMP.
Uniqueness is certified by sign_certificate.py, not by the endpoint checks.
"""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from weights import counts,check
SCALE=10**21
LOW=661440283292279691
def main():
    for i,wanted in [(LOW,1),(LOW+1,-1)]:
        # Multiply all ordinary weights by SCALE-i, and give the null
        # symbol weight 7*i. A common factor cancels from the ratio.
        a,b,c=[counts(k,7*i,SCALE-i) for k in (5,6,7)]
        v=a*c-b*b
        check(v*wanted>0,'incorrect root bracket')
        print('delta = 0.'+str(i).zfill(21),'sign',wanted,'floor(10^22 * (R-1))',10**22*v//(b*b))
    a,b,c=[counts(k) for k in (5,6,7)]
    print('floor(10^30 * R(0))',10**30*a*c//(b*b))
    check(a*c*1000>1141*b*b,'base ratio')
if __name__=='__main__':main()

