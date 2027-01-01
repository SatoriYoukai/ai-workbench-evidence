"""Screen the 30-year archive, then verify every candidate using its original point series."""
from pointcheck import *
from history import day_of
from collect_boundaries import task
from historical_qa import write
import collect as c
def cases():
    with (BASE/'results'/'signature_candidates.csv').open('r',encoding='utf8') as f:yield from csv.DictReader(f)
def planned(sid,off,d):
    if d.year==2025 and d==which(off,2025,d.month):return True
    if off<0 and d==dt.date(2024,12,31):return True
    if d in [day_of(yr,off) for yr in (2000,2005,2010,2015,2020)]:return True
    return (RAW/'water'/f'{sid}_{d:%Y%m}.csv.gz').exists()
def get():
    jobs=[]
    for r in cases():
        sid=r['station'];d=dt.date.fromisoformat(r['day']);off=int(r['offset'])
        if not planned(sid,off,d):jobs.append(task(sid,d))
    print('extra points',len(jobs),flush=True)
    c.run_jobs(jobs,1)
def analyze():
    data=[]
    for r in cases():
        sid=r['station'];d=dt.date.fromisoformat(r['day']);off=int(r['offset'])
        (grid,q),p,size=get_data(sid,d)
        full=None not in grid
        row=dict(r)
        for op,f in [('Min','low'),('Max','high')]:
            stamp=(int(r[f]),int(r[f+'_time']),int(r['pc']),int(r[f+'_flag']))
            row.update(trace(op,grid,stamp,off))
        times=lambda x:'|'.join(f'{i//10:02d}:{i%10*6:02d}' for i,y in enumerate(grid) if y==x)
        row.update(source=p.relative_to(RAW).as_posix(),response=int(size is not None),
                   n=240-grid.count(None) if size is not None else None,full=int(full),
                   clean=int(full and not any(q.values())),**q,
                   value_wrong=None,peak_times=None,trough_times=None,
                   mismatch_threshold=None,piece_proved=None)
        if full:
            row.update(value_wrong=int(row['max_error']!=0 or row['min_error']!=0),
                       peak_times=times(max(grid)),trough_times=times(min(grid)),
                       mismatch_threshold=int((int(r['high'])>=int(r['threshold']))!=(max(grid)>=int(r['threshold']))),
                       piece_proved=int(row['min_'+r['mode']+'_match'] and row['max_'+r['mode']+'_match']))
        data.append(row)
    write('candidate_checks.csv',data)
if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('mode',choices=['get','analyze'])
    args=p.parse_args()
    if args.mode=='get':get()
    else:analyze()
