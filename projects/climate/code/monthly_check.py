"""Raw 6-minute checks on all dates, not limited to the month seam."""
from pointcheck import *
from historical_qa import write
import calendar
def main():
    selected=set(check_ids())
    rows=[]
    for s in plan():
        sid=s['id'];offset=int(s['timezonecorr'])
        if sid not in selected:continue
        day=brief(RAW/'daily'/f'{sid}_6.json.gz')
        day.update(brief(RAW/'control'/f'{sid}_202601.json.gz'))
        for y,m in [(2024,1),(2024,12),(2025,1),(2025,12),(2026,1)]:
            p=RAW/'water'/f'{sid}_{y}{m:02d}.csv.gz'
            lines=gzip.decompress(p.read_bytes()).splitlines(keepends=True)
            raw=defaultdict(list)
            for l in lines[1:]:
                if len(l)>10 and l[:1].isdigit():
                    raw[dt.date.fromisoformat(l[:10].decode('ascii'))].append(l)
            for n in range(1,calendar.monthrange(y,m)[1]+1):
                d=dt.date(y,m,n)
                grid,q=raw_rows(lines[0]+b''.join(raw[d]),d)
                full=None not in grid
                row=dict(station=sid,day=d.isoformat(),year=y,offset=offset,
                         crossing=int(d==which(offset,y,m)),full=int(full),clean=int(full and not any(q.values())),
                         nv=240-grid.count(None),**q)
                for op in ('Max','Min'):
                    row.update(trace(op,grid,day.get(d,{}).get(op),offset))
                rows.append(row)
    write('sentinel_months.csv',rows)
if __name__=='__main__':main()
