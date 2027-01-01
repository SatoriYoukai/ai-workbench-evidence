"""Build a standalone, offline inspector for CO-OPS LST calendar checks (Python 3.10+)."""
import argparse
import calendar
import csv
from collections import Counter, defaultdict
from datetime import date, time, timedelta
from decimal import Decimal
import gzip
import hashlib
import io
import json
import os
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

HERE = Path(__file__).resolve().parent
BASE = HERE.parent
HOST = "https://api.tidesandcurrents.noaa.gov"
ENDPOINT = HOST + "/api/prod/datagetter"
CONTROLS = [("8594900", "2004-12-31", 6, "complete"),
            ("1611400", "2001-02-28", 6, "gap")]
FIELDS = ("station name state offset_hours lst_date spacing_min piece point_flags_clear "
          "reported_max_pc reported_min_pc reported_max_mm grid_max_mm reported_min_mm "
          "grid_min_mm max_difference_mm min_difference_mm nos_minor_mm grid_reaches "
          "reported_reaches changes_threshold_result daily_query grid_query").split()


def require(ok, message):
    if not ok:
        raise ValueError(message)


def digest(raw):
    return hashlib.sha256(raw).hexdigest()


def decode_mm(value):
    v = Decimal(str(value)) * 1000
    require(v.is_finite() and v == int(v), f"Not a millimetre value: {value!r}")
    return int(v)


def minute(stamp, step):
    t = time.fromisoformat(stamp)
    require(t.tzinfo is None and not (t.minute % step or t.second or t.microsecond),
            f"Time off the {step} min grid: {stamp}")
    return t.hour * 60 + t.minute


def read_blob(raw, file):
    """Check uncompressed response bytes, the same object hashed by collect.py."""
    path = raw / file
    meta = json.loads(path.with_suffix(".meta.json").read_text(encoding="utf8"))
    data = gzip.decompress(path.read_bytes())
    require(meta["file"] == file and meta["bytes"] == len(data) and meta["sha256"] == digest(data),
            f"Response failed integrity check: {file}")
    require(meta["url"].startswith(HOST + "/"), f"Unexpected URL in {file}")
    return data, {k: meta[k] for k in ("url", "sha256", "http_date")}


def check_query(url, sid, days, step, daily):
    product = "daily_max_min" if daily else ("water_level" if step == 6 else "hourly_height")
    require(url.split("?")[0] == ENDPOINT, f"Unknown origin: {url}")
    q = parse_qs(urlsplit(url).query, strict_parsing=True)
    for key, value in dict(station=sid, product=product, datum="STND", units="metric",
                           time_zone="lst", format="json" if daily else "csv").items():
        require(q.get(key) == [value], f"Wrong {key} in {url}")
    require(q.get("interval") == (["6"] if daily and step == 6 else None), f"Interval: {url}")
    for d in days:
        require(q["begin_date"][0] <= d.replace("-", "") <= q["end_date"][0], f"Date outside {url}")


def compact_urls(sid, d, step):
    products = ("daily_max_min", "water_level" if step == 6 else "hourly_height")
    for j, product in enumerate(products):
        margin = timedelta(days=1-j)
        interval = "&interval=6" if j == 0 and step == 6 else ""
        yield (f"{ENDPOINT}?product={product}&application=climateretrofit"
               f"&begin_date={d-margin:%Y%m%d}&end_date={d+margin:%Y%m%d}"
               f"&datum=STND&station={sid}&time_zone=lst&units=metric"
               f"{interval}&format={'csv' if j else 'json'}")


def file_names(raw, sid, d, step):
    if step == 60:
        return f"daily/{sid}_h.json.gz", f"hourly/{sid}_{d.year}.csv.gz"
    summary = (f"daily/{sid}_6.json.gz" if d.year >= 2016 else
               f"control/{sid}_{1996 if d.year < 2006 else 2006}.json.gz")
    series = f"water/{sid}_{d:%Y%m}.csv.gz"
    if not (raw / series).is_file():
        series = f"boundary/{sid}_{d:%Y%m%d}.csv.gz"
    return summary, series


def summaries(data, sid, step, cases):
    obj = json.loads(data)
    require(str(obj["metadata"]["id"]) == sid, f"Wrong station in daily response for {sid}")
    suffix = "6Min" if step == 6 else "Hourly"
    for group in obj["data"]:
        for key, op in (("h", "Max"), ("l", "Min")):
            for row in group.get("daily" + op + suffix, ()):
                day = row["date" + suffix]
                if day not in cases:
                    continue
                require(key not in cases[day], f"Duplicate {op} at {sid} {day}")
                pc = int(row["pcComplete" + suffix])
                require(0 <= pc <= 100, f"Invalid completeness at {sid} {day}")
                cases[day][key] = [decode_mm(row["value" + suffix]),
                                   minute(row["time" + suffix], step), pc, int(row["flag" + suffix])]


