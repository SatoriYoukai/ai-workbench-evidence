#!/usr/bin/env python3
"""Independent audit implementation of interval transfer bounds for MBTA Red Line transfers.

Reads host-cached daily MBTA LAMP parquet files:
    YYYY-MM-DD-subway-on-time-performance-v1.parquet

Reconstructs all eastbound Green Line (B/C/D/E, direction_id=true) arrivals at
Park Street (stop_id=70200) with local Boston time 06:00 <= t < 22:00, without
conditioning on future observed feeder records, and computes exact event-specific
least and greatest clipped destination arrival costs (seconds from t, clipped at
1800s) for three candidate transfer paths:
    1. Park Street transfer (133s) -> Red south (direction_id=false) 70075->70077->70079
    2. Downtown Crossing transfer (322s) -> Red south (direction_id=false) 70077->70079
    3. Northbound control (133s) -> Red north (direction_id=true) 70076->70074->70072

Uses pyarrow.parquet (preferred, streaming row batches) or polars as fallback,
processing one daily file at a time with column projection to keep only one day in memory.
"""

from __future__ import annotations

import argparse
from bisect import bisect_left, bisect_right
from collections import defaultdict
import csv
from datetime import date, datetime
import gzip
import math
import os
from pathlib import Path
import re
import sys
from typing import Iterable, Iterator, NamedTuple, Sequence
from zoneinfo import ZoneInfo

# Constants matching interval_protocol.md and audit specification
GREEN_ROUTES: frozenset[str] = frozenset({"Green-B", "Green-C", "Green-D", "Green-E"})
RED_ROUTE: str = "Red"
FEEDER_STOP: str = "70200"

PARK_STOPS: tuple[str, str, str] = ("70075", "70077", "70079")
DT_STOPS: tuple[str, str] = ("70077", "70079")
NORTH_STOPS: tuple[str, str, str] = ("70076", "70074", "70072")

PARK_DELTA: int = 133
DT_DELTA: int = 322
NORTH_DELTA: int = 133
HORIZON_SECONDS: int = 1800

TARGET_ROUTES: frozenset[str] = GREEN_ROUTES | {RED_ROUTE}
TARGET_STOPS: frozenset[str] = frozenset(
    {FEEDER_STOP, *PARK_STOPS, *DT_STOPS, *NORTH_STOPS}
)

REQUIRED_COLUMNS: tuple[str, ...] = (
    "service_date",
    "route_id",
    "direction_id",
    "trip_id",
    "stop_sequence",
    "stop_id",
    "move_timestamp",
    "stop_timestamp",
)

OUTPUT_COLUMNS: tuple[str, ...] = (
    "service_date",
    "feeder_line",
    "feeder_trip",
    "t",
    "park_interval_lo",
    "park_interval_hi",
    "dt_interval_lo",
    "dt_interval_hi",
    "north_interval_lo",
    "north_interval_hi",
)

BOSTON_TZ = ZoneInfo("America/New_York")
PARQUET_NAME_RE = re.compile(
    r"^(\d{4}-\d{2}-\d{2})-subway-on-time-performance-v1\.parquet$"
)


class RawRecord(NamedTuple):
    """Normalized minimal record from a LAMP subway-on-time-performance file."""

    service_date: str
    route_id: str
    direction_id: bool
    trip_id: str
    stop_sequence: int | None
    stop_id: str
    move_timestamp: int | None
    stop_timestamp: int | None


class FeederEvent(NamedTuple):
    """Archived eastbound Green Line arrival at Park Street 70200."""

    service_date: str
    feeder_line: str
    feeder_trip: str
    t: int


class ReceiverTrain(NamedTuple):
    """Valid receiving Red Line train with departure interval [lo_dep, hi_dep] and destination arrival."""

    lo_dep: int
    hi_dep: int
    dest_arr: int
    trip_id: str = ""


