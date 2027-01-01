"""Lightweight arithmetic and fixture checks for METHODS section 4, after check_periods.py.

No network, project imports, or external packages. --annual can point to a copy of
the portable examples outside the study. Original comparisons use --raw if present.
"""
from pathlib import Path
from decimal import Decimal
import argparse, csv, datetime as dt, gzip, hashlib, io, json, os

ROOT = Path(__file__).resolve().parent.parent.parent
cli = argparse.ArgumentParser(description=__doc__)
cli.add_argument('--raw', type=Path, default=Path(os.getenv('TIDE_RAW', str(ROOT / 'raw'))))
cli.add_argument('--annual', type=Path, default=ROOT / 'annual')
cli.add_argument('--results', type=Path, default=ROOT / 'results')
args = cli.parse_args()


def check(test, *label):
    if not test:
        raise ValueError(label)


def table(name):
    with (args.results / name).open(encoding='utf-8-sig', newline='') as f:
        return list(csv.DictReader(f))


p, b = table('period_points.csv'), table('period_bounds.csv')
x = [r for r in p if r['zone'] == 'LST' and r['step'] == '60' and len(r['period']) == 7 and r['eligible'] == '1']
changes = [r for r in x if r['lost'] == '1']
clear = [r for r in changes if r['all_points_unflagged'] == '1']
robust = [r for r in x if int(r['max_reported']) + 20 < int(r['threshold']) <= int(r['max_direct']) - 20]
changes_100 = [r for r in x if r['lost_complete_only'] == '1']
n = sum(bool(int(r['max_complete_gap_mm']) or int(r['min_complete_gap_mm'])) for r in x)
check(changes == changes_100 and all(r['period'].startswith('2025') for r in changes), 'changes')
check([len(x), n, len(changes), len(clear), len(robust)] == [15760, 137, 11, 9, 6], 'counts')
print('LST hourly months: full, gaps if screening, lost, lost and flag-free, robust to 20 mm',
      len(x), n, len(changes), len(clear), len(robust))
print('Of the 11 changed months, with first maximum on March 31, 2025:',
      sum(r['max_first_date'] == '2025-03-31' for r in changes))
for size, expected in ((7, 1408), (4, 64)):
    y = [r for r in b if len(r['period']) == size and r['max_lo']]
    same = sum(r['max_lo'] == r['max_hi'] for r in y)
    check(same == expected, 'max endpoints', size)
    print('GMT-conditional high pinned / available', ('months' if size == 7 else 'years'), same, len(y))


lost = [r for r in b if r['lost_witness'] == '1']
months = {(r['station'], r['max_date']) for r in lost if len(r['period']) == 7}
years = {(r['station'], r['max_date']) for r in lost if len(r['period']) == 4}
check(len(months) == 8 and len(years) == 2 and years.issubset(months), 'threshold witnesses')
check(all(r['clean_crossings'] == '1' for r in lost if len(r['period']) == 7), 'witness flags')
print('All eight monthly threshold witnesses are flag-free, including both annual examples.')


def mm(x):
    d = 1000 * Decimal(str(x))
    check(d == int(d), 'non-integer mm', x)
    return int(d)


files = set()


def read(path):
    folder = args.annual / 'inputs'
    parts = (path + '.gz', path + '.meta.json')
    for name in parts:
        if args.raw.exists():
            check((args.raw / name).read_bytes() == (folder / name).read_bytes(), 'snapshot', name)
            files.add(name)
    body = gzip.decompress((folder / parts[0]).read_bytes())
    meta = json.loads((folder / parts[1]).read_text(encoding='utf-8'))
    check(hashlib.sha256(body).hexdigest() == meta['sha256'], path)
    return body.decode('utf-8')


frame = {s['id']: s for s in json.loads(read('stations.json'), parse_float=Decimal)['stations']}
for sid, label, witness, expected in (
    ('9447130', '2025', '2025-03-31', (6502, 6521, 6542, '05:18', 6)),
    ('8652587', '2025', '2025-10-31', (1646, 1662, 1665, '02:06', 5)),
    ('8410140', '2025-02', '2025-02-28', (7961, 8072, 8209, '11:00', 1)),
):
    annual = len(label) == 4
    suffix = '6Min' if annual else 'Hourly'
    interval = '6' if annual else 'h'
    fields = json.loads(read(f'daily/{sid}_{interval}.json'), parse_float=Decimal)['data']
    values = [r for block in fields for r in block.get('dailyMax' + suffix, [])
              if r['date' + suffix].startswith(label)]
    first = dt.date(2025, 1 if annual else 2, 1)
    dates = [(first + dt.timedelta(days=i)).isoformat() for i in range(365 if annual else 28)]
    check(sorted(r['date' + suffix] for r in values) == dates, sid, 'date coverage')
    maximum = max(mm(r['value' + suffix]) for r in values)
    check(maximum == max(mm(r['value' + suffix]) for r in values if r['pcComplete' + suffix] == 100),
          sid, 'filter')
    check(all(r['pcComplete' + suffix] < 100 for r in values if r['date' + suffix] == witness), sid, 'partial')
    raw = read('boundary/' + sid + '_' + witness.replace('-', '') + '.csv' if annual else 'hourly/' + sid + '_2025.csv')
    data = [r for r in csv.reader(io.StringIO(raw), skipinitialspace=True)
            if r and r[0].startswith(witness if annual else label)]
    start = dt.datetime.fromisoformat(witness if annual else '2025-02-01')
    stamps = [start + dt.timedelta(minutes=i * (6 if annual else 60)) for i in range(240 if annual else 672)]
    check([dt.datetime.fromisoformat(r[0]) for r in data] == stamps, sid, 'point timestamps')
    check(all(r[3:] == (['0'] * 4 + ['v'] if annual else ['0'] * 2) for r in data), sid, 'quality')
    th = mm(frame[sid]['floodlevels']['nos_minor'])
    levels = [mm(r[1]) for r in data]
    hits = [r[0] for r, v in zip(data, levels) if v >= th]
    value = max(levels)
    when = data[levels.index(value)][0]
    check((maximum, th, value, when[-5:], len(hits)) == expected and when.startswith(witness), sid)
    print(sid, 'max of daily highs, threshold, checked peak, time, gap, number of qualifying slots',
          maximum, th, value, when, value - maximum, len(hits))
    print('  qualifying timestamps:', ', '.join(hits))
if files:
    check(len(files) == 14, 'fixture count', len(files))
    print('All seven bundled bodies and seven metadata files are byte-identical to their raw sources.')
print('Section 4 checks passed.')

