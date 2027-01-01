#!/usr/bin/env python3
"""Independent, stdlib-only NOAA CO-OPS daily_max_min chronology auditor.

Recomputes LST daily extrema directly from raw NOAA water_level / hourly_height
observations and cross-checks LST daily_max_min against GMT daily_max_min,
independent of any project code or third-party packages.

Modes:
  1. Cache replay (default): inspects sample/{stations.json.gz,daily,utc,water,hourly}
     python3 chronology_check.py --cache-dir ./sample
  2. Live minimal API verification (small targeted windows only; prints URLs & HTTP Date):
     python3 chronology_check.py --live --stations 1611400,1630000,8518750,8638610
  3. Print exact direct NOAA URLs without hitting the network:
     python3 chronology_check.py --print-urls --stations 1611400,1630000,8518750,8638610
  4. Synthetic unit tests (zero external data or network required):
     python3 chronology_check.py --self-test
"""

from __future__ import annotations

import argparse
import calendar
import csv
import datetime as dt
import gzip
import hashlib
import io
import json
import struct
import unittest
import urllib.parse
import urllib.request
from collections import Counter, defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

MDAPI_STATIONS_URL = (
    "https://api.tidesandcurrents.noaa.gov/mdapi/prod/webapi/stations.json"
    "?type=waterlevels&expand=floodlevels,datums&units=metric"
)
MDAPI_STATION_FMT = (
    "https://api.tidesandcurrents.noaa.gov/mdapi/prod/webapi/stations/{sid}.json"
    "?expand=floodlevels&units=metric"
)
DATAGETTER_URL = "https://api.tidesandcurrents.noaa.gov/api/prod/datagetter"

DEFAULT_STATIONS = ("1611400", "1630000", "8518750", "8638610")
DEFAULT_OFFSETS = {"1611400": -10, "1630000": 10, "8518750": -5, "8638610": -5}
LIVE_UTC_TARGETS = ((2020, 1), (2025, 1), (2025, 2), (2026, 1), (2026, 2))


@dataclass(frozen=True)
class Extremum:
    value_mm: int
    time_str: str
    minute: int
    pc: int
    flag: str


@dataclass(frozen=True)
class DailyPair:
    max_rec: Optional[Extremum]
    min_rec: Optional[Extremum]


@dataclass(frozen=True)
class GmtBounds:
    lo_lb: int
    lo_ub: int
    hi_lb: int
    hi_ub: int
    utc_days: Tuple[dt.date, ...]


def to_mm(val: object) -> int:
    return int(round(float(val) * 1000.0))


def hhmm_to_min(time_str: str) -> int:
    parts = time_str.strip().split(":")
    if len(parts) != 2:
        raise ValueError(f"Invalid HH:MM timestamp: {time_str!r}")
    hh, mm = int(parts[0]), int(parts[1])
    if not (0 <= hh < 24 and 0 <= mm < 60):
        raise ValueError(f"Out-of-range HH:MM timestamp: {time_str!r}")
    return hh * 60 + mm


def utc_month_crossing_date(year: int, month: int, offset_hours: int) -> Optional[dt.date]:
    """Return the local calendar date crossing UTC 1st-of-month 00:00Z, or None if offset==0."""
    if offset_hours == 0:
        return None
    if offset_hours < 0:
        return dt.date(year, month, calendar.monthrange(year, month)[1])
    return dt.date(year, month, 1)


def local_date_for_utc_month_start(utc_year: int, utc_month: int, offset_hours: int) -> Optional[dt.date]:
    """Return the local date straddling UTC (utc_year, utc_month, 1) 00:00Z."""
    if offset_hours == 0:
        return None
    utc_start = dt.date(utc_year, utc_month, 1)
    return utc_start - dt.timedelta(days=1) if offset_hours < 0 else utc_start


def predicted_slice_signature(offset_hours: int) -> Dict[str, int]:
    """Exact integer-floored completeness signature for early (<cut) and late (>=cut) slices."""
    if not (-23 <= offset_hours <= 23):
        raise ValueError(f"Unsupported UTC offset: {offset_hours}")
    if offset_hours == 0:
        return {"cut_hour": 0, "early_hours": 0, "late_hours": 24, "early_pc": 0, "late_pc": 100}
    cut_hour = offset_hours % 24
    early_hours = cut_hour
    late_hours = 24 - cut_hour
    return {
        "cut_hour": cut_hour,
        "early_hours": early_hours,
        "late_hours": late_hours,
        "early_pc": (early_hours * 100) // 24,
        "late_pc": (late_hours * 100) // 24,
    }


def classify_slice_truncation(rec: Extremum, offset_hours: int) -> str:
    """Classify a single reported extremum as complete, early_slice, late_slice, or other_partial."""
    if rec.pc == 100:
        return "complete"
    sig = predicted_slice_signature(offset_hours)
    cut_min = sig["cut_hour"] * 60
    if sig["early_pc"] == sig["late_pc"] and rec.pc == sig["early_pc"]:
        # e.g., offset == +12 (early=50%, late=50%): timestamp disambiguates
        return "early_slice" if rec.minute < cut_min else "late_slice"
    if rec.pc == sig["early_pc"] and rec.minute < cut_min:
        return "early_slice"
    if rec.pc == sig["late_pc"] and rec.minute >= cut_min:
        return "late_slice"
    return "other_partial"


def build_datagetter_url(
    station: str,
    product: str,
    begin_date: str,
    end_date: str,
    time_zone: str = "lst",
    interval: str = "",
    fmt: str = "json",
    application: str = "noaa_chronology_audit",
) -> str:
    params = [
        ("product", product),
        ("application", application),
        ("begin_date", begin_date),
        ("end_date", end_date),
        ("datum", "STND"),
        ("station", station),
        ("time_zone", time_zone),
        ("units", "metric"),
    ]
    if interval:
        params.append(("interval", interval))
    params.append(("format", fmt))
    return f"{DATAGETTER_URL}?{urllib.parse.urlencode(params)}"