class OutputRow(NamedTuple):
    """Output schema row for independent_routes.csv.gz."""

    service_date: str
    feeder_line: str
    feeder_trip: str
    t: int
    park_interval_lo: int
    park_interval_hi: int
    dt_interval_lo: int
    dt_interval_hi: int
    north_interval_lo: int
    north_interval_hi: int


# ---------------------------------------------------------------------------
# Type coercion helpers
# ---------------------------------------------------------------------------


def _to_int_or_none(v: object) -> int | None:
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, int):
        return v
    if isinstance(v, float):
        if math.isnan(v) or math.isinf(v) or not v.is_integer():
            return None
        return int(v)
    if isinstance(v, str):
        s = v.strip()
        if not s:
            return None
        try:
            return int(s)
        except ValueError:
            try:
                f = float(s)
            except ValueError:
                return None
            if math.isnan(f) or math.isinf(f) or not f.is_integer():
                return None
            return int(f)
    return None


def _to_bool_or_none(v: object) -> bool | None:
    if v is None:
        return None
    if isinstance(v, bool):
        return v
    if isinstance(v, int):
        if v == 1:
            return True
        if v == 0:
            return False
        return None
    if isinstance(v, float):
        if math.isnan(v):
            return None
        if v == 1.0:
            return True
        if v == 0.0:
            return False
        return None
    if isinstance(v, str):
        s = v.strip().lower()
        if s in ("true", "1", "t"):
            return True
        if s in ("false", "0", "f"):
            return False
        return None
    return None


def _to_str_or_none(v: object) -> str | None:
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, str):
        s = v.strip()
        return s if s else None
    if isinstance(v, int):
        return str(v)
    if isinstance(v, float):
        if math.isnan(v) or math.isinf(v) or not v.is_integer():
            return None
        return str(int(v))
    return str(v).strip() or None


def _to_service_date(v: object) -> str | None:
    if v is None or isinstance(v, bool):
        return None
    if isinstance(v, datetime):
        return v.strftime("%Y%m%d")
    if isinstance(v, date):
        return v.strftime("%Y%m%d")
    if isinstance(v, int):
        s = f"{v:08d}"
        return s if len(s) == 8 and s.isdigit() else None
    if isinstance(v, float):
        if math.isnan(v) or math.isinf(v) or not v.is_integer():
            return None
        s = f"{int(v):08d}"
        return s if len(s) == 8 and s.isdigit() else None
    if isinstance(v, str):
        s = v.strip().replace("-", "")
        return s if len(s) == 8 and s.isdigit() else None
    return None


def is_in_boston_window(epoch_s: int) -> bool:
    """Return True iff epoch_s falls in [06:00:00, 22:00:00) America/New_York time."""
    local_dt = datetime.fromtimestamp(epoch_s, tz=BOSTON_TZ)
    return 6 <= local_dt.hour < 22


# ---------------------------------------------------------------------------
# Receiver chain reconstruction
# ---------------------------------------------------------------------------


