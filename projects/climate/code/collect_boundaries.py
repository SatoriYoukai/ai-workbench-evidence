"""Fetch exactly one local day per UTC-month crossing for point-level blind checks."""
import collect as c
from collect_check import check_ids
import calendar,datetime as dt,time
def which(offset,y,m):
    return dt.date(y,m,calendar.monthrange(y,m)[1] if offset<0 else 1)
def task(sid,day):
    u=day.strftime('%Y%m%d')
    return (f'boundary/{sid}_{u}.csv',c.query(sid,'water_level',u,u,fmt='csv'))
def jobs():
    selected=set(check_ids())
    for x in c.plan():
        # Secondary chronology checks. Extend to both signs of offset
        # at UTC 2020-01-01 and UTC 2025-01-01.
        yield task(x['id'],dt.date(2019,12,31) if x["timezonecorr"]<0 else dt.date(2020,1,1))
        if x["timezonecorr"]<0 and x['id'] not in selected:
            yield task(x['id'],dt.date(2024,12,31))
        for m in range(1,13):
            if x["id"] in selected and m in (1,12): continue
            yield task(x['id'],which(int(x['timezonecorr']),2025,m))
        # UTC 2026-01-01 is required for negative offsets to bracket Dec 31, 2025.
        if x['timezonecorr']<0:
            yield (f"edge/{x['id']}_6.json",c.query(x['id'],'daily_max_min','20260101','20260101','6',zone='gmt'))
if __name__=='__main__':
    failures=[]
    for job in jobs():
        e=c.fetch(job)
        if e: failures.append(e)
        time.sleep(.4)
    print("Failed requests",failures)
    if failures: raise SystemExit(1)

