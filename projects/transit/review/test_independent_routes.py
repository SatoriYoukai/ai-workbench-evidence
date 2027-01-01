#!/usr/bin/env python3
"""Comprehensive verification and brute-force test suite for independent_routes.py.

Runs with standard unittest (`python3 test_independent_routes.py`) or pytest.
Tests:
  1. Exhaustive integer Cartesian-product brute-force equivalence (1,500 random instances)
  2. Half-integer / continuous real-time equivalence (plus optional Z3 SMT check)
  3. Explicit counterexamples refuting naive algorithms (cherry-picking, endpoint
     substitution, first-by-L cutoff, tie handling, long-stall blocking)
  4. Receiver chain matching (+10 sequence, strictly increasing stop_timestamp,
     move_timestamp admissibility, Park vs DT incomplete-route asymmetry)
  5. Feeder filtering and Boston EDT/EST/DST boundary handling (America/New_York)
  6. Integration diagnostics against research/trial_half.csv (including masked
     northbound coverage and DT < Park dwell-reversal event)
  7. Pipeline & gzip CSV output tests including zero-row files and parquet backend tests
"""

from __future__ import annotations

import csv
from datetime import datetime
import gzip
import itertools
from pathlib import Path
import random
import sys
import tempfile
import types
import unittest
from unittest import mock
from zoneinfo import ZoneInfo

# Allow importing independent_routes from same directory
THIS_DIR = Path(__file__).resolve().parent
if str(THIS_DIR) not in sys.path:
    sys.path.insert(0, str(THIS_DIR))

import independent_routes as ir

BOSTON_TZ = ZoneInfo("America/New_York")

try:
    import pyarrow as _pa
    import pyarrow.parquet as _pq

    HAS_PYARROW = True
except ImportError:
    HAS_PYARROW = False

try:
    import polars as _pl

    HAS_POLARS = True
except ImportError:
    HAS_POLARS = False

try:
    import z3 as _z3

    HAS_Z3 = True
except ImportError:
    HAS_Z3 = False


def brute_force_integer_bounds(
    receivers: list[ir.ReceiverTrain],
    t: int,
    delta: int,
    horizon: int = ir.HORIZON_SECONDS,
) -> tuple[int, int, set[int]]:
    """Exhaustive enumeration over all integer departure profiles d in prod [L_i, U_i]."""
    ready = t + delta
    if not receivers:
        return horizon, horizon, {horizon}

    ranges = [range(r.lo_dep, r.hi_dep + 1) for r in receivers]
    outcomes: set[int] = set()
    for profile in itertools.product(*ranges):
        feasible = [
            (profile[i], i) for i in range(len(receivers)) if profile[i] >= ready
        ]
        if not feasible:
            outcomes.add(horizon)
        else:
            earliest = min(dep for dep, _ in feasible)
            for dep, idx in feasible:
                if dep == earliest:
                    cost = min(max(receivers[idx].dest_arr - t, 0), horizon)
                    outcomes.add(cost)
    return min(outcomes), max(outcomes), outcomes


