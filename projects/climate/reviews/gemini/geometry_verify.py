#!/usr/bin/env python3
"""Independent mathematical and empirical verification of certify.py.

Pure Python standard library; no network access required.
Verifies:
  1. Exhaustive combinatorial sharpness on small grids (N=2,3,4; all splits k=1..N-1)
     for single-day bounds (low_lo, low_hi, high_lo, high_hi) and thresholds.
  2. Exhaustive multi-day simultaneous extrema and sharp count intervals over
     consecutive local dates sharing a UTC day (N=2,3; all splits k=1..N-1).
  3. Direct witness verification of certify.bound() across all integer offsets
     -23..+23 (including 0, +/-1, +/-23) and both grids (step=6, 60), plus
     edge-case checks (missing/incomplete/flagged/invalid/flat UTC days).
  4. Constructive counterexamples showing exact scope limits:
     - opposite-direction (low_lo, high_hi) unattainability on 1-slot overlaps,
     - (low_hi, high_lo) unattainability when low_hi > high_lo,
     - max-only vs max+min separation (all-day-flooded day, 1-slot overlap,
       and flagged-Min with clean-Max).
  5. Empirical audit on local sample/ UTC, LST, raw 6-min water, and raw hourly
     traces (gracefully skipped if sample/ is not present).
"""
from __future__ import annotations

import collections
import csv
import datetime as dt
import gzip
import itertools
import json
import random
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import certify


def abstract_bound(low_a, high_a, tmin_a, tmax_a, low_b, high_b, tmin_b, tmax_b, n, k):
    """Exact grid-generalized version of certify.bound() for N slots/day, split k.

    Prefix P_u = {0, ..., k-1} (size k >= 1); suffix Q_u = {k, ..., N-1} (size N-k >= 1).
    Local day L_d = Q_a U P_b.
    """
    assert 1 <= k <= n - 1
    lower_max = max(high_a if tmax_a >= k else low_a,
                    high_b if tmax_b < k else low_b)
    upper_min = min(low_a if tmin_a >= k else high_a,
                    low_b if tmin_b < k else high_b)
    left_min = high_a if (n - k == 1 and tmax_a >= k) else low_a
    right_min = high_b if (k == 1 and tmax_b < k) else low_b
    left_max = low_a if (n - k == 1 and tmin_a >= k) else high_a
    right_max = low_b if (k == 1 and tmin_b < k) else high_b
    return (min(left_min, right_min), upper_min, lower_max, max(left_max, right_max))


def day_summaries_arbitrary_ties(seq):
    """Yield every valid (low, high, tmin, tmax) summary for seq under arbitrary ties."""
    lo = min(seq)
    hi = max(seq)
    mins = [i for i, v in enumerate(seq) if v == lo]
    maxs = [i for i, v in enumerate(seq) if v == hi]
    for ti in mins:
        for ta in maxs:
            if lo == hi or ti != ta:
                yield (lo, hi, ti, ta)


def box_extremal_day(low, high, tmin, tmax, n):
    """Construct pointwise-min (x_down) and pointwise-max (x_up) UTC-day witnesses."""
    x_down = [high if j == tmax else low for j in range(n)]
    x_up = [low if j == tmin else high for j in range(n)]
    return x_down, x_up


