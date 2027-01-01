# Independent constant-shift core extracted from the reviewer's longer audit.
# The report tailored to a partial study extract is not used.
#!/usr/bin/env python3
"""Independent stdlib audit of the global constant-shift baseline (2016-2021).

Reads only workspace-root study files:
  - development-all.csv.gz (2016-2021, non-held-out stations only)
  - stations.csv

Strictly offline, pure Python standard library, single process.
Does NOT refit ML models, use held-out stations, or touch years 2022+.
Replicates reconstruct.py's exact station-year eligibility and shift_fit grid
(k in [-20, 80] mm, equal-weight station-year MAE with (MAE, |k|, k) tie-break).
"""

from __future__ import annotations

import bisect
import csv
import gzip
import json
import math
import statistics
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEV_PATH = ROOT / "development-all.csv.gz"
STATIONS_PATH = ROOT / "stations.csv"

FIT_YEARS = (2016, 2017, 2018, 2019)
VAL_YEARS = (2020, 2021)
SHIFT_GRID = range(-20, 81)  # inclusive -20..80 mm, identical to reconstruct.py
HOLDOUT_STATES = {"PA", "DE", "NC", "AL", "TX", "OR", "WA", "PR"}


def is_eligible(year: int, days: int) -> bool:
    year_len = 366 if year % 4 == 0 else 365
    return days >= year_len * 0.90


