#!/usr/bin/env python3
"""masked-study/verify.py — 脱敏盲审病例对照数据的独立离线核验脚本（Python 3.11+ 标准库）。"""
from __future__ import annotations
import argparse, csv, json, math, random, re
from collections import Counter
from pathlib import Path
from typing import Any

FIELDS = (
    "pair_id", "role", "project", "locale", "impact_score",
    "initial_classification", "t_classification", "c_classification", "c_support_verified",
)
ROLES, INIT_CASE, ARM_VERDICTS = frozenset({"case", "control"}), frozenset({"ERROR", "HIGH_RISK_ERROR"}), frozenset({"error", "defensible", "unclear"})
INIT_ALL = INIT_CASE | {"OK"}
PROJ_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{0,63}$")
LOC_RE = re.compile(r"^[a-z]{2,3}(?:[-_@][a-z0-9]{2,10}){0,3}$")
NUM_RE = re.compile(r"^[+-]?(?:\d+(?:\.\d+)?|\.\d+)$")

def parse_bool(v: Any) -> bool:
    if isinstance(v, bool): return v
    if isinstance(v, int) and v in (0, 1): return bool(v)
    s = str(v).strip().lower()
    if s in ("true", "1", "yes"): return True
    if s in ("false", "0", "no"): return False
    raise ValueError(f"Invalid boolean: {v!r}")

def _binom_pmf(m: int, k: int, p: float) -> float:
    if p <= 0.0: return 1.0 if k == 0 else 0.0
    if p >= 1.0: return 1.0 if k == m else 0.0
    lg = math.lgamma(m + 1) - math.lgamma(k + 1) - math.lgamma(m - k + 1)
    return math.exp(lg + k * math.log(p) + (m - k) * math.log1p(-p))

def exact_mcnemar_p(b: int, c: int) -> float:
    m = b + c
    return 1.0 if m == 0 else min(1.0, 2.0 * sum(_binom_pmf(m, i, 0.5) for i in range(min(b, c) + 1)))

def exact_matched_odds(n11: int, n10: int, n01: int, n00: int, alpha: float = 0.05) -> dict[str, Any]:
    m = n10 + n01
    or_est = None if m == 0 else (math.inf if n01 == 0 else n10 / n01)
    if m == 0:
        ci_lo = ci_hi = None
    else:
        if n10 == 0: p_lo = 0.0
        else:
            lo, hi = 0.0, n10 / m
            for _ in range(60):
                mid = (lo + hi) / 2.0
                if sum(_binom_pmf(m, i, mid) for i in range(n10, m + 1)) < alpha / 2.0: lo = mid
                else: hi = mid
            p_lo = (lo + hi) / 2.0
        if n10 == m: p_hi = 1.0
        else:
            lo, hi = n10 / m, 1.0
            for _ in range(60):
                mid = (lo + hi) / 2.0
                if sum(_binom_pmf(m, i, mid) for i in range(0, n10 + 1)) > alpha / 2.0: lo = mid
                else: hi = mid
            p_hi = (lo + hi) / 2.0
        ci_lo = 0.0 if p_lo == 0.0 else p_lo / (1.0 - p_lo)
        ci_hi = math.inf if p_hi == 1.0 else p_hi / (1.0 - p_hi)
    return {"n11": n11, "n10": n10, "n01": n01, "n00": n00, "matched_or": or_est, "or_ci_95": [ci_lo, ci_hi], "mcnemar_exact_p": exact_mcnemar_p(n10, n01)}

