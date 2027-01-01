#!/usr/bin/env python3
"""开源软件 gettext 译文修改建议双序盲测研究数据包独立复核器（重命名为 verify.py 运行）。

用途说明：
    本脚本仅依赖 Python 3.11+ 标准库，全程只读、不写入任何文件、不联网、
    不使用 exec/eval。用于在研究数据包目录内，将最小脱敏导出文件
    `votes.csv` 与 `controls.csv` 独立重算后的全部统计对象，与 `summary.json`
    做逐字段精确类型与键值比对，并执行脱敏卫生检查（修复旧版
    `verify_checked.py` 误拦截合法印尼语代码 `id` 的问题：仅在合法分组路径
    `$.by_locale` 下且值为完整非负整数统计桶时放行键名 `id`，其余路径及全部
    禁用键与敏感字符串模式均严格拦截）。

示例命令：
    # 在包含 votes.csv、controls.csv、summary.json 的研究目录内直接运行
    python3 verify.py

    # 或显式指定研究数据包目录
    python3 verify.py --dir /path/to/study_package

示例输出（通过）：
    PASS: Verified 2583 vote rows (2583 complete, 0 incomplete), 582 controls, 6 projects, 32 locales (including 'id'), 89 project-locale cells, 200/200 valid jobs.
    STUDY_NOTICE: BLIND_AI_PREFERENCE_EXPERIMENT_NOT_GROUND_TRUTH (same_model_bias_warning=True, adoption_or_human_validation_implied=False; not ground truth and does not imply human validation or upstream adoption).
    OUTCOMES: fix_both=2499/2583 (96.7%), target_both=4, equal_both=1, both_wrong_both=0, uncertain_both=36; agreed=2540/2583 (98.3%), position_sensitive=43/2583 (1.7%, pure_flips=2, ab_skew=-0.0026).
    PREREG_CONTROL_ALERT: TRIGGERED - A=A identical-text controls non_equal=219/582 (37.63% > 5.0% pre-registered threshold).
    CONTROL_NUANCE: Directional A/B picks on A=A controls=0/582 (A=0, B=0); non_equal breakdown: both_wrong=216 (same_target=215/287 [74.9%], same_fix=1/295 [0.3%]), uncertain=3 (same_target=0, same_fix=3). Because the judge rubric defines 'equal' only when both texts are accurate and 'both_wrong' when both are materially flawed, this alert reflects pre-registered metric/rubric mismatch rather than a 37.63% directional misjudgment rate (same-model bias still applies).

示例输出（失败，退出码 1）：
    FAIL: Forbidden key 'id' in summary.json at $.id
    FAIL: Re-derived statistics do not match summary.json: $.outcomes.fix_both: 2498 != 2499

局限性与边界说明：
    1. 本脚本仅验证公开数据包内部的 CSV 合法性、统计重算一致性、精确 JSON
       结构契约与脱敏卫生规则；无法核查未公开的原文、译文、提示词、模型名
       或外部作业日志（对 `jobs` 字段仅执行结构与计数自洽性校验）。
    2. 输出 `PASS` 仅表示公开统计结果与脱敏约束自洽，绝不意味着 AI 偏好构成
       真值，不能消除同模型/同系模型偏好，亦不暗示人类核验、正确性背书或
       上游采纳。
    3. 忠实保留预注册 5% 同文对照非 `equal` 警戒线触发提示及评分细则语义说明，
       不进行统计显著性（p 值）检验，且全程不写入任何派生文件。
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import re
import sys
from pathlib import Path
from typing import Any

SCHEMA_VERSION = 1
STUDY_LABEL = "BLIND_AI_PREFERENCE_EXPERIMENT_NOT_GROUND_TRUTH"
PREREG_CONTROL_ALERT_PCT = 5.0

VERDICTS: tuple[str, ...] = ("A", "B", "equal", "uncertain", "both_wrong")
MAPPED: tuple[str, ...] = ("target", "fix", "equal", "uncertain", "both_wrong")
NEUTRALS: tuple[str, ...] = ("equal", "uncertain", "both_wrong")
REAL_ORDERS: tuple[str, ...] = ("target_first", "fix_first")
CTRL_TYPES: tuple[str, ...] = ("same_target", "same_fix")
CTRL_PHASES: tuple[str, ...] = ("1", "2")
VOTE_PHASES: tuple[str, ...] = ("phase1", "phase2")

OUTCOMES: tuple[str, ...] = (
    "fix_both",
    "target_both",
    "equal_both",
    "both_wrong_both",
    "uncertain_both",
    "order_flip_A",
    "order_flip_B",
    "fix_once_neutral",
    "target_once_neutral",
    "mixed_neutral",
    "incomplete",
)
AGREED: tuple[str, ...] = (
    "fix_both",
    "target_both",
    "equal_both",
    "both_wrong_both",
    "uncertain_both",
)
VOTE_COLS: tuple[str, ...] = (
    "row_id",
    "project",
    "locale",
    "status",
    "phase1_order",
    "phase1_raw",
    "phase1_mapped",
    "phase2_order",
    "phase2_raw",
    "phase2_mapped",
    "outcome",
    "position_sensitive",
)
CTRL_COLS: tuple[str, ...] = (
    "row_id",
    "project",
    "locale",
    "phase",
    "control_type",
    "raw_verdict",
    "is_equal",
)
BUCKET_KEYS: tuple[str, ...] = (
    "eligible",
    "complete",
    "incomplete",
    "phase1_only",
    "phase2_only",
    "both_missing",
    "agreed",
    "position_sensitive",
    "pure_flips",
    "real_judgments",
    "choose_A",
    "choose_B",
    "controls_total",
    "controls_equal",
    "controls_non_equal",
    "fix_both",
    "target_both",
    "equal_both",
    "both_wrong_both",
    "uncertain_both",
    "order_flip_A",
    "order_flip_B",
    "fix_once_neutral",
    "target_once_neutral",
    "mixed_neutral",
)
BUCKET_KEY_SET: frozenset[str] = frozenset(BUCKET_KEYS)

TOP_LEVEL_KEYS: frozenset[str] = frozenset(
    {
        "schema_version",
        "study_label",
        "adoption_or_human_validation_implied",
        "same_model_bias_warning",
        "denominators",
        "jobs",
        "outcomes",
        "agreement_vs_sensitivity",
        "ordered_preferences",
        "controls",
        "by_project",
        "by_locale",
        "by_project_locale",
    }
)
JOBS_KEYS: frozenset[str] = frozenset(
    {
        "expected_jobs",
        "valid_jobs",
        "failed_jobs",
        "fenced_json_jobs",
        "failure_counts",
    }
)

PROJ_RE = re.compile(r"\A[A-Za-z0-9][A-Za-z0-9._-]{0,63}\Z")
LOC_RE = re.compile(r"\A[A-Za-z]{2,3}(?:[_-][A-Za-z0-9]{2,8})*(?:@[A-Za-z]{2,12})?\Z")
CAT_RE = re.compile(r"\A[a-z0-9_]{1,64}\Z")
EMAIL_RE = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
MARKER_RE = re.compile(r"\b[hmt]_[0-9a-f]{12}\b")
SHA256_RE = re.compile(r"\b[0-9a-fA-F]{64}\b")

BAD_KEYS: frozenset[str] = frozenset(
    {
        "id",
        "item_id",
        "opaque_id",
        "group",
        "key",
        "reason",
        "source",
        "target",
        "fix",
        "witness",
        "models",
        "failure_examples",
        "input_sha256",
        "prompt_bundle_sha256",
        "po",
        "domain",
        "run",
        "file",
    }
)

MAPPED_COUNT_PATHS: frozenset[tuple[str, ...]] = frozenset(
    {
        ("ordered_preferences", "mapped_verdicts"),
        ("ordered_preferences", "by_presentation_order", "target_first", "mapped"),
        ("ordered_preferences", "by_presentation_order", "fix_first", "mapped"),
    }
)
LEGAL_LOCALE_GROUP_PATH: tuple[str, ...] = ("by_locale",)
LEGAL_LOCALE_KEY_EXCEPTIONS: frozenset[str] = frozenset({"id"})


class VerificationError(ValueError):
    """Raised when any integrity, schema, hygiene, or arithmetic check fails."""


def is_nn_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def is_valid_bucket_dict(value: Any) -> bool:
    return (
        isinstance(value, dict)
        and set(value.keys()) == BUCKET_KEY_SET
        and all(is_nn_int(v) for v in value.values())
    )


def _fmt_path(path: tuple[str, ...]) -> str:
    if not path:
        return "$"
    parts = ["$"]
    for seg in path:
        parts.append(seg if seg.startswith("[") else f".{seg}")
    return "".join(parts)


def _has_disallowed_string_pattern(text: str) -> bool:
    return bool(
        EMAIL_RE.search(text)
        or MARKER_RE.search(text)
        or SHA256_RE.search(text)
        or "/" in text
        or "\\" in text
        or "\n" in text
        or "\r" in text
        or "\x00" in text
    )


def map_v(raw: str, order: str) -> str:
    if raw in NEUTRALS:
        return raw
    if order == "target_first":
        return "target" if raw == "A" else "fix"
    if order == "fix_first":
        return "fix" if raw == "A" else "target"
    raise VerificationError(f"Unknown presentation order: {order!r}")


def classify(o1: str, r1: str, o2: str, r2: str) -> tuple[str, str, str, bool]:
    m1, m2 = map_v(r1, o1), map_v(r2, o2)
    if m1 == m2:
        out = f"{m1}_both"
    elif r1 == "A" and r2 == "A":
        out = "order_flip_A"
    elif r1 == "B" and r2 == "B":
        out = "order_flip_B"
    elif "fix" in (m1, m2):
        out = "fix_once_neutral"
    elif "target" in (m1, m2):
        out = "target_once_neutral"
    else:
        out = "mixed_neutral"
    return out, m1, m2, m1 != m2


def check_hygiene(obj: Any, path: tuple[str, ...] = ()) -> None:
    if isinstance(obj, dict):
        if path in MAPPED_COUNT_PATHS and set(obj.keys()) != set(MAPPED):
            raise VerificationError(
                f"Mapped verdict count keys mismatch at {_fmt_path(path)}"
            )
        for k, v in obj.items():
            if not isinstance(k, str):
                raise VerificationError(f"Non-string key {k!r} at {_fmt_path(path)}")
            if k in BAD_KEYS:
                allow_mapped = (
                    k in ("target", "fix")
                    and path in MAPPED_COUNT_PATHS
                    and is_nn_int(v)
                )
                allow_locale = (
                    k in LEGAL_LOCALE_KEY_EXCEPTIONS
                    and path == LEGAL_LOCALE_GROUP_PATH
                    and is_valid_bucket_dict(v)
                )
                if not (allow_mapped or allow_locale):
                    raise VerificationError(
                        f"Forbidden key {k!r} in summary.json at {_fmt_path(path + (k,))}"
                    )
            check_hygiene(k, path)
            check_hygiene(v, path + (k,))
    elif isinstance(obj, list):
        for i, item in enumerate(obj):
            check_hygiene(item, path + (f"[{i}]",))
    elif isinstance(obj, str):
        if _has_disallowed_string_pattern(obj):
            raise VerificationError(
                f"Disallowed string pattern in summary.json at {_fmt_path(path)}: {obj!r}"
            )


def strict_diff(exp: Any, act: Any, path: str = "$") -> str | None:
    if type(exp) is not type(act):
        return f"{path}: type {type(act).__name__} != {type(exp).__name__}"
    if isinstance(exp, dict):
        miss = sorted(set(exp.keys()) - set(act.keys()))
        extra = sorted(set(act.keys()) - set(exp.keys()))
        if miss or extra:
            return f"{path}: keys missing={miss} extra={extra}"
        for k in exp:
            if (diff := strict_diff(exp[k], act[k], f"{path}.{k}")) is not None:
                return diff
        return None
    if isinstance(exp, list):
        if len(exp) != len(act):
            return f"{path}: len {len(act)} != {len(exp)}"
        for i, (e, a) in enumerate(zip(exp, act)):
            if (diff := strict_diff(e, a, f"{path}[{i}]")) is not None:
                return diff
        return None
    if isinstance(exp, float):
        if not (math.isfinite(exp) and math.isfinite(act)):
            return f"{path}: non-finite float {act!r} vs {exp!r}"
        return None if exp == act else f"{path}: {act!r} != {exp!r}"
    return None if exp == act else f"{path}: {act!r} != {exp!r}"


def _no_duplicate_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in pairs:
        if k in out:
            raise VerificationError(f"summary.json contains duplicate JSON key: {k!r}")
        out[k] = v
    return out


def _reject_json_constant(token: str) -> Any:
    raise VerificationError(f"summary.json contains non-standard JSON constant: {token!r}")


def load_summary_checked(path: Path) -> dict[str, Any]:
    if not path.is_file():
        raise VerificationError(f"Missing required file: {path.name}")
    raw = path.read_text(encoding="utf-8")
    obj = json.loads(
        raw,
        object_pairs_hook=_no_duplicate_keys,
        parse_constant=_reject_json_constant,
    )
    if not isinstance(obj, dict):
        raise VerificationError("summary.json root must be a JSON object")
    return obj


def read_csv_checked(path: Path, cols: tuple[str, ...]) -> list[dict[str, str]]:
    if not path.is_file():
        raise VerificationError(f"Missing required file: {path.name}")
    with path.open(encoding="utf-8", newline="") as fh:
        rdr = csv.DictReader(fh)
        if tuple(rdr.fieldnames or ()) != cols:
            raise VerificationError(
                f"{path.name}: header mismatch (got {rdr.fieldnames!r}, expected {list(cols)!r})"
            )
        rows = list(rdr)
    for i, r in enumerate(rows, 1):
        if None in r or any(v is None for v in r.values()) or r["row_id"] != str(i):
            raise VerificationError(f"{path.name}: invalid row structure or row_id at line {i + 1}")
        proj, loc = r["project"], r["locale"]
        if (
            not PROJ_RE.fullmatch(proj)
            or ".." in proj
            or not LOC_RE.fullmatch(loc)
            or _has_disallowed_string_pattern(proj)
            or _has_disallowed_string_pattern(loc)
        ):
            raise VerificationError(
                f"{path.name}: invalid project/locale ({proj!r}, {loc!r}) at row {i}"
            )
    return rows


def new_bucket() -> dict[str, int]:
    return {k: 0 for k in BUCKET_KEYS}


def _validate_jobs(
    summary: dict[str, Any],
    votes_len: int,
    ctrls_len: int,
    incomplete_rows: int,
) -> dict[str, Any]:
    miss = sorted(TOP_LEVEL_KEYS - set(summary.keys()))
    extra = sorted(set(summary.keys()) - TOP_LEVEL_KEYS)
    if miss or extra:
        raise VerificationError(
            f"summary.json top-level schema mismatch: missing={miss} extra={extra}"
        )
    jobs = summary["jobs"]
    if not isinstance(jobs, dict):
        raise VerificationError("summary.json: 'jobs' must be a JSON object")
    j_miss = sorted(JOBS_KEYS - set(jobs.keys()))
    j_extra = sorted(set(jobs.keys()) - JOBS_KEYS)
    if j_miss or j_extra:
        raise VerificationError(
            f"summary.json: 'jobs' keys mismatch: missing={j_miss} extra={j_extra}"
        )
    fc = jobs["failure_counts"]
    if not isinstance(fc, dict):
        raise VerificationError("summary.json: 'jobs.failure_counts' must be a JSON object")
    for k in ("expected_jobs", "valid_jobs", "failed_jobs", "fenced_json_jobs"):
        if not is_nn_int(jobs[k]):
            raise VerificationError(f"summary.json: 'jobs.{k}' must be a non-negative integer")
    if jobs["valid_jobs"] + jobs["failed_jobs"] != jobs["expected_jobs"]:
        raise VerificationError("summary.json: valid_jobs + failed_jobs != expected_jobs")
    if jobs["fenced_json_jobs"] > jobs["valid_jobs"]:
        raise VerificationError("summary.json: fenced_json_jobs > valid_jobs")
    for fk, fv in fc.items():
        if not (isinstance(fk, str) and CAT_RE.fullmatch(fk) and fk not in BAD_KEYS and is_nn_int(fv)):
            raise VerificationError(
                f"summary.json: invalid entry in jobs.failure_counts: {fk!r}: {fv!r}"
            )
    if sum(fc.values()) != jobs["failed_jobs"]:
        raise VerificationError("summary.json: sum(failure_counts) != failed_jobs")
    if jobs["failed_jobs"] == 0 and incomplete_rows != 0:
        raise VerificationError("Incomplete vote rows present despite failed_jobs == 0")
    if (votes_len > 0 or ctrls_len > 0) and jobs["valid_jobs"] == 0:
        raise VerificationError("CSV rows present despite valid_jobs == 0")
    return {
        "expected_jobs": jobs["expected_jobs"],
        "valid_jobs": jobs["valid_jobs"],
        "failed_jobs": jobs["failed_jobs"],
        "fenced_json_jobs": jobs["fenced_json_jobs"],
        "failure_counts": dict(sorted(fc.items())),
    }


def _check_rebuilt_invariants(rebuilt: dict[str, Any]) -> None:
    d = rebuilt["denominators"]
    out_cnt = rebuilt["outcomes"]
    agr = rebuilt["agreement_vs_sensitivity"]
    op = rebuilt["ordered_preferences"]
    matrix = op["complete_order_matrix"]
    by_ord = op["by_presentation_order"]
    by_phase = op["by_phase"]
    ctrl = rebuilt["controls"]

    complete_rows = d["complete_rows"]
    incomplete_rows = d["incomplete_rows"]
    eligible_rows = d["eligible_rows"]

    if complete_rows + incomplete_rows != eligible_rows:
        raise VerificationError("Denominator invariant failed: complete + incomplete != eligible")
    if d["phase1_only_rows"] + d["phase2_only_rows"] + d["both_missing_rows"] != incomplete_rows:
        raise VerificationError("Denominator invariant failed: incomplete breakdown mismatch")
    if sum(out_cnt.values()) != eligible_rows:
        raise VerificationError("Outcome total != eligible_rows")
    if agr["agreed_rows"] + agr["position_sensitive_rows"] != complete_rows:
        raise VerificationError("Agreement + position_sensitive != complete_rows")
    if (
        agr["pure_order_flips"]
        + agr["fix_once_neutral"]
        + agr["target_once_neutral"]
        + agr["mixed_neutral"]
        != agr["position_sensitive_rows"]
    ):
        raise VerificationError("Position-sensitive breakdown mismatch")
    if sum(op["raw_verdicts"].values()) != op["real_judgments_total"]:
        raise VerificationError("Raw verdicts sum != real_judgments_total")
    if sum(op["mapped_verdicts"].values()) != op["real_judgments_total"]:
        raise VerificationError("Mapped verdicts sum != real_judgments_total")
    if by_ord["target_first"]["total"] + by_ord["fix_first"]["total"] != op["real_judgments_total"]:
        raise VerificationError("Presentation order totals != real_judgments_total")
    if by_phase["phase1"]["valid"] + by_phase["phase2"]["valid"] != op["real_judgments_total"]:
        raise VerificationError("Phase valid totals != real_judgments_total")
    for ph in VOTE_PHASES:
        if by_phase[ph]["valid"] + by_phase[ph]["missing"] != eligible_rows:
            raise VerificationError(f"Phase {ph}: valid + missing != eligible_rows")

    matrix_checks = (
        matrix["B"]["A"] == out_cnt["fix_both"],
        matrix["A"]["B"] == out_cnt["target_both"],
        matrix["equal"]["equal"] == out_cnt["equal_both"],
        matrix["both_wrong"]["both_wrong"] == out_cnt["both_wrong_both"],
        matrix["uncertain"]["uncertain"] == out_cnt["uncertain_both"],
        matrix["A"]["A"] == out_cnt["order_flip_A"],
        matrix["B"]["B"] == out_cnt["order_flip_B"],
        sum(matrix["B"][v] + matrix[v]["A"] for v in NEUTRALS) == out_cnt["fix_once_neutral"],
        sum(matrix["A"][v] + matrix[v]["B"] for v in NEUTRALS) == out_cnt["target_once_neutral"],
        sum(matrix[u][v] for u in NEUTRALS for v in NEUTRALS if u != v) == out_cnt["mixed_neutral"],
        sum(sum(row.values()) for row in matrix.values()) == complete_rows,
    )
    if not all(matrix_checks):
        raise VerificationError("Internal order-matrix / outcome invariant failed")

    for v in VERDICTS:
        row_sum = sum(matrix[v].values())
        col_sum = sum(matrix[u][v] for u in VERDICTS)
        if incomplete_rows == 0:
            if row_sum != by_ord["target_first"]["raw"][v] or col_sum != by_ord["fix_first"]["raw"][v]:
                raise VerificationError(f"Order-matrix marginal mismatch for verdict {v!r}")
        else:
            if row_sum > by_ord["target_first"]["raw"][v] or col_sum > by_ord["fix_first"]["raw"][v]:
                raise VerificationError(f"Order-matrix marginal exceeds order totals for {v!r}")

    if sum(ctrl["verdicts"].values()) != ctrl["validated_total"]:
        raise VerificationError("Controls verdict sum != validated_total")
    if ctrl["verdicts"]["equal"] + ctrl["non_equal_count"] != ctrl["validated_total"]:
        raise VerificationError("Controls equal + non_equal != validated_total")
    if sum(ctrl["by_type"][t]["total"] for t in CTRL_TYPES) != ctrl["validated_total"]:
        raise VerificationError("Controls by_type total mismatch")
    if sum(ctrl["by_phase"][p]["total"] for p in CTRL_PHASES) != ctrl["validated_total"]:
        raise VerificationError("Controls by_phase total mismatch")

    for name, groups in (
        ("by_project", list(rebuilt["by_project"].values())),
        ("by_locale", list(rebuilt["by_locale"].values())),
        ("by_project_locale", rebuilt["by_project_locale"]),
    ):
        if sum(g["eligible"] for g in groups) != eligible_rows:
            raise VerificationError(f"{name}: eligible sum mismatch")
        if sum(g["complete"] for g in groups) != complete_rows:
            raise VerificationError(f"{name}: complete sum mismatch")
        if sum(g["incomplete"] for g in groups) != incomplete_rows:
            raise VerificationError(f"{name}: incomplete sum mismatch")
        if sum(g["agreed"] for g in groups) != agr["agreed_rows"]:
            raise VerificationError(f"{name}: agreed sum mismatch")
        if sum(g["position_sensitive"] for g in groups) != agr["position_sensitive_rows"]:
            raise VerificationError(f"{name}: position_sensitive sum mismatch")
        if sum(g["real_judgments"] for g in groups) != op["real_judgments_total"]:
            raise VerificationError(f"{name}: real_judgments sum mismatch")
        if sum(g["choose_A"] for g in groups) != op["choose_A"]:
            raise VerificationError(f"{name}: choose_A sum mismatch")
        if sum(g["choose_B"] for g in groups) != op["choose_B"]:
            raise VerificationError(f"{name}: choose_B sum mismatch")
        if sum(g["controls_total"] for g in groups) != ctrl["validated_total"]:
            raise VerificationError(f"{name}: controls_total sum mismatch")
        if sum(g["controls_equal"] for g in groups) != ctrl["verdicts"]["equal"]:
            raise VerificationError(f"{name}: controls_equal sum mismatch")
        if sum(g["controls_non_equal"] for g in groups) != ctrl["non_equal_count"]:
            raise VerificationError(f"{name}: controls_non_equal sum mismatch")


def verify_dir(base: Path) -> dict[str, Any]:
    if not base.exists() or not base.is_dir():
        raise VerificationError(f"Study directory does not exist or is not a directory: {base}")

    summary = load_summary_checked(base / "summary.json")
    check_hygiene(summary)

    votes = read_csv_checked(base / "votes.csv", VOTE_COLS)
    ctrls = read_csv_checked(base / "controls.csv", CTRL_COLS)

    out_cnt = {k: 0 for k in OUTCOMES}
    raw_all = {v: 0 for v in VERDICTS}
    map_all = {m: 0 for m in MAPPED}
    by_ord = {
        o: {
            "total": 0,
            "raw": {v: 0 for v in VERDICTS},
            "mapped": {m: 0 for m in MAPPED},
        }
        for o in REAL_ORDERS
    }
    by_phase = {
        ph: {"valid": 0, "missing": 0, "raw": {v: 0 for v in VERDICTS}}
        for ph in VOTE_PHASES
    }
    matrix = {tf: {ff: 0 for ff in VERDICTS} for tf in VERDICTS}
    by_proj: dict[str, dict[str, int]] = {}
    by_loc: dict[str, dict[str, int]] = {}
    by_cell: dict[tuple[str, str], dict[str, int]] = {}
    p1_only = 0
    p2_only = 0
    both_miss = 0
    pos_tot = 0

    for r in votes:
        o1, v1, m1 = r["phase1_order"], r["phase1_raw"], r["phase1_mapped"]
        o2, v2, m2 = r["phase2_order"], r["phase2_raw"], r["phase2_mapped"]
        for o, v, m in ((o1, v1, m1), (o2, v2, m2)):
            if "missing" in (o, v, m):
                if (o, v, m) != ("missing", "missing", "missing"):
                    raise VerificationError(f"votes.csv row {r['row_id']}: partial missing phase")
            elif o not in REAL_ORDERS or v not in VERDICTS or m != map_v(v, o):
                raise VerificationError(f"votes.csv row {r['row_id']}: invalid order/raw/mapped")

        status = r["status"]
        if status == "complete":
            if v1 == "missing" or v2 == "missing" or o1 == o2:
                raise VerificationError(f"votes.csv row {r['row_id']}: invalid complete pair")
            exp_o, _, _, exp_ps = classify(o1, v1, o2, v2)
            if r["outcome"] != exp_o or r["position_sensitive"] != ("1" if exp_ps else "0"):
                raise VerificationError(f"votes.csv row {r['row_id']}: outcome/position_sensitive mismatch")
            tf_r, ff_r = (v1, v2) if o1 == "target_first" else (v2, v1)
            matrix[tf_r][ff_r] += 1
        elif status == "incomplete":
            if (v1 != "missing" and v2 != "missing") or r["outcome"] != "incomplete" or r["position_sensitive"] != "0":
                raise VerificationError(f"votes.csv row {r['row_id']}: invalid incomplete pair")
            p1_only += int(v1 != "missing")
            p2_only += int(v2 != "missing")
            both_miss += int(v1 == "missing" and v2 == "missing")
        else:
            raise VerificationError(f"votes.csv row {r['row_id']}: invalid status {status!r}")

        out_cnt[r["outcome"]] += 1
        pos_tot += int(r["position_sensitive"] == "1")
        for ph, o, v, m in (("phase1", o1, v1, m1), ("phase2", o2, v2, m2)):
            if v == "missing":
                by_phase[ph]["missing"] += 1
            else:
                by_phase[ph]["valid"] += 1
                by_phase[ph]["raw"][v] += 1
                raw_all[v] += 1
                map_all[m] += 1
                by_ord[o]["total"] += 1
                by_ord[o]["raw"][v] += 1
                by_ord[o]["mapped"][m] += 1

        proj, loc = r["project"], r["locale"]
        for b in (
            by_proj.setdefault(proj, new_bucket()),
            by_loc.setdefault(loc, new_bucket()),
            by_cell.setdefault((proj, loc), new_bucket()),
        ):
            b["eligible"] += 1
            for rv in (v1, v2):
                if rv != "missing":
                    b["real_judgments"] += 1
                    b["choose_A"] += int(rv == "A")
                    b["choose_B"] += int(rv == "B")
            if status == "complete":
                b["complete"] += 1
                b[r["outcome"]] += 1
                b["position_sensitive" if r["position_sensitive"] == "1" else "agreed"] += 1
                b["pure_flips"] += int(r["outcome"] in ("order_flip_A", "order_flip_B"))
            else:
                b["incomplete"] += 1
                if v1 != "missing":
                    b["phase1_only"] += 1
                elif v2 != "missing":
                    b["phase2_only"] += 1
                else:
                    b["both_missing"] += 1

    c_verd = {v: 0 for v in VERDICTS}
    c_type = {
        t: {"total": 0, "equal": 0, "non_equal": 0, "verdicts": {v: 0 for v in VERDICTS}}
        for t in CTRL_TYPES
    }
    c_phase = {
        ph: {"total": 0, "equal": 0, "non_equal": 0, "verdicts": {v: 0 for v in VERDICTS}}
        for ph in CTRL_PHASES
    }
    for c in ctrls:
        ph, ct, rv = c["phase"], c["control_type"], c["raw_verdict"]
        if (
            ph not in CTRL_PHASES
            or ct not in CTRL_TYPES
            or rv not in VERDICTS
            or c["is_equal"] != ("1" if rv == "equal" else "0")
        ):
            raise VerificationError(f"controls.csv row {c['row_id']}: invalid field values")
        c_verd[rv] += 1
        for grp in (c_type[ct], c_phase[ph]):
            grp["total"] += 1
            grp["verdicts"][rv] += 1
            grp["equal" if c["is_equal"] == "1" else "non_equal"] += 1
        proj, loc = c["project"], c["locale"]
        for b in (
            by_proj.setdefault(proj, new_bucket()),
            by_loc.setdefault(loc, new_bucket()),
            by_cell.setdefault((proj, loc), new_bucket()),
        ):
            b["controls_total"] += 1
            b["controls_equal" if c["is_equal"] == "1" else "controls_non_equal"] += 1

    jobs_checked = _validate_jobs(summary, len(votes), len(ctrls), out_cnt["incomplete"])

    complete_rows = len(votes) - out_cnt["incomplete"]
    ca, cb_c = raw_all["A"], raw_all["B"]
    c_tot = len(ctrls)
    c_neq = c_tot - c_verd["equal"]

    rebuilt: dict[str, Any] = {
        "schema_version": SCHEMA_VERSION,
        "study_label": STUDY_LABEL,
        "adoption_or_human_validation_implied": False,
        "same_model_bias_warning": True,
        "denominators": {
            "eligible_rows": len(votes),
            "complete_rows": complete_rows,
            "incomplete_rows": out_cnt["incomplete"],
            "phase1_only_rows": p1_only,
            "phase2_only_rows": p2_only,
            "both_missing_rows": both_miss,
            "applications_count": len(by_proj),
            "locales_count": len(by_loc),
            "project_locale_cells": len(by_cell),
            "controls_validated_total": c_tot,
        },
        "jobs": jobs_checked,
        "outcomes": out_cnt,
        "agreement_vs_sensitivity": {
            "complete_rows": complete_rows,
            "agreed_rows": sum(out_cnt[k] for k in AGREED),
            "position_sensitive_rows": pos_tot,
            "pure_order_flips": out_cnt["order_flip_A"] + out_cnt["order_flip_B"],
            "order_flip_A": out_cnt["order_flip_A"],
            "order_flip_B": out_cnt["order_flip_B"],
            "fix_once_neutral": out_cnt["fix_once_neutral"],
            "target_once_neutral": out_cnt["target_once_neutral"],
            "mixed_neutral": out_cnt["mixed_neutral"],
        },
        "ordered_preferences": {
            "real_judgments_total": sum(raw_all.values()),
            "choose_A": ca,
            "choose_B": cb_c,
            "ab_skew": round((ca - cb_c) / (ca + cb_c), 4) if (ca + cb_c) else 0.0,
            "raw_verdicts": raw_all,
            "mapped_verdicts": map_all,
            "by_presentation_order": by_ord,
            "by_phase": by_phase,
            "complete_order_matrix": matrix,
        },
        "controls": {
            "validated_total": c_tot,
            "verdicts": c_verd,
            "non_equal_count": c_neq,
            "non_equal_rate_pct": round(100.0 * c_neq / c_tot, 2) if c_tot else 0.0,
            "by_type": c_type,
            "by_phase": c_phase,
        },
        "by_project": {k: by_proj[k] for k in sorted(by_proj)},
        "by_locale": {k: by_loc[k] for k in sorted(by_loc)},
        "by_project_locale": [
            {"project": p, "locale": l, **by_cell[(p, l)]} for p, l in sorted(by_cell)
        ],
    }

    _check_rebuilt_invariants(rebuilt)
    check_hygiene(rebuilt)

    if (diff := strict_diff(rebuilt, summary)) is not None:
        raise VerificationError(f"Re-derived statistics do not match summary.json: {diff}")
    return rebuilt


def _pct(num: int, den: int) -> str:
    return f"{100.0 * num / den:.1f}%" if den else "n/a"


def format_pass_report(res: dict[str, Any]) -> list[str]:
    d = res["denominators"]
    j = res["jobs"]
    o = res["outcomes"]
    a = res["agreement_vs_sensitivity"]
    op = res["ordered_preferences"]
    c = res["controls"]
    cv = c["verdicts"]
    st = c["by_type"]["same_target"]
    sf = c["by_type"]["same_fix"]

    loc_note = " (including 'id')" if "id" in res["by_locale"] else ""
    lines = [
        (
            f"PASS: Verified {d['eligible_rows']} vote rows "
            f"({d['complete_rows']} complete, {d['incomplete_rows']} incomplete), "
            f"{d['controls_validated_total']} controls, {d['applications_count']} projects, "
            f"{d['locales_count']} locales{loc_note}, {d['project_locale_cells']} project-locale cells, "
            f"{j['valid_jobs']}/{j['expected_jobs']} valid jobs."
        ),
        (
            f"STUDY_NOTICE: {res['study_label']} "
            f"(same_model_bias_warning={res['same_model_bias_warning']}, "
            f"adoption_or_human_validation_implied={res['adoption_or_human_validation_implied']}; "
            "not ground truth and does not imply human validation or upstream adoption)."
        ),
        (
            f"OUTCOMES: fix_both={o['fix_both']}/{d['complete_rows']} ({_pct(o['fix_both'], d['complete_rows'])}), "
            f"target_both={o['target_both']}, equal_both={o['equal_both']}, "
            f"both_wrong_both={o['both_wrong_both']}, uncertain_both={o['uncertain_both']}; "
            f"agreed={a['agreed_rows']}/{d['complete_rows']} ({_pct(a['agreed_rows'], d['complete_rows'])}), "
            f"position_sensitive={a['position_sensitive_rows']}/{d['complete_rows']} "
            f"({_pct(a['position_sensitive_rows'], d['complete_rows'])}, "
            f"pure_flips={a['pure_order_flips']}, ab_skew={op['ab_skew']:.4f})."
        ),
    ]

    c_tot = c["validated_total"]
    c_neq = c["non_equal_count"]
    rate = c["non_equal_rate_pct"]
    triggered = rate > PREREG_CONTROL_ALERT_PCT
    cmp_sym = ">" if triggered else "<="
    status_tag = "TRIGGERED" if triggered else "NOT_TRIGGERED"
    lines.append(
        f"PREREG_CONTROL_ALERT: {status_tag} - A=A identical-text controls "
        f"non_equal={c_neq}/{c_tot} ({rate:.2f}% {cmp_sym} {PREREG_CONTROL_ALERT_PCT:.1f}% pre-registered threshold)."
    )

    dir_a, dir_b = cv["A"], cv["B"]
    dir_ab = dir_a + dir_b
    st_bw, sf_bw = st["verdicts"]["both_wrong"], sf["verdicts"]["both_wrong"]
    st_unc, sf_unc = st["verdicts"]["uncertain"], sf["verdicts"]["uncertain"]
    breakdown = (
        f"Directional A/B picks on A=A controls={dir_ab}/{c_tot} (A={dir_a}, B={dir_b}); "
        f"non_equal breakdown: both_wrong={cv['both_wrong']} "
        f"(same_target={st_bw}/{st['total']} [{_pct(st_bw, st['total'])}], "
        f"same_fix={sf_bw}/{sf['total']} [{_pct(sf_bw, sf['total'])}]), "
        f"uncertain={cv['uncertain']} (same_target={st_unc}, same_fix={sf_unc})."
    )
    if dir_ab == 0:
        nuance = (
            "Because the judge rubric defines 'equal' only when both texts are accurate and "
            "'both_wrong' when both are materially flawed, this alert reflects pre-registered "
            f"metric/rubric mismatch rather than a {rate:.2f}% directional misjudgment rate "
            "(same-model bias still applies)."
        )
    else:
        nuance = (
            "Nonzero directional A/B choices on identical texts indicate genuine directional "
            "inconsistency in addition to any rubric-driven 'both_wrong' verdicts "
            "(same-model bias still applies)."
        )
    lines.append(f"CONTROL_NUANCE: {breakdown} {nuance}")
    return lines


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description="Read-only stdlib verifier for public blind AI preference study exports."
    )
    ap.add_argument(
        "--dir",
        type=Path,
        default=Path(__file__).resolve().parent,
        help="Study directory containing votes.csv, controls.csv, and summary.json (default: script directory)",
    )
    args = ap.parse_args(argv)
    try:
        res = verify_dir(args.dir.resolve())
    except (VerificationError, ValueError, OSError, UnicodeDecodeError, json.JSONDecodeError, csv.Error) as exc:
        print(f"FAIL: {exc}")
        return 1
    for line in format_pass_report(res):
        print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
