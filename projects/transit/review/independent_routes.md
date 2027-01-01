# Independent Audit of Interval Transfer Bounds for MBTA Red Line Transfers

## 1. Scope & Deliverables

This audit independently derives, proves, implements, and verifies the exact event-specific arrival-cost interval model specified in `interval_protocol.md` and the Red-transfer audit brief (using only `interval_protocol.md`, `trial_half.csv`, and public MBTA LAMP documentation; prior Orange modeling is excluded).

Delivered files under `review/`:
- `independent_routes.py`: Standalone CLI (`--cache DIR --output DIR`) reading host-cached daily `YYYY-MM-DD-subway-on-time-performance-v1.parquet` files via `pyarrow.parquet` (preferred streaming row-batch path) or `polars` fallback, emitting `independent_routes.csv.gz` with columns:
  `service_date,feeder_line,feeder_trip,t,park_interval_lo,park_interval_hi,dt_interval_lo,dt_interval_hi,north_interval_lo,north_interval_hi`.
- `test_independent_routes.py`: Exhaustive integer Cartesian-product brute-force tests, half-integer and Z3 real-valued SMT equivalence tests, explicit counterexamples refuting flawed heuristics, receiver chain-matching and Boston DST window tests, `trial_half.csv` diagnostics, and pipeline/parquet backend tests.
- `independent_routes.md`: Mathematical proof, counterexamples, empirical `trial_half.csv` diagnostics, and audit concerns regarding interpretation, reachability, and missing endpoints.

---

## 2. Exact Mathematical Model

Fix a single archived eastbound Green Line (`Green-B`, `Green-C`, `Green-D`, or `Green-E`, `direction_id = true`) arrival at Park Street (`stop_id = 70200`) with non-null integer Unix epoch `stop_timestamp = t` satisfying `06:00:00 <= local_boston_time(t) < 22:00:00` (`America/New_York`), without conditioning on any future feeder records.

Fix one of the three candidate transfer paths on the same `service_date` and `route_id = Red`:
1. **Park (`park`)**: transfer allowance $\Delta = 133\text{ s}$, `direction_id = false`, stop chain `70075 -> 70077 -> 70079`.
2. **Downtown Crossing (`dt`)**: transfer allowance $\Delta = 322\text{ s}$, `direction_id = false`, stop chain `70077 -> 70079`.
3. **Northbound control (`north`)**: transfer allowance $\Delta = 133\text{ s}$, `direction_id = true`, stop chain `70076 -> 70074 -> 70072`.

Let the ready time be $R = t + \Delta$ and the clipping horizon be $H = 1800\text{ s}$.

A **valid receiving train** $i \in N = \{1, \dots, n\}$ for a path is a matched chain of records sharing `(service_date, route_id="Red", direction_id, trip_id)` whose `stop_sequence` increments by exactly `+10` at each link and whose non-null `stop_timestamp` values are strictly increasing:
- $s_i^{(0)} < s_i^{(1)} < a_i$ for 3-stop paths (`park`, `north`), or
- $s_i^{(0)} < s_i^{(1)} = a_i$ for the 2-stop path (`dt`),

with no other filters applied. Let $m_i^{(1)}$ denote `move_timestamp` at the second stop in the chain (`70077` for `park`, `70079` for `dt`, `70074` for `north`). Train $i$'s departure interval $[L_i, U_i]$ at the boarding stop is:
$$[L_i, U_i] = \begin{cases} [m_i^{(1)}, m_i^{(1)}] & \text{if } m_i^{(1)} \text{ is present and } s_i^{(0)} \le m_i^{(1)} \le s_i^{(1)}, \\ [s_i^{(0)}, s_i^{(1)}] & \text{otherwise.} \end{cases}$$
Note that $s_i^{(0)} \le L_i \le U_i \le s_i^{(1)} \le a_i$ always holds.

Each train's departure time $d_i \in [L_i, U_i]$ may independently take any value in its interval. For a departure profile $d = (d_1, \dots, d_n) \in \mathcal{D} = \prod_{i=1}^n [L_i, U_i]$:
- The feasible set is $F(d) = \{i \in N : d_i \ge R\}$.
- If $F(d) = \varnothing$, no train is boarded and the realized cost is $O(d) = \{H\}$ ($1800\text{ s}$).
- If $F(d) \ne \varnothing$, let $d^*(d) = \min_{i \in F(d)} d_i$ and $B(d) = \{i \in F(d) : d_i = d^*(d)\}$. Because all first-departure ties are permitted, any $k \in B(d)$ may be boarded, yielding clipped arrival cost
  $$c_k = \min(a_k - t, H) \in [\Delta, H]$$
  (note $a_k \ge U_k \ge d_k \ge R = t + \Delta \implies a_k - t \ge \Delta > 0$ for every feasible train $k$), so $O(d) = \{c_k : k \in B(d)\}$.