def parse_daily_payload(payload: dict, kind: str) -> Tuple[dict, Dict[dt.date, DailyPair]]:
    """Parse NOAA daily_max_min JSON for kind in ('6', 'h')."""
    if kind not in ("6", "h"):
        raise ValueError(f"kind must be '6' or 'h', got {kind!r}")
    if "error" in payload:
        raise ValueError(f"NOAA API error payload: {payload['error']}")
    suf = "6Min" if kind == "6" else "Hourly"
    raw_by_day: Dict[dt.date, Dict[str, Extremum]] = defaultdict(dict)
    for block in payload.get("data", []):
        for op in ("Max", "Min"):
            key = f"daily{op}{suf}"
            for row in block.get(key, []):
                day = dt.date.fromisoformat(row[f"date{suf}"])
                if op in raw_by_day[day]:
                    raise ValueError(f"Duplicate {key} entry on {day}")
                t_str = str(row[f"time{suf}"])
                raw_by_day[day][op] = Extremum(
                    value_mm=to_mm(row[f"value{suf}"]),
                    time_str=t_str,
                    minute=hhmm_to_min(t_str),
                    pc=int(row[f"pcComplete{suf}"]),
                    flag=str(row[f"flag{suf}"]),
                )
    out = {
        d: DailyPair(max_rec=pair.get("Max"), min_rec=pair.get("Min"))
        for d, pair in raw_by_day.items()
    }
    return payload.get("metadata") or {}, out


def parse_water_level_csv(text: str) -> Dict[dt.date, List[Tuple[str, Optional[int], Tuple[str, ...], str]]]:
    """Parse NOAA water_level CSV into {date: [(HH:MM, mm_or_None, (I,F,R,L), q), ...]}."""
    reader = csv.reader(io.StringIO(text), skipinitialspace=True)
    header = [h.strip() for h in next(reader, [])]
    if len(header) != 8 or header[:3] != ["Date Time", "Water Level", "Sigma"]:
        raise ValueError(f"Unexpected water_level CSV header: {header!r}")
    by_day: Dict[dt.date, List[Tuple[str, Optional[int], Tuple[str, ...], str]]] = defaultdict(list)
    for row in reader:
        if not row or not row[0].strip():
            continue
        d_str, t_str = row[0].strip().split(" ")
        day = dt.date.fromisoformat(d_str)
        v_raw = row[1].strip()
        v_mm = None if (not v_raw or v_raw == "-") else to_mm(v_raw)
        flags = tuple(x.strip() for x in row[3:7])
        qual = row[7].strip()
        by_day[day].append((t_str, v_mm, flags, qual))
    return by_day


def parse_hourly_height_csv(text: str) -> Dict[dt.date, List[Tuple[str, Optional[int], Tuple[str, ...]]]]:
    """Parse NOAA hourly_height CSV into {date: [(HH:MM, mm_or_None, (I,L)), ...]}."""
    reader = csv.reader(io.StringIO(text), skipinitialspace=True)
    header = [h.strip() for h in next(reader, [])]
    if len(header) != 5 or header[:3] != ["Date Time", "Water Level", "Sigma"]:
        raise ValueError(f"Unexpected hourly_height CSV header: {header!r}")
    by_day: Dict[dt.date, List[Tuple[str, Optional[int], Tuple[str, ...]]]] = defaultdict(list)
    for row in reader:
        if not row or not row[0].strip():
            continue
        d_str, t_str = row[0].strip().split(" ")
        day = dt.date.fromisoformat(d_str)
        v_raw = row[1].strip()
        v_mm = None if (not v_raw or v_raw == "-") else to_mm(v_raw)
        flags = tuple(x.strip() for x in row[3:5])
        by_day[day].append((t_str, v_mm, flags))
    return by_day


def compute_gmt_bounds(
    local_date: dt.date,
    offset_hours: int,
    gmt_daily: Dict[dt.date, DailyPair],
    step_minutes: int = 6,
) -> Optional[GmtBounds]:
    """Independent interval bounds on true LST daily min/max from complete bracketing GMT summaries."""
    if offset_hours == 0:
        pair = gmt_daily.get(local_date)
        if not pair or not pair.max_rec or not pair.min_rec:
            return None
        if pair.max_rec.pc != 100 or pair.min_rec.pc != 100:
            return None
        return GmtBounds(
            pair.min_rec.value_mm,
            pair.min_rec.value_mm,
            pair.max_rec.value_mm,
            pair.max_rec.value_mm,
            (local_date,),
        )
    d0 = local_date if offset_hours < 0 else local_date - dt.timedelta(days=1)
    d1 = d0 + dt.timedelta(days=1)
    p0, p1 = gmt_daily.get(d0), gmt_daily.get(d1)
    if not (p0 and p1 and p0.max_rec and p0.min_rec and p1.max_rec and p1.min_rec):
        return None
    if any(r.pc != 100 for r in (p0.max_rec, p0.min_rec, p1.max_rec, p1.min_rec)):
        return None
    split_utc = (-offset_hours * 60) % 1440  # UTC minute corresponding to local 00:00
    a_hi, a_lo = p0.max_rec, p0.min_rec
    b_hi, b_lo = p1.max_rec, p1.min_rec
    hi_lb = max(
        a_hi.value_mm if a_hi.minute >= split_utc else a_lo.value_mm,
        b_hi.value_mm if b_hi.minute < split_utc else b_lo.value_mm,
    )
    lo_ub = min(
        a_lo.value_mm if a_lo.minute >= split_utc else a_hi.value_mm,
        b_lo.value_mm if b_lo.minute < split_utc else b_hi.value_mm,
    )
    left_hi = a_lo.value_mm if (1440 - split_utc == step_minutes and a_lo.minute >= split_utc) else a_hi.value_mm
    right_hi = b_lo.value_mm if (split_utc == step_minutes and b_lo.minute < split_utc) else b_hi.value_mm
    left_lo = a_hi.value_mm if (1440 - split_utc == step_minutes and a_hi.minute >= split_utc) else a_lo.value_mm
    right_lo = b_hi.value_mm if (split_utc == step_minutes and b_hi.minute < split_utc) else b_lo.value_mm
    return GmtBounds(min(left_lo, right_lo), lo_ub, hi_lb, max(left_hi, right_hi), (d0, d1))


