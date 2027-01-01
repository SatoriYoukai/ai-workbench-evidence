"""One narrow party to the exception audit: 9 September's LAMP day is empty.
Read the same public 2026-09 heavy-rail member and project just the single
ArcGIS-only Red trip whose Park south DEP time is present after the break.
Data provided by Massachusetts Department of Transportation (MassDOT), via MBTA.
"""
from park_arcgis_stream import OUT,URL,fetch,member_lines
from pathlib import Path
import csv,json,hashlib,io,zipfile,datetime as dt
def main():
    target=OUT/'arcgis-20260909-one-trip.csv'
    if target.exists():
        print('Reusing',target)
        return
    prior=json.loads((OUT/'2026-09-ArcGIS-Park.json').read_text(encoding='utf8'))
    with fetch('-65536',prior['etag']) as r:
        info=zipfile.ZipFile(io.BytesIO(r.content)).getinfo(prior['entry'])
    fingerprint=hashlib.sha256()
    fields='service_date trip_id direction_id stop_id stop_name sync_stop_sequence event_type event_time event_time_sec'.split()
    records=[]
    with fetch('%s-%s'%tuple(prior['byte_range']),prior['etag']) as r:
        reader=csv.reader(member_lines(r,info,fingerprint))
        head=next(reader)
        positions=[head.index(k) for k in fields]
        trip=head.index('trip_id');day=head.index('service_date')
        for row in reader:
            if row and row[day]=='2026-09-09' and row[trip]=='ADDED-1584922777':
                records.append([row[i] for i in positions])
    assert records and fingerprint.hexdigest()==prior['compressed_block_sha256']
    records.sort(key=lambda r:(int(r[5]),r[6]))
    with target.open('x',encoding='utf8',newline='') as f:
        w=csv.writer(f);w.writerow(fields);w.writerows(records)
    metadata=dict(url=URL,projection_sha256=hashlib.sha256(target.read_bytes()).hexdigest(),
        compressed_block_sha256=fingerprint.hexdigest(),entry=prior['entry'],etag=prior['etag'],
        time_utc=dt.datetime.now(dt.timezone.utc).isoformat())
    target.with_suffix('.json').write_text(json.dumps(metadata,indent=2),encoding='utf8')
    print('verified',len(records),'rows')
if __name__=='__main__':main()
