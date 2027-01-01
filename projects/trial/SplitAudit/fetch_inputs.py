"""Verify or retrieve the public NASLib inputs into their local layout. Python 3.10+.
Default group 'data' is sufficient for check_nb201.py and impact.py.
"""
import argparse,csv,hashlib,urllib.request,tempfile,shutil
from pathlib import Path
ROOT=Path(__file__).resolve().parent
INDEX=ROOT/'sources.tsv'
PIN='0d87d7facd993c8856c1568003bda575b6f1ea08e5756fc947ba0e5f7d033186'
def require(value,message):
    if not value:raise ValueError(message)
def sha(path):
    h=hashlib.sha256()
    with path.open('rb') as fin:
        while block:=fin.read(1048576):h.update(block)
    return h.hexdigest()
def verify(path,r):
    require(path.stat().st_size==int(r['bytes']) and sha(path)==r['sha256'],'integrity mismatch: '+r['path'])
def download(p,r):
    require(r['url'].startswith('https://'),'expected https')
    p.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=p.parent) as d:
        tmp=Path(d)/'payload'
        with urllib.request.urlopen(r['url'],timeout=120) as stream,tmp.open('xb') as out:
            require(stream.url.startswith('https://'),'insecure redirect')
            total=0
            while block:=stream.read(262144):
                total+=len(block)
                require(total<=int(r['bytes']),'unexpected file size')
                out.write(block)
        verify(tmp,r)
        with p.open('xb') as out,tmp.open('rb') as fin:shutil.copyfileobj(fin,out,1048576)
def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--group',choices=['data','paper','patch','all'],default='data')
    ap.add_argument('--offline',action='store_true')
    ap.add_argument('--root',type=Path,default=ROOT.parent)
    args=ap.parse_args()
    require(sha(INDEX)==PIN,'modified sources.tsv')
    root=args.root.resolve()
    with INDEX.open(encoding='utf8',newline='') as f:rows=list(csv.DictReader(f,delimiter='\t'))
    for r in rows:
        if args.group not in ('all',r['group']):continue
        p=(root/r['path']).resolve()
        require(p.is_relative_to(root),'unsafe path')
        if not p.exists() and not args.offline:download(p,r)
        verify(p,r)
        print('verified',r['path'],flush=True)
if __name__=='__main__':main()