def inspect_gzip_provenance(path: Path, label: str) -> Dict[str, object]:
    raw_gz = path.read_bytes()
    gz_mtime = struct.unpack("<I", raw_gz[4:8])[0] if len(raw_gz) >= 8 and raw_gz[:2] == b"\x1f\x8b" else None
    uncomp = gzip.decompress(raw_gz) if path.suffix == ".gz" else raw_gz
    return {
        "file": label,
        "gz_bytes": len(raw_gz),
        "raw_bytes": len(uncomp),
        "gz_mtime": gz_mtime,
        "sha256": hashlib.sha256(uncomp).hexdigest(),
    }


def read_text_maybe_gz(path: Path) -> str:
    if path.suffix == ".gz":
        with gzip.open(path, "rt", encoding="utf8") as fh:
            return fh.read()
    return path.read_text(encoding="utf8")


def audit_station_from_cache(cache_dir: Path, sid: str, station_meta: dict) -> dict:
    offset = int(station_meta["timezonecorr"])
    sig = predicted_slice_signature(offset)
    cut_str = f"{sig['cut_hour']:02d}:00"
    fl = station_meta.get("floodlevels") or {}
    nos_minor = to_mm(fl["nos_minor"]) if fl.get("nos_minor") is not None else None
    nws_minor = to_mm(fl["nws_minor"]) if fl.get("nws_minor") is not None else None

    report: Dict[str, object] = {
        "station": sid,
        "name": station_meta.get("name"),
        "state": station_meta.get("state"),
        "offset": offset,
        "signature": sig,
        "nos_minor_mm": nos_minor,
        "nws_minor_mm": nws_minor,
        "intervals": {},
        "raw_hourly": {},
    }

    water_by_day: Dict[dt.date, List[Tuple[str, Optional[int], Tuple[str, ...], str]]] = {}
    water_files = sorted((cache_dir / "water").glob(f"{sid}_*.csv*")) if (cache_dir / "water").exists() else []
    for wf in water_files:
        water_by_day.update(parse_water_level_csv(read_text_maybe_gz(wf)))

    reconstructed_utc: Dict[str, Dict[dt.date, DailyPair]] = {"6": {}, "h": {}}
    if water_by_day:
        utc_pts_by_day: Dict[dt.date, List[Tuple[str, int]]] = defaultdict(list)
        for day, pts in water_by_day.items():
            for t_str, v_mm, _fl, q in pts:
                if v_mm is None or q != "v":
                    continue
                dt_utc = dt.datetime.combine(day, dt.time.fromisoformat(t_str)) - dt.timedelta(hours=offset)
                utc_pts_by_day[dt_utc.date()].append((dt_utc.strftime("%H:%M"), v_mm))
        for ud, pts in utc_pts_by_day.items():
            pts.sort()
            if len(pts) == 240:
                mx6 = max(v for _, v in pts)
                mn6 = min(v for _, v in pts)
                mxt = next(t for t, v in pts if v == mx6)
                mnt = next(t for t, v in pts if v == mn6)
                reconstructed_utc["6"][ud] = DailyPair(
                    Extremum(mx6, mxt, hhmm_to_min(mxt), 100, "0"),
                    Extremum(mn6, mnt, hhmm_to_min(mnt), 100, "0"),
                )
            pts_h = [(t, v) for t, v in pts if t.endswith(":00")]
            if len(pts_h) == 24:
                mxh = max(v for _, v in pts_h)
                mnh = min(v for _, v in pts_h)
                mxt = next(t for t, v in pts_h if v == mxh)
                mnt = next(t for t, v in pts_h if v == mnh)
                reconstructed_utc["h"][ud] = DailyPair(
                    Extremum(mxh, mxt, hhmm_to_min(mxt), 100, "0"),
                    Extremum(mnh, mnt, hhmm_to_min(mnt), 100, "0"),
                )

    for kind in ("6", "h"):
        step = 6 if kind == "6" else 60
        lst_path = cache_dir / "daily" / f"{sid}_{kind}.json.gz"
        utc_path = cache_dir / "utc" / f"{sid}_{kind}.json.gz"
        _, lst_daily = parse_daily_payload(json.loads(read_text_maybe_gz(lst_path)), kind)
        _, utc_daily = parse_daily_payload(json.loads(read_text_maybe_gz(utc_path)), kind)
        utc_augmented = dict(utc_daily)
        if dt.date(2026, 1, 1) in reconstructed_utc[kind]:
            utc_augmented[dt.date(2026, 1, 1)] = reconstructed_utc[kind][dt.date(2026, 1, 1)]

        all_days = sorted(lst_daily)
        partials = []
        asymmetries = []
        complete_gmt_violations = []
        pointwise_utc_inconsistencies = []
        unbracketed_endpoints = []
        threshold_errors = []
        ny2020_date = local_date_for_utc_month_start(2020, 1, offset)
        ny2020_summary = None

        for d in all_days:
            pair = lst_daily[d]
            mx, mn = pair.max_rec, pair.min_rec
            if mx is None or mn is None:
                asymmetries.append({"date": d.isoformat(), "reason": "missing_partner"})
                continue
            if mx.pc != mn.pc:
                asymmetries.append(
                    {
                        "date": d.isoformat(),
                        "max": {"val": mx.value_mm, "t": mx.time_str, "pc": mx.pc},
                        "min": {"val": mn.value_mm, "t": mn.time_str, "pc": mn.pc},
                    }
                )
            for op, rec in (("Max", mx), ("Min", mn)):
                dt_u = dt.datetime.combine(d, dt.time.fromisoformat(rec.time_str)) - dt.timedelta(hours=offset)
                ud = dt_u.date()
                if ud in utc_daily and utc_daily[ud].max_rec and utc_daily[ud].min_rec:
                    if not (utc_daily[ud].min_rec.value_mm <= rec.value_mm <= utc_daily[ud].max_rec.value_mm):
                        pointwise_utc_inconsistencies.append(
                            {"date": d.isoformat(), "op": op, "val": rec.value_mm, "utc_date": ud.isoformat()}
                        )

            b_strict = compute_gmt_bounds(d, offset, utc_daily, step)
            if b_strict is None and d in (all_days[0], all_days[-1]):
                unbracketed_endpoints.append(d.isoformat())

            b_aug = compute_gmt_bounds(d, offset, utc_augmented, step)
            if mx.pc == 100 and mn.pc == 100 and b_aug is not None:
                if not (b_aug.hi_lb <= mx.value_mm <= b_aug.hi_ub and b_aug.lo_lb <= mn.value_mm <= b_aug.lo_ub):
                    complete_gmt_violations.append({"date": d.isoformat(), "max": mx.value_mm, "min": mn.value_mm})

            if d == ny2020_date:
                ny2020_summary = {
                    "date": d.isoformat(),
                    "max": {"val": mx.value_mm, "t": mx.time_str, "pc": mx.pc, "class": classify_slice_truncation(mx, offset)},
                    "min": {"val": mn.value_mm, "t": mn.time_str, "pc": mn.pc, "class": classify_slice_truncation(mn, offset)},
                    "gmt_hi": [b_aug.hi_lb, b_aug.hi_ub] if b_aug else None,
                    "gmt_lo": [b_aug.lo_lb, b_aug.lo_ub] if b_aug else None,
                }

            if mx.pc < 100 or mn.pc < 100:
                entry = {
                    "date": d.isoformat(),
                    "max": {"val": mx.value_mm, "t": mx.time_str, "pc": mx.pc, "class": classify_slice_truncation(mx, offset)},
                    "min": {"val": mn.value_mm, "t": mn.time_str, "pc": mn.pc, "class": classify_slice_truncation(mn, offset)},
                    "gmt_hi": [b_aug.hi_lb, b_aug.hi_ub] if b_aug else None,
                    "gmt_lo": [b_aug.lo_lb, b_aug.lo_ub] if b_aug else None,
                }
                if nos_minor is not None and b_aug is not None:
                    if mx.value_mm < nos_minor <= b_aug.hi_lb:
                        entry["nos_minor_status"] = "PROVEN_FALSE_NEGATIVE"
                        threshold_errors.append(entry)
                    elif mx.value_mm < nos_minor <= b_aug.hi_ub:
                        entry["nos_minor_status"] = "AMBIGUOUS_STRADDLES_THRESHOLD"
                    elif b_aug.hi_lb >= nos_minor and mx.value_mm >= nos_minor:
                        entry["nos_minor_status"] = "TRUE_POSITIVE_SCREENED_IF_PC100"
                partials.append(entry)

        raw_checked = 0
        raw_nonboundary_diffs = 0
        raw_boundary_rows = []
        tie_stats: Counter = Counter()
        for d in sorted(water_by_day):
            if d not in lst_daily:
                continue
            pts = [
                (t, v)
                for (t, v, _fl, q) in water_by_day[d]
                if v is not None and q == "v" and (kind == "6" or t.endswith(":00"))
            ]
            expected_n = 240 if kind == "6" else 24
            if len(pts) != expected_n:
                continue
            raw_checked += 1
            f_max = max(v for _, v in pts)
            f_min = min(v for _, v in pts)
            early = [v for t, v in pts if t < cut_str]
            late = [v for t, v in pts if t >= cut_str]
            e_max, e_min = max(early), min(early)
            l_max, l_min = max(late), min(late)
            mx, mn = lst_daily[d].max_rec, lst_daily[d].min_rec
            vmap = dict(pts)
            is_full_match = (
                mx is not None
                and mn is not None
                and mx.value_mm == f_max
                and mn.value_mm == f_min
                and vmap.get(mx.time_str) == mx.value_mm
                and vmap.get(mn.time_str) == mn.value_mm
                and mx.pc == 100
                and mn.pc == 100
            )
            if not is_full_match:
                if d != utc_month_crossing_date(d.year, d.month, offset):
                    raw_nonboundary_diffs += 1
                raw_boundary_rows.append(
                    {
                        "date": d.isoformat(),
                        "full_max": f_max,
                        "full_min": f_min,
                        "early_max": e_max,
                        "early_min": e_min,
                        "late_max": l_max,
                        "late_min": l_min,
                        "rep_max": (mx.value_mm, mx.time_str, mx.pc) if mx else None,
                        "rep_min": (mn.value_mm, mn.time_str, mn.pc) if mn else None,
                        "err_max_mm": (mx.value_mm - f_max) if mx else None,
                        "err_min_mm": (mn.value_mm - f_min) if mn else None,
                        "max_matches_late": bool(mx and mx.value_mm == l_max and mx.time_str >= cut_str and vmap.get(mx.time_str) == l_max),
                        "min_matches_late": bool(mn and mn.value_mm == l_min and mn.time_str >= cut_str and vmap.get(mn.time_str) == l_min),
                        "max_matches_full": bool(mx and mx.value_mm == f_max and vmap.get(mx.time_str) == f_max),
                    }
                )
            else:
                mx_ts = [t for t, v in pts if v == f_max]
                mn_ts = [t for t, v in pts if v == f_min]
                if len(mx_ts) > 1:
                    pos = "first" if mx.time_str == mx_ts[0] else ("last" if mx.time_str == mx_ts[-1] else "mid")
                    tie_stats[f"Max:{pos}"] += 1
                if len(mn_ts) > 1:
                    pos = "first" if mn.time_str == mn_ts[0] else ("last" if mn.time_str == mn_ts[-1] else "mid")
                    tie_stats[f"Min:{pos}"] += 1

        utc_raw_checked = 0
        utc_raw_diffs = 0
        for ud, rec_pair in sorted(reconstructed_utc[kind].items()):
            if ud not in utc_daily:
                continue
            utc_raw_checked += 1
            up = utc_daily[ud]
            if (
                not up.max_rec
                or not up.min_rec
                or up.max_rec.value_mm != rec_pair.max_rec.value_mm
                or up.min_rec.value_mm != rec_pair.min_rec.value_mm
                or up.max_rec.pc != 100
                or up.min_rec.pc != 100
            ):
                utc_raw_diffs += 1

        ep_start = lst_daily[all_days[0]]
        ep_end = lst_daily[all_days[-1]]
        report["intervals"][kind] = {
            "lst_days": len(all_days),
            "date_span": [all_days[0].isoformat(), all_days[-1].isoformat()],
            "utc_days": len(utc_daily),
            "lst_partials_count": len(partials),
            "lst_partials": partials,
            "utc_partials_count": sum(
                1 for p in utc_daily.values() if not p.max_rec or not p.min_rec or p.max_rec.pc < 100 or p.min_rec.pc < 100
            ),
            "ny2020_check": ny2020_summary,
            "endpoints": {
                "start": {
                    "date": all_days[0].isoformat(),
                    "max": (ep_start.max_rec.value_mm, ep_start.max_rec.time_str, ep_start.max_rec.pc),
                    "min": (ep_start.min_rec.value_mm, ep_start.min_rec.time_str, ep_start.min_rec.pc),
                },
                "end": {
                    "date": all_days[-1].isoformat(),
                    "max": (ep_end.max_rec.value_mm, ep_end.max_rec.time_str, ep_end.max_rec.pc),
                    "min": (ep_end.min_rec.value_mm, ep_end.min_rec.time_str, ep_end.min_rec.pc),
                },
                "unbracketed_by_unpadded_gmt": unbracketed_endpoints,
            },
            "asymmetries": asymmetries,
            "complete_gmt_violations": complete_gmt_violations,
            "pointwise_utc_inconsistencies": pointwise_utc_inconsistencies,
            "threshold_false_negatives": threshold_errors,
            "raw_water_days_checked": raw_checked,
            "raw_water_nonboundary_diffs": raw_nonboundary_diffs,
            "raw_water_boundary_checks": raw_boundary_rows,
            "raw_water_tie_stats": dict(tie_stats),
            "utc_raw_days_checked": utc_raw_checked,
            "utc_raw_diffs": utc_raw_diffs,
        }

    hourly_files = sorted((cache_dir / "hourly").glob(f"{sid}_*.csv*")) if (cache_dir / "hourly").exists() else []
    if hourly_files:
        h_by_day = {}
        for hf in hourly_files:
            h_by_day.update(parse_hourly_height_csv(read_text_maybe_gz(hf)))
        _, lst_h = parse_daily_payload(json.loads(read_text_maybe_gz(cache_dir / "daily" / f"{sid}_h.json.gz")), "h")
        h_diffs = 0
        for d, pts in sorted(h_by_day.items()):
            valid = [(t, v) for t, v, _fl in pts if v is not None]
            if len(valid) != 24 or d not in lst_h:
                h_diffs += 1
                continue
            vmap = dict(valid)
            mx, mn = lst_h[d].max_rec, lst_h[d].min_rec
            if (
                mx is None
                or mn is None
                or mx.value_mm != max(v for _, v in valid)
                or mn.value_mm != min(v for _, v in valid)
                or vmap.get(mx.time_str) != mx.value_mm
                or vmap.get(mn.time_str) != mn.value_mm
                or mx.pc != 100
                or mn.pc != 100
            ):
                h_diffs += 1
        report["raw_hourly"] = {
            "files": [f.name for f in hourly_files],
            "days_checked": len(h_by_day),
            "discrepancies": h_diffs,
        }

    return report


