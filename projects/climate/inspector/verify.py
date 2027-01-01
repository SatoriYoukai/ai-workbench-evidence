"""Compare embedded data against the released CSV without opening a browser or raw cache."""
import argparse
from collections import Counter
import csv
import hashlib
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def check(test, message):
    if not test:
        raise ValueError(message)


def records(path):
    with path.open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def key(row):
    return row["station"], row["lst_date"], int(row["spacing_min"])


def verify(html, table, exports):
    source = html.read_text(encoding="utf8")
    token = '<script id="db" type="application/json">'
    check(source.count(token) == 1, "Missing or repeated embedded data block")
    db = json.loads(source.split(token)[1].split("</script>", 1)[0])
    check(hashlib.sha256(table.read_bytes()).hexdigest() == db["tableHash"], "CSV digest mismatch")
    rows = records(table)
    by_key = {key(r): r for r in rows}
    check(len(by_key) == len(rows) == db["count"], "Row count or duplicate key")
    check(list(rows[0]) == db["fields"], "CSV header mismatch")
    seen, changed, cases = set(), set(), Counter()
    slots = n_unchanged = n_changes = 0
    for c in db["rows"][:db["count"]]:
        k = c["id"], c["d"], c["t"]
        check(k not in seen, f"Duplicate entry: {k}")
        seen.add(k)
        r, x, site = by_key[k], c["x"], db["sites"][c["id"]]
        cases[c["m"]] += 1
        check(len(x) == len(c["s"]) == 1440 // c["t"] and None not in x, f"Grid: {k}")
        check(c["m"] == r["piece"] and int(not c["f"]) == int(r["point_flags_clear"]), f"Flags: {k}")
        check(site["offset"] == int(r["offset_hours"]) and site["th"] == int(r["nos_minor_mm"])
              and site["name"] == r["name"] and site["state"] == r["state"], f"Metadata: {k}")
        for file in (c["a"], c["b"]):
            meta = db["sources"][file]
            check(meta["url"].startswith("https://api.tidesandcurrents.noaa.gov/") and
                  len(meta["sha256"]) == 64, f"Source reference: {file}")
        cut = site["offset"] % 24 * 60
        for code, name, fn in (("h", "max", max), ("l", "min", min)):
            v, t, pc, flag = c[code]
            check(v == int(r[f"reported_{name}_mm"]) and pc == int(r[f"reported_{name}_pc"])
                  and fn(x) == int(r[f"grid_{name}_mm"]) and fn(x)-v == int(r[f"{name}_difference_mm"]),
                  f"Value: {k} {name}")
            check(0 <= t < 1440 and t % c["t"] == 0 and x[t//c["t"]] == v, f"Timestamp: {k} {name}")
            if c["m"] == "late_low_only" and name == "max":
                part = range(0, 1440, c["t"])
            elif c["m"] == "early":
                part = range(0, cut, c["t"])
            else:
                check(c["m"] in ("late", "late_low_only"), f"Unknown piece: {k}")
                part = range(cut, 1440, c["t"])
            check(t in part and pc == 100*len(part)//len(x) and v == fn(x[j//c["t"]] for j in part),
                  f"Segment test: {k} {name}")
        a, b = int(c["h"][0] >= site["th"]), int(max(x) >= site["th"])
        check([a,b,int(a != b)] == [int(r[f]) for f in ("reported_reaches", "grid_reaches",
              "changes_threshold_result")], f"Threshold: {k}")
        if a != b:
            changed.add(k[:2])
            n_changes += 1
        n_unchanged += int(c["h"][0] == max(x) and c["l"][0] == min(x))
        slots += len(x)
    check(seen == set(by_key), "CSV and displayed cases differ")
    controls = db["rows"][db["count"]:]
    if controls:
        check(len(controls) == 2, "Control count")
        complete, gap = controls
        check(complete["m"] == "complete" and complete["h"][2] == complete["l"][2] == 100
              and complete["h"][0] == max(complete["x"]) and complete["l"][0] == min(complete["x"]),
              "Complete control")
        check(gap["m"] == "gap" and len(gap["x"]) == 240 and gap["x"][:140] == [None]*140
              and None not in gap["x"][140:], "Missing-value control")
    print(f"{len(rows)} rows | {len({k[:2] for k in seen})} station-days | {slots} points")
    print(f"{n_changes} threshold changes on {len(changed)} station-days | {n_unchanged} unchanged pairs")
    print(f"{dict(cases)} | {len(controls)} separate controls")
    for file, subset in exports:
        if file:
            check(sorted(records(file), key=key) == sorted([r for r in rows if subset(r)], key=key),
                  f"CSV export mismatch: {file}")
            print(f"Export OK: {file.name}")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--html", type=Path, default=HERE/"index.html")
    p.add_argument("--table", type=Path, default=HERE.parent/"results"/"derived_extrema.csv")
    p.add_argument("--all-export", type=Path, help="CSV exported with no filters")
    p.add_argument("--changed-export", type=Path, help="CSV exported with just the threshold filter")
    args = p.parse_args()
    verify(args.html, args.table, [(args.all_export, lambda r: True),
                                  (args.changed_export, lambda r: r["changes_threshold_result"] == "1")])

