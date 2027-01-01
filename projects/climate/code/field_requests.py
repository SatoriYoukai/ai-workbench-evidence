"""Independent single-field requests after a reviewer raised the peak-only rule.

Profile the actual maximum-only UTC response size for the SAME workload as
cost_audit.py. Also try requesting one local extremum at a time for targeted
examples. No implicit assumptions about NOAA's back-end implementation.
"""
import argparse,datetime as dt,gzip,json
import collect as c
from historical_qa import write
from pointcheck import brief
from peaks import peak_rule
from certify import extract_gmt
from diagnostics import data
EXAMPLES=[('1630000','2000-01-01','6'),('8573364','2019-12-31','6'),
          ('8518750','2025-01-31','h'),('8518750','2025-01-31','6'),
          ('8594900','2025-10-31','6'),('8764044','2025-04-30','6'),
          ('9432780','2025-10-31','6'),('1611400','2001-02-28','6')]
def example(sid,date,step,op):
    d=dt.date.fromisoformat(date)
    return (f'field/{sid}_{d:%Y%m%d}_{step}_{op}.json',
           c.query(sid,'daily_max_min',f'{d-dt.timedelta(days=1):%Y%m%d}',f'{d+dt.timedelta(days=1):%Y%m%d}',step)+'&max_min_type='+op)
def jobs():
    for sid,date,step in EXAMPLES:
        for op in ('max','min'):yield example(sid,date,step,op)
    for s in c.plan():
        sid=s['id']
        path=c.RAW/'cost'/f'{sid}.json.meta.json'
        yield 'peaks/'+sid+'.json',json.loads(path.read_text(encoding='utf8'))['url']+'&max_min_type=max'
def analyze():
    details=[]
    for sid,date,step in EXAMPLES:
        d=dt.date.fromisoformat(date)
        src=c.RAW/'daily'/f'{sid}_{step}.json.gz' if d.year>=2016 else c.RAW/'control'/f'{sid}_{1996 if d.year<2006 else 2006}.json.gz'
        old=brief(src,step)[d]
        for op in ('max','min'):
            path=c.RAW/(example(sid,date,step,op)[0]+'.gz')
            items=brief(path,step)[d]
            a=old[op.title()];b=items[op.title()]
            details.append(dict(station=sid,lst_day=date,step=step,field=op,returned_fields='|'.join(sorted(items)),
                        reference_mm=a[0],single_mm=b[0],reference_pc=a[2],single_pc=b[2],match_all=int(a==b)))
    write('single_field.csv',details)
    people={}
    for row in data('request_cost.csv'):people.setdefault(row['station'],[]).append(row)
    matched=[]
    for sid,items in people.items():
        path=c.RAW/'peaks'/f'{sid}.json.gz'
        buf=gzip.decompress(path.read_bytes())
        obj=json.loads(buf)
        if 'data' in obj and str(obj['metadata']['id'])!=sid:raise ValueError('station')
        _,peaks=extract_gmt(obj,'6')
        pair=brief(c.RAW/'cost'/f'{sid}.json.gz')
        single=brief(path)
        if any('Min' in x for x in single.values()):raise ValueError('received unwanted minima')
        direct=sum(int(x['direct_bytes']) for x in items)
        mismatches=sum(single.get(d,{}).get('Max')!=pair.get(d,{}).get('Max') for d in set(single)|set(pair))
        fallbacks=0;extra=0;bad=0;n=0;no_ref=0;diff=0
        for x in items:
            d=dt.date.fromisoformat(x['lst_day'])
            ans=peak_rule(d,int(x['offset']),6,peaks,int(x['threshold']))
            if ('' if ans is None else str(int(ans)))!=x['peak_rule']:diff+=1
            if ans is None:
                fallbacks+=1;extra+=int(x['direct_bytes'])
            elif not x['truth']:no_ref+=1
            else:n+=1;bad+=int(int(x['truth'])!=int(ans))
        matched.append(dict(station=sid,targets=len(items),gmt_fields=len(single),gmt_max_mismatches=mismatches,
               decision_mismatches=diff,fallbacks=fallbacks,direct_bytes=direct,utc_max_bytes=len(buf),fallback_bytes=extra,
               checked=n,wrong=bad,decided_without_full_raw=no_ref))
    write('peak_cost.csv',matched)
if __name__=='__main__':
    p=argparse.ArgumentParser();p.add_argument('mode',choices=('get','analyze'));a=p.parse_args()
    if a.mode=='get':c.run_jobs(list(jobs()),1)
    else:analyze()