def run_cache_audit(cache_dir: Path, stations: Sequence[str]) -> dict:
    stations_path = cache_dir / "stations.json.gz"
    st_payload = json.loads(read_text_maybe_gz(stations_path))
    smap = {s["id"]: s for s in st_payload["stations"]}
    htf = [
        s
        for s in st_payload["stations"]
        if s.get("tidal") and s.get("HTFhistorical") and (s.get("floodlevels") or {}).get("nos_minor") is not None
    ]
    provenance = [inspect_gzip_provenance(stations_path, "stations.json.gz")]
    for sid in stations:
        for rel in (f"daily/{sid}_6.json.gz", f"daily/{sid}_h.json.gz", f"utc/{sid}_6.json.gz", f"utc/{sid}_h.json.gz"):
            p = cache_dir / rel
            if p.exists():
                provenance.append(inspect_gzip_provenance(p, rel))

    results = [audit_station_from_cache(cache_dir, sid, smap[sid]) for sid in stations]
    return {
        "mode": "cache_replay",
        "cache_dir": str(cache_dir.resolve()),
        "total_stations_in_snapshot": len(st_payload["stations"]),
        "htf_minor_stations_count": len(htf),
        "provenance_sample": provenance,
        "stations": results,
    }


def build_targeted_live_plan(stations: Sequence[str], window_check: bool = False) -> List[dict]:
    plan = []
    for sid in stations:
        offset = DEFAULT_OFFSETS.get(sid, -5)
        for uy, um in LIVE_UTC_TARGETS:
            bday = local_date_for_utc_month_start(uy, um, offset)
            if bday is None:
                continue
            b_str = bday.strftime("%Y%m%d")
            w_beg = (bday - dt.timedelta(days=2)).strftime("%Y%m%d")
            w_end = (bday + dt.timedelta(days=2)).strftime("%Y%m%d")
            urls = {
                "water_level": build_datagetter_url(sid, "water_level", b_str, b_str, time_zone="lst", fmt="csv"),
                "daily_6_lst": build_datagetter_url(sid, "daily_max_min", w_beg, w_end, time_zone="lst", interval="6"),
                "daily_h_lst": build_datagetter_url(sid, "daily_max_min", w_beg, w_end, time_zone="lst", interval=""),
                "daily_6_gmt": build_datagetter_url(sid, "daily_max_min", w_beg, w_end, time_zone="gmt", interval="6"),
            }
            if window_check:
                urls["daily_6_lst_1day"] = build_datagetter_url(sid, "daily_max_min", b_str, b_str, time_zone="lst", interval="6")
                urls["daily_h_lst_1day"] = build_datagetter_url(sid, "daily_max_min", b_str, b_str, time_zone="lst", interval="")
            plan.append(
                {
                    "station": sid,
                    "offset": offset,
                    "utc_boundary": f"{uy:04d}-{um:02d}-01T00:00Z",
                    "local_date": bday.isoformat(),
                    "urls": urls,
                }
            )
    return plan


