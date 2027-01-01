"""Create/check the archive of NOAA responses. Digests cover each uncompressed
HTTP body before local gzip compression. Verification checks the supplied
snapshot only. It does not authenticate any future live response."""
import argparse,csv,datetime,gzip,hashlib,json,zipfile
from pathlib import Path
from urllib.parse import urlsplit,parse_qs
ROOT=Path(__file__).resolve().parent
FIELDS=['file','url','utc','http_date','bytes','sha256']
def row(path,root):
    m=json.loads(path.read_text(encoding='utf8'))
    rel=path.relative_to(root).as_posix().removesuffix('.meta.json')+'.gz'
    if m['file']!=rel:raise ValueError(f'wrong metadata file: {rel!r}')
    data=gzip.decompress((root/rel).read_bytes())
    if len(data)!=m['bytes'] or hashlib.sha256(data).hexdigest()!=m['sha256']:raise ValueError(f'digest differs: {rel}')
    url=urlsplit(m['url']);args=parse_qs(url.query)
    if url.scheme!='https' or url.hostname!='api.tidesandcurrents.noaa.gov':raise ValueError(f'invalid host: {rel}')
    stamp=datetime.datetime.fromisoformat(m['utc'])
    if stamp.tzinfo is None:raise ValueError('missing response time offset')
    if rel!='stations.json.gz':
        if args.get('units')!=['metric'] or args.get('datum')!=['STND']:raise ValueError(f'units or datum: {rel}')
        if rel.endswith('.json.gz'):
            body=json.loads(data)
            if 'data' in body and body['metadata']['id']!=args['station'][0]:raise ValueError(f'station: {rel}')
            if 'error' in body and 'No data' not in str(body['error']):raise ValueError(f'error: {rel}')
        if rel.endswith('.csv.gz') and not (data.startswith(b'Date Time,') or b'No data' in data):
            raise ValueError(f'CSV header: {rel}')
    return {k:str(m[k] if m[k] is not None else '') for k in FIELDS}

def census(root,expected=None):
    if expected is None:
        paths=sorted(root.rglob('*.meta.json'),key=lambda p:p.relative_to(root).as_posix())
        if len(paths)!=sum(1 for _ in root.rglob('*.gz')):raise ValueError('response/sidecar count mismatch')
    else:
        paths=[]
        for r in expected:
            src=(root/r['file']).resolve()
            if root not in src.parents or src.suffix!='.gz':raise ValueError('invalid source path')
            paths.append(src.with_suffix('.meta.json'))
        if len(set(paths))!=len(paths):raise ValueError('duplicate source')
    if not paths:raise ValueError('empty snapshot')
    for n,p in enumerate(paths):
        m=row(p,root)
        if expected is not None and expected[n]!=m:raise ValueError(f'changed registry row {n+2}: {p}')
        yield m

def verify(root,index):
    with index.open('r',encoding='utf8',newline='') as f:
        known=list(csv.DictReader(f))
    n=sum(1 for _ in census(root.resolve(),known))
    extra=sum(1 for _ in root.rglob('*.gz'))-n
    if extra:raise ValueError(f'{extra} extra observations: use the frozen raw directory unmodified')
    print(f'Checked {n:,} NOAA body hashes and metadata pairs.')

def build(root,index,dest=None):
    data=list(census(root.resolve()))
    index.parent.mkdir(parents=True,exist_ok=True)
    with index.open('w',encoding='utf8',newline='') as f:
        w=csv.DictWriter(f,fieldnames=FIELDS,lineterminator='\n');w.writeheader();w.writerows(data)
    print(len(data),'responses,',sum(int(m['bytes']) for m in data),'uncompressed bytes')
    print('UTC range',min(m['utc'] for m in data),max(m['utc'] for m in data))
    if dest:
        dest.parent.mkdir(parents=True,exist_ok=True)
        with zipfile.ZipFile(dest,'w') as z:
            z.write(index,'observations.csv',compress_type=zipfile.ZIP_DEFLATED)
            for m in data:
                path=Path(m['file'])
                for f,mode in ((path,zipfile.ZIP_STORED),(path.with_suffix('.meta.json'),zipfile.ZIP_DEFLATED)):
                    z.write(root/f,'raw/'+f.as_posix(),compress_type=mode)
        with zipfile.ZipFile(dest) as z:
            bad=z.testzip()
            if bad:raise ValueError(bad)
        d=hashlib.sha256()
        with dest.open('rb') as f:
            for block in iter(lambda:f.read(1048576),b''):d.update(block)
        print(dest,dest.stat().st_size,'bytes, SHA256',d.hexdigest())

if __name__=='__main__':
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('action',choices=('verify','build'))
    p.add_argument('--raw',type=Path,default=ROOT/'raw')
    p.add_argument('--index',type=Path,default=ROOT/'observations.csv')
    p.add_argument('--zip',type=Path,help='Optional output only for build')
    a=p.parse_args()
    if a.action=='verify':verify(a.raw,a.index)
    else:build(a.raw,a.index,a.zip)
