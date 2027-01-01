"""独立标准库校验脚本：校验公开研究包 SHA-256 并从 cases.csv 独立重算核心指标。"""
from __future__ import annotations

import csv
import hashlib
import json
import re
import sys
from collections import Counter
from pathlib import Path

DIR = Path(__file__).resolve().parent
VALID_VERDICTS = ("E", "L", "K")
INT_RE = re.compile(r"^-?\d+$")
EXPECTED_FILES = {"README.md", "METHODS.md", "cases.csv", "verify.py"}
EXPECTED_SHA256 = {
  "METHODS.md": "3d08a7bd39b7e154c1c5c230a67639ed7c9561232060f9748c676cd66a761848",
  "README.md": "f397816aed795e65f8fb9649b7d31f99ff593bbe7ab27a1bee60311bfa467b32",
  "cases.csv": "7768a0d3d6c5a97fd5a508bb6453b212a63083dcafe268516ec73706675e3754"
}
EXPECTED_METRICS = {
  "arms": {
    "A": {
      "binary_ok": 44,
      "eq_family_joint": 0.8875,
      "eq_family_verdict": 0.96875,
      "joint_ok": 39,
      "n": 45,
      "probe_ties": 0,
      "probe_unknown": 0,
      "verdict_ok": 44,
      "verdict_ties": 0
    },
    "B": {
      "binary_ok": 45,
      "eq_family_joint": 0.91875,
      "eq_family_verdict": 1.0,
      "joint_ok": 40,
      "n": 45,
      "probe_ties": 0,
      "probe_unknown": 0,
      "verdict_ok": 45,
      "verdict_ties": 0
    },
    "C": {
      "binary_ok": 45,
      "eq_family_joint": 1.0,
      "eq_family_verdict": 1.0,
      "joint_ok": 45,
      "n": 45,
      "probe_ties": 0,
      "probe_unknown": 0,
      "verdict_ok": 45,
      "verdict_ties": 0
    },
    "D": {
      "binary_ok": 45,
      "eq_family_joint": 1.0,
      "eq_family_verdict": 1.0,
      "joint_ok": 45,
      "n": 45,
      "probe_ties": 0,
      "probe_unknown": 0,
      "verdict_ok": 45,
      "verdict_ties": 0
    }
  },
  "complete_families": 16,
  "complete_projects": 10,
  "complete_rows": 45,
  "g_panel": {
    "completed_rounds": {
      "A": 2,
      "B": 6,
      "C": 6,
      "D": 0
    },
    "ens_B_joint_ok": 2,
    "ens_B_verdict_ok": 2,
    "ens_C_joint_ok": 2,
    "ens_C_verdict_ok": 2,
    "n": 2
  },
  "g_rows": 2,
  "matched": {
    "C_vs_A_joint": [
      39,
      6,
      0,
      0
    ],
    "C_vs_A_verdict": [
      44,
      1,
      0,
      0
    ],
    "C_vs_D_joint": [
      45,
      0,
      0,
      0
    ],
    "C_vs_D_verdict": [
      45,
      0,
      0,
      0
    ]
  },
  "static_complete": {
    "all": {
      "Babel": [
        45,
        0,
        0,
        20,
        25
      ],
      "GNU": [
        45,
        3,
        0,
        17,
        25
      ],
      "candidate": [
        45,
        16,
        4,
        4,
        21
      ],
      "hard": [
        45,
        10,
        0,
        10,
        25
      ],
      "review": [
        45,
        17,
        1,
        3,
        24
      ]
    },
    "custom_or_non_python": {
      "Babel": [
        18,
        0,
        0,
        6,
        12
      ],
      "GNU": [
        18,
        0,
        0,
        6,
        12
      ],
      "candidate": [
        18,
        6,
        2,
        0,
        10
      ],
      "hard": [
        18,
        0,
        0,
        6,
        12
      ],
      "review": [
        18,
        3,
        0,
        3,
        12
      ]
    },
    "python": {
      "Babel": [
        27,
        0,
        0,
        14,
        13
      ],
      "GNU": [
        27,
        3,
        0,
        11,
        13
      ],
      "candidate": [
        27,
        10,
        2,
        4,
        11
      ],
      "hard": [
        27,
        10,
        0,
        4,
        13
      ],
      "review": [
        27,
        14,
        1,
        0,
        12
      ]
    }
  },
  "total_rows": 47
}


