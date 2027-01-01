"""Reacquire missing daily files for this audit using saved official filenames.
Manual, finite, one connection. Default only inspects disk, no downloads.
Existing files are never overwritten. Data: Massachusetts Department of Transportation (MassDOT), via MBTA LAMP.
"""
from park_arcgis_stream import ROOT,CACHE
import argparse,csv,hashlib,json,requests,time,re
def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--start',default='2026-01-01');ap.add_argument('--end',default='2026-12-30')
    ap.add_argument('--download',action='store_true')
    args=ap.parse_args()
    assert '2026-01-01'<=args.start<=args.end<='2026-12-30'
    index={r['service_date']:r for r in csv.DictReader((ROOT/'subway-index.csv').open(encoding='utf8'))}
    fingerprints=json.loads((ROOT/'subway-source-fingerprints.json').read_text(encoding='utf8'))
    missing=verified=skipped=0
    if args.download:CACHE.mkdir(exist_ok=True,parents=True)
    with requests.Session() as session:
        for day,expected in sorted(fingerprints.items()):
            if not args.start<=day<=args.end:continue
            if not expected or day not in index:
                print('No archived file',day);skipped+=1;continue
            if not re.fullmatch(r'2026-\d\d-\d\d',day):raise ValueError('unexpected date')
            name=day+'-subway-on-time-performance-v1.parquet'
            url='https://performancedata.mbta.com/lamp/subway-on-time-performance-v1/'+name
            assert url==index[day]['file_url']
            dst=CACHE/name
            if not dst.exists() and not args.download:
                missing+=1;continue
            if dst.exists():
                if hashlib.sha256(dst.read_bytes()).hexdigest()!=expected:raise ValueError(f'Local file changed: {day}')
                verified+=1;continue
            with session.get(url,timeout=(6,30),stream=True,allow_redirects=False) as r:
                if r.status_code!=200:raise ValueError(day,r.status_code)
                if int(r.headers.get('Content-Length',0))>8000000:raise ValueError('oversize')
                data=r.content
            if not data.startswith(b'PAR1') or hashlib.sha256(data).hexdigest()!=expected:
                raise ValueError(f'Upstream version changed: {day}. Do not mix versions.')
            with dst.open('xb') as stream:stream.write(data)
            verified+=1
            time.sleep(0.6)
    print('Verified',verified,'missing',missing,'not published',skipped)
if __name__=='__main__':main()
