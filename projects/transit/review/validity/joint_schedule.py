"""Independent audit of shared hidden departure times. Python standard library only.

Use the local viewer's embedded data. This checks a more restrictive model than
the event-by-event outer bounds. Every boarding stop and day shares one order,
including ties, and one set of departure times across all feeder events.
Arrival proxies and receiver identities remain fixed. No new service is inferred.
"""
from __future__ import annotations
import csv
import json
import itertools
from bisect import bisect_right
from collections import Counter
from pathlib import Path
from typing import NamedTuple

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent.parent
CAP = 1800
WALKS = {"p": 133, "d": 322}


class Train(NamedTuple):
    a: int
    b: int
    c: int
    tid: str


def trains(rows):
    return sorted(Train(a, b, c, tid) if m is None else Train(m, m, c, tid)
                  for a, b, c, m, tid in rows)


def cluster(xs):
    result = []
    edge = None
    for z in sorted(xs):
        assert z.a <= z.b <= z.c
        if edge is None or z.a > edge:
            result.append([])
            edge = z.b
        edge = max(edge, z.b)
        result[-1].append(z)
    return result


def schedules(group, ready):
    """All threshold-distinct feasible orders within an overlap component.

    For any realized order with x_i >= x_(i-1), move the ith departure down to
    max(its lower endpoint, previous adjusted departure, last ready time <= x_i).
    This still belongs to its interval, keeps the order including ties, and
    preserves every boarding predicate. These are exactly the representatives
    enumerated below. Repeated equal ready times are handled as a block.
    """
    def visit(order, row):
        if not order:
            yield tuple(row)
            return
        z = order[0]
        lo = max(z.a, row[-1][0]) if row else z.a
        if lo > z.b:
            return
        instants = [lo] + sorted(set(ready[bisect_right(ready, lo):bisect_right(ready, z.b)]))
        for x in instants:
            yield from visit(order[1:], row + [(x, z.c, z.tid)])

    for order in itertools.permutations(group):
        yield from visit(order, [])


def shared_bounds(events, xs, walk, *, trace=False):
    """Min/max total clipped seconds with *one* schedule for every event.

    State k = count of sorted ready thresholds that already boarded. All
    unassigned events have larger thresholds and will see the same suffix
    of trains. Each transition enumerates a whole disjoint component.
    """
    t = sorted(events)
    ready = [x + walk for x in t]
    dp = {0: (0, 0)}
    history = []
    groups = cluster(xs)
    for group in groups:
        if len(group) > 5:
            raise ValueError("Data not covered by this small-component audit")
        new = {}
        back = {}
        for path in schedules(group, ready):
            for k, pair in dp.items():
                j, cost = k, 0
                for x, c, _ in path:
                    jj = bisect_right(ready, x)
                    assert jj >= j
                    cost += sum(min(CAP, c - q) for q in t[j:jj])
                    j = jj
                low, high = pair[0]+cost, pair[1]+cost
                if j not in new:
                    new[j] = low, high
                    back[j] = [(k, path), (k, path)]
                else:
                    if low < new[j][0]:
                        back[j][0] = k, path
                    if high > new[j][1]:
                        back[j][1] = k, path
                    new[j] = min(new[j][0], low), max(new[j][1], high)
        assert new
        dp = new
        if trace:
            history.append(back)
    answers, witnesses = [], []
    for i, reduce in enumerate((min, max)):
        value, k = reduce((p[i] + (len(t) - n)*CAP, n) for n, p in dp.items())
        answers.append(value)
        if trace:
            witness = []
            for back in reversed(history):
                k, path = back[k][i]
                witness.extend(reversed(path))
            assert k == 0
            witness.reverse()
            assert verify(witness, xs, t, walk) == value
            witnesses.append(witness)
    return tuple(answers), witnesses


def verify(witness, xs, t, walk):
    """Replay the optimized schedule with a direct linear scan."""
    bounds = {z.tid: z for z in xs}
    assert len(witness) == len(bounds) == len(xs)
    assert {x[2] for x in witness} == set(bounds)
    departures = [x[0] for x in witness]
    assert departures == sorted(departures)
    for x, c, tid in witness:
        z = bounds[tid]
        assert z.a <= x <= z.b and c == z.c
    j = cost = 0
    for q in sorted(t):
        while j < len(witness) and witness[j][0] < q + walk:
            j += 1
        cost += min(CAP, witness[j][1] - q) if j < len(witness) else CAP
    return cost


def exhaustive(events, xs, walk):
    """Slow tiny-instance oracle. All integer schedules and all tie orders."""
    scores = []
    for times in itertools.product(*(range(z.a, z.b+1) for z in xs)):
        for order in itertools.permutations(range(len(xs))):
            if any(times[i] > times[j] for i, j in zip(order, order[1:])):
                continue
            score = 0
            for t in events:
                score += next((min(CAP, xs[i].c - t) for i in order if times[i] >= t+walk), CAP)
            scores.append(score)
    return min(scores), max(scores)