def load_stations(path: Path) -> dict[str, dict]:
    stations = {}
    with path.open("rt", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            sid = row["id"].strip()
            stations[sid] = {
                "id": sid,
                "name": row["name"].strip(),
                "state": row["state"].strip(),
                "lat": float(row["lat"]),
                "lng": float(row["lng"]),
                "tideType": row["tideType"].strip(),
                "offset": int(row["offset"]),
                "nos_minor": int(row["nos_minor"]),
                "holdout": row["holdout"].strip() == "True",
            }
    return stations


def load_development(dev_path: Path, stations: dict[str, dict]) -> tuple[list[dict], dict]:
    """Load daily records and group into station-year records with integrity checks."""
    by_sy: dict[tuple[str, int], list[tuple[int, int, int, float, float, float, float]]] = defaultdict(list)
    audit = {
        "total_rows": 0,
        "stations_seen": set(),
        "years_seen": set(),
        "holdout_rows": 0,
        "post_2021_rows": 0,
        "pre_2016_rows": 0,
        "non_integer_mm_rows": 0,
        "truth_below_hourly_rows": 0,
        "threshold_mismatch_rows": 0,
    }

    with gzip.open(dev_path, "rt", encoding="utf-8", newline="") as f:
        for row in csv.DictReader(f):
            audit["total_rows"] += 1
            sid = row["station"].strip()
            year = int(row["date"][:4])
            audit["stations_seen"].add(sid)
            audit["years_seen"].add(year)

            st = stations[sid]
            if st["holdout"] or st["state"] in HOLDOUT_STATES:
                audit["holdout_rows"] += 1
            if year >= 2022:
                audit["post_2021_rows"] += 1
            if year < 2016:
                audit["pre_2016_rows"] += 1

            hourly_f = float(row["hourly"])
            truth_f = float(row["truth"])
            thresh_f = float(row["threshold"])
            hourly = int(round(hourly_f))
            truth = int(round(truth_f))
            thresh = int(round(thresh_f))
            if hourly != hourly_f or truth != truth_f or thresh != thresh_f:
                audit["non_integer_mm_rows"] += 1
            if truth < hourly:
                audit["truth_below_hourly_rows"] += 1
            if thresh != st["nos_minor"]:
                audit["threshold_mismatch_rows"] += 1

            spline = float(row["spline"])
            linear = float(row["linear"])
            span = float(row["span"])
            hf = float(row["hf"])

            by_sy[(sid, year)].append((hourly, truth, thresh, spline, linear, span, hf))

    assert audit["holdout_rows"] == 0, "Leakage: holdout stations found in development-all.csv.gz"
    assert audit["post_2021_rows"] == 0, "Leakage: 2022+ rows found in development-all.csv.gz"
    assert audit["pre_2016_rows"] == 0, "Unexpected pre-2016 rows"

    sy_records = []
    for (sid, year), days_list in sorted(by_sy.items()):
        st = stations[sid]
        n_days = len(days_list)
        eligible = is_eligible(year, n_days)
        actual = sum(1 for h, t, th, sp, ln, span, hf in days_list if t >= th)
        hourly_cnt = sum(1 for h, t, th, sp, ln, span, hf in days_list if h >= th)
        linear_cnt = sum(1 for h, t, th, sp, ln, span, hf in days_list if ln >= th)
        spline_cnt = sum(1 for h, t, th, sp, ln, span, hf in days_list if sp >= th)

        # Precompute shift counts and FN/FP for every k in SHIFT_GRID?
        # Even faster: store margins (th - h) and actual flags (t >= th) per day.
        margins = [th - h for h, t, th, sp, ln, span, hf in days_list]
        actual_flags = [1 if t >= th else 0 for h, t, th, sp, ln, span, hf in days_list]
        gaps = [t - h for h, t, th, sp, ln, span, hf in days_list]
        spans = [span for h, t, th, sp, ln, span, hf in days_list]
        hfs = [hf for h, t, th, sp, ln, span, hf in days_list]

        # Precompute estimate count for every k in SHIFT_GRID
        shift_counts = {}
        for k in SHIFT_GRID:
            shift_counts[k] = sum(1 for m in margins if k >= m)

        sy_records.append({
            "station": sid,
            "name": st["name"],
            "state": st["state"],
            # Regional group labels from the partial extract are intentionally omitted.
            "tideType": st["tideType"],
            "year": year,
            "days": n_days,
            "eligible": eligible,
            "actual": actual,
            "hourly": hourly_cnt,
            "linear": linear_cnt,
            "spline": spline_cnt,
            "margins": margins,
            "actual_flags": actual_flags,
            "gaps": gaps,
            "spans": spans,
            "hfs": hfs,
            "spline_flags": [1 if sp >= th else 0 for h, t, th, sp, ln, span, hf in days_list],
            "linear_flags": [1 if ln >= th else 0 for h, t, th, sp, ln, span, hf in days_list],
            "hourly_flags": [1 if h >= th else 0 for h, t, th, sp, ln, span, hf in days_list],
            "shift_counts": shift_counts,
        })

    return sy_records, audit


def fit_shift(records: list[dict], eligible_only: bool = True) -> tuple[int, float, list[tuple[int, int, float]]]:
    """Find MAE-optimal constant shift k on SHIFT_GRID with exact (MAE, |k|, k) tie-breaking.

    Returns (best_k, best_mae, curve) where curve is list of (k, sum_abs_err, mae).
    """
    subset = [r for r in records if (r["eligible"] if eligible_only else True)]
    n = len(subset)
    if n == 0:
        raise ValueError("Empty station-year set for shift_fit")
    curve = []
    best_exact = None
    best_float = None
    for k in SHIFT_GRID:
        sae = sum(abs(r["shift_counts"][k] - r["actual"]) for r in subset)
        mae = sae / n
        curve.append((k, sae, mae))
        key_exact = (sae, abs(k), k)
        key_float = (mae, abs(k), k)
        if best_exact is None or key_exact < best_exact:
            best_exact = key_exact
        if best_float is None or key_float < best_float:
            best_float = key_float
    # Verify exact integer tie-breaking matches float tie-breaking (reconstruct.py)
    if best_exact[-1] != best_float[-1]:
        raise RuntimeError(f"Float vs exact tie-break mismatch: {best_exact} vs {best_float}")
    return best_exact[-1], best_exact[0] / n, curve


def eval_shift(records: list[dict], k: int, eligible_only: bool = True) -> dict:
    subset = [r for r in records if (r["eligible"] if eligible_only else True)]
    n = len(subset)
    if n == 0:
        return {"n": 0}
    diffs = [r["shift_counts"][k] - r["actual"] for r in subset]
    obs = sum(r["actual"] for r in subset)
    est = sum(r["shift_counts"][k] for r in subset)
    days = sum(r["days"] for r in subset)
    fn = 0
    fp = 0
    for r in subset:
        for m, act in zip(r["margins"], r["actual_flags"]):
            pred = 1 if k >= m else 0
            if act == 1 and pred == 0:
                fn += 1
            elif act == 0 and pred == 1:
                fp += 1
    mae = sum(abs(d) for d in diffs) / n
    rmse = math.sqrt(sum(d * d for d in diffs) / n)
    bias = sum(diffs) / n
    brier = (fn + fp) / days
    return {
        "stations": len({r["station"] for r in subset}),
        "n": n,
        "days": days,
        "observed": obs,
        "estimated": est,
        "MAE": mae,
        "RMSE": rmse,
        "bias": bias,
        "Brier": brier,
        "FN": fn,
        "FP": fp,
        "changed_days": fn + fp,
    }