def validate_and_analyze(raw_rows: list[dict[str, Any]], fieldnames: list[str] | None = None) -> dict[str, Any]:
    if fieldnames is not None:
        hdr = [h.strip().lower() for h in fieldnames]
        if len(hdr) != len(FIELDS) or set(hdr) != set(FIELDS):
            raise ValueError(f"Unexpected CSV columns: {fieldnames!r}")
    by_pair: dict[int, list[dict[str, Any]]] = {}
    for raw in raw_rows:
        r = {str(k).strip().lower(): ("" if v is None else v) for k, v in raw.items()}
        if set(r.keys()) != set(FIELDS): raise ValueError("Row keys do not match closed schema")
        ps = str(r["pair_id"]).strip()
        if not ps.isdigit() or int(ps) < 1: raise ValueError(f"Invalid pair_id: {r['pair_id']!r}")
        pid = int(ps)
        role, proj, loc = str(r["role"]).strip().lower(), str(r["project"]).strip().lower(), str(r["locale"]).strip().lower()
        imp, init = str(r["impact_score"]).strip(), str(r["initial_classification"]).strip().upper()
        tv, cv, sup = str(r["t_classification"]).strip().lower(), str(r["c_classification"]).strip().lower(), parse_bool(r["c_support_verified"])
        if role not in ROLES or init not in INIT_ALL or tv not in ARM_VERDICTS or cv not in ARM_VERDICTS:
            raise ValueError(f"Closed-schema violation in pair {pid}")
        if (role == "case") != (init in INIT_CASE): raise ValueError(f"Role/initial mismatch in pair {pid}")
        if not PROJ_RE.fullmatch(proj) or ".." in proj or not LOC_RE.fullmatch(loc):
            raise ValueError(f"Unsafe project/locale in pair {pid}")
        if imp and (not NUM_RE.fullmatch(imp) or not math.isfinite(float(imp))):
            raise ValueError(f"Non-numeric impact_score in pair {pid}: {imp!r}")
        by_pair.setdefault(pid, []).append({
            "pair_id": pid, "role": role, "project": proj, "locale": loc, "impact_score": imp,
            "initial_classification": init, "t_classification": tv, "c_classification": cv, "c_support_verified": sup,
        })
    if not by_pair or sorted(by_pair.keys()) != list(range(1, len(by_pair) + 1)):
        raise ValueError("pair_id must be sequential integers starting from 1")
    pairs: list[tuple[dict[str, Any], dict[str, Any]]] = []
    for pid in range(1, len(by_pair) + 1):
        grp = by_pair[pid]
        if len(grp) != 2 or {x["role"] for x in grp} != ROLES:
            raise ValueError(f"Pair {pid} must hold exactly 1 case and 1 control")
        pairs.append((next(x for x in grp if x["role"] == "case"), next(x for x in grp if x["role"] == "control")))
    def _pair_stats(pred: Any) -> dict[str, Any]:
        c = Counter((pred(ca), pred(co)) for ca, co in pairs)
        n11, n10, n01, n00 = c[(True, True)], c[(True, False)], c[(False, True)], c[(False, False)]
        st = exact_matched_odds(n11, n10, n01, n00)
        cp, up, n = n11 + n10, n11 + n01, len(pairs)
        lo11, hi11 = max(0, cp + up - n), min(cp, up)
        st.update({"case_pos": cp, "control_pos": up, "alignment_bounds": {
            "min_overlap_or": exact_matched_odds(lo11, cp - lo11, up - lo11, n - cp - up + lo11)["matched_or"],
            "max_overlap_or": exact_matched_odds(hi11, cp - hi11, up - hi11, n - cp - up + hi11)["matched_or"],
        }})
        return st
    def _arm_tc(items: list[dict[str, Any]]) -> dict[str, Any]:
        b_mc = sum(x["t_classification"] == "error" and x["c_classification"] != "error" for x in items)
        c_mc = sum(x["t_classification"] != "error" and x["c_classification"] == "error" for x in items)
        return {
            "n": len(items), "t_error": sum(x["t_classification"] == "error" for x in items),
            "c_error": sum(x["c_classification"] == "error" for x in items),
            "both_error": sum(x["t_classification"] == "error" and x["c_classification"] == "error" for x in items),
            "both_error_supported": sum(x["t_classification"] == "error" and x["c_classification"] == "error" and x["c_support_verified"] for x in items),
            "t_error_to_c_defensible": sum(x["t_classification"] == "error" and x["c_classification"] == "defensible" for x in items),
            "t_defensible_to_c_error": sum(x["t_classification"] == "defensible" and x["c_classification"] == "error" for x in items),
            "mcnemar_tc_exact_p": exact_mcnemar_p(b_mc, c_mc),
        }
    cases, ctrls = [ca for ca, _ in pairs], [co for _, co in pairs]
    c_tc, u_tc = _arm_tc(cases), _arm_tc(ctrls)
    both_sup = lambda x: x["t_classification"] == "error" and x["c_classification"] == "error" and x["c_support_verified"]
    return {
        "pairs": len(pairs), "rows": 2 * len(pairs),
        "exact_project_matches": sum(ca["project"] == co["project"] for ca, co in pairs),
        "exact_project_locale_matches": sum(ca["project"] == co["project"] and ca["locale"] == co["locale"] for ca, co in pairs),
        "projects": dict(sorted(Counter(x["project"] for x in cases).items())),
        "source_support_true_rows": sum(x["c_support_verified"] for x in cases + ctrls),
        "cases": c_tc, "controls": u_tc,
        "discordant": {
            "t_error_to_c_defensible": c_tc["t_error_to_c_defensible"] + u_tc["t_error_to_c_defensible"],
            "t_defensible_to_c_error": c_tc["t_defensible_to_c_error"] + u_tc["t_defensible_to_c_error"],
            "first_only_not_replicated": sum(x["t_classification"] != "error" and x["c_classification"] != "error" for x in cases),
            "control_flagged_both": u_tc["both_error"],
            "three_judge_discordant_total": sum(not both_sup(x) for x in cases) + sum(x["t_classification"] == "error" or x["c_classification"] == "error" for x in ctrls),
        },
        "matched_both_error_supported": _pair_stats(both_sup),
        "matched_t_error": _pair_stats(lambda x: x["t_classification"] == "error"),
        "matched_c_error": _pair_stats(lambda x: x["c_classification"] == "error"),
    }

