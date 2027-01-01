"""Replay three aggregation counterexamples. Python >=3.10, no network."""
import csv, gzip, hashlib, io, json, datetime as dt
from decimal import Decimal
from pathlib import Path
from urllib.parse import urlsplit, parse_qs

HERE = Path(__file__).resolve().parent
BASE = HERE / 'inputs'

def require(test, label):
    if not test:
        raise ValueError(label)

def read(name, station=None, product=None):
    src = BASE / name
    meta = json.loads(src.with_suffix(src.suffix + '.meta.json').read_text(encoding='utf8'))
    body = gzip.decompress(src.with_suffix(src.suffix + '.gz').read_bytes())
    require(len(body) == meta['bytes'] and meta['file'] == name + '.gz', name)
    require(hashlib.sha256(body).hexdigest() == meta['sha256'], name)
    url = urlsplit(meta['url'])
    require(url.hostname == 'api.tidesandcurrents.noaa.gov' and url.scheme == 'https', name)
    query = parse_qs(url.query)
    require(query['units'] == ['metric'], name)
    if station:
        required = dict(station=station, product=product, datum='STND', time_zone='lst')
        if product == 'daily_max_min':
            if '_6.' in name:
                required['interval'] = '6'
            else:
                require('interval' not in query, name)
        for k, v in required.items():
            require(query.get(k) == [v], (name, k))
    return body.decode('utf8')

def mm(value):
    x = Decimal(str(value)) * 1000
    require(x == int(x), value)
    return int(x)

def highs(sid, tag, date_prefix):
    src = read('daily/' + sid + '_' + tag + '.json', sid, 'daily_max_min')
    obj = json.loads(src, parse_float=Decimal)
    require(obj['metadata']['id'] == sid, sid)
    suffix = '6Min' if tag == '6' else 'Hourly'
    result = {}
    for block in obj['data']:
        for x in block.get('dailyMax' + suffix, []):
            date = x['date' + suffix]
            if date.startswith(date_prefix):
                require(date not in result, date)
                result[date] = (mm(x['value' + suffix]), int(x['pcComplete' + suffix]))
    return result

def samples(src, start, step, count):
    result = {}
    for r in csv.reader(io.StringIO(src), skipinitialspace=True):
        if not r or not r[0][:1].isdigit():
            continue
        stamp = dt.datetime.fromisoformat(r[0])
        if not start <= stamp < start + dt.timedelta(minutes=step * count):
            continue
        require(stamp not in result, stamp)
        if step == 6:
            require(len(r) == 8 and r[-1] == 'v' and r[3:7] == ['0'] * 4, r)
        else:
            require(len(r) == 5 and r[3:] == ['0', '0'], r)
        result[stamp] = mm(r[1])
    expected = {start + dt.timedelta(minutes=i * step) for i in range(count)}
    require(set(result) == expected, start)
    return result


def calendar(start, days):
    return {(start.date() + dt.timedelta(days=k)).isoformat() for k in range(days)}

def report(sid, label, d, vals, threshold):
    peak = max(vals.values())
    when = min(t for t, v in vals.items() if v == peak)
    reported = max(v for v, p in d.values())
    screened = max(v for v, p in d.values() if p == 100)
    event_day = when.date().isoformat()
    require(reported < threshold <= peak, sid)
    print(sid, label, 'STND mm')
    print('  Daily highs:', len(d), 'maximum:', reported, '100% only:', screened)
    print('  Day of witness:', event_day, 'daily high:', d[event_day][0], 'completeness:', d[event_day][1])
    print('  Threshold:', threshold, 'witness:', peak, 'at', when.isoformat(timespec='minutes'), 'LST')
    print('  All checked points:', len(vals), 'at or above:', sum(x >= threshold for x in vals.values()))
    print('  Period high exceeds maximum of daily fields by at least', peak - reported, 'mm')

def main():
    stations = json.loads(read('stations.json'), parse_float=Decimal)['stations']
    thresholds = {s['id']: mm(s['floodlevels']['nos_minor']) for s in stations
                  if s['id'] in {'9447130', '8652587', '8410140'}}
    for sid, day in [('9447130', '20250331'), ('8652587', '20251031')]:
        d = highs(sid, '6', '2025-')
        require(set(d) == calendar(dt.datetime(2025, 1, 1), 365), sid)
        src = read('boundary/' + sid + '_' + day + '.csv', sid, 'water_level')
        vals = samples(src, dt.datetime.strptime(day, '%Y%m%d'), 6, 240)
        report(sid, '2025 six-minute, one-day witness', d, vals, thresholds[sid])
    sid = '8410140'
    d = highs(sid, 'h', '2025-02-')
    start = dt.datetime(2025, 2, 1)
    require(set(d) == calendar(start, 28), sid)
    src = read('hourly/' + sid + '_2025.csv', sid, 'hourly_height')
    vals = samples(src, start, 60, 28 * 24)
    report(sid, 'February 2025 hourly, full month', d, vals, thresholds[sid])

if __name__ == '__main__':
    main()