The exact event-specific arrival-cost interval is $[\text{lo}, \text{hi}] = [\min \mathcal{O}, \max \mathcal{O}]$ where $\mathcal{O} = \bigcup_{d \in \mathcal{D}} O(d)$.

---

## 3. Exact Reachability Theorem & Proof

### Theorem (Exact Reachability Characterization)
Define the **mandatory-feasible set**
$$M = \{ i \in N : L_i \ge R \}$$
and its minimum upper bound
$$U^* = \begin{cases} \min_{i \in M} U_i & \text{if } M \ne \varnothing, \\ +\infty & \text{if } M = \varnothing. \end{cases}$$
Define the **reachable train set**
$$\mathcal{R} = \{ k \in N : U_k \ge R \text{ and } L_k \le U^* \}.$$
Then, identically over both continuous $\mathcal{D} = \prod_{i=1}^n [L_i, U_i] \subset \mathbb{R}^n$ and integer $\mathcal{D} \cap \mathbb{Z}^n$:
$$\mathcal{O} = \{ c_k : k \in \mathcal{R} \} \cup \begin{cases} \{H\} & \text{if } M = \varnothing, \\ \varnothing & \text{if } M \ne \varnothing. \end{cases}$$
Hence:
- If $M = \varnothing$: $\text{hi} = H = 1800$, and $\text{lo} = \min(\{H\} \cup \{c_k : k \in N,\; U_k \ge R\})$.
- If $M \ne \varnothing$: $\mathcal{R}$ is guaranteed nonempty (since $\arg\min_{i \in M} U_i \in \mathcal{R}$), $\text{lo} = \min_{k \in \mathcal{R}} c_k$, and $\text{hi} = \max_{k \in \mathcal{R}} c_k$.

### Proof

**($\subseteq$) Necessity:** Take any $d \in \mathcal{D} \subset \mathbb{R}^n$.
1. Suppose $F(d) = \varnothing$. Then $d_i < R$ for all $i \in N$. Since $L_i \le d_i$, we have $L_i < R$ for all $i \in N$, so $M = \varnothing$ and $H$ belongs to the right-hand side.
2. Suppose $F(d) \ne \varnothing$ and $k \in B(d)$.
   - Since $k \in F(d)$, $R \le d_k \le U_k$, so $U_k \ge R$.
   - For every $i \in M$, $d_i \ge L_i \ge R$, so $i \in F(d)$. Because $k \in B(d)$, $d_k = \min_{j \in F(d)} d_j \le d_i$. Therefore $L_k \le d_k \le d_i \le U_i$ for every $i \in M$, whence $L_k \le \min_{i \in M} U_i = U^*$ (vacuously true if $M = \varnothing$).
   Thus $k \in \mathcal{R}$ and $c_k$ belongs to the right-hand side.

**($\supseteq$) Sufficiency (constructive integer witness):**
1. Suppose $M = \varnothing$. Set $d_i = L_i$ for every $i \in N$. Then $d \in \mathcal{D} \cap \mathbb{Z}^n$ and $d_i = L_i < R$ for all $i$, so $F(d) = \varnothing$ and $H \in O(d) \subseteq \mathcal{O}$.
2. Suppose $k \in \mathcal{R}$, so $U_k \ge R$ and $L_k \le U^*$. Define $d \in \mathbb{Z}^n$ by
   $$d_k = \max(L_k, R), \qquad d_i = \begin{cases} U_i & \text{if } i \in M \setminus \{k\}, \\ L_i & \text{if } i \notin M,\; i \ne k. \end{cases}$$
   - *Admissibility:* For $i \ne k$, $d_i \in \{L_i, U_i\} \subseteq [L_i, U_i] \cap \mathbb{Z}$. For $k$, $L_k \le \max(L_k, R) \le U_k$ because $L_k \le U_k$ and $R \le U_k$, and both $L_k, R \in \mathbb{Z}$.
   - *Feasibility:* $d_k = \max(L_k, R) \ge R$, so $k \in F(d)$.
   - *Earliest departure:* Take any $i \in F(d)$ with $i \ne k$. Necessarily $i \in M$ (if $i \notin M$ then $d_i = L_i < R$, contradicting $i \in F(d)$), so $d_i = U_i$. Since $k \in \mathcal{R}$ we have $L_k \le U^* \le U_i$, and since $i \in M$ we have $R \le L_i \le U_i$. Hence $d_k = \max(L_k, R) \le U_i = d_i$.
   Therefore $k \in B(d)$ and $c_k \in O(d) \subseteq \mathcal{O}$. $\blacksquare$

