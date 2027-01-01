"""Cross-check the reverse-time solver using independent forward component DP."""
from collections import Counter
from itertools import groupby
import csv
import gzip
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from joint_schedule import HERE, ROOT, WALKS, Train, cluster, trains, shared_bounds, verify


def variants(rows):
    ordered = sorted(rows, key=lambda z: (z[0], z[4]))
    platform = []
    for i, (a,b,c,m,tid) in enumerate(ordered):
        if m is None and i+1 < len(ordered) and ordered[i+1][0] > a:
            b = min(b, ordered[i+1][0]-1)
        platform.append((a,b,c,m,tid))
    return {"interval": trains(rows), "platform": trains(platform),
            "hidden": trains([(a,b,c,None,tid) for a,b,c,m,tid in rows])}


def run():
    html = (ROOT/"Park-Street.html").read_text(encoding="utf-8")
    days = json.loads(html.split('id="payload">', 1)[1].split("</script>", 1)[0])["days"]
    del html
    days = {k:v for k,v in days.items() if v["g"]}
    shared = ROOT/"data/shared"
    with (shared/"daily.csv").open(encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    daily = {(r["date"], r["route"], r["mode"]): r for r in rows}
    assert len(daily) == len(rows) == len(days)*6
    stats = Counter()
    discrepancies = []
    by_side = {"park": "p", "dt": "d"}
    for date, day in sorted(days.items()):
        ts = [t for t,_,_ in day["g"]]
        stats["days"] += 1
        stats["events"] += len(ts)
        for side, key in by_side.items():
            for kind, xs in variants(day[key]).items():
                record = daily[date,side,kind]
                stats["max_group_size"] = max([stats["max_group_size"]]+[len(g) for g in cluster(xs)])
                assert len(xs) == int(record["trains"])
                assert len(ts) == int(record["n"])
                scores, _ = shared_bounds(ts, xs, WALKS[key], trace=True)
                expected = int(record["joint_lo"]), int(record["joint_hi"])
                stats["endpoint_comparisons"] += 2
                if scores != expected:
                    discrepancies.append([date,side,kind,expected,scores])
                if scores != (int(record["outer_lo"]), int(record["outer_hi"])):
                    stats[f"tightened_{side}_{kind}"] += 1
    seen = set()
    with gzip.open(shared/"timetables.csv.gz", "rt", encoding="utf-8") as f:
        for (date,side), sequence in groupby(csv.DictReader(f), key=lambda r:(r["date"], r["route"])):
            assert (date,side) not in seen
            seen.add((date,side))
            day = days[date]
            key = by_side[side]
            base = day["base"]
            xs = trains(day[key])
            items = list(sequence)
            ts = [t for t,_,_ in day["g"]]
            assert sorted(Train(int(r["lo"])-base, int(r["hi"])-base, int(r["dest"])-base, r["trip_id"])
                          for r in items) == xs
            stats["timetable_rows"] += len(items)
            record = daily[date,side,"interval"]
            for prefix, objective in (("min","joint_lo"),("max","joint_hi")):
                ordered = sorted(items, key=lambda r:(int(r[prefix+"_departure"]), int(r[prefix+"_priority"]), int(r["i"])))
                witness = [(int(r[prefix+"_departure"])-base, int(r["dest"])-base, r["trip_id"]) for r in ordered]
                assert verify(witness, xs, ts, WALKS[key]) == int(record[objective])
                stats["stored_schedules_replayed"] += 1
    assert len(seen) == 2*len(days)
    report = {"counts": stats, "discrepancies": discrepancies}
    body = json.dumps(report, ensure_ascii=False, indent=2)
    (HERE/"shared_crosscheck.json").write_text(body+"\n", encoding="utf-8")
    print(body)
    assert not discrepancies


if __name__ == "__main__":
    run()
