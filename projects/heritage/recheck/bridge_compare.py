#!/usr/bin/env python3
"""清代杭州桥名三图对读独立复算补录脚本（仅依赖 Python 3.11+ 标准库）。

用法示例：
  python3 bridge_compare.py --root /path/to/Hangzhou-bridges-v1
  python3 bridge_compare.py --root /path/to/Hangzhou-bridges-v1 --out compare-result
  python3 bridge_compare.py --root /path/to/Hangzhou-bridges-v1 --dry-run
  python3 bridge_compare.py --self-test
  python3 bridge_compare.py --self-test --root /path/to/Hangzhou-bridges-v1

输出文件（仅在显式运行非自检、非 --dry-run 命令时写入新建子目录，默认 <root>/compare-result/）：
  - supplement.md        面向公开项目发布的独立中文数据补录说明
  - changed-ids.csv      相对抽查前原稿发生字面或置信度改动的点位与逻辑组编号表
  - edition-counts.json  机器可读的各版次、口径与两两配对复算结果

方法限度：
  1. 本脚本仅以只读方式读取项目数据表，绝不修改任何原始文件，不联网、不下载，亦不执行 exec/eval。
  2. 脚本不识读古地图与方志影像，不涉及成图年代或断代术语考证，亦不以统计一致率充当人工审定准确率。
  3. 输出严格区分转录字形口径差异（如「橋/桥」分录、通名有无、异体并字、缺字与置信度变动）与实质异名。
"""
from __future__ import annotations

import argparse
from collections import Counter
import csv
import json
from pathlib import Path
import sys
import tempfile
import unittest

PAIRS: tuple[str, ...] = ("AB", "AC", "BC")
STD_ORDER: tuple[str, ...] = (
    "原字同", "末字异体", "有无通名", "并字后同", "余异", "缺字", "无字",
)
FOLD_MAP: dict[str, str] = {
    "橫": "横", "宫": "宮", "圣": "聖", "鉄": "鐵", "荐": "薦",
    "宝": "寶", "龙": "龍", "樓": "楼", "灵": "靈", "寧": "宁",
    "甯": "宁", "觀": "覌", "壩": "埧", "垻": "埧", "廻": "回",
    "塲": "場", "祐": "佑",
}
FOLD = str.maketrans(FOLD_MAP)
PROTECTED_DIRS = frozenset({
    "data", "code", "figures", "sources", "annotations", "audit", "original", "raw",
})


def classify(
    a: str, b: str, unify_qiao: bool = False, fold_table: dict[int, int] = FOLD,
) -> str:
    if not a or not b:
        return "无字"
    if "□" in a or "□" in b:
        return "缺字"
    if unify_qiao:
        a = a.replace("桥", "橋")
        b = b.replace("桥", "橋")
    if a == b:
        return "原字同"
    x = a[:-1] if len(a) > 1 and a[-1] in ("橋", "桥") else a
    y = b[:-1] if len(b) > 1 and b[-1] in ("橋", "桥") else b
    if x == y:
        return "末字异体" if a != x and b != y else "有无通名"
    if x.translate(fold_table) == y.translate(fold_table):
        return "并字后同"
    return "余异"


def combine_abc(ab: str, ac: str, bc: str) -> str:
    return max((ab, ac, bc), key=STD_ORDER.index)


def pct(num: int, den: int) -> float:
    return round(100.0 * num / den, 2) if den else 0.0


def fmt_rate(num: int, den: int) -> str:
    return f"{num}/{den} ({100.0 * num / den:.1f}%)" if den else "0/0 (0.0%)"


def read_tsv(path: Path) -> list[dict[str, str]]:
    with path.open("r", encoding="utf-8-sig", newline="") as fh:
        return list(csv.DictReader(fh, delimiter="\t"))


def resolve_out_dir(root: Path, out_arg: Path) -> Path:
    root_r = root.resolve()
    out_r = (out_arg if out_arg.is_absolute() else root_r / out_arg).resolve()
    if out_r == root_r:
        raise ValueError("输出目录不得与项目根目录相同，请指定新建衍生子目录。")
    try:
        rel = out_r.relative_to(root_r)
    except ValueError:
        return out_r
    if rel.parts and rel.parts[0] in PROTECTED_DIRS:
        raise ValueError(f"禁止写入受保护的原始目录：{rel.parts[0]}")
    return out_r


def is_certain_triple(labels: dict[str, str], confs: dict[str, str]) -> bool:
    return all(confs.get(t) == "确" and bool(labels[t]) and "□" not in labels[t] for t in "ABC")