def fetch_url(url: str, timeout: int = 20) -> Tuple[int, Optional[str], bytes]:
    req = urllib.request.Request(url, headers={"User-Agent": "noaa-chronology-audit/1.0"})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.status, resp.headers.get("Date"), resp.read()


def run_live_audit(stations: Sequence[str], window_check: bool = False) -> dict:
    """Run minimal targeted live NOAA API checks (only a few days per boundary; no bulk downloads)."""
    out: Dict[str, object] = {
        "mode": "live_api",
        "utc_run_time": dt.datetime.now(dt.timezone.utc).isoformat(),
        "checks": [],
        "errors": [],
    }
    for sid in stations:
        offset = DEFAULT_OFFSETS.get(sid)
        try:
            st_url = MDAPI_STATION_FMT.format(sid=sid)
            _, _, body = fetch_url(st_url)
            st_json = json.loads(body.decode("utf8"))
            offset = int(st_json["stations"][0]["timezonecorr"])
        except Exception as exc:
            out["errors"].append({"station": sid, "stage": "metadata", "error": f"{type(exc).__name__}: {exc}"})
            if offset is None:
                continue

        sig = predicted_slice_signature(offset)
        cut_str = f"{sig['cut_hour']:02d}:00"
        for uy, um in LIVE_UTC_TARGETS:
            bday = local_date_for_utc_month_start(uy, um, offset)
            if bday is None:
                continue
            b_str = bday.strftime("%Y%m%d")
            w_beg = (bday - dt.timedelta(days=2)).strftime("%Y%m%d")
            w_end = (bday + dt.timedelta(days=2)).strftime("%Y%m%d")
            row: Dict[str, object] = {
                "station": sid,
                "offset": offset,
                "utc_boundary": f"{uy:04d}-{um:02d}-01T00:00Z",
                "local_date": bday.isoformat(),
                "urls": {},
            }
            try:
                wl_url = build_datagetter_url(sid, "water_level", b_str, b_str, time_zone="lst", fmt="csv")
                row["urls"]["water_level"] = wl_url
                _, wl_date, wl_bytes = fetch_url(wl_url)
                row["http_date_water"] = wl_date
                w_days = parse_water_level_csv(wl_bytes.decode("utf8"))
                pts6 = [(t, v) for t, v, _fl, q in w_days.get(bday, []) if v is not None and q == "v"]
                ptsh = [(t, v) for t, v in pts6 if t.endswith(":00")]
                row["raw_n6"] = len(pts6)
                row["raw_nh"] = len(ptsh)
                if pts6:
                    e6 = [v for t, v in pts6 if t < cut_str]
                    l6 = [v for t, v in pts6 if t >= cut_str]
                    row["raw_6"] = {"full": [max(v for _, v in pts6), min(v for _, v in pts6)], "early": [max(e6), min(e6)], "late": [max(l6), min(l6)]}
                if ptsh:
                    eh = [v for t, v in ptsh if t < cut_str]
                    lh = [v for t, v in ptsh if t >= cut_str]
                    row["raw_h"] = {"full": [max(v for _, v in ptsh), min(v for _, v in ptsh)], "early": [max(eh), min(eh)], "late": [max(lh), min(lh)]}

                for kind, interval in (("6", "6"), ("h", "")):
                    d_url = build_datagetter_url(sid, "daily_max_min", w_beg, w_end, time_zone="lst", interval=interval)
                    row["urls"][f"daily_{kind}"] = d_url
                    _, d_date, d_bytes = fetch_url(d_url)
                    _, daily_map = parse_daily_payload(json.loads(d_bytes.decode("utf8")), kind)
                    pair = daily_map.get(bday)
                    row[f"daily_{kind}"] = {
                        "http_date": d_date,
                        "max": (pair.max_rec.value_mm, pair.max_rec.time_str, pair.max_rec.pc) if pair and pair.max_rec else None,
                        "min": (pair.min_rec.value_mm, pair.min_rec.time_str, pair.min_rec.pc) if pair and pair.min_rec else None,
                    }
                    if window_check:
                        s_url = build_datagetter_url(sid, "daily_max_min", b_str, b_str, time_zone="lst", interval=interval)
                        row["urls"][f"daily_{kind}_1day"] = s_url
                        _, _, s_bytes = fetch_url(s_url)
                        _, s_map = parse_daily_payload(json.loads(s_bytes.decode("utf8")), kind)
                        row[f"daily_{kind}_1day_equal"] = (s_map.get(bday) == pair)
                out["checks"].append(row)
            except Exception as exc:
                out["errors"].append({"station": sid, "local_date": bday.isoformat(), "error": f"{type(exc).__name__}: {exc}"})
    return out