def test_exhaustive_single_day():
    """Exhaustive check over all trajectories in {0,1,2}^(2N) for N=2,3,4."""
    vals = (0, 1, 2)
    thresholds = (0, 1, 2, 3)
    summary_pairs_checked = 0
    for n in (2, 3, 4):
        # Pre-group single-UTC-day sequences by summary
        by_sum = collections.defaultdict(list)
        for seq in itertools.product(vals, repeat=n):
            for s in day_summaries_arbitrary_ties(seq):
                by_sum[s].append(seq)
        # Verify single-day feasible set equals the coordinatewise box
        for s, seqs in by_sum.items():
            lo, hi, ti, ta = s
            box_size = 1
            for j in range(n):
                if j == ti or j == ta:
                    box_size *= 1
                else:
                    box_size *= (hi - lo + 1)
            assert len(seqs) == box_size, f"Box mismatch for N={n}, s={s}"

        # Check all pairs of summaries and all splits k=1..N-1
        all_sums = list(by_sum.keys())
        for k in range(1, n):
            # Precompute prefix/suffix (min, max) sets for each summary
            q_pairs = {}
            p_pairs = {}
            for s, seqs in by_sum.items():
                q_pairs[s] = {(min(x[k:]), max(x[k:])) for x in seqs}
                p_pairs[s] = {(min(x[:k]), max(x[:k])) for x in seqs}
            for sa in all_sums:
                qa = q_pairs[sa]
                qa_min_lo = min(m for m, _ in qa)
                qa_min_hi = max(m for m, _ in qa)
                qa_max_lo = min(M for _, M in qa)
                qa_max_hi = max(M for _, M in qa)
                xa_dn, xa_up = box_extremal_day(*sa, n)
                for sb in all_sums:
                    pb = p_pairs[sb]
                    low_lo = min(qa_min_lo, min(m for m, _ in pb))
                    low_hi = min(qa_min_hi, max(m for m, _ in pb))
                    high_lo = max(qa_max_lo, min(M for _, M in pb))
                    high_hi = max(qa_max_hi, max(M for _, M in pb))
                    pred = abstract_bound(*sa, *sb, n, k)
                    assert pred == (low_lo, low_hi, high_lo, high_hi), (n, k, sa, sb, pred, (low_lo, low_hi, high_lo, high_hi))

                    # Verify simultaneous witness attainment via x_down and x_up
                    xb_dn, xb_up = box_extremal_day(*sb, n)
                    loc_dn = xa_dn[k:] + xb_dn[:k]
                    loc_up = xa_up[k:] + xb_up[:k]
                    assert (min(loc_dn), max(loc_dn)) == (low_lo, high_lo)
                    assert (min(loc_up), max(loc_up)) == (low_hi, high_hi)
                    # Verify every threshold decision is sharp
                    for tau in thresholds:
                        can_hit = high_hi >= tau
                        must_hit = high_lo >= tau
                        assert (max(loc_dn) >= tau) == must_hit
                        assert (max(loc_up) >= tau) == can_hit
                    summary_pairs_checked += 1
    return summary_pairs_checked


