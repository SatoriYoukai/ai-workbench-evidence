"""Check which contiguous subsets of a raw station day explain reported extrema.
No calls to analysis code, network services, or APIs. All elevation arithmetic in mm.
"""
from datetime import date, datetime, timedelta
from pathlib import Path
from decimal import Decimal as D
from hashlib import sha256
from urllib.parse import urlparse,parse_qs
from collections import Counter
import csv,io,json,gzip,itertools
HOME=Path(__file__).resolve().parent
CLIMATE=HOME.parents[1]
def check(x,why):
    if not x: raise ArithmeticError(why)
def digest(raw):return sha256(raw).hexdigest()
def local(ref,name,sid):
    raw=(CLIMATE/'maintainer/fixtures'/name).read_bytes()
    check(digest(raw)==ref[name]['sha256'],name)
    query=parse_qs(urlparse(ref[name]['url']).query)
    check(all(query[k]==[v] for k,v in {'datum':'STND','time_zone':'lst','units':'metric','station':sid}.items()),name)
    return raw
def mm(s):
    x=D(str(s))*1000
    check(x==int(x),s)
    return int(x)
def points(raw,d,step):
    time0=datetime.fromisoformat(d)
    rows=csv.reader(io.StringIO(raw.decode('utf8')),skipinitialspace=True)
    cols=next(rows,[])
    if 'No data' in ','.join(cols): return None
    check(cols[:3]==['Date Time','Water Level','Sigma'],cols)
    target=[(time0+timedelta(minutes=m)).strftime('%Y-%m-%d %H:%M') for m in range(0,1440,step)]
    loc={i:None for i in target}
    for row in rows:
        if not row or not row[0].startswith(d+' '):continue
        check(row[0] in loc and loc[row[0]] is None,'off grid / duplicate')
        if not row[1].strip() or row[1].strip()=='-':return None
        if step==6 and row[-1].strip()!='v':return None
        if any(v.strip()!='0' for v in (row[3:-1] if step==6 else row[3:])):return None
        loc[row[0]]=mm(row[1])
    return None if None in loc.values() else list(loc.values())
def daily(raw,sid,step,dates):
    j=json.loads(raw,parse_float=D)
    if 'data' not in j: return {}
    check(j['metadata']['id']==sid,sid)
    z='6Min' if step==6 else 'Hourly';dct={}
    for grp in j['data']:
        for fld in ['Max','Min']:
            for r in grp.get('daily'+fld+z,[]):
                d=r['date'+z]
                if d not in dates: continue
                pc=int(r['pcComplete'+z])
                if not 0<=pc<=100 or pc!=r['pcComplete'+z] or int(r['flag'+z])!=0:continue
                h,m=map(int,r['time'+z].split(':'))
                check(0<=h<24 and 0<=m<60 and m%step==0,(d,h,m))
                check(fld not in dct.setdefault(d,{}),'duplicate daily observation')
                dct[d][fld]=(pc,mm(r['value'+z]),(60*h+m)//step)
    return dct
def candidates(x,tup,op):
    pc,v,i=tup
    n=len(x)
    if x[i]!=v:return set()
    lo=(n*pc+99)//100
    hi=min(n,(n*(pc+1)-1)//100)
    # The allowed window contains the reported observation and no more extreme slot.
    left=max((j+1 for j in range(i) if op(x[j],v)!=v),default=0)
    right=min((j for j in range(i+1,n) if op(x[j],v)!=v),default=n)
    return {(a,a+k) for k in range(lo,hi+1) for a in range(max(left,i-k+1),min(i,right-k)+1)}
def brute(x,tup,op):
    pc,v,i=tup;n=len(x)
    return {(a,b) for a in range(i+1) for b in range(i+1,n+1) if x[i]==v and (b-a)*100//n==pc and op(x[a:b])==v}
def audit(sid,d,step,off,x,obs,slow=False):
    n=len(x);split=(off%24)*60//step
    chunks={'full':(0,n),'before':(0,split),'after':(split,n)}
    m=candidates(x,obs['Max'],max);b=candidates(x,obs['Min'],min)
    if slow:
        check(m==brute(x,obs['Max'],max) and b==brute(x,obs['Min'],min),'brute crosscheck failed')
    joint=m & b
    def labels(v):return '|'.join(k for k,w in chunks.items() if w in v) or 'none'
    return dict(station=sid,date=d,minutes=step,offset=off,max_pc=obs['Max'][0],min_pc=obs['Min'][0],max_delta_mm=obs['Max'][1]-max(x),min_delta_mm=obs['Min'][1]-min(x),max_fit=labels(m),min_fit=labels(b),joint_fit=labels(joint),max_windows=len(m),min_windows=len(b),joint_windows=len(joint),prefix_suffix_candidates=len([p for p in joint if p[0]==0 or p[1]==n]),joint_first=str(min(joint,default='')),joint_last=str(max(joint,default='')))
def fixtures():
    base=CLIMATE/'maintainer';ref=json.loads((base/'fixtures/sources.json').read_bytes())
    with (CLIMATE/'results/stations.csv').open() as f:offset={r['id']:int(r['offset']) for r in csv.DictReader(f)}
    out=[]
    for file in sorted(ref):
        if file.endswith('.csv'):
            sid,day,k=file[:-4].split('_');step=6 if k=='6' else 60
            x=points(local(ref,file,sid),day,step)
            obs=daily(local(ref,file[:-3]+'json',sid),sid,step,{day})[day]
            out.append(audit(sid,day,step,offset[sid],x,obs,True))
    with (base/'expected.csv').open() as f:
        gold={(r['station'],r['lst_date'],int(r['minutes']),r['field'].lower()):r for r in csv.DictReader(f)}
    check(len(gold)==2*len(out)==20,'fixture count')
    for r,tag in itertools.product(out,['min','max']):
        g=gold[r['station'],r['date'],r['minutes'],tag]
        check(int(g['reported_mm'])-int(g['actual_mm'])==r[tag+'_delta_mm'] and g['consistent_with']==r[tag+'_fit'] and int(g['reported_pct'])==r[tag+'_pc'],'independent fixture mismatch')
    return out
def save(name,out):
    with (HOME/(name+'.csv')).open('w',encoding='utf8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(out[0]));w.writeheader();w.writerows(out)
    print(name,len(out),len({r['station'] for r in out}))
    print(Counter((r['joint_fit'],('zero' if not r['joint_windows'] else ('one' if r['joint_windows']==1 else 'many'))) for r in out))
if __name__=='__main__':
    save('fixtures',fixtures())

