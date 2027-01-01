"""Second, independent projection of published downstream rows for the post-break cohort.

Read each 2026-08..11 heavy-rail member once via a public ZIP byte range.
For each Park key keep station-presence indicators. Keep the ordered stop
sequence only for the 83 post-break DEP times, filtered to route Red south.
Verify exact ZIP member identity with the first pass. No passenger data.
Data provided by Massachusetts Department of Transportation (MassDOT), via MBTA.
"""
from park_arcgis_stream import OUT,ROOT,URL,fetch,member_lines
import csv,json,hashlib,io,zipfile,datetime as dt
from collections import Counter,defaultdict
def main():
    target=OUT/'arcgis-next-stop-check.csv'
    meta=target.with_suffix('.json')
    if target.exists() and meta.exists():
        m=json.loads(meta.read_text(encoding='utf8'))
        assert hashlib.sha256(target.read_bytes()).hexdigest()==m['projection_sha256']
        print('Already verified',m['results'])
        return
    records={};sequences=defaultdict(dict)
    with (OUT/'park-crosscheck-all.csv').open(encoding='utf8') as f:
        for row in csv.DictReader(f):
            if row['phase']!='post':continue
            key=row['date'],row['trip']
            records[key]=dict(date=key[0],trip=key[1],park_arr_sec=row['arc_arr_sec'],
                park_dep_rows=int(row['arc_dep_rows']),park_dep_sec=row['arc_dep_sec'],
                lamp_status=row['file_status'],lamp_next=row['seq_next'],
                lamp_dtx_rows=int(row['lamp_dtx_rows']),arc_dtx_arr=0,arc_dtx_arr_timed=0,
                arc_dtx_dep=0,arc_south_arr=0,arc_south_arr_timed=0,
                arc_next_if_dep_timed='',arc_station_ids_if_dep_timed='',unsequenced_ids='',ambiguous_sequence=0)
    directory=json.loads((OUT/'arcgis-directory.json').read_text(encoding='utf8'))
    with fetch('-65536',directory['etag']) as r:
        z=zipfile.ZipFile(io.BytesIO(r.content))
    verified={}
    for m in (8,9,10,11):
        prior=json.loads((OUT/f'2026-{m:02d}-ArcGIS-Park.json').read_text(encoding='utf8'))
        info=z.getinfo(prior['entry'])
        fingerprint=hashlib.sha256()
        with fetch('%s-%s'%tuple(prior['byte_range']),prior['etag']) as r:
            reader=csv.reader(member_lines(r,info,fingerprint))
            head=next(reader)
            day,trip,route,dr,stop,seq,typ,sec=[head.index(k) for k in
                'service_date trip_id route_id direction_id stop_id sync_stop_sequence event_type event_time_sec'.split()]
            for row in reader:
                if not row or row[route]!='Red' or row[dr]!='0':continue
                key=row[day],row[trip]
                x=records.get(key)
                if not x:continue
                if x['park_dep_sec']:
                    sid=row[stop]
                    i=int(row[seq]) if row[seq].isdigit() else None
                    if sequences[key].get(sid,i)!=i:x['ambiguous_sequence']=1
                    sequences[key][sid]=i
                timed=int(row[sec] not in ('NA',''))
                if row[stop]=='70077':
                    if row[typ]=='ARR':
                        x['arc_dtx_arr']+=1;x['arc_dtx_arr_timed']+=timed
                    elif row[typ]=='DEP':x['arc_dtx_dep']+=1
                if row[stop]=='70079' and row[typ]=='ARR':
                    x['arc_south_arr']+=1;x['arc_south_arr_timed']+=timed
        assert fingerprint.hexdigest()==prior['compressed_block_sha256']
        verified[prior['entry']]=fingerprint.hexdigest()
        print('Verified identical member',prior['entry'],flush=True)
    for key,seq in sequences.items():
        x=records[key]
        s=[sid for i,sid in sorted((i,sid) for sid,i in seq.items() if i is not None)]
        x['unsequenced_ids']=' '.join(sorted(sid for sid,i in seq.items() if i is None))
        if '70075' in s:
            ix=s.index('70075')
            x['arc_next_if_dep_timed']=s[ix+1] if len(s)>ix+1 else ''
        if len({seq[sid] for sid in s})!=len(s):x['ambiguous_sequence']=1
        x['arc_station_ids_if_dep_timed']=' '.join(s)
    counts=Counter()
    for x in records.values():
        timed=bool(x['park_dep_sec']);dtx=bool(x['arc_dtx_arr'] or x['arc_dtx_dep'])
        counts['park_arr']+=1
        counts['park_dep_timed']+=int(timed)
        counts['park_dep_present']+=x['park_dep_rows']
        counts['arc_dtx_present']+=int(dtx)
        counts['arc_dtx_arr_timed']+=x['arc_dtx_arr_timed']
        counts['arc_south_arr_timed']+=x['arc_south_arr_timed']
        counts['arc_dep_timed_with_dtx']+=int(timed and dtx)
        counts['arc_dep_timed_without_dtx']+=int(timed and not dtx)
        counts['arc_lamp_next_same']+=int(timed and x['lamp_next']==x['arc_next_if_dep_timed'])
        counts['arc_dtx_timed_and_park_dep_na']+=int(x['arc_dtx_arr_timed'] and x['park_dep_rows'] and not timed)
        counts['arc_dtx_timed_and_south_timed']+=int(x['arc_dtx_arr_timed'] and x['arc_south_arr_timed'])
        counts['arc_dtx_timed_park_dep_absent']+=int(x['arc_dtx_arr_timed'] and not x['park_dep_rows'])
        counts['all_three_arr_timed_park_dep_na']+=int(x['arc_dtx_arr_timed'] and x['arc_south_arr_timed'] and x['park_arr_sec'] and x['park_dep_rows'] and not timed)
    with target.open('w',encoding='utf8',newline='') as f:
        w=csv.DictWriter(f,list(next(iter(records.values()))));w.writeheader();w.writerows(records.values())
    receipt=dict(url=URL,projection_sha256=hashlib.sha256(target.read_bytes()).hexdigest(),
        compressed_block_sha256=verified,etag=directory['etag'],
        time_utc=dt.datetime.now(dt.timezone.utc).isoformat(),results=dict(counts),
        stations_after_park_if_dep_timed=dict(Counter(x['arc_next_if_dep_timed'] for x in records.values() if x['park_dep_sec'])))
    meta.write_text(json.dumps(receipt,indent=2),encoding='utf8')
    (ROOT/'arcgis-next-stop-totals.json').write_text(json.dumps(receipt,indent=2),encoding='utf8')
    print(json.dumps(receipt['results']),receipt['stations_after_park_if_dep_timed'])
if __name__=='__main__':main()
