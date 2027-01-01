"""Independent offline validation of period_points.csv and period_bounds.csv.

Python 3.10+, standard library. Raw downloads and the two tables are read only.
No imports from the study and no use of its intermediate daily or feature files.
"""
import argparse
import calendar
import csv
import datetime as dt
import gzip
import hashlib
import io
import json
import os
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

START = dt.date(2016, 1, 1)
STOP = dt.date(2026, 1, 1)
DELTA = dt.timedelta(days=1)
N = (STOP - START).days
DAYS = [(START + i * DELTA).isoformat() for i in range(N)]
MONTHS = defaultdict(list)
YEARS = defaultdict(list)
for d in DAYS:
    MONTHS[d[:7]].append(d)
    YEARS[d[:4]].append(d)
PERIODS = {**MONTHS, **YEARS}
MONITOR = ('2024-01', '2024-12', '2025-01', '2025-12', '2026-01')
NO_DATA = (0, False, None, None)
HASHES = set()


def check(condition, *reason):
    if not condition:
        raise ValueError(reason)


def millimetres(value):
    """Accept numeric strings as decimals, checking that all values are on the mm grid."""
    s = str(value)
    a, _, b = s.lstrip('-').partition('.')
    check(len(b) <= 3 or not b[3:].strip('0'), 'finer than mm', s)
    z = int(a) * 1000 + int(b[:3].ljust(3, '0'))
    return -z if s.startswith('-') else z


def payload(path, **expected):
    src = RAW / (path + '.gz')
    meta = json.loads((RAW / (path + '.meta.json')).read_text(encoding='utf-8'))
    body = gzip.decompress(src.read_bytes())
    check(len(body) == meta['bytes'] and hashlib.sha256(body).hexdigest() == meta['sha256'], src)
    q = parse_qs(urlsplit(meta['url']).query)
    check(all(q.get(k) == [v] for k, v in expected.items()), src, q, expected)
    HASHES.add(path)
    return body


def get_daily(sid, step, zone, folder, file=None, years=None):
    """Keyed by ISO local or GMT date. Fields are value, minute, pct and inferred flag."""
    suffix = 'Hourly' if step == 60 else '6Min'
    file = file or sid + ('_h' if step == 60 else '_6')
    extra = {} if step == 60 else {'interval': '6'}
    raw = payload(folder + '/' + file + '.json', product='daily_max_min', time_zone=zone,
                  station=sid, units='metric', datum='STND', **extra)
    body = json.loads(raw, parse_float=str)
    if 'error' in body:
        check('No data' in str(body['error']), file, body['error'])
        return {}
    check(body['metadata']['id'] == sid, file)
    summary = defaultdict(dict)
    for block in body['data']:
        for k in ('max', 'min'):
            for r in block.get('daily' + k.title() + suffix, ()):
                d = r['date' + suffix]
                if years is not None and d[:4] not in years:
                    continue
                hour, minute = map(int, r['time' + suffix].split(':'))
                check(0 <= hour < 24 and 0 <= minute < 60 and not minute % step, file, r)
                check(k not in summary[d], 'duplicate', file, d, k)
                summary[d][k] = (millimetres(r['value' + suffix]), 60 * hour + minute,
                                  int(r['pcComplete' + suffix]), int(r['flag' + suffix]))
    return summary


def csv_records(data, cols):
    reader = csv.reader(io.StringIO(data.decode('utf-8')), skipinitialspace=True)
    header = [s.strip() for s in next(reader)]
    check(len(header) == cols and header[:3] == ['Date Time', 'Water Level', 'Sigma'], header)
    for r in reader:
        if len(r) == 1 and 'No data' in r[0]:
            continue
        check(len(r) == cols, 'unexpected CSV structure', r)
        yield r


def compact(grid, flags):
    vals = [v for v in grid if v is not None]
    if not vals:
        return NO_DATA
    return len(vals), len(vals) == len(grid) and not any(flags), max(vals), min(vals)


