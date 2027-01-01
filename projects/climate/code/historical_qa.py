"""Compare all raw extension days and every available UTC New Year's local crossing."""
import csv,json,datetime as dt,calendar,collections
from history import DISCOVERY,day_of
from pointcheck import RAW,BASE,plan,brief,get_data,trace
from controls import dates

def write(name,rows):
    with (BASE/'results'/name).open('w',encoding='utf8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]))
        w.writeheader();w.writerows(rows)
def check():
    timings=[];points=[];repeats=[]
    for s in plan():
        sid=s['id'];offset=int(s['timezonecorr']);th=round(s['floodlevels']['nos_minor']*1000)
        print(sid,flush=True)
        ds={}
        for yr in (1996,2006):
            z=brief(RAW/'control'/f'{sid}_{yr}.json.gz')
            if ds.keys() & z.keys():raise ValueError('overlap')
            ds.update(z)
        current=brief(RAW/'daily'/f'{sid}_6.json.gz')
        if ds.keys() & current.keys():raise ValueError('overlap')
        ds.update(current)
        front=(offset%24)*100//24
        back=(24-offset%24)*100//24
        for year in range(1997,2027):
            d=day_of(year,offset)
            if d.year>2025:continue
            top=ds.get(d,{}).get('Max')
            low=ds.get(d,{}).get('Min')
            row=dict(station=sid,utc_year=year,lst_day=d.isoformat(),offset=offset,
                     discovery=int(sid in DISCOVERY),max_pc=top[2] if top else None,min_pc=low[2] if low else None,
                     max_t=top[1] if top else None,min_t=low[1] if low else None,
                     max_flag=top[3] if top else None,min_flag=low[3] if low else None,
                     early_pc=front,late_pc=back,available=int(bool(top and low)),early_signature=0,late_signature=0)
            if top and low:
                row['early_signature']=int(top[2]==low[2]==front and max(top[1],low[1])<60*(offset%24))
                row['late_signature']=int(top[2]==low[2]==back and min(top[1],low[1])>=60*(offset%24))
            timings.append(row)
            if year not in (2000,2005,2010,2015):continue
            (v,counts),path,nbytes=get_data(sid,d)
            full=None not in v
            r=dict(station=sid,day=d.isoformat(),utc_year=year,offset=offset,threshold=th,discovery=int(sid in DISCOVERY),
                   file=path.relative_to(RAW).as_posix(),file_bytes=nbytes,nv=240-v.count(None),**counts,
                   full=int(full),clean=int(full and not any(counts.values())))
            r.update(trace('Max',v,top,offset))
            r.update(trace('Min',v,low,offset))
            r['true_event']=int(max(v)>=th) if full else None
            r['summary_event']=int(top[0]>=th) if top else None
            points.append(r)
        if sid in DISCOVERY:
            for kind in ('6','h'):
                long=current if kind=='6' else brief(RAW/'daily'/f'{sid}_h.json.gz',kind)
                for tag in dates(sid):
                    d=dt.datetime.strptime(tag,'%Y%m%d').date()
                    short=brief(RAW/'control'/f'{sid}_{tag}_{kind}.json.gz',kind)
                    for op in ('Max','Min'):
                        a=long.get(d,{}).get(op)
                        b=short.get(d,{}).get(op)
                        repeats.append(dict(station=sid,lst_day=d.isoformat(),kind=kind,field=op,
                                            long_value=a[0] if a else None,short_value=b[0] if b else None,
                                            long_pc=a[2] if a else None,short_pc=b[2] if b else None,
                                            long_time=a[1] if a else None,short_time=b[1] if b else None,
                                            repeatable=int(a==b) if a and b else None))
    write('new_year_signatures.csv',timings)
    write('earlier_point_checks.csv',points)
    write('window_checks.csv',repeats)
if __name__=='__main__':check()
