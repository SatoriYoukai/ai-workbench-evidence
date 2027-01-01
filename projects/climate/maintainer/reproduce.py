"""Offline by default. The --live switch reads public NOAA, writing no data.

Python 3.10+, standard library only. No service credentials, paid APIs or browser.
The output unit is integer millimetres relative to the individual station datum.
"""
import argparse,csv,hashlib,io,json,sys,time
from datetime import date,timedelta
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen
HERE=Path(__file__).resolve().parent
URL="https://api.tidesandcurrents.noaa.gov/api/prod/datagetter"
CASES=[
    ('1630000','2000-01-01',10,'6'), # Apra Harbor, Guam
    ('8594900','2004-12-31',-5,'6'), # Washington, DC, control
    ('8594900','2009-12-31',-5,'6'),
    ('8726520','2014-12-31',-5,'6'), # St. Petersburg
    ('8575512','2019-12-31',-5,'6'), # Annapolis
    ('8518750','2025-01-31',-5,'6'), # The Battery
    ('8518750','2025-01-31',-5,'h'),
    ('1630000','2025-04-01',10,'6'),
    ('8594900','2025-10-31',-5,'h'),
    ('8594900','2025-10-31',-5,'6'),
]
def links(case):
    sid,d,off,kind=case
    target=date.fromisoformat(d)
    common=dict(station=sid,datum="STND",units="metric",time_zone="lst",application="calendar_replay")
    center=target.strftime("%Y%m%d")
    summary=dict(**common,product="daily_max_min",interval=kind,format="json",
                 begin_date=(target-timedelta(days=2)).strftime("%Y%m%d"),
                 end_date=(target+timedelta(days=2)).strftime("%Y%m%d"))
    raw=dict(**common,product="water_level" if kind=='6' else 'hourly_height',format="csv",begin_date=center,end_date=center)
    for params in (summary,raw):
        yield f"{sid}_{d}_{kind}.{params['format']}",URL+"?"+urlencode(params)
def read_points(payload,day,kind):
    rows=csv.reader(io.StringIO(payload.decode("utf8")),skipinitialspace=True)
    header=next(rows)
    if header[:2]!=['Date Time','Water Level']:raise ValueError("changed header")
    expected=240 if kind=='6' else 24
    tick=1440//expected
    data={};flagged=0
    for line in rows:
        if not line:continue
        stamp=line[0]
        if stamp[:10]!=day or stamp[10]!=' ':raise ValueError("unexpected timestamp "+stamp)
        h,m=map(int,stamp[11:].split(':'))
        minute=60*h+m
        if kind=='6' and line[-1].strip()!='v':continue
        if minute in data:raise ValueError("duplicate observation")
        if not line[1].strip() or line[1].strip()=='-':continue
        data[minute]=round(float(line[1])*1000)
        flags=line[3:-1] if kind=='6' else line[3:]
        flagged+=int(any(t.strip()!='0' for t in flags))
    if set(data)!=set(range(0,1440,tick)):raise ValueError("day no longer has a full verified grid")
    return data,flagged
def study(case,summary,raw):
    sid,d,off,kind=case
    points,nflag=read_points(raw,d,kind)
    j=json.loads(summary)
    if j["metadata"]["id"]!=sid:raise ValueError("station mismatch")
    suf="6Min" if kind=='6' else "Hourly"
    cut=60*(off%24)
    result=[]
    for tag,op in [('Max',max),('Min',min)]:
        rows=[x for group in j["data"] for x in group.get("daily"+tag+suf,[]) if x["date"+suf]==d]
        if len(rows)!=1:raise ValueError("missing or duplicate summary")
        r=rows[0];v=round(1000*r["value"+suf]);pc=int(r['pcComplete'+suf])
        h,m=map(int,r['time'+suf].split(':'))
        minute=60*h+m
        first={t:x for t,x in points.items() if t<cut}
        last={t:x for t,x in points.items() if t>=cut}
        matches=[k for k,u in (('full',points),('before',first),('after',last))
                 if u.get(minute)==v and op(u.values())==v and 100*len(u)//len(points)==pc]
        result.append(dict(station=sid,lst_date=d,minutes=6 if kind=='6' else 60,field=tag,
                           verified=len(points),flagged=nflag,reported_pct=pc,reported_mm=v,
                           actual_mm=op(points.values()),reported_time=r['time'+suf],
                           split_time=f"{cut//60:02d}:00",before_mm=op(first.values()),
                           after_mm=op(last.values()),consistent_with='|'.join(matches) or 'none'))
    return result
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--live',action='store_true',help='download the same public queries without overwriting fixtures')
    a=p.parse_args()
    ref=json.loads((HERE/"fixtures"/"sources.json").read_text(encoding='utf8'))
    out=[]
    for case in CASES:
        bodies=[]
        for name,url in links(case):
            if a.live:
                with urlopen(url,timeout=50) as response:b=response.read()
                time.sleep(1)
            else:
                b=(HERE/"fixtures"/name).read_bytes()
                if ref[name]['url']!=url or hashlib.sha256(b).hexdigest()!=ref[name]['sha256']:
                    raise ValueError("offline fixture mismatch "+name)
            bodies.append(b)
        out.extend(study(case,*bodies))
    writer=csv.DictWriter(sys.stdout,fieldnames=list(out[0]),lineterminator='\n')
    writer.writeheader();writer.writerows(out)
if __name__=='__main__':main()
