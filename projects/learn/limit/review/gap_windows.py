"""Independent robust check of the three smaller closed windows."""
from fractions import Fraction
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from gap_check import S, G, U, check_taylor, choices, step, start, ranges, sinus, ceildiv

OBS, PAD, E = S//10**7, S//10**6, S//10**10
I = S//10**6
WINDOWS = [
    (-482292,-482251,13,51,101),
    (-472058,-472014,0,37,99),
    (-415376,-415300,0,34,84),
]


def verify(l, h, k, plan=None):
    front = [start(l, h)]
    for j in range(k):
        nxt = []
        for y in front:
            x, v, a, b, r, d = y
            # For the curve, relax observed position by an additional PAD.
            # Enlarging the sign test as well is conservative.
            if plan is None:
                cmds = choices((x, v, abs(a)+OBS+PAD, abs(b)+(OBS if j else 0), r, d))
            else:
                cmds = (-1 if plan[0] <= j < plan[1] else 1,)
            for cmd in cmds:
                z = step(y, cmd)
                if z is None:
                    return False
                # A velocity error e contributes (e,e), norm 12|e|.
                # An independent position error f contributes (f,0), norm |f|.
                x1, v1, a1, b1, r1, d1 = z
                # In orthonormal coordinates (sqrt(575/576)*x,12*v-x/24),
                # the perturbation of the reference oscillator is a shear.
                # For z=|q+1/144|, shear amplitude t <=12.1 z <=0.18.
                # Its norm is <=1+t/2+t^2/8 <=1+6.5 z.
                q = 3*sinus(3*x)[1]//400
                g = 13*abs(144*q+S)
                assert 121*abs(144*q+S) <= 18*144*S//10
                r1 += ceildiv(g*r,288*S)-ceildiv(g*r,144*S)
                new = (x1,v1,a1,b1,r1+13*E,d1)
                xl, xh, vl, vh = ranges(new)
                if xl <= -1200*U or xh >= 600*U or vl <= -70*U or vh >= 70*U:
                    return False
                if (j+1 < k and xh >= G) or (j+1 == k and (xl < G or vl < 0)):
                    return False
                nxt.append(new)
        if len(nxt) > 16:
            return False
        front = nxt
    return True


if __name__ == "__main__":
    check_taylor()
    gain = 0
    end = -600*U
    for lo, hi, a, b, t in WINDOWS:
        left, right = lo*I-OBS, hi*I+OBS
        assert end < left < right < -400*U
        end = right
        assert all(x*I < left or x*I > right for x in range(-600000, -399999, 400))
        stack = [(left, right)]
        total = 0
        while stack:
            l, h = stack.pop()
            if verify(l,h,t,(a,b)) and verify(l,h,t+1):
                total += 1
                continue
            assert h-l > S//10**11, (l,h)
            m = (l+h)//2
            stack.extend(((l,m),(m,h)))
        gain += (hi-lo)*I-2*OBS
        print("PASS", left, right, "guard", t+1, "clock", t, "boxes", total)
    assert Fraction(gain,200*U) == Fraction(401,500000)
    print("guaranteed mean gain",Fraction(gain,200*U))
