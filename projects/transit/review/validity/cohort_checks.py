"""Match rows across archived sensitivity runs instead of comparing net counts."""
from collections import Counter, defaultdict
from pathlib import Path
import argparse
import csv
import gzip
import json

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
CAP = 1800


def bounds(row, scenario):
    return tuple(int(row[f"{stop}_{scenario}_{k}"]) for stop in ("park","dt") for k in ("lo","hi"))


def outcome(b):
    p, q, d, e = b
    if q < d:
        return "park"
    if p > e:
        return "walk"
    if p == q == d == e:
        return "both_at_cap" if p == CAP else "same_time"
    if q == d:
        return "park_or_tie"
    if p == e:
        return "walk_or_tie"
    return "can_reverse"


def check_events():
    classes = defaultdict(Counter)
    subsets = defaultdict(Counter)
    examples = []
    flips = set()
    dates = set()
    with gzip.open(ROOT/"data/interval/transfer_bounds.csv.gz", "rt", encoding="utf-8") as f:
        for row in csv.DictReader(f):
            date = row["service_date"]
            if not "20261015" <= date <= "20261230":
                continue
            dates.add(date)
            original = bounds(row, "interval")
            a, b, c, d = original
            kind = outcome(original)
            if kind == "can_reverse":
                flips.add((date, row["feeder_trip"]))
            r = classes[kind]
            r["n"] += 1
            r["may_clip"] += int(max(original) == CAP)
            r["incomplete_nearby"] += int(row["incomplete_nearby"])
            r["nonrev_in_receivers"] += int("NONREV-" in row["park_trains"] or "NONREV-" in row["dt_trains"])
            for s in ("without_prefix", "strict", "platform", "door", "slow", "numeric"):
                if s == "without_prefix" and row["prefix_flag"] == "1":
                    continue
                if s == "numeric" and not row["feeder_trip"].isdecimal():
                    continue
                sub = subsets[s]
                values = bounds(row, s)
                p,q,_,_ = values
                sub["compared"] += 1
                sub["either_path_endpoints_changed"] += int(values != original)
                sub["comparison_class_changed"] += int(outcome(values) != kind)
                if a == b < CAP:
                    sub["old_singletons_under_cap"] += 1
                    sub["same_singleton"] += int(p == q == a)
                    sub["other_singleton_under_cap"] += int(p == q < CAP and p != a)
                    sub["other_singleton_diff_ge_300"] += int(p == q < CAP and abs(p-a) >= 300)
                    sub["now_always_capped"] += int(p == q == CAP)
                    sub["now_ambiguous"] += int(p != q)
                    if s == "without_prefix" and p == q < CAP and abs(p-a) >= 600 and len(examples) < 3:
                        examples.append({"date": date, "t": row["t"], "feeder": row["feeder_trip"],
                            "receiver": row["park_trains"], "old_s": a, "new_s": p})
    for sub in subsets.values():
        assert sub["old_singletons_under_cap"] == sum(sub[k] for k in
            ("same_singleton", "other_singleton_under_cap", "now_always_capped", "now_ambiguous"))
    return {"days": len(dates), "n": sum(x["n"] for x in classes.values()),
            "different_date_trip_keys_for_can_reverse": len(flips),
            "classes": classes, "paired_sensitivities": subsets, "without_prefix_examples": examples}


def check_flags(directory):
    html = (ROOT/"Park-Street.html").read_text(encoding="utf-8")
    days = json.loads(html.split('id="payload">',1)[1].split("</script>",1)[0])["days"]
    del html
    needed = {(d, tid) for d, day in days.items() if d >= "20261015" and day["g"]
              for *_, tid in day["p"]}
    labels = {}
    for path in sorted(directory.glob("group-*.csv")):
        with path.open(encoding="utf-8", newline="") as f:
            for row in csv.DictReader(f):
                key = row["service_date"].replace("-", ""), row["trip_id"]
                if row["stop_id"] != "70075" or key not in needed:
                    continue
                assert row["route_id"] == "Red" and row["direction_id"] == "0"
                assert key not in labels, key
                labels[key] = row["is_revenue"]
    counts = defaultdict(Counter)
    for key in sorted(needed):
        tid = key[1]
        prefix = "numeric" if tid.isdecimal() else tid.partition("-")[0]
        counts[prefix][labels.get(key, "unmatched")] += 1
    return {"eligible_park_chains": len(needed), "label_count": counts}


def run():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--tableau-h2", type=Path)
    args = p.parse_args()
    result = check_events()
    if args.tableau_h2:
        if not args.tableau_h2.is_dir() or not any(args.tableau_h2.glob("group-*.csv")):
            p.error("Missing group-*.csv files")
        flags = check_flags(args.tableau_h2)
        if any(v.get("unmatched", 0) for v in flags["label_count"].values()):
            p.error("Incomplete set of Tableau rows")
        body = json.dumps(flags, indent=2)
        (HERE/"tableau_labels.json").write_text(body+"\n", encoding="utf-8")
        print(body)
    text = json.dumps(result, indent=2)
    (HERE/"cohort_checks.json").write_text(text+"\n", encoding="utf-8")
    print(text)


if __name__ == "__main__":
    run()