def print_human_summary(report: dict) -> None:
    if report["mode"] == "cache_replay":
        print(f"=== NOAA CO-OPS CHRONOLOGY AUDIT (CACHE REPLAY: {report['cache_dir']}) ===")
        print(
            f"Station snapshot: {report['total_stations_in_snapshot']} total, "
            f"{report['htf_minor_stations_count']} tidal HTFhistorical with nos_minor"
        )
        print("Provenance sample (all gz_mtime=0 implies stripped archive timestamps; no .meta.json sidecars):")
        for p in report["provenance_sample"][:5]:
            print(f"  {p['file']:26s} gz_mtime={p['gz_mtime']} raw={p['raw_bytes']:7d}B sha256={p['sha256'][:16]}...")
        for st in report["stations"]:
            sig = st["signature"]
            print(
                f"\n--- {st['station']} {st['name']} ({st['state']}, offset={st['offset']:+d}, "
                f"cut={sig['cut_hour']:02d}:00, early={sig['early_pc']}%, late={sig['late_pc']}%, "
                f"nos_minor={st['nos_minor_mm']}mm) ---"
            )
            for kind in ("6", "h"):
                iv = st["intervals"][kind]
                print(
                    f"  [{kind}] days={iv['lst_days']} ({iv['date_span'][0]}..{iv['date_span'][1]}) | "
                    f"LST_partials={iv['lst_partials_count']} UTC_partials={iv['utc_partials_count']} | "
                    f"asym={len(iv['asymmetries'])} | complete_GMT_viol={len(iv['complete_gmt_violations'])} | "
                    f"pt_UTC_incons={len(iv['pointwise_utc_inconsistencies'])} | "
                    f"raw_water_checked={iv['raw_water_days_checked']} (nonboundary_diffs={iv['raw_water_nonboundary_diffs']}) | "
                    f"utc_raw_checked={iv['utc_raw_days_checked']} (diffs={iv['utc_raw_diffs']})"
                )
                ny = iv["ny2020_check"]
                if ny:
                    print(
                        f"    PRIOR-YEAR UTC 2020-01-01 ({ny['date']}): "
                        f"Max={ny['max']['val']}@{ny['max']['t']}(pc={ny['max']['pc']},{ny['max']['class']}) "
                        f"Min={ny['min']['val']}@{ny['min']['t']}(pc={ny['min']['pc']},{ny['min']['class']}) | "
                        f"GMT_hi={ny['gmt_hi']} GMT_lo={ny['gmt_lo']}"
                    )
                ep = iv["endpoints"]
                print(
                    f"    ENDPOINTS: start={ep['start']['date']} Max={ep['start']['max']} Min={ep['start']['min']} | "
                    f"end={ep['end']['date']} Max={ep['end']['max']} Min={ep['end']['min']} | "
                    f"unbracketed_unpadded_gmt={ep['unbracketed_by_unpadded_gmt']}"
                )
                if iv["asymmetries"]:
                    for a in iv["asymmetries"]:
                        print(f"    HOURLY ASYMMETRY {a['date']}: Max={a['max']} vs Min={a['min']}")
                if iv["threshold_false_negatives"]:
                    for fn in iv["threshold_false_negatives"]:
                        print(
                            f"    NOS_MINOR FALSE NEGATIVE {fn['date']}: repMax={fn['max']['val']}mm "
                            f"@{fn['max']['t']}(pc={fn['max']['pc']}) < {st['nos_minor_mm']}mm <= GMT_hi={fn['gmt_hi']}"
                        )
                for rb in iv["raw_water_boundary_checks"]:
                    print(
                        f"    RAW {rb['date']}: full=[{rb['full_max']},{rb['full_min']}] "
                        f"early=[{rb['early_max']},{rb['early_min']}] late=[{rb['late_max']},{rb['late_min']}] | "
                        f"repMax={rb['rep_max']} (err={rb['err_max_mm']:+d}mm) repMin={rb['rep_min']} (err={rb['err_min_mm']:+d}mm)"
                    )
            if st["raw_hourly"]:
                rh = st["raw_hourly"]
                print(f"  [hourly_height] files={rh['files']} days={rh['days_checked']} discrepancies={rh['discrepancies']}")
    else:
        print(json.dumps(report, indent=2))


