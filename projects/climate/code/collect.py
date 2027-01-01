"""Cache reproducible NOAA CO-OPS queries, each deliberately spaced. Python 3.10+."""
from pathlib import Path
import os, requests, argparse, datetime as dt, hashlib, json, csv, time, gzip, threading
from concurrent.futures import ThreadPoolExecutor
from itertools import product

BASE=Path(__file__).resolve().parents[1]
RAW=Path(os.getenv("TIDE_RAW",str(BASE/"raw")))
STATIONS="https://api.tidesandcurrents.noaa.gov/mdapi/prod/webapi/stations.json?type=waterlevels&expand=floodlevels,datums&units=metric"
DATA="https://api.tidesandcurrents.noaa.gov/api/prod/datagetter"
lock=threading.Lock()
recent=0.0
def cache(name,url):
    global recent
    path=RAW/(name+".gz")
    meta=RAW/(name+".meta.json")
    if path.exists() and meta.exists():
        entry=json.loads(meta.read_text(encoding='utf8'))
        if entry['url']!=url or entry['file']!=name+'.gz':raise RuntimeError('Source mismatch: '+name)
        body=gzip.decompress(path.read_bytes())
        if len(body)!=entry['bytes'] or hashlib.sha256(body).hexdigest()!=entry['sha256']:
            raise RuntimeError('Body checksum mismatch: '+name)
        return path
    if os.getenv("TIDE_OFFLINE")=="1":
        raise FileNotFoundError(f"Offline cache missing for {name}. No network request was issued.")
    path.parent.mkdir(exist_ok=True,parents=True)
    for n in range(5):
        with lock:
            time.sleep(max(0,float(os.getenv('TIDE_PAUSE','1.5'))-(time.monotonic()-recent)))
            recent=time.monotonic()
        try:
            r=requests.get(url,timeout=(15,90))
            r.raise_for_status()
            b=r.content
            if '.json' in name:
                j=json.loads(b)
                if 'error' in j and "No data" not in str(j):raise ValueError(str(j)[:250])
            if ".csv" in name and not (b.startswith(b"Date Time,") or b"No data" in b):
                raise ValueError(str(b[:180]))
            entry={"file":name+".gz","url":url,"utc":dt.datetime.now(dt.timezone.utc).isoformat(),"http_date":r.headers.get("Date"),"bytes":len(b),"sha256":hashlib.sha256(b).hexdigest()}
            path.write_bytes(gzip.compress(b,compresslevel=3,mtime=0))
            meta.write_text(json.dumps(entry,ensure_ascii=False),encoding="utf8")
            print(name,len(b),flush=True)
            return path
        except Exception as ex:
            print("error",name,n,str(ex)[:260],flush=True)
            if isinstance(ex,requests.HTTPError) and ex.response.status_code in (403,429):
                # Pause on a service limit. Never retry indefinitely.
                if n>=1:raise SystemExit('Upstream access limited. Stop and resume only when permitted.')
                delay=ex.response.headers.get('Retry-After','120')
                time.sleep(max(120,int(delay) if delay.isdigit() else 120))
            elif n==4:raise
            else:time.sleep((2**n)*2)
def plan(): 
    sf=cache("stations.json",STATIONS)
    all_s=json.loads(gzip.decompress(sf.read_bytes()))['stations']
    return [x for x in all_s if x['tidal'] and x['HTFhistorical'] and (x.get('floodlevels') or {}).get("nos_minor") is not None]
def query(sid,pd,beg,end,interval="",fmt="json",zone='lst'):
    return f"{DATA}?product={pd}&application=climateretrofit&begin_date={beg}&end_date={end}&datum=STND&station={sid}&time_zone={zone}&units=metric"+(f"&interval={interval}" if interval else "")+f"&format={fmt}"
def fetch(pair):
    name,url=pair
    try:cache(name,url)
    except Exception as e:return (name,str(e))
def daily(sid,i):
    return (f"daily/{sid}_{i}.json",query(sid,"daily_max_min","20160101","20251231","6" if i=="6" else ""))
def hourly(sid,y):
    return (f"hourly/{sid}_{y}.csv",query(sid,"hourly_height",f"{y}0101",f"{y}1231",fmt="csv"))
def run_jobs(jobs,n):
    with ThreadPoolExecutor(n) as pool:
        failures=[e for e in pool.map(fetch,jobs) if e]
    print("Failed requests", failures,flush=True)
    if failures:raise SystemExit(1)
if __name__=="__main__":
    parser=argparse.ArgumentParser()
    parser.add_argument("what",choices=("daily","hourly","both","metadata"))
    parser.add_argument("--workers",type=int,choices=[1,2,3],default=1)
    args=parser.parse_args()
    stations=plan()
    ids=[s["id"] for s in stations]
    print(len(ids),'stations',flush=True)
    jobs=[]
    if args.what in ("daily","both"): jobs.extend(daily(x,i) for x,i in product(ids,('6','h')))
    if args.what in ("hourly","both"): jobs.extend(hourly(x,y) for x,y in product(ids, range(2016,2026)))
    run_jobs(jobs,args.workers)
