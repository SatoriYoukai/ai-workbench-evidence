"""Post-hoc sensitivity of the shared-schedule comparison to fixed allowances.

This is an integer grid over two *fixed* planning times. It says nothing about
the size, probability, dependence, or sign of actual pedestrian-time errors.
Read the viewer data only, using the independent common-schedule verifier.
"""
from __future__ import annotations
import csv
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from joint_schedule import HERE, ROOT, WALKS, trains, shared_bounds


def main():
    html = (ROOT/"Park-Street.html").read_text(encoding="utf-8")
    dataset = json.loads(html.split('id="payload">', 1)[1].split("</script>", 1)[0])
    del html
    days = {k: v for k, v in dataset["days"].items() if k >= "20261015" and v["g"]}
    count = sum(len(day["g"]) for day in days.values())
    assert count == 23303 and len(days) == 62
    cache = {date: (sorted(r[0] for r in day["g"]), {s: trains(day[s]) for s in WALKS})
             for date, day in days.items()}
    # The only DTX-only chain belongs to a trip first seen at DTX.
    extra = []
    for date, (events, rows) in cache.items():
        park = {t.tid for t in rows["p"]}
        dt = {t.tid for t in rows["d"]}
        assert park <= dt
        if dt-park:
            full = shared_bounds(events, rows["d"], 322)[0]
            subset = shared_bounds(events, [t for t in rows["d"] if t.tid in park], 322)[0]
            extra.append({"date": date, "trip": sorted(dt-park), "all": full, "common_only": subset})
    scores = {}
    # Gain = DTX minus Park. Because a matching trip's Park upper endpoint
    # cannot exceed its DTX lower endpoint, the two per-stop schedules can be
    # combined under the archived model. Both extrema have direct witnesses.
    for s in WALKS:
        for delta in range(-13, 14):
            x = WALKS[s]+delta
            low = high = 0
            for events, rows in cache.values():
                (a, b), _ = shared_bounds(events, rows[s], x, trace=True)
                low += a
                high += b
            scores[s, delta] = low, high
    cells = []
    for ip in range(-13, 14):
        for idt in range(-13, 14):
            p,q = scores["p", ip]
            d,e = scores["d", idt]
            cells.append({"park_s": 133+ip, "dtx_s": 322+idt,
                          "radius_s": max(abs(ip), abs(idt)),
                          "total_low_s": d-q, "total_high_s": e-p,
                          "mean_low_s": round((d-q)/count, 7),
                          "mean_high_s": round((e-p)/count, 7)})
    with (HERE/"allowance_grid.csv").open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(cells[0]), lineterminator="\n")
        w.writeheader()
        w.writerows(cells)
    report = {"n": count, "days": len(days), "extra_dtx": extra,
              "window": "2026-10-15 through 2026-12-30, dates with eligible feeder arrivals",
              "sensitivity": []}
    for r in [0, 12, 13]:
        selected = [row for row in cells if row["radius_s"] <= r]
        report["sensitivity"].append({"radius_s": r, "pairs": len(selected),
            "nonpositive_lower_pairs": sum(rec["total_low_s"] <= 0 for rec in selected),
            "min_lower_cell": min(selected, key=lambda rec: rec["total_low_s"])})
    s = json.dumps(report, ensure_ascii=False, indent=2)
    (HERE/"allowance_summary.json").write_text(s+"\n", encoding="utf-8")
    print(s)


if __name__ == "__main__":
    main()
