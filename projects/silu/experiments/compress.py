"""Deterministic, finite-dimensional checks of the two compression constructions.

Run with Python 3.10+ and NumPy, for example
    python -IB -X utf8 compress.py
All examples use double precision.  No data, training or network access required.
"""
from __future__ import annotations
import os
for key in ("OMP_NUM_THREADS", "OPENBLAS_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ[key] = "1"
import json
import math
import numpy as np


def outer_rows(z):
    p, q = np.triu_indices(z.shape[1])
    return z[:, p] * z[:, q]


def eliminate(features, budget):
    """Keep an exact conic identity up to floating point roundoff.

    Only a positive multiple of each original row is allowed.  While there are
    more rows than the target, use the right null space of the transposed
    statistics.  Equilibrating entries does not change this null space.
    """
    alive = np.arange(len(features))
    coeff = np.ones(len(features))
    scaled = features / np.maximum(np.max(np.abs(features), axis=0), 1e-30)
    while len(alive) > budget:
        m = scaled[alive].T
        _, _, vt = np.linalg.svd(m, full_matrices=True)
        v = vt[-1]
        assert np.linalg.norm(m @ v) <= 1e-9
        if v.max() < -v.min():
            v = -v
        candidates = np.flatnonzero(v > 1e-13)
        assert len(candidates)
        anchor = candidates[np.argmin(coeff[alive[candidates]] / v[candidates])]
        coeff[alive] -= (coeff[alive[anchor]] / v[anchor]) * v
        coeff[alive[anchor]] = 0.0
        assert np.min(coeff) >= -1e-9
        alive = alive[coeff[alive] > 1e-14]
    np.testing.assert_allclose(coeff @ features, features.sum(axis=0),
                               rtol=5e-10, atol=2e-11)
    # Keep source training signs strict.  If necessary, split a positive
    # coefficient instead of appending an all-zero unit.
    indices = alive.tolist()
    factors = coeff[alive].tolist()
    while len(indices) < budget:
        j = int(np.argmax(factors))
        indices.append(indices[j])
        factors[j] *= 0.5
        factors.append(factors[j])
    return np.array(indices), np.sqrt(np.array(factors))[:, None]


def evaluate(weights, x):
    """Recompute all quantities from the actual weights, without stored gates."""
    h = [x]
    z = [None]
    for w in weights[:-1]:
        z.append(w @ h[-1])
        h.append(np.maximum(z[-1], 0.0))
    f = weights[-1] @ h[-1]
    depth = len(weights)
    e = [None] * (depth + 1)
    u = [None] * depth
    e[-1] = np.ones_like(f)
    kernels = [None] * depth
    for l in range(depth, 0, -1):
        u[l-1] = weights[l-1].T @ e[l]
        if l > 1:
            e[l-1] = (z[l-1] > 0) * u[l-1]
        # Explicit outer-product Jacobian for each training example.
        jac = np.stack([np.outer(e[l][:, i], h[l-1][:, i]).ravel()
                        for i in range(x.shape[1])])
        kernels[l-1] = jac @ jac.T
    return dict(h=h, z=z, e=e, u=u, f=f, kernels=kernels,
                norms=np.array([np.linalg.norm(w) for w in weights]))


def span_isometry(old, new):
    """Map old columns to new columns, and vanish on their orthogonal complement."""
    p, s, qt = np.linalg.svd(old, full_matrices=False)
    if not s.size or s[0] == 0:
        return np.zeros((len(new), len(old)))
    active = s > 5e-12 * s[0]
    return ((new @ qt[active].T) / s[active]) @ p[:, active].T


def complement(columns):
    p, sigma, _ = np.linalg.svd(columns, full_matrices=True)
    rank = int(np.sum(sigma > 5e-12 * max(1e-18, sigma[0]))) if sigma.size else 0
    assert rank < len(columns)
    return p[:, rank]


def compress_deep(weights, x):
    old = evaluate(weights, x)
    h, z, e, u = (old[k] for k in ("h", "z", "e", "u"))
    depth = len(weights)
    n = x.shape[1]
    budget = 4*n*n + 2*n + 1
    a = [np.eye(len(x))]
    b = [None]
    za = [None]
    ha = [x]
    for l in range(1, depth):
        hu, ze = np.c_[h[l], u[l]], np.c_[z[l], e[l]]
        features = np.c_[outer_rows(hu), outer_rows(ze)]
        # Hard ReLU slopes make the extra residual coordinate identically zero.
        take, mult = eliminate(features, budget)
        hu_new, ze_new = hu[take]*mult, ze[take]*mult
        a.append(span_isometry(hu, hu_new))
        b.append(span_isometry(ze, ze_new))
        za.append(ze_new)
        ha.append(hu_new[:, :n])
    b.append(np.eye(1))
    result = []
    added = []
    for l, old_w in enumerate(weights, 1):
        w = b[l] @ old_w @ a[l-1].T
        gap = float(np.sum(old_w**2) - np.sum(w**2))
        assert gap > -1e-9
        if gap > 1e-11:
            assert l < depth
            w += math.sqrt(gap) * np.outer(complement(za[l]), complement(ha[l-1]))
        result.append(w)
        added.append(gap if gap > 1e-11 else 0.0)
    return result, added


def compress_shallow(weights, x, separate):
    w, a = weights
    n = x.shape[1]
    values = w @ x
    h, masks = np.maximum(values, 0.0), (values > 0).astype(float)
    p, q = np.triu_indices(n)
    hidden = (a.T**2) * outer_rows(masks) * (x.T @ x)[p, q]
    readout = outer_rows(h)
    k = np.c_[hidden, readout] if separate else hidden + readout
    f = np.c_[k, a.T*h, np.sum(w**2, axis=1), (a.T**2)]
    take, mult = eliminate(f, f.shape[1])
    return [w[take] * mult, a[:, take] * mult.T]


def normalized_random(rng, dimensions):
    w = [rng.normal(size=(out, inp))/np.sqrt(inp)
         for inp, out in zip(dimensions, dimensions[1:])]
    scale = np.sqrt(sum(np.sum(a**2) for a in w))
    return [a/scale for a in w]


def maxerr(a, b):
    return float(np.max(np.abs(np.asarray(a)-np.asarray(b))))


def audit(original, changed, x, name, per_layer, input_gradient):
    left, right = evaluate(original, x), evaluate(changed, x)
    layer_err = maxerr(left["kernels"], right["kernels"])
    out = dict(test=name, widths_before=[len(w) for w in original[:-1]],
               widths_after=[len(w) for w in changed[:-1]],
               logits=maxerr(left["f"], right["f"]),
               layer_norms=maxerr(left["norms"], right["norms"]),
               kernel=maxerr(sum(left["kernels"]), sum(right["kernels"])),
               layer_kernel=layer_err, input_derivative=maxerr(left["u"][0], right["u"][0]))
    for k in ("logits", "layer_norms", "kernel"):
        assert out[k] < 2e-9, (k, out)
    if per_layer:
        assert layer_err < 2e-9, out
    if input_gradient:
        assert out["input_derivative"] < 2e-9, out
    out["min_abs_preactivation"] = min(float(np.min(np.abs(z))) for z in right["z"][1:])
    assert out["min_abs_preactivation"] > 1e-13
    return out


def main():
    rng = np.random.default_rng(20270101)
    reports = []
    for n, widths, d in [(3, [59, 67, 61], 6), (2, [37, 32], 2), (4,[97,91],7)]:
        x = rng.normal(size=(d, n))
        w = normalized_random(rng, [d] + widths + [1])
        new, extras = compress_deep(w, x)
        stats = audit(w, new, x, f"simultaneous-n{n}", True, True)
        stats["restored_squared_norm"] = extras
        reports.append(stats)
    n = 6
    x = rng.normal(size=(8, n))
    w = normalized_random(rng, [8, 80, 1])
    for mode in (False, True):
        new = compress_shallow(w, x, mode)
        reports.append(audit(w, new, x, "separate" if mode else "total", mode, False))
    print(json.dumps(reports, indent=2))


if __name__ == "__main__":
    main()
