"""Matched requests for cold-cache download cost, and an out-of-period check."""
from collect import query,plan,run_jobs
from collect_check import check_ids
from collect_boundaries import which,task
def jobs():
    targets=set(check_ids())
    for s in plan():
        sid=s['id']
        if sid in targets:
            yield (f'control/{sid}_202601.json',query(sid,'daily_max_min','20260101','20260131','6'))
            for month in (1,12):
                yield task(sid,which(int(s['timezonecorr']),2025,month))
    for s in plan():
        sid=s['id']
        lo,hi=(('20250131','20260101') if s['timezonecorr']<0 else ('20241231','20251201'))
        yield (f'cost/{sid}.json',query(sid,'daily_max_min',lo,hi,'6',zone='gmt'))
if __name__=='__main__':run_jobs(list(jobs()),1)