class TestExactReachabilityBruteForce(unittest.TestCase):
    def test_exhaustive_integer_brute_force_random(self) -> None:
        rng = random.Random(20261231)
        for _ in range(1500):
            n = rng.randint(0, 5)
            t = 1000
            delta = rng.choice([0, 1, 5, 133])
            trains: list[ir.ReceiverTrain] = []
            for i in range(n):
                lo = rng.randint(t + delta - 12, t + delta + 18)
                hi = lo + rng.randint(0, 7)
                if rng.random() < 0.25:
                    arr = hi + rng.randint(0, 2200)
                else:
                    arr = hi + rng.randint(0, 40)
                trains.append(ir.ReceiverTrain(lo, hi, arr, f"T{i}"))

            bf_lo, bf_hi, _ = brute_force_integer_bounds(trains, t, delta)
            got_lo, got_hi = ir.compute_exact_bounds(trains, t, delta)
            self.assertEqual(
                (got_lo, got_hi),
                (bf_lo, bf_hi),
                f"Mismatch for trains={trains}, t={t}, delta={delta}",
            )

    def test_half_integer_refinement_equivalence(self) -> None:
        """Scaling timestamps by 2 tests midpoints (x.5) and verifies Z^n == R^n."""
        rng = random.Random(999)
        for _ in range(300):
            n = rng.randint(0, 4)
            t = 100
            delta = 10
            trains = []
            for i in range(n):
                lo = rng.randint(104, 118)
                hi = lo + rng.randint(0, 4)
                arr = hi + rng.randint(0, 40)
                trains.append(ir.ReceiverTrain(lo, hi, arr, f"T{i}"))

            # Doubled grid allows half-integer departures
            scaled = [
                ir.ReceiverTrain(2 * r.lo_dep, 2 * r.hi_dep, 2 * r.dest_arr, r.trip_id)
                for r in trains
            ]
            bf2_lo, bf2_hi, _ = brute_force_integer_bounds(
                scaled, 2 * t, 2 * delta, horizon=2 * ir.HORIZON_SECONDS
            )
            got_lo, got_hi = ir.compute_exact_bounds(trains, t, delta)
            self.assertEqual((2 * got_lo, 2 * got_hi), (bf2_lo, bf2_hi))

    @unittest.skipUnless(HAS_Z3, "z3-solver not installed")
    def test_z3_real_smt_equivalence(self) -> None:
        """Verify continuous real-valued departure space R^n matches exact formula via Z3."""
        rng = random.Random(77)
        for _ in range(60):
            n = rng.randint(0, 6)
            t = 100
            delta = rng.choice([0, 10, 133])
            ready = t + delta
            trains = []
            for i in range(n):
                lo = rng.randint(ready - 20, ready + 40)
                hi = lo + rng.randint(0, 35)
                arr = hi + rng.randint(0, 2200) if rng.random() < 0.25 else hi + rng.randint(0, 80)
                trains.append(ir.ReceiverTrain(lo, hi, arr, f"T{i}"))

            outcomes: set[int] = set()
            s = _z3.Solver()
            ds = [_z3.Real(f"d_{i}") for i in range(n)]
            for i, r in enumerate(trains):
                s.add(ds[i] >= r.lo_dep, ds[i] <= r.hi_dep, ds[i] < ready)
            if s.check() == _z3.sat:
                outcomes.add(ir.HORIZON_SECONDS)

            for k, rk in enumerate(trains):
                s = _z3.Solver()
                ds = [_z3.Real(f"d_{i}") for i in range(n)]
                for i, r in enumerate(trains):
                    s.add(ds[i] >= r.lo_dep, ds[i] <= r.hi_dep)
                s.add(ds[k] >= ready)
                for i in range(n):
                    if i != k:
                        s.add(_z3.Or(ds[i] < ready, ds[i] >= ds[k]))
                if s.check() == _z3.sat:
                    outcomes.add(min(max(rk.dest_arr - t, 0), ir.HORIZON_SECONDS))

            self.assertEqual(
                ir.compute_exact_bounds(trains, t, delta),
                (min(outcomes), max(outcomes)),
            )


