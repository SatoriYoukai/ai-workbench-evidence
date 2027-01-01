"""Empirical cross-check of NOAA products, historical subset before the study interval."""
from pathlib import Path
from datetime import datetime, timezone
import gzip,json,hashlib,requests,csv,time
from decimal import Decimal
DEST=Path(__file__).resolve().parent / 'noaa_audit'
DEST.mkdir(exist_ok=True)
SITES='8638610 8443970 8665530 8771450 9414290 1612340'.split()
BASE="https://api.tidesandcurrents.noaa.gov/"
S=requests.Session()
def read(name,path):
    dest=DEST/(name+'.json.gz')
    meta=DEST/(name+'.meta.json')
    url=BASE+path
    if dest.exists():
        assert json.loads(meta.read_text())['url']==url
        return json.loads(gzip.decompress(dest.read_bytes()))
    for i in range(4):
        try:
            time.sleep(1.4*2**i)
            r=S.get(url,timeout=30)
            r.raise_for_status()
            parsed=r.json()
            if 'error' in parsed:raise ValueError(str(parsed)[:200])
            meta.write_text(json.dumps({'utc':datetime.now(timezone.utc).isoformat(),'url':url,'bytes':len(r.content),'sha256':hashlib.sha256(r.content).hexdigest()}))
            dest.write_bytes(gzip.compress(r.content,mtime=0))
            return parsed
        except Exception as err:
            if i==3:raise
            print(err,flush=True)
def mm(x):return int(Decimal(str(x))*1000)
def daily(s,z):
    j=read(s+'_'+z,'api/prod/datagetter?station='+s+'&product=daily_max_min&begin_date=20060101&end_date=20151231&units=metric&datum=STND&format=json&interval=h&max_min_type=max&time_zone='+z+'&application=TideProductAudit')
    return {row['dateHourly']:row for row in j['data'][0]['dailyMaxHourly']}
def save(f,rows):
    with (DEST/f).open('w',encoding='utf8',newline='') as w:
        out=csv.DictWriter(w,fieldnames=list(rows[0]))
        out.writeheader()
        out.writerows(rows)
def run():
    summary=[];examples=[]
    for s in SITES:
        m=read(s+'_nos','mdapi/prod/webapi/stations/'+s+'/floodlevels.json?units=metric')
        h=mm(m['nos_minor'])
        j=read(s+'_dp','dpapi/prod/webapi/htf/htf_daily.json?station='+s+'&start_date=20060101&end_date=20151231&units=metric&datum=STND')
        ds={z:daily(s,z) for z in ['gmt','lst']}
        rows=[]
        for x in j['DailyFloodCount']:
            d=datetime.strptime(x['day'],'%m/%d/%Y').date().isoformat()
            if x['nanFlag'] or x['maxWL']==None or any(d not in t or t[d]['pcCompleteHourly']!=100 or t[d]['flagHourly']!='0' for t in ds.values()):continue
            v=mm(x['maxWL'])
            row={'site':s,'date':d,'dp_mm':v,'nos_mm':h,'minor':x['minFlag'],'moderate':x['modFlag'],'major':x['majFlag'],'eq_flag':int(v==h),'gt_err':int((v>h)!=x['minFlag']),'ge_err':int((v>=h)!=x['minFlag'])}
            for z,t in ds.items():
                row[z+'_diff']=int(v!=mm(t[d]['valueHourly']))
                row[z+'_hourdiff']=int(x['maxTime']!=int(t[d]['timeHourly'][:2]))
            rows.append(row)
            if row['eq_flag'] or row['gt_err'] or row['ge_err'] or row['gmt_diff']:examples.append(row)
        summary.append({'site':s,'nos_minor_mm':h,'dp_rows':len(j['DailyFloodCount']),'included':len(rows),**{k:sum(r[k] for r in rows) for k in ('minor','moderate','major','eq_flag','gt_err','ge_err','gmt_diff','gmt_hourdiff','lst_diff','lst_hourdiff')}})
        print(summary[-1],flush=True)
        save('summary.csv',summary)
        if examples:save('exceptions.csv',examples)
if __name__=='__main__':run()