### Corollaries
1. **Continuous/Integer Equivalence:** Because every reachable outcome has an integer witness using only $\{L_i, U_i, R\}$, allowing continuous $d_i \in \mathbb{R}$ vs integer-second $d_i \in \mathbb{Z}$ produces identical bounds.
2. **Horizon-Cutoff Invariance:** Any train $j$ with $c_j < H$ satisfies $d_j \le U_j \le a_j < t + H$. Any train $i$ with $d_i \ge t + H$ has $d_i > d_j$ for every $j$ with $c_j < H$ and has $c_i = H$. Therefore restricting boarding to $d_i \le t + H$ vs allowing all $d_i \ge R$ yields the identical clipped outcome set $\mathcal{O}$.
3. **Long-Stall Blocking Must Be Retained:** Conversely, a train $i$ with $d_i \le t + H$ and $a_i > t + H$ has $c_i = H = 1800$ and *can* depart before faster trains, raising `hi` to `1800`. Pre-filtering receivers to $a_i \le t + H$ is therefore **invalid**.
4. **Idempotence:** Duplicating an identical receiver $(L_i, U_i, a_i)$ leaves emptiness of $M$, $U^*$, and $\mathcal{O}$ unchanged.

### Algorithm & Resource Complexity
Sorting receivers once per `(service_date, path)` by $L_i$ ascending and precomputing `suffix_min_U` and `prefix_max_U` allows answering each event query in $O(\log N + S)$ time:
- `idx_m = bisect_left(Ls, R)` identifies $M$ and $U^* = \text{suffix\_min\_U}[\text{idx\_m}]$ in $O(\log N)$.
- `idx_lo = bisect_left(prefix_max_U, R)` and `idx_hi = bisect_right(Ls, U*)` bound a slice of size $S=\mathrm{idx\_hi}-\mathrm{idx\_lo}$ containing every reachable train. An earlier long interval can make $S=N$ even with only two reachable trains. Each scanned interval must still pass $U_i \ge R$.
- Streaming one daily parquet file at a time with 8-column projection (`batch_size=32768`, single-threaded `use_threads=False` in PyArrow or `POLARS_MAX_THREADS=1` in Polars) limits the number of days read at once. Peak process memory depends on the backend.

---

## 4. Counterexamples Refuting Flawed / Naive Approximations

Let $t = 0$, $\Delta = 100$ ($R = 100$), $H = 1800$.

| # | Flawed Heuristic | Instance $([L_i, U_i], a_i)$ | Heuristic Output | Exact Bounds | Mechanism of Failure |
|---|---|---|---|---|---|
| 1 | **Later-train cherry-picking** (min/max over all $U_i \ge R$) | $T_1=([150,200],300)$, $T_2=([250,300],500)$ | $[300, 500]$ | $[300, 300]$ | $T_1 \in M$ always departs $\le 200 < L_2 = 250$, strictly blocking $T_2$. |
| 2a | **All-$L$ / All-$U$ endpoint substitution** (fails on `hi`) | $T_1=([50,500],1500)$, $T_2=([150,200],300)$ | $[300, 300]$ | $[300, 1500]$ | Both all-$L$ $(50,150)$ and all-$U$ $(500,200)$ board $T_2$; witness $d=(100,200)$ boards stalled $T_1$ ($1500$). |
| 2b | **All-$L$ / All-$U$ endpoint substitution** (fails on `lo`) | $T_1=([50,500],550)$, $T_2=([150,200],700)$ | $[700, 700]$ | $[550, 700]$ | Both all-$L$ and all-$U$ board $T_2$ ($700$); witness $d=(100,200)$ boards $T_1$ ($550$). |
| 3 | **First-by-$L_i$ upper cutoff** (using $U_1$ instead of $\min_{i \in M} U_i$) | $T_1=([110,500],600)$, $T_2=([120,130],200)$, $T_3=([140,150],900)$ | $[200, 900]$ | $[200, 600]$ | Nested $T_2$ sets $U^*=130 < L_3=140$, making $T_3$ unreachable despite $L_3 \le U_1 = 500$. |
| 4 | **Strict-inequality / arbitrary tie-breaking** | $T_1=([100,150],300)$, $T_2=([150,200],600)$ | $[300, 300]$ | $[300, 600]$ | $T_2$ is reachable via exact boundary tie $d=(150,150)$, allowed by protocol ("all first departure ties allowed"). |