class TestCounterexamplesAndEdgeCases(unittest.TestCase):
    def test_counterexample_1_no_later_train_cherry_picking(self) -> None:
        """Train 1 in [150, 200] is mandatory (>= R=100) and strictly blocks Train 2 in [250, 300]."""
        trains = [
            ir.ReceiverTrain(150, 200, 300, "T1"),
            ir.ReceiverTrain(250, 300, 500, "T2"),
        ]
        # Naive cherry-picking over all U_i >= R would wrongly give (300, 500).
        self.assertEqual(ir.compute_exact_bounds(trains, t=0, delta=100), (300, 300))

    def test_counterexample_2a_endpoint_substitution_misses_hi(self) -> None:
        """Stalled overlapping train: both all-L and all-U give 300, true bounds are [300, 1500]."""
        trains = [
            ir.ReceiverTrain(50, 500, 1500, "Stalled"),
            ir.ReceiverTrain(150, 200, 300, "Normal"),
        ]
        # All-L: d=(50, 150) -> boards Normal (300).
        # All-U: d=(500, 200) -> boards Normal (300).
        # Witness for 1500: d=(100, 200) -> boards Stalled (1500).
        self.assertEqual(ir.compute_exact_bounds(trains, t=0, delta=100), (300, 1500))

    def test_counterexample_2b_endpoint_substitution_misses_lo(self) -> None:
        """Wide fast train + narrow slow train: both all-L and all-U give 700, true bounds [550, 700]."""
        trains = [
            ir.ReceiverTrain(50, 500, 550, "FastWide"),
            ir.ReceiverTrain(150, 200, 700, "SlowNarrow"),
        ]
        # Witness for 550: d=(100, 200) -> boards FastWide (550).
        self.assertEqual(ir.compute_exact_bounds(trains, t=0, delta=100), (550, 700))

    def test_counterexample_3_first_by_L_cutoff_fails_on_nested_intervals(self) -> None:
        """U* = min_{i in M} U_i = 130 (not U_1 = 500!), so Train 3 [140, 150] is unreachable."""
        trains = [
            ir.ReceiverTrain(110, 500, 600, "T1"),
            ir.ReceiverTrain(120, 130, 200, "T2"),
            ir.ReceiverTrain(140, 150, 900, "T3_Blocked"),
        ]
        # Train 3 (cost 900) cannot be boarded because Train 2 must depart in [120, 130] < 140.
        self.assertEqual(ir.compute_exact_bounds(trains, t=0, delta=100), (200, 600))

    def test_counterexample_4_boundary_ties_allowed(self) -> None:
        """All first-departure ties are allowed (both at U* and at R)."""
        # Tie at U* = 150: d=(150, 150) allows boarding either T1 or T2.
        trains_a = [
            ir.ReceiverTrain(100, 150, 300, "T1"),
            ir.ReceiverTrain(150, 200, 600, "T2"),
        ]
        self.assertEqual(ir.compute_exact_bounds(trains_a, t=0, delta=100), (300, 600))

        # Tie at R = 100: T1 can depart at 100 tying mandatory degenerate T2 at 100.
        trains_b = [
            ir.ReceiverTrain(80, 100, 250, "T1"),
            ir.ReceiverTrain(100, 100, 450, "T2"),
        ]
        self.assertEqual(ir.compute_exact_bounds(trains_b, t=0, delta=100), (250, 450))

    def test_long_stall_exceeding_horizon_still_blocks(self) -> None:
        """Train with dest_arr > t+1800 can depart at R and clip to 1800, blocking faster train."""
        trains = [
            ir.ReceiverTrain(50, 2500, 2900, "LongStall"),
            ir.ReceiverTrain(150, 200, 350, "Fast"),
        ]
        # d=(100, 200) boards LongStall -> clipped to 1800.
        self.assertEqual(ir.compute_exact_bounds(trains, t=0, delta=100), (350, 1800))

    def test_empty_mandatory_set_allows_failure_1800(self) -> None:
        """When no train has L_i >= R, all trains can depart before R => hi = 1800."""
        trains = [
            ir.ReceiverTrain(50, 120, 300, "T1"),
            ir.ReceiverTrain(80, 150, 400, "T2"),
        ]
        self.assertEqual(ir.compute_exact_bounds(trains, t=0, delta=100), (300, 1800))

    def test_no_receivers_returns_1800_1800(self) -> None:
        self.assertEqual(ir.compute_exact_bounds([], t=1000, delta=133), (1800, 1800))

    def test_idempotence_under_duplicate_receivers(self) -> None:
        trains = [
            ir.ReceiverTrain(80, 140, 300, "T1"),
            ir.ReceiverTrain(120, 180, 500, "T2"),
        ]
        dup = trains + trains
        self.assertEqual(
            ir.compute_exact_bounds(trains, t=0, delta=100),
            ir.compute_exact_bounds(dup, t=0, delta=100),
        )


