"""Distinguish blank, absent and preliminary slots on incomplete validation dates.

The primary audit requires 240 verified values. An available clean positive point
can nevertheless prove a lower bound on the peak. It cannot recover the peak or
prove a negative result on a partial grid.
"""
from diagnostics import data
from pointcheck import get_data,dt,gzip,io,csv
from historical_qa import write

def main():
    miss={}
    for name in ['candidate_checks','boundary_6min','earlier_point_checks']:
        for r in data(name+'.csv'):
            if r['full']=='1':continue
            key=(r['station'],r['day'])
            q=miss.setdefault(key,dict(th=int(r['threshold']),groups=[]))
            if q['th']!=int(r['threshold']):raise ValueError(key)
            q['groups'].append(r.get('group',name))
    report=[]
    for (sid,day),rec in sorted(miss.items()):
        t=rec['th']
        (v,q),p,n=get_data(sid,dt.date.fromisoformat(day))
        if n is None:raise FileNotFoundError(p)
        stamps=csv.reader(io.StringIO(gzip.decompress(p.read_bytes()).decode('utf8')),skipinitialspace=True)
        clean=[];hits=[];prelim=0
        for z in stamps:
            if not z or not z[0].startswith(day+' '):continue
            if not z[1].strip() or z[1].strip()=='-':continue
            if z[-1].strip()!='v':
                if z[-1].strip()=='p':prelim+=1
                continue
            h=round(float(z[1])*1000)
            if h>=t:
                hits.append(z[0][11:])
                if all(x.strip()=='0' for x in z[3:7]):clean.append(z[0][11:])
        known=[x for x in v if x is not None]
        gap=240-len(known)-q['unverified']-q['missing_values']
        if not 0<=gap<=240 or (hits and max(known)<t):raise ValueError((sid,day))
        report.append(dict(station=sid,lst_day=day,groups='|'.join(rec['groups']),
                   verified=len(known),unverified=q['unverified'],preliminary=prelim,
                   blank=q['missing_values'],absent=gap,nonblank=len(known)+q['unverified'],
                   highest_verified_mm=max(known,default=None),threshold_mm=t,
                   verified_positive_readings=len(hits),first_positive=hits[0] if hits else None,
                   clean_positive_readings=len(clean),first_clean_positive=clean[0] if clean else None,
                   full_day_status='excluded',threshold_lower_bound='yes' if hits else 'unknown'))
    write('incomplete_grids.csv',report)
if __name__=='__main__':main()