class ChronologySelfTests(unittest.TestCase):
    def test_floor_signatures_all_study_offsets(self) -> None:
        expected = {
            -11: (13, 54, 45),
            -10: (14, 58, 41),
            -8: (16, 66, 33),
            -6: (18, 75, 25),
            -5: (19, 79, 20),
            -4: (20, 83, 16),
            10: (10, 41, 58),
            12: (12, 50, 50),
        }
        for off, (cut, epc, lpc) in expected.items():
            sig = predicted_slice_signature(off)
            self.assertEqual((sig["cut_hour"], sig["early_pc"], sig["late_pc"]), (cut, epc, lpc))

    def test_ambiguous_plus12_disambiguated_by_time(self) -> None:
        early = Extremum(2100, "05:30", 330, 50, "0")
        late = Extremum(2200, "18:00", 1080, 50, "0")
        self.assertEqual(classify_slice_truncation(early, 12), "early_slice")
        self.assertEqual(classify_slice_truncation(late, 12), "late_slice")

    def test_non_split_outage_is_other_partial(self) -> None:
        outage = Extremum(1223, "07:12", 432, 99, "0")
        self.assertEqual(classify_slice_truncation(outage, -10), "other_partial")

    def test_gmt_bounds_negative_and_positive_offsets(self) -> None:
        gmt = {
            dt.date(2025, 1, 31): DailyPair(
                Extremum(2757, "15:00", 900, 100, "0"),
                Extremum(778, "21:06", 1266, 100, "0"),
            ),
            dt.date(2025, 2, 1): DailyPair(
                Extremum(2569, "02:54", 174, 100, "0"),
                Extremum(843, "22:00", 1320, 100, "0"),
            ),
        }
        b = compute_gmt_bounds(dt.date(2025, 1, 31), -5, gmt, 6)
        self.assertIsNotNone(b)
        self.assertEqual((b.lo_lb, b.lo_ub, b.hi_lb, b.hi_ub), (778, 778, 2757, 2757))
        self.assertIsNone(compute_gmt_bounds(dt.date(2025, 12, 31), -5, gmt, 6))
        self.assertIsNone(compute_gmt_bounds(dt.date(2016, 1, 1), 10, gmt, 6))

    def test_crossing_date_mapping_and_csv_parsing(self) -> None:
        self.assertEqual(local_date_for_utc_month_start(2025, 2, -5), dt.date(2025, 1, 31))
        self.assertEqual(local_date_for_utc_month_start(2025, 2, 10), dt.date(2025, 2, 1))
        self.assertIsNone(local_date_for_utc_month_start(2025, 2, 0))
        sample_csv = (
            "Date Time, Water Level, Sigma, O or I (for verified), F, R, L, Quality \n"
            "2025-01-31 10:00,2.757,0.010,0,0,0,0,v\n"
            "2025-01-31 16:00,0.778,0.010,0,0,0,0,v\n"
            "2025-01-31 19:00,2.024,0.010,0,0,0,0,v\n"
            "2025-01-31 21:54,2.569,0.010,0,0,0,0,v\n"
        )
        parsed = parse_water_level_csv(sample_csv)
        day_pts = parsed[dt.date(2025, 1, 31)]
        self.assertEqual(len(day_pts), 4)
        self.assertEqual(day_pts[0][1], 2757)
        self.assertEqual(day_pts[1][1], 778)
        payload = {
            "metadata": {"id": "8518750"},
            "data": [
                {"dailyMaxHourly": [{"dateHourly": "2025-01-31", "timeHourly": "10:00", "valueHourly": 2.757, "pcCompleteHourly": 100, "flagHourly": "0"}]},
                {"dailyMinHourly": [{"dateHourly": "2025-01-31", "timeHourly": "19:00", "valueHourly": 2.024, "pcCompleteHourly": 20, "flagHourly": "0"}]},
            ],
        }
        _, daily = parse_daily_payload(payload, "h")
        p = daily[dt.date(2025, 1, 31)]
        self.assertEqual(p.max_rec.pc, 100)
        self.assertEqual(p.min_rec.pc, 20)
        self.assertEqual(classify_slice_truncation(p.max_rec, -5), "complete")
        self.assertEqual(classify_slice_truncation(p.min_rec, -5), "late_slice")


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(description="Stdlib-only NOAA daily_max_min chronology auditor.")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--cache-dir", type=Path, default=Path("sample"), help="Replay local cache directory (default: ./sample)")
    mode.add_argument("--live", action="store_true", help="Run tiny targeted live NOAA CO-OPS API checks")
    mode.add_argument("--print-urls", action="store_true", help="Print direct targeted NOAA API URLs without network access")
    mode.add_argument("--self-test", action="store_true", help="Run built-in synthetic unit tests")
    parser.add_argument(
        "--stations",
        default=",".join(DEFAULT_STATIONS),
        help="Comma-separated station IDs (default: 1611400,1630000,8518750,8638610)",
    )
    parser.add_argument("--window-check", action="store_true", help="With --live/--print-urls, include 1-day vs 5-day window check")
    parser.add_argument("--json-out", type=Path, default=None, help="Write full structured JSON report to this path")
    args = parser.parse_args(argv)

    if args.self_test:
        suite = unittest.defaultTestLoader.loadTestsFromTestCase(ChronologySelfTests)
        res = unittest.TextTestRunner(verbosity=2).run(suite)
        return 0 if res.wasSuccessful() else 1

    stations = [s.strip() for s in args.stations.split(",") if s.strip()]
    if args.print_urls:
        report = {"mode": "url_plan", "plan": build_targeted_live_plan(stations, window_check=args.window_check)}
    elif args.live:
        report = run_live_audit(stations, window_check=args.window_check)
    else:
        report = run_cache_audit(args.cache_dir, stations)

    if args.json_out:
        args.json_out.write_text(json.dumps(report, indent=2), encoding="utf8")
    print_human_summary(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
