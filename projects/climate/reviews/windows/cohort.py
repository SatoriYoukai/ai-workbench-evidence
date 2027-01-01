"""Enumerate all same-day contiguous windows for the archived six-minute cases."""
from pathlib import Path
import sys,calendar
sys.path.insert(0,str(Path(__file__).resolve().parent))
from windows import *
import crossfit
manifest={}
import os
RAW=Path(os.environ.get('TIDE_RAW',CLIMATE/'raw'))
def read(file,sid,d):
    p=RAW/(file+'.gz')
    q=RAW/(file+'.meta.json')
    if not p.exists() or not q.exists():return None
    meta=json.loads(q.read_bytes())
    query=parse_qs(urlparse(meta['url']).query)
    check(all(query[k]==[v] for k,v in {'datum':'STND','time_zone':'lst','units':'metric','station':sid}.items()),file)
    check(query['begin_date'][0]<=d.replace('-','')<=query['end_date'][0],file)
    check(query['product']==(['daily_max_min'] if file.endswith('.json') else ['water_level']),file)
    if file.endswith('.json'): check(query['interval']==['6'],file)
    raw=gzip.decompress(p.read_bytes())
    check(digest(raw)==meta['sha256'] and len(raw)==meta['bytes'],file)
    manifest[file]=digest(raw)
    return raw
def cases(off):
    for year in [2000,2005,2010,2015,2020]:
        yield str(year),date(year-1,12,31) if off<0 else date(year,1,1)
    for m in range(1,13):
        yield '2025',date(2025,m,calendar.monthrange(2025,m)[1] if off<0 else 1)
def main():
    with (CLIMATE/'results/stations.csv').open(encoding='utf8') as f:stations={r['id']:int(r['offset']) for r in csv.DictReader(f)}
    check(len(stations)==133,'station count')
    allrows=[];statuses=[];refit=[]
    for sid,off in stations.items():
        target=dict((d.isoformat(),yr) for yr,d in cases(off))
        summary={}
        for key in ['control/'+sid+'_1996','control/'+sid+'_2006','daily/'+sid+'_6']:
            yr=1996 if key.endswith('1996') else 2006 if key.endswith('2006') else 2016
            dates={d for d in target if yr<=int(d[:4])<yr+10}
            raw=read(key+'.json',sid,min(dates))
            if raw:summary.update(daily(raw,sid,6,dates))
        for d,yr in target.items():
            t=d.replace('-','')
            file='boundary/'+sid+'_'+t+'.csv'
            packet=read(file,sid,d)
            if packet is None:
                file='water/'+sid+'_'+t[:6]+'.csv'
                packet=read(file,sid,d)
            status='included'
            if packet is None:status='no_archived_grid'
            elif (x:=points(packet,d,6)) is None:status='not_240_verified_unflagged_points'
            elif set(summary.get(d,{}))!={'Max','Min'}:status='missing_or_flagged_extremum'
            else:
                r=audit(sid,d,6,off,x,summary[d])
                allrows.append(dict(group=yr,**r))
                refit.append(crossfit.run(x,summary[d],allrows[-1]))
            statuses.append(dict(station=sid,date=d,group=yr,status=status,file=file if packet is not None else ''))
    check(len(statuses)==133*17,'date count')
    crossfit.finish(refit)
    (HOME/'inputs.json').write_text(json.dumps(manifest,sort_keys=True,indent=2)+'\n',encoding='utf8')
    save('all',allrows)
    with (HOME/'coverage.csv').open('w',encoding='utf8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(statuses[0]));w.writeheader();w.writerows(statuses)
    print('Status:',Counter(r['status'] for r in statuses))
    for yr in ['2000','2005','2010','2015','2020','2025']:
        rows=[r for r in allrows if r['group']==yr]
        print(yr,len(rows),Counter(r['joint_fit'] for r in rows))
        print('unique:',Counter(r['joint_fit'] for r in rows if r['joint_windows']==1))
        print('prefix or suffix only, unique:',Counter(r['joint_fit'] for r in rows if r['prefix_suffix_candidates']==1))
if __name__=='__main__':main()

