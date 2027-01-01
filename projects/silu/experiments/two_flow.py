"""Two-class SiLU gradient flow checked against the predicted ReLU optimum.

Run: python -IB -X utf8 two_flow.py
Dependencies: numpy, scipy. All computations are CPU float64 and single threaded.
The output is JSON on stdout. No random search or network access is used.

Each hidden layer has width 2*k. In each of its two blocks the units begin
as exact permutation copies. This defines an invariant subspace of the
*untied* flow. The two classes are swapped by the input coordinate swap.
Consequently the signed scores remain equal. The loss derivative is a
common positive speed factor and cancels in d/d log(parameter norm).
Numbers here describe the trajectory, not its duration in physical time.
"""
from __future__ import annotations
import json
import math
import os
for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[key] = "1"
import numpy as np
import scipy
from scipy.integrate import solve_ivp
from scipy.special import expit


def spd_power(a, p):
    t, q = np.linalg.eigh(a)
    assert min(t) > 0
    return (q * t**p) @ q.T


def mean(a, b, t):
    h = spd_power(a, 0.5)
    inv = spd_power(a, -0.5)
    return h @ spd_power(inv @ b @ inv, t) @ h


def predict(gram, depth):
    """Return the unit-sphere margin and squared activation Gram matrices."""
    p = depth - 1
    if gram[0, 1] <= 0:
        assert depth >= 3 or gram[0, 1] == 0.0
        squared = np.diag(gram)
        grams = [np.diag(squared ** (1.0 - l/depth)) for l in range(1, depth)]
        d = np.diag(grams[-1])
        updates = 0
    else:
        d = np.ones(2)
        for updates in range(1, 128):
            h = mean(gram, np.diag(d), (p - 1) / p)
            nxt = 1/np.sqrt(np.diag(np.linalg.inv(h)))
            residual = float(max(np.abs(np.log(nxt / d))))
            d = nxt
            if residual < 5e-14:
                break
        assert residual < 5e-14
        grams = [mean(gram, np.diag(d), l / p) for l in range(1, depth)]
    norm2 = depth * sum(1/d)
    return norm2 ** (-depth/2), [g/norm2**l for l, g in enumerate(grams, 1)], updates


def initial(depth):
    # Orthonormal coordinates, each hidden block is [[a,b],[b,a]] / sqrt(2).
    units = []
    for layer in range(1, depth):
        units.extend([1 + 0.28 * (-1)**layer, 0.02 if layer == 1 else -0.09])
    units.append(1.12)
    return np.asarray(units) / np.linalg.norm(units)


def weights(v):
    out = [np.array([[a, b], [b, a]]) for a, b in v[:-1].reshape(-1, 2)]
    out.append(np.array([[v[-1], -v[-1]]]))
    return [w / np.sqrt(2) for w in out]


def pullback(tensors):
    z = []
    for w in tensors[:-1]:
        z.extend([w[0, 0] + w[1, 1], w[0, 1] + w[1, 0]])
    z.append(tensors[-1][0, 0] - tensors[-1][0, 1])
    return np.asarray(z)/np.sqrt(2)


def forward_backward(w, x, r, k, relu=False):
    """Normalized forward values and gradient of the mean signed score.

    Input x consists of the two class means, as columns. k=1 also works
    for unpacked matrices of arbitrary width. The k-fold embedding
    multiplies each compact activation by 1/sqrt(k) on every copy.
    """
    act, gates, raw = [x], [], []
    for layer, block in enumerate(w[:-1], 1):
        z = block @ act[-1]
        u = (r**layer / math.sqrt(k)) * z
        raw.append(u)
        if relu:
            act.append(np.maximum(z, 0.0))
            gates.append((z > 0.0).astype(float))
        else:
            sig = expit(u)
            act.append(z * sig)
            # Maintain accuracy for large positive preactivations.
            gates.append(sig + u * sig * expit(-u))
    y = np.array([[1.0, -1.0]])
    scores = y * (w[-1] @ act[-1])
    e = y / 2
    gradient = [None] * len(w)
    for l in range(len(w) - 1, -1, -1):
        gradient[l] = e @ act[l].T
        if l:
            e = (w[l].T @ e) * gates[l-1]
    return scores, act[1:], gradient, raw


def expand(w, k):
    b = np.kron(np.eye(2), np.ones((k, 1))/np.sqrt(k))
    return [b @ w[0]] + [b @ z @ b.T for z in w[1:-1]] + [w[-1] @ b.T]


