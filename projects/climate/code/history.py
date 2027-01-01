"""Historical six-minute extension with an explicit five-site discovery subset."""
import collect as c,datetime as dt
from collect_boundaries import task
import time,os
DISCOVERY=('1611400','1630000','8518750','8638610','9414290')
def day_of(yr,off):
    return dt.date(yr-1,12,31) if off<0 else dt.date(yr,1,1)
def jobs():
    stations=c.plan()
    for x in stations:
        sid=x['id']
        if sid not in DISCOVERY:
            for y in (1996,2006):
                yield (f'control/{sid}_{y}.json',c.query(sid,'daily_max_min',f'{y}0101',f'{y+9}1231','6'))
    for s in stations:
        for yr in (2000,2005,2010,2015):
            yield task(s['id'],day_of(yr,s['timezonecorr']))
if __name__=='__main__':
    failures=[]
    for job in jobs():
        e=c.fetch(job)
        if e:failures.append(e)
        time.sleep(.5)
    print("Failed requests",failures)
    if failures:raise SystemExit(1)
