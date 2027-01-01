"""Retrieve documented daily MBTA LAMP Parquet exports. Never overwrite a cached mismatch."""
from __future__ import annotations
import argparse,csv,hashlib,io,os,pathlib,threading,time,datetime as dt
from concurrent.futures import ThreadPoolExecutor
from urllib.parse import urlsplit
import requests
INDEX="https://performancedata.mbta.com/lamp/subway-on-time-performance-v1/index.csv"
ROOT=pathlib.Path(__file__).resolve().parent.parent
TLS=threading.local()
def session():
    if not hasattr(TLS,"http"):
        TLS.http=requests.Session()
        TLS.http.headers.update({"User-Agent":"Transit-transfer-replay/1.0 (open data analysis)"})
    return TLS.http
def load(url):
    last=None
    for delay in (0,1,3,7):
        time.sleep(delay)
        try:
            r=session().get(url,timeout=(12,40));r.raise_for_status()
            return r.content
        except requests.RequestException as e:
            last=e
    raise RuntimeError(f"{url}: {last}")
def fetch(row,cache):
    url=row["file_url"]
    name=row["service_date"]+"-subway-on-time-performance-v1.parquet"
    if url!=INDEX.rsplit("/",1)[0]+"/"+name: raise ValueError(url)
    dest=cache/name
    buf=dest.read_bytes() if dest.exists() else load(url)
    if len(buf)!=int(row["size_bytes"]) or buf[:4]!=b"PAR1" or buf[-4:]!=b"PAR1": raise ValueError(f"Size or format mismatch {name}")
    sha=hashlib.sha256(buf).hexdigest()
    if row.get("sha256") and sha!=row["sha256"]: raise ValueError("Historical data changed; preserve the documented release. "+name)
    if not dest.exists():
        temp=dest.with_suffix('.tmp')
        temp.write_bytes(buf);temp.replace(dest)
    return dict(row,sha256=sha)
def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--cache',type=pathlib.Path,required=True)
    parser.add_argument('--manifest',type=pathlib.Path,default=ROOT/'data'/'manifest.csv')
    parser.add_argument('--new',action='store_true',help='Freeze a new set only if no manifest exists.')
    parser.add_argument('--start',default='2026-07-01')
    parser.add_argument('--end',default='2026-12-30')
    parser.add_argument('--unlisted',nargs='*',default=[],help='Exact dates absent in the public index. Never fabricate rows.')
    parser.add_argument('--workers',type=int,default=3,choices=range(1,5))
    args=parser.parse_args()
    args.cache.mkdir(exist_ok=True,parents=True)
    if args.new:
        if args.manifest.exists(): raise FileExistsError(args.manifest)
        raw=load(INDEX).decode("utf-8-sig")
        rows=[r for r in csv.DictReader(io.StringIO(raw)) if args.start<=r['service_date']<=args.end]
        start=dt.date.fromisoformat(args.start);end=dt.date.fromisoformat(args.end)
        dates=[str(start+dt.timedelta(i)) for i in range((end-start).days+1)]
        if not set(args.unlisted).issubset(dates):raise ValueError('Unlisted date outside range.')
        if not rows or [r["service_date"] for r in rows]!=[d for d in dates if d not in args.unlisted]:raise ValueError('Missing, duplicate or unordered index rows.')
    else:
        with args.manifest.open(newline='',encoding='utf-8') as f: rows=list(csv.DictReader(f))
    output=[]
    with ThreadPoolExecutor(max_workers=args.workers) as executor:
        for row in executor.map(lambda r:fetch(r,args.cache),rows):
            output.append(row)
            if len(output)%10==0: print(f"{len(output)}/{len(rows)} through {row['service_date']}",flush=True)
    if args.new:
        args.manifest.parent.mkdir(exist_ok=True,parents=True)
        with args.manifest.open("x",newline="",encoding="utf-8") as f:
            w=csv.DictWriter(f,fieldnames=output[0].keys(),lineterminator="\n");w.writeheader();w.writerows(output)
    print(f"Verified {len(output)} daily files ({sum(int(r['size_bytes']) for r in rows):,} bytes)")
if __name__=='__main__':main()
