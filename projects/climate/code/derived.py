"""Build a normalized, non-destructive set of flagged calendar days and recomputed values."""
import csv,datetime as dt
from collect import query,BASE
from historical_qa import write
def read(name):
    with (BASE/'results'/name).open('r',encoding='utf8') as f:return list(csv.DictReader(f))
def output():
    rows=[]
    lookup={x['id']:x for x in read('stations.csv')}
    for kind,source in [('60','hourly_exceptions.csv'),('6','candidate_checks.csv')]:
        for x in read(source):
            if kind=='60':
                if x['anomaly']!='True' or x['calendar']!='LST' or x['full']!='True':continue
                sid=x['station'];d=x['date']
                hi=int(x['max']);lo=int(x['min'])
                actual_hi=int(x['raw_high']);actual_lo=int(x['raw_low'])
                pc_hi=x['max_pc'];pc_lo=x['min_pc']
                clean=int(x['clean']=='True')
                if x['max_early']=='True' and x['min_early']=='True':mode='early'
                elif x['max_late']=='True' and x['min_late']=='True':mode='late'
                elif pc_hi=='100' and x['min_late']=='True':mode='late_low_only'
                else:mode='other'
            else:
                if x['full']!='1' or x['piece_proved']!='1':continue
                sid=x['station'];d=x['day']
                hi=int(x['high']);lo=int(x['low']);actual_hi=int(x['max_actual']);actual_lo=int(x['min_actual'])
                pc_hi=pc_lo=x['pc'];clean=int(x['clean']);mode=x['mode']
            site=lookup[sid];th=int(site['nos_minor'])
            q=d.replace('-','');beg=(dt.date.fromisoformat(d)-dt.timedelta(days=1)).strftime('%Y%m%d')
            end=(dt.date.fromisoformat(d)+dt.timedelta(days=1)).strftime('%Y%m%d')
            rows.append(dict(station=sid,name=site['name'],state=site['state'],offset_hours=site['offset'],
                     lst_date=d,spacing_min=int(kind),piece=mode,point_flags_clear=clean,reported_max_pc=pc_hi,reported_min_pc=pc_lo,
                     reported_max_mm=hi,grid_max_mm=actual_hi,reported_min_mm=lo,grid_min_mm=actual_lo,
                     max_difference_mm=actual_hi-hi,min_difference_mm=actual_lo-lo,nos_minor_mm=th,
                     grid_reaches=int(actual_hi>=th),reported_reaches=int(hi>=th),
                     changes_threshold_result=int((actual_hi>=th)!=(hi>=th)),
                     daily_query=query(sid,'daily_max_min',beg,end,interval=('6' if kind=='6' else '')),
                     grid_query=query(sid,'water_level' if kind=='6' else 'hourly_height',q,q,fmt='csv')))
    rows.sort(key=lambda x:(x['station'],x['lst_date'],x['spacing_min']))
    keys={(x['station'],x['lst_date'],x['spacing_min']) for x in rows}
    if len(keys)!=len(rows):raise ValueError('duplicate key')
    write('derived_extrema.csv',rows)
    write('changed_thresholds.csv',[x for x in rows if x['changes_threshold_result']])
    print('Rows:',len(rows),'Unique station/dates:',len({(s,d) for s,d,_ in keys}))
if __name__=='__main__':output()
