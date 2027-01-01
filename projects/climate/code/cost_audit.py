"""2025 exact action count and response sizes for a reproducible cold-cache workload."""
from pointcheck import plan,RAW,BASE,raw_rows,load,brief
from peaks import peak_rule
from certify import needed,bound,day_from_payload
from historical_qa import write
from collect_boundaries import which
from datetime import date
import gzip,json,math
def max_only(day,off,summary,threshold):
    a,b=needed(day,off)
    if a not in summary or b not in summary:return None
    x,y=summary[a],summary[b]
    if not (x.valid(6) and y.valid(6)):return None
    split=(-off*60)%1440
    if max(x.high,y.high)<threshold:return False
    if (x.high>=threshold and x.high_minute>=split) or (y.high>=threshold and y.high_minute<split):return True
    return None
def main():
    rows=[]
    for s in plan():
        sid=s['id'];off=int(s['timezonecorr']);th=round(s['floodlevels']['nos_minor']*1000)
        path=RAW/'cost'/f'{sid}.json.gz'
        rsp=gzip.decompress(path.read_bytes())
        utc=day_from_payload(json.loads(rsp),'6')
        peaks={d:q.get('Max') for d,q in brief(path).items()}
        for m in range(1,13):
            day=which(off,2025,m)
            src=RAW/'boundary'/f'{sid}_{day:%Y%m%d}.csv.gz'
            buf=gzip.decompress(src.read_bytes()) if src.exists() else None
            vs,q=raw_rows(buf,day) if buf is not None else ([None]*240,{})
            complete=None not in vs
            b=bound(day,off,6,utc)
            p=b.reaches(th) if b else None
            one=max_only(day,off,utc,th)
            broad=peak_rule(day,off,6,peaks,th)
            if one is not None and broad!=one:raise ValueError('inconsistent peak-only results')
            truth=int(max(vs)>=th) if complete else None
            rows.append(dict(station=sid,lst_day=day.isoformat(),threshold=th,offset=off,utc_bytes=len(rsp) if m==1 else 0,
                       direct_bytes=len(buf) if buf is not None else None,truth=truth,
                       verified=240-vs.count(None) if buf is not None else None,all_clean=int(complete and not any(q.values())),
                       eligible=int(b is not None),max_only=None if one is None else int(one),
                       peak_rule=None if broad is None else int(broad),
                       peak_wrong=int(bool(broad is not None and complete and int(broad)!=truth)),
                       decision=None if p is None else int(p),fallback=int(p is None),exact_peak=int(bool(b and b.high_lo==b.high_hi)),
                       lower=b.high_lo if b else None,upper=b.high_hi if b else None,
                       wrong=int(bool(p is not None and complete and int(p)!=truth)),cannot_compare=int(p is not None and not complete)))
    write('request_cost.csv',rows)
if __name__=='__main__':main()