class TestReceiverChainAndFeederRules(unittest.TestCase):
    def test_receiver_chain_rules_and_asymmetry(self) -> None:
        records = [
            # Valid full southbound trip, missing move_ts at 70077 -> interval [1000, 1080]
            ir.RawRecord("20261112", "Red", False, "T_ok", 70, "70075", 950, 1000),
            ir.RawRecord("20261112", "Red", False, "T_ok", 80, "70077", None, 1080),
            ir.RawRecord("20261112", "Red", False, "T_ok", 90, "70079", 1120, 1150),
            # Valid admissible move_ts on boundary (mv1 == st0) -> degenerate [2000, 2000]
            ir.RawRecord("20261112", "Red", False, "T_bdry", 70, "70075", 1950, 2000),
            ir.RawRecord("20261112", "Red", False, "T_bdry", 80, "70077", 2000, 2090),
            ir.RawRecord("20261112", "Red", False, "T_bdry", 90, "70079", 2150, 2150),
            # Inadmissible move_ts (mv1 < st0) -> falls back to full [3000, 3090]
            ir.RawRecord("20261112", "Red", False, "T_inadm", 70, "70075", 2950, 3000),
            ir.RawRecord("20261112", "Red", False, "T_inadm", 80, "70077", 2999, 3090),
            ir.RawRecord("20261112", "Red", False, "T_inadm", 90, "70079", 3201, 3200),
            # Missing 70075 only -> valid for DT (70077->70079), NOT valid for Park!
            ir.RawRecord("20261112", "Red", False, "T_dt_only", 80, "70077", 4000, 4050),
            ir.RawRecord("20261112", "Red", False, "T_dt_only", 90, "70079", 4100, 4120),
            # Missing 70077 (seq 70 -> 90 jump) -> invalid for BOTH Park and DT
            ir.RawRecord("20261112", "Red", False, "T_skip", 70, "70075", 4950, 5000),
            ir.RawRecord("20261112", "Red", False, "T_skip", 90, "70079", 5100, 5150),
            # Non-increasing stop_timestamp (st0 == st1) -> rejected
            ir.RawRecord("20261112", "Red", False, "T_noninc", 70, "70075", 5950, 6000),
            ir.RawRecord("20261112", "Red", False, "T_noninc", 80, "70077", 6000, 6000),
            ir.RawRecord("20261112", "Red", False, "T_noninc", 90, "70079", 6050, 6100),
            # Wrong sequence step (+20 instead of +10) -> rejected
            ir.RawRecord("20261112", "Red", False, "T_badseq", 70, "70075", 6950, 7000),
            ir.RawRecord("20261112", "Red", False, "T_badseq", 90, "70077", 7050, 7080),
            ir.RawRecord("20261112", "Red", False, "T_badseq", 100, "70079", 7120, 7150),
        ]

        park = {
            r.trip_id: (r.lo_dep, r.hi_dep, r.dest_arr)
            for r in ir.build_receivers_from_records(
                records, direction_id=False, stop_chain=ir.PARK_STOPS
            )
        }
        dt = {
            r.trip_id: (r.lo_dep, r.hi_dep, r.dest_arr)
            for r in ir.build_receivers_from_records(
                records, direction_id=False, stop_chain=ir.DT_STOPS
            )
        }

        self.assertEqual(
            park,
            {
                "T_ok": (1000, 1080, 1150),
                "T_bdry": (2000, 2000, 2150),
                "T_inadm": (3000, 3090, 3200),
            },
        )
        # Note T_inadm at 70079 has mv=3201 > st=3200 (inadmissible -> [3090, 3200]);
        # T_dt_only IS present in DT despite missing 70075; T_noninc is valid for 70077->70079!
        self.assertEqual(
            dt,
            {
                "T_ok": (1120, 1120, 1150),
                "T_bdry": (2150, 2150, 2150),
                "T_inadm": (3090, 3200, 3200),
                "T_dt_only": (4100, 4100, 4120),
                "T_noninc": (6050, 6050, 6100),
                "T_badseq": (7120, 7120, 7150),
            },
        )

    def test_boston_local_time_window_across_dst(self) -> None:
        # Test EDT (July 1), DST fall-back day (Nov 1), and EST (Dec 30)
        for y, m, d in [(2026, 7, 1), (2026, 11, 1), (2026, 12, 30)]:
            t_055959 = int(datetime(y, m, d, 5, 59, 59, tzinfo=BOSTON_TZ).timestamp())
            t_060000 = int(datetime(y, m, d, 6, 0, 0, tzinfo=BOSTON_TZ).timestamp())
            t_215959 = int(datetime(y, m, d, 21, 59, 59, tzinfo=BOSTON_TZ).timestamp())
            t_220000 = int(datetime(y, m, d, 22, 0, 0, tzinfo=BOSTON_TZ).timestamp())
            self.assertFalse(ir.is_in_boston_window(t_055959))
            self.assertTrue(ir.is_in_boston_window(t_060000))
            self.assertTrue(ir.is_in_boston_window(t_215959))
            self.assertFalse(ir.is_in_boston_window(t_220000))

    def test_feeder_no_future_conditioning(self) -> None:
        """Isolated Green-B eastbound arrival at 70200 with null move_ts/seq still emits event."""
        t = int(datetime(2026, 7, 15, 10, 0, 0, tzinfo=BOSTON_TZ).timestamp())
        records = [
            ir.RawRecord("20260715", "Green-B", True, "G1", None, "70200", None, t),
            # Westbound should be excluded
            ir.RawRecord("20260715", "Green-B", False, "G2", 10, "70200", t - 10, t),
            # Null stop_timestamp excluded
            ir.RawRecord("20260715", "Green-C", True, "G3", 10, "70200", t - 10, None),
        ]
        out = ir.process_day_records(records)
        self.assertEqual(len(out), 1)
        self.assertEqual(out[0].feeder_line, "Green-B")
        self.assertEqual(out[0].feeder_trip, "G1")
        # No Red receivers -> all clipped to 1800
        self.assertEqual(
            (
                out[0].park_interval_lo,
                out[0].park_interval_hi,
                out[0].dt_interval_lo,
                out[0].dt_interval_hi,
                out[0].north_interval_lo,
                out[0].north_interval_hi,
            ),
            (1800, 1800, 1800, 1800, 1800, 1800),
        )