Counterexample 2a is directly motivated by real MBTA disruption geometry (see trip `77871106` in `trial_half.csv`, whose departure interval spans 2,766 seconds).

---

## 5. Verification Results & `trial_half.csv` Diagnostics

### Automated Verification (`test_independent_routes.py`)
- **Exhaustive integer brute-force equivalence:** 1,500 randomized multi-train instances ($n \in [0, 5]$, overlapping/nested/tied intervals, non-FIFO arrival costs, empty/non-empty $M$, horizon clipping) compared against exact Cartesian product $\prod [L_i, U_i] \cap \mathbb{Z}$: **0 mismatches**.
- **Half-integer refinement & Z3 real SMT equivalence:** 300 doubled-grid instances plus 60 Z3 real-valued SMT instances ($\mathbb{R}^n$): **0 mismatches**.
- **All counterexamples, chain-matching rules, Boston EDT/EST/DST boundaries (`2026-07-01`, `2026-11-01`, `2026-12-30`), zero-row parquet handling, and mocked/native parquet readers:** all pass.

### Empirical Diagnostics on `trial_half.csv` (`2026-11-12`, 08:00–14:00 EST)
`trial_half.csv` contains 364 Red Line rows (123 trips; no Green Line rows) across the six target stops:
- **Movement-timestamp missingness:** Southbound `70077` `move_timestamp` is **61/61 (100.0%) null**, leaving every southbound Park departure as a non-degenerate `[stop(70075), stop(70077)]` interval (median width 92 s, min 72 s, max 2,766 s). Southbound `70079` and northbound `70074` `move_timestamp` are **0/61 and 0/60 null** (100% present and admissible, so all DT and North intervals collapse to points).
- **Incomplete / edge-truncated trips excluded by chain matching:**
  - `77871050`: has `(70075, seq=70)` and `(70079, seq=90)` with `70077` missing — excluded from both `park` and `dt`.
  - `77871418` (`13:59:51`, missing `70079`), `77871272` (`08:02:10`, missing `70076`), `ADDED-1585062831` (`13:56:33`, missing `70074, 70072`): truncated at the 08:00/14:00 excerpt edges, excluded cleanly.
  - Valid receivers: 60 `park`, 60 `dt`, 59 `north` (0 overlapping intervals and 0 arrival-order inversions in this 6-hour slice).
- **Unusual recorded intervals (`77871417` and `77871106`).** Trip `77871417` has recorded dwell times of 312 s at `70077` and 3,058 s at `70079`. The next trip `77871106` has a 2,766 s gap between stop timestamps (`1794507020` to `1794509786`). The records alone do not identify a cause.
- **Interior synthetic feeder grid (`08:15–13:15` EST, 10 s step, $N=1800$):**
  - `park`: mean `[508.5, 605.0]` s; mean width 96.5 s (nonzero on 534/1800 = 29.7%, max width 1,325 s).
  - `dt`: mean `[610.8, 610.8]` s (width 0).
  - `north`: mean `[634.5, 634.5]` s (width 0).
  - Dominance: `park < dt` on 137 points, exact tie on 1,117, overlapping/ambiguous on 534, and **`dt < park` strictly on 12 points (`t = 1794506090..1794506200`)** — because `77871417`'s 312 s dwell at `70077` lets a passenger walking 322 s to Downtown Crossing still catch `77871417` (455 s at `t=1794506100`) after missing it at Park Street (where the next train `77871106` stalls to 1,800 s).
