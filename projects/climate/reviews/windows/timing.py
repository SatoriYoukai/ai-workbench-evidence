"""Identification using observed levels and occurrence times alone.
The date grid is fixed before reading which levels disagree. No percent-complete
values are used in selecting the date, checking the result or scoring a cut.
"""
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parent))
from cohort import *
N=240
def signed(i):return (i+N//2)%N-N//2
def read_summary(raw,sid,keep):
    j=json.loads(raw,parse_float=D)
    if 'data' not in j:return {}
    check(j['metadata']['id']==sid,'wrong station')
    z={}
    for data in j['data']:
        for op in ('Max','Min'):
            for r in data.get('daily'+op+'6Min',[]):
                d=r['date6Min']
                if d not in keep or int(r['flag6Min']):continue
                a,b=map(int,r['time6Min'].split(':'))
                check(0<=a<24 and 0<=b<60 and b%6==0,(d,a,b))
                check(op not in z.setdefault(d,{}),'duplicate')
                z[d][op]=(mm(r['value6Min']),a*10+b//6)
    return z
def check_case(sid,off,day,yr,x,o):
    high,hi=o['Max']; low,li=o['Min']
    check(x[hi]==high and x[li]==low,(sid,day,'times'))
    if high==max(x) and low==min(x):return None
    k=off*10%N
    combined=set();separate=set();values=set()
    for c in range(1,N):
        r=signed(c-k)
        p=x[:c];q=x[c:]
        pm=max(p)==high;pn=min(p)==low
        qm=max(q)==high;qn=min(q)==low
        if (pm and pn) or (qm and qn):values.add(r)
        if ((pm and hi<c) or (qm and hi>=c)) and ((pn and li<c) or (qn and li>=c)):separate.add(r)
        if (pm and pn and hi<c and li<c) or (qm and qn and hi>=c and li>=c):combined.add(r)
    check(combined<=values and combined<=separate and 0 in combined,(sid,day,'zero',combined))
    return dict(station=sid,date=day,group=yr,offset=off,high_slot=hi,low_slot=li,high_mm=high,low_mm=low,actual_high_mm=max(x),actual_low_mm=min(x),combined=combined,separate=separate,values=values)
def show(z):return ' '.join(map(str,sorted(z)))
def summarize(rows,field,group):
    counts=Counter(a for i in rows for a in i[field])
    n=max(counts[j] for j in range(-120,120) if j)
    return dict(group=group,field=field,days=len(rows),matching_shifts=show(set.intersection(*(i[field] for i in rows))),other_best_fits=n,other_best_shifts=show({i for i in range(-120,120) if i and counts[i]==n}),minus_one=counts[-1],plus_one=counts[1],unique=sum(len(i[field])==1 for i in rows))
def main():
    with (CLIMATE/'results/stations.csv').open(encoding='utf8') as f:stations={r['id']:int(r['offset']) for r in csv.DictReader(f)}
    rows=[];num=0;planned=0
    for sid,off in stations.items():
        target={d.isoformat():yr for yr,d in cases(off)}
        planned+=len(target)
        summaries={}
        for y in (1996,2006,2016):
            f='control/'+sid+'_'+str(y) if y<2016 else 'daily/'+sid+'_6'
            summaries.update(read_summary(read(f+'.json',sid,str(y)+'-01-01'),sid,target))
        for day,yr in target.items():
            t=day.replace('-','')
            raw=read('boundary/'+sid+'_'+t+'.csv',sid,day)
            if raw is None:raw=read('water/'+sid+'_'+t[:6]+'.csv',sid,day)
            check(raw is not None,(sid,day))
            x=points(raw,day,6)
            if x is None or set(summaries.get(day,{}))!={'Max','Min'}:continue
            num+=1
            r=check_case(sid,off,day,yr,x,summaries[day])
            if r is not None:rows.append(r)
    print('Scheduled dates, eligible, unequal levels:',planned,num,len(rows))
    cols=('combined','separate','values')
    stat=[]
    for field in cols:
        stat.append(summarize(rows,field,'all'))
        print(stat[-1])
        for kind in ('offset','group'):
            for level in sorted({r[kind] for r in rows}):
                stat.append(summarize([r for r in rows if r[kind]==level],field,kind+'='+str(level)))
    for name,v in [('timing_shifts',stat),('timing_days',[dict(r,**{key:show(r[key]) for key in cols}) for r in rows])]:
        with (HOME/(name+'.csv')).open('w',encoding='utf8',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(v[0]));w.writeheader();w.writerows(v)
if __name__=='__main__':main()

