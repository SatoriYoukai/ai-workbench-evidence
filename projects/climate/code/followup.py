"""Run public follow-up requests in a single queue and resume an existing cache."""
import datetime as dt
import collect as c
import collect_boundaries as bd
import verify_candidates as vc
import disagreement_check as ph
from itertools import chain
def tasks():
    yield from bd.jobs()
    for row in vc.cases():
        d=dt.date.fromisoformat(row['day'])
        if not vc.planned(row['station'],int(row['offset']),d):yield bd.task(row['station'],d)
    for row in ph.disagreements():
        yield ph.dayquery(row['station'],dt.date.fromisoformat(row['date']))
if __name__=='__main__':
    jobs=list(tasks())
    pending=[j for j in jobs if not (c.RAW/(j[0]+'.meta.json')).exists() or not (c.RAW/(j[0]+'.gz')).exists()]
    print(len(jobs),'planned,',len(pending),'missing',flush=True)
    failed=[]
    for name,url in jobs:
        try:c.cache(name,url)
        except (c.requests.RequestException,ValueError) as ex:
            print("deferred",name,str(ex),flush=True)
            failed.append(name)
    if failed:raise SystemExit(repr(failed))
    print("All follow-up responses present.")

