"""Repeat the shift calculation within all signature-selected cases, 1996–2025.
This is an in-sample test: the rule used the UTC cut when choosing candidates.
"""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from cohort import *
def table(f):
    with f.open(encoding='utf8',newline='') as inp:return list(csv.DictReader(inp))
def grid(raw,day):
    expected=['%02d:%02d'%(i//10,6*(i%10)) for i in range(240)]
    times=set()
    values={}
    flags=False
    for row in csv.reader(io.StringIO(raw.decode('utf8')),skipinitialspace=True):
        if not row or not row[0].startswith(day+' '):continue
        time=row[0][11:]
        check(time in expected and time not in times,(day,time))
        times.add(time)
        if not row[1].strip() or row[1].strip()=='-' or row[-1].strip()!='v':continue
        values[time]=mm(row[1])
        flags|=any(z.strip()!='0' for z in row[3:7])
    return [values[t] for t in expected] if len(values)==240 else None,flags
def candidates_from_decade(raw,sid,offset):
    data=json.loads(raw,parse_float=D)
    if 'data' not in data:return
    check(data['metadata']['id']==sid,sid)
    k=offset%24*10
    sides=[(0,k,'early'),(k,240,'late')]
    z={}
    for part in data['data']:
        for key in ('Max','Min'):
            for record in part.get('daily'+key+'6Min',[]):
                day=record['date6Min']
                pc=int(record['pcComplete6Min'])
                h,m=map(int,record['time6Min'].split(':'))
                t=h*60+m
                for a,b,label in sides:
                    if 6*a<=t<6*b and pc==100*(b-a)//240:
                        check(t%6==0 and key not in z.setdefault((day,label),{}),(sid,day))
                        z[day,label][key]=(pc,mm(record['value6Min']),t//6,int(record['flag6Min']))
    for (day,label),obs in z.items():
        if len(obs)==2: yield day,label,obs
def summary(rows):
    full=[i for i in rows if i is not None]
    def tab(keys):
        counts=Counter(a for item in keys for a in item['fit_shifts'])
        common=set.intersection(*(item['fit_shifts'] for item in keys))
        n=max(counts[j] for j in range(-120,120) if j)
        return (len(keys),sum(i['windows']==1 for i in keys),sum(len(i['fit_shifts'])==1 for i in keys),' '.join(str(s) for s in sorted(common)),n,' '.join(str(j) for j in range(-120,120) if j and counts[j]==n),sum(i['value_error'] for i in keys))
    result=[]
    subgroups={'all':full,'clean':[r for r in full if r['clean']],'outside_fixed_dates':[r for r in full if r['outside_fixed']],'outside_fixed_clean':[r for r in full if r['outside_fixed'] and r['clean']]}
    for tag,rows in subgroups.items():
        groups=[('all',rows)]
        for fld in ('offset','group'):
            for value in sorted({i[fld] for i in rows}):
                groups.append((fld+'='+str(value),[i for i in rows if i[fld]==value]))
        for g,q in groups:result.append((tag,g,*tab(q)))
    with (HOME/'selected_shifts.csv').open('w',encoding='utf8',newline='') as file:
        w=csv.writer(file)
        w.writerow('subset group days unique_any unique_edge shifts other_best_fits other_best_shifts incorrect_extremum'.split())
        w.writerows(result)
    for line in result:
        if line[1]=='all':print(line)
    with (HOME/'selected_days.csv').open('w',encoding='utf8',newline='') as file:
        w=csv.DictWriter(file,fieldnames=list(full[0]))
        w.writeheader()
        for r in full:w.writerow(dict(r,**{v:' '.join(map(str,sorted(r[v]))) for v in ['fit_shifts','pc_only_shifts']}))
def main():
    fixed={(r['station'],r['date']) for r in table(HOME/'coverage.csv')}
    published=table(CLIMATE/'results/candidate_checks.csv')
    ref={(r['station'],r['day']):r for r in published}
    check(len(ref)==len(published),'duplicate published')
    rows=[];seen=set()
    for s in table(CLIMATE/'results/stations.csv'):
        sid,offset=s['id'],int(s['offset'])
        for decade in (1996,2006,2016):
            f='control/'+sid+'_'+str(decade) if decade<2016 else 'daily/'+sid+'_6'
            raw=read(f+'.json',sid,str(decade)+'-01-01')
            for d,mode,o in candidates_from_decade(raw,sid,offset):
                check((sid,d) not in seen,(sid,d))
                seen.add((sid,d))
                p=ref[sid,d]
                check(mode==p['mode'] and offset==int(p['offset']),(sid,d,'signature'))
                for direction,hl in [('Max','high'),('Min','low')]:
                    check(o[direction]==(int(p['pc']),int(p[hl]),int(p[hl+'_time'])//6,int(p[hl+'_flag'])),(sid,d,direction))
                j=d.replace('-','')
                src='water/'+sid+'_'+j[:6]+'.csv'
                b=read(src,sid,d)
                if b is None:
                    src='boundary/'+sid+'_'+j+'.csv'
                    b=read(src,sid,d)
                check(src+'.gz'==p['source'],(sid,d,src,p['source']))
                x,flagged=grid(b,d)
                check((x is not None)==(p['full']=='1'),(sid,d,'full'))
                if x is None:continue
                check((not flagged)==(p['clean']=='1'),(sid,d,'flags'))
                if not flagged:check(all(v[-1]==0 for v in o.values()),(sid,d,'summary'))
                obs={k:v[:3] for k,v in o.items()}
                a=audit(sid,d,6,offset,x,obs)
                result=crossfit.run(x,obs,dict(a,group=d[:4]))
                wrong=a['max_delta_mm']!=0 or a['min_delta_mm']!=0
                check(wrong==(p['value_wrong']=='1'),(sid,d,'max or min'))
                rows.append(dict(result,clean=not flagged,value_error=wrong,outside_fixed=(sid,d) not in fixed))
    check(seen==ref.keys(),'signature count')
    print('All signature-selected days from raw station summaries:',len(seen),'full',len(rows))
    summary(rows)
    (HOME/'selected_inputs.json').write_text(json.dumps(manifest,sort_keys=True,indent=2)+'\n',encoding='utf8')
if __name__=='__main__':main()