def build_receivers_from_records(
    records: Iterable[RawRecord],
    *,
    direction_id: bool,
    stop_chain: Sequence[str],
) -> list[ReceiverTrain]:
    """Build valid Red Line receiver trains for a single service day.

    Protocol requirements:
      - route_id == 'Red', matching direction_id, trip_id, and service_date
      - consecutive +10 stop_sequence at each link in stop_chain
      - strictly increasing non-null stop_timestamp along stop_chain
      - no other filters
      - departure interval at stop_chain[0] is [stop_ts[0], stop_ts[1]], collapsed to
        [move_ts[1], move_ts[1]] if move_ts[1] is present and admissible in
        [stop_ts[0], stop_ts[1]] inclusive.
    """
    if len(stop_chain) < 2:
        raise ValueError("stop_chain must contain at least 2 stops")
    chain_set = set(stop_chain)

    # Group relevant Red Line stop records by trip_id
    by_trip: dict[str, set[tuple[str, int, int, int | None]]] = defaultdict(set)
    for rec in records:
        if (
            rec.route_id != RED_ROUTE
            or rec.direction_id != direction_id
            or rec.stop_id not in chain_set
            or not rec.trip_id
            or rec.stop_sequence is None
            or rec.stop_timestamp is None
        ):
            continue
        by_trip[rec.trip_id].add(
            (rec.stop_id, rec.stop_sequence, rec.stop_timestamp, rec.move_timestamp)
        )

    receivers: list[ReceiverTrain] = []
    s0, s1 = stop_chain[0], stop_chain[1]
    remaining = stop_chain[2:]

    for trip_id, trip_rows in by_trip.items():
        # Index by (stop_id, stop_sequence) -> list of (stop_ts, move_ts)
        indexed: dict[tuple[str, int], list[tuple[int, int | None]]] = defaultdict(list)
        s0_entries: list[tuple[int, int, int | None]] = []
        for sid, seq, st_ts, mv_ts in trip_rows:
            indexed[(sid, seq)].append((st_ts, mv_ts))
            if sid == s0:
                s0_entries.append((seq, st_ts, mv_ts))

        for seq0, st0, _ in s0_entries:
            s1_candidates = indexed.get((s1, seq0 + 10))
            if not s1_candidates:
                continue
            for st1, mv1 in s1_candidates:
                if not (st0 < st1):
                    continue
                if mv1 is not None and st0 <= mv1 <= st1:
                    lo_dep = mv1
                    hi_dep = mv1
                else:
                    lo_dep = st0
                    hi_dep = st1

                if not remaining:
                    receivers.append(
                        ReceiverTrain(
                            lo_dep=lo_dep,
                            hi_dep=hi_dep,
                            dest_arr=st1,
                            trip_id=trip_id,
                        )
                    )
                else:
                    # General chain extension (+10 stop_sequence, strictly increasing stop_ts)
                    frontier: list[tuple[int, int]] = [(seq0 + 10, st1)]
                    for next_stop in remaining:
                        next_frontier: list[tuple[int, int]] = []
                        for prev_seq, prev_st in frontier:
                            for cand_st, _ in indexed.get((next_stop, prev_seq + 10), ()):
                                if prev_st < cand_st:
                                    next_frontier.append((prev_seq + 10, cand_st))
                        frontier = next_frontier
                        if not frontier:
                            break
                    for _, dest_arr in frontier:
                        receivers.append(
                            ReceiverTrain(
                                lo_dep=lo_dep,
                                hi_dep=hi_dep,
                                dest_arr=dest_arr,
                                trip_id=trip_id,
                            )
                        )

    return receivers


# ---------------------------------------------------------------------------
# Exact interval reachability solver
# ---------------------------------------------------------------------------