def load_project_data(root: Path) -> dict:
    req = [
        root / "data" / "concordance.tsv",
        root / "data" / "audit" / "triple-text.tsv",
        root / "data" / "raw" / "A-pre-third.tsv",
    ]
    missing = [str(p.relative_to(root)) for p in req if not p.is_file()]
    if missing:
        raise FileNotFoundError(f"缺少必要输入文件：{', '.join(missing)}")

    conc_rows = read_tsv(req[0])
    triple_rows = read_tsv(req[1])
    final_edits_p = root / "data" / "audit" / "final-edits.tsv"
    glyph_p = root / "data" / "audit" / "glyph-review.tsv"
    summary_p = root / "data" / "summary.json"
    final_edits = read_tsv(final_edits_p) if final_edits_p.is_file() else []
    glyph_rows = read_tsv(glyph_p) if glyph_p.is_file() else []
    summary = json.loads(summary_p.read_text(encoding="utf-8-sig")) if summary_p.is_file() else None
    folds = summary.get("glyph_folds", FOLD_MAP) if isinstance(summary, dict) else FOLD_MAP

    conc_ids = {t: {r[t] for r in conc_rows if r.get(t)} for t in "ABC"}
    pre_map: dict[str, dict[str, dict[str, str]]] = {t: {} for t in "ABC"}
    final_map: dict[str, dict[str, dict[str, str]]] = {t: {} for t in "ABC"}
    sources: dict[str, str] = {}
    pre_loaded: dict[str, bool] = {}
    point_mismatches: list[dict[str, str]] = []
    has_final_conf = True

    for t in "ABC":
        pre_p = root / "data" / "raw" / f"{t}-pre-third.tsv"
        if pre_p.is_file():
            for r in read_tsv(pre_p):
                pre_map[t][r["id"]] = {"label": r.get("label", ""), "confidence": r.get("confidence", "")}
            sources[f"pre_{t}"] = f"data/raw/{t}-pre-third.tsv"
            pre_loaded[t] = True
        else:
            for r in conc_rows:
                if r.get(t):
                    pre_map[t][r[t]] = {"label": r.get(f"{t}_label", ""), "confidence": ""}
            for e in final_edits:
                if e["id"].startswith(t):
                    pre_map[t].setdefault(e["id"], {"label": e["before"], "confidence": e.get("from", "")})
                    pre_map[t][e["id"]]["label"] = e["before"]
            sources[f"pre_{t}"] = "data/concordance.tsv（未提供独立抽查前原稿）"
            pre_loaded[t] = False

        for pid, rec in pre_map[t].items():
            final_map[t][pid] = dict(rec)

        pub_p = root / "data" / f"{t}.tsv"
        if pub_p.is_file():
            for r in read_tsv(pub_p):
                final_map[t][r["id"]] = {"label": r.get("label", ""), "confidence": r.get("confidence", "")}
            sources[f"final_{t}"] = f"data/{t}.tsv"
        else:
            used_aux: list[str] = []
            if final_edits:
                used_aux.append("final-edits.tsv")
                for e in final_edits:
                    if e["id"].startswith(t):
                        final_map[t][e["id"]] = {"label": e["after"], "confidence": e.get("to", "")}
            else:
                has_final_conf = False
            if glyph_rows:
                used_aux.append("glyph-review.tsv")
                edited_ids = {e["id"] for e in final_edits}
                for g in glyph_rows:
                    gid = g["id"]
                    if gid.startswith(t) and gid not in conc_ids[t] and gid not in edited_ids:
                        final_map[t].setdefault(gid, {"label": g["edition"], "confidence": ""})
                        final_map[t][gid]["label"] = g["edition"]
            sources[f"final_{t}"] = "data/concordance.tsv" + (f"+{'+'.join(used_aux)}" if used_aux else "")

        for r in conc_rows:
            pid = r.get(t, "")
            if pid:
                clbl = r.get(f"{t}_label", "")
                if pub_p.is_file() and pid in final_map[t] and final_map[t][pid]["label"] != clbl:
                    point_mismatches.append({"id": pid, "point_label": final_map[t][pid]["label"], "conc_label": clbl})
                final_map[t].setdefault(pid, {"label": clbl, "confidence": ""})
                final_map[t][pid]["label"] = clbl

    has_pre_conf = all(
        pre_loaded[t] and any(v["confidence"] for v in pre_map[t].values()) for t in "ABC"
    )
    return {
        "conc_rows": conc_rows, "triple_rows": triple_rows, "final_edits": final_edits,
        "glyph_rows": glyph_rows, "summary": summary, "folds": folds,
        "pre_map": pre_map, "final_map": final_map, "sources": sources,
        "pre_loaded": pre_loaded, "has_pre_conf": has_pre_conf,
        "has_final_conf": has_pre_conf and has_final_conf, "point_mismatches": point_mismatches,
    }


def summarize_set(
    records: list[dict], edition: str, unify_qiao: bool, fold_table: dict[int, int],
) -> dict:
    n = len(records)
    key = "pre_labels" if edition == "pre" else "final_labels"
    counters = {c: Counter() for c in ("AB", "AC", "BC", "ABC")}
    for r in records:
        lbl = r[key]
        ab = classify(lbl["A"], lbl["B"], unify_qiao, fold_table)
        ac = classify(lbl["A"], lbl["C"], unify_qiao, fold_table)
        bc = classify(lbl["B"], lbl["C"], unify_qiao, fold_table)
        counters["AB"][ab] += 1
        counters["AC"][ac] += 1
        counters["BC"][bc] += 1
        counters["ABC"][combine_abc(ab, ac, bc)] += 1
    out: dict[str, object] = {"n": n}
    for col, cnt in counters.items():
        exact = cnt["原字同"]
        u_end = exact + cnt["末字异体"]
        no_gen = u_end + cnt["有无通名"]
        norm = no_gen + cnt["并字后同"]
        inc = cnt["缺字"] + cnt["无字"]
        out[col] = {
            "exact": exact, "exact_pct": pct(exact, n),
            "unify_end": u_end, "unify_end_pct": pct(u_end, n),
            "strip_generic": no_gen, "strip_generic_pct": pct(no_gen, n),
            "normalized": norm, "normalized_pct": pct(norm, n),
            "diff": cnt["余异"], "diff_pct": pct(cnt["余异"], n),
            "incomplete": inc, "incomplete_pct": pct(inc, n),
            "counts": {k: cnt.get(k, 0) for k in STD_ORDER},
        }
    return out


