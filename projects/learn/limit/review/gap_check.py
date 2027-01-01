"""Independent conditional verification. No imports of the authors' code.

Assume the optimum drops by one at the increasing roots specified in
roots.json. Reconstruct the #458 policy profile directly on the full domain.
No input from nominal_envpool.json, comparison.json or any policy trace.
Optional --gym additionally compares traces using the pinned original method.
"""
import ast
from fractions import Fraction
from hashlib import sha256
import json
from math import factorial
from pathlib import Path
import sys

if not __debug__:
    raise RuntimeError("Run with assertions enabled")
HERE = Path(__file__).resolve().parent
LEARN = HERE.parents[1]
DATA = HERE.parent / "records"
S = 10**24
U = S // 1000
G = S // 2
SCALE = S // 10**18


def ceildiv(x, y):
    return -(-x // y)


def sinus(z):
    # 44th order Taylor, retaining an extra factor 1024 internally.
    assert abs(z) <= 4*S
    c = t = S*1024
    s = 0
    for k in range(1, 45, 4):
        t = t*z // (k*S)
        s += t
        t = t*z // ((k+1)*S)
        c -= t
        t = t*z // ((k+2)*S)
        s -= t
        t = t*z // ((k+3)*S)
        c += t
    return c//1024, s//1024


def check_taylor():
    e = total = 0
    for k in range(1, 45):
        e = 1 + ceildiv(4*e, k)
        total += e
    assert total < 1023 and 4**45*S*1024 < factorial(45)
    print("Taylor 44, internal floor error <=", total, "per 1024, output error <2")


def rx(r):
    return ceildiv(21*r, 20)


def rv(r):
    return ceildiv(r, 11)


def start(l, h):
    return (l+h)//2, 0, (h-l+1)//2, 0, 0, 0


def ranges(y):
    x, v, a, b, r, d = y
    w = abs(a) + rx(r)
    t = abs(b) + rv(r)
    return x-w, x+w, v-t, v+t


def step(y, direction, grad=False):
    # Approximate (x,v) by center + (a,b)*z, |z|<=1. The residual norm
    # N^2 = dx^2 - dx dv + 144 dv^2 is invariant for q=-1/144.
    # N(0,epsilon) = N(epsilon,epsilon) = 12 |epsilon|.
    x, v, a, b, r, d = y
    c, s = sinus(3*x)
    q = 3*s//400
    w = abs(a) + rx(r)
    growth = 13*abs(144*q + S)
    if grad:
        d += ceildiv(growth*d, 144*S) + 12*(1+ceildiv((800+9*w)*(abs(a)+rx(d)), 400*S))
    r += ceildiv(growth*r, 144*S) + 12*(3+ceildiv(1600*w + 9*w*w, 800*S))
    v += direction*U - c//400
    b += q*a//S
    next_y = x+v, v, a+b, b, r, d
    l, h, p, t = ranges(next_y)
    if l <= -1200*U or h >= 600*U or p <= -70*U or t >= 70*U:
        return None
    return next_y


def times(a, b, c, d):
    vals = a*c, a*d, b*c, b*d
    return min(vals), max(vals)


def swing(y):
    l, h, p, t = ranges(y)
    assert t <= 0
    a, b = times(p, t, 8220*U+178*p, 8220*U+178*t)
    return (l+849*U)*S-b, (h+849*U)*S-a


def choices(y):
    l, h, p, t = ranges(y)
    # A velocity enclosure straddling zero can still force the same action
    # on both sides. Bound the two sides separately, then take the union.
    possible = set()
    if p < 0:
        w = min(t, 0)
        a, b = times(p, w, 8220*U+178*p, 8220*U+178*w)
        if (l+849*U)*S > b:
            possible.add(-1)
        elif (h+849*U)*S <= a:
            possible.add(1)
        else:
            return (-1, 1)
    if t >= 0:
        w = max(p, 0)
        a, b = times(w, t, 6490*U-133*t, 6490*U-133*w)
        if h < 0 and t < 22*U and (l+474*U)*S >= b:
            possible.add(-1)
        elif l >= 0 or w >= 22*U or (h+474*U)*S < a:
            possible.add(1)
        else:
            return (-1, 1)
    assert possible
    return tuple(sorted(possible))


def exact_time(y, it, k, force=None):
    # All paths from this state must first hit exactly on update k.
    frontier = [y]
    for j in range(it, k):
        nxt = []
        for z in frontier:
            for sign in ((force,) if j == it and force is not None else choices(z)):
                v = step(z, sign)
                if not v:
                    return False
                xl, xh, vl, vh = ranges(v)
                if j+1 < k:
                    if xh >= G and vh >= 0:
                        return False
                elif xl < G or vl < 0:
                    return False
                nxt.append(v)
        if len(nxt) > 8:
            return False
        frontier = nxt
    return True


def ordinary(l, h, k):
    stack = [(l, h)]
    total = 0
    while stack:
        a, b = stack.pop()
        if b-a <= U and exact_time(start(a, b), 0, k):
            total += 1
            continue
        m = (a+b)//2
        assert a < m < b and b-a > S//10**16, (a, b, k)
        stack.extend(((a, m), (m, b)))
    return total


def schedule(y, k, plan, guard=True):
    a, b = plan
    for j in range(k):
        sign = -1 if a <= j < b else 1
        if guard:
            assert choices(y) == (sign,), (j, plan, choices(y))
        y = step(y, sign, True)
        assert y and (j+1 == k or ranges(y)[1] < G)
    return y


def terminal_root(l, h, k, plan, guard=True):
    y = schedule(start(l, h), k, plan, guard)
    assert y[2] > rx(y[5]) and ranges(y)[2] > 0
    assert ranges(schedule(start(l, l), k, plan, guard))[1] < G
    assert ranges(schedule(start(h, h), k, plan, guard))[0] > G
    if guard:
        assert exact_time(y, k, k+1)


def guard_root(l, h):
    y = schedule(start(l, h), 33, (0, 33))
    _, xhi, p, t = ranges(y)
    assert xhi < G and t < 0
    a, b, d = y[2], y[3], y[5]
    low, _ = times(8220*U+356*p, 8220*U+356*t, b-rv(d), b+rv(d))
    assert (a+rx(d))*S < low
    assert swing(schedule(start(l, l), 33, (0, 33)))[0] > 0
    assert swing(schedule(start(h, h), 33, (0, 33)))[1] < 0
    assert exact_time(y, 33, 84, -1)
    assert exact_time(y, 33, 85, 1)


def read(name):
    return json.loads((DATA/(name+".json")).read_bytes())


def check_profile():
    roots = read("roots")
    loss = read("exact_loss")
    assert [p[0] for p in roots] == list(range(103,82,-1))
    assert [p[0] for p in loss] == [101, 99, 84]
    events = []
    for k, a, b, l, h, *_ in roots:
        events.append((l, h, "flat" if k in (101,99) else "regular", k, (a,b)))
    for k, left, right, clock, other in loss:
        assert roots[103-k][1:3] == clock
        if k == 84:
            assert clock == [0,34] and other == [0,33]
            events.append((*left, "branch", k, None))
        else:
            assert roots[103-k][3:5] == left
        events.append((*right, "recover", k, other))
    start_x, best, policy = -600*U, 104, 104
    total = 0
    for lo, hi, kind, k, plan in sorted(events):
        l, h = lo*SCALE, hi*SCALE
        assert start_x < l < h < -400*U
        n = ordinary(start_x, l, policy)
        total += n
        if kind in ("flat", "regular"):
            assert best == policy == k+1
            best -= 1
            terminal_root(l, h, k, plan, kind == "regular")
            if kind == "flat":
                assert exact_time(start(l, h), 0, k+1)
            else:
                policy -= 1
        elif kind == "branch":
            assert policy == best == k == 84
            guard_root(l, h)
            policy += 1
        else:
            assert best == k and policy == k+1
            terminal_root(l, h, k, plan)
            policy -= 1
        print("bracket", lo, hi, kind, k, "then optimum", best, "guard", policy, "preceding boxes", n, flush=True)
        start_x = h
    assert best == policy == 83
    total += ordinary(start_x, -400*U, policy)
    print("PASS all starts:", total, "ordinary boxes +", len(events), "special brackets")
    min_p, max_p = [sum(Fraction(z[2][j]-z[1][1-j], 2*10**17) for z in loss) for j in (0,1)]
    assert min_p == Fraction(6534809,6250000000) and max_p == Fraction(26139251,25000000000)
    print("excess mean strictly between", min_p, "and", max_p)


def check_gym():
    import gymnasium as gym
    import numpy as np
    source = LEARN / "literature/envpool/pr458/envpool/classic_control/heuristic.py"
    raw = source.read_bytes()
    assert sha256(raw).hexdigest() == "2862e8e18172e9b3531c170f405186761ab2f52cbc6232090ab23ec7059280b1"
    cls, = [c for c in ast.parse(raw).body if isinstance(c, ast.ClassDef) and c.name == "MountainCar"]
    method, = [m for m in cls.body if isinstance(m, ast.FunctionDef) and m.name == "__call__"]
    scope = {"np": np}
    exec(compile(ast.Module([method], []), str(source), "exec"), scope)
    print("Gymnasium", gym.__version__, "NumPy", np.__version__, "pinned method SHA256", sha256(raw).hexdigest())
    env = gym.make("MountainCar-v0")
    try:
        for record, expected in zip(read("witnesses"), [(15513,101), (815,99), (1077,84)], strict=True):
            seed, k = expected
            assert seed == record["seed"]
            for mode in ("guard", "clock"):
                obs, _ = env.reset(seed=seed)
                assert env.unwrapped.state[0].hex() == record["start_hex"]
                x = float(obs[0])
                if -.49 <= x < -.474:
                    plan = (13, 51)
                elif -.473 <= x < -.46:
                    plan = (0, 37)
                elif -.432 <= x < -.411:
                    plan = (0, 34)
                else:
                    raise ValueError(x)
                rows = record[mode]
                assert len(rows) == k+(mode=="guard")
                for j, ref in enumerate(rows):
                    assert obs.dtype == np.float32 and obs.shape == (2,)
                    if mode == "guard":
                        command = scope["__call__"](None, obs[None,:], j)
                        assert command.dtype == np.int32 and command.shape == (1,)
                        action = int(command[0])
                    else:
                        action = 0 if plan[0] <= j < plan[1] else 2
                    old = list(map(float, obs))
                    obs, reward, hit, trunc, _ = env.step(action)
                    assert not trunc and reward == -1 and hit == (j == len(rows)-1)
                    nx, nv = map(float,env.unwrapped.state)
                    assert [j, old[0].hex(), old[1].hex(), action, nx.hex(), nv.hex(), bool(hit)] == ref
                print("PASS full trace", seed, mode, len(rows))
    finally:
        env.close()


if __name__ == "__main__":
    if "--gym" in sys.argv:
        check_gym()
    if "--gym-only" not in sys.argv:
        check_taylor()
        check_profile()