class ReceiverIndex:
    """Preprocessed index for exact O(log N + S) queries, S = scanned slice length.

    Model:
      Each receiver train i in N has independent departure time d_i in [L_i, U_i]
      (L_i <= U_i <= a_i) and clipped destination cost c_i = min(max(a_i - t, 0), H).
      For ready time R = t + delta:
        - F(d) = {i in N : d_i >= R}.
        - If F(d) is empty, outcome is H (1800s failure sentinel).
        - Otherwise, d* = min_{i in F(d)} d_i, and ANY train k in F(d) with d_k == d*
          may be boarded (all first-departure ties allowed), giving cost c_k.

    Exact Reachability Theorem:
      Let M = {i in N : L_i >= R} be the mandatory-feasible set, and
      U* = min_{i in M} U_i (with U* = +inf if M is empty).
      1. Missing all trains is possible iff M is empty. Clipping can also yield H.
      2. Train k is reachable iff U_k >= R and L_k <= U*.
      Both continuous R^n and integer Z^n departure spaces yield the exact same
      reachable set and [lo, hi] bounds.
    """

    __slots__ = ("_n", "_ls", "_us", "_as", "_suffix_min_u", "_prefix_max_u")

    def __init__(self, receivers: Sequence[ReceiverTrain]) -> None:
        ordered = sorted(receivers, key=lambda r: (r.lo_dep, r.hi_dep, r.dest_arr))
        n = len(ordered)
        self._n = n
        self._ls = [r.lo_dep for r in ordered]
        self._us = [r.hi_dep for r in ordered]
        self._as = [r.dest_arr for r in ordered]

        suffix_min_u = [0] * n
        prefix_max_u = [0] * n
        if n > 0:
            cur_min = self._us[-1]
            for i in range(n - 1, -1, -1):
                u = self._us[i]
                if u < cur_min:
                    cur_min = u
                suffix_min_u[i] = cur_min

            cur_max = self._us[0]
            for i in range(n):
                u = self._us[i]
                if u > cur_max:
                    cur_max = u
                prefix_max_u[i] = cur_max

        self._suffix_min_u = suffix_min_u
        self._prefix_max_u = prefix_max_u

    def __len__(self) -> int:
        return self._n

    def query(self, t: int, delta: int, horizon: int = HORIZON_SECONDS) -> tuple[int, int]:
        """Return exact (least_cost, greatest_cost) in seconds from t, clipped to [0, horizon]."""
        n = self._n
        if n == 0:
            return horizon, horizon

        ready = t + delta
        ls = self._ls
        us = self._us
        dest_as = self._as

        idx_m = bisect_left(ls, ready)
        idx_lo = bisect_left(self._prefix_max_u, ready)

        if idx_m == n:
            # M is empty => failure (cost = horizon) is reachable, so hi = horizon.
            lo = horizon
            for k in range(idx_lo, n):
                if us[k] >= ready:
                    c = dest_as[k] - t
                    if c > horizon:
                        c = horizon
                    elif c < 0:
                        c = 0
                    if c < lo:
                        lo = c
            return lo, horizon

        # M is non-empty => failure is unreachable; at least argmin_{i in M} U_i is reachable.
        u_star = self._suffix_min_u[idx_m]
        idx_hi = bisect_right(ls, u_star)

        lo = horizon
        hi = 0
        for k in range(idx_lo, idx_hi):
            if us[k] >= ready:
                c = dest_as[k] - t
                if c > horizon:
                    c = horizon
                elif c < 0:
                    c = 0
                if c < lo:
                    lo = c
                if c > hi:
                    hi = c
        return lo, hi


def compute_exact_bounds(
    receivers: Sequence[ReceiverTrain],
    t: int,
    delta: int,
    horizon: int = HORIZON_SECONDS,
) -> tuple[int, int]:
    """Convenience wrapper for single-event exact interval bounds."""
    return ReceiverIndex(receivers).query(t=t, delta=delta, horizon=horizon)


# ---------------------------------------------------------------------------
# Day-level reconstruction
# ---------------------------------------------------------------------------