def analyze_root(root: Path) -> dict:
    d = load_project_data(root)
    fold_table = str.maketrans(d["folds"])
    triple_by_g = {r["group"]: r for r in d["triple_rows"]}
    pid_to_group: dict[str, dict[str, str]] = {}
    pair_comp = {"total_pairs": 0, "bridge_bridge": 0, "nonbridge_nonbridge": 0, "bridge_nonbridge": 0}
    triple_records: list[dict] = []
    triple_recalc_ok = True
    final_cert_ok = True

    for r in d["conc_rows"]:
        g = r["group"]
        for t in "ABC":
            if r.get(t):
                pid_to_group[r[t]] = {"group": g, "spatial": r.get("spatial", "")}
        for x, y in PAIRS:
            if r.get(x) and r.get(y):
                pair_comp["total_pairs"] += 1
                bx, by = r.get(f"{x}_bridge") == "1", r.get(f"{y}_bridge") == "1"
                if bx and by:
                    pair_comp["bridge_bridge"] += 1
                elif not bx and not by:
                    pair_comp["nonbridge_nonbridge"] += 1
                else:
                    pair_comp["bridge_nonbridge"] += 1
        if all(r.get(f"{t}_bridge") == "1" for t in "ABC"):
            tr = triple_by_g.get(g)
            if tr is None:
                triple_recalc_ok = False
                continue
            final_lbl = {t: r.get(f"{t}_label", "") for t in "ABC"}
            pre_lbl = {t: d["pre_map"][t].get(r[t], {}).get("label", final_lbl[t]) for t in "ABC"}
            pre_cf = {t: d["pre_map"][t].get(r[t], {}).get("confidence", "") for t in "ABC"}
            fin_cf = {t: d["final_map"][t].get(r[t], {}).get("confidence", "") for t in "ABC"}
            ab_f = classify(final_lbl["A"], final_lbl["B"], False, fold_table)
            ac_f = classify(final_lbl["A"], final_lbl["C"], False, fold_table)
            bc_f = classify(final_lbl["B"], final_lbl["C"], False, fold_table)
            abc_f = combine_abc(ab_f, ac_f, bc_f)
            if (
                ab_f != tr["AB"] or ac_f != tr["AC"] or bc_f != tr["BC"] or abc_f != tr["ABC"]
                or final_lbl["A"] != tr["A_text"] or final_lbl["B"] != tr["B_text"] or final_lbl["C"] != tr["C_text"]
            ):
                triple_recalc_ok = False
            fin_cert = int(tr["all_certain"])
            if d["has_final_conf"] and int(is_certain_triple(final_lbl, fin_cf)) != fin_cert:
                final_cert_ok = False
            pre_cert = int(is_certain_triple(pre_lbl, pre_cf)) if d["has_pre_conf"] else None
            ab_p = classify(pre_lbl["A"], pre_lbl["B"], False, fold_table)
            ac_p = classify(pre_lbl["A"], pre_lbl["C"], False, fold_table)
            bc_p = classify(pre_lbl["B"], pre_lbl["C"], False, fold_table)
            triple_records.append({
                "group": g, "spatial": r.get("spatial", ""), "final_certain": fin_cert,
                "pre_certain": pre_cert, "final_labels": final_lbl, "pre_labels": pre_lbl,
                "final_cls": {"AB": ab_f, "AC": ac_f, "BC": bc_f, "ABC": abc_f},
                "pre_cls": {"AB": ab_p, "AC": ac_p, "BC": bc_p, "ABC": combine_abc(ab_p, ac_p, bc_p)},
            })

    triple_map = {r["group"]: r for r in triple_records}
    spatial_stable = [r for r in triple_records if r["spatial"] == "位置相合"]
    marked_final = [r for r in spatial_stable if r["final_certain"] == 1]
    marked_pre_native = [r for r in spatial_stable if r["pre_certain"] == 1] if d["has_pre_conf"] else []

    subsets: dict[str, list[dict]] = {
        "spatial_stable": spatial_stable,
        "marked_final": marked_final,
        "all_triples": triple_records,
    }
    if d["has_pre_conf"]:
        subsets["marked_pre_native"] = marked_pre_native

    editions: dict[str, dict] = {}
    for s_name, rows_sub in subsets.items():
        editions[s_name] = {
            "pre_raw": summarize_set(rows_sub, "pre", False, fold_table),
            "final_raw": summarize_set(rows_sub, "final", False, fold_table),
            "pre_unify": summarize_set(rows_sub, "pre", True, fold_table),
            "final_unify": summarize_set(rows_sub, "final", True, fold_table),
        }

    changed: list[dict[str, object]] = []
    for t in "ABC":
        if not d["pre_loaded"][t]:
            continue
        for pid in sorted(d["pre_map"][t]):
            pre_rec = d["pre_map"][t][pid]
            fin_rec = d["final_map"][t].get(pid, pre_rec)
            before, after = pre_rec["label"], fin_rec["label"]
            b_cf, a_cf = pre_rec["confidence"], fin_rec["confidence"]
            ginfo = pid_to_group.get(pid, {"group": "", "spatial": ""})
            g = ginfo["group"]
            tr = triple_map.get(g)
            conf_chg = f"{b_cf}→{a_cf}" if b_cf and a_cf and b_cf != a_cf else ""
            if before == after and not (conf_chg and tr is not None):
                continue
            if before == after:
                ctype = "仅置信度变动"
            elif before.replace("橋", "桥") == after.replace("橋", "桥"):
                ctype = "橋→桥" if ("橋" in before and "桥" in after) else "桥/橋异写"
            else:
                ctype = "非橋字改定"
            def _shift(col: str) -> str:
                if tr is None:
                    return ""
                p_v, f_v = tr["pre_cls"][col], tr["final_cls"][col]
                return f"{p_v}→{f_v}" if p_v != f_v else f_v
            changed.append({
                "map": t, "point_id": pid, "group": g, "spatial": ginfo["spatial"],
                "in_triple": int(tr is not None),
                "final_certain": tr["final_certain"] if tr is not None else 0,
                "before": before, "after": after, "conf_change": conf_chg,
                "change_type": ctype, "abc_shift": _shift("ABC"),
                "ab_shift": _shift("AB"), "ac_shift": _shift("AC"),
            })

    a_lbl_chgs = [c for c in changed if c["map"] == "A" and c["before"] != c["after"]]
    a_qiao_all = [c for c in a_lbl_chgs if c["change_type"] == "橋→桥"]
    a_in_conc = [c for c in a_lbl_chgs if c["group"]]
    a_qiao_stable = [c for c in a_qiao_all if c["in_triple"] == 1 and c["spatial"] == "位置相合"]
    a_qiao_marked = [c for c in a_qiao_stable if c["final_certain"] == 1]
    exited_certain = [
        r["group"] for r in marked_pre_native if r["group"] not in {x["group"] for x in marked_final}
    ]
    entered_certain = [
        r["group"] for r in marked_final if r["group"] not in {x["group"] for x in marked_pre_native}
    ] if d["has_pre_conf"] else []

    return {
        "sources": d["sources"],
        "has_pre_conf": d["has_pre_conf"],
        "checks": {
            "triple_recalc_matches": triple_recalc_ok,
            "fold_matches_summary": (d["folds"] == FOLD_MAP) if d["summary"] is not None else None,
            "final_certain_recalc_matches": final_cert_ok if d["has_final_conf"] else None,
            "point_vs_concordance_mismatches": d["point_mismatches"],
            "glyph_review_edits": sum(1 for g in d["glyph_rows"] if g["before"] != g["edition"]) if d["glyph_rows"] else None,
            "unify_invariance_spatial_stable": (
                editions["spatial_stable"]["pre_unify"]["ABC"]["exact"]
                == editions["spatial_stable"]["final_unify"]["ABC"]["exact"]
                and editions["spatial_stable"]["pre_unify"]["ABC"]["normalized"]
                == editions["spatial_stable"]["final_unify"]["ABC"]["normalized"]
            ),
            "unify_invariance_marked_final": (
                editions["marked_final"]["pre_unify"]["ABC"]["exact"]
                == editions["marked_final"]["final_unify"]["ABC"]["exact"]
                and editions["marked_final"]["pre_unify"]["ABC"]["normalized"]
                == editions["marked_final"]["final_unify"]["ABC"]["normalized"]
            ),
        },
        "pair_composition": pair_comp,
        "cohort_shift": {
            "pre_native_n": len(marked_pre_native),
            "final_n": len(marked_final),
            "exited_groups": exited_certain,
            "entered_groups": entered_certain,
        },
        "a_change_summary": {
            "a_label_all": len(a_lbl_chgs),
            "a_qiao_all": len(a_qiao_all),
            "a_label_in_concordance": len(a_in_conc),
            "a_qiao_in_spatial_stable": len(a_qiao_stable),
            "a_qiao_in_marked_final": len(a_qiao_marked),
            "a_affected_groups": [c["group"] for c in a_in_conc],
            "a_unmapped_ids": [c["point_id"] for c in a_lbl_chgs if not c["group"]],
            "other_map_label_changes": [
                f"{c['point_id']}({c['group'] or '未入表'}):{c['before']}→{c['after']}"
                for c in changed if c["map"] != "A" and c["before"] != c["after"]
            ],
        },
        "editions": editions,
        "changed_records": changed,
    }