- **Northbound masked-departure sanity check** (hiding `move_timestamp` at `70074` on `trial_half.csv`, interior grid $N=1800$):
  - Exact interval bounds achieve **1800/1800 (100.0%) coverage** (guaranteed by Theorem when observed `move_timestamp` is admissible), with mean width 287.3 s (wider than southbound due to longer `70076 -> 70074` Park–Charles/MGH run time).
  - Always-stop-time proxy ($d_i = L_i$) is systematically pessimistic (+88.4 s mean bias, MAE 88.4 s, exact on 1304/1800); midpoint interpolation is systematically optimistic (-26.0 s mean bias, MAE 30.7 s, exact on 1640/1800). Per `interval_protocol.md`, this northbound check verifies bound mechanics only and **must not** be used to certify unobserved southbound departure times.

---

## 6. Audit Concerns: Interpretation, Reachability & Missing Endpoints

1. **Independence vs. Single-Track Physical FIFO Ordering:**
   The protocol lets each train's unknown departure $d_i \in [L_i, U_i]$ vary independently, allowing order inversions when intervals overlap. Imposing a feasible constraint that forbids overtaking can only shrink or preserve the set of possible outcomes. An overlap alone does not imply a strictly wider bound. For example, when every rider is ready after both overlapping trains have left, reversing their order has no effect. On `trial_half.csv` there were zero overlapping departure intervals.

2. **Pointwise Outer Bounds Need Not Be Jointly Sharp Across Cohorts:**
   As flagged in `interval_protocol.md`, averaging event-level `lo` and `hi` across multiple Green Line arrivals sharing the same Red Line receiver train yields valid outer bounds on the cohort mean, without guaranteeing joint attainability, since attaining `lo` for one feeder may require $d_i = U_i$ while attaining `lo` or `hi` for an adjacent feeder requires $d_i = L_i$ for the same Red Line train $i$.

3. **Missing Endpoints & Structural Park-vs-DT Selection Asymmetry:**
   - Dropping any trip missing a stop timestamp in its chain (e.g., `77871050` missing `70077`, or trips missing destination `70079`) removes a potentially real train from the candidate set. Thus `[lo, hi]` are exact bounds *for archived complete chains*, NOT worst/best-case bounds over unarchived physical trains (a missing real train could beat `lo`, or an unarchived stalled train could raise `hi`).
   - **Asymmetric chain length:** `park` requires 3 consecutive stops (`70075 -> 70077 -> 70079`), whereas `dt` requires only 2 (`70077 -> 70079`). Any southbound trip missing `70075` (due to sensor drop, short-turn, or partial GTFS-RT capture) is included in `dt` but excluded from `park`, creating a systematic completeness asymmetry favoring `dt`. Host post-processing should quantify the daily rate of `70077 -> 70079` trips lacking `70075` and `70075 + 70079` trips lacking `70077`.

4. **LAMP Timestamp Semantics & Planning-Allowance Proxy Gap:**
   - In MBTA LAMP, `move_timestamp` at stop $k+1$ records the earliest `IN_TRANSIT_TO`/`INCOMING_AT` for stop $k+1$, which fires at or slightly *after* physical door closure at stop $k$. Collapsing admissible `move_timestamp` to a degenerate point `[m, m]` therefore treats `dt` and `north` departures as exact, which can be slightly optimistic by a few seconds near door-close margins relative to physical boarding cutoff.
   - Conversely, `stop_timestamp` is the earliest `STOPPED_AT` (or fallback last `StopTimeUpdate` arrival), so fixed planning allowances (133 s / 322 s) omit door-open lag, crowding, elevator outages, and pedestrian heterogeneity; sensitivity runs (43 vs 232 s and +60 s per `interval_protocol.md`) remain necessary before any operational conclusion.

5. **Zero-Row Files, Closures, and Service-Day Alignment:**
   - On the two zero-row daily files, zero feeder arrivals are archived so zero output rows are emitted.
   - On days with active Green Line arrivals at `70200` during Red Line closures/shuttle diversions, all archived Green Line arrivals are retained and scored `(1800, 1800)` per the "absence/unknown clipped 1800" rule.
   - Same-`service_date` matching aligns with MBTA's ~03:00–03:00 operating day, so feeders up to `21:59:59` local time see Red Line trains beyond `22:30` within the same daily file; `America/New_York` handles the `2026-11-01` DST transition cleanly since `[06:00, 22:00)` avoids the `01:00–02:00` fold.


Project review note. For this sample, see [shared timetables](../data/shared/summary.csv) and [the independent follow-up](validity/JOINED.md). The main sample's event-wise endpoint sums were attainable under the interval model.
