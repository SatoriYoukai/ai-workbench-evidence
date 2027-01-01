"""Unseen query windows and earlier decades as controls, without model evaluation."""
import collect as c
import gzip,json,datetime as dt,csv
def dates(sid):
    if sid=='1630000':return ['20200101','20250101','20250201','20260101']
    return ['20191231','20241231','20250131','20250228','20260131']
def run():
    ids=['1611400','1630000','8518750','8638610','9414290']
    jobs=[]
    for sid in ids:
        for y in (1996,2006):
            jobs.append((f'control/{sid}_{y}.json',c.query(sid,'daily_max_min',f'{y}0101',f'{y+9}1231','6')))
        for day in dates(sid):
            d=dt.datetime.strptime(day,'%Y%m%d').date()
            for i in ('6','h'):
                jobs.append((f'control/{sid}_{day}_{i}.json',c.query(sid,'daily_max_min',
                      (d-dt.timedelta(days=2)).strftime('%Y%m%d'),(d+dt.timedelta(days=3)).strftime('%Y%m%d'),'6' if i=='6' else '')))
    c.run_jobs(jobs,1)
if __name__=='__main__':run()