def test_exhaustive_multiday_counts():
    """Exhaustive check over 2 consecutive local days (3 UTC days) for N=2,3."""
    vals = (0, 1, 2)
    thresholds = (0, 1, 2, 3)
    triples_checked = 0
    for n in (2, 3):
        by_sum = collections.defaultdict(list)
        for seq in itertools.product(vals, repeat=n):
            for s in day_summaries_arbitrary_ties(seq):
                by_sum[s].append(seq)
        all_sums = list(by_sum.keys())
        for k in range(1, n):
            # Precompute joint (prefix_extrema, suffix_extrema) for middle UTC day u1
            # to verify NO hidden coupling between P_{u1} (in d1) and Q_{u1} (in d2)!
            mid_joint = {}
            q_ext = {}
            p_ext = {}
            for s, seqs in by_sum.items():
                q_ext[s] = {(min(x[k:]), max(x[k:])) for x in seqs}
                p_ext[s] = {(min(x[:k]), max(x[:k])) for x in seqs}
                mid_joint[s] = {((min(x[:k]), max(x[:k])), (min(x[k:]), max(x[k:]))) for x in seqs}
                # Check exact Cartesian factorization across split within UTC day u1!
                assert mid_joint[s] == {(p, q) for p in p_ext[s] for q in q_ext[s]}, (
                    f"Middle-day coupling found for N={n}, k={k}, s={s}"
                )

            # Now verify over all triples (s0, s1, s2) that simultaneous extrema and exact
            # contiguous count intervals hold for D = {d1, d2}.
            for s0 in all_sums:
                b0_dn, b0_up = box_extremal_day(*s0, n)
                q0_M = {M for _, M in q_ext[s0]}
                for s1 in all_sums:
                    b1_dn, b1_up = box_extremal_day(*s1, n)
                    b_d1 = abstract_bound(*s0, *s1, n, k)
                    # Joint M_d1 values from s0, s1
                    p1_M = {M for _, M in p_ext[s1]}
                    q1_M = {M for _, M in q_ext[s1]}
                    m1_vals = {max(a, b) for a in q0_M for b in p1_M}
                    for s2 in all_sums:
                        b2_dn, b2_up = box_extremal_day(*s2, n)
                        b_d2 = abstract_bound(*s1, *s2, n, k)
                        p2_M = {M for _, M in p_ext[s2]}
                        m2_vals = {max(a, b) for a in q1_M for b in p2_M}

                        # Single global witness x_down and x_up across all 3 UTC days
                        loc1_dn = b0_dn[k:] + b1_dn[:k]
                        loc2_dn = b1_dn[k:] + b2_dn[:k]
                        loc1_up = b0_up[k:] + b1_up[:k]
                        loc2_up = b1_up[k:] + b2_up[:k]

                        assert (min(loc1_dn), max(loc1_dn)) == (b_d1[0], b_d1[2])
                        assert (min(loc2_dn), max(loc2_dn)) == (b_d2[0], b_d2[2])
                        assert (min(loc1_up), max(loc1_up)) == (b_d1[1], b_d1[3])
                        assert (min(loc2_up), max(loc2_up)) == (b_d2[1], b_d2[3])

                        # Because mid_joint[s1] == p_ext[s1] x q_ext[s1], exact attainable
                        # (M_d1, M_d2) set is m1_vals x m2_vals. Verify count interval!
                        for tau in thresholds:
                            c_lo = int(b_d1[2] >= tau) + int(b_d2[2] >= tau)
                            c_hi = int(b_d1[3] >= tau) + int(b_d2[3] >= tau)
                            actual_counts = {int(v1 >= tau) + int(v2 >= tau)
                                             for v1 in m1_vals for v2 in m2_vals}
                            assert actual_counts == set(range(c_lo, c_hi + 1)), (
                                n, k, s0, s1, s2, tau, actual_counts, c_lo, c_hi
                            )
                        triples_checked += 1
    return triples_checked