class TestTrialHalfIntegration(unittest.TestCase):
    def test_trial_half_csv_diagnostics(self) -> None:
        trial_path = THIS_DIR / "trial_half.csv"
        if not trial_path.exists():
            self.skipTest("trial_half.csv not present")

        records = ir.read_csv_records(trial_path)
        park = ir.build_receivers_from_records(
            records, direction_id=False, stop_chain=ir.PARK_STOPS
        )
        dt = ir.build_receivers_from_records(
            records, direction_id=False, stop_chain=ir.DT_STOPS
        )
        north = ir.build_receivers_from_records(
            records, direction_id=True, stop_chain=ir.NORTH_STOPS
        )

        self.assertEqual(len(park), 60)
        self.assertEqual(len(dt), 60)
        self.assertEqual(len(north), 59)

        # Trip 77871050 (missing 70077) and edge-truncated 77871418 must be excluded
        park_ids = {r.trip_id for r in park}
        self.assertNotIn("77871050", park_ids)
        self.assertNotIn("77871418", park_ids)
        self.assertIn("77871106", park_ids)

        # Verify DT strictly beats Park at t=1794506100 (77871417 312s DTX dwell + 77871106 stall)
        park_idx = ir.ReceiverIndex(park)
        dt_idx = ir.ReceiverIndex(dt)
        self.assertEqual(park_idx.query(1794506100, ir.PARK_DELTA), (1800, 1800))
        self.assertEqual(dt_idx.query(1794506100, ir.DT_DELTA), (455, 455))

        # Northbound masked-departure sanity check: exact intervals must have 100% coverage
        masked_records = [
            ir.RawRecord(
                r.service_date,
                r.route_id,
                r.direction_id,
                r.trip_id,
                r.stop_sequence,
                r.stop_id,
                None if (r.direction_id is True and r.stop_id == "70074") else r.move_timestamp,
                r.stop_timestamp,
            )
            for r in records
        ]
        north_true_idx = ir.ReceiverIndex(north)
        north_masked_idx = ir.ReceiverIndex(
            ir.build_receivers_from_records(
                masked_records, direction_id=True, stop_chain=ir.NORTH_STOPS
            )
        )
        for t in range(1794489300, 1794507300, 60):
            tlo, thi = north_true_idx.query(t, ir.NORTH_DELTA)
            mlo, mhi = north_masked_idx.query(t, ir.NORTH_DELTA)
            self.assertEqual(tlo, thi)
            self.assertLessEqual(mlo, tlo)
            self.assertLessEqual(thi, mhi)