def process_day_records(records: Iterable[RawRecord]) -> list[OutputRow]:
    """Reconstruct all transfer decision intervals from records of one or more service days."""
    by_day: dict[str, list[RawRecord]] = defaultdict(list)
    for rec in records:
        by_day[rec.service_date].append(rec)

    output: list[OutputRow] = []
    for service_date in sorted(by_day.keys()):
        day_records = by_day[service_date]

        # Extract all archived eastbound Green Line B/C/D/E arrivals at 70200 in [06:00, 22:00) local
        feeders: list[FeederEvent] = []
        for rec in day_records:
            if (
                rec.route_id in GREEN_ROUTES
                and rec.direction_id is True
                and rec.stop_id == FEEDER_STOP
                and rec.stop_timestamp is not None
                and is_in_boston_window(rec.stop_timestamp)
            ):
                feeders.append(
                    FeederEvent(
                        service_date=service_date,
                        feeder_line=rec.route_id,
                        feeder_trip=rec.trip_id,
                        t=rec.stop_timestamp,
                    )
                )

        if not feeders:
            continue

        # Sort feeders deterministically
        feeders.sort(key=lambda f: (f.t, f.feeder_line, f.feeder_trip))

        # Build receiver indices for the three candidate paths on the same service_date
        park_idx = ReceiverIndex(
            build_receivers_from_records(
                day_records, direction_id=False, stop_chain=PARK_STOPS
            )
        )
        dt_idx = ReceiverIndex(
            build_receivers_from_records(
                day_records, direction_id=False, stop_chain=DT_STOPS
            )
        )
        north_idx = ReceiverIndex(
            build_receivers_from_records(
                day_records, direction_id=True, stop_chain=NORTH_STOPS
            )
        )

        for feeder in feeders:
            p_lo, p_hi = park_idx.query(feeder.t, PARK_DELTA, HORIZON_SECONDS)
            d_lo, d_hi = dt_idx.query(feeder.t, DT_DELTA, HORIZON_SECONDS)
            n_lo, n_hi = north_idx.query(feeder.t, NORTH_DELTA, HORIZON_SECONDS)
            output.append(
                OutputRow(
                    service_date=feeder.service_date,
                    feeder_line=feeder.feeder_line,
                    feeder_trip=feeder.feeder_trip,
                    t=feeder.t,
                    park_interval_lo=p_lo,
                    park_interval_hi=p_hi,
                    dt_interval_lo=d_lo,
                    dt_interval_hi=d_hi,
                    north_interval_lo=n_lo,
                    north_interval_hi=n_hi,
                )
            )

    return output


# ---------------------------------------------------------------------------
# Parquet & CSV readers (low-memory streaming)
# ---------------------------------------------------------------------------


def _normalize_row(
    service_date_raw: object,
    route_raw: object,
    direction_raw: object,
    trip_raw: object,
    seq_raw: object,
    stop_raw: object,
    move_raw: object,
    stop_ts_raw: object,
    fallback_date: str | None = None,
) -> RawRecord | None:
    route = _to_str_or_none(route_raw)
    if route not in TARGET_ROUTES:
        return None
    stop_id = _to_str_or_none(stop_raw)
    if stop_id not in TARGET_STOPS:
        return None
    direction = _to_bool_or_none(direction_raw)
    if direction is None:
        return None
    service_date = _to_service_date(service_date_raw) or fallback_date
    if service_date is None:
        return None
    trip_id = _to_str_or_none(trip_raw) or ""
    stop_seq = _to_int_or_none(seq_raw)
    move_ts = _to_int_or_none(move_raw)
    stop_ts = _to_int_or_none(stop_ts_raw)
    return RawRecord(
        service_date=service_date,
        route_id=route,
        direction_id=direction,
        trip_id=trip_id,
        stop_sequence=stop_seq,
        stop_id=stop_id,
        move_timestamp=move_ts,
        stop_timestamp=stop_ts,
    )


def _detect_parquet_backend() -> str:
    try:
        import pyarrow.parquet  # noqa: F401

        return "pyarrow"
    except ImportError:
        pass
    os.environ.setdefault("POLARS_MAX_THREADS", "1")
    try:
        import polars  # noqa: F401

        return "polars"
    except ImportError:
        pass
    raise RuntimeError(
        "Neither pyarrow nor polars is installed; install pyarrow or polars to read parquet files."
    )


