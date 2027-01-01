"""Replay the independent official-product comparator without any network requests."""
from pathlib import Path
import gzip,json,runpy,hashlib,requests
root=Path(__file__).resolve().parents[1]/'literature'
data=root/'noaa_audit'
files=sorted(data.glob('*.meta.json'))
if len(files)!=43:raise ValueError('expected 43 archived product and station queries')
for meta in files:
    record=json.loads(meta.read_text(encoding='utf8'))
    value=gzip.decompress(meta.with_name(meta.name.removesuffix('.meta.json')+'.json.gz').read_bytes())
    if record['sha256']!=hashlib.sha256(value).hexdigest() or record['bytes']!=len(value):
        raise ValueError(f'wrong source digest: {meta.name}')
def offline(*args,**kwargs):raise RuntimeError('Offline recheck. Archive missing.')
requests.Session.request=offline
runpy.run_path(str(root/'compare_products.py'),run_name='__main__')