def hourly(sid, offset, years=range(2016, 2026)):
    """Absolute day + hour indexing, shifted only once to extract the GMT grid."""
    count = N * 24
    values = [None] * count
    flags = bytearray(count)
    for y in years:
        b = payload(f'hourly/{sid}_{y}.csv', station=sid, product='hourly_height', datum='STND',
                    units='metric', time_zone='lst', begin_date=f'{y}0101', end_date=f'{y}1231')
        prev = -1
        for stamp, v, _, inferred, limit in csv_records(b, 5):
            t = dt.datetime.fromisoformat(stamp)
            pos = 24 * (t.date() - START).days + t.hour
            check(t.year == y and not t.minute and prev < pos < count, sid, stamp, prev, pos)
            prev = pos
            if v.strip() not in ('', '-'):
                values[pos] = millimetres(v)
                flags[pos] = inferred.strip() != '0' or limit.strip() != '0'
    for label, shift in (('LST', 0), ('GMT', offset)):
        out = {}
        for di, day in enumerate(DAYS):
            if int(day[:4]) not in years:
                continue
            p = di * 24 + shift
            a, b = max(0, p), min(count, p + 24)
            n, clean, high, low = compact(values[a:b], flags[a:b])
            out[day] = n, clean and n == 24, high, low
        yield label, out


def six_grid(sid, stamp, monthly=False):
    """Read exact six-minute slots, omitting missing and nonverified readings."""
    key = stamp.replace('-', '')
    if monthly:
        y, m = int(stamp[:4]), int(stamp[5:])
        first, last = key + '01', key + str(calendar.monthrange(y, m)[1])
        folder = 'water'
    else:
        first = last = key
        folder = 'boundary'
    b = payload(f'{folder}/{sid}_{key}.csv', product='water_level', datum='STND',
                station=sid, time_zone='lst', units='metric', begin_date=first, end_date=last)
    grids = defaultdict(lambda: [None] * 240)
    flags = defaultdict(lambda: bytearray(240))
    seen = set()
    for r in csv_records(b, 8):
        d = r[0][:10]
        t = dt.time.fromisoformat(r[0][11:])
        check(d.startswith(stamp) and t.minute % 6 == 0 and r[0] not in seen, sid, stamp, r[0])
        seen.add(r[0])
        if r[1].strip() in ('', '-') or r[7].strip() != 'v':
            continue
        i = t.hour * 10 + t.minute // 6
        grids[d][i] = millimetres(r[1])
        flags[d][i] = any(z.strip() != '0' for z in r[3:7])
    return {d: compact(g, flags[d]) for d, g in grids.items()}


def compare(tab, key, computed):
    original = tab.pop(key)
    calculated = {k: '' if v is None else str(v) for k, v in computed.items()}
    check(original == calculated, key, {k: (original.get(k), calculated.get(k))
                                       for k in original.keys() | calculated.keys()
                                       if original.get(k) != calculated.get(k)})


