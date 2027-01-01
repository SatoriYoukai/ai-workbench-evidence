"""Download or verify the annual MBTA static GTFS tables used for comparisons."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import argparse,hashlib,json,os
from fetch import load,ROOT
BASE="https://performancedata.mbta.com/lamp/gtfs_archive/2026/"
NAMES=("trips","stop_times","calendar","calendar_dates","transfers")
def main():
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument('--cache',type=Path,required=True);p.add_argument('--new',action='store_true')
 p.add_argument('--manifest',type=Path,default=ROOT/'data'/'gtfs.json')
 p.add_argument('--transfer-only',action='store_true',help='Only check or obtain the transfers table used by the core analysis')
 args=p.parse_args()
 dest=args.cache/"gtfs";dest.mkdir(exist_ok=True,parents=True)
 if args.new and args.manifest.exists():raise FileExistsError(args.manifest)
 expected={} if args.new else json.loads(args.manifest.read_text())
 def pull(name):
  path=dest/(name+".parquet");url=BASE+path.name
  buf=path.read_bytes() if path.exists() else load(url)
  if buf[:4]!=b"PAR1" or buf[-4:]!=b"PAR1":raise ValueError(url)
  row={"url":url,"size":len(buf),"sha256":hashlib.sha256(buf).hexdigest()}
  if not args.new and row!=expected[name]: raise ValueError(f"Annual file {name} changed. Use archived local inputs.")
  if not path.exists():path.write_bytes(buf)
  print(name,len(buf),flush=True)
  return name,row
 with ThreadPoolExecutor(max_workers=2) as pool: rows=dict(pool.map(pull,("transfers",) if args.transfer_only else NAMES))
 if args.new:args.manifest.write_text(json.dumps(rows,indent=2)+"\n")
if __name__=='__main__':main()