def _read_parquet_pyarrow(path: Path, fallback_date: str | None) -> list[RawRecord]:
    import pyarrow as pa
    import pyarrow.parquet as pq

    try:
        pa.set_cpu_count(1)
        pa.set_io_thread_count(1)
    except Exception:
        pass

    pf = pq.ParquetFile(path)
    if pf.metadata is None or pf.metadata.num_rows == 0:
        return []

    available = set(pf.schema_arrow.names)
    missing = [c for c in REQUIRED_COLUMNS if c not in available]
    if missing:
        raise ValueError(f"{path}: missing required columns {missing}")

    records: list[RawRecord] = []
    cols = list(REQUIRED_COLUMNS)
    for batch in pf.iter_batches(batch_size=32768, columns=cols, use_threads=False):
        if batch.num_rows == 0:
            continue
        col_idx = {name: i for i, name in enumerate(batch.schema.names)}
        routes = batch.column(col_idx["route_id"]).to_pylist()
        stops = batch.column(col_idx["stop_id"]).to_pylist()

        # Fast pre-filter before converting remaining 6 columns
        match_indices: list[int] = []
        for idx in range(len(routes)):
            r = routes[idx]
            if r is None:
                continue
            rs = r.strip() if isinstance(r, str) else _to_str_or_none(r)
            if rs not in TARGET_ROUTES:
                continue
            s = stops[idx]
            if s is None:
                continue
            ss = s.strip() if isinstance(s, str) else _to_str_or_none(s)
            if ss in TARGET_STOPS:
                match_indices.append(idx)

        if not match_indices:
            continue

        s_dates = batch.column(col_idx["service_date"]).to_pylist()
        dirs = batch.column(col_idx["direction_id"]).to_pylist()
        trips = batch.column(col_idx["trip_id"]).to_pylist()
        seqs = batch.column(col_idx["stop_sequence"]).to_pylist()
        moves = batch.column(col_idx["move_timestamp"]).to_pylist()
        stop_tss = batch.column(col_idx["stop_timestamp"]).to_pylist()

        for idx in match_indices:
            rec = _normalize_row(
                s_dates[idx],
                routes[idx],
                dirs[idx],
                trips[idx],
                seqs[idx],
                stops[idx],
                moves[idx],
                stop_tss[idx],
                fallback_date=fallback_date,
            )
            if rec is not None:
                records.append(rec)

    return records


def _read_parquet_polars(path: Path, fallback_date: str | None) -> list[RawRecord]:
    os.environ.setdefault("POLARS_MAX_THREADS", "1")
    import polars as pl

    try:
        df = pl.read_parquet(path, columns=list(REQUIRED_COLUMNS))
    except Exception:
        df_all = pl.read_parquet(path)
        if df_all.height == 0:
            return []
        raise

    if df.height == 0:
        return []

    filtered = df.filter(
        pl.col("route_id").cast(pl.Utf8, strict=False).is_in(list(TARGET_ROUTES))
        & pl.col("stop_id").cast(pl.Utf8, strict=False).is_in(list(TARGET_STOPS))
    )
    if filtered.height == 0:
        return []

    records: list[RawRecord] = []
    for row in filtered.select(list(REQUIRED_COLUMNS)).iter_rows(named=False):
        rec = _normalize_row(*row, fallback_date=fallback_date)
        if rec is not None:
            records.append(rec)
    return records


def read_parquet_records(
    path: Path,
    *,
    backend: str | None = None,
    fallback_date: str | None = None,
) -> list[RawRecord]:
    """Read filtered RawRecords from a single daily LAMP parquet file."""
    chosen = backend or _detect_parquet_backend()
    if chosen == "pyarrow":
        return _read_parquet_pyarrow(path, fallback_date=fallback_date)
    if chosen == "polars":
        return _read_parquet_polars(path, fallback_date=fallback_date)
    raise ValueError(f"Unsupported backend: {chosen}")