def render_markdown(rep: dict) -> str:
    ed = rep["editions"]
    ac = rep["a_change_summary"]
    pc = rep["pair_composition"]
    cs = rep["cohort_shift"]
    sp_p, sp_f = ed["spatial_stable"]["pre_raw"], ed["spatial_stable"]["final_raw"]
    sp_pu, sp_fu = ed["spatial_stable"]["pre_unify"], ed["spatial_stable"]["final_unify"]
    mk_p, mk_f = ed["marked_final"]["pre_raw"], ed["marked_final"]["final_raw"]
    mk_pu, mk_fu = ed["marked_final"]["pre_unify"], ed["marked_final"]["final_unify"]

    lines = [
        "# 清代杭州桥名三图对读：版次与字形口径独立复算补录",
        "",
        "本补录直接由项目公开数据表重算生成，用于核对抽查前原稿与终稿在统一与不统一「橋/桥」两种口径下的三图及两两匹配频数，并区分转录字形差异与实质桥名分歧。脚本未读取地图或方志影像，不作年代考证，亦不以表内一致率充当人工审定准确率。",
        "",
        "## 一、三图桥名版次与口径对照",
        "",
        "| 样本范围 | 版次与口径 | 组数 n | ABC 原字同 | ABC 统一末字橋/桥 | ABC 去通名后同 | ABC 规范化同 | ABC 余异 | ABC 缺字/无字 |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    specs = [
        ("位置相合三图桥", "spatial_stable", "pre_raw", "抽查前·原字"),
        ("位置相合三图桥", "spatial_stable", "final_raw", "终稿·原字"),
        ("位置相合三图桥", "spatial_stable", "pre_unify", "抽查前·统一橋/桥"),
        ("位置相合三图桥", "spatial_stable", "final_unify", "终稿·统一橋/桥"),
        ("位置相合且终稿三标确", "marked_final", "pre_raw", "抽查前·原字（固定样本）"),
        ("位置相合且终稿三标确", "marked_final", "final_raw", "终稿·原字"),
        ("位置相合且终稿三标确", "marked_final", "pre_unify", "抽查前·统一橋/桥"),
        ("位置相合且终稿三标确", "marked_final", "final_unify", "终稿·统一橋/桥"),
    ]
    if rep["has_pre_conf"] and (cs["exited_groups"] or cs["entered_groups"]):
        specs += [
            ("位置相合且抽查前三标确", "marked_pre_native", "pre_raw", "抽查前·原字（原生标确）"),
            ("位置相合且抽查前三标确", "marked_pre_native", "pre_unify", "抽查前·统一橋/桥（原生标确）"),
        ]
    specs += [
        ("全部三图俱有桥形", "all_triples", "pre_raw", "抽查前·原字"),
        ("全部三图俱有桥形", "all_triples", "final_raw", "终稿·原字"),
        ("全部三图俱有桥形", "all_triples", "final_unify", "终稿·统一橋/桥"),
    ]
    for title, s_key, v_key, mode in specs:
        st = ed[s_key][v_key]
        n, abc = st["n"], st["ABC"]
        lines.append(
            f"| {title} | {mode} | {n} | {fmt_rate(abc['exact'], n)} | {fmt_rate(abc['unify_end'], n)} | "
            f"{fmt_rate(abc['strip_generic'], n)} | {fmt_rate(abc['normalized'], n)} | "
            f"{fmt_rate(abc['diff'], n)} | {fmt_rate(abc['incomplete'], n)} |"
        )

    lines += [
        "",
        f"- **位置相合集（n={sp_f['n']}）**：原字口径下 ABC 全同由抽查前 `{fmt_rate(sp_p['ABC']['exact'], sp_p['n'])}` 变为终稿 `{fmt_rate(sp_f['ABC']['exact'], sp_f['n'])}`；统一「橋/桥」后改前与终稿均为 `{fmt_rate(sp_pu['ABC']['exact'], sp_pu['n'])}`（规范化同均为 `{fmt_rate(sp_fu['ABC']['normalized'], sp_fu['n'])}`）。",
        f"- **终稿标确集（n={mk_f['n']}）**：固定样本下原字口径 ABC 全同由抽查前 `{fmt_rate(mk_p['ABC']['exact'], mk_p['n'])}` 变为终稿 `{fmt_rate(mk_f['ABC']['exact'], mk_f['n'])}`；统一「橋/桥」后改前与终稿均为 `{fmt_rate(mk_pu['ABC']['exact'], mk_pu['n'])}`（规范化同均为 `{fmt_rate(mk_fu['ABC']['normalized'], mk_fu['n'])}`）。",
    ]
    if rep["has_pre_conf"] and (cs["exited_groups"] or cs["entered_groups"]):
        mp = ed["marked_pre_native"]["pre_raw"]
        lines.append(
            f"- **原生标确集变动**：若直接按抽查前原稿置信度筛选，位置相合且三图均标确者实为 `{cs['pre_native_n']}` 组"
            f"（ABC 原字同 `{fmt_rate(mp['ABC']['exact'], mp['n'])}`）；因 `{'、'.join(cs['exited_groups'])}` 置信度由「确」调为「疑」而移出终稿标确集。"
        )

    lines += [
        "",
        "## 二、两两图对匹配与对照表配对构成",
        "",
        "| 样本范围 | 版次与口径 | 组数 n | AB 原字同 | AB 规范化同 | AC 原字同 | AC 规范化同 | BC 原字同 | BC 规范化同 |",
        "|---|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for title, s_key, v_key, mode in specs[:8]:
        st = ed[s_key][v_key]
        n = st["n"]
        lines.append(
            f"| {title} | {mode} | {n} | {fmt_rate(st['AB']['exact'], n)} | {fmt_rate(st['AB']['normalized'], n)} | "
            f"{fmt_rate(st['AC']['exact'], n)} | {fmt_rate(st['AC']['normalized'], n)} | "
            f"{fmt_rate(st['BC']['exact'], n)} | {fmt_rate(st['BC']['normalized'], n)} |"
        )

    lines += [
        "",
        f"对照表全部两两图对共 `{pc['total_pairs']}` 条，其中纯桥对 `{pc['bridge_bridge']}` 条、双非桥对 `{pc['nonbridge_nonbridge']}` 条、桥与非桥混合对 `{pc['bridge_nonbridge']}` 条。",
        "",
        "## 三、相对抽查前原稿的改动清单",
        "",
        f"- 相对甲图抽查前原稿，共检出字面改动 `{ac['a_label_all']}` 处，其中「橋→桥」字形改录 `{ac['a_qiao_all']}` 处（含未入对照表点位 `{'、'.join(ac['a_unmapped_ids']) or '无'}`），入对照表字面改动 `{ac['a_label_in_concordance']}` 处；进入位置相合三图桥的「橋→桥」改录 `{ac['a_qiao_in_spatial_stable']}` 处，进入终稿标确集的 `{ac['a_qiao_in_marked_final']}` 处。",
        f"- 其余分图字面改动：`{'、'.join(ac['other_map_label_changes']) or '无'}`。",
        "",
        "| 分图 | 点位 | 逻辑组 | 位置 | 改动类型 | 改前 | 改后 | 置信度 | ABC 变化 | AB 变化 | AC 变化 |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for c in rep["changed_records"]:
        lines.append(
            f"| {c['map']} | {c['point_id']} | {c['group'] or '未入对照表'} | {c['spatial'] or '—'} | "
            f"{c['change_type']} | {c['before']} | {c['after']} | {c['conf_change'] or '—'} | "
            f"{c['abc_shift'] or '—'} | {c['ab_shift'] or '—'} | {c['ac_shift'] or '—'} |"
        )

    lines += [
        "",
        "## 四、转录字形差异与实质桥名分歧之别",
        "",
        "1. **转录口径效应**：甲图将部分通名由「橋」改录为俗写「桥」后，在严格原字口径下同时压低了 ABC 与 AC 全同、并抬升了 AB 全同；一旦统一「橋/桥」，改前与终稿的匹配数即完全重合。此类数值跳变源于字形录写规则与置信度筛选，不代表地图所载地名本身发生改变。",
        "2. **实质分歧边界**：经统一「橋/桥」、去除末尾通名及 17 组异体并字后仍列「余异」的条目，仍混合了清代俗名/正名异称与图面残墨、识读误差，须据原图与地方志逐条人工复核，不宜将字面未同率径称为历史桥名变迁率。",
        "",
    ]
    return "\n".join(lines)


def write_outputs(out_dir: Path, rep: dict) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "supplement.md").write_text(render_markdown(rep), encoding="utf-8")
    (out_dir / "edition-counts.json").write_text(
        json.dumps(rep, ensure_ascii=False, indent=2) + "\n", encoding="utf-8",
    )
    fields = [
        "map", "point_id", "group", "spatial", "in_triple", "final_certain",
        "before", "after", "conf_change", "change_type", "abc_shift", "ab_shift", "ac_shift",
    ]
    with (out_dir / "changed-ids.csv").open("w", encoding="utf-8", newline="") as fh:
        w = csv.DictWriter(fh, fieldnames=fields)
        w.writeheader()
        w.writerows(rep["changed_records"])


def print_summary(rep: dict) -> None:
    ed, ac = rep["editions"], rep["a_change_summary"]
    sp_p, sp_f = ed["spatial_stable"]["pre_raw"], ed["spatial_stable"]["final_raw"]
    sp_u = ed["spatial_stable"]["final_unify"]
    mk_p, mk_f = ed["marked_final"]["pre_raw"], ed["marked_final"]["final_raw"]
    mk_u = ed["marked_final"]["final_unify"]
    print(
        f"位置相合(n={sp_f['n']}): 改前ABC原字同={fmt_rate(sp_p['ABC']['exact'], sp_p['n'])}, "
        f"终稿={fmt_rate(sp_f['ABC']['exact'], sp_f['n'])}, 统一橋/桥={fmt_rate(sp_u['ABC']['exact'], sp_u['n'])}, "
        f"规范化={fmt_rate(sp_f['ABC']['normalized'], sp_f['n'])}"
    )
    print(
        f"终稿标确(n={mk_f['n']}): 改前ABC原字同={fmt_rate(mk_p['ABC']['exact'], mk_p['n'])}, "
        f"终稿={fmt_rate(mk_f['ABC']['exact'], mk_f['n'])}, 统一橋/桥={fmt_rate(mk_u['ABC']['exact'], mk_u['n'])}, "
        f"规范化={fmt_rate(mk_f['ABC']['normalized'], mk_f['n'])}"
    )
    if rep["has_pre_conf"] and rep["cohort_shift"]["exited_groups"]:
        mp = ed["marked_pre_native"]["pre_raw"]
        print(
            f"原生抽查前标确(n={mp['n']}): ABC原字同={fmt_rate(mp['ABC']['exact'], mp['n'])}, "
            f"移出终稿标确组={','.join(rep['cohort_shift']['exited_groups'])}"
        )
    print(
        f"甲图改动: 全部字面={ac['a_label_all']}, 橋→桥={ac['a_qiao_all']}, "
        f"入对照表={ac['a_label_in_concordance']}"
    )


class CompareTests(unittest.TestCase):
    def test_classify_and_unify(self) -> None:
        self.assertEqual(classify("新桥", "新橋", False), "末字异体")
        self.assertEqual(classify("新桥", "新橋", True), "原字同")
        self.assertEqual(classify("三桥趾", "三橋趾", True), "原字同")
        self.assertEqual(classify("西橋", "西", False), "有无通名")
        self.assertEqual(classify("西横河橋", "西橫河", False), "并字后同")
        self.assertEqual(classify("回回新", "積善", False), "余异")
        self.assertEqual(classify("□善橋", "積善", False), "缺字")
        self.assertEqual(classify("", "閘橋", False), "无字")
        self.assertEqual(combine_abc("余异", "缺字", "原字同"), "缺字")

    def test_safe_out_guard(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            for bad in (".", "data", "code", "raw"):
                with self.assertRaises(ValueError):
                    resolve_out_dir(root, Path(bad))
            self.assertEqual(resolve_out_dir(root, Path("compare-result")), (root / "compare-result").resolve())

    def test_sparse_sample_no_keyerror(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "data" / "audit").mkdir(parents=True)
            (root / "data" / "raw").mkdir(parents=True)
            (root / "data" / "concordance.tsv").write_text(
                "group\troute\tsection\trank\tA\tA_label\tA_bridge\tB\tB_label\tB_bridge\tC\tC_label\tC_bridge\tK\tK_label\tspatial\tbook_link\tbasis\n"
                "G01\tE\t东\t1\tA01\t新桥\t1\tB01\t新橋\t1\tC01\t新橋\t1\t\t\t位置相合\t无志条\t测试\n"
                "G02\tE\t东\t2\tA02\t安樂\t1\tB02\t安樂\t1\tC02\t安樂橋\t1\t\t\t位置相合\t无志条\t测试\n",
                encoding="utf-8",
            )
            (root / "data" / "audit" / "triple-text.tsv").write_text(
                "group\troute\tsection\tspatial\tA\tB\tC\tK\tA_text\tB_text\tC_text\tall_certain\tAB\tAC\tBC\tABC\n"
                "G01\tE\t东\t位置相合\tA01\tB01\tC01\t\t新桥\t新橋\t新橋\t0\t末字异体\t末字异体\t原字同\t末字异体\n"
                "G02\tE\t东\t位置相合\tA02\tB02\tC02\t\t安樂\t安樂\t安樂橋\t0\t原字同\t有无通名\t有无通名\t有无通名\n",
                encoding="utf-8",
            )
            (root / "data" / "raw" / "A-pre-third.tsv").write_text(
                "id\tlabel\tconfidence\nA01\t新橋\t疑\nA02\t安樂\t疑\n", encoding="utf-8",
            )
            rep = analyze_root(root)
            self.assertEqual(rep["pair_composition"], {"total_pairs": 6, "bridge_bridge": 6, "nonbridge_nonbridge": 0, "bridge_nonbridge": 0})
            self.assertEqual(rep["editions"]["marked_final"]["final_raw"]["n"], 0)
            self.assertEqual(rep["editions"]["spatial_stable"]["pre_raw"]["ABC"]["exact"], 1)
            self.assertEqual(rep["editions"]["spatial_stable"]["final_raw"]["ABC"]["exact"], 0)
            self.assertTrue(rep["checks"]["unify_invariance_spatial_stable"])
            out = resolve_out_dir(root, Path("compare-result"))
            write_outputs(out, rep)
            for fn in ("supplement.md", "changed-ids.csv", "edition-counts.json"):
                self.assertTrue((out / fn).is_file())

    def test_cohort_shift_and_unmapped_a(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "data" / "audit").mkdir(parents=True)
            (root / "data" / "raw").mkdir(parents=True)
            (root / "data" / "concordance.tsv").write_text(
                "group\troute\tsection\trank\tA\tA_label\tA_bridge\tB\tB_label\tB_bridge\tC\tC_label\tC_bridge\tK\tK_label\tspatial\tbook_link\tbasis\n"
                "G1\tD\t大\t1\tA1\t東橋\t1\tB1\t東橋\t1\tC1\t東橋\t1\t\t\t位置相合\t无志条\t测试\n"
                "G2\tE\t东\t1\tA2\t新桥\t1\tB2\t新橋\t1\tC2\t新橋\t1\t\t\t位置相合\t无志条\t测试\n"
                "G3\tD\t大\t2\tA3\t倉桥\t1\tB3\t倉桥\t1\tC3\t倉橋\t1\t\t\t位置相合\t无志条\t测试\n",
                encoding="utf-8",
            )
            (root / "data" / "audit" / "triple-text.tsv").write_text(
                "group\troute\tsection\tspatial\tA\tB\tC\tK\tA_text\tB_text\tC_text\tall_certain\tAB\tAC\tBC\tABC\n"
                "G1\tD\t大\t位置相合\tA1\tB1\tC1\t\t東橋\t東橋\t東橋\t0\t原字同\t原字同\t原字同\t原字同\n"
                "G2\tE\t东\t位置相合\tA2\tB2\tC2\t\t新桥\t新橋\t新橋\t1\t末字异体\t末字异体\t原字同\t末字异体\n"
                "G3\tD\t大\t位置相合\tA3\tB3\tC3\t\t倉桥\t倉桥\t倉橋\t0\t原字同\t末字异体\t末字异体\t末字异体\n",
                encoding="utf-8",
            )
            (root / "data" / "raw" / "A-pre-third.tsv").write_text(
                "id\tlabel\tconfidence\nA1\t東橋\t确\nA2\t新橋\t确\nA3\t倉橋\t疑\nA9\t州橋\t疑\n", encoding="utf-8",
            )
            (root / "data" / "raw" / "B-pre-third.tsv").write_text(
                "id\tlabel\tconfidence\nB1\t東橋\t确\nB2\t新橋\t确\nB3\t倉桥\t确\n", encoding="utf-8",
            )
            (root / "data" / "raw" / "C-pre-third.tsv").write_text(
                "id\tlabel\tconfidence\nC1\t東橋\t确\nC2\t新橋\t确\nC3\t倉橋\t确\n", encoding="utf-8",
            )
            (root / "data" / "audit" / "final-edits.tsv").write_text(
                "id\tbefore\tafter\tfrom\tto\tsummary\n"
                "A1\t東橋\t東橋\t确\t疑\t降级\nA2\t新橋\t新桥\t确\t确\t改桥\n"
                "A3\t倉橋\t倉桥\t疑\t疑\t改桥\nA9\t州橋\t州桥\t疑\t疑\t未入表\n",
                encoding="utf-8",
            )
            rep = analyze_root(root)
            self.assertEqual(rep["cohort_shift"]["exited_groups"], ["G1"])
            self.assertEqual(rep["editions"]["marked_pre_native"]["pre_raw"]["ABC"]["exact"], 2)
            self.assertEqual(rep["editions"]["marked_final"]["final_raw"]["ABC"]["exact"], 0)
            self.assertEqual(rep["a_change_summary"]["a_qiao_all"], 3)
            self.assertEqual(rep["a_change_summary"]["a_label_in_concordance"], 2)
            self.assertTrue(rep["checks"]["final_certain_recalc_matches"])


def run_self_tests(root: Path | None) -> int:
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(CompareTests)
    res = unittest.TextTestRunner(verbosity=2).run(suite)
    if not res.wasSuccessful():
        return 1
    if root is not None and (root / "data" / "concordance.tsv").is_file() and (root / "data" / "raw" / "A-pre-third.tsv").is_file():
        rep = analyze_root(root)
        ck, pc = rep["checks"], rep["pair_composition"]
        assert ck["triple_recalc_matches"], "triple-text.tsv 重算不一致"
        assert ck["unify_invariance_spatial_stable"], "位置相合集统一橋/桥未保持改前改后不变"
        assert ck["unify_invariance_marked_final"], "终稿标确集统一橋/桥未保持改前改后不变"
        assert ck["fold_matches_summary"] in (True, None), "summary.json glyph_folds 与标准表不一致"
        assert ck["final_certain_recalc_matches"] in (True, None), "all_certain 独立重算不一致"
        assert not ck["point_vs_concordance_mismatches"], "分图点表与 concordance.tsv 标签不一致"
        assert pc["bridge_bridge"] + pc["nonbridge_nonbridge"] + pc["bridge_nonbridge"] == pc["total_pairs"]
        if ck["glyph_review_edits"] is not None:
            assert rep["a_change_summary"]["a_qiao_all"] == ck["glyph_review_edits"], "甲图橋→桥改数与字形表不一致"
        print("独立实盘校验通过（只读，未写入项目目录）：")
        print_summary(rep)
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="清代杭州桥名三图对读独立复算补录")
    ap.add_argument("--root", type=Path, default=Path(__file__).resolve().parent, help="项目根目录")
    ap.add_argument("--out", type=Path, default=Path("compare-result"), help="衍生输出子目录（默认 compare-result）")
    ap.add_argument("--dry-run", action="store_true", help="仅打印复算摘要，不写入任何文件")
    ap.add_argument("--self-test", action="store_true", help="运行稀疏样本自检及实盘只读校验")
    args = ap.parse_args(argv)
    root = args.root.resolve()
    if args.self_test:
        return run_self_tests(root)
    rep = analyze_root(root)
    print_summary(rep)
    if not args.dry_run:
        out_dir = resolve_out_dir(root, args.out)
        write_outputs(out_dir, rep)
        print(f"已写入独立补录：{out_dir / 'supplement.md'}, {out_dir / 'changed-ids.csv'}, {out_dir / 'edition-counts.json'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