def test():
    from random import Random
    rng = Random(104729)
    for _ in range(250):
        xs = []
        for i in range(rng.randrange(5)):
            a = rng.randint(0, 12)
            b = a + rng.randint(0, 3)
            xs.append(Train(a, b, b+rng.choice((1, 3, 5, 8, CAP)), str(i)))
        walk = rng.randint(0, 4)
        t = [rng.randint(0, 16) for _ in range(rng.randrange(9))]
        a = shared_bounds(t, xs, walk, trace=True)[0]
        b = exhaustive(t, xs, walk)
        assert a == b, (t, xs, walk, a, b)
    # Two travelers, one common schedule. The short train must depart at 2 to
    # beat the long train for the first traveler and at 3 for the second.
    xs = [Train(1, 2, 9, "long"), Train(2, 3, 8, "short")]
    t = [1, 3]
    assert sum(exhaustive([q], xs, 0)[0] for q in t) == 12
    assert shared_bounds(t, xs, 0)[0][0] == exhaustive(t, xs, 0)[0] == 13


def simple_witnesses(t, xs, walk):
    # Empirical shortcuts specific to this sample. Give each minimum all
    # upper endpoints. Give each maximum lower endpoints except in each of
    # eight overlapping pairs. There the later arrival leaves first and the
    # earlier arrival leaves one second later. Physical constraints are not
    # encoded in this independent-interval model.
    low = sorted((z.b, z.c, z.tid) for z in xs)
    high = []
    for pack in cluster(xs):
        if len(pack) == 1:
            z, = pack
            high.append((z.a, z.c, z.tid))
        else:
            z, w = pack
            high.extend([(w.a, w.c, w.tid), (w.a+1, z.c, z.tid)])
    return verify(low, xs, t, walk), verify(high, xs, t, walk)


def run():
    test()
    html = (ROOT/"Park-Street.html").read_text(encoding="utf-8")
    dataset = json.loads(html.split('id="payload">', 1)[1].split('</script>', 1)[0])
    del html
    with (ROOT/"data/interval/daily.csv").open(encoding="utf-8") as f:
        daily = {r["date"]: r for r in csv.DictReader(f) if r["period"] == "after_holdout"}
    days = {k: v for k, v in dataset["days"].items() if k >= "20261015" and v["g"]}
    assert sorted(days) == sorted(daily)
    screens = {"p": Counter(), "d": Counter()}
    rows = []
    for date, day in sorted(days.items()):
        t = [x[0] for x in day["g"]]
        assert len(t) == int(daily[date]["n"])
        lower_d = {z.tid: z.a for z in trains(day["d"])}
        assert all(z.b <= lower_d[z.tid] for z in trains(day["p"]))
        row = {"date": date, "n": len(t)}
        for side, walk in WALKS.items():
            x = trains(day[side])
            screens[side].update(len(g) for g in cluster(x))
            (a, b), _ = shared_bounds(t, x, walk, trace=True)
            assert simple_witnesses(t, x, walk) == (a, b)
            prefix = "park" if side == "p" else "walk"
            # Daily table rounded to 5 decimals, n << 100,000.
            assert len(t) < 100000
            lo, hi = [round(float(daily[date][f"{prefix}_{k}_mean_s"])*len(t)) for k in ("lo","hi")]
            assert lo <= a <= b <= hi, (date, side, lo, a, b, hi)
            row.update({side+"_outer_lo": lo, side+"_shared_lo": a, side+"_shared_hi": b, side+"_outer_hi": hi})
        row["outer_lo"] = row["d_outer_lo"] - row["p_outer_hi"]
        row["outer_hi"] = row["d_outer_hi"] - row["p_outer_lo"]
        row["shared_lo"] = row["d_shared_lo"] - row["p_shared_hi"]
        row["shared_hi"] = row["d_shared_hi"] - row["p_shared_lo"]
        rows.append(row)
    with (HERE/"joint_by_day.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]), lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    totals = {k: sum(r[k] for r in rows) for k in rows[0] if k != "date"}
    info = {"days": len(rows), "events": totals["n"], "component_sizes": screens,
            "total_seconds": totals, "mean_seconds": {k: totals[k]/totals["n"] for k in ("outer_lo","shared_lo","shared_hi","outer_hi")},
            "changed_dates": [r["date"] for r in rows if r["outer_lo"] != r["shared_lo"] or r["outer_hi"] != r["shared_hi"]],
            "witnesses_verified": 4*len(rows), "exhaustive_random_checks": 250}
    body = json.dumps(info, ensure_ascii=False, indent=2)
    (HERE/"joint_summary.json").write_text(body+"\n", encoding="utf-8")
    print(body)


if __name__ == "__main__":
    run()