def points(data, step, cases):
    rows = csv.reader(io.StringIO(data.decode("utf-8-sig")), skipinitialspace=True)
    header = [s.strip() for s in next(rows)]
    flag_headers = ["O or I (for verified)", "F", "R", "L", "Quality"] if step == 6 else ["I", "L"]
    require(header == ["Date Time", "Water Level", "Sigma", *flag_headers], f"Unexpected header: {header!r}")
    expected = ["0", "0", "0", "0", "v"] if step == 6 else ["0", "0"]
    seen = set()
    for row in rows:
        if not row or row[0][:10] not in cases:
            continue
        require(len(row) == len(header), f"Bad CSV row: {row}")
        d, stamp = row[0].split()
        k = minute(stamp, step) // step
        require((d, k) not in seen, f"Duplicate point: {row[0]}")
        seen.add((d, k))
        c = cases[d]
        flags = [v.strip() for v in row[3:]]
        if flags != expected:
            c["f"][str(k)] = flags
        if row[1].strip() not in ("", "-"):
            require(step == 60 or flags[-1] == "v", f"Unverified reading in {row}")
            c["x"][k] = decode_mm(row[1])
        if row[2].strip() not in ("", "-"):
            c["s"][k] = decode_mm(row[2])
    for day in cases:
        require(all((day, k) in seen for k in range(1440 // step)), f"Missing timestamp on {day}")


def verify(c, site, row):
    sid, ds, step, piece = c["id"], c["d"], c["t"], c["m"]
    key = (sid, ds, step)
    d = date.fromisoformat(ds)
    x, high, low = c["x"], c["h"], c["l"]
    off, th = site["offset"], site["th"]
    cut = (off % 24) * 60 // step
    require(0 < cut < len(x), f"Offset does not split local day: {key}")
    require(d.day == (1 if off > 0 else calendar.monthrange(d.year, d.month)[1]),
            f"Not a UTC month boundary: {key}")
    for value, stamp, _, _ in (high, low):
        require(x[stamp // step] == value, f"Reported value not attained at reported time: {key}")
    if piece == "gap":
        require(row is None and x.count(None) == 140 and high[2] == low[2] == 41 and
                all(v is None for v in x[:cut]) and all(v is not None for v in x[cut:]) and
                max(x[cut:]) == high[0] and min(x[cut:]) == low[0], f"Gap control changed: {key}")
        return
    require(None not in x, f"Missing point in a full grid: {key}")
    top, bottom = max(x), min(x)
    for stamp, func in ((high, max), (low, min)):
        value, t, pc, _ = stamp
        if piece == "complete" or (piece == "late_low_only" and func is max):
            a, b = 0, len(x)
        elif piece == "early":
            a, b = 0, cut
        elif piece in ("late", "late_low_only"):
            a, b = cut, len(x)
        else:
            raise ValueError(f"Unrecognized classification {piece} at {key}")
        require(a <= t // step < b and pc == (b-a)*100 // len(x) and func(x[a:b]) == value,
                f"Extremum, time or percentage inconsistent: {key} {stamp}")
    if row is None:
        require(piece == "complete" and not c["f"], f"Invalid complete control: {key}")
        return
    test = [sid, site["name"], site["state"], off, ds, step, piece, int(not c["f"]),
            high[2], low[2], high[0], top, low[0], bottom, top-high[0], bottom-low[0],
            th, int(top >= th), int(high[0] >= th), int((top >= th) != (high[0] >= th)),
            *compact_urls(sid, d, step)]
    for field, expected in zip(FIELDS, test, strict=True):
        require(str(expected) == row[field], f"{key} {field}: {expected!r} != {row[field]!r}")


def collect(table, raw, controls=True):
    table_data = table.read_bytes()
    reader = csv.DictReader(io.StringIO(table_data.decode("utf-8-sig")))
    require(reader.fieldnames == FIELDS, f"Unexpected table columns: {reader.fieldnames}")
    records = list(reader)
    require(records, "Empty derived table")
    station_blob, station_info = read_blob(raw, "stations.json.gz")
    require(station_info["url"].startswith(HOST + "/mdapi/prod/webapi/stations.json?") and
            parse_qs(urlsplit(station_info["url"]).query)["units"] == ["metric"], "Metadata URL")
    stations = {str(x["id"]): x for x in json.loads(station_blob)["stations"]}
    sites, sources, entries = {}, {}, {}
    # Only one decompressed raw file is live at a time. A file can cover multiple dates.
    groups = defaultdict(dict)
    items = [(x["station"], x["lst_date"], int(x["spacing_min"]), x["piece"]) for x in records]
    if controls:
        items.extend(CONTROLS)
    for sid, ds, step, piece in items:
        require(step in (6, 60) and sid.isdigit(), f"Bad key: {sid}, {step}")
        day = date.fromisoformat(ds)
        site = stations[sid]
        sites[sid] = dict(name=site["name"], state=site["state"], offset=int(site["timezonecorr"]),
                          th=decode_mm(site["floodlevels"]["nos_minor"]))
        key = (sid, ds, step)
        require(key not in entries, f"Duplicate case: {key}")
        daily, series = file_names(raw, sid, day, step)
        c = entries[key] = dict(id=sid, d=ds, t=step, m=piece, a=daily, b=series,
                                x=[None]*(1440 // step), s=[None]*(1440 // step), f={})
        groups[(sid, step, daily, True)][ds] = c
        groups[(sid, step, series, False)][ds] = c
    for (sid, step, file, daily), cases in groups.items():
        data, info = read_blob(raw, file)
        check_query(info["url"], sid, cases, step, daily)
        sources[file] = info
        if daily:
            summaries(data, sid, step, cases)
        else:
            points(data, step, cases)
    for i, c in enumerate(entries.values()):
        verify(c, sites[c["id"]], records[i] if i < len(records) else None)
    return dict(tableHash=digest(table_data), meta=station_info, sites=sites, sources=sources,
                fields=FIELDS, count=len(records), rows=list(entries.values()))


def render(db):
    template = (HERE / "page.html").read_text(encoding="utf8")
    template = template.replace("__COOPS_STYLE__", (HERE / "style.css").read_text(encoding="utf8"))
    template = template.replace("__COOPS_SCRIPT__", (HERE / "logic.js").read_text(encoding="utf8"))
    token = "__COOPS_DATA__"
    require(template.count(token) == 1, "Expected a single data token")
    payload = json.dumps(db, separators=(",", ":"), ensure_ascii=False, allow_nan=False)
    return template.replace(token, payload.replace("<", "\\u003c")).encode("utf8")


def describe(db):
    rows = db["rows"][:db["count"]]
    changes = [c for c in rows if (max(c["x"]) >= db["sites"][c["id"]]["th"]) !=
               (c["h"][0] >= db["sites"][c["id"]]["th"])]
    n_days = lambda rows: len({(c["id"], c["d"]) for c in rows})
    return dict(rows=len(rows), station_days=n_days(rows), stations=len({c["id"] for c in rows}),
                grid_points=sum(len(c["x"]) for c in rows), changed_rows=len(changes),
                changed_station_days=n_days(changes), classifications=dict(Counter(c["m"] for c in rows)),
                same_extrema=sum(c["h"][0] == max(c["x"]) and c["l"][0] == min(c["x"]) for c in rows),
                nonzero_point_flags=sum(bool(c["f"]) for c in rows),
                nonzero_summary_flags=sum(bool(c["h"][3] or c["l"][3]) for c in rows),
                controls=len(db["rows"])-len(rows), responses=len(db["sources"])+1,
                table_sha256=db["tableHash"])


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--table", type=Path, default=BASE/"results"/"derived_extrema.csv")
    p.add_argument("--raw", type=Path, default=Path(os.environ.get("TIDE_RAW", BASE/"raw")))
    p.add_argument("--out", type=Path, default=HERE/"index.html")
    p.add_argument("--no-controls", action="store_true", help="For rebuilding smaller cache subsets")
    p.add_argument("--check", action="store_true", help="Verify that the output matches a fresh build")
    args = p.parse_args()
    db = collect(args.table, args.raw, not args.no_controls)
    html = render(db)
    require(digest(args.table.read_bytes()) == db["tableHash"], "Input table changed during build")
    if args.check:
        require(args.out.read_bytes() == html, f"Outdated or modified HTML: {args.out}")
    else:
        args.out.write_bytes(html)
    print(json.dumps({**describe(db), "html_bytes": len(html), "html_sha256": digest(html)}, indent=2))


if __name__ == "__main__":
    main()