def _synth_pair_rows(case_pos_ids: set[int], ctrl_pos_ids: set[int], n: int = 10) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for i in range(1, n + 1):
        cv = "error" if i in case_pos_ids else "defensible"
        uv = "error" if i in ctrl_pos_ids else "defensible"
        rows.append({"pair_id": i, "role": "case", "project": "p1", "locale": "de", "impact_score": "10", "initial_classification": "ERROR", "t_classification": cv, "c_classification": cv, "c_support_verified": True})
        rows.append({"pair_id": i, "role": "control", "project": "p1", "locale": "de", "impact_score": "10", "initial_classification": "OK", "t_classification": uv, "c_classification": uv, "c_support_verified": True})
    return rows

def run_negative_controls(raw_rows: list[dict[str, Any]], base: dict[str, Any]) -> None:
    shuf = list(raw_rows); random.Random(20260418).shuffle(shuf)
    assert validate_and_analyze(shuf) == base, "Row-order invariance failed"
    mutated = [{k.upper(): (1 if k == "c_support_verified" and parse_bool(v) else (0 if k == "c_support_verified" else str(v).swapcase())) for k, v in r.items()} for r in raw_rows]
    assert validate_and_analyze(mutated) == base, "Case/boolean-int invariance failed"
    for bad_rows, bad_hdr in ((list(raw_rows) + [dict(raw_rows[0])], None), ([dict(r, source="leak") for r in raw_rows], list(FIELDS) + ["source"])):
        try:
            validate_and_analyze(bad_rows, bad_hdr)
            raise AssertionError("Negative control invalid input was accepted")
        except ValueError:
            pass
    disjoint = validate_and_analyze(_synth_pair_rows({1, 2, 3, 4, 5, 6}, {7, 8, 9, 10}))["matched_both_error_supported"]
    clustered = validate_and_analyze(_synth_pair_rows({1, 2, 3, 4, 5, 6}, {1, 2, 3, 4}))["matched_both_error_supported"]
    assert disjoint["case_pos"] == clustered["case_pos"] == 6 and disjoint["control_pos"] == clustered["control_pos"] == 4
    assert disjoint["matched_or"] == 1.5 and math.isinf(clustered["matched_or"]), "Multi-item-in-pair sensitivity check failed"
    null_st = exact_matched_odds(2, 5, 5, 8)
    assert null_st["matched_or"] == 1.0 and null_st["mcnemar_exact_p"] == 1.0, "Null negative control failed"

def _json_safe(obj: Any) -> Any:
    if isinstance(obj, float) and math.isinf(obj): return "inf"
    if isinstance(obj, dict): return {k: _json_safe(v) for k, v in obj.items()}
    if isinstance(obj, list): return [_json_safe(v) for v in obj]
    return obj

def main() -> int:
    ap = argparse.ArgumentParser(description="Verify masked-study/cases.csv and compute exact matched odds stats.")
    ap.add_argument("--csv", type=Path, default=Path(__file__).resolve().parent / "cases.csv")
    args = ap.parse_args()
    with args.csv.open("r", encoding="utf-8-sig", newline="") as fh:
        rd = csv.DictReader(fh)
        rows = list(rd)
        hdr = list(rd.fieldnames or [])
    res = validate_and_analyze(rows, hdr)
    run_negative_controls(rows, res)
    res["negative_controls_passed"] = True
    print(json.dumps(_json_safe(res), ensure_ascii=False, indent=2))
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
