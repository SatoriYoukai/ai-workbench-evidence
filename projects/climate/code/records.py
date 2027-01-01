"""Common parsing and clocks. Preserve integer millimetres and explicit quality fields."""
from __future__ import annotations
from pathlib import Path
import os, csv, io, gzip, json, math, calendar
import pandas as pd
import numpy as np
from collect import BASE, RAW
OUT=BASE/'results'
WORK=Path(os.getenv('TIDE_WORK',str(RAW.parent/'processed')))
for p in (OUT,WORK):p.mkdir(exist_ok=True,parents=True)
START='2016-01-01'
END='2025-12-31'
HOLDOUT=('PA','DE','NC','AL','TX','OR','WA','PR')
def read_json(f):
    with gzip.open(f,'rt',encoding='utf8') as fi:return json.load(fi)
def stations():
    all_s=read_json(RAW/'stations.json.gz')['stations']
    rows=[]
    for s in all_s:
        fl=s.get('floodlevels') or {}
        if not(s['tidal'] and s['HTFhistorical'] and fl.get("nos_minor") is not None):continue
        fields=['id','name','state','lat','lng','timezonecorr','tideType']
        row={f:s[f] for f in fields}
        row['offset']=int(row.pop('timezonecorr'))
        for k in ('nos_minor','nos_moderate','nos_major','nws_minor'):
            row[k]=round(1000*fl[k]) if fl.get(k) is not None else None
        row['holdout']=s['state'] in HOLDOUT
        rows.append(row)
    a=pd.DataFrame(rows)
    if a.id.duplicated().any():raise ValueError('Duplicate station')
    return a.set_index('id')
def parse_daily(sid,i,folder):
    suffix={'h':'Hourly','6':'6Min'}[i]
    path=RAW/folder/(sid+'_'+i+'.json.gz')
    j=read_json(path)
    daily=pd.date_range(START,END,name='date')
    if 'error' in j:
        if 'No data' not in str(j): raise ValueError(str(j))
        return pd.DataFrame(index=daily,columns=['max','max_t','max_pc','max_flag','min','min_t','min_pc','min_flag'],dtype=float)
    if str(j['metadata']['id'])!=sid:raise ValueError(path)
    pieces=[]
    for lab in ('max','min'):
        key='daily'+lab.title()+suffix
        part=[x[key] for x in j['data'] if key in x]
        if len(part)!=1:raise ValueError((path,key))
        rows=part[0]
        vals={}
        for field,output in [('date','date'),('time',lab+'_t'),('value',lab),('pcComplete',lab+'_pc'),('flag',lab+'_flag')]:
            vals[output]=[r[field+suffix] for r in rows]
        d=pd.DataFrame(vals)
        d['date']=pd.to_datetime(d['date'],format='%Y-%m-%d')
        t=d[lab+'_t']
        d[lab+'_t']=pd.to_numeric(t.str.slice(0,2))*60+pd.to_numeric(t.str.slice(3,5))
        d[lab]=(pd.to_numeric(d[lab])*1000).round()
        for f in ('_flag','_pc'):d[lab+f]=pd.to_numeric(d[lab+f],errors='coerce')
        if d['date'].duplicated().any():raise ValueError((sid,lab,'duplicate'))
        if (d[lab+'_pc']>100).any():raise ValueError((sid,lab,'pc >100'))
        pieces.append(d.set_index('date').reindex(daily))
    return pd.concat(pieces,axis=1)
def read_points(path,kind):
    with gzip.open(path,'rt',encoding='utf8') as f:
        header=f.readline().strip()
        first=f.readline().strip()
    cols=['stamp','mm','sigma','I','L'] if kind=='h' else ['stamp','mm','sigma','I','F','R','L','q']
    if 'No data' in header or first.startswith('Error: No data was found.'):
        return pd.DataFrame(columns=cols[1:],index=pd.DatetimeIndex([],name='stamp'),dtype=float)
    if not header.startswith('Date Time, Water Level, Sigma,'):raise ValueError((path,header))
    d=pd.read_csv(path,skiprows=1,names=cols,na_values=['-',' ','NaN'],skipinitialspace=True,dtype={'q':str} if kind!='h' else {})
    d['stamp']=pd.to_datetime(d.stamp,format='%Y-%m-%d %H:%M')
    d['mm']=(pd.to_numeric(d.mm,errors='raise')*1000).round()
    d=d.set_index('stamp')
    if d.index.has_duplicates or not d.index.is_monotonic_increasing:raise ValueError((path,'ambiguous timestamps'))
    if (d.index.minute%(60 if kind=='h' else 6)).any():raise ValueError((path,'timestamp off grid'))
    return d
def hourly(sid):
    files=[RAW/'hourly'/f'{sid}_{y}.csv.gz' for y in range(2016,2026)]
    d=pd.concat([read_points(f,"h") for f in files])
    return d.reindex(pd.date_range(START,pd.Timestamp(END)+pd.Timedelta(hours=23),freq='h',name='stamp'))
def day_matrix(series,days,step):
    idx=pd.date_range(days[0],days[-1]+pd.Timedelta(days=1),freq=f'{step}min',inclusive='left')
    return series.reindex(idx).to_numpy(dtype=float).reshape(len(days),1440//step)
def extrema(flat):
    present=np.isfinite(flat)
    n=present.sum(axis=1)
    ma=np.where(present,flat,-np.inf).max(axis=1)
    mi=np.where(present,flat,np.inf).min(axis=1)
    ma[n==0]=np.nan;mi[n==0]=np.nan
    return n,ma,mi
def complete(d):
    return (d['max_pc']==100)&(d['max_flag']==0)&d['max'].notna()
if __name__=='__main__':
    stations().reset_index().to_csv(OUT/'stations.csv',index=False)
    for sid in ('1611400','8518750'):
        for i in ('h','6'):
            d=parse_daily(sid,i,'daily')
            print(sid,i,len(d),d.loc['2025-12-31'].to_dict())
    print(read_points(RAW/'water'/'1611400_202501.csv.gz','6').tail())
