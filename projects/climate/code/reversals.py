"""One narrow source check for the two reversed maximum orderings seen in GMT."""
from pointcheck import *
import collect as c
from historical_qa import write
def main():
    sid='8735391'
    url=c.query(sid,'water_level','20200708','20200711',fmt='csv',zone='gmt')
    path=c.cache('recent/8735391_reversal.csv',url)
    points=gzip.decompress(path.read_bytes())
    recs=csv.reader(io.StringIO(points.decode("utf8")),skipinitialspace=True)
    next(recs)
    quality={dt.datetime.fromisoformat(x[0]):(x[3].strip(),x[7].strip()) for x in recs if x and x[0].startswith("2020-")}
    d6=brief(RAW/'utc'/f'{sid}_6.json.gz')
    dh=brief(RAW/'utc'/f'{sid}_h.json.gz','h')
    hours={}
    off=next(int(x['timezonecorr']) for x in plan() if x['id']==sid)
    with gzip.open(RAW/'hourly'/f'{sid}_2020.csv.gz','rt',encoding='utf8') as f:
        d=csv.reader(f,skipinitialspace=True);next(d)
        for r in d:
            if r and r[0].startswith('2020-07-') and r[1].strip():
                hours[dt.datetime.fromisoformat(r[0])-dt.timedelta(hours=off)]=(round(float(r[1])*1000),r[3],r[4])
    rows=[]
    for i in range(8,12):
        day=dt.date(2020,7,i)
        v,q=raw_rows(points,day)
        for h in range(24):
            t=dt.datetime.combine(day,dt.time(h))
            vals=hours[t]
            rows.append(dict(station=sid,t=t.isoformat(),hourly=vals[0],hour_inferred=vals[1],hour_limit=vals[2],
               six_at_hour=v[10*h],six_at_hour_inferred=quality.get(t,(None,None))[0],
               six_at_hour_status=quality.get(t,(None,None))[1],six_max=max(x for x in v if x is not None),
               six_daily=d6[day]['Max'][0],hourly_daily=dh[day]['Max'][0],six_pc=d6[day]['Max'][2],
               hourly_pc=dh[day]['Max'][2],raw_n=240-v.count(None),**q))
    write('nesting_reversal.csv',rows)
if __name__=='__main__':main()