class TestPipelineAndParquetBackends(unittest.TestCase):
    def test_pipeline_with_zero_row_files_and_gzip_output(self) -> None:
        t = int(datetime(2026, 11, 12, 9, 0, 0, tzinfo=BOSTON_TZ).timestamp())
        sample_records = [
            ir.RawRecord("20261112", "Green-D", True, "GD1", 50, "70200", t - 20, t),
            ir.RawRecord("20261112", "Red", False, "R1", 70, "70075", t + 100, t + 120),
            ir.RawRecord("20261112", "Red", False, "R1", 80, "70077", None, t + 210),
            ir.RawRecord("20261112", "Red", False, "R1", 90, "70079", t + 350, t + 380),
            ir.RawRecord("20261112", "Red", False, "R2", 70, "70075", t + 400, t + 420),
            ir.RawRecord("20261112", "Red", False, "R2", 80, "70077", None, t + 500),
            ir.RawRecord("20261112", "Red", False, "R2", 90, "70079", t + 560, t + 590),
            ir.RawRecord("20261112", "Red", True, "RN1", 150, "70076", t + 100, t + 130),
            ir.RawRecord("20261112", "Red", True, "RN1", 160, "70074", t + 180, t + 300),
            ir.RawRecord("20261112", "Red", True, "RN1", 170, "70072", t + 360, t + 410),
        ]

        with tempfile.TemporaryDirectory() as tmp:
            cache_dir = Path(tmp) / "cache"
            out_dir = Path(tmp) / "out"
            cache_dir.mkdir()
            # Create two empty/zero-row placeholder files + one active day file
            f_empty1 = cache_dir / "2026-07-04-subway-on-time-performance-v1.parquet"
            f_active = cache_dir / "2026-11-12-subway-on-time-performance-v1.parquet"
            f_empty2 = cache_dir / "2026-12-25-subway-on-time-performance-v1.parquet"
            for f in (f_empty1, f_active, f_empty2):
                f.write_bytes(b"")

            def fake_reader(path: Path, fb_date: str) -> list[ir.RawRecord]:
                return sample_records if path == f_active else []

            out_path = ir.run_pipeline(cache_dir, out_dir, file_reader=fake_reader)
            self.assertEqual(out_path, out_dir / "independent_routes.csv.gz")
            self.assertTrue(out_path.exists())

            with gzip.open(out_path, "rt", encoding="utf-8", newline="") as gz:
                rows = list(csv.reader(gz))

            self.assertEqual(tuple(rows[0]), ir.OUTPUT_COLUMNS)
            self.assertEqual(len(rows), 2)
            # Park R=t+133: R1 in [t+120, t+210] (straddles R, arr t+380), R2 in [t+420, t+500] (arr t+590)
            # => park = [380, 590]
            # DT R=t+322: R1 departs at t+350 >= t+322 (degenerate, arr t+380) => dt = [380, 380]
            # North R=t+133: RN1 departs at t+180 >= t+133 (degenerate, arr t+410) => north = [410, 410]
            self.assertEqual(
                rows[1],
                ["20261112", "Green-D", "GD1", str(t), "380", "590", "380", "380", "410", "410"],
            )

    def test_mocked_pyarrow_reader_handles_reordered_schema_and_zero_rows(self) -> None:
        """Unit-test _read_parquet_pyarrow column lookup and filtering without pyarrow installed."""

        class FakeColumn:
            def __init__(self, values: list[object]) -> None:
                self._values = values

            def to_pylist(self) -> list[object]:
                return list(self._values)

        class FakeBatch:
            def __init__(self, data: dict[str, list[object]]) -> None:
                self.schema = types.SimpleNamespace(names=list(data.keys()))
                self._cols = [FakeColumn(v) for v in data.values()]
                self.num_rows = len(next(iter(data.values()))) if data else 0

            def column(self, idx: int) -> FakeColumn:
                return self._cols[idx]

        # Reordered schema relative to REQUIRED_COLUMNS + extra irrelevant rows
        batch_data = {
            "stop_timestamp": [1794488431, 1794488500],
            "stop_id": [70200, "99999"],
            "route_id": ["Green-E", "Orange"],
            "service_date": [20261112, 20261112],
            "direction_id": [True, False],
            "trip_id": ["T100", "T200"],
            "stop_sequence": [10, 20],
            "move_timestamp": [None, 1794488490],
        }

        class FakeParquetFile:
            def __init__(self, path: Path) -> None:
                self._empty = "empty" in path.name
                self.metadata = types.SimpleNamespace(num_rows=0 if self._empty else 2)
                self.schema_arrow = types.SimpleNamespace(
                    names=[] if self._empty else list(batch_data.keys())
                )

            def iter_batches(self, batch_size: int, columns: list[str], use_threads: bool):
                if not self._empty:
                    yield FakeBatch(batch_data)

        fake_pa = types.ModuleType("pyarrow")
        fake_pa.set_cpu_count = lambda n: None  # type: ignore[attr-defined]
        fake_pa.set_io_thread_count = lambda n: None  # type: ignore[attr-defined]
        fake_pq = types.ModuleType("pyarrow.parquet")
        fake_pq.ParquetFile = FakeParquetFile  # type: ignore[attr-defined]

        with mock.patch.dict(sys.modules, {"pyarrow": fake_pa, "pyarrow.parquet": fake_pq}):
            self.assertEqual(ir._read_parquet_pyarrow(Path("empty.parquet"), "20260701"), [])
            recs = ir._read_parquet_pyarrow(Path("data.parquet"), "20261112")
            self.assertEqual(len(recs), 1)
            self.assertEqual(recs[0].route_id, "Green-E")
            self.assertEqual(recs[0].stop_id, "70200")
            self.assertEqual(recs[0].service_date, "20261112")

    @unittest.skipUnless(HAS_PYARROW, "pyarrow not installed")
    def test_real_pyarrow_parquet_roundtrip(self) -> None:
        t = int(datetime(2026, 7, 15, 8, 30, 0, tzinfo=BOSTON_TZ).timestamp())
        schema = _pa.schema(
            [
                ("service_date", _pa.int64()),
                ("route_id", _pa.string()),
                ("direction_id", _pa.bool_()),
                ("trip_id", _pa.string()),
                ("stop_sequence", _pa.int16()),
                ("stop_id", _pa.string()),
                ("move_timestamp", _pa.int64()),
                ("stop_timestamp", _pa.int64()),
            ]
        )
        with tempfile.TemporaryDirectory() as tmp:
            cache_dir = Path(tmp) / "cache"
            out_dir = Path(tmp) / "out"
            cache_dir.mkdir()
            # Zero-row parquet file
            empty_tbl = _pa.Table.from_pydict({f.name: [] for f in schema}, schema=schema)
            _pq.write_table(
                empty_tbl, cache_dir / "2026-07-01-subway-on-time-performance-v1.parquet"
            )
            # Active parquet file
            data = {
                "service_date": [20260715, 20260715, 20260715, 20260715],
                "route_id": ["Green-B", "Red", "Red", "Red"],
                "direction_id": [True, False, False, False],
                "trip_id": ["GB1", "R1", "R1", "R1"],
                "stop_sequence": [10, 70, 80, 90],
                "stop_id": ["70200", "70075", "70077", "70079"],
                "move_timestamp": [None, t + 100, None, t + 360],
                "stop_timestamp": [t, t + 140, t + 220, t + 400],
            }
            _pq.write_table(
                _pa.Table.from_pydict(data, schema=schema),
                cache_dir / "2026-07-15-subway-on-time-performance-v1.parquet",
            )

            out_path = ir.run_pipeline(cache_dir, out_dir, backend="pyarrow")
            with gzip.open(out_path, "rt", encoding="utf-8", newline="") as gz:
                rows = list(csv.reader(gz))
            self.assertEqual(len(rows), 2)
            self.assertEqual(
                rows[1],
                ["20260715", "Green-B", "GB1", str(t), "400", "400", "400", "400", "1800", "1800"],
            )

            if HAS_POLARS:
                out_dir_pl = Path(tmp) / "out_pl"
                out_path_pl = ir.run_pipeline(cache_dir, out_dir_pl, backend="polars")
                with gzip.open(out_path_pl, "rt", encoding="utf-8", newline="") as gz:
                    rows_pl = list(csv.reader(gz))
                self.assertEqual(rows, rows_pl)


if __name__ == "__main__":
    unittest.main(verbosity=2)