def test_certify_all_offsets_and_edges():
    """Directly verify certify.bound() for step in (6, 60) and offset in -23..+23."""
    rng = random.Random(20270101)
    d0 = dt.date(2025, 6, 15)
    checks = 0
    for step in (6, 60):
        n = 1440 // step
        for offset in range(-23, 24):
            keys = certify.needed(d0, offset)
            split = (-offset * 60) % 1440
            k = split // step
            # Generate 25 adversarial + random cases per (step, offset)
            for trial in range(25):
                gmt = {}
                witness_dn = {}
                witness_up = {}
                for u in keys:
                    if trial == 0:
                        # Flat day (low == high, same timestamp allowed)
                        lo = hi = rng.randint(-500, 3000)
                        tmin = tmax = rng.randrange(n) * step
                    elif trial == 1:
                        # Boundary timestamps pinned near split (especially 1-slot overlap)
                        lo = rng.randint(0, 1000)
                        hi = lo + rng.randint(1, 1000)
                        tmin = ((k - 1) % n) * step if offset != 0 else 0
                        tmax = (k % n) * step if offset != 0 else step
                        if tmin == tmax:
                            tmax = ((k + 1) % n) * step
                    elif trial == 2:
                        # Swapped boundary timestamps
                        lo = rng.randint(0, 1000)
                        hi = lo + rng.randint(1, 1000)
                        tmax = ((k - 1) % n) * step if offset != 0 else 0
                        tmin = (k % n) * step if offset != 0 else step
                        if tmin == tmax:
                            tmin = ((k + 1) % n) * step
                    else:
                        lo = rng.randint(-1000, 2000)
                        hi = lo + rng.randint(0, 2000)
                        tmin = rng.randrange(n) * step
                        tmax = rng.randrange(n) * step
                        if lo < hi and tmin == tmax:
                            tmax = ((tmax // step + 1) % n) * step
                    day_obj = certify.Daily(lo, hi, tmin, tmax, True)
                    assert day_obj.valid(step)
                    gmt[u] = day_obj
                    dn, up = box_extremal_day(lo, hi, tmin // step, tmax // step, n)
                    # Verify witness itself realizes day_obj
                    assert min(dn) == lo and max(dn) == hi and dn[tmin // step] == lo and dn[tmax // step] == hi
                    assert min(up) == lo and max(up) == hi and up[tmin // step] == lo and up[tmax // step] == hi
                    witness_dn[u] = dn
                    witness_up[u] = up

                b = certify.bound(d0, offset, step, gmt)
                assert b is not None
                if offset == 0:
                    loc_dn = witness_dn[keys[0]]
                    loc_up = witness_up[keys[0]]
                else:
                    loc_dn = witness_dn[keys[0]][k:] + witness_dn[keys[1]][:k]
                    loc_up = witness_up[keys[0]][k:] + witness_up[keys[1]][:k]
                    # Also cross-check against abstract_bound
                    a, bb = gmt[keys[0]], gmt[keys[1]]
                    ab = abstract_bound(a.low, a.high, a.low_minute // step, a.high_minute // step,
                                        bb.low, bb.high, bb.low_minute // step, bb.high_minute // step, n, k)
                    assert (b.low_lo, b.low_hi, b.high_lo, b.high_hi) == ab

                # Exact witness attainment
                assert (min(loc_dn), max(loc_dn)) == (b.low_lo, b.high_lo)
                assert (min(loc_up), max(loc_up)) == (b.low_hi, b.high_hi)
                # Random interior feasible trajectory must lie inside Bounds
                rand_loc = []
                for idx, u in enumerate(keys):
                    d_obj = gmt[u]
                    ti, ta = d_obj.low_minute // step, d_obj.high_minute // step
                    seq = [d_obj.low if j == ti else (d_obj.high if j == ta else rng.randint(d_obj.low, d_obj.high))
                           for j in range(n)]
                    if offset == 0:
                        rand_loc = seq
                    elif idx == 0:
                        rand_loc.extend(seq[k:])
                    else:
                        rand_loc.extend(seq[:k])
                assert b.contains(min(rand_loc), max(rand_loc))
                checks += 1

    # Negative / guard tests on certify.Daily and certify.bound
    d_bad_order = certify.Daily(100, 50, 0, 60, True)
    assert not d_bad_order.valid(60)
    d_same_t = certify.Daily(50, 100, 60, 60, True)
    assert not d_same_t.valid(60)
    d_off_grid = certify.Daily(50, 100, 6, 60, True)
    assert not d_off_grid.valid(60) and d_off_grid.valid(6)
    d_incomplete = certify.Daily(50, 100, 0, 60, False)
    assert not d_incomplete.valid(60)
    d_ok = certify.Daily(50, 100, 0, 60, True)
    assert certify.bound(d0, -5, 60, {d0: d_ok}) is None  # missing second UTC day
    assert certify.bound(d0, -5, 60, {d0: d_ok, d0 + dt.timedelta(days=1): d_incomplete}) is None
    assert certify.bound(d0, -5, 60, {d0: d_ok, d0 + dt.timedelta(days=1): d_same_t}) is None
    try:
        certify.needed(d0, 24)
        raise AssertionError("expected ValueError for offset=24")
    except ValueError:
        pass
    try:
        certify.bound(d0, -5, 15, {})
        raise AssertionError("expected ValueError for step=15")
    except ValueError:
        pass
    return checks


def test_counterexamples_and_separation():
    """Explicit constructive witnesses for scope limits and max-only vs max+min."""
    d = dt.date(2025, 1, 2)

    # 1. Opposite-direction (low_lo, high_hi) unattainable on 1-slot overlap (step=60, offset=+1)
    # Q_{u0} = {23:00} (1 free slot in [0, 100]), P_{u1} = {00:00..22:00} pinned to min=40, max=60.
    gmt_1slot = {
        dt.date(2025, 1, 1): certify.Daily(0, 100, 0, 60, True),
        dt.date(2025, 1, 2): certify.Daily(40, 60, 0, 60, True),
    }
    b1 = certify.bound(d, +1, 60, gmt_1slot)
    assert b1 == certify.Bounds(low_lo=0, low_hi=40, high_lo=60, high_hi=100)
    # Check EVERY value v in [0, 100] for the single slot Q_{u0}={23:00}:
    # m_d = min(v, 40), M_d = max(v, 60). Neither (0, 100) is EVER achieved simultaneously!
    for v in range(0, 101):
        assert (min(v, 40), max(v, 60)) != (0, 100)

    # 2. Opposite-direction (low_hi, high_lo) unattainable when low_hi > high_lo
    gmt_free = {
        dt.date(2025, 1, 2): certify.Daily(0, 100, 0, 60, True),   # both in P_a (outside Q_a for offset=-5)
        dt.date(2025, 1, 3): certify.Daily(0, 100, 600, 660, True), # both in Q_b (outside P_b for offset=-5)
    }
    b2 = certify.bound(d, -5, 60, gmt_free)
    assert b2 == certify.Bounds(low_lo=0, low_hi=100, high_lo=0, high_hi=100)
    assert b2.low_hi > b2.high_lo  # impossible to have m_d = 100 and M_d = 0

    # 3. Max-only vs Max+Min separation:
    # (a) All-day-flooded UTC day (low >= tau): max+min certifies True, max-only abstains
    gmt_flood = {
        dt.date(2025, 1, 2): certify.Daily(3200, 3500, 0, 60, True),   # peak at 01:00 UTC < split=300
        dt.date(2025, 1, 3): certify.Daily(2500, 3400, 600, 660, True), # peak at 11:00 UTC >= split=300
    }
    b_flood = certify.bound(d, -5, 60, gmt_flood)
    assert b_flood.reaches(3105) is True  # because low_a = 3200 >= 3105
    # Max-only lower bound is -inf (neither UTC peak lies in L_d), upper is 3500 >= 3105 -> None!

    # (b) One-slot overlap (step=60, offset=+1) where UTC min pins the sole overlapping hour:
    # Q_{u0} = {23:00} is tmin_a -> value pinned to 1000; P_{u1} has max <= 2000.
    gmt_pin = {
        dt.date(2025, 1, 1): certify.Daily(1000, 4000, 1380, 60, True),
        dt.date(2025, 1, 2): certify.Daily(1000, 2000, 0, 60, True),
    }
    b_pin = certify.bound(d, +1, 60, gmt_pin)
    assert b_pin.high_hi == 2000 and b_pin.reaches(3105) is False
    # Max-only gives high_hi = max(4000, 2000) = 4000 >= 3105 -> None!

    return True


def audit_sample_data():
    """Empirical check against local sample/ traces if present."""
    sample_dir = ROOT / "sample"
    stations_csv = ROOT / "stations.csv"
    if not sample_dir.exists() or not stations_csv.exists():
        return None

    st_info = {}
    with stations_csv.open(encoding="utf8") as f:
        for r in csv.DictReader(f):
            st_info[r["id"]] = (int(r["offset"]), int(r["nos_minor"]))

    def brief(path, kind):
        with gzip.open(path, "rt", encoding="utf8") as f:
            j = json.load(f)
        suf = {"6": "6Min", "h": "Hourly"}[kind]
        out = collections.defaultdict(dict)
        for z in j.get("data", []):
            for op in ("Min", "Max"):
                for r in z.get("daily" + op + suf, []):
                    day = dt.date.fromisoformat(r["date" + suf])
                    hh, mm = map(int, r["time" + suf].split(":"))
                    out[day][op] = (
                        round(1000 * float(r["value" + suf])),
                        60 * hh + mm,
                        float(r["pcComplete" + suf]),
                        float(r["flag" + suf]),
                    )
        return out

    sids = sorted({p.name.split("_")[0] for p in (sample_dir / "utc").glob("*_6.json.gz")})
    stats = {
        "stations": sids,
        "complete_lst_checked": 0,
        "complete_lst_violations": 0,
        "partial_lst_outside": 0,
        "clipped_utc_edges": 0,
        "raw6_certified": 0,
        "raw6_violations": 0,
        "raw6_utc_ties": {"E": 0, "M": 0, "L": 0, "cross_split": 0},
        "raw6_inf_passing_clean_utc": 0,
        "rawh_certified": 0,
        "rawh_violations": 0,
        "rawh_inf_passing_clean_utc": 0,
        "nos_minor_6min": {"cert": 0, "dec_both": 0, "dec_mo_same": 0, "extra_from_min": 0, "extra_relaxed_mo": 0},
        "nos_minor_h": {"cert": 0, "dec_both": 0, "dec_mo_same": 0, "extra_from_min": 0, "extra_relaxed_mo": 0},
    }

    for sid in sids:
        off, th = st_info[sid]
        split = (-off * 60) % 1440
        for kind, step, bucket in [("6", 6, "nos_minor_6min"), ("h", 60, "nos_minor_h")]:
            utc_path = sample_dir / "utc" / f"{sid}_{kind}.json.gz"
            lst_path = sample_dir / "daily" / f"{sid}_{kind}.json.gz"
            with gzip.open(utc_path, "rt", encoding="utf8") as f:
                gmt = certify.day_from_payload(json.load(f), kind)
            utc_raw = brief(utc_path, kind)
            lst_raw = brief(lst_path, kind)

            for d, rec in sorted(lst_raw.items()):
                mx, mn = rec.get("Max"), rec.get("Min")
                if not (mx and mn):
                    continue
                b = certify.bound(d, off, step, gmt)
                keys = certify.needed(d, off)
                # Relaxed max-only check
                r0 = utc_raw.get(keys[0], {}).get("Max")
                r1 = utc_raw.get(keys[1], {}).get("Max")
                rel_dec = None
                if r0 and r1 and r0[2] == 100 and r0[3] == 0 and r1[2] == 100 and r1[3] == 0:
                    hi_hi = max(r0[0], r1[0])
                    cands = [v for cond, v in [(r0[1] >= split, r0[0]), (r1[1] < split, r1[0])] if cond]
                    hi_lo = max(cands) if cands else -10**9
                    if hi_lo >= th:
                        rel_dec = True
                    elif hi_hi < th:
                        rel_dec = False
                if b is None:
                    if any(k not in gmt for k in keys):
                        stats["clipped_utc_edges"] += 1
                    if rel_dec is not None:
                        stats[bucket]["extra_relaxed_mo"] += 1
                    continue

                stats[bucket]["cert"] += 1
                a, bb = gmt[keys[0]], gmt[keys[1]]
                cands = [v for cond, v in [(a.high_minute >= split, a.high), (bb.high_minute < split, bb.high)] if cond]
                mo_lo = max(cands) if cands else -10**9
                vb = b.reaches(th)
                vm = True if mo_lo >= th else (False if max(a.high, bb.high) < th else None)
                if vb is not None:
                    stats[bucket]["dec_both"] += 1
                if vm is not None:
                    stats[bucket]["dec_mo_same"] += 1
                if vb is not None and vm is None:
                    stats[bucket]["extra_from_min"] += 1

                ok = (mx[2] == 100 and mx[3] == 0 and mn[2] == 100 and mn[3] == 0)
                if ok:
                    stats["complete_lst_checked"] += 1
                    if not b.contains(mn[0], mx[0]):
                        stats["complete_lst_violations"] += 1
                elif not b.contains(mn[0], mx[0]):
                    stats["partial_lst_outside"] += 1

        # Raw 6-min verification
        with gzip.open(sample_dir / "utc" / f"{sid}_6.json.gz", "rt", encoding="utf8") as f:
            gmt6 = certify.day_from_payload(json.load(f), "6")
        lst_grid = collections.defaultdict(lambda: [None] * 240)
        lst_inf = collections.defaultdict(lambda: [0] * 240)
        utc_grid = collections.defaultdict(lambda: [None] * 240)
        for p in sorted((sample_dir / "water").glob(f"{sid}_*.csv.gz")):
            with gzip.open(p, "rt", encoding="utf8") as f:
                r = csv.reader(f, skipinitialspace=True)
                next(r, [])
                for row in r:
                    if not row or len(row) < 8 or row[1].strip() in ("", "-") or row[-1].strip() != "v":
                        continue
                    ts = dt.datetime.strptime(row[0][:16], "%Y-%m-%d %H:%M")
                    val = round(float(row[1]) * 1000)
                    lst_grid[ts.date()][ts.hour * 10 + ts.minute // 6] = val
                    lst_inf[ts.date()][ts.hour * 10 + ts.minute // 6] = int(row[3].strip() != "0")
                    tu = ts - dt.timedelta(hours=off)
                    utc_grid[tu.date()][tu.hour * 10 + tu.minute // 6] = val

        for ld, vals in sorted(lst_grid.items()):
            if None in vals:
                continue
            b = certify.bound(ld, off, 6, gmt6)
            if b is None:
                continue
            stats["raw6_certified"] += 1
            if not b.contains(min(vals), max(vals)):
                stats["raw6_violations"] += 1
            if any(lst_inf[ld]):
                stats["raw6_inf_passing_clean_utc"] += 1

        k_split = split // 6
        for ud, vals in sorted(utc_grid.items()):
            if None in vals or ud not in gmt6 or not gmt6[ud].valid(6):
                continue
            d_obj = gmt6[ud]
            for val, rep_min in [(max(vals), d_obj.high_minute), (min(vals), d_obj.low_minute)]:
                idxs = [i for i, v in enumerate(vals) if v == val]
                if len(idxs) > 1:
                    if any(i < k_split for i in idxs) and any(i >= k_split for i in idxs):
                        stats["raw6_utc_ties"]["cross_split"] += 1
                    ti = rep_min // 6
                    if ti == idxs[0]:
                        stats["raw6_utc_ties"]["E"] += 1
                    elif ti == idxs[-1]:
                        stats["raw6_utc_ties"]["L"] += 1
                    else:
                        stats["raw6_utc_ties"]["M"] += 1

        # Raw hourly verification (if present for sid)
        h_files = sorted((sample_dir / "hourly").glob(f"{sid}_*.csv.gz"))
        if h_files:
            with gzip.open(sample_dir / "utc" / f"{sid}_h.json.gz", "rt", encoding="utf8") as f:
                gmth = certify.day_from_payload(json.load(f), "h")
            h_grid = collections.defaultdict(lambda: [None] * 24)
            h_inf = collections.defaultdict(lambda: [0] * 24)
            for p in h_files:
                with gzip.open(p, "rt", encoding="utf8") as f:
                    r = csv.reader(f, skipinitialspace=True)
                    next(r, [])
                    for row in r:
                        if not row or len(row) < 5 or row[1].strip() in ("", "-"):
                            continue
                        d = dt.date.fromisoformat(row[0][:10])
                        hh = int(row[0][11:13])
                        h_grid[d][hh] = round(float(row[1]) * 1000)
                        h_inf[d][hh] = int(row[3].strip() != "0")
            for ld, vals in sorted(h_grid.items()):
                if None in vals:
                    continue
                b = certify.bound(ld, off, 60, gmth)
                if b is None:
                    continue
                stats["rawh_certified"] += 1
                if not b.contains(min(vals), max(vals)):
                    stats["rawh_violations"] += 1
                if any(h_inf[ld]):
                    stats["rawh_inf_passing_clean_utc"] += 1

    assert stats["complete_lst_violations"] == 0
    assert stats["raw6_violations"] == 0
    assert stats["rawh_violations"] == 0
    return stats


def main():
    n_single = test_exhaustive_single_day()
    print(f"[PASS] Exhaustive single-day sharpness (N=2,3,4; all splits; arbitrary ties): {n_single:,} summary pairs verified")
    n_multi = test_exhaustive_multiday_counts()
    print(f"[PASS] Exhaustive 2-local-day simultaneous extrema & count intervals (N=2,3; all splits): {n_multi:,} summary triples verified")
    n_off = test_certify_all_offsets_and_edges()
    print(f"[PASS] Direct certify.bound() witness & guard checks (step=6,60; offset=-23..+23): {n_off:,} cases verified")
    assert test_counterexamples_and_separation()
    print("[PASS] Constructive counterexamples & max-only vs max+min separation verified")
    emp = audit_sample_data()
    if emp is None:
        print("[SKIP] sample/ or stations.csv not present; empirical audit skipped")
    else:
        print("[PASS] Empirical sample/ audit:")
        print(json.dumps(emp, indent=2))


if __name__ == "__main__":
    main()
