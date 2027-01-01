"""Asymmetric, uncompressed SiLU flow on all four examples.

Run with Python, NumPy and SciPy: python -IB -X utf8 four_flow.py
No clock-time prediction, claim of prevalence or certified basin radius.
The sign convention is descent on the average loss. The radius is the
independent variable via s=log(r/r0). This avoids underflow of the loss.
"""
import os
for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[key] = "1"
import json
import math
import numpy as np
import scipy
from scipy.integrate import solve_ivp
from scipy.optimize import brentq
from scipy.special import expit, softmax

Y = np.array([1., 1., -1., -1.])
RHO = 3/20
X = np.linalg.cholesky((1-RHO)*np.eye(4) + RHO*np.outer(Y,Y)).T
assert np.max(abs(X.T @ X - ((1-RHO)*np.eye(4)+RHO*np.outer(Y,Y)))) < 1e-14
S_MIN = brentq(lambda z: 1+z*expit(-z), -2, -1)


def flat(w):
    return np.concatenate([v.ravel() for v in w])


def make_center(width, scale, psi):
    pre = np.array([[1.1, 1.1, S_MIN, S_MIN], [S_MIN, S_MIN, .9, .9]])
    z = [np.zeros((width, 4)), np.zeros((width, width)), np.zeros((1, width))]
    z[0][:2] = np.linalg.solve(X.T, pre.T).T
    z[1][:2, :2] = scale * np.array([[1., 0.], [-psi, 1.]])
    z[-1][0, :2] = scale * Y[[0, 2]]
    assert np.max(abs((z[0] @ X)[:2]-pre)) < 1e-13
    return z


def trial(width, scale, psi, sd, loss, factor, tol):
    z = make_center(width, scale, psi)
    theta = flat(z)
    rng = np.random.default_rng(20270101 + width)
    theta += sd * rng.standard_normal(theta.shape)
    r0 = np.linalg.norm(theta)
    v0 = theta/r0
    step = np.cumsum([block.size for block in z])
    def unpack(v):
        return [u.reshape(b.shape) for u,b in zip(np.split(v, step[:-1]), z)]

    def forward(v, r, hard=False):
        h = [X]
        derivative = []
        w = unpack(v)
        for j, b in enumerate(w[:-1], 1):
            a = b @ h[-1]
            u = r**j * a
            if hard:
                h.append(np.maximum(a, 0.))
                derivative.append((a > 0).astype(float))
            else:
                sig = expit(u)
                h.append(a * sig)
                derivative.append(sig + u * sig * expit(-u))
        return (w[-1] @ h[-1]).ravel() * Y, h, derivative, w

    def gradient(v, r):
        h, act, slope, w = forward(v,r)
        logits = r**len(w) * h
        log_weight = -logits if loss == "exp" else -np.logaddexp(0., logits)
        e = (softmax(log_weight) * Y)[None, :]
        g = [None]*len(w)
        for j in range(len(w)-1,-1,-1):
            g[j] = e @ act[j].T
            if j:
                e = (w[j].T @ e)*slope[j-1]
        return flat(g)

    min_radial = math.inf
    def rhs(s,v):
        nonlocal min_radial
        g = gradient(v, r0*math.exp(s))
        a = v @ g
        min_radial = min(a,min_radial)
        assert a > 0
        return g / a - v

    ts = np.linspace(0, math.log(factor), 5)
    solver = solve_ivp(rhs, (0, ts[-1]), v0, method="BDF", t_eval=ts,
                       atol=tol*0.01, rtol=tol)
    if not solver.success:
        raise RuntimeError(solver.message)
    optimum = math.sqrt(23/40) * 6**(-1.5)
    delta = (2*RHO)/(1+3*RHO)
    obs = []
    for t,v in zip(ts, solver.y.T):
        drift = abs(np.linalg.norm(v)-1)
        assert drift < 2e-5
        v = v/np.linalg.norm(v)
        r = r0 * math.exp(t)
        h = forward(v,r)[0]
        hard = forward(v,r,True)[0]
        ratio = float(hard.min()/optimum)
        assert 0 < ratio < 1 + 1e-10
        z1 = unpack(v)[0] @ X
        scatter = .5*sum(np.linalg.norm(z1[:,i]-z1[:,i+1])**2 for i in [0,2])
        cap = (1-RHO)/delta * (1-ratio**(2/3))
        assert scatter <= cap + 1e-10
        obs.append({"r":float(r), "silu_over_opt":float(h.min()/optimum),
                    "relu_over_opt":ratio, "within_class_scatter":float(scatter),
                    "scatter_upper_bound":float(cap), "norm_drift":float(drift),
                    "signed_score_range_normalized":float(np.ptp(h))})
    return {"depth":3,"width":width,"S":scale,"psi":psi,"u_plus":1.1,"u_minus":.9,
            "perturbation_sd":sd,"seed":20270101+width,"loss":loss,"observations":obs,
            "radial_min_on_solver_calls":float(min_radial), "bdf_calls":int(solver.nfev)}


def main():
    cases = [(4,6.,.35,.02,"exp",8.), (8,6.,.35,.02,"logistic",8.)]
    results = []
    for args in cases:
        coarse = trial(*args, 2e-7)
        fine = trial(*args, 1e-8)
        diff = max(abs(x[k]-y[k])
                   for x,y in zip(coarse["observations"],fine["observations"])
                   for k in ["relu_over_opt","silu_over_opt","within_class_scatter"])
        assert diff < 2e-5
        fine["max_difference_on_tolerance_refinement"] = diff
        results.append(fine)
    print(json.dumps({"numpy":np.__version__, "scipy":scipy.__version__, "cases":results},
                     indent=2, allow_nan=False))


if __name__=="__main__":
    main()