def sha256_file(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def same_val(a: object, b: object) -> bool:
    return type(a) is type(b) and a == b


def decode_probe(text: str) -> object:
    if text == "null":
        return None
    if INT_RE.match(text):
        return int(text)
    if len(text) >= 2 and text[0] == '"' and text[-1] == '"':
        return json.loads(text)
    return text


def score(v: str, p: object, gv: str, gp: object) -> dict:
    assert v in VALID_VERDICTS
    v_ok = v == gv
    p_unk = isinstance(p, str) and p == "unknown"
    p_eq = (not p_unk) and same_val(p, gp)
    return {
        "verdict": v, "probe": p, "verdict_ok": v_ok, "probe_unknown": p_unk,
        "joint_ok": v_ok and p_eq, "binary_ok": (v in ("E", "L")) == (gv in ("E", "L")),
    }


def ensemble(r_list: list[dict], gv: str, gp: object) -> dict:
    vs = [r["verdict"] for r in r_list]
    ps = [r["probe"] for r in r_list]
    top_v, top_n = Counter(vs).most_common(1)[0]
    if top_n == 3:
        ev, pat, vt = top_v, "3-0", False
    elif top_n == 2:
        ev, pat, vt = top_v, "2-1", False
    else:
        ev, pat, vt = vs[0], "1-1-1", True
    cands = [p for v, p in zip(vs, ps) if v == ev]
    pc = Counter((type(p).__name__, p) for p in cands)
    mx = max(pc.values())
    wins = [k for k, c in pc.items() if c == mx]
    ep, pt = (wins[0][1], False) if len(wins) == 1 else (cands[0], True)
    res = score(ev, ep, gv, gp)
    res.update({"vote": pat, "vtie": vt, "ptie": pt})
    return res


def static_counts(rows: list[dict], col: str) -> list[int] | None:
    g = [r for r in rows if r[col] in ("0", "1")]
    if not g:
        return None
    tp = sum(r["gold_problem"] and r[col] == "1" for r in g)
    fp = sum((not r["gold_problem"]) and r[col] == "1" for r in g)
    fn = sum(r["gold_problem"] and r[col] == "0" for r in g)
    tn = sum((not r["gold_problem"]) and r[col] == "0" for r in g)
    return [len(g), tp, fp, fn, tn]


def main() -> int:
    actual = {p.name for p in DIR.iterdir() if p.name != "__pycache__"}
    assert actual == EXPECTED_FILES, f"Unexpected files: {sorted(actual)}"
    for name, want in EXPECTED_SHA256.items():
        got = sha256_file(DIR / name)
        assert got == want, f"SHA-256 mismatch for {name}: {got} != {want}"
    with (DIR / "cases.csv").open(encoding="utf-8", newline="") as fh:
        raw_rows = list(csv.DictReader(fh))
    rows, seen = [], set()
    for r in raw_rows:
        cid = r["case_id"]
        assert cid not in seen and r["gold_verdict"] in VALID_VERDICTS
        seen.add(cid)
        assert not r["po_path"].startswith("/") and ".." not in r["po_path"].split("/")
        assert int(r["po_line"]) > 0
        gv, gp = r["gold_verdict"], decode_probe(r["gold_probe"])
        rec = dict(r)
        rec["gold_problem"] = gv in ("E", "L")
        rec["ens"] = {}
        for a in ("A", "B", "C"):
            r_items = []
            for n in ("1", "2", "3"):
                rv, rp = r[f"{a}{n}_verdict"], r[f"{a}{n}_probe"]
                if rv:
                    r_items.append(score(rv, decode_probe(rp), gv, gp))
                else:
                    assert rp == ""
            rec[f"cnt_{a}"] = len(r_items)
            if len(r_items) == 3:
                e = ensemble(r_items, gv, gp)
                assert r[f"ens_{a}_verdict"] == e["verdict"]
                assert same_val(decode_probe(r[f"ens_{a}_probe"]), e["probe"])
                assert r[f"ens_{a}_vote"] == e["vote"]
                assert r[f"ens_{a}_vtie"] == ("1" if e["vtie"] else "0")
                assert r[f"ens_{a}_ptie"] == ("1" if e["ptie"] else "0")
                rec["ens"][a] = e
            else:
                assert r[f"ens_{a}_verdict"] == ""
                rec["ens"][a] = None
        if r["D_verdict"]:
            rec["ens"]["D"] = score(r["D_verdict"], decode_probe(r["D_probe"]), gv, gp)
        else:
            assert r["D_probe"] == ""
            rec["ens"]["D"] = None
        comp_flag = all(rec["ens"][a] is not None for a in ("A", "B", "C", "D"))
        assert (r["complete_abcd"] == "1") == comp_flag
        rec["complete"] = comp_flag
        rows.append(rec)
    comp = [r for r in rows if r["complete"]]
    g_rows = [r for r in rows if r["panel"] == "G"]
    arms_out = {}
    for a in ("A", "B", "C", "D"):
        fams: dict[tuple[str, str], list[dict]] = {}
        for r in comp:
            fams.setdefault((r["panel"], r["family"]), []).append(r["ens"][a])
        arms_out[a] = {
            "n": len(comp),
            "verdict_ok": sum(r["ens"][a]["verdict_ok"] for r in comp),
            "joint_ok": sum(r["ens"][a]["joint_ok"] for r in comp),
            "binary_ok": sum(r["ens"][a]["binary_ok"] for r in comp),
            "eq_family_verdict": round(sum(sum(x["verdict_ok"] for x in xs) / len(xs) for xs in fams.values()) / len(fams), 6),
            "eq_family_joint": round(sum(sum(x["joint_ok"] for x in xs) / len(xs) for xs in fams.values()) / len(fams), 6),
            "verdict_ties": 0 if a == "D" else sum(r["ens"][a]["vtie"] for r in comp),
            "probe_ties": 0 if a == "D" else sum(r["ens"][a]["ptie"] for r in comp),
            "probe_unknown": sum(r["ens"][a]["probe_unknown"] for r in comp),
        }
    matched = {}
    for x, y in (("C", "A"), ("C", "D")):
        for m in ("verdict", "joint"):
            f = f"{m}_ok"
            matched[f"{x}_vs_{y}_{m}"] = [
                sum(r["ens"][x][f] and r["ens"][y][f] for r in comp),
                sum(r["ens"][x][f] and not r["ens"][y][f] for r in comp),
                sum((not r["ens"][x][f]) and r["ens"][y][f] for r in comp),
                sum((not r["ens"][x][f]) and (not r["ens"][y][f]) for r in comp),
            ]
    static_keys = ("Babel", "candidate", "hard", "review", "GNU")
    subsets = {
        "all": comp,
        "python": [r for r in comp if r["renderer_group"] == "python"],
        "custom_or_non_python": [r for r in comp if r["renderer_group"] == "custom_or_non_python"],
    }
    static_comp = {
        sn: {k: static_counts(sr, f"static_{k}") for k in static_keys if static_counts(sr, f"static_{k}") is not None}
        for sn, sr in subsets.items()
    }
    got_metrics = {
        "total_rows": len(rows), "complete_rows": len(comp),
        "complete_families": len({(r["panel"], r["family"]) for r in comp}),
        "complete_projects": len({r["project"] for r in comp}),
        "g_rows": len(g_rows), "arms": arms_out, "matched": matched,
        "g_panel": {
            "n": len(g_rows),
            "completed_rounds": {
                "A": sum(r["cnt_A"] for r in g_rows), "B": sum(r["cnt_B"] for r in g_rows),
                "C": sum(r["cnt_C"] for r in g_rows), "D": sum(r["ens"]["D"] is not None for r in g_rows),
            },
            "ens_B_verdict_ok": sum(r["ens"]["B"]["verdict_ok"] for r in g_rows if r["ens"]["B"]),
            "ens_B_joint_ok": sum(r["ens"]["B"]["joint_ok"] for r in g_rows if r["ens"]["B"]),
            "ens_C_verdict_ok": sum(r["ens"]["C"]["verdict_ok"] for r in g_rows if r["ens"]["C"]),
            "ens_C_joint_ok": sum(r["ens"]["C"]["joint_ok"] for r in g_rows if r["ens"]["C"]),
        },
        "static_complete": static_comp,
    }
    assert got_metrics == EXPECTED_METRICS, f"Recomputed metrics mismatch!\nGot: {got_metrics}\nWant: {EXPECTED_METRICS}"
    readme_txt = (DIR / "README.md").read_text(encoding="utf-8")
    assert EXPECTED_SHA256["cases.csv"] in readme_txt, "cases.csv SHA-256 missing in README.md"
    for a in ("A", "B", "C", "D"):
        d = arms_out[a]
        assert f"{d['verdict_ok']}/{d['n']}" in readme_txt and f"{d['joint_ok']}/{d['n']}" in readme_txt
    print("SHA-256 校验通过（cases.csv, README.md, METHODS.md）。")
    print(f"独立重算通过：全量 {len(rows)} 行，完整配对 {len(comp)} 行（{got_metrics['complete_families']} 族），面板 G {len(g_rows)} 行。")
    for a in ("A", "B", "C", "D"):
        d = arms_out[a]
        print(f"  臂 {a}: 三分类 {d['verdict_ok']}/{d['n']} | 联合 {d['joint_ok']}/{d['n']} | 等权族联合 {100*d['eq_family_joint']:.1f}%")
    print("VERIFY OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