def read_csv_records(path: Path, fallback_date: str | None = None) -> list[RawRecord]:
    """Read filtered RawRecords from a CSV excerpt (e.g., trial_half.csv) for local testing."""
    records: list[RawRecord] = []
    with open(path, "r", encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        for row in reader:
            rec = _normalize_row(
                row.get("service_date"),
                row.get("route_id"),
                row.get("direction_id"),
                row.get("trip_id"),
                row.get("stop_sequence"),
                row.get("stop_id"),
                row.get("move_timestamp"),
                row.get("stop_timestamp"),
                fallback_date=fallback_date,
            )
            if rec is not None:
                records.append(rec)
    return records


# ---------------------------------------------------------------------------
# File discovery & end-to-end CLI pipeline
# ---------------------------------------------------------------------------


def discover_parquet_files(cache_dir: Path) -> list[tuple[str, Path]]:
    """Return sorted list of (YYYYMMDD, Path) for matching daily LAMP parquet files."""
    if not cache_dir.is_dir():
        raise FileNotFoundError(f"Cache directory does not exist: {cache_dir}")

    found: list[tuple[str, Path]] = []
    for entry in cache_dir.iterdir():
        if entry.is_file():
            m = PARQUET_NAME_RE.match(entry.name)
            if m:
                found.append((m.group(1).replace("-", ""), entry))

    if not found:
        for entry in cache_dir.rglob("*-subway-on-time-performance-v1.parquet"):
            if entry.is_file():
                m = PARQUET_NAME_RE.match(entry.name)
                if m:
                    found.append((m.group(1).replace("-", ""), entry))

    found.sort(key=lambda x: (x[0], str(x[1])))
    return found


def run_pipeline(
    cache_dir: Path,
    output_dir: Path,
    *,
    backend: str | None = None,
    file_reader=None,
) -> Path:
    """Process all cached daily parquet files and stream independent_routes.csv.gz."""
    files = discover_parquet_files(cache_dir)
    if file_reader is None:
        chosen_backend = backend or _detect_parquet_backend()

        def _reader(p: Path, fb: str) -> list[RawRecord]:
            return read_parquet_records(p, backend=chosen_backend, fallback_date=fb)

        file_reader = _reader

    if output_dir.suffix == ".gz":
        out_path = output_dir
        out_path.parent.mkdir(parents=True, exist_ok=True)
    else:
        output_dir.mkdir(parents=True, exist_ok=True)
        out_path = output_dir / "independent_routes.csv.gz"

    tmp_path = out_path.with_name(out_path.name + ".tmp")
    seen_service_dates: set[str] = set()
    total_files = len(files)
    zero_row_files = 0
    total_rows = 0

    try:
        with gzip.open(tmp_path, "wt", encoding="utf-8", newline="") as gz:
            writer = csv.writer(gz, lineterminator="\n")
            writer.writerow(OUTPUT_COLUMNS)

            for file_date, path in files:
                records = file_reader(path, file_date)
                if not records:
                    zero_row_files += 1
                    continue

                file_dates = {r.service_date for r in records}
                overlap = seen_service_dates & file_dates
                if overlap:
                    print(
                        f"WARNING: service_date(s) {sorted(overlap)} seen across multiple files (including {path.name})",
                        file=sys.stderr,
                    )
                seen_service_dates |= file_dates

                day_rows = process_day_records(records)
                for row in day_rows:
                    writer.writerow(row)
                    total_rows += 1

        os.replace(tmp_path, out_path)
    except Exception:
        if tmp_path.exists():
            try:
                tmp_path.unlink()
            except OSError:
                pass
        raise

    print(
        f"Processed {total_files} parquet file(s) ({zero_row_files} empty/unmatched), "
        f"wrote {total_rows} event rows to {out_path}",
        file=sys.stderr,
    )
    return out_path


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description=(
            "Reconstruct exact interval transfer arrival bounds for eastbound Green Line "
            "B/C/D/E arrivals at Park Street (70200) transferring to MBTA Red Line."
        )
    )
    parser.add_argument(
        "--cache",
        required=True,
        type=Path,
        help="Directory containing host-cached YYYY-MM-DD-subway-on-time-performance-v1.parquet files.",
    )
    parser.add_argument(
        "--output",
        required=True,
        type=Path,
        help="Output directory where independent_routes.csv.gz will be written.",
    )
    parser.add_argument(
        "--backend",
        choices=("pyarrow", "polars"),
        default=None,
        help="Optional parquet reader backend override (default: pyarrow if available, else polars).",
    )
    return parser.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    args = parse_args(argv)
    run_pipeline(cache_dir=args.cache, output_dir=args.output, backend=args.backend)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