def check_full(v, x, r, k):
    """Compare to the untied full forward/gradient and finite differences."""
    w = weights(v)
    h, a, g, raw = forward_backward(w, x, r, k)
    expanded = expand(w, k)
    h2, a2, g2, _ = forward_backward(expanded, x, r, 1)
    err = max(np.max(abs(h-h2)), *(np.max(abs(u-s)) for u, s in zip(g2, expand(g, k))))
    assert err < 2e-13
    assert np.max(abs(pullback(w)-v)) < 2e-15
    direction = np.cos(np.arange(len(v)) * 1.3)
    direction /= np.linalg.norm(direction)
    def score(z):
        return float(forward_backward(expand(weights(z), k), x, r, 1)[0].mean())
    delta = 5e-7
    fd = (score(v + delta * direction) - score(v - delta * direction)) / (2*delta)
    fd_err = abs(fd - pullback(g) @ direction)
    assert fd_err < 3e-8
    return float(err), float(fd_err)


def observed(v, x, r, k, optimum, targets):
    score, act, g, raw = forward_backward(weights(v), x, r, k)
    h0 = forward_backward(weights(v), x, r, k, True)[0]
    actual = [h.T @ h for h in act]
    cosines = [float(h[0, 1] / math.sqrt(h[0, 0]*h[1, 1])) for h in actual]
    gram_err = max(np.linalg.norm(h-j) / np.linalg.norm(j) for h, j in zip(actual, targets))
    return {
        "r": float(r),
        "silu_over_opt": float(score.min()/optimum),
        "relu_over_opt": float(h0.min()/optimum),
        "relu_over_opt_upper_violation": max(0.0, float(h0.min()/(optimum*np.linalg.norm(v)**len(g)))-1),
        "activation_cosines_silu": cosines,
        "max_relative_gram_error_silu": float(gram_err),
        "last_wrong_preactivation": float(raw[-1][0, 1]),
        "norm_drift": float(abs(np.linalg.norm(v)-1)),
        "signed_score_asymmetry": float(np.ptp(score)),
    }


def trial(depth, width, c, a, ratio=64.0, rtol=3e-9):
    assert width % 2 == 0
    k = width // 2
    gram = a*a * np.array([[1.0, c], [c, 1.0]])
    x = spd_power(gram, .5)
    optimum, targets, iters = predict(gram, depth)
    predicted = [float(h[0,1]/math.sqrt(h[0,0]*h[1,1])) for h in targets]
    factor = 1.0
    if c > 0:
        p = depth - 1
        factor = (((1+c)**(-1/p)+(1-c)**(-1/p))/2)**(-p/2)
        analytic = [math.tanh((1-l/p)*math.atanh(c)) for l in range(1, depth)]
        assert np.max(abs(np.array(predicted)-analytic)) < 1e-12
    assert abs(optimum/(a*(2*depth)**(-depth/2)*factor)-1) < 2e-12
    r0 = 2.2 * math.sqrt(depth * width)
    v0 = initial(depth)
    untying, finite_difference = check_full(v0, x, r0, k)
    stats = {"min_radial_factor_on_solver_calls": math.inf}
    def rhs(s, v):
        r = r0 * math.exp(s)
        _, _, g, _ = forward_backward(weights(v), x, r, k)
        grad = pullback(g)
        radial = float(v @ grad)
        assert radial > 0
        stats["min_radial_factor_on_solver_calls"] = min(stats["min_radial_factor_on_solver_calls"], radial)
        return grad / radial - v
    ts = np.linspace(0, math.log(ratio), 7)
    sol = solve_ivp(rhs, (ts[0], ts[-1]), v0, method="Radau", rtol=rtol, atol=rtol*0.01, t_eval=ts)
    if not sol.success:
        raise RuntimeError(sol.message)
    obs = [observed(v, x, r0*math.exp(s), k, optimum, targets) for s,v in zip(sol.t, sol.y.T)]
    assert max(z["norm_drift"] for z in obs) < 1e-6
    assert max(z["relu_over_opt_upper_violation"] for z in obs) < 1e-8
    return {
        "depth": depth, "hidden_width": width, "input_cosine": c, "input_norm": a,
        "optimum": float(optimum), "predicted_hidden_cosines": predicted,
        "fixed_point_iterations": iters, "radau_rhs_calls": int(sol.nfev),
        "full_gradient_discrepancy": untying, "finite_difference_abs_error": finite_difference,
        **stats, "observations": obs,
    }


def main():
    # First two cases are the two means of the original four-sample data.
    cases = [(3, 8, -6/23, math.sqrt(23/40)), (5, 64, -6/23, math.sqrt(23/40)),
             (3, 32, 0.8, 1.0), (4, 16, 0.8, 1.0)]
    results = []
    for args in cases:
        coarse = trial(*args, rtol=2e-7)
        fine = trial(*args)
        diffs = [abs(u[key]-v[key]) for u,v in zip(coarse["observations"], fine["observations"])
                 for key in ("silu_over_opt", "relu_over_opt")]
        fine["max_margin_ratio_difference_on_tolerance_refinement"] = float(max(diffs))
        assert max(diffs) < 3e-5
        results.append(fine)
    print(json.dumps({"numpy": np.__version__, "scipy": scipy.__version__, "cases": results},
                     indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
