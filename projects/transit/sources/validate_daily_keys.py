"""Red south identities, clocks and dwell in the public daily and Tableau tables.
Data provided by Massachusetts Department of Transportation (MassDOT), via MBTA.
"""
from read_tableau_half import ROOT,FOLDER,OUT,BEGIN,END
from park_arcgis_compare import read_lamp,secs
from compare_tableau_half import csvin,csvout,val
from collections import Counter,defaultdict
import csv,datetime as dt,duckdb,json,hashlib
STOPS=('70075','70077','70079')
def run():
    manifest=json.loads((ROOT/'tableau-h2-receipt.json').read_text())
    coverage=defaultdict(list)
    for src in manifest['projections']:
        p=FOLDER/src['projection']
        assert hashlib.sha256(p.read_bytes()).hexdigest()==src['projection_sha256']
        for day in src['days']:coverage[day].append(p)
    hashes=json.loads((OUT/'tableau-h2-lamp-hashes.json').read_text())
    c=duckdb.connect(config={'threads':1,'memory_limit':'64MB','preserve_insertion_order':False})
    issues=[];totals=defaultdict(Counter);daily_rows=[]
    for i in range((END-BEGIN).days+1):
        date=(BEGIN+dt.timedelta(days=i)).isoformat()
        base=dt.datetime.fromisoformat(date)
        status,source,sha=read_lamp(c,date)
        assert hashes[date]==sha
        t={}
        for p in coverage[date]:
            for r in csvin(p):
                if r['service_date']!=date or r['stop_id'] not in STOPS:continue
                k=(r['trip_id'],r['stop_id']);assert k not in t
                t[k]=r
        d={}
        for trip,records in source.items():
            for r in records:
                if r.sid not in STOPS:continue
                k=(trip,r.sid);assert k not in d
                d[k]=r
        metrics=defaultdict(Counter)
        for k in sorted(t.keys()|d.keys()):
            trip,sid=k
            s=d.get(k);r=t.get(k)
            common=s is not None and r is not None
            sameveh=common and s.vehicle==r['vehicle_id']
            sameseq=common and s.seq==val(r['stop_sequence'])
            samearr=common and secs(s.arr,base)==val(r['stop_arrival_sec'])
            samemove=common and secs(s.move,base)==val(r['previous_stop_departure_sec'])
            samedwell=common and s.dwell==val(r['dwell_time_seconds'])
            sameall=sameveh and sameseq and samearr and samemove and samedwell
            flag=r and r['is_revenue']=='True'
            z=Counter(dict(daily=int(bool(s)),tableau=int(bool(r)),tableau_true=int(bool(flag)),
                tableau_false=int(bool(r and not flag)),both=int(common),same_vehicle=int(sameveh),
                same_sequence=int(sameseq),same_arrival_nullsafe=int(samearr),
                same_move_nullsafe=int(samemove),same_dwell_nullsafe=int(samedwell),all_same=int(sameall),
                daily_only=int(bool(s and not r)),tableau_only_true=int(bool(not s and flag)),
                tableau_only_false=int(bool(not s and r and not flag)),daily_and_false=int(bool(common and not flag))))
            totals[status,sid].update(z);metrics[sid].update(z)
            if (common and (not sameall or not flag)) or (s and not r) or (flag and not s and status=='has_red_south'):
                issues.append(dict(date=date,trip=trip,stop_id=sid,**z))
        for sid,m in metrics.items():daily_rows.append(dict(date=date,status=status,stop_id=sid,**m))
    c.close()
    summary=[dict(file_status=status,stop_id=sid,**x) for (status,sid),x in sorted(totals.items())]
    csvout(ROOT/'tableau-vs-daily-keys.csv',summary)
    csvout(OUT/'tableau-vs-daily-keys-by-day.csv',daily_rows)
    csvout(OUT/'tableau-vs-daily-keys-differences.csv',issues)
    print('Key, value or status differences outside known population cuts:',len(issues))
    for s in summary:print(*s.values())
if __name__=='__main__':run()