def period(sid, th, zone, step, label, days, records, summaries):
    """Full periods only. Reaggregate daily values from independently indexed points."""
    nfull = sum(records.get(d, NO_DATA)[0] == 1440 // step for d in days)
    paired = sum(len(summaries.get(d, {})) == 2 for d in days)
    keep = nfull == paired == len(days)
    o = dict(station=sid, zone=zone, step=step, period=label, days=len(days),
             full_days=nfull, paired_days=paired, eligible=int(keep), threshold=th,
             all_points_unflagged=int(keep and all(records[d][1] for d in days)))
    for k, choose, j, sign in [('max', max, 2, 1), ('min', min, 3, -1)]:
        good = [d for d in days if k in summaries.get(d, {}) and summaries[d][k][2] == 100]
        true = date = rep = pc = gap = gap_pc = None
        if keep:
            date = choose(days, key=lambda d: records[d][j])
            true = records[date][j]
            rep = choose(summaries[d][k][0] for d in days)
            pc = choose((summaries[d][k][0] for d in good), default=None)
            gap = sign * (true - rep)
            gap_pc = sign * (true - pc) if pc is not None else None
        o[k + '_incomplete'] = len(days) - len(good)
        o[k + '_direct'] = true
        o[k + '_first_date'] = date
        o[k + '_reported'] = rep
        o[k + '_complete_only'] = pc
        o[k + '_gap_mm'] = gap
        o[k + '_complete_gap_mm'] = gap_pc
        if k == 'max':
            o['reached'] = int(true >= th) if keep else None
            o['lost'] = int(rep < th <= true) if keep else None
            o['lost_complete_only'] = int(pc < th <= true) if pc is not None else None
    return o


def usable_gmt(gmt):
    result = {}
    for date, x in gmt.items():
        if len(x) != 2 or any(r[2:] != (100, 0) for r in x.values()):
            continue
        a, b = x['min'], x['max']
        if a[0] <= b[0] and (a[0] == b[0] or a[1] != b[1]):
            result[dt.date.fromisoformat(date).toordinal()] = (a, b)
    return result


def gmt_range(first, last, hours):
    """Integer absolute minutes, left closed and right open."""
    start = 1440 * dt.date.fromisoformat(first).toordinal() - 60 * hours
    stop = 1440 * (dt.date.fromisoformat(last).toordinal() + 1) - 60 * hours
    return start, stop, range(start // 1440, (stop - 1) // 1440 + 1)


def intervals(days, hours, gmt):
    """Project the whole LST period to GMT directly, without daily LST bounds."""
    left, right, utc_days = gmt_range(days[0], days[-1], hours)
    n = sum(all(k in gmt for k in gmt_range(d, d, hours)[2]) for d in days)
    if n < len(days):
        return n, {}
    check(all(k in gmt for k in utc_days), days[0], days[-1])
    floors, ceilings, hits = [], [], []
    for utc in utc_days:
        low, high = gmt[utc]
        floors.append(low[0])
        ceilings.append(high[0])
        for v, minute, _, _ in (low, high):
            if left <= utc * 1440 + minute < right:
                hits.append(v)
    return n, {'max': (max(floors + hits), max(ceilings)),
               'min': (min(floors), min(ceilings + hits))}


def witnesses(sid, th, offset, label, days, local, crossings, gmt):
    """Only a valid witness can prove a gap. Failure to witness a gap is inconclusive."""
    selected = [d for d in days if d in crossings]
    full = [d for d in selected if crossings[d][0] == 240]
    bounded, edges = intervals(days, offset, gmt)
    paired = sum(len(local.get(d, {})) == 2 for d in days)
    ok = paired == len(days)
    o = dict(station=sid, period=label, days=len(days), threshold=th, paired_days=paired,
             crossing_days=len(selected), full_crossings=len(full),
             clean_crossings=sum(crossings[d][1] for d in full), bounded_days=bounded)
    for k, choose, j, sign in [('max', max, 2, 1), ('min', min, 3, -1)]:
        rep = choose(local[d][k][0] for d in days) if ok else None
        date = choose(full, key=lambda d: crossings[d][j], default=None)
        value = crossings[date][j] if date else None
        diff = max(0, (value - rep) * sign) if date and ok else None
        lo, hi = edges.get(k, (None, None))
        lower = lo if k == 'max' else hi
        infer = max(0, sign * (lower - rep)) if edges and ok else None
        o[k + '_reported'] = rep
        o[k + '_witness'] = value
        o[k + '_date'] = date
        o[k + '_proven_gap_mm'] = diff
        o[k + '_lo'] = lo
        o[k + '_hi'] = hi
        o[k + '_pinned'] = int(lo == hi) if edges else None
        o[k + '_conditional_gap_mm'] = infer
        if k == 'max':
            o['lost_witness'] = int(rep < th <= value) if date and ok else None
            o['lost_bound'] = int(rep < th <= lo) if edges and ok else None
    return o


def read_table(name, fields, stations):
    table = {}
    with (RESULTS / name).open(encoding='utf-8-sig', newline='') as f:
        for row in csv.DictReader(f):
            if row['station'] not in stations:
                continue
            key = tuple(row[k] for k in fields)
            check(key not in table, 'duplicate row', key)
            table[key] = row
    return table


def stations():
    body = json.loads(payload('stations.json', units='metric', type='waterlevels'), parse_float=str)
    return {s['id']: (int(s['timezonecorr']), millimetres(s['floodlevels']['nos_minor']))
            for s in body['stations'] if s['tidal'] and s['HTFhistorical']
            and (s.get('floodlevels') or {}).get('nos_minor') is not None}


def count_row(rows, keys):
    return [sum(bool(r[k]) for r in rows) for k in keys]


def report(complete, sparse):
    print('NOAA response hashes checked', len(HASHES))
    print('period_points matched', len(complete), 'period_bounds matched', len(sparse))
    for zone, step in [('LST', 60), ('GMT', 60), ('LST', 6)]:
        for years in ('all', '2025'):
            for n in [7, 4]:
                rows = [r for r in complete if r['zone'] == zone and r['step'] == step
                        and len(r['period']) == n and (years == 'all' or r['period'].startswith(years))]
                if not rows:
                    continue
                ok = [r for r in rows if r['eligible']]
                clean = [r for r in ok if r['all_points_unflagged']]
                def totals(data):
                    check(all(r[f'{k}_gap_mm'] >= 0 for r in data for k in ['max', 'min']), zone, years)
                    affected = sum(bool(r['max_gap_mm'] or r['min_gap_mm']) for r in data)
                    return [len(data), *count_row(data, ['max_gap_mm', 'min_gap_mm']), affected,
                            *count_row(data, ['reached', 'lost', 'max_complete_gap_mm',
                                               'min_complete_gap_mm', 'lost_complete_only'])]
                print(zone, step, years, 'months' if n == 7 else 'years', len(rows), 'eligible', totals(ok),
                      'all clear', totals(clean))
    print('Fields: retained, high missed, low missed, either, reached, lost, '
          'high gap when screening, low gap when screening, lost when screening')
    for n in [7, 4]:
        rows = [r for r in sparse if len(r['period']) == n]
        available = [r for r in rows if r['max_proven_gap_mm'] is not None]
        with_bounds = [r for r in rows if r['max_conditional_gap_mm'] is not None]
        print('Six-minute 2025', 'months' if n == 7 else 'years',
              'all, paired, witness eligible, all crossings full, bounds eligible:',
              len(rows), sum(r['days'] == r['paired_days'] for r in rows), len(available),
              sum(r['full_crossings'] == r['crossing_days'] for r in available), len(with_bounds))
        for name, data, tag, lost in [('witness', available, 'proven', 'lost_witness'),
                                      ('GMT', with_bounds, 'conditional', 'lost_bound')]:
            fields = ['max_' + tag + '_gap_mm', 'min_' + tag + '_gap_mm']
            print(name, 'high, low, either, lost:', *count_row(data, fields),
                  sum(bool(r[fields[0]] or r[fields[1]]) for r in data), sum(r[lost] for r in data))
        for row in available:
            if row['lost_witness']:
                print('Direct witness of changed status', row['station'], row['period'], row['max_date'],
                      row['max_reported'], '<', row['threshold'], '<=', row['max_witness'])


def audit(ids):
    sites = stations()
    check(len(sites) == 133, 'wrong frame', len(sites))
    known = {min(sid for sid, (h, _) in sites.items() if h == z) for z, _ in sites.values()}
    known.update(('8518750', '8638610', '9414290'))
    chosen = set(ids) if ids else set(sites)
    check(chosen <= sites.keys(), chosen.difference(sites))
    a = read_table('period_points.csv', ['station', 'zone', 'step', 'period'], chosen)
    b = read_table('period_bounds.csv', ['station', 'period'], chosen)
    direct, limited = [], []
    for i, sid in enumerate(sorted(chosen), 1):
        offset, th = sites[sid]
        for zone, raw in hourly(sid, offset):
            summary = get_daily(sid, 60, zone.lower(), 'daily' if zone == 'LST' else 'utc')
            for label, days in PERIODS.items():
                r = period(sid, th, zone, 60, label, days, raw, summary)
                compare(a, (sid, zone, '60', label), r)
                direct.append(r)
        local = get_daily(sid, 6, 'lst', 'daily', years={'2024', '2025'})
        gmt = get_daily(sid, 6, 'gmt', 'utc', years={'2024', '2025'})
        if offset < 0:
            gmt.update(get_daily(sid, 6, 'gmt', 'edge'))
        valid_gmt = usable_gmt(gmt)
        grid = {}
        if sid in known:
            local.update(get_daily(sid, 6, 'lst', 'control', sid + '_202601'))
            for label in MONITOR:
                month = six_grid(sid, label, monthly=True)
                grid.update(month)
                days = [label + f'-{d:02d}' for d in range(1, 32)]
                r = period(sid, th, 'LST', 6, label, days, month, local)
                compare(a, (sid, 'LST', '6', label), r)
                direct.append(r)
        crossings = {}
        for m in range(1, 13):
            dates = MONTHS[f'2025-{m:02d}']
            d = dates[-1 if offset < 0 else 0]
            if sid not in known or m not in (1, 12):
                grid.update(six_grid(sid, d))
            crossings[d] = grid.get(d, NO_DATA)
        for label, days in PERIODS.items():
            if label.startswith('2025'):
                r = witnesses(sid, th, offset, label, days, local, crossings, valid_gmt)
                compare(b, (sid, label), r)
                limited.append(r)
        if i % 20 == 0:
            print('verified', i, 'stations', flush=True)
    check(not a and not b, 'extra rows', len(a), len(b))
    report(direct, limited)


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    default = Path(__file__).resolve().parents[2]
    cli.add_argument('--raw', type=Path, default=Path(os.getenv('TIDE_RAW', str(default / 'raw'))))
    cli.add_argument('--results', type=Path, default=default / 'results')
    cli.add_argument('--stations', nargs='+', help='optional subset of station IDs')
    args = cli.parse_args()
    RAW = args.raw
    RESULTS = args.results
    audit(args.stations)

